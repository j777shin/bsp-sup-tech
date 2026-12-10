"""Configurable RAM methodology: golden values from BSP's interim workbook and workflow integration.

Expected values come from the cached results in RAM_Type_Formula_v2_DSP_version.xlsx
(received 10 December 2026). Where this engine deliberately differs from the
workbook (activity inherent risk is averaged, not summed), the test says so.
"""
import copy
import json
import pathlib
import tempfile
import unittest

from app.backend import evidence, ram_engine, workflow
from app.backend.core import DomainError, Store, digest

IID = 'INS-0007'
AID = 'ASM-' + IID
OFFICER = {'id': 'officer', 'role': 'officer', 'institutions': [IID]}
SME_CREDIT = 'CELL-0007-SME-CR'


def engine(**aggregation):
    document, _ = ram_engine.load()
    document['aggregation'].update(aggregation)
    return ram_engine.Engine(document)


def cell(activity, risk, inherent, qrm, importance=None, **extra):
    return {'id': activity + '-' + risk, 'type': 'ram', 'activityId': activity, 'riskType': risk,
            'label': activity + ' / ' + risk, 'materiality': importance, 'state': 'updated',
            'inherentRisk': inherent, 'riskManagement': qrm, 'netRisk': None, **extra}


def support(component, rating):
    return {'id': 'SUP-' + component, 'type': 'support', 'label': 'Institutional support / ' + component,
            'rating': rating, 'state': 'updated'}


class MethodologyTests(unittest.TestCase):
    def test_methodology_is_versioned_validated_and_fingerprinted(self):
        document, fingerprint = ram_engine.load()
        self.assertEqual(('bsp-ram-interim', 'interim_unvalidated'), (document['id'], document['status']))
        self.assertEqual(digest(document), fingerprint)
        self.assertEqual('f2e13ccccee7e667c3c92e48be6f0170a08e3382ff4f05c26945a5a33dadf52f', document['source']['sha256'])
        self.assertTrue(document['openQuestions'])

    def test_incomplete_tables_are_rejected(self):
        document, _ = ram_engine.load()
        broken = copy.deepcopy(document)
        del broken['netRiskHeatMap']['matrix']['high']['weak']
        with self.assertRaises(ValueError):
            ram_engine._validate(broken)
        broken = copy.deepcopy(document)
        broken['compositeMatrix']['matrix']['low']['strong'] = ['excellent']
        with self.assertRaises(ValueError):
            ram_engine._validate(broken)
        broken = copy.deepcopy(document)
        broken['aggregation']['method'] = 'median'
        with self.assertRaises(ValueError):
            ram_engine._validate(broken)

    def test_cell_net_risk_matches_workbook_heat_map(self):
        e = engine()
        # (inherent, QRM) -> net, read from the workbook's cached RAM!F/I/L/O cells.
        cached = {('moderate', 'weak'): 'above_average', ('high', 'needs_improvement'): 'high',
                  ('high', 'acceptable'): 'above_average', ('low', 'needs_improvement'): 'moderate',
                  ('high', 'weak'): 'high', ('above_average', 'acceptable'): 'moderate',
                  ('low', 'acceptable'): 'low', ('moderate', 'needs_improvement'): 'above_average',
                  ('above_average', 'needs_improvement'): 'above_average', ('high', 'strong'): 'moderate'}
        for (inherent, qrm), net in cached.items():
            self.assertEqual(net, e.cell_net(inherent, qrm), (inherent, qrm))
        self.assertIsNone(e.cell_net(None, 'weak'))

    def test_overall_columns_weight_by_importance_like_workbook_row_20(self):
        # Only Asset Liability Management carries an importance (4) in the workbook,
        # so each overall column equals the ALM row: D20:L20 = Low/Inadequate/Moderate,
        # High/Weak/High, High/Inadequate/High.
        sections = [cell('retail', 'market', 'moderate', 'weak'), cell('retail', 'operational', 'high', 'needs_improvement'),
                    cell('alm', 'credit', 'low', 'needs_improvement', 4), cell('alm', 'market', 'high', 'weak', 4),
                    cell('alm', 'operational', 'high', 'needs_improvement', 4)]
        result = engine().calculate(sections)
        self.assertEqual({'inherentRisk': 'low', 'qrm': 'needs_improvement', 'netRisk': 'moderate', 'cells': 1}, result['columns']['credit'])
        self.assertEqual(('high', 'weak', 'high'), tuple(result['columns']['market'][k] for k in ('inherentRisk', 'qrm', 'netRisk')))
        self.assertEqual(('high', 'needs_improvement', 'high'), tuple(result['columns']['operational'][k] for k in ('inherentRisk', 'qrm', 'netRisk')))
        self.assertIn('IMPORTANCE_MISSING', {i['code'] for i in result['issues']})

    def test_activity_net_risk_averages_inherent_risk_and_applies_control_functions(self):
        functions = {'complianceRating': 'weak', 'internalAuditRating': 'weak'}
        sections = [cell('alm', 'credit', 'low', 'needs_improvement', 4, **functions),
                    cell('alm', 'market', 'high', 'weak', 4, **functions),
                    cell('alm', 'operational', 'high', 'needs_improvement', 4, **functions)]
        activity = engine().calculate(sections)['activities'][0]
        # Inherent risk: mean of Low(4), High(1), High(1) = 2 -> Above average.
        # QRM: mean of 2, 1, 2 = 1.67 -> Inadequate; Compliance Weak, Internal Audit Weak -> Weak.
        self.assertEqual(('above_average', 'needs_improvement', 'weak', True),
                         (activity['inherentRisk'], activity['qrm'], activity['adjustedQrm'], activity['controlFunctionsApplied']))
        # Heat map Above average x Weak = High. The workbook's RAM!U13 shows Above average
        # because it sums the inherent ratings (6 -> nearest level Low) instead of averaging.
        self.assertEqual('high', activity['netRisk'])

    def test_ties_round_to_the_worse_rating_unless_configured_otherwise(self):
        sections = [cell('a', 'credit', 'high', 'weak', 2), cell('a', 'market', 'high', 'needs_improvement', 2)]
        self.assertEqual('weak', engine().calculate(sections)['activities'][0]['qrm'])
        self.assertEqual('needs_improvement', engine(rounding='nearest_tie_better').calculate(sections)['activities'][0]['qrm'])

    def test_exponential_averaging_weighs_worse_ratings_more(self):
        sections = [cell('a', 'credit', 'high', 'strong', 1), cell('a', 'market', 'low', 'strong', 1), cell('a', 'operational', 'low', 'strong', 1)]
        self.assertEqual('moderate', engine().calculate(sections)['activities'][0]['inherentRisk'])
        self.assertEqual('above_average', engine(method='exponential').calculate(sections)['activities'][0]['inherentRisk'])

    def test_composite_uses_tiers_and_marks_undefined_combinations(self):
        e = engine()
        # Workbook RAM!U29: Above average net risk, Acceptable support, Upper Tier -> Stable.
        self.assertEqual('stable', e.composite('above_average', 'acceptable')['rating'])
        self.assertEqual('vulnerable', e.composite('above_average', 'acceptable', 'lower')['rating'])
        self.assertEqual(['stable', 'vulnerable'], e.composite('above_average', 'acceptable')['options'])
        self.assertTrue(e.composite('high', 'strong')['notApplicable'])
        self.assertEqual('distressed', e.composite('high', 'weak', 'lower')['rating'])

    def test_full_assessment_flags_differences_and_incomplete_inputs(self):
        sections = [cell('a', 'credit', 'high', 'acceptable', 3, netRisk='high'),
                    cell('a', 'market', 'low', 'strong', 3, netRisk='low'),
                    cell('b', 'credit', None, None, 2, state='not_assessed'),
                    support('capital', 'strong'), support('liquidity', 'acceptable'),
                    support('earnings', 'acceptable'), support('governance', 'acceptable')]
        result = engine().calculate(sections)
        self.assertEqual(['a-credit'], result['differingCells'])
        self.assertEqual(['a-credit'], result['unexplainedDifferences'])
        self.assertIsNone(result['overallNetRisk'])
        self.assertFalse(result['complete'])
        self.assertEqual('acceptable', result['overallSupport'])
        sections[0]['judgmentReason'] = 'Concentration justifies High.'
        sections[2].update(inherentRisk='low', riskManagement='strong', state='updated')
        result = engine().calculate(sections)
        self.assertEqual([], result['unexplainedDifferences'])
        self.assertEqual('moderate', result['overallNetRisk'])
        self.assertEqual('robust', result['composite']['rating'])


class WorkflowIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(pathlib.Path(self.temp.name) / 'ram-engine.sqlite3')
        fixture = json.loads(pathlib.Path('synthetic/output/dsp_synthetic_data.json').read_text())
        with self.store.transaction():
            evidence.seed(self.store, fixture)
            workflow.seed(self.store, fixture)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self, name, payload=None):
        with self.store.transaction():
            return workflow.handle(self.store, OFFICER, name, AID, IID, payload or {})

    def draft(self):
        return self.store.get('AssessmentDraft', self.store.get('Assessment', AID)['currentDraftId'])

    def save_cell(self, **changes):
        sections = copy.deepcopy(self.draft()['sections'])
        target = next(s for s in sections if s['id'] == SME_CREDIT)
        target.update({'state': 'updated', 'rationale': 'Revised SME credit judgment.', **changes})
        return self.command('assessment.save', {'sections': sections, 'sectionIds': [SME_CREDIT]})

    def section(self):
        return next(s for s in self.draft()['sections'] if s['id'] == SME_CREDIT)

    def test_changed_rating_that_differs_from_calculation_needs_a_reason(self):
        self.assertEqual(('high', 'acceptable', 'high'), tuple(self.section()[k] for k in ('inherentRisk', 'riskManagement', 'netRisk')))
        with self.assertRaises(DomainError) as error:
            self.save_cell(inherentRisk='moderate')
        self.assertEqual('JUDGMENT_REASON_REQUIRED', error.exception.code)
        self.assertIn('Moderate', error.exception.message)
        self.assertEqual('high', self.section()['inherentRisk'])
        self.save_cell(inherentRisk='moderate', judgmentReason='Two-province concentration keeps SME credit at High.')
        self.assertEqual('Two-province concentration keeps SME credit at High.', self.section()['judgmentReason'])
        # Choosing the calculated rating clears a reason that no longer applies.
        self.save_cell(inherentRisk='moderate', netRisk='moderate', judgmentReason='Stale reason.')
        self.assertNotIn('judgmentReason', self.section())

    def test_earlier_differing_judgments_do_not_block_unrelated_saves(self):
        calculation = ram_engine.read(self.store, self.store.get('Assessment', AID))
        draft_calc = calculation['versions'][self.draft()['id']]
        self.assertIn(SME_CREDIT, draft_calc['unexplainedDifferences'])
        sections = copy.deepcopy(self.draft()['sections'])
        other = next(s for s in sections if s['type'] == 'support')
        other.update(state='updated', rationale='Support reviewed.')
        self.command('assessment.save', {'sections': sections, 'sectionIds': [other['id']]})
        # Changing only the rationale of the differing cell is not a rating change.
        self.save_cell()
        self.assertEqual('high', self.section()['netRisk'])

    def test_submission_freezes_calculation_with_methodology_fingerprint(self):
        self.save_cell(inherentRisk='moderate', judgmentReason='Concentration keeps SME credit at High.')
        sections = copy.deepcopy(self.draft()['sections'])
        for s in sections:
            if s['id'] != SME_CREDIT:
                s['state'] = 'carried_forward_reviewed'
        self.command('assessment.save', {'sections': sections})
        assessment = self.command('assessment.submit')
        version = self.store.get('AssessmentVersion', assessment['lastSubmittedVersionId'])
        frozen = version['ramCalculation']
        _, fingerprint = ram_engine.load()
        self.assertEqual(fingerprint, frozen['methodology']['hash'])
        self.assertEqual(fingerprint, version['methodology']['ramMethodology']['hash'])
        self.assertEqual('moderate', frozen['cells'][SME_CREDIT]['calculatedNetRisk'])
        self.assertEqual([], [c for c in frozen['unexplainedDifferences'] if c == SME_CREDIT])
        content = {k: v for k, v in version.items() if k not in {'id', 'institutionId', 'revision', 'contentHash', 'submittedBy', 'submittedAt'}}
        self.assertEqual(digest(content), version['contentHash'])
        read = ram_engine.read(self.store, self.store.get('Assessment', AID))['versions'][version['id']]
        self.assertTrue(read['frozen'])
        self.assertIn('submitted', read['roles'])


if __name__ == '__main__':
    unittest.main()
