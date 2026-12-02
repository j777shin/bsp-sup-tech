"""Verified original W3/W4/W8 capabilities use authorized durable commands."""
import concurrent.futures
import copy
import json
import pathlib
import tempfile
import unittest

from app.backend import service, prototype, evidence, indicators, workflow
from app.backend.core import Store, DomainError, uid

IID = 'INS-0007'


class PrototypeParityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'prototype.sqlite3'
        self.store = service.initialize(self.path)
        self.officer = copy.deepcopy(service.IDENTITIES['officer'])
        self.reviewer = copy.deepcopy(service.IDENTITIES['reviewer'])

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self, name, rid, payload=None, actor=None, revision=None, key=None, iid=IID):
        resource = self.store.lookup(rid)[1]
        return service.command(self.store, actor or self.officer, {'command': name, 'resourceId': rid, 'institutionId': iid, 'payload': payload or {}}, revision if revision is not None else resource['revision'] if resource else 0, key or uid('parity-command'))

    def make_signal(self, suffix):
        source = copy.deepcopy(self.store.get('Signal', 'SIG-00060'))
        rid = 'SIG-parity-' + suffix
        for key in ('id', 'revision', 'institutionId'):
            source.pop(key, None)
        source.update(signal_id=rid, status='new')
        self.store.create('Signal', rid, IID, source, immutable=True)
        return self.store.create('SignalState', 'SSTATE-' + rid, IID, {'signalId': rid, 'status': 'new', 'ownerId': 'officer', 'decideBy': '2026-12-20'})

    def generate(self, rid=None, ids=None):
        return self.command('signalSummary.generate', rid or uid('SUM'), {'signalIds': ids or ['SIG-00060', 'SIG-00062', 'SIG-00064'], 'periodStart': '2026-12-07', 'periodEnd': '2026-12-13'})

    def test_additive_import_is_idempotent_and_never_rewrites_existing_user_or_immutable_records(self):
        source = self.store.get('Signal', 'SIG-00060')
        approved = self.store.get('AssessmentVersion', 'ASV-' + IID + '-baseline')
        state = self.command('signal.decide', 'SSTATE-SIG-00060', {'decisionType': 'dismiss', 'reason': 'Explicit synthetic dismissal with evidence.'})
        original_marker = self.store.setting(prototype.IMPORT_KEY)
        counts = self.store.conn.execute('SELECT count(*) FROM resources').fetchone()[0]
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual(source, self.store.get('Signal', source['id']))
        self.assertEqual(approved, self.store.get('AssessmentVersion', approved['id']))
        self.assertEqual(state, self.store.get('SignalState', state['id']))
        self.assertEqual(original_marker, self.store.setting(prototype.IMPORT_KEY))
        self.assertEqual(counts, self.store.conn.execute('SELECT count(*) FROM resources').fetchone()[0])
        self.assertEqual(prototype.BASELINE, original_marker['baselineCommit'])

    def test_missing_record_import_preserves_preexisting_work_without_reseeding(self):
        path = pathlib.Path(self.temp.name) / 'previous-workspace.sqlite3'
        store = Store(path)
        fixture = service.fixture()
        with store.transaction():
            evidence.seed(store, fixture)
            indicators.seed(store, fixture)
            workflow.seed(store, fixture)
            concern = store.get('Concern', 'CON-' + IID)
            store.save('Concern', concern['id'], {**concern, 'rationale': 'Existing contributor wording to retain.'})
            store.set_setting('seeded', {'fixture': 'synthetic-v1'})
        before_concern = store.get('Concern', concern['id'])
        before_signal = store.get('Signal', 'SIG-00060')
        before_versions = store.list('AssessmentVersion', IID)
        store.close()
        migrated = service.initialize(path)
        self.assertEqual(before_concern, migrated.get('Concern', concern['id']))
        self.assertEqual(before_signal, migrated.get('Signal', 'SIG-00060'))
        self.assertEqual(before_versions, migrated.list('AssessmentVersion', IID))
        self.assertTrue(migrated.list('InformationRequest', IID))
        self.assertTrue(migrated.list('SignalDecision', IID))
        migrated.close()

    def test_original_queue_source_trace_and_unavailable_evidence_metadata_are_honest(self):
        data = service.workspace(self.store, self.officer, {'institution': IID, 'period': '2026Q3'})['prototype']
        self.assertEqual({s['status'] for s in data['signals']}, {'new', 'decided'})
        indicator = next(s for s in data['signals'] if s['id'] == 'SIG-00060')
        self.assertEqual(indicator['context']['indicator']['value'], 0.068)
        self.assertEqual(indicator['context']['indicator']['definition']['code'], 'NPL_RATIO')
        self.assertEqual(indicator['context']['rule']['id'], 'THR-NPL_RATIO-SS2-v1')
        self.assertEqual(indicator['context']['submission']['institutionId'], IID)
        news = next(s for s in data['signals'] if s['id'] == 'SIG-00062')['context']['news']
        self.assertEqual(len(news), 4)
        self.assertTrue(all(row['institutionId'] == IID for row in news))
        self.assertTrue(data['legacyEvidence'])
        self.assertTrue(all(row['contentAvailable'] is False for row in data['legacyEvidence']))
        self.assertTrue(any(row['supportsFindingIds'] for row in data['legacyEvidence']))
        self.assertTrue(all(r['acceptedCount'] == 0 for r in data['requests']))

    def test_portfolio_signal_and_summary_queues_filter_only_authorized_banks_with_real_counts(self):
        data = service.workspace(self.store, self.officer, {'institution': 'INS-0011', 'period': '2026Q3'})['prototype']
        self.assertEqual({row['institutionId'] for row in data['signalQueue']}, set(self.officer['institutions']))
        self.assertTrue(all(row['institutionName'] and row['stateId'] for row in data['signalQueue']))
        summary = next(row for row in data['summaryQueue'] if row['id'] == 'AIS-0007-2026W50')
        self.assertEqual(summary['lineCount'], 3)
        self.assertEqual(data['summaries'], [])
        filtered = service.workspace(self.store, self.officer, {'institution': IID, 'signalInstitution': IID})['prototype']
        self.assertTrue(filtered['signalQueue'])
        self.assertEqual({row['institutionId'] for row in filtered['signalQueue']}, {IID})
        with self.assertRaises(DomainError) as error:
            service.workspace(self.store, self.officer, {'institution': IID, 'signalInstitution': 'INS-0001'})
        self.assertEqual(error.exception.status, 403)
        signal = next(row for row in filtered['signals'] if row['id'] == 'SIG-00060')
        self.assertEqual(signal['context']['rule']['actionOnBreach'], 'enhanced_monitoring')
        self.assertEqual(signal['context']['rule']['decideWithinDays'], 5)
        activities = filtered['activities']
        self.assertTrue(any(row['sourceFindingCount'] > 0 for row in activities))
        restricted = service.workspace(self.store, service.IDENTITIES['restricted'], {'institution': 'INS-0001'})['prototype']
        expected = {row['signal_id'] for row in service.fixture()['tables']['Signal'] if row['institution_id'] == 'INS-0001'}
        self.assertEqual({row['id'] for row in restricted['signalQueue']}, expected)
        self.assertTrue(all(row['institutionId'] == 'INS-0001' for row in restricted['signalQueue']))
        self.assertFalse(restricted['summaryQueue'])

    def test_exact_legacy_signal_and_summary_links_resolve_only_permitted_owners(self):
        sid = 'SIG-parity-legacy-bank11'
        self.store.create('Signal', sid, 'INS-0011', {'signal_id': sid, 'institution_id': 'INS-0011', 'source': 'supervisor', 'title': 'Synthetic bank 11 source for legacy links', 'detail': 'Isolated fixture only.', 'severity': 'low', 'status': 'new', 'detected_at': '2026-12-12T01:00:00Z', 'indicator_value_id': None, 'news_ids': [], 'source_payload': {'synthetic': True}}, immutable=True)
        self.store.create('SignalState', 'SSTATE-' + sid, 'INS-0011', {'signalId': sid, 'status': 'new', 'ownerId': 'officer'})
        summary = self.command('signalSummary.generate', 'AIS-parity-legacy-bank11', {'signalIds': [sid], 'periodStart': '2026-12-07', 'periodEnd': '2026-12-13'}, iid='INS-0011')
        for key, rid in [('sig', 'SIG-00001'), ('signal', sid), ('s', summary['id']), ('summary', summary['id'])]:
            with self.subTest(alias=key):
                resolved = service.workspace(self.store, self.officer, {'institution': IID, 'period': '2026Q3', 'resolvePrototypeContext': '1', key: rid})
                self.assertEqual(resolved['institution']['institution_id'], 'INS-0011')
                self.assertTrue(all(row['institutionId'] == 'INS-0011' for row in resolved['prototype']['signals']))
                if key in {'s', 'summary'}:
                    self.assertIn(summary['id'], {row['id'] for row in resolved['prototype']['summaries']})
                with self.assertRaises(DomainError) as error:
                    service.workspace(self.store, service.IDENTITIES['restricted'], {'institution': 'INS-0001', 'resolvePrototypeContext': '1', key: rid})
                self.assertEqual(error.exception.status, 403)
                with self.assertRaises(DomainError) as error:
                    service.workspace(self.store, self.officer, {'institution': IID, key: rid})
                self.assertEqual(error.exception.status, 422)
                self.assertEqual(error.exception.code, 'CONTEXT_MISMATCH')
        for rid in ('SIG-nonexistent', 'RFI-00019'):
            with self.assertRaises(DomainError) as error:
                service.workspace(self.store, self.officer, {'institution': IID, 'resolvePrototypeContext': '1', 'sig': rid})
            self.assertEqual(error.exception.status, 404)

    def test_every_original_signal_decision_is_persistent_and_does_not_change_assessments_or_authorize_actions(self):
        assessment = self.store.get('Assessment', 'ASM-' + IID)
        actions_before = self.store.list('Action', IID)
        for decision in sorted(prototype.DECISIONS):
            with self.subTest(decision=decision):
                state = self.make_signal(decision)
                payload = {'decisionType': decision, 'reason': 'Synthetic officer judgment: ' + decision, 'followUpDue': '2026-12-21'}
                if decision == 'propose_examination':
                    payload['plannedQuarter'] = '2027Q2'
                changed = self.command('signal.decide', state['id'], payload)
                records = [r for r in self.store.list('SignalDecision', IID) if r.get('signalId') == state['signalId']]
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]['decisionType'], decision)
                self.assertEqual(changed['status'], 'escalated' if decision == 'escalate_to_rmod' else 'decided')
                if decision == 'log_event':
                    self.assertEqual(self.store.get('TicklerEntry', records[0]['ticklerId'])['sourceRef'], state['signalId'])
                if decision == 'propose_examination':
                    activity = self.store.get('SupervisoryActivity', records[0]['activityId'])
                    self.assertEqual(activity['status'], 'proposed')
                    self.assertIn('Proposal only', activity['authorityStatus'])
        self.assertEqual(assessment, self.store.get('Assessment', assessment['id']))
        self.assertEqual(actions_before, self.store.list('Action', IID))

    def test_signal_start_review_stale_reason_and_terminal_guards(self):
        state = self.make_signal('guards')
        reviewing = self.command('signal.startReview', state['id'])
        self.assertEqual(reviewing['status'], 'in_review')
        with self.assertRaises(DomainError) as error:
            self.command('signal.decide', state['id'], {'decisionType': 'dismiss', 'reason': 'Stale attempt'}, revision=state['revision'])
        self.assertEqual(error.exception.code, 'STALE_RESOURCE')
        with self.assertRaises(DomainError):
            self.command('signal.decide', state['id'], {'decisionType': 'dismiss', 'reason': ''})
        self.assertEqual(reviewing, self.store.get('SignalState', state['id']))
        self.command('signal.decide', state['id'], {'decisionType': 'dismiss', 'reason': 'Explicit dismissal.'})
        with self.assertRaises(DomainError) as error:
            self.command('signal.startReview', state['id'])
        self.assertEqual(error.exception.code, 'INVALID_TRANSITION')

    def test_simultaneous_signal_retry_has_one_decision_and_tickler(self):
        state = self.make_signal('concurrent')
        body = {'command': 'signal.decide', 'resourceId': state['id'], 'institutionId': IID, 'payload': {'decisionType': 'log_event', 'reason': 'One retryable logged event'}}
        def submit():
            store = Store(self.path)
            try:
                return service.command(store, self.officer, body, state['revision'], 'same-signal-command-key')
            finally:
                store.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: submit(), range(4)))
        self.assertEqual(len({json.dumps(result, sort_keys=True) for result in results}), 1)
        self.assertEqual(len([r for r in self.store.list('SignalDecision', IID) if r.get('signalId') == state['signalId']]), 1)
        self.assertEqual(len([r for r in self.store.list('TicklerEntry', IID) if r.get('sourceRef') == state['signalId']]), 1)
        changed = copy.deepcopy(body)
        changed['payload']['reason'] = 'Mismatched key payload'
        with self.assertRaises(DomainError) as error:
            service.command(self.store, self.officer, changed, state['revision'], 'same-signal-command-key')
        self.assertEqual(error.exception.code, 'IDEMPOTENCY_MISMATCH')

    def test_manual_request_dispatch_receipt_and_acceptance_have_distinct_authorized_states(self):
        request = self.command('request.create', uid('RFI'), {'item': 'Synthetic offsite portfolio return', 'dueDate': '2026-12-10', 'channel': 'existing_channel'})
        self.assertIsNone(request['activityId'])
        with self.assertRaises(DomainError):
            self.command('request.receive', request['id'], {'evidenceVersionIds': ['EVDV-' + IID + '-1'], 'reason': 'Not yet dispatched'})
        self.command('request.issue', request['id'], {'mode': 'simulated', 'dispatchReference': 'SIM-OFFSITE-RFI', 'reason': 'Record a local simulation only'})
        pending = service.workspace(self.store, self.officer, {'institution': IID})['prototype']['requests']
        self.assertTrue(next(r for r in pending if r['id'] == request['id'])['isOverdue'])
        received = self.command('request.receive', request['id'], {'evidenceVersionIds': ['EVDV-' + IID + '-1'], 'complete': False, 'reason': 'Partial material received'})
        self.assertEqual(received['status'], 'partially_received')
        assessed = self.command('request.assess', request['id'], {'acceptedEvidenceVersionIds': ['EVDV-' + IID + '-1'], 'reason': 'This partial evidence is adequate'}, actor=self.reviewer)
        self.assertEqual(assessed['status'], 'under_review')
        self.assertFalse(assessed['receiptComplete'])
        self.command('request.receive', request['id'], {'evidenceVersionIds': ['EVDV-' + IID + '-1'], 'complete': True, 'reason': 'Confirmed complete response receipt'})
        accepted = self.command('request.assess', request['id'], {'acceptedEvidenceVersionIds': ['EVDV-' + IID + '-1'], 'reason': 'Complete requested evidence is adequate'}, actor=self.reviewer)
        self.assertEqual(accepted['status'], 'accepted')
        self.assertTrue(self.store.list('InformationRequestReceipt', IID))
        self.assertTrue(self.store.list('InformationRequestAssessment', IID))
        self.assertEqual(self.store.list('Action', IID), [])
        self.assertEqual(self.store.get('Concern', 'CON-' + IID)['status'], 'investigating')

    def test_request_evidence_relationship_and_role_failures_leave_no_partial_receipts(self):
        request = self.command('request.create', uid('RFI'), {'item': 'Synthetic request'})
        self.command('request.issue', request['id'], {'mode': 'recorded', 'dispatchReference': 'EXISTING-SYNTHETIC-REFERENCE', 'reason': 'Existing external reference recorded; nothing sent'})
        before = self.store.get('InformationRequest', request['id'])
        with self.assertRaises(DomainError) as error:
            self.command('request.receive', request['id'], {'evidenceVersionIds': ['EVDV-INS-0011-1'], 'reason': 'Wrong institution evidence'})
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(before, self.store.get('InformationRequest', request['id']))
        self.assertFalse([r for r in self.store.list('InformationRequestReceipt', IID) if r['requestId'] == request['id']])
        with self.assertRaises(DomainError):
            self.command('request.assess', request['id'], {'acceptedEvidenceVersionIds': [], 'reason': 'Officer must not perform independent acceptance'})
        with self.assertRaises(DomainError):
            self.command('request.create', uid('RFI'), {'item': 'Invalid linked activity', 'activityId': 'ACT-0011-2026-EX'})

    def test_signal_summary_is_separate_versioned_cited_simulation_and_manual_approval_writes_tickler_once(self):
        before_assessment = self.store.get('Assessment', 'ASM-' + IID)
        before_runs = self.store.list('GenerationRun', IID)
        summary = self.generate()
        version = self.store.get('SignalSummaryVersion', summary['currentVersionId'])
        self.assertTrue(version['simulated'])
        self.assertIsNone(version['model'])
        self.assertEqual(len(version['lines']), 3)
        self.assertTrue(all(line['signalId'] and line['sourceLabel'] and line['sourceDate'] and line['sourceHash'] for line in version['lines']))
        self.assertTrue(all(entry['context'] for entry in version['signalManifest']))
        approved = self.command('signalSummary.review', summary['id'], {'versionId': version['id'], 'decision': 'approved', 'reason': 'Officer reviewed the cited synthetic signal summary.'})
        self.assertEqual(approved['approvedVersionId'], version['id'])
        tickler = self.store.get('TicklerEntry', approved['ticklerId'])
        self.assertEqual(tickler['summaryVersionId'], version['id'])
        self.assertEqual(before_assessment, self.store.get('Assessment', before_assessment['id']))
        self.assertEqual(before_runs, self.store.list('GenerationRun', IID))
        self.assertTrue(all(self.store.get('SignalState', 'SSTATE-' + sid)['status'] == 'new' for sid in ['SIG-00060', 'SIG-00062', 'SIG-00064']))
        with self.assertRaises(DomainError) as error:
            self.command('signalSummary.review', summary['id'], {'versionId': version['id'], 'decision': 'approved', 'reason': 'Repeated decision'})
        self.assertEqual(error.exception.code, 'INVALID_TRANSITION')

    def test_edited_summary_review_binds_new_immutable_wording_and_rejection_has_no_tickler(self):
        summary = self.generate()
        original = self.store.get('SignalSummaryVersion', summary['currentVersionId'])
        approved = self.command('signalSummary.review', summary['id'], {'versionId': original['id'], 'decision': 'approved', 'reason': 'Reviewed and edited wording', 'editedText': 'Human-reviewed synthetic wording tied to the preserved signal citations.'}, actor=self.reviewer)
        self.assertEqual(approved['status'], 'edited_and_approved')
        self.assertNotEqual(approved['approvedVersionId'], original['id'])
        self.assertEqual(original, self.store.get('SignalSummaryVersion', original['id']))
        review = next(r for r in self.store.list('SignalSummaryReview', IID) if r['summaryId'] == summary['id'])
        self.assertEqual(review['versionId'], approved['approvedVersionId'])
        self.assertEqual(review['reviewedDisplayedVersionId'], original['id'])
        rejected = self.generate()
        rejected = self.command('signalSummary.review', rejected['id'], {'versionId': rejected['currentVersionId'], 'decision': 'rejected', 'reason': 'Sources do not support adoption.'})
        self.assertEqual(rejected['status'], 'rejected')
        self.assertNotIn('ticklerId', rejected)

    def test_summary_week_scope_exact_version_and_identity_replay_guards(self):
        with self.assertRaises(DomainError):
            self.generate(ids=['SIG-00027'])
        with self.assertRaises(DomainError):
            self.generate(ids=['SIG-00001'])
        summary = self.generate()
        with self.assertRaises(DomainError) as error:
            self.command('signalSummary.review', summary['id'], {'versionId': 'SSV-wrong', 'decision': 'approved', 'reason': 'Wrong exact content'})
        self.assertEqual(error.exception.code, 'EXACT_VERSION_MISMATCH')
        for query in [{'signal': 'SIG-00001'}, {'request': 'RFI-00001'}, {'summary': 'AIS-0008-2026W50'}]:
            with self.assertRaises(DomainError):
                service.workspace(self.store, self.officer, {'institution': IID, **query})
        body = {'command': 'signalSummary.review', 'resourceId': summary['id'], 'institutionId': IID, 'payload': {'versionId': summary['currentVersionId'], 'decision': 'rejected', 'reason': 'Explicit rejection'}}
        service.command(self.store, self.officer, body, summary['revision'], 'summary-review-replay')
        denied_role = {**self.officer, 'role': 'unconfigured-role'}
        with self.assertRaises(DomainError) as error:
            service.command(self.store, denied_role, body, summary['revision'], 'summary-review-replay')
        self.assertEqual(error.exception.status, 403)
        revoked = {**self.officer, 'institutions': ['INS-0011']}
        with self.assertRaises(DomainError) as error:
            service.command(self.store, revoked, body, summary['revision'], 'summary-review-replay')
        self.assertEqual(error.exception.status, 403)


if __name__ == '__main__':
    unittest.main()
