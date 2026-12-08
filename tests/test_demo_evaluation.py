"""One complete runnable case crosses the same server command policy as HTTP."""
import pathlib
import tempfile
import threading
import unittest

from app.backend import integrations, service
from app.backend.core import DomainError, Store
from scripts.evaluate_demo import Evaluation, evaluate


class DemoEvaluationTests(unittest.TestCase):
    def issued_action(self, evaluation, action_id):
        action = evaluation.command('action.propose', action_id, {
            'concernId': 'CON-INS-0007', 'findingVersionId': 'FNV-INS-0007-baseline',
            'terms': 'Synthetic request for connector boundary verification.', 'deadline': '2026-12-10',
            'requiredItems': [{'id': 'return', 'label': 'Synthetic return'}],
            'commitments': [{'id': 'verify', 'label': 'Verify the synthetic return', 'required': True, 'deadline': '2026-12-10'}]})
        evaluation.command('action.authorize', action['id'], {
            'termsHash': action['termsHash'], 'reason': 'Independent exact terms review.'}, 'reviewer')
        return evaluation.command('action.issue', action['id'], {
            'mode': 'simulated', 'dispatchReference': 'SIM-CONNECTOR-BOUNDARY', 'reason': 'Synthetic local record only.'})

    def test_complete_case_and_exceptions_produce_a_reopenable_package(self):
        with tempfile.TemporaryDirectory() as directory:
            report, package = evaluate(pathlib.Path(directory) / 'isolated.sqlite3')
        self.assertEqual('passed', report['status'], report.get('failure'))
        self.assertGreaterEqual(report['passed'], 20)
        self.assertEqual(0, report['failed'])
        self.assertTrue(report['packageHash'])
        self.assertEqual('INS-0007', package['institution']['institution_id'])
        self.assertIn('BSP-049', report['requirementsExercised'])
        self.assertTrue(any(case['id'] == 'provider-failure-preserves-manual-work'
                            and case['status'] == 'passed' for case in report['cases']))

    def test_connector_outage_retry_budget_survives_without_issuing_again(self):
        with tempfile.TemporaryDirectory() as directory:
            evaluation = Evaluation(pathlib.Path(directory) / 'isolated.sqlite3')
            try:
                issued = self.issued_action(evaluation, 'ACT-retry-budget')
                officer = service.IDENTITIES['officer']
                delivery = integrations.prepare_action_delivery(evaluation.store, officer, issued['id'], issued['revision'])
                for _ in range(integrations.MAX_ATTEMPTS):
                    delivery = integrations.dispatch(evaluation.store, officer, delivery['id'], delivery['revision'],
                                                     integrations.SimulatedConnector(), 'unavailable')
                with self.assertRaises(DomainError) as caught:
                    integrations.dispatch(evaluation.store, officer, delivery['id'], delivery['revision'],
                                          integrations.SimulatedConnector(), 'unavailable')
                self.assertEqual('RETRY_LIMIT', caught.exception.code)
                self.assertEqual(delivery, evaluation.store.get('IntegrationDelivery', delivery['id']))
                self.assertEqual(integrations.MAX_ATTEMPTS, delivery['attempts'])
                self.assertEqual([], evaluation.store.list('DemoConnectorRecord', 'INS-0007'))
                self.assertEqual(issued, evaluation.store.get('Action', issued['id']))
            finally:
                evaluation.store.close()

    def test_competing_connector_dispatches_create_one_attempt_and_destination_record(self):
        with tempfile.TemporaryDirectory() as directory:
            evaluation = Evaluation(pathlib.Path(directory) / 'isolated.sqlite3')
            try:
                issued = self.issued_action(evaluation, 'ACT-connector-race')
                officer = service.IDENTITIES['officer']
                delivery = integrations.prepare_action_delivery(evaluation.store, officer, issued['id'], issued['revision'])
                barrier, outcomes = threading.Barrier(2), []

                def worker():
                    store = Store(evaluation.path)
                    try:
                        barrier.wait()
                        result = integrations.dispatch(store, officer, delivery['id'], delivery['revision'], integrations.SimulatedConnector())
                        outcomes.append(result['status'])
                    except DomainError as error:
                        outcomes.append(error.code)
                    finally:
                        store.close()

                threads = [threading.Thread(target=worker) for _ in range(2)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(10)
                self.assertFalse(any(thread.is_alive() for thread in threads))
                self.assertEqual(['STALE_RESOURCE', 'acknowledged'], sorted(outcomes))
                self.assertEqual(1, len(evaluation.store.list('IntegrationAttempt', 'INS-0007')))
                self.assertEqual(1, len(evaluation.store.list('DemoConnectorRecord', 'INS-0007')))
                self.assertEqual(issued, evaluation.store.get('Action', issued['id']))
            finally:
                evaluation.store.close()

    def test_access_revoked_after_receipt_requires_authorized_reconciliation(self):
        with tempfile.TemporaryDirectory() as directory:
            evaluation = Evaluation(pathlib.Path(directory) / 'isolated.sqlite3')
            officer = service.IDENTITIES['officer']
            try:
                issued = self.issued_action(evaluation, 'ACT-connector-access')
                delivery = integrations.prepare_action_delivery(evaluation.store, officer, issued['id'], issued['revision'])

                class RevokingConnector(integrations.SimulatedConnector):
                    def deliver(inner, store, record, outcome='acknowledged'):
                        receipt = super().deliver(store, record, outcome)
                        service.IDENTITIES['officer'] = {**officer, 'institutions': ['INS-0011']}
                        return receipt

                with self.assertRaises(DomainError) as caught:
                    integrations.dispatch(evaluation.store, officer, delivery['id'], delivery['revision'], RevokingConnector())
                self.assertEqual('FORBIDDEN', caught.exception.code)
                unresolved = evaluation.store.get('IntegrationDelivery', delivery['id'])
                self.assertEqual('sending', unresolved['status'])
                self.assertEqual(1, len(evaluation.store.list('DemoConnectorRecord', 'INS-0007')))
                service.IDENTITIES['officer'] = officer
                reconciled = integrations.reconcile(evaluation.store, officer, delivery['id'], unresolved['revision'], integrations.SimulatedConnector())
                self.assertEqual('acknowledged', reconciled['status'])
                self.assertEqual(1, len(evaluation.store.list('DemoConnectorRecord', 'INS-0007')))
                self.assertEqual(issued, evaluation.store.get('Action', issued['id']))
            finally:
                service.IDENTITIES['officer'] = officer
                evaluation.store.close()

    def test_late_failure_cannot_overwrite_a_newer_reconciled_acknowledgment(self):
        with tempfile.TemporaryDirectory() as directory:
            evaluation = Evaluation(pathlib.Path(directory) / 'isolated.sqlite3')
            try:
                issued = self.issued_action(evaluation, 'ACT-connector-late-result')
                officer = service.IDENTITIES['officer']
                delivery = integrations.prepare_action_delivery(evaluation.store, officer, issued['id'], issued['revision'])

                class DelayedFailure(integrations.SimulatedConnector):
                    def deliver(inner, store, in_flight, outcome='acknowledged'):
                        current = store.get('IntegrationDelivery', in_flight['id'])
                        reconciled = integrations.reconcile(store, officer, current['id'], current['revision'], integrations.SimulatedConnector())
                        self.assertEqual('retryable_failure', reconciled['status'])
                        newer = integrations.dispatch(store, officer, current['id'], reconciled['revision'], integrations.SimulatedConnector())
                        self.assertEqual('acknowledged', newer['status'])
                        raise DomainError(503, 'CONNECTOR_UNAVAILABLE', 'Original attempt returned after the later acknowledgment.')

                result = integrations.dispatch(evaluation.store, officer, delivery['id'], delivery['revision'], DelayedFailure())
                self.assertEqual('acknowledged', result['status'])
                self.assertEqual(result, evaluation.store.get('IntegrationDelivery', delivery['id']))
                self.assertEqual(1, len(evaluation.store.list('DemoConnectorRecord', 'INS-0007')))
                attempts = evaluation.store.list('IntegrationAttempt', 'INS-0007')
                late = next(attempt for attempt in attempts if attempt['attempt'] == 1)
                self.assertTrue(late['superseded'])
                self.assertEqual('retryable_failure', late['status'])
                self.assertEqual('CONNECTOR_UNAVAILABLE', late['errorCode'])
                self.assertEqual(issued, evaluation.store.get('Action', issued['id']))
            finally:
                evaluation.store.close()


if __name__ == '__main__':
    unittest.main()
