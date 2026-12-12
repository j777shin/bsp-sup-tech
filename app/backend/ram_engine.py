"""Configurable RAM rating engine; the methodology is data, not code.

The rules (scales, heat map, control-function decision tree, aggregation and
composite matrix) come from a versioned JSON methodology document in
``config/methodology``. The interim document reproduces BSP's proof-of-concept
workbook and is explicitly unvalidated. The engine is pure: it reads section
ratings and returns calculated values with their basis. It never writes a
judgment. An examiner's recorded rating stays authoritative; a difference from
the calculation is surfaced, and a changed rating that differs needs a reason.
"""
import copy
import json
import math
from fractions import Fraction
from pathlib import Path

from .core import digest

ROOT = Path(__file__).resolve().parents[2]
METHODOLOGY_DIR = ROOT / 'config' / 'methodology'
DEFAULT_METHODOLOGY = 'bsp-ram-interim-v0.1.json'
_CACHE = {}


def load(name=DEFAULT_METHODOLOGY, directory=None):
    path = Path(directory or METHODOLOGY_DIR) / name
    key = str(path)
    if key not in _CACHE:
        document = json.loads(path.read_text(encoding='utf-8'))
        _validate(document)
        _CACHE[key] = {'document': document, 'hash': digest(document)}
    cached = _CACHE[key]
    return copy.deepcopy(cached['document']), cached['hash']


def _levels(document, scale):
    definition = document['scales'][scale]
    if 'sameAs' in definition:
        definition = document['scales'][definition['sameAs']]
    return definition['levels']


def _validate(document):
    """Reject a methodology whose tables do not cover every rating it uses."""
    for key in ('id', 'version', 'status', 'scales', 'netRiskHeatMap', 'aggregation', 'compositeMatrix'):
        if key not in document:
            raise ValueError('Methodology is missing ' + key)
    risk = [level['code'] for level in _levels(document, 'inherentRisk')]
    qrm = [level['code'] for level in _levels(document, 'qrm')]
    composite = {level['code'] for level in _levels(document, 'composite')}
    for scale in ('inherentRisk', 'qrm', 'composite'):
        scores = sorted(level['score'] for level in _levels(document, scale))
        if scores != list(range(1, len(scores) + 1)):
            raise ValueError(scale + ' scores must run from 1 (worst) without gaps')
    heat = document['netRiskHeatMap']['matrix']
    if set(heat) != set(risk) or any(set(heat[r]) != set(qrm) or not set(heat[r].values()) <= set(risk) for r in risk):
        raise ValueError('The net-risk heat map must cover every inherent-risk and QRM rating')
    tree = document.get('controlFunctionDecisionTree', {}).get('matrix')
    if tree is not None:
        for q in qrm:
            for c in qrm:
                if set(tree.get(q, {}).get(c, {})) != set(qrm) or not set(tree[q][c].values()) <= set(qrm):
                    raise ValueError('The control-function decision tree must cover every QRM rating')
    matrix = document['compositeMatrix']['matrix']
    for r in risk:
        for s in qrm:
            outcomes = matrix.get(r, {}).get(s)
            if not isinstance(outcomes, list) or not set(outcomes) <= composite or len(outcomes) > 2:
                raise ValueError('The composite matrix must list up to two outcomes for every rating pair')
    if document['aggregation'].get('method') not in {'linear', 'exponential'}:
        raise ValueError('Unknown aggregation method')
    if document['aggregation'].get('rounding') not in {'nearest_tie_worse', 'nearest_tie_better'}:
        raise ValueError('Unknown rounding rule')


class Engine:
    def __init__(self, document):
        self.document = document
        self.scores = {scale: {level['code']: level['score'] for level in _levels(document, scale)}
                       for scale in ('inherentRisk', 'qrm', 'composite')}
        self.codes = {scale: {score: code for code, score in values.items()} for scale, values in self.scores.items()}
        aggregation = document['aggregation']
        self.method = aggregation['method']
        self.tie_worse = aggregation['rounding'] == 'nearest_tie_worse'

    # -- primitives -------------------------------------------------------
    def _value(self, score):
        return Fraction(score) if self.method == 'linear' else math.exp(5 - score)

    def nearest(self, scale, weighted):
        """Weighted average of (code, weight) pairs, rounded to a rating code."""
        items = [(code, Fraction(weight)) for code, weight in weighted if code in self.scores[scale] and weight]
        total = sum(weight for _, weight in items)
        if not items or total <= 0:
            return None
        average = sum(weight * self._value(self.scores[scale][code]) for code, weight in items) / total
        candidates = sorted(self.codes[scale])
        best = None
        for score in (candidates if self.tie_worse else reversed(candidates)):
            distance = abs(self._value(score) - average)
            if best is None or distance < best[0]:
                best = (distance, score)
        return self.codes[scale][best[1]]

    def cell_net(self, inherent, qrm):
        if inherent not in self.scores['inherentRisk'] or qrm not in self.scores['qrm']:
            return None
        return self.document['netRiskHeatMap']['matrix'][inherent][qrm]

    def adjusted_qrm(self, qrm, compliance, internal_audit):
        tree = self.document.get('controlFunctionDecisionTree', {}).get('matrix')
        if not tree or qrm is None or compliance not in self.scores['qrm'] or internal_audit not in self.scores['qrm']:
            return qrm, False
        return tree[qrm][compliance][internal_audit], True

    def composite(self, overall_net, support, tier=None):
        if overall_net is None or support is None:
            return {'rating': None, 'options': [], 'tier': None, 'notApplicable': False}
        config = self.document['compositeMatrix']
        outcomes = config['matrix'][overall_net][support]
        tier = tier or config.get('defaultTier', 'upper')
        if not outcomes:
            return {'rating': None, 'options': [], 'tier': None, 'notApplicable': True}
        index = 1 if tier == 'lower' and len(outcomes) == 2 else 0
        return {'rating': outcomes[index], 'options': list(outcomes), 'tier': tier if len(outcomes) == 2 else None, 'notApplicable': False}

    # -- assessment -------------------------------------------------------
    def calculate(self, sections, tier=None):
        risk_areas = [area['code'] for area in self.document.get('riskAreas', [])]
        ram = [s for s in sections if s.get('type') == 'ram']
        activity_ids = list(dict.fromkeys(s.get('activityId') for s in ram))
        cells, activities, issues = {}, [], []
        assessed = {'updated', 'carried_forward_reviewed'}
        for section in ram:
            calculated = self.cell_net(section.get('inherentRisk'), section.get('riskManagement'))
            applicable = section.get('state') != 'not_applicable'
            recorded = section.get('netRisk')
            cells[section['id']] = {
                'sectionId': section['id'], 'activityId': section.get('activityId'), 'riskType': section.get('riskType'),
                'applicable': applicable, 'inherentRisk': section.get('inherentRisk'), 'qrm': section.get('riskManagement'),
                'calculatedNetRisk': calculated if applicable else None, 'recordedNetRisk': recorded if applicable else None,
                'differs': bool(applicable and calculated and recorded and calculated != recorded),
                'judgmentReason': section.get('judgmentReason') or section.get('overlayReason'),
                'confirmed': section.get('state') in assessed}
        for activity_id in activity_ids:
            members = [s for s in ram if s.get('activityId') == activity_id and s.get('state') != 'not_applicable']
            first = next(s for s in ram if s.get('activityId') == activity_id)
            importance = first.get('importance', first.get('materiality'))
            importance = importance if isinstance(importance, (int, float)) and not isinstance(importance, bool) and importance > 0 else 0
            pending = [s['id'] for s in members if s.get('inherentRisk') not in self.scores['inherentRisk'] or s.get('riskManagement') not in self.scores['qrm']]
            complete = bool(members) and not pending
            inherent = self.nearest('inherentRisk', [(s.get('inherentRisk'), 1) for s in members]) if complete else None
            qrm = self.nearest('qrm', [(s.get('riskManagement'), 1) for s in members]) if complete else None
            adjusted, functions_applied = self.adjusted_qrm(qrm, first.get('complianceRating'), first.get('internalAuditRating'))
            activities.append({
                'activityId': activity_id, 'label': first.get('label', activity_id).split(' / ')[0], 'importance': importance or None,
                'inherentRisk': inherent, 'qrm': qrm, 'adjustedQrm': adjusted, 'controlFunctionsApplied': functions_applied,
                'netRisk': self.cell_net(inherent, adjusted) if complete else None, 'complete': complete,
                'pendingSectionIds': pending, 'provisional': any(s.get('state') not in assessed for s in members),
                'applicableCells': len(members)})
            if not importance:
                issues.append({'code': 'IMPORTANCE_MISSING', 'activityId': activity_id, 'message': first.get('label', activity_id).split(' / ')[0] + ' has no importance, so it carries no weight in the overall ratings.'})
        if activities and not any(a['controlFunctionsApplied'] for a in activities):
            issues.append({'code': 'CONTROL_FUNCTIONS_NOT_RECORDED', 'message': 'Compliance and Internal Audit ratings are not recorded for these activities, so the control-function decision tree was not applied.'})
        present = {s.get('activityId') for s in ram}
        for mandatory in self.document.get('mandatoryActivities', []):
            if not any(str(a).lower().endswith(mandatory['code']) for a in present):
                issues.append({'code': 'MANDATORY_ACTIVITY_MISSING', 'message': mandatory['label'] + ' (' + ', '.join(r['label'] for r in mandatory.get('rows', [])) + ') is mandatory in the BSP template but not present in this assessment.'})
        weight = {a['activityId']: a['importance'] or 0 for a in activities}
        columns = {}
        for area in risk_areas:
            members = [s for s in ram if s.get('riskType') == area and s.get('state') != 'not_applicable']
            columns[area] = {
                'inherentRisk': self.nearest('inherentRisk', [(s.get('inherentRisk'), weight.get(s.get('activityId'), 0)) for s in members]),
                'qrm': self.nearest('qrm', [(s.get('riskManagement'), weight.get(s.get('activityId'), 0)) for s in members]),
                'netRisk': self.nearest('inherentRisk', [(cells[s['id']]['calculatedNetRisk'], weight.get(s.get('activityId'), 0)) for s in members]),
                'cells': len(members)}
        all_complete = bool(activities) and all(a['complete'] for a in activities if a['applicableCells'])
        overall = self.nearest('inherentRisk', [(a['netRisk'], a['importance'] or 0) for a in activities]) if all_complete else None
        support_sections = [s for s in sections if s.get('type') == 'support']
        components = [{'sectionId': s['id'], 'component': s.get('label', '').split(' / ')[-1].replace('_', ' ').capitalize(), 'rating': s.get('rating')} for s in support_sections]
        support_complete = bool(components) and all(c['rating'] in self.scores['qrm'] for c in components)
        support = self.nearest('qrm', [(c['rating'], 1) for c in components]) if support_complete else None
        composite = self.composite(overall, support, tier)
        if composite['notApplicable']:
            issues.append({'code': 'COMPOSITE_NOT_APPLICABLE', 'message': self.document['compositeMatrix'].get('notApplicableNote', 'No composite rating is defined for this combination.')})
        return {
            'cells': cells, 'activities': activities, 'columns': columns,
            'overallNetRisk': overall, 'overallSupport': support, 'supportComponents': components,
            'composite': composite, 'complete': all_complete and support_complete,
            'differingCells': sorted(k for k, v in cells.items() if v['differs']),
            'unexplainedDifferences': sorted(k for k, v in cells.items() if v['differs'] and not v['judgmentReason']),
            'issues': issues}


def summary(document, document_hash):
    """Public, display-ready subset of the methodology for the browser."""
    labels = {scale: {level['code']: level['label'] for level in _levels(document, scale)}
              for scale in ('inherentRisk', 'qrm', 'netRisk', 'support', 'composite')}
    return {'id': document['id'], 'version': document['version'], 'hash': document_hash, 'title': document.get('title'),
            'status': document['status'], 'statusLabel': document.get('statusLabel'), 'source': document.get('source'),
            'labels': labels, 'scaleTitles': {k: v.get('title') for k, v in document['scales'].items()},
            'riskAreas': document.get('riskAreas', []), 'netRiskHeatMap': document['netRiskHeatMap']['matrix'],
            'aggregation': document['aggregation'], 'compositeTiers': document['compositeMatrix'].get('tiers', []),
            'defaultTier': document['compositeMatrix'].get('defaultTier'), 'judgment': document.get('judgment', {}),
            'openQuestions': document.get('openQuestions', [])}


def label(scale, code):
    document, _ = load()
    return next((level['label'] for level in _levels(document, scale) if level['code'] == code), str(code).replace('_', ' '))


def contract():
    document, document_hash = load()
    return {'id': document['id'], 'version': document['version'], 'hash': document_hash, 'status': document['status']}


def calculate(sections, tier=None):
    document, document_hash = load()
    result = Engine(document).calculate(sections, tier)
    result['methodology'] = {'id': document['id'], 'version': document['version'], 'hash': document_hash, 'status': document['status']}
    return result


def judgment_required(before, after):
    """A save that changes ratings so the net risk differs from the calculation needs a reason."""
    document, _ = load()
    if not document.get('judgment', {}).get('requireReasonWhenNetRiskDiffers'):
        return None
    if after.get('type') != 'ram' or after.get('state') != 'updated':
        return None
    keys = ('inherentRisk', 'riskManagement', 'netRisk')
    if all(before.get(k) == after.get(k) for k in keys):
        return None
    calculated = Engine(document).cell_net(after.get('inherentRisk'), after.get('riskManagement'))
    if calculated is None or calculated == after.get('netRisk'):
        return None
    reason = after.get('judgmentReason')
    if isinstance(reason, str) and reason.strip():
        return None
    return calculated


def read(store, assessment):
    """Calculations for the draft, latest submission, approved and applied RAM versions."""
    document, document_hash = load()
    result = {'methodology': summary(document, document_hash), 'versions': {}}
    if not assessment:
        return result
    from .ram_application import applied_version_id
    engine = Engine(document)
    targets = [('draft', assessment.get('currentDraftId'), 'AssessmentDraft'),
               ('submitted', assessment.get('lastSubmittedVersionId'), 'AssessmentVersion'),
               ('approved', assessment.get('approvedVersionId'), 'AssessmentVersion'),
               ('applied', applied_version_id(assessment), 'AssessmentVersion')]
    for role, ref, kind in targets:
        if not ref:
            continue
        if ref in result['versions']:
            result['versions'][ref]['roles'].append(role)
            continue
        row = store.get(kind, ref)
        if not row or row['institutionId'] != assessment['institutionId'] or row.get('assessmentId') != assessment['id']:
            continue
        frozen = row.get('ramCalculation')
        if frozen:
            calc = copy.deepcopy(frozen)
        else:
            # Drafts are recalculated live. Versions frozen before this engine
            # existed are recalculated for display only and say so.
            calc = engine.calculate(row.get('sections', []), row.get('compositeTier'))
            calc['methodology'] = {'id': document['id'], 'version': document['version'], 'hash': document_hash,
                                   'status': document['status'], 'appliedRetrospectively': kind == 'AssessmentVersion'}
        result['versions'][ref] = {**calc, 'roles': [role], 'frozen': bool(frozen)}
    return result
