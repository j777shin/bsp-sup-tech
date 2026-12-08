"""Server boundary, persistence and compatibility for controlled RAM updates."""
import concurrent.futures
import copy
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from app.backend import service, workflow, ram_application, case_brief
from app.backend.core import Store, DomainError, uid

IID, AID = 'INS-0007', 'ASM-INS-0007'


class RAMApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'ram.sqlite3'
        self.store = service.initialize(self.path)
        self.officer, self.reviewer = (copy.deepcopy(service.IDENTITIES[x]) for x in ('officer', 'reviewer'))
        self.query = {'institution': IID, 'period': '2026Q3', 'assessment': AID}
        self.original = self.store.get('Assessment', AID)['approvedVersionId']

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self, name, payload=None, actor=None, revision=None, key=None, rid=AID):
        row = self.store.lookup(rid)[1]
        return service.command(self.store, actor or self.officer,
                               {'command': name, 'resourceId': rid, 'institutionId': IID, 'payload': payload or {}},
                               row['revision'] if revision is None else revision, key or uid('command'))

    def approve(self):
        assessment = self.store.get('Assessment', AID)
        draft = self.store.get('AssessmentDraft', assessment['currentDraftId'])
        sections = copy.deepcopy(draft['sections'])
        for section in sections:
            section['state'] = 'carried_forward_reviewed'
        sections[0].update(state='updated', rationale='Explicit revised judgment for RAM application.')
        self.command('assessment.save', {'sections': sections})
        submitted = self.command('assessment.submit')
        review = self.store.get('Review', submitted['activeReviewId'])
        return self.command('assessment.review', {'versionId': review['versionId'], 'decision': 'approved',
                                                 'reason': 'Exact submitted content reviewed.'}, self.reviewer)

    def payload(self):
        a = self.store.get('Assessment', AID)
        version = self.store.get('AssessmentVersion', a['approvedVersionId'])
        return {'versionId': version['id'], 'contentHash': version['contentHash'],
                'reason': 'Compared the exact approved version and sources with the applied RAM.'}

    def assert_rejected(self, code, fn):
        before = self.store.get('Assessment', AID)
        counts = [self.store.conn.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                  for table in ('resources', 'audit', 'outbox', 'commands')]
        with self.assertRaises(DomainError) as error:
            fn()
        self.assertEqual(code, error.exception.code)
        self.assertEqual(before, self.store.get('Assessment', AID))
        self.assertEqual(counts, [self.store.conn.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]
                                  for table in ('resources', 'audit', 'outbox', 'commands')])

    def test_approval_does_not_apply_and_application_binds_exact_immutable_history(self):
        original = self.store.get('AssessmentVersion', self.original)
        approved = self.approve()
        self.assertEqual(self.original, approved['appliedRAMVersionId'])
        self.assertNotEqual(self.original, approved['approvedVersionId'])
        self.assertEqual([], self.store.list('RAMApplication', IID))
        state = service.workspace(self.store, self.reviewer, self.query)['ramApplication']
        self.assertTrue(state['pending'] and state['canApply'])
        applied = self.command('assessment.applyRAM', self.payload(), self.reviewer)
        receipt = self.store.get('RAMApplication', applied['lastRAMApplicationId'])
        self.assertEqual(approved['approvedVersionId'], applied['appliedRAMVersionId'])
        self.assertEqual(self.original, receipt['oldVersionId'])
        self.assertEqual(original['contentHash'], receipt['oldContentHash'])
        self.assertEqual(self.reviewer['id'], receipt['appliedBy'])
        self.assertEqual(receipt['newContentHash'], receipt['approval']['contentHash'])
        self.assertEqual(1, len(receipt['sectionChanges']))
        self.assertNotEqual(receipt['sectionChanges'][0]['before']['rationale'], receipt['sectionChanges'][0]['after']['rationale'])
        self.assertTrue(receipt['evidenceManifest'][0]['locators'])
        self.assertEqual(original, self.store.get('AssessmentVersion', self.original))
        self.assert_rejected('IMMUTABLE_RESOURCE', lambda: self.store.save('RAMApplication', receipt['id'], {'reason': 'tamper'}))

    def test_wrong_version_hash_revision_and_role_fail_without_partial_writes(self):
        self.approve()
        payload = self.payload()
        self.assert_rejected('FORBIDDEN', lambda: self.command('assessment.applyRAM', payload))
        self.assert_rejected('FORBIDDEN', lambda: self.command('assessment.applyRAM', payload, service.IDENTITIES['restricted']))
        self.assert_rejected('EXACT_VERSION_MISMATCH', lambda: self.command('assessment.applyRAM', {**payload, 'versionId': self.original}, self.reviewer))
        self.assert_rejected('EXACT_VERSION_MISMATCH', lambda: self.command('assessment.applyRAM', {**payload, 'contentHash': 'wrong'}, self.reviewer))
        self.assert_rejected('STALE_RESOURCE', lambda: self.command('assessment.applyRAM', payload, self.reviewer, revision=1))
        self.assert_rejected('DOMAIN_VALIDATION', lambda: self.command('assessment.applyRAM', {**payload, 'reason': ''}, self.reviewer))
        with self.store.transaction():
            with self.assertRaises(DomainError) as error:
                workflow.handle(self.store, self.officer, 'assessment.applyRAM', AID, IID, payload)
            self.assertEqual('FORBIDDEN', error.exception.code)

    def test_concurrent_original_retry_creates_one_receipt_and_rechecks_scope(self):
        approved = self.approve()
        body = {'command': 'assessment.applyRAM', 'resourceId': AID, 'institutionId': IID, 'payload': self.payload()}
        def submit():
            store = Store(self.path)
            try:
                return service.command(store, self.reviewer, body, approved['revision'], 'ram-concurrent-retry')
            finally:
                store.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda _: submit(), range(3)))
        self.assertTrue(all(r == results[0] for r in results))
        self.assertEqual(1, len(self.store.list('RAMApplication', IID)))
        self.assertEqual(1, self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='assessment.applyRAM'").fetchone()[0])
        self.assert_rejected('INVALID_TRANSITION', lambda: self.command('assessment.applyRAM', body['payload'], self.reviewer))
        revoked = {**self.reviewer, 'institutions': ['INS-0011']}
        self.assert_rejected('FORBIDDEN', lambda: service.command(self.store, revoked, body, approved['revision'], 'ram-concurrent-retry'))
        self.assert_rejected('IDEMPOTENCY_MISMATCH', lambda: service.command(self.store, self.reviewer, {**body, 'payload': {**body['payload'], 'reason': 'different'}}, approved['revision'], 'ram-concurrent-retry'))

    def test_corrected_evidence_blocks_application_without_rewriting_approval(self):
        approved = self.approve()
        payload = self.payload()
        version = self.store.get('AssessmentVersion', approved['approvedVersionId'])
        source = self.store.get('EvidenceVersion', version['evidenceManifest'][0]['versionId'])
        self.command('evidence.correct', {'version': 'corrected-ram', 'content': source['content']+'\nCorrected source.',
                                          'qualityStatus': 'verified', 'reason': 'Source correction after approval.'}, rid=source['documentId'])
        self.assert_rejected('SOURCE_VERSION_CHANGED', lambda: self.command('assessment.applyRAM', payload, self.reviewer))
        state = service.workspace(self.store, self.reviewer, self.query)['ramApplication']
        self.assertTrue(state['pending'])
        self.assertFalse(state['canApply'])
        self.assertEqual('SOURCE_VERSION_CHANGED', state['blockingCode'])
        self.assertEqual(version, self.store.get('AssessmentVersion', version['id']))

    def test_restart_preserves_legacy_baseline_then_both_identities_and_receipt(self):
        before = self.store.get('Assessment', AID)
        immutable = self.store.get('AssessmentVersion', self.original)
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual(before, self.store.get('Assessment', AID))
        self.assertEqual(self.original, ram_application.read(self.store, before)['appliedVersionId'])
        self.assertTrue(ram_application.read(self.store, before)['legacyBaseline'])
        approved = self.approve()
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual(self.original, ram_application.read(self.store, approved)['appliedVersionId'])
        applied = self.command('assessment.applyRAM', self.payload(), self.reviewer)
        receipt = self.store.get('RAMApplication', applied['lastRAMApplicationId'])
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual(applied, self.store.get('Assessment', AID))
        self.assertEqual(receipt, self.store.get('RAMApplication', receipt['id']))
        self.assertEqual(immutable, self.store.get('AssessmentVersion', self.original))

    def test_transaction_failure_rolls_back_application_pointer_audit_and_receipt(self):
        self.approve()
        before = self.store.get('Assessment', AID)
        with patch.object(self.store, 'outbox', side_effect=RuntimeError('synthetic storage failure')):
            with self.assertRaises(RuntimeError):
                self.command('assessment.applyRAM', self.payload(), self.reviewer)
        self.assertEqual(before, self.store.get('Assessment', AID))
        self.assertEqual([], self.store.list('RAMApplication', IID))
        self.assertEqual(0, self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='assessment.applyRAM'").fetchone()[0])

    def test_two_approvals_preserve_original_ram_and_only_latest_can_apply(self):
        first = self.approve()
        first_payload = self.payload()
        self.command('assessment.start')
        second = self.approve()
        self.assertNotEqual(first['approvedVersionId'], second['approvedVersionId'])
        self.assertEqual(self.original, second['appliedRAMVersionId'])
        self.assert_rejected('EXACT_VERSION_MISMATCH', lambda: self.command('assessment.applyRAM', first_payload, self.reviewer))
        applied = self.command('assessment.applyRAM', self.payload(), self.reviewer)
        receipt = self.store.get('RAMApplication', applied['lastRAMApplicationId'])
        self.assertEqual(self.original, receipt['oldVersionId'])
        self.assertEqual(second['approvedVersionId'], receipt['newVersionId'])

    def test_state_only_changes_are_compared_and_retained_in_application_receipts(self):
        target_id = self.store.get('AssessmentVersion', self.original)['sections'][0]['id']
        for new_state in ('not_applicable', 'evidence_missing', 'updated'):
            with self.subTest(new_state=new_state):
                assessment = self.store.get('Assessment', AID)
                before = self.store.get('AssessmentVersion', ram_application.applied_version_id(assessment))
                previous = {s['id']: s for s in before['sections']}
                if not assessment.get('currentDraftId'):
                    assessment = self.command('assessment.start')
                draft = self.store.get('AssessmentDraft', assessment['currentDraftId'])
                sections = copy.deepcopy(draft['sections'])
                for section in sections:
                    state = previous[section['id']]['state']
                    section['state'] = 'carried_forward_reviewed' if state == 'updated' else state
                    if section['id'] == target_id:
                        section['state'] = new_state
                self.command('assessment.save', {'sections': sections})
                submitted = self.command('assessment.submit')
                approved = self.command('assessment.review', {'versionId': submitted['lastSubmittedVersionId'],
                    'decision': 'approved', 'reason': 'Reviewed the changed applicability or evidence state.'}, self.reviewer)
                data = service.workspace(self.store, self.reviewer, self.query)
                changes = data['ramApplication']['sectionChanges']
                self.assertEqual([target_id], [change['sectionId'] for change in changes])
                self.assertEqual(previous[target_id]['state'], changes[0]['before']['state'])
                self.assertEqual(new_state, changes[0]['after']['state'])
                self.assertEqual(changes[0]['before']['rationale'], changes[0]['after']['rationale'])
                self.assertEqual(changes[0]['before']['evidenceVersionIds'], changes[0]['after']['evidenceVersionIds'])
                applied = self.command('assessment.applyRAM', self.payload(), self.reviewer)
                receipt = self.store.get('RAMApplication', applied['lastRAMApplicationId'])
                self.assertEqual(changes, receipt['sectionChanges'])
                self.assertEqual(approved['approvedVersionId'], applied['appliedRAMVersionId'])
                self.assertEqual(before, self.store.get('AssessmentVersion', before['id']))
                self.store.close()
                self.store = service.initialize(self.path)
                self.assertEqual(receipt, self.store.get('RAMApplication', receipt['id']))

    def test_unchanged_assessed_content_does_not_count_carry_forward_bookkeeping_as_a_ram_change(self):
        self.approve()
        self.command('assessment.applyRAM', self.payload(), self.reviewer)
        assessment = self.command('assessment.start')
        draft = self.store.get('AssessmentDraft', assessment['currentDraftId'])
        sections = copy.deepcopy(draft['sections'])
        for section in sections:
            section['state'] = 'carried_forward_reviewed'
        self.command('assessment.save', {'sections': sections})
        submitted = self.command('assessment.submit')
        self.command('assessment.review', {'versionId': submitted['lastSubmittedVersionId'], 'decision': 'approved',
            'reason': 'Unchanged assessed content was explicitly carried forward.'}, self.reviewer)
        self.assertEqual([], service.workspace(self.store, self.reviewer, self.query)['ramApplication']['sectionChanges'])

    def test_case_brief_and_workspace_distinguish_pending_applied_and_receipt(self):
        approved = self.approve()
        data = service.workspace(self.store, self.reviewer, self.query)
        html = case_brief.render(data, self.query)
        self.assertIn('Approved assessment awaiting RAM application', html)
        self.assertIn(self.original, html)
        self.assertIn(approved['approvedVersionId'], html)
        applied_html = case_brief.render(data, {**self.query, 'view': 'ram'})
        self.assertIn('The selected record is the applied RAM', applied_html)
        applied = self.command('assessment.applyRAM', self.payload(), self.reviewer)
        data = service.workspace(self.store, self.reviewer, self.query)
        self.assertFalse(data['ramApplication']['pending'])
        self.assertIn(applied['lastRAMApplicationId'], case_brief.render(data, self.query))
        # Selected assessment boundaries also filter the new receipt kind.
        with self.store.transaction():
            self.store.create('RAMApplication', 'RAMAPP-other-case', IID, {'assessmentId': 'ASM-other', 'reason': 'OTHER CASE PRIVATE'}, immutable=True)
        data = service.workspace(self.store, self.reviewer, self.query)
        self.assertNotIn('RAMAPP-other-case', str(data['resources']['RAMApplication']))
        self.assertNotIn('OTHER CASE PRIVATE', case_brief.render(data, self.query))
