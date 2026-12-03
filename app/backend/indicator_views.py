"""Read-only indicator selection and exact, inspectable source comparisons.

Multiple observations are not an authority policy. An explicit source choice is
required; no first/latest record wins. Historical evaluations remain immutable.
"""
import datetime as dt
from decimal import Decimal, localcontext
import re

from .core import require

PERIOD = re.compile(r"^(20\d{2})Q([1-4])$")


def _quarter(period):
    match = PERIOD.fullmatch(period)
    require(match is not None, 422, 'INVALID_PERIOD', 'Choose a reporting quarter.')
    year, quarter = map(int, match.groups())
    return year * 4 + quarter - 1


def _period(index):
    return f'{index // 4}Q{index % 4 + 1}'


def _decimal_text(value):
    text = format(value, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def _same_series(observation, current):
    return all(observation.get(key) == current.get(key) for key in ('institutionId', 'indicatorCode', 'aggregation', 'groupId', 'source', 'unit', 'definitionId'))


def _usable(observation):
    return observation.get('value') is not None and observation.get('qualityStatus') not in {'missing', 'invalid'}


def compare_observation(current, observations):
    """Compare only the adjacent quarter in the same source/basis/definition."""
    unit = 'pp' if current.get('unit') in {'%', 'pp'} else current.get('unit')
    result = {'value': None, 'unit': unit, 'sourceChange': None, 'currentObservationId': current['id'], 'previousObservationId': None, 'qualityReason': None}
    if not _usable(current):
        return {**result, 'qualityReason': 'DATA_UNAVAILABLE'}
    previous_period = _period(_quarter(current['period']) - 1)
    candidates = [o for o in observations if o.get('period') == previous_period and _same_series(o, current)]
    if len(candidates) > 1:
        return {**result, 'qualityReason': 'AMBIGUOUS_COMPARISON'}
    if not candidates or not _usable(candidates[0]):
        return {**result, 'qualityReason': 'MISSING_COMPARISON'}
    previous = candidates[0]
    with localcontext() as context:
        context.prec = 80
        difference = Decimal(current['value']) - Decimal(previous['value'])
        display = difference * 100 if current.get('unit') in {'%', 'pp'} else difference
    return {**result, 'value': _decimal_text(display), 'sourceChange': _decimal_text(difference), 'previousObservationId': previous['id']}


def _series(current, observations, period):
    same = [o for o in observations if o.get('period', '') <= period and _same_series(o, current)]
    first = min((_quarter(o['period']) for o in same), default=_quarter(period))
    points = []
    for quarter in range(first, _quarter(period) + 1):
        label = _period(quarter)
        candidates = [o for o in same if o['period'] == label]
        selected = current if label == period else candidates[0] if len(candidates) == 1 else None
        reason = 'AMBIGUOUS_OBSERVATION' if len(candidates) > 1 and label != period else 'MISSING_OBSERVATION' if not selected else selected.get('qualityReason')
        points.append({'period': label, 'value': selected['value'] if selected and _usable(selected) else None,
                       'unit': current['unit'], 'source': current['source'], 'observationId': selected['id'] if selected else None,
                       'qualityStatus': selected.get('qualityStatus') if selected else 'missing',
                       'qualityReason': reason or ('DATA_UNAVAILABLE' if selected and not _usable(selected) else None)})
    return points


def resolve_analysis(observations, evaluations, definitions, institution_id, period, aggregation='individual', selections=None):
    require(aggregation in {'individual', 'consolidated'}, 422, 'INVALID_FILTER', 'Choose individual or consolidated reporting basis.')
    _quarter(period)
    selections = selections or {}
    authorized = [o for o in observations if o.get('institutionId') == institution_id]
    authorized_evaluations = [e for e in evaluations if e.get('institutionId') == institution_id]
    definition_map = {d['id']: d for d in definitions}
    basis_records = [o for o in authorized if o.get('aggregation', 'individual') == aggregation and o.get('period', '') <= period]
    end_index = _quarter(period) + 1
    end_year, end_quarter = end_index // 4, end_index % 4
    effective_date = (dt.date(end_year, end_quarter * 3 + 1, 1) - dt.timedelta(days=1)).isoformat()
    results = []
    for code in sorted({o['indicatorCode'] for o in basis_records}):
        history = [o for o in basis_records if o['indicatorCode'] == code]
        candidates = [o for o in history if o['period'] == period]
        requested = selections.get(code)
        selected = next((o for o in candidates if o['id'] == requested), None) if requested else candidates[0] if len(candidates) == 1 else None
        selection_status = 'explicit' if requested and selected else 'invalid_selection' if requested else 'unique' if selected else 'ambiguous' if candidates else 'missing'
        definition = definition_map.get(selected.get('definitionId')) if selected else None
        if not definition:
            active = [d for d in definitions if d['code'] == code and d.get('sourceStatus', 'approved') == 'approved' and d.get('effectiveFrom', '0001-01-01') <= effective_date and (not d.get('effectiveTo') or effective_date < d['effectiveTo'])]
            definition = max(active, key=lambda d: d.get('version', 1)) if active else None
        exact_evaluations = [e for e in authorized_evaluations if selected and e.get('observationId') == selected['id']]
        evaluation = exact_evaluations[0] if len(exact_evaluations) == 1 else None
        comparison = compare_observation(selected, authorized) if selected else {'value': None, 'unit': None, 'sourceChange': None, 'currentObservationId': None, 'previousObservationId': None, 'qualityReason': 'SOURCE_SELECTION_REQUIRED' if candidates else 'MISSING_OBSERVATION'}
        results.append({'code': code, 'name': definition.get('name', code) if definition else code,
                        'riskArea': definition.get('riskArea') if definition else None,
                        'unit': selected.get('unit') if selected else definition.get('unit') if definition else None,
                        'definitionId': definition['id'] if definition else None,
                        'candidates': candidates, 'selectionStatus': selection_status, 'observation': selected,
                        'evaluation': evaluation, 'evaluationAmbiguous': len(exact_evaluations) > 1,
                        'comparison': comparison, 'series': _series(selected, authorized, period) if selected else [],
                        'history': history})
    return {'observations': authorized, 'evaluations': authorized_evaluations, 'basis': aggregation,
            'availableBases': sorted({o.get('aggregation', 'individual') for o in authorized}), 'indicators': results}
