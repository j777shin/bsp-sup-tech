"""Regression checks found in the independent authority/concurrency review."""
import copy
import pathlib
import tempfile
import unittest

from app.backend import service, generation
from app.backend.core import DomainError


class ReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'review.sqlite3'
        self.store = service.initialize(self.path)
        self.identities = copy.deepcopy(service.IDENTITIES)
        self.actor = service.IDENTITIES['officer']

    def tearDown(self):
        service.IDENTITIES.clear()
        service.IDENTITIES.update(self.identities)
        self.store.close()
        self.temp.cleanup()

    def cmd(self, name, resource_id, payload, revision, key='review-regression-key', institution='INS-0007'):
        return service.command(self.store, self.actor, {'command': name, 'resourceId': resource_id, 'institutionId': institution, 'payload': payload}, revision, key)

    def queue(self, run_id, institution='INS-0007'):
        return self.cmd('generation.run', run_id, {'assessmentId': 'ASM-' + institution, 'evidenceVersionIds': ['EVDV-' + institution + '-1'], 'observationIds': []}, 0, key='key-' + run_id, institution=institution)

    def test_different_command_same_key_resource_is_idempotency_mismatch(self):
        aid = 'ASM-INS-0007'
        assessment = self.store.get('Assessment', aid)
        draft = self.store.get('AssessmentDraft', assessment['currentDraftId'])
        sections = copy.deepcopy(draft['sections'])
        for section in sections:
            section['state'] = 'carried_forward_reviewed'
        saved = self.cmd('assessment.save', aid, {'sections': sections}, assessment['revision'])
        with self.assertRaises(DomainError) as error:
            self.cmd('assessment.submit', aid, {}, saved['revision'])
        self.assertEqual('IDEMPOTENCY_MISMATCH', error.exception.code)
        self.assertIsNone(self.store.get('Assessment', aid)['activeReviewId'])

    def test_revoked_queued_run_fails_and_does_not_starve_other_work(self):
        self.queue('RUN-revoked')
        self.queue('RUN-permitted', institution='INS-0011')
        service.IDENTITIES['officer'] = {**self.actor, 'institutions': ['INS-0011']}
        self.assertTrue(generation.process_next(self.path))
        self.assertEqual('failed', self.store.get('GenerationRun', 'RUN-revoked')['status'])
        self.assertTrue(generation.process_next(self.path))
        self.assertEqual('succeeded', self.store.get('GenerationRun', 'RUN-permitted')['status'])

    def test_permission_revoked_during_provider_call_cannot_persist_success(self):
        self.queue('RUN-during-revoke')
        actor = self.actor
        class RevokingProvider(generation.SimulatedProvider):
            def generate(inner_self, manifest):
                service.IDENTITIES['officer'] = {**actor, 'institutions': []}
                return super().generate(manifest)
        self.assertTrue(generation.process_next(self.path, provider=RevokingProvider()))
        run = self.store.get('GenerationRun', 'RUN-during-revoke')
        self.assertEqual('failed', run['status'])
        self.assertNotIn('output', run)


    def test_role_revoked_queued_run_cannot_execute(self):
        run = self.queue('RUN-queued-role-revoke')
        service.IDENTITIES['officer'] = {**self.actor, 'role': 'reviewer'}
        self.assertTrue(generation.process_next(self.path))
        failed = self.store.get('GenerationRun', run['id'])
        self.assertEqual('failed', failed['status'])
        self.assertEqual('FORBIDDEN', failed['errorCode'])
        self.assertNotIn('output', failed)

    def test_role_revoked_during_provider_call_cannot_persist_success(self):
        run = self.queue('RUN-during-role-revoke')
        actor = self.actor
        class RoleRevokingProvider(generation.SimulatedProvider):
            def generate(inner_self, manifest):
                service.IDENTITIES['officer'] = {**actor, 'role': 'reviewer'}
                return super().generate(manifest)
        self.assertTrue(generation.process_next(self.path, provider=RoleRevokingProvider()))
        failed = self.store.get('GenerationRun', run['id'])
        self.assertEqual('failed', failed['status'])
        self.assertEqual('FORBIDDEN', failed['errorCode'])
        self.assertNotIn('output', failed)

    def test_interrupted_running_run_recovers_as_failure_once_with_outbox(self):
        run = self.queue('RUN-interrupted')
        with self.store.transaction():
            self.store.save('GenerationRun', run['id'], {**run, 'status': 'running', 'startedAt': '2026-11-30T01:00:00Z'})
        generation.recover_interrupted(self.store)
        recovered = self.store.get('GenerationRun', run['id'])
        self.assertEqual('failed', recovered['status'])
        self.assertEqual('WORKER_INTERRUPTED', recovered['errorCode'])
        self.assertNotIn('output', recovered)
        pending = self.store.conn.execute('SELECT processed_at FROM outbox WHERE kind=? AND dedupe_key=?', ('generation.run', run['id'])).fetchone()
        self.assertIsNotNone(pending['processed_at'])
        failures_before = self.store.conn.execute('SELECT count(*) FROM audit WHERE action=? AND resource_id=?', ('generation.failed', run['id'])).fetchone()[0]
        generation.recover_interrupted(self.store)
        self.assertEqual(recovered, self.store.get('GenerationRun', run['id']))
        self.assertEqual(1, failures_before)
        self.assertEqual(failures_before, self.store.conn.execute('SELECT count(*) FROM audit WHERE action=? AND resource_id=?', ('generation.failed', run['id'])).fetchone()[0])
        self.assertEqual(1, self.store.conn.execute('SELECT count(*) FROM outbox WHERE kind=? AND dedupe_key=?', ('generation.failed', run['id'])).fetchone()[0])

    def test_generation_lifecycle_and_cancel_keep_transactional_outbox(self):
        succeeded = self.queue('RUN-outbox-success')
        self.assertTrue(generation.process_next(self.path))
        self.assertEqual('succeeded', self.store.get('GenerationRun', succeeded['id'])['status'])
        for kind in ('generation.run', 'generation.running', 'generation.succeeded'):
            self.assertEqual(1, self.store.conn.execute('SELECT count(*) FROM outbox WHERE kind=? AND dedupe_key=?', (kind, succeeded['id'])).fetchone()[0])
        cancelled = self.queue('RUN-outbox-cancel')
        self.cmd('generation.cancel', cancelled['id'], {}, cancelled['revision'], key='cancel-outbox-key')
        self.assertEqual('cancelled', self.store.get('GenerationRun', cancelled['id'])['status'])
        self.assertEqual(1, self.store.conn.execute('SELECT count(*) FROM outbox WHERE kind=? AND dedupe_key=?', ('generation.cancelled', cancelled['id'])).fetchone()[0])
        self.assertIsNotNone(self.store.conn.execute('SELECT processed_at FROM outbox WHERE kind=? AND dedupe_key=?', ('generation.run', cancelled['id'])).fetchone()[0])
        self.assertFalse(generation.process_next(self.path))

    def test_unstructured_numeric_claim_is_flagged_even_when_claims_omitted(self):
        observation = next(o for o in self.store.list('Observation', 'INS-0007') if o['indicatorCode'] == 'NPL_RATIO' and o['period'] == '2026Q3')
        manifest = {'evidence': [], 'observations': [observation]}
        output = generation.validate_output(self.store, self.actor, 'INS-0007', manifest, {'text': 'NPL ratio is 999%.', 'citationVersionIds': [], 'numericClaims': []})
        self.assertIn({'kind': 'unsupported_numeric_text', 'value': '999'}, output['unsupportedClaims'])
        grounded = generation.validate_output(self.store, self.actor, 'INS-0007', manifest, {'text': 'NPL ratio is 6.8%.', 'citationVersionIds': [], 'numericClaims': []})
        self.assertEqual([], grounded['unsupportedClaims'])

    def test_cached_receipt_rechecks_current_role_before_replay(self):
        token, actor = service.new_session(self.store, 'officer')
        self.actor = actor
        run = self.queue('RUN-role-replay')
        service.IDENTITIES['officer'] = {**actor, 'role': 'reviewer'}
        self.actor = service.session(self.store, token)
        self.assertEqual('reviewer', self.actor['role'])
        with self.assertRaises(DomainError) as error:
            self.queue(run['id'])
        self.assertEqual(403, error.exception.status)
        self.assertEqual('FORBIDDEN', error.exception.code)
        self.assertEqual(run, self.store.get('GenerationRun', run['id']))


    def test_group_context_respects_membership_and_authorized_subset(self):
        permitted = service.workspace(self.store, self.actor, {'institution': 'INS-0011', 'period': '2026Q3', 'group': 'GRP-PACIFIC'})
        self.assertEqual('GRP-PACIFIC', permitted['group']['group_id'])
        self.assertEqual(['INS-0011'], [i['institution_id'] for i in permitted['institutions']])
        self.assertEqual(1, permitted['groupCoverage']['authorizedMembers'])
        self.assertEqual({'INS-0007', 'INS-0011'}, {i['institution_id'] for i in permitted['allPermittedInstitutions']})
        with self.assertRaises(DomainError) as error:
            service.workspace(self.store, self.actor, {'institution': 'INS-0007', 'group': 'GRP-PACIFIC'})
        self.assertEqual('CONTEXT_MISMATCH', error.exception.code)
        with self.assertRaises(DomainError) as error:
            service.workspace(self.store, self.actor, {'institution': 'INS-0011', 'group': 'GRP-ORIENT'})
        self.assertEqual(403, error.exception.status)
        member_actor = {**self.actor, 'institutions': ['INS-0014']}
        partial = service.workspace(self.store, member_actor, {'institution': 'INS-0014', 'group': 'GRP-PACIFIC'})
        self.assertIsNone(partial['group']['lead_institution_id'])
        self.assertEqual(['INS-0014'], [i['institution_id'] for i in partial['institutions']])
        for resources in partial['resources'].values():
            self.assertTrue(all(r['institutionId'] in {None, 'INS-0014'} for r in resources))

    def test_period_and_concern_assessment_context_relationships_are_validated(self):
        historical = service.workspace(self.store, self.actor, {'institution': 'INS-0007', 'period': '2026Q2'})
        self.assertFalse(historical['resources'].get('Assessment'))
        self.assertTrue(all(o['period'] == '2026Q2' for o in historical['resources'].get('Observation', [])))
        with self.assertRaises(DomainError) as error:
            service.workspace(self.store, self.actor, {'institution': 'INS-0007', 'period': '2026Q2', 'assessment': 'ASM-INS-0007'})
        self.assertEqual('CONTEXT_MISMATCH', error.exception.code)
        with self.store.transaction():
            self.store.create('Concern', 'CON-another', 'INS-0007', {'title': 'Another concern', 'status': 'investigating'})
        with self.assertRaises(DomainError) as error:
            service.workspace(self.store, self.actor, {'institution': 'INS-0007', 'period': '2026Q3', 'assessment': 'ASM-INS-0007', 'concern': 'CON-another'})
        self.assertEqual('CONTEXT_MISMATCH', error.exception.code)


if __name__ == '__main__':
    unittest.main()
