"""UI-refinement regressions: explicit selection and safe approved carry-forward."""
import copy
import pathlib
import tempfile
import unittest

from app.backend import service, workflow, generation, evidence
from app.backend.core import DomainError, digest

IID = 'INS-0007'
AID = 'ASM-' + IID
CID = 'CON-' + IID
BID = 'ASM-context-second'
BCID = 'CON-context-second'


class AssessmentContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'context.sqlite3'
        self.store = service.initialize(self.path)
        self.actor = copy.deepcopy(service.IDENTITIES['officer'])
        self.reviewer = copy.deepcopy(service.IDENTITIES['reviewer'])

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def cmd(self, name, rid, payload, actor=None):
        resource = self.store.lookup(rid)[1]
        return service.command(self.store, actor or self.actor, {'command': name, 'resourceId': rid, 'institutionId': IID, 'payload': payload}, resource['revision'] if resource else 0, 'context-' + __import__('uuid').uuid4().hex)

    def draft(self, aid=AID):
        return self.store.get('AssessmentDraft', self.store.get('Assessment', aid)['currentDraftId'])

    def add_second(self):
        a = self.store.get('Assessment', AID)
        draft = self.draft()
        source = self.store.get('AssessmentVersion', a['approvedVersionId'])
        with self.store.transaction():
            self.store.create('Concern', BCID, IID, {'title': 'Separate liquidity concern', 'status': 'investigating', 'ownerId': 'officer', 'signalIds': [], 'rationale': 'Second independent concern.', 'nextReviewDate': '2026-12-22'})
            baseline = {k: copy.deepcopy(v) for k, v in source.items() if k not in {'id', 'revision', 'institutionId'}}
            baseline.update(assessmentId=BID, concernId=BCID, contentHash=digest(['second-independent-baseline', baseline['sections']]))
            self.store.create('AssessmentVersion', 'ASV-context-second', IID, baseline, immutable=True)
            successor = {k: copy.deepcopy(v) for k, v in draft.items() if k not in {'id', 'revision', 'institutionId'}}
            successor.update(assessmentId=BID, concernId=BCID, baselineVersionId='ASV-context-second')
            for section in successor['sections']:
                section['carryOrigin'] = {'kind': 'approved_assessment', 'versionId': 'ASV-context-second'}
            self.store.create('AssessmentDraft', 'DRF-context-second', IID, successor)
            data = {k: copy.deepcopy(v) for k, v in a.items() if k not in {'id', 'revision', 'institutionId'}}
            data.update(title='Liquidity monitoring assessment', concernId=BCID, currentDraftId='DRF-context-second', approvedVersionId='ASV-context-second')
            self.store.create('Assessment', BID, IID, data)

    def test_ambiguous_assessments_and_concerns_never_select_first(self):
        self.add_second()
        data = service.workspace(self.store, self.actor, {'institution': IID, 'period': '2026Q3'})
        self.assertIsNone(data['selectedAssessmentId'])
        self.assertIsNone(data['selectedConcernId'])
        self.assertEqual('ambiguous', data['selection']['assessment'])
        self.assertEqual('ambiguous', data['selection']['concern'])
        self.assertEqual({AID, BID}, {a['id'] for a in data['selectionOptions']['assessments']})
        self.assertIsNone(data['carryForwardPreview'])

    def test_explicit_deep_link_and_concern_selection_resolve_same_record(self):
        self.add_second()
        for query in ({'assessment': BID}, {'concern': BCID}):
            data = service.workspace(self.store, self.actor, {'institution': IID, 'period': '2026Q3', **query})
            self.assertEqual(BID, data['selectedAssessmentId'])
            self.assertEqual(BCID, data['selectedConcernId'])
            self.assertEqual([BID], [a['id'] for a in data['resources']['Assessment']])
            self.assertTrue(all(d['assessmentId'] == BID for d in data['resources']['AssessmentDraft']))
            self.assertTrue(all(v['assessmentId'] == BID for v in data['resources']['AssessmentVersion']))
        with self.assertRaises(DomainError) as err:
            service.workspace(self.store, self.actor, {'institution': IID, 'assessment': BID, 'concern': CID})
        self.assertEqual('CONTEXT_MISMATCH', err.exception.code)

    def test_selected_edit_generation_adoption_and_review_leave_other_assessment_untouched(self):
        self.add_second()
        original = self.store.get('Assessment', AID)
        original_draft = self.draft(AID)
        sections = copy.deepcopy(self.draft(BID)['sections'])
        sections[0].update(state='updated', rationale='Independent current liquidity judgment.')
        self.cmd('assessment.save', BID, {'sections': sections})
        run = self.cmd('generation.run', 'RUN-context-second', {'assessmentId': BID, 'evidenceVersionIds': ['EVDV-' + IID + '-1'], 'observationIds': []})
        generation.process_next(self.path)
        self.cmd('generation.adopt', BID, {'runId': run['id'], 'sectionId': sections[0]['id']})
        self.assertIn('Simulated drafting assistance', self.draft(BID)['sections'][0]['rationale'])
        preview = workflow.carry_forward_preview(self.store, self.store.get('Assessment', BID))
        self.cmd('assessment.reviewCarried', BID, {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [s['sectionId'] for s in preview['eligible']]})
        a = self.cmd('assessment.submit', BID, {})
        review = self.store.get('Review', a['activeReviewId'])
        detail = service.workspace(self.store, self.reviewer, {'institution': IID, 'period': '2026Q3', 'assessment': BID, 'concern': BCID, 'review': review['id']})
        self.assertEqual(review['id'], detail['selectedReviewId'])
        self.cmd('assessment.review', BID, {'decision': 'returned', 'versionId': review['versionId'], 'reason': 'Refine the selected liquidity judgment.'}, actor=self.reviewer)
        self.assertEqual(original, self.store.get('Assessment', AID))
        self.assertEqual(original_draft, self.draft(AID))
        with self.assertRaises(DomainError) as err:
            service.workspace(self.store, self.reviewer, {'institution': IID, 'period': '2026Q3', 'assessment': AID, 'review': review['id']})
        self.assertEqual('CONTEXT_MISMATCH', err.exception.code)

    def test_bulk_carry_leaves_missing_and_new_unassessed_sections_unresolved(self):
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        sections[0].update(state='evidence_missing', rationale='Awaiting the missing credit-file review.', evidenceVersionIds=[], evidenceCitations=[])
        new = copy.deepcopy(sections[1])
        new.update(id='new-unassessed-section', label='New assessment section', state='not_assessed', rationale='', evidenceVersionIds=[], evidenceCitations=[])
        new.pop('carryOrigin', None)
        new.pop('baselineSectionId', None)
        sections.append(new)
        with self.store.transaction():
            self.store.save('AssessmentDraft', draft['id'], {**draft, 'sections': sections})
        a = self.store.get('Assessment', AID)
        preview = workflow.carry_forward_preview(self.store, a)
        eligible = [s['sectionId'] for s in preview['eligible']]
        self.assertNotIn(sections[0]['id'], eligible)
        self.assertNotIn(new['id'], eligible)
        self.cmd('assessment.reviewCarried', AID, {'baselineVersionId': a['approvedVersionId'], 'sectionIds': eligible})
        saved = self.draft()['sections']
        self.assertEqual('evidence_missing', saved[0]['state'])
        self.assertEqual('Awaiting the missing credit-file review.', saved[0]['rationale'])
        self.assertEqual('not_assessed', saved[-1]['state'])
        self.assertEqual('', saved[-1]['rationale'])
        self.assertTrue(all(s['state'] == 'carried_forward_reviewed' for s in saved if s['id'] in eligible))

    def test_bulk_selection_with_invalid_section_is_atomic_and_manual_bypass_rejected(self):
        sections = copy.deepcopy(self.draft()['sections'])
        sections[0].update(state='evidence_missing', rationale='Waiting for evidence.', evidenceVersionIds=[], evidenceCitations=[])
        self.cmd('assessment.save', AID, {'sections': sections})
        a = self.store.get('Assessment', AID)
        preview = workflow.carry_forward_preview(self.store, a)
        before = self.draft()
        with self.assertRaises(DomainError) as err:
            self.cmd('assessment.reviewCarried', AID, {'baselineVersionId': a['approvedVersionId'], 'sectionIds': [preview['eligible'][0]['sectionId'], sections[0]['id']]})
        self.assertEqual('INVALID_CARRY_FORWARD', err.exception.code)
        self.assertEqual(before, self.draft())
        sections = copy.deepcopy(before['sections'])
        approved = self.store.get('AssessmentVersion', a['approvedVersionId'])
        sections[0] = {**copy.deepcopy(approved['sections'][0]), 'state': 'carried_forward_reviewed'}
        # Carry metadata is server-owned structural context; preserve it if present.
        for key in ('carryOrigin', 'baselineSectionId'):
            if key in before['sections'][0]:
                sections[0][key] = before['sections'][0][key]
        with self.assertRaises(DomainError) as err:
            self.cmd('assessment.save', AID, {'sections': sections})
        self.assertEqual('INVALID_CARRY_FORWARD', err.exception.code)

    def test_correction_and_changed_returned_sections_cannot_be_bulk_carried(self):
        a = self.store.get('Assessment', AID)
        preview = workflow.carry_forward_preview(self.store, a)
        self.cmd('assessment.reviewCarried', AID, {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [s['sectionId'] for s in preview['eligible']]})
        sections = copy.deepcopy(self.draft()['sections'])
        sections[0].update(state='updated', rationale='New judgment explicitly changed from approval.')
        self.cmd('assessment.save', AID, {'sections': sections})
        a = self.cmd('assessment.submit', AID, {})
        r = self.store.get('Review', a['activeReviewId'])
        self.cmd('assessment.review', AID, {'decision': 'returned', 'versionId': r['versionId'], 'reason': 'Review changed judgment.'}, actor=self.reviewer)
        preview = workflow.carry_forward_preview(self.store, self.store.get('Assessment', AID))
        self.assertNotIn(sections[0]['id'], [s['sectionId'] for s in preview['eligible']])
        self.assertEqual('not_assessed', self.draft()['sections'][0]['state'])
        self.assertNotIn(sections[0]['id'], [s['sectionId'] for s in preview['manualEligible']])
        self.cmd('evidence.correct', 'EVDOC-' + IID, {'version': '2', 'content': 'Corrected source.\nReview applicability explicitly.', 'reason': 'Correct a source error.'})
        corrected = workflow.carry_forward_preview(self.store, self.store.get('Assessment', AID))
        self.assertEqual([], corrected['eligible'])

    def test_client_cannot_promote_unassessed_to_server_pending_state(self):
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        sections[0]['state'] = 'not_assessed'
        self.cmd('assessment.save', AID, {'sections': sections, 'sectionIds': [sections[0]['id']]})
        before = self.draft()
        sections = copy.deepcopy(before['sections'])
        sections[0]['state'] = 'carried_forward_pending'
        with self.assertRaises(DomainError) as err:
            self.cmd('assessment.save', AID, {'sections': sections, 'sectionIds': [sections[0]['id']]})
        self.assertEqual('INVALID_CARRY_FORWARD', err.exception.code)
        self.assertEqual(before, self.draft())

    def test_section_save_does_not_reattest_unselected_reviewed_sections(self):
        a = self.store.get('Assessment', AID)
        preview = workflow.carry_forward_preview(self.store, a)
        self.cmd('assessment.reviewCarried', AID, {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [s['sectionId'] for s in preview['eligible']]})
        before = self.draft()['sections']
        sections = copy.deepcopy(before)
        sections[0].update(state='updated', rationale='Officer reviews this section only.')
        self.cmd('assessment.save', AID, {'sections': sections, 'sectionIds': [sections[0]['id']]})
        after = self.draft()['sections']
        self.assertEqual(before[1:], after[1:])
        self.assertNotEqual(before[0]['reviewedAt'], after[0]['reviewedAt'])
        self.cmd('evidence.correct', 'EVDOC-' + IID, {'version': '2', 'content': 'Corrected source.\nReview individually.', 'reason': 'New source correction.'})
        sections = copy.deepcopy(self.draft()['sections'])
        sections[0]['rationale'] = 'Explicit current judgment after source correction.'
        self.cmd('assessment.save', AID, {'sections': sections, 'sectionIds': [sections[0]['id']]})
        self.assertEqual(after[1:], self.draft()['sections'][1:])

    def test_existing_unassessed_draft_is_never_bulk_promoted_or_mutated(self):
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        for section in sections:
            section['state'] = 'not_assessed'
            section.pop('carryOrigin', None)
            section.pop('baselineSectionId', None)
        with self.store.transaction():
            self.store.save('AssessmentDraft', draft['id'], {**draft, 'sections': sections})
        before = self.draft()
        preview = workflow.carry_forward_preview(self.store, self.store.get('Assessment', AID))
        self.assertEqual([], preview['eligible'])
        self.assertTrue(preview['manualEligible'])
        self.assertEqual(before, self.draft())
        with self.assertRaises(DomainError) as err:
            self.cmd('assessment.reviewCarried', AID, {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [sections[0]['id']]})
        self.assertEqual('INVALID_CARRY_FORWARD', err.exception.code)
        manual = copy.deepcopy(before['sections'])
        manual[0]['state'] = 'carried_forward_reviewed'
        self.cmd('assessment.save', AID, {'sections': manual, 'sectionIds': [manual[0]['id']]})
        self.assertEqual('carried_forward_reviewed', self.draft()['sections'][0]['state'])
        self.assertEqual(before['sections'][1:], self.draft()['sections'][1:])


if __name__ == '__main__':
    unittest.main()
