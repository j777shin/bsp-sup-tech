import unittest
from app.backend.core import DomainError
from app.backend.indicator_views import resolve_analysis, compare_observation
from app.backend.indicators import evaluate

IID = 'INS-0007'
DEF = {'id': 'DEF-v1', 'code': 'NPL_RATIO', 'name': 'NPL ratio', 'unit': '%', 'riskArea': 'credit', 'sourceStatus': 'approved', 'version': 1}


def obs(identifier, value, period='2026Q3', **changes):
    return {'id': identifier, 'institutionId': IID, 'indicatorCode': 'NPL_RATIO', 'definitionId': 'DEF-v1', 'period': period, 'observationDate': period[:4] + '-' + str(int(period[-1]) * 3).zfill(2) + ('-30' if period[-1] in '23' else '-31'), 'value': value, 'unit': '%', 'source': 'Published return', 'aggregation': 'individual', 'groupId': None, 'qualityStatus': 'published', **changes}


class IndicatorViewTests(unittest.TestCase):
    def resolve(self, rows, selections=None, basis='individual', definitions=None):
        return resolve_analysis(rows, [], definitions or [DEF], IID, '2026Q3', basis, selections)['indicators'][0]

    def test_multiple_current_records_require_deliberate_selection(self):
        rows = [obs('prior', '0.061', '2026Q2'), obs('first', '0.068'), obs('second', '0.09', source='Another published source')]
        view = self.resolve(rows)
        self.assertEqual(view['selectionStatus'], 'ambiguous')
        self.assertIsNone(view['observation'])
        self.assertIsNone(view['evaluation'])
        self.assertEqual(view['series'], [])
        chosen = self.resolve(rows, {'NPL_RATIO': 'second'})
        self.assertEqual(chosen['observation']['value'], '0.09')
        self.assertEqual(chosen['selectionStatus'], 'explicit')
        self.assertEqual(chosen['comparison']['qualityReason'], 'MISSING_COMPARISON')
        self.assertTrue(all(point['source'] == 'Another published source' for point in chosen['series']))

    def test_individual_and_consolidated_never_share_a_trend_or_baseline(self):
        rows = [obs('individual-prior', '0.061', '2026Q2'), obs('individual', '0.068'), obs('consolidated-prior', '0.20', '2026Q2', aggregation='consolidated'), obs('consolidated', '0.25', aggregation='consolidated')]
        individual = self.resolve(rows)
        self.assertEqual(individual['comparison']['value'], '0.7')
        self.assertEqual(individual['comparison']['previousObservationId'], 'individual-prior')
        consolidated = self.resolve(rows, basis='consolidated')
        self.assertEqual(consolidated['comparison']['value'], '5')
        self.assertEqual([point['value'] for point in consolidated['series']], ['0.20', '0.25'])
        invalid = self.resolve(rows, {'NPL_RATIO': 'consolidated'})
        self.assertEqual(invalid['selectionStatus'], 'invalid_selection')
        self.assertIsNone(invalid['observation'])

    def test_prior_period_ambiguity_and_gaps_do_not_become_false_changes(self):
        rows = [obs('early', '0.04', '2026Q1'), obs('a', '0.05', '2026Q2'), obs('b', '0.06', '2026Q2'), obs('now', '0.068')]
        view = self.resolve(rows)
        self.assertEqual(view['comparison']['qualityReason'], 'AMBIGUOUS_COMPARISON')
        self.assertIsNone(view['comparison']['value'])
        self.assertEqual(view['series'][1]['qualityReason'], 'AMBIGUOUS_OBSERVATION')
        self.assertIsNone(view['series'][1]['value'])
        gap = self.resolve([rows[0], rows[-1]])
        self.assertEqual(gap['series'][1]['period'], '2026Q2')
        self.assertIsNone(gap['series'][1]['value'])
        self.assertEqual(gap['comparison']['qualityReason'], 'MISSING_COMPARISON')

    def test_exact_fraction_pp_and_scalar_comparison_units(self):
        for unit, current, previous, expected, result_unit in [('%', '0.068', '0.061', '0.7', 'pp'), ('pp', '0.0323', '0.035', '-0.27', 'pp'), ('days', '3', '2', '1', 'days'), ('count', '5', '2', '3', 'count')]:
            now = obs('current', current, unit=unit)
            prior = obs('prior', previous, '2026Q2', unit=unit)
            result = compare_observation(now, [now, prior])
            self.assertEqual(result['value'], expected)
            self.assertEqual(result['unit'], result_unit)
            self.assertEqual(result['previousObservationId'], 'prior')
        missing = compare_observation(obs('missing', None, qualityStatus='missing'), [])
        self.assertIsNone(missing['value'])
        self.assertEqual(missing['qualityReason'], 'DATA_UNAVAILABLE')

    def test_new_evaluation_scalar_changes_are_not_percentage_points(self):
        for unit in ['count', 'days']:
            current, prior = obs('current', '5', unit=unit), obs('prior', '2', '2026Q2', unit=unit)
            result = evaluate(current, {**DEF, 'direction': 'higher_is_worse'}, [], {'institution_id': IID}, prior)
            self.assertEqual(result['change'], '3')
            self.assertIsNone(result['percentagePointChange'])
            self.assertEqual(result['changeUnit'], unit)

    def test_source_scope_group_and_definition_are_all_required_for_comparison(self):
        current = obs('current', '0.068', groupId='GROUP-A')
        for changes in [{'source': 'Other source'}, {'groupId': 'GROUP-B'}, {'definitionId': 'DEF-v2'}, {'institutionId': 'INS-OTHER'}]:
            prior = obs('prior', '0.061', '2026Q2', groupId='GROUP-A')
            prior.update(changes)
            result = compare_observation(current, [prior])
            self.assertEqual(result['qualityReason'], 'MISSING_COMPARISON')

    def test_draft_future_definition_never_relabels_current_observations(self):
        draft = {**DEF, 'id': 'DEF-v2', 'version': 2, 'sourceStatus': 'draft', 'effectiveFrom': '2027-01-01', 'name': 'Future draft definition', 'unit': 'count'}
        view = self.resolve([obs('now', '0.068')], definitions=[DEF, draft])
        self.assertEqual(view['definitionId'], 'DEF-v1')
        self.assertEqual(view['unit'], '%')
        self.assertEqual(view['name'], 'NPL ratio')

    def test_out_of_scope_source_selection_discloses_no_other_record(self):
        view = self.resolve([obs('current', '0.068'), obs('secret', '0.99', institutionId='INS-OTHER')], {'NPL_RATIO': 'secret'})
        self.assertEqual(view['selectionStatus'], 'invalid_selection')
        self.assertIsNone(view['observation'])
        self.assertEqual([o['id'] for o in view['candidates']], ['current'])
        with self.assertRaises(DomainError):
            resolve_analysis([], [], [DEF], IID, '2026Q3', 'invalid')


if __name__ == '__main__':
    unittest.main()
