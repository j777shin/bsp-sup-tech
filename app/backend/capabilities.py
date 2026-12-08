"""Bounded synthetic analytical examples, not reproductions of BSP trained models."""
import datetime as dt
import re
from decimal import Decimal
from .core import require, uid, utc_now
from . import evidence
from .portfolio import inventory

DSIB_EXAMPLES = {'INS-0001'}  # Explicit synthetic example: GRP-ORIENT's lead only.
RUNNABLE = {'idea', 'pulse', 'alert'}


def eligible(fixture, iid, capability):
    bank = next((b for b in fixture['tables']['Institution'] if b['institution_id'] == iid), {})
    from .nbfi import BANK_TYPES
    if bank.get('institution_type') not in BANK_TYPES:return False
    return capability == 'pulse' or (capability == 'idea' and iid in DSIB_EXAMPLES) or (capability == 'alert' and bank.get('institution_type') in {'rural_bank', 'thrift_bank'})


def _check(fixture, iid, capability, period):
    require(isinstance(capability, str) and capability in RUNNABLE, 422, 'CAPABILITY_UNAVAILABLE', 'This capability has a proposed adapter, not a runnable BSP service.')
    require(isinstance(period, str) and period in {'2026Q2', '2026Q3'}, 422, 'INVALID_PERIOD', 'Choose a supported reporting quarter.')
    require(eligible(fixture, iid, capability), 422, 'CAPABILITY_SCOPE', 'IDeA requires the explicitly designated synthetic DSIB; ALERT requires a rural or thrift bank.')


def _percent(value):
    require(isinstance(value, str) and re.fullmatch(r'\d{1,3}(?:\.\d{1,6})?', value), 422, 'INVALID_NUMBER', 'Enter a percentage between 0 and 100 with at most six decimal places.')
    number = Decimal(value)
    require(0 <= number <= 100, 422, 'INVALID_NUMBER', 'Percentages must be between 0 and 100.')
    return format(number, 'f')


def read(store, actor, iid, period, fixture):
    result = inventory()
    for item in result['capabilities']:
        item['legacyPeriodSupported']=period in {'2026Q2','2026Q3'}
        item['eligible'] = item['id'] in RUNNABLE and item['legacyPeriodSupported'] and eligible(fixture, iid, item['id'])
        if item['id'] == 'fss-draft':
            from .ai_provider import configuration_status
            item['inference'] = configuration_status().get('executionMode', 'test fixture or unavailable') + ' (actual saved run determines execution evidence)'
    result['syntheticDesignation'] = 'Explicit synthetic DSIB example; fixture group lead, not an official designation' if iid in DSIB_EXAMPLES else None
    result['inputs'] = [r for r in store.list('CapabilityInput', iid) if r['period'] == period]
    result['runs'] = []
    for row in store.list('CapabilityRun', iid):
        if row['period'] != period:
            continue
        output = store.get('EvidenceVersion', row['outputEvidenceVersionId'])
        try:
            evidence.assert_current_inputs(store, output)
            stale = False
        except Exception as error:
            from .core import DomainError
            if not isinstance(error, DomainError): raise
            stale = True
        result['runs'].append({**row, 'stale': stale})
    return result


def handle(store, actor, command, resource_id, iid, payload):
    if command not in {'capability.saveInputs', 'capability.run'}:
        return None
    require(actor['role'] == 'officer', 403, 'FORBIDDEN', 'An officer prepares analytical evidence.')
    from .service import fixture
    if command == 'capability.saveInputs':
        require(set(payload) <= {'capabilityId', 'period', 'currentPercent', 'priorPercent', 'headline', 'excerpt', 'asOf'}, 400, 'UNSUPPORTED_FIELD', 'Use only supported source fields.')
        capability, period = payload.get('capabilityId'), payload.get('period')
        _check(fixture(), iid, capability, period)
        require(resource_id == f'CAPIN-{iid}-{period}-{capability}', 422, 'CONTEXT_MISMATCH', 'Use the exact case input identifier.')
        old = store.get('CapabilityInput', resource_id)
        require(not old or (old['institutionId'] == iid and old['capabilityId'] == capability and old['period'] == period), 422, 'CONTEXT_MISMATCH', 'Input context changed.')
        as_of = payload.get('asOf')
        require(isinstance(as_of, str), 422, 'INVALID_DATE', 'Give an as-of date.')
        try: dt.date.fromisoformat(as_of)
        except ValueError: require(False, 422, 'INVALID_DATE', 'Give an ISO as-of date.')
        values = {'asOf': as_of}
        if capability == 'pulse':
            for field, limit in (('headline', 300), ('excerpt', 6000)):
                value = payload.get(field)
                require(isinstance(value, str) and 0 < len(value.strip()) <= limit, 422, 'INVALID_SOURCE', 'Give a bounded fictional headline and excerpt.')
                values[field] = value.strip()
            content = f"SYNTHETIC MARKET SOURCE — no real news\nInstitution: {iid}; period: {period}; as of: {as_of}\nHeadline: {values['headline']}\nExcerpt: {values['excerpt']}\nSource claims are unverified; market language is not proof of misconduct."
        else:
            values.update({k: _percent(payload.get(k)) for k in ('currentPercent', 'priorPercent')})
            content = f"SYNTHETIC REPORTORIAL SOURCE\nInstitution: {iid}; period: {period}; as of: {as_of}\nCurrent NPL ratio: {values['currentPercent']}%.\nPrevious-quarter NPL ratio: {values['priorPercent']}%.\nIllustrative supplied inputs, not an official return or BSP trained model."
        document_id = 'EVDOC-' + resource_id
        # Generic evidence corrections also advance this document. Allocate from
        # its immutable history, never the independent CapabilityInput revision.
        document = store.get('EvidenceDocument', document_id)
        used_versions = {v['version'] for v in store.list('EvidenceVersion', iid) if v['documentId'] == document_id}
        successor = document['revision'] + 1 if document else 1
        while str(successor) in used_versions:
            successor += 1
        item = evidence._normalize({'documentId': document_id, 'title': f'Synthetic {capability.upper()} source inputs', 'sourceOwner': 'Synthetic demonstration author', 'period': period, 'receivedDate': as_of, 'version': str(successor), 'content': content, 'qualityStatus': 'verified'}, iid, 0)
        item['reason'] = 'Officer corrected the synthetic analytical source inputs.'
        source, _ = evidence._write_version(store, actor, iid, item, correction=bool(document))
        data = {'capabilityId': capability, 'period': period, 'values': values, 'sourceVersionId': source['id'], 'dataMode': 'synthetic', 'updatedBy': actor['id'], 'updatedAt': utc_now()}
        result = store.save('CapabilityInput', resource_id, data) if old else store.create('CapabilityInput', resource_id, iid, data)
    else:
        require(set(payload) == {'sourceVersionId'}, 400, 'UNSUPPORTED_FIELD', 'Name only the exact source version to analyze.')
        row = store.get('CapabilityInput', resource_id)
        require(row and row['institutionId'] == iid, 404, 'NOT_FOUND', 'Save source inputs first.')
        capability, period = row['capabilityId'], row['period']
        _check(fixture(), iid, capability, period)
        require(payload['sourceVersionId'] == row['sourceVersionId'], 409, 'SOURCE_CORRECTED', 'The input changed; inspect the current source before running.')
        source = store.get('EvidenceVersion', row['sourceVersionId'])
        document = store.get('EvidenceDocument', source['documentId'])
        require(document['currentVersionId'] == source['id'], 409, 'SOURCE_CORRECTED', 'The underlying source was corrected; save and inspect current inputs.')
        values = row['values']; run_id = uid('CAPRUN')
        if capability == 'pulse':
            words = re.findall(r'[a-z]+', values['excerpt'].lower())
            negative = sum(w in {'delay', 'loss', 'decline', 'concern', 'risk'} for w in words)
            positive = sum(w in {'improved', 'growth', 'profit', 'resilient', 'recovery'} for w in words)
            calculation = {'negativeTerms': negative, 'positiveTerms': positive}
            conclusion = f'Illustrative term counts: {negative} caution terms and {positive} positive terms. This is a word-count screen, not sentiment inference or a misconduct finding.\nFictional excerpt: ' + values['excerpt']
        else:
            current, prior = Decimal(values['currentPercent']), Decimal(values['priorPercent'])
            delta = current - prior
            calculation = {'currentPercent': str(current), 'priorPercent': str(prior), 'changePP': str(delta)}
            conclusion = f'Current NPL ratio: {current}%; previous-quarter ratio: {prior}%; change: {delta:+} percentage points. No approved threshold or rating is inferred.'
            if capability == 'alert':
                year, quarter = int(period[:4]), int(period[-1]); start = year * 4 + quarter - 1
                calculation['horizon'] = [{'period': f'{(start+n)//4}Q{(start+n)%4+1}', 'percent': str(current + delta*n) if 0 <= current + delta*n <= 100 else None} for n in range(1, 5)]
                conclusion += '\nFour-quarter illustrative linear trend (not BSP forecast): ' + '; '.join(f"{p['period']}: {p['percent']}%" if p['percent'] is not None else f"{p['period']}: outside percentage bounds; unavailable" for p in calculation['horizon'])
        method = 'illustrative-term-count/v1' if capability == 'pulse' else 'illustrative-adjacent-quarter/v1'
        inputs = [{'versionId': source['id'], 'documentId': source['documentId'], 'contentHash': source['contentHash']}]
        content = f"SYNTHETIC ANALYTICAL OUTPUT — {capability.upper()}-inspired prototype\nInstitution: {iid}; period: {period}; as of: {values['asOf']}\nAnalytical review: {conclusion}\nMethod: {method}. BSP model version unknown; external BSP connection unavailable.\nInput source: {source['id']}\nOriginal support:\n{source['content']}\nThis evidence supports human review only; it does not approve an assessment or update the RAM."
        item = evidence._normalize({'documentId': 'EVDOC-' + run_id, 'title': f'{capability.upper()}-inspired analytical review — synthetic', 'sourceOwner': 'Local prototype analytical example', 'period': period, 'receivedDate': values['asOf'], 'version': '1', 'content': content, 'qualityStatus': 'verified'}, iid, 0)
        item['provenance'] = {'capabilityRunId': run_id, 'capabilityId': capability, 'inputs': inputs, 'dataMode': 'synthetic', 'inferenceMode': 'illustrative_algorithm', 'externalConnection': 'unavailable', 'bspModelVersion': None, 'methodVersion': method}
        output, _ = evidence._write_version(store, actor, iid, item)
        result = store.create('CapabilityRun', run_id, iid, {'capabilityId': capability, 'period': period, 'asOf': values['asOf'], 'recordedAt': utc_now(), 'actorId': actor['id'], 'inputs': inputs, 'outputEvidenceVersionId': output['id'], 'outputContentHash': output['contentHash'], 'calculation': calculation, 'validation': {'schema': 'synthetic-capability/v1', 'sourceIdentity': 'validated', 'arithmetic': 'Decimal percentages or declared word counts; not model quality'}, **item['provenance']}, immutable=True)
        store.save('CapabilityInput', resource_id, {**row, 'lastRunId': run_id})
    store.audit(actor, command, 'CapabilityRun' if command.endswith('run') else 'CapabilityInput', result['id'], iid, details={'sourceVersionId': result.get('sourceVersionId'), 'outputEvidenceVersionId': result.get('outputEvidenceVersionId')})
    store.outbox('capability.changed', uid('EVT'), iid, {'resourceId': result['id'], 'command': command})
    return result
