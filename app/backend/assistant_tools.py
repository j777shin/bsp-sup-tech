"""Narrow authorized preparation tools for the bounded assessment workflow.

There are no approval, dispatch, closure, URL, SQL or shell tools. Source text
cannot add tools or change the selected institution, section, period or budgets.
"""
import copy
import re
from decimal import Decimal, InvalidOperation

from .core import digest, require, uid, utc_now

WORKFLOW_VERSION = 'bounded-assessment/v1'
LIMITS = {'maxSteps': 12, 'maxSourceVersions': 12, 'maxObservationVersions': 12,
          'maxInputBytes': 300000, 'maxProviderSeconds': 60, 'maxCompletionTokens': 12000,
          'maxCompletionTokensPerCall': 3000, 'maxModelCalls': 4, 'maxToolCalls': 4}
_NUMBER = re.compile(r'(?<![A-Za-z0-9_])[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)')
_QUANTITY = re.compile(r'(?<![A-Za-z0-9_])([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))\s*(%|pp\b|percentage points?\b|percent\b)', re.I)


def step(store, run, tool, inputs, result, status='succeeded'):
    """Append a bounded factual outcome; never store private reasoning/secrets."""
    previous = [s for s in store.list('AssistantStep', run['institutionId']) if s.get('runId') == run['id']]
    require(len(previous) < LIMITS['maxSteps'], 422, 'STEP_BUDGET_EXCEEDED', 'The preparation step budget was exhausted.')
    return store.create('AssistantStep', uid('RAMSTEP'), run['institutionId'], {
        'runId': run['id'], 'assessmentId': run['assessmentId'], 'period': run['period'],
        'sequence': len(previous) + 1, 'tool': tool, 'status': status,
        'input': inputs, 'result': result, 'createdAt': utc_now()}, immutable=True)


def assemble(store, actor, assessment, section, observation_ids):
    """Retrieve exact approved context and compute source-bound comparisons."""
    iid = assessment['institutionId']
    require(iid in actor.get('institutions', []) and actor.get('role') == 'officer',
            403, 'FORBIDDEN', 'This assessment preparation is outside your authorized scope.')
    require(isinstance(observation_ids, list) and len(observation_ids) <= 12 and
            all(isinstance(ref, str) for ref in observation_ids) and len(set(observation_ids)) == len(observation_ids),
            422, 'INVALID_MANIFEST', 'Choose at most twelve distinct observation versions.')
    baseline = store.get('AssessmentVersion', assessment.get('approvedVersionId'))
    baseline_section = None
    if baseline:
        require(baseline['institutionId'] == iid and baseline.get('assessmentId') == assessment['id'],
                403, 'FORBIDDEN', 'The approved baseline belongs to another assessment.')
        baseline_section = next((copy.deepcopy(s) for s in baseline['sections'] if s['id'] == section['id']), None)
    observations, calculations, definitions = [], [], []
    from .indicator_views import compare_observation
    for ref in observation_ids:
        observation = store.get('Observation', ref)
        require(observation and observation['institutionId'] == iid, 403, 'FORBIDDEN', 'An observation is outside the authorized institution.')
        require(observation.get('period') == assessment['period'], 422, 'CONTEXT_MISMATCH', 'Every observation must belong to the selected reporting period.')
        definition = store.get('IndicatorDefinition', observation.get('definitionId'))
        require(definition and observation.get('unit') == definition.get('unit'),
                422, 'UNIT_MISMATCH', 'The observation must match its exact indicator definition and unit.')
        observations.append(copy.deepcopy(observation))
        definitions.append({key: copy.deepcopy(definition.get(key)) for key in
                            ('id', 'code', 'name', 'unit', 'version', 'definition', 'status', 'businessValidation')})
        comparison = compare_observation(observation, store.list('Observation', iid))
        calculations.append({'observationId': ref, 'definitionId': definition['id'],
                             'indicatorCode': observation['indicatorCode'], 'period': observation['period'],
                             'value': observation.get('value'), 'unit': observation['unit'],
                             'qualityStatus': observation.get('qualityStatus'),
                             'change': comparison['sourceChange'],
                             'percentagePointChange': comparison['value'] if comparison['unit'] == 'pp' else None,
                             'comparison': comparison})
    return {'observations': observations, 'indicatorCalculations': calculations,
            'approvedBaseline': {'versionId': baseline['id'] if baseline else None,
                                 'contentHash': digest(baseline) if baseline else None,
                                 'section': baseline_section, 'changed': baseline_section != section},
            'methodology': {'templateVersion': 'synthetic-ram/v1', 'mapping': {'sectionId': section['id'],
                            'basis': 'Officer-selected stable section identifier', 'requiresHumanConfirmation': True},
                            'definitions': definitions,
                            'status': 'Synthetic demonstration; BSP methodology and authority validation required.'}}


def _numbers(text):
    return {Decimal(match) for match in _NUMBER.findall(text)}


def _quantities(text):
    return {(Decimal(value), 'pp' if unit.lower().startswith(('pp', 'percentage point')) else '%')
            for value, unit in _QUANTITY.findall(text)}


def execute(manifest, name, arguments):
    """Typed read-only operations over the exact authorized input package.

    The worker must recheck live authorization before calling this function.
    No argument can broaden the frozen source set or selected assessment.
    """
    require(isinstance(arguments, dict), 422, 'AI_INVALID_TOOL', 'Tool arguments must be an object.')
    if name == 'search_evidence':
        require(set(arguments) == {'query'} and isinstance(arguments.get('query'), str) and len(arguments['query']) <= 200,
                422, 'AI_INVALID_TOOL', 'Search requires a bounded query within the selected evidence package.')
        query = arguments['query'].casefold().strip()
        return {'sources': [{'versionId': s['id'], 'title': s['title'], 'qualityStatus': s.get('qualityStatus'),
                             'contentHash': s['contentHash']} for s in manifest['evidence']
                            if not query or query in (str(s.get('title', '')) + '\n' + s['content']).casefold()]}
    if name == 'read_evidence_version':
        require(set(arguments) == {'versionId'} and isinstance(arguments.get('versionId'), str),
                422, 'AI_INVALID_TOOL', 'Read requires one exact selected version identifier.')
        source = next((s for s in manifest['evidence'] if s['id'] == arguments['versionId']), None)
        require(source, 403, 'FORBIDDEN', 'The tool cannot read evidence outside the frozen authorized package.')
        return {'versionId': source['id'], 'contentHash': source['contentHash'], 'qualityStatus': source.get('qualityStatus'),
                'lines': [{'number': index, 'text': line} for index, line in enumerate(source['content'].splitlines(), 1)]}
    if name in {'get_approved_assessment', 'get_methodology_version'}:
        require(not arguments, 422, 'AI_INVALID_TOOL', 'This tool accepts no context-changing arguments.')
        return copy.deepcopy(manifest['approvedBaseline' if name == 'get_approved_assessment' else 'methodology'])
    if name == 'calculate_indicator':
        require(set(arguments) == {'observationId'} and isinstance(arguments.get('observationId'), str),
                422, 'AI_INVALID_TOOL', 'Calculation requires one selected observation identifier.')
        calculation = next((o for o in manifest['indicatorCalculations'] if o['observationId'] == arguments['observationId']), None)
        require(calculation, 403, 'FORBIDDEN', 'The tool cannot calculate an observation outside the authorized package.')
        return copy.deepcopy(calculation)
    require(False, 422, 'AI_INVALID_TOOL', 'The requested tool is not available to this workflow.')


def quality_issues(manifest, output):
    """Conservative machine checks, separate from expert factual validation."""
    issues = []
    evidence = manifest['evidence']
    for source in evidence:
        if source.get('qualityStatus') != 'verified':
            issues.append({'code': 'MISSING_VERIFICATION', 'severity': 'warning',
                           'message': 'Check required: source ' + source['id'] + ' is ' + str(source.get('qualityStatus') or 'unverified') + '.'})
        if source.get('id') != source.get('documentCurrentVersionId'):
            issues.append({'code': 'HISTORICAL_SOURCE', 'severity': 'warning',
                           'message': 'Source changed: the selected immutable version is historical; inspect its successor.'})
    if not manifest.get('approvedBaseline', {}).get('section'):
        issues.append({'code': 'MISSING_BASELINE_MAPPING', 'severity': 'warning',
                       'message': 'Missing evidence: no approved section with this stable identifier is available.'})
    if not manifest.get('observations'):
        issues.append({'code': 'MISSING_ANALYTICAL_INPUT', 'severity': 'warning',
                       'message': 'Missing evidence: no analytical observation was selected; do not infer a quantitative assessment.'})
    groups = {}
    for observation in manifest.get('observations', []):
        key = (observation['indicatorCode'], observation['period'])
        groups.setdefault(key, set()).add((observation.get('value'), observation.get('unit')))
    if any(len(values) > 1 for values in groups.values()):
        issues.append({'code': 'CONFLICTING_OBSERVATIONS', 'severity': 'warning',
                       'message': 'Conflicting evidence: selected observations report different values or units for the same indicator and period. Resolve source precedence manually.'})
    allowed, allowed_quantities = set(), set()
    for citation in output['citations']:
        allowed.update(_numbers(citation['quote']))
        allowed_quantities.update(_quantities(citation['quote']))
    for calculation in manifest.get('indicatorCalculations', []):
        for key in ('value', 'change', 'percentagePointChange'):
            value = calculation.get(key)
            if value is not None:
                try:
                    number = Decimal(str(value))
                    if number.is_finite():
                        allowed.add(number)
                        if key == 'value' and calculation.get('unit') == '%':
                            allowed.add(number * 100)
                            allowed_quantities.add((number * 100, '%'))
                        if key == 'percentagePointChange' or (key == 'value' and calculation.get('unit') == 'pp'):
                            allowed_quantities.add((number, 'pp'))
                except InvalidOperation:
                    pass
    if _numbers(output['proposedWording']) - allowed:
        issues.append({'code': 'UNSUPPORTED_NUMERIC_TEXT', 'severity': 'error',
                       'message': 'Check required: proposed numeric text is absent from its cited passages and authorized indicator calculations. Edit it or select supporting evidence before adoption.'})
    if _quantities(output['proposedWording']) - allowed_quantities:
        issues.append({'code': 'NUMERIC_UNIT_MISMATCH', 'severity': 'error',
                       'message': 'Check required: a percentage or percentage-point statement does not match a cited quantity or the authorized decimal calculation. Review the value and unit before adoption.'})
    return issues
