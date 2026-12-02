"""Independent exact-draft overlay decisions retain evidence and immutable history."""
import copy
import pathlib
import tempfile
import unittest
from app.backend import service
from app.backend.core import DomainError, uid

IID = 'INS-0007'
AID = 'ASM-' + IID


class OverlayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = service.initialize(pathlib.Path(self.temp.name) / 'overlays.sqlite3')
        self.officer = copy.deepcopy(service.IDENTITIES['officer'])
        self.reviewer = copy.deepcopy(service.IDENTITIES['reviewer'])

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def cmd(self, name, rid, payload, actor=None, revision=None, key=None, iid=IID):
        resource = self.store.lookup(rid)[1]
        return service.command(self.store, actor or self.officer, {'command': name, 'resourceId': rid, 'institutionId': iid, 'payload': payload}, revision if revision is not None else resource['revision'] if resource else 0, key or uid('overlay-test'))

    def draft(self):
        return self.store.get('AssessmentDraft', self.store.get('Assessment', AID)['currentDraftId'])

    def propose(self, section_id=None):
        section = self.draft()['sections'][0]
        return self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': section_id or section['id'], 'proposedRating': 'critical' if section_id == 'composite' else 'high', 'reason': 'Human overlay on the synthetic evidence.', 'evidenceVersionIds': ['EVDV-' + IID + '-1']})

    def review(self, proposal, decision='approved', actor=None, content_hash=None):
        version = self.store.get('OverlayVersion', proposal['versionId'])
        return self.cmd('overlay.review', proposal['id'], {'decision': decision, 'reason': 'Independent exact-version overlay decision.', 'proposalHash': content_hash or version['contentHash']}, actor=actor or self.reviewer)

    def test_independent_approval_binds_immutable_version_preserves_existing_citations_and_prior_approval(self):
        assessment = self.store.get('Assessment', AID)
        approved = self.store.get('AssessmentVersion', assessment['approvedVersionId'])
        before = copy.deepcopy(self.draft())
        proposal = self.propose()
        version = self.store.get('OverlayVersion', proposal['versionId'])
        self.assertEqual(version['draftId'], before['id'])
        self.assertEqual(version['draftRevision'], before['revision'])
        self.assertEqual(version['assessmentRevision'], assessment['revision'])
        decided = self.review(proposal)
        self.assertEqual(decided['status'], 'approved')
        self.assertEqual(decided['decidedHash'], version['contentHash'])
        target = self.draft()['sections'][0]
        self.assertEqual(target['netRisk'], 'high')
        self.assertEqual(target['overlayVersionId'], version['id'])
        self.assertEqual(target['overlayApprovedBy'], self.reviewer['id'])
        self.assertEqual(target['rationale'], before['sections'][0]['rationale'])
        for citation in before['sections'][0]['evidenceCitations']:
            self.assertIn(citation, target['evidenceCitations'])
        self.assertEqual(before['sections'][1:], self.draft()['sections'][1:])
        self.assertEqual(version, self.store.get('OverlayVersion', version['id']))
        self.assertEqual(approved, self.store.get('AssessmentVersion', approved['id']))
        self.assertEqual(assessment['approvedVersionId'], self.store.get('Assessment', AID)['approvedVersionId'])
        with self.assertRaises(DomainError) as error:
            self.store.save('OverlayVersion', version['id'], {'proposedRating': 'low'})
        self.assertEqual(error.exception.code, 'IMMUTABLE_RESOURCE')

    def test_support_overlay_retains_the_support_rating_scale(self):
        support = next(s for s in self.draft()['sections'] if s['type'] == 'support')
        payload = {'assessmentId': AID, 'sectionId': support['id'], 'proposedRating': 'high', 'reason': 'Support must not use a risk severity value', 'evidenceVersionIds': ['EVDV-' + IID + '-1']}
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.propose', uid('OVR'), payload)
        self.assertEqual(error.exception.code, 'DOMAIN_VALIDATION')
        self.assertFalse(self.store.list('OverlayProposal', IID))
        payload.update(proposedRating='weak', reason='Support judgment based on independently reviewed evidence.')
        proposal = self.cmd('overlay.propose', uid('OVR'), payload)
        self.review(proposal)
        changed = next(s for s in self.draft()['sections'] if s['id'] == support['id'])
        self.assertEqual(changed['rating'], 'weak')
        self.assertEqual(changed['type'], 'support')
        self.assertEqual(changed['overlayVersionId'], proposal['versionId'])

    def test_stale_draft_or_wrong_hash_cannot_partially_approve(self):
        proposal = self.propose()
        before = copy.deepcopy(self.draft())
        with self.assertRaises(DomainError) as error:
            self.review(proposal, content_hash='wrong')
        self.assertEqual(error.exception.code, 'EXACT_VERSION_MISMATCH')
        self.assertEqual(before, self.draft())
        sections = copy.deepcopy(before['sections'])
        sections[0].update(state='updated', rationale='An officer edit made after the proposed overlay.')
        self.cmd('assessment.save', AID, {'sections': sections, 'sectionIds': [sections[0]['id']]})
        edited = self.draft()
        audit_count = self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0]
        outbox_count = self.store.conn.execute('SELECT count(*) FROM outbox').fetchone()[0]
        with self.assertRaises(DomainError) as error:
            self.review(proposal)
        self.assertEqual(error.exception.code, 'EXACT_VERSION_MISMATCH')
        self.assertEqual(edited, self.draft())
        self.assertEqual(self.store.get('OverlayProposal', proposal['id'])['status'], 'pending')
        self.assertEqual(audit_count, self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0])
        self.assertEqual(outbox_count, self.store.conn.execute('SELECT count(*) FROM outbox').fetchone()[0])
        returned = self.review(proposal, decision='returned')
        self.assertEqual(returned['status'], 'returned')
        self.assertEqual(edited, self.draft())

    def test_roles_scope_and_self_approval_are_enforced_before_decision_or_replay(self):
        section = self.draft()['sections'][0]
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': section['id'], 'proposedRating': 'high', 'reason': 'Invalid reviewer proposal', 'evidenceVersionIds': ['EVDV-' + IID + '-1']}, actor=self.reviewer)
        self.assertEqual(error.exception.status, 403)
        proposal = self.propose()
        with self.assertRaises(DomainError) as error:
            self.review(proposal, actor=self.officer)
        self.assertEqual(error.exception.status, 403)
        same_actor_as_reviewer = {**self.officer, 'role': 'reviewer'}
        with self.assertRaises(DomainError) as error:
            self.review(proposal, actor=same_actor_as_reviewer)
        self.assertEqual(error.exception.code, 'SELF_APPROVAL')
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.review', proposal['id'], {'decision': 'approved', 'proposalHash': self.store.get('OverlayVersion', proposal['versionId'])['contentHash'], 'reason': 'Different institution must not decide this.'}, actor=self.reviewer, iid='INS-0011')
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(self.store.get('OverlayProposal', proposal['id'])['status'], 'pending')

    def test_composite_proposal_requires_review_and_records_explicit_overlay_without_aggregation(self):
        before = self.draft()
        proposal = self.propose('composite')
        self.assertEqual(before, self.draft())
        self.review(proposal)
        sections = self.draft()['sections']
        self.assertEqual(len(sections), len(before['sections']) + 1)
        self.assertEqual(sections[-1]['targetId'], 'composite')
        self.assertEqual(sections[-1]['rating'], 'critical')
        self.assertEqual(sections[-1]['type'], 'overlay')
        self.assertTrue(sections[-1]['evidenceCitations'])
        self.assertEqual(sections[:-1], before['sections'])
        composite = sections[-1]
        for invalid in ('high', 'acceptable'):
            with self.subTest(invalid=invalid):
                changed = copy.deepcopy(sections)
                changed[-1]['rating'] = invalid
                with self.assertRaises(DomainError) as error:
                    self.cmd('assessment.save', AID, {'sections': changed, 'sectionIds': [composite['id']]})
                self.assertEqual(error.exception.code, 'DOMAIN_VALIDATION')
                with self.assertRaises(DomainError) as error:
                    self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': composite['id'], 'proposedRating': invalid, 'reason': 'Existing composite must keep its own scale', 'evidenceVersionIds': ['EVDV-' + IID + '-1']})
                self.assertEqual(error.exception.code, 'DOMAIN_VALIDATION')
                self.assertEqual(sections, self.draft()['sections'])
        changed = copy.deepcopy(sections)
        changed[-1]['rationale'] = 'An unrelated current rationale edit retains the approved critical judgment.'
        self.cmd('assessment.save', AID, {'sections': changed, 'sectionIds': [composite['id']]})
        retained = self.draft()['sections'][-1]
        self.assertEqual(retained['rating'], 'critical')
        self.assertEqual(retained['overlayVersionId'], composite['overlayVersionId'])
        proposal = self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': composite['id'], 'proposedRating': 'weak', 'reason': 'Independent proposal using an actual composite value', 'evidenceVersionIds': ['EVDV-' + IID + '-1']})
        self.review(proposal)
        self.assertEqual(self.draft()['sections'][-1]['rating'], 'weak')

    def test_unsubmitted_editable_draft_and_scoped_evidence_are_required(self):
        section = self.draft()['sections'][0]
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': section['id'], 'proposedRating': 'high', 'reason': 'Cross-bank evidence', 'evidenceVersionIds': ['EVDV-INS-0011-1']})
        self.assertEqual(error.exception.code, 'CONTEXT_MISMATCH')
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': section['id'], 'proposedRating': 'high', 'reason': 'Missing evidence', 'evidenceVersionIds': []})
        self.assertEqual(error.exception.code, 'EVIDENCE_REQUIRED')
        self.assertFalse(self.store.list('OverlayProposal', IID))
        sections = copy.deepcopy(self.draft()['sections'])
        for item in sections:
            item['state'] = 'updated'
        self.cmd('assessment.save', AID, {'sections': sections})
        self.cmd('assessment.submit', AID, {})
        with self.assertRaises(DomainError) as error:
            self.cmd('overlay.propose', uid('OVR'), {'assessmentId': AID, 'sectionId': section['id'], 'proposedRating': 'high', 'reason': 'Submitted drafts are frozen', 'evidenceVersionIds': ['EVDV-' + IID + '-1']})
        self.assertEqual(error.exception.code, 'INVALID_TRANSITION')


if __name__ == '__main__':
    unittest.main()
