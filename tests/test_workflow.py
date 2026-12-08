"""Domain integration tests against isolated transactional SQLite storage."""
import copy
import json
import pathlib
import tempfile
import unittest

from app.backend.core import Store, DomainError, digest
from app.backend import evidence, workflow

IID = 'INS-0007'
AID = 'ASM-' + IID
FID = 'FNG-' + IID
CID = 'CON-' + IID
EVID = 'EVDV-' + IID + '-1'
OFFICER = {'id': 'officer', 'role': 'officer', 'institutions': [IID]}
REVIEWER = {'id': 'reviewer', 'role': 'reviewer', 'institutions': [IID]}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'isolated.sqlite3'
        self.store = Store(self.path)
        fixture = json.loads(pathlib.Path('synthetic/output/dsp_synthetic_data.json').read_text())
        with self.store.transaction():
            evidence.seed(self.store, fixture)
            workflow.seed(self.store, fixture)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self, command, payload=None, rid=AID, actor=OFFICER):
        with self.store.transaction():
            return workflow.handle(self.store, actor, command, rid, IID, payload or {})

    def assert_error(self, code, fn):
        with self.assertRaises(DomainError) as error:
            fn()
        self.assertEqual(code, error.exception.code)

    def draft(self):
        assessment = self.store.get('Assessment', AID)
        return self.store.get('AssessmentDraft', assessment['currentDraftId'])

    def reviewed_sections(self):
        sections = copy.deepcopy(self.draft()['sections'])
        for section in sections:
            section['state'] = 'carried_forward_reviewed'
        return sections

    def submit(self):
        self.command('assessment.save', {'sections': self.reviewed_sections()})
        assessment = self.command('assessment.submit')
        review = self.store.get('Review', assessment['activeReviewId'])
        return assessment, review

    def propose(self, items=1):
        return self.command('action.propose', {'concernId': CID, 'findingVersionId': self.store.get('Finding', FID)['approvedVersionId'], 'terms': 'Supply a verified portfolio return and correct monitoring.', 'deadline': '2026-12-10', 'requiredItems': [{'id': 'item-' + str(n), 'label': 'Requested evidence ' + str(n)} for n in range(items)], 'commitments': [{'id': 'commit-1', 'label': 'Verify corrected monitoring', 'required': True, 'deadline': '2026-12-10'}]}, rid='ACT-test')

    def issue(self, items=1):
        action = self.propose(items)
        self.command('action.authorize', {'termsHash': action['termsHash'], 'reason': 'Exact terms reviewed.'}, rid=action['id'], actor=REVIEWER)
        return self.command('action.issue', {'mode': 'simulated', 'dispatchReference': 'DEMO-DISPATCH-1', 'reason': 'Local scenario only.'}, rid=action['id'])

    def respond(self, item_ids=('item-0',), claims=('commit-1',)):
        action = self.command('action.respond', {'items': [{'itemId': item_id, 'content': 'Synthetic submitted records.', 'evidenceVersionIds': [EVID]} for item_id in item_ids], 'commitmentClaims': list(claims), 'reason': 'Received synthetic institution response.'}, rid='ACT-test')
        return action['responseIds'][-1]

    def assess(self, response_id, accepted_ids=('item-0',)):
        response = self.store.get('Response', response_id)
        return self.command('action.assessResponse', {'responseId': response_id, 'itemAssessments': [{'itemId': i['itemId'], 'accepted': i['itemId'] in accepted_ids, 'reason': 'Explicit adequacy assessment.'} for i in response['items']], 'reason': 'Coverage reviewed against request.'}, rid='ACT-test', actor=REVIEWER)

    def verify(self):
        return self.command('action.verify', {'commitmentId': 'commit-1', 'evidenceVersionIds': [EVID], 'reason': 'Independent evidence-backed verification.'}, rid='ACT-test', actor=REVIEWER)

    def test_full_return_resubmit_exact_approval_journey_survives_restart(self):
        approved_before = self.store.get('Assessment', AID)['approvedVersionId']
        first, review = self.submit()
        submitted = self.store.get('AssessmentVersion', review['versionId'])
        self.assertIsNone(first['currentDraftId'])
        self.assertEqual(approved_before, first['approvedVersionId'])
        returned = self.command('assessment.review', {'decision': 'returned', 'versionId': review['versionId'], 'reason': 'Clarify the credit rationale.'}, actor=REVIEWER)
        self.assertIsNone(returned['activeReviewId'])
        self.assertEqual(review['versionId'], self.draft()['baselineVersionId'])
        self.assertTrue(all(s['state'] == 'carried_forward_pending' for s in self.draft()['sections']))
        sections = self.reviewed_sections()
        sections[0].update(state='updated', rationale='Updated officer judgment after reviewing the cited source.')
        self.command('assessment.save', {'sections': sections})
        second = self.command('assessment.submit')
        second_review = self.store.get('Review', second['activeReviewId'])
        self.assertNotEqual(review['id'], second_review['id'])
        self.assert_error('EXACT_VERSION_MISMATCH', lambda: self.command('assessment.review', {'decision': 'approved', 'versionId': review['versionId'], 'reason': 'Wrong old submission.'}, actor=REVIEWER))
        approved = self.command('assessment.review', {'decision': 'approved', 'versionId': second_review['versionId'], 'reason': 'Exact revised version approved.'}, actor=REVIEWER)
        self.assertEqual(second_review['versionId'], approved['approvedVersionId'])
        self.assertIsNone(approved['activeReviewId'])
        self.assertEqual(submitted, self.store.get('AssessmentVersion', submitted['id']))
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(approved, self.store.get('Assessment', AID))
        action = self.issue()
        response_id = self.respond()
        self.assess(response_id)
        self.verify()
        closed = self.command('action.close', {'reason': 'All commitments verified and required items accepted.', 'nextReviewDate': '2027-03-31'}, rid=action['id'], actor=REVIEWER)
        self.assertEqual('closed', closed['status'])
        self.assertEqual('investigating', self.store.get('Concern', CID)['status'])
        self.assertEqual(1, len(self.store.list('ClosureDecision', IID)))

    def test_carry_forward_is_never_automatic(self):
        self.assert_error('SECTIONS_NOT_REVIEWED', lambda: self.command('assessment.submit'))
        self.assertEqual([], self.store.list('Review', IID))
        self.assertEqual(1, len(self.store.list('AssessmentVersion', IID)))

    def test_open_review_prevents_editable_successor_and_preserves_submitted(self):
        assessment, review = self.submit()
        self.assert_error('INVALID_TRANSITION', lambda: self.command('assessment.start'))
        self.assert_error('INVALID_TRANSITION', lambda: self.command('assessment.save', {'sections': []}))
        self.assertEqual(assessment['lastSubmittedVersionId'], review['versionId'])
        draft = self.store.list('AssessmentDraft', IID)[0]
        self.assertEqual('submitted', draft['status'])

    def test_withdrawal_creates_successor_and_preserves_authoritative_approval(self):
        assessment, review = self.submit()
        next_assessment = self.command('assessment.withdraw', {'reason': 'Officer withdraws for new evidence.'})
        self.assertIsNone(next_assessment['activeReviewId'])
        self.assertEqual(assessment['approvedVersionId'], next_assessment['approvedVersionId'])
        self.assertEqual(review['versionId'], self.draft()['baselineVersionId'])
        self.assertEqual('withdrawn', self.store.get('Review', review['id'])['status'])

    def test_snapshot_is_storage_immutable(self):
        assessment, review = self.submit()
        version = self.store.get('AssessmentVersion', review['versionId'])
        self.assert_error('IMMUTABLE_RESOURCE', lambda: self.store.save('AssessmentVersion', version['id'], {'sections': []}))
        self.assertEqual(version, self.store.get('AssessmentVersion', version['id']))

    def test_new_submission_freezes_demo_method_and_authority_without_rewriting_existing_versions(self):
        historical = self.store.get('AssessmentVersion', self.store.get('Assessment', AID)['approvedVersionId'])
        self.assertNotIn('methodology', historical)
        self.store.close()
        self.store = Store(self.path)
        assessment, review = self.submit()
        version = self.store.get('AssessmentVersion', review['versionId'])
        self.assertEqual(historical, self.store.get('AssessmentVersion', historical['id']))
        self.assertEqual(digest(version['methodology']), review['methodologyHash'])
        self.assertEqual(digest(version['authorityRoute']), review['authorityRouteHash'])
        self.assertIn('Synthetic demonstration', version['methodology']['status'])
        self.assertEqual({section['id'] for section in version['sections']},
                         {mapping['id'] for mapping in version['methodology']['sectionMappings']})
        approved = self.command('assessment.review', {'decision': 'approved', 'versionId': version['id'],
                                'reason': 'Exact content, mapping, methodology and illustrative route reviewed.'}, actor=REVIEWER)
        decision = self.store.get('Review', review['id'])
        self.assertEqual(review['methodologyHash'], decision['reviewedMethodologyHash'])
        self.assertEqual(review['authorityRouteHash'], decision['reviewedAuthorityRouteHash'])
        self.assertEqual(version['id'], approved['approvedVersionId'])
        audit = self.store.conn.execute("SELECT details FROM audit WHERE action='assessment.review' ORDER BY sequence DESC LIMIT 1").fetchone()
        self.assertEqual(review['methodologyHash'], json.loads(audit['details'])['reviewedMethodologyHash'])
        self.assertEqual(historical, self.store.get('AssessmentVersion', historical['id']))

    def test_unauthorized_decisions_fail_without_partial_audit(self):
        assessment, review = self.submit()
        count = self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0]
        self.assert_error('FORBIDDEN', lambda: self.command('assessment.review', {'decision': 'approved', 'versionId': review['versionId'], 'reason': 'Self approval attempt.'}))
        self.assertEqual(count, self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0])
        self.assertEqual(assessment, self.store.get('Assessment', AID))

    def test_finding_wording_has_separate_exact_approval(self):
        old_finding = self.store.get('Finding', FID)
        current = self.command('finding.save', {'title': 'Revised finding', 'wording': 'Updated wording requiring its own review.', 'evidenceVersionIds': [EVID]}, rid=FID)
        self.assertNotEqual(old_finding['approvedVersionId'], current['currentVersionId'])
        assessment, review = self.submit()
        self.command('assessment.review', {'decision': 'approved', 'versionId': review['versionId'], 'reason': 'RAM only.'}, actor=REVIEWER)
        self.assertEqual(old_finding['approvedVersionId'], self.store.get('Finding', FID)['approvedVersionId'])
        self.assert_error('EXACT_VERSION_MISMATCH', lambda: self.command('finding.approve', {'versionId': old_finding['approvedVersionId'], 'reason': 'Stale wording.'}, rid=FID, actor=REVIEWER))
        approved = self.command('finding.approve', {'versionId': current['currentVersionId'], 'reason': 'Exact revised wording reviewed.'}, rid=FID, actor=REVIEWER)
        self.assertEqual(current['currentVersionId'], approved['approvedVersionId'])

    def test_action_authorization_binds_terms_and_issuance_is_separate(self):
        action = self.propose()
        self.assert_error('EXACT_VERSION_MISMATCH', lambda: self.command('action.authorize', {'termsHash': 'wrong', 'reason': 'Review attempt.'}, rid=action['id'], actor=REVIEWER))
        authorized = self.command('action.authorize', {'termsHash': action['termsHash'], 'reason': 'Terms approved.'}, rid=action['id'], actor=REVIEWER)
        self.assertEqual('authorized', authorized['status'])
        self.assertNotIn('issuedAt', authorized)
        self.assert_error('INVALID_TRANSITION', lambda: self.respond())

    def test_partial_receipt_and_self_reported_completion_cannot_close(self):
        self.issue(items=3)
        response_id = self.respond(('item-0', 'item-1'))
        action = self.assess(response_id, ('item-0',))
        self.assertEqual(2, action['responseCoverage']['received'])
        self.assertEqual(1, action['responseCoverage']['accepted'])
        self.assertEqual(3, action['responseCoverage']['required'])
        self.assert_error('UNVERIFIED_COMMITMENTS', lambda: self.command('action.close', {'reason': 'Institution says done.', 'nextReviewDate': '2027-03-31'}, rid='ACT-test', actor=REVIEWER))
        self.assert_error('RESPONSE_NOT_ASSESSED', self.verify)
        self.assess(response_id, ('item-0', 'item-1'))
        self.verify()
        self.assert_error('INCOMPLETE_RESPONSE', lambda: self.command('action.close', {'reason': 'Still missing required items.', 'nextReviewDate': '2027-03-31'}, rid='ACT-test', actor=REVIEWER))
        self.assertEqual([], self.store.list('ClosureDecision', IID))

    def test_verification_requires_assessed_claim_and_evidence(self):
        self.issue()
        self.respond()
        self.assert_error('RESPONSE_NOT_ASSESSED', self.verify)
        self.assess(self.store.get('Action', 'ACT-test')['responseIds'][-1])
        self.assert_error('EVIDENCE_REQUIRED', lambda: self.command('action.verify', {'commitmentId': 'commit-1', 'evidenceVersionIds': [], 'reason': 'No supporting evidence.'}, rid='ACT-test', actor=REVIEWER))
        self.assert_error('FORBIDDEN', lambda: self.command('action.verify', {'commitmentId': 'commit-1', 'evidenceVersionIds': [EVID], 'reason': 'Officer verification attempt.'}, rid='ACT-test'))

    def test_unrelated_assessed_response_cannot_verify_later_completion_claim(self):
        self.issue()
        first_response = self.respond(claims=())
        self.assess(first_response)
        later_claim = self.respond()
        self.assert_error('RESPONSE_NOT_ASSESSED', self.verify)
        self.assess(later_claim)
        self.assertEqual('verified_complete', self.verify()['commitments'][0]['status'])

    def test_original_deadline_and_extension_history_are_retained(self):
        self.issue()
        action = self.command('action.extend', {'commitmentId': 'commit-1', 'deadline': '2026-12-22', 'reason': 'Evidence-based approved extension.'}, rid='ACT-test', actor=REVIEWER)
        commitment = action['commitments'][0]
        self.assertEqual('2026-12-10', commitment['originalDeadline'])
        self.assertEqual('2026-12-10', commitment['deadline'])
        self.assertEqual('2026-12-22', commitment['effectiveDeadline'])
        self.assertEqual('reviewer', action['extensions'][0]['approvedBy'])

    def test_cross_institution_evidence_is_rejected(self):
        sections = self.reviewed_sections()
        sections[0]['evidenceVersionIds'] = ['EVDV-INS-0011-1']
        self.assert_error('CONTEXT_MISMATCH', lambda: self.command('assessment.save', {'sections': sections}))
        self.assertTrue(all(x['state'] == 'carried_forward_pending' for x in self.draft()['sections']))

    def test_immutable_response_and_reopen_history(self):
        self.issue()
        response_id = self.respond()
        response = self.store.get('Response', response_id)
        self.assert_error('IMMUTABLE_RESOURCE', lambda: self.store.save('Response', response_id, {'items': []}))
        self.assess(response_id)
        self.verify()
        closed = self.command('action.close', {'reason': 'Verified closure.', 'nextReviewDate': '2027-03-31'}, rid='ACT-test', actor=REVIEWER)
        reopened = self.command('action.reopen', {'reason': 'New concern requires renewed verification.'}, rid='ACT-test', actor=REVIEWER)
        self.assertEqual(closed['closureDecisionIds'], reopened['closureDecisionIds'])
        self.assertEqual('under_verification', reopened['commitments'][0]['status'])
        self.assertEqual(response, self.store.get('Response', response_id))

    def test_closure_updates_the_continuing_record(self):
        self.issue()
        self.assess(self.respond())
        self.verify()
        before = self.store.get('Concern', CID)
        tickler_before = len(self.store.list('TicklerEntry', IID))
        for missing in ({'reason': 'Verified closure.'}, {'reason': 'Verified closure.', 'nextReviewDate': ''}):
            with self.assertRaises(DomainError) as error:
                self.command('action.close', missing, rid='ACT-test', actor=REVIEWER)
            self.assertEqual(('DOMAIN_VALIDATION', 'Set the concern’s next review date to authorize closure.'), (error.exception.code, error.exception.message))
        self.assert_error('DOMAIN_VALIDATION', lambda: self.command('action.close', {'reason': 'Verified closure.', 'nextReviewDate': '2026-12-13'}, rid='ACT-test', actor=REVIEWER))
        self.assertEqual(before, self.store.get('Concern', CID))
        self.command('action.close', {'reason': 'Verified closure.', 'nextReviewDate': '2027-03-31'}, rid='ACT-test', actor=REVIEWER)
        decision = self.store.list('ClosureDecision', IID)[0]
        self.assertEqual(('2027-03-31', CID), (decision['nextReviewDate'], decision['concernId']))
        concern = self.store.get('Concern', CID)
        self.assertEqual(before['status'], concern['status'])
        self.assertEqual('2027-03-31', concern['nextReviewDate'])
        closed_entry = concern['outcomeRecord'][-1]
        self.assertEqual(('closed', 'ACT-test', decision['id'], before['nextReviewDate']), (closed_entry['outcome'], closed_entry['actionId'], closed_entry['closureDecisionId'], closed_entry['previousNextReviewDate']))
        tickler = self.store.get('TicklerEntry', closed_entry['ticklerId'])
        self.assertEqual(('ACT-test', decision['id']), (tickler['sourceRef'], tickler['closureDecisionId']))
        self.assertIn('2027-03-31', tickler['text'])
        self.assertEqual(tickler_before + 1, len(self.store.list('TicklerEntry', IID)))
        self.assertEqual(1, self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='concern.outcomeRecorded' AND resource_id=?", (CID,)).fetchone()[0])
        self.command('action.reopen', {'reason': 'New information requires renewed verification.'}, rid='ACT-test', actor=REVIEWER)
        concern = self.store.get('Concern', CID)
        self.assertEqual(['closed', 'reopened'], [e['outcome'] for e in concern['outcomeRecord']])
        self.assertEqual('2027-03-31', concern['nextReviewDate'])
        self.assertEqual(tickler_before + 2, len(self.store.list('TicklerEntry', IID)))

    def test_precise_citation_range_validated_and_frozen_in_submission(self):
        sections = self.reviewed_sections()
        sections[0]['evidenceCitations'] = [{'versionId': EVID, 'locator': {'section': 'Credit file review', 'startLine': 6, 'endLine': 8}}]
        sections[0]['state'] = 'updated'
        self.command('assessment.save', {'sections': sections})
        assessment = self.command('assessment.submit')
        version = self.store.get('AssessmentVersion', assessment['lastSubmittedVersionId'])
        manifest = next(e for e in version['evidenceManifest'] if e['versionId'] == EVID)
        self.assertIn({'section': 'Credit file review', 'startLine': 6, 'endLine': 8}, manifest['locators'])
        content_hash = manifest['contentHash']
        with self.store.transaction():
            evidence.handle(self.store, OFFICER, 'evidence.correct', 'EVDOC-' + IID, IID, {'version': '2', 'content': 'Corrected synthetic source.\nEarlier cited passage has changed.', 'reason': 'Correct source text.'})
        unchanged = self.store.get('AssessmentVersion', version['id'])
        self.assertEqual(version, unchanged)
        self.assertEqual(content_hash, self.store.get('EvidenceVersion', EVID)['contentHash'])
        self.assertTrue(self.store.list('CorrectionNotice', IID))

    def test_out_of_range_or_unselected_citation_is_rejected(self):
        for citation in [
            {'versionId': EVID, 'locator': {'section': 'Missing lines', 'startLine': 1, 'endLine': 999}},
            {'versionId': 'EVDV-INS-0011-1', 'locator': {'section': 'Different institution', 'startLine': 1, 'endLine': 2}},
        ]:
            sections = self.reviewed_sections()
            sections[0]['evidenceCitations'] = [citation]
            self.assert_error('INVALID_CITATION', lambda: self.command('assessment.save', {'sections': sections}))
        self.assertEqual('carried_forward_pending', self.draft()['sections'][0]['state'])

    def test_overdue_work_needs_explicit_authorized_escalation(self):
        from app.backend.service import evaluate_overdue
        self.issue()
        work = evaluate_overdue(self.store, [IID])['created'][0]
        self.assertEqual('awaiting_response', self.store.get('Action', 'ACT-test')['status'])
        payload = {'escalationReviewId': work['id'], 'reason': 'Supervisor reviewed the unresolved overdue obligation.'}
        self.assert_error('FORBIDDEN', lambda: self.command('action.escalate', payload, rid='ACT-test'))
        escalated = self.command('action.escalate', payload, rid='ACT-test', actor=REVIEWER)
        self.assertEqual('escalated', escalated['status'])
        self.assertEqual('escalated', self.store.get('EscalationReview', work['id'])['status'])

    def test_extension_invalidates_old_escalation_review(self):
        from app.backend.service import evaluate_overdue
        self.issue()
        work = evaluate_overdue(self.store, [IID])['created'][0]
        self.command('action.extend', {'commitmentId': 'commit-1', 'deadline': '2026-12-30', 'reason': 'Approved later deadline.'}, rid='ACT-test', actor=REVIEWER)
        self.assert_error('ESCALATION_NO_LONGER_CURRENT', lambda: self.command('action.escalate', {'escalationReviewId': work['id'], 'reason': 'Stale overdue review.'}, rid='ACT-test', actor=REVIEWER))
        self.assertEqual('awaiting_response', self.store.get('Action', 'ACT-test')['status'])

    def test_handback_exact_work_manifest_and_receiving_party_acceptance(self):
        self.issue()
        assessment = self.store.get('Assessment', AID)
        proposal = {'assessmentVersionId': assessment['approvedVersionId'], 'openActionIds': ['ACT-test'], 'receivingPartyId': 'reviewer', 'recordsCustodian': 'Separate synthetic records custodian', 'reason': 'Explicit ownership transfer; no offsite prerequisite.'}
        self.assertEqual('officer',self.store.get('Action','ACT-test')['commitments'][0]['ownerId'])
        self.assert_error('DOMAIN_VALIDATION',lambda:self.command('handback.propose',{**proposal,'receivingPartyId':'restricted'},rid='HND-forbidden'))
        self.assert_error('DOMAIN_VALIDATION',lambda:self.command('concern.update',{'ownerId':'restricted','rationale':'Invalid owner outside scope','nextReviewDate':'2026-12-20'},rid=CID))
        handback = self.command('handback.propose', proposal, rid='HND-initial')
        package = self.store.get('HandbackVersion', handback['versionId'])
        self.assertEqual('reviewer', package['openWorkManifest'][0]['newOwnerId'])
        acceptance = {'versionId': package['id'], 'contentHash': package['contentHash'], 'reason': 'Receiving party accepts the exact open-work manifest.'}
        self.assert_error('FORBIDDEN', lambda: self.command('handback.accept', acceptance, rid=handback['id']))
        self.command('action.extend', {'commitmentId': 'commit-1', 'deadline': '2026-12-30', 'reason': 'Work changed before receipt.'}, rid='ACT-test', actor=REVIEWER)
        self.assert_error('OPEN_WORK_CHANGED', lambda: self.command('handback.accept', acceptance, rid=handback['id'], actor=REVIEWER))
        latest = self.command('handback.propose', proposal, rid='HND-latest')
        latest_package = self.store.get('HandbackVersion', latest['versionId'])
        accepted = self.command('handback.accept', {'versionId': latest_package['id'], 'contentHash': latest_package['contentHash'], 'reason': 'Exact revised package accepted.'}, rid=latest['id'], actor=REVIEWER)
        self.assertEqual('accepted', accepted['status'])
        self.assertEqual('reviewer', self.store.get('Action', 'ACT-test')['ownerId'])
        self.assertEqual('reviewer',self.store.get('Action','ACT-test')['commitments'][0]['ownerId'])
        self.assertEqual('Separate synthetic records custodian', latest_package['recordsCustodian'])

    def test_ordinary_support_edits_reject_risk_or_composite_ratings_without_partial_save(self):
        before = self.draft()
        support = next(s for s in before['sections'] if s['type'] == 'support')
        for rating in ('high', 'moderate', 'adequate', 'critical', None):
            with self.subTest(rating=rating):
                sections = copy.deepcopy(before['sections'])
                current = next(s for s in sections if s['id'] == support['id'])
                current.update(state='updated', rating=rating, rationale='Explicit ordinary support review.')
                self.assert_error('DOMAIN_VALIDATION', lambda: self.command('assessment.save', {'sections': sections, 'sectionIds': [support['id']]}))
                self.assertEqual(before, self.draft())
        sections = copy.deepcopy(before['sections'])
        current = next(s for s in sections if s['id'] == support['id'])
        current.update(state='updated', rating='weak', rationale='Explicit support judgment on its preserved scale.')
        self.command('assessment.save', {'sections': sections, 'sectionIds': [support['id']]})
        saved = next(s for s in self.draft()['sections'] if s['id'] == support['id'])
        self.assertEqual(saved['rating'], 'weak')
        self.assertEqual(saved['type'], 'support')

    def test_legacy_unsupported_support_value_is_preserved_until_deliberate_review(self):
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        support = next(s for s in sections if s['type'] == 'support')
        support.update(state='updated', rating='high', reviewedBy='officer', reviewedAt='2026-11-30T01:00:00Z')
        with self.store.transaction():
            self.store.save('AssessmentDraft', draft['id'], {**draft, 'sections': sections})
        original_support = copy.deepcopy(support)
        sections = copy.deepcopy(self.draft()['sections'])
        sections[0].update(state='updated', rationale='Independent RAM edit preserves unrelated old support content.')
        self.command('assessment.save', {'sections': sections, 'sectionIds': [sections[0]['id']]})
        saved_support = next(s for s in self.draft()['sections'] if s['id'] == support['id'])
        self.assertEqual(saved_support, original_support)
        self.assert_error('DOMAIN_VALIDATION', lambda: self.command('assessment.save', {'sections': self.draft()['sections'], 'sectionIds': [support['id']]}))
        self.assertEqual(next(s for s in self.draft()['sections'] if s['id'] == support['id']), original_support)
        sections = copy.deepcopy(self.draft()['sections'])
        for section in sections:
            if section['id'] != support['id']:
                section['state'] = 'updated'
        self.command('assessment.save', {'sections': sections})
        assessment = self.store.get('Assessment', AID)
        self.assert_error('DOMAIN_VALIDATION', lambda: self.command('assessment.submit'))
        self.assertEqual(self.store.get('Assessment', AID), assessment)
        self.assertEqual(self.store.list('Review', IID), [])
        sections = copy.deepcopy(self.draft()['sections'])
        current = next(s for s in sections if s['id'] == support['id'])
        current.update(rating='weak', rationale='Officer deliberately corrects the unsupported support-scale value.')
        self.command('assessment.save', {'sections': sections, 'sectionIds': [support['id']]})
        self.assertEqual(next(s for s in self.draft()['sections'] if s['id'] == support['id'])['rating'], 'weak')

    def test_failed_transition_rolls_back_state_audit_and_outbox(self):
        before = self.store.conn.execute('SELECT count(*) FROM resources').fetchone()[0]
        audit_before = self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0]
        outbox_before = self.store.conn.execute('SELECT count(*) FROM outbox').fetchone()[0]
        self.assert_error('DOMAIN_VALIDATION', lambda: self.command('action.propose', {'concernId': CID, 'findingVersionId': self.store.get('Finding', FID)['approvedVersionId'], 'terms': 'Invalid request.', 'deadline': '2026-99-99', 'requiredItems': [], 'commitments': []}, rid='ACT-bad'))
        self.assertEqual(before, self.store.conn.execute('SELECT count(*) FROM resources').fetchone()[0])
        self.assertEqual(audit_before, self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0])
        self.assertEqual(outbox_before, self.store.conn.execute('SELECT count(*) FROM outbox').fetchone()[0])


if __name__ == '__main__':
    unittest.main()
