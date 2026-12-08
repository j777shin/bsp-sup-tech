"""A fictional NBFI case; no bank rules, BSP models, PSGC or issuance authority."""
import datetime as dt
import copy
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from . import evidence
from .core import digest, require, utc_now, DomainError

ID = 'NBFI-0001'
BANK_TYPES = {'universal_commercial_bank', 'cooperative_bank', 'digital_bank', 'thrift_bank', 'rural_bank'}
FIXTURE = Path(__file__).resolve().parents[2] / 'synthetic/nbfi_demo.json'

def fixture():
    return json.loads(FIXTURE.read_text())

def catalogue(document):
    document=copy.deepcopy(document)
    if not any(r['institution_id']==ID for r in document['tables']['Institution']):
        document['tables']['Institution'].append(fixture()['institution'])
    document['meta']['extensions'] = [{'source':'synthetic/nbfi_demo.json','mode':'Explicitly fictional NBFI extension'}]
    return document

def seed(store):
    # Independent missing-only import works on both old and fresh databases.
    for report in fixture()['reports']:
        docid = 'EVDOC-NBFI-' + report['period']
        if store.get('EvidenceDocument', docid):
            continue
        item = evidence._normalize({'documentId': docid, 'title': 'Fictional NBFI financial and branch return · ' + report['period'],
            'sourceOwner': 'Sample Bayan Pawnshop · fictional management', 'period': report['period'],
            'receivedDate': report['referenceDate'], 'version': '1', 'content': json.dumps(report, indent=2),
            'qualityStatus': 'unverified'}, ID, 0)
        evidence._write_version(store, {'id': 'synthetic-nbfi-import'}, ID, item)

def _unique_fields(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('Duplicate documentary field')
        result[key]=value
    return result

def _report(store, period):
    doc = store.get('EvidenceDocument', 'EVDOC-NBFI-' + period)
    if not doc:
        return None
    source = store.get('EvidenceVersion', doc['currentVersionId'])
    evidence.assert_current_inputs(store, source)
    try:
        report = json.loads(source['content'],object_pairs_hook=_unique_fields)
        require(report['institutionId'] == ID and report['period'] == period, 422, 'NBFI_SOURCE_REVIEW', 'The source institution or reporting period changed.')
        day = dt.date.fromisoformat(report['referenceDate'])
        require(f'{day.year}Q{(day.month-1)//3+1}' == period, 422, 'NBFI_SOURCE_REVIEW', 'Source date is outside the selected period.')
        figures = report['figuresPHPmn']
        required = {'assets','liabilities','equity','pledgedAdvances','pastDueAdvances','cash','shortTermPayables'}
        require(isinstance(figures,dict) and set(figures) == required and all(isinstance(v, str) and re.fullmatch(r'\d{1,10}(?:\.\d{1,6})?',v) for v in figures.values()), 422, 'NBFI_SOURCE_REVIEW', 'Inspect bounded monetary figures in PHP millions without exponent notation.')
        values = {k: Decimal(v) for k,v in figures.items()}
        require(all(v.is_finite() and 0 <= v <= Decimal('1000000000') for v in values.values()) and values['pastDueAdvances'] <= values['pledgedAdvances'], 422, 'NBFI_SOURCE_REVIEW', 'Inspect nonnegative balances and past-due amounts.')
        require(isinstance(report['pastDueDefinition'], str) and 0 < len(report['pastDueDefinition']) <= 1000, 422, 'NBFI_SOURCE_REVIEW', 'The past-due definition is missing.')
        locations = report['locations']
        require(isinstance(locations, list) and 0 < len(locations) <= 50 and all(isinstance(r, dict) and set(r) == {'branchId','address','city','region'} and all(isinstance(v,str) and 0 < len(v.strip()) <= 240 for v in r.values()) for r in locations), 422, 'NBFI_SOURCE_REVIEW', 'Inspect bounded branch fields.')
    except (ValueError, KeyError, TypeError, InvalidOperation):
        raise DomainError(422, 'NBFI_SOURCE_REVIEW', 'The current NBFI return is unreadable. Reconcile its exact source; no prior values are substituted.') from None
    refs = {'versionId': source['id'], 'documentId': doc['id'], 'contentHash': source['contentHash']}
    return {'report': report, 'values': values, 'source': refs, 'qualityStatus': source['qualityStatus']}

def _value(value):
    return format(value.quantize(Decimal('.01')), 'f') if value is not None else None

def read(store, period):
    drafts = [r for r in store.list('NBFIFollowupDraft', ID) if r['period'] == period]
    decisions = [r for r in store.list('NBFIFollowupReview', ID) if r['period'] == period]
    result = {'period': period, 'available': False, 'metrics': [], 'locations': [], 'sources': [], 'drafts': drafts, 'reviews': decisions,
              'method': 'Deterministic descriptive calculations on fictional PHP-million returns; no regulatory thresholds, rating or prediction. Bank NPL/CAR/LCR, IDeA, ALERT and bank RAM are not applicable.',
              'externalConnection': 'No TANAW or SENTRIX service connected; no official PSGC lookup supplied.'}
    try:
        current = _report(store, period)
        if not current:
            return {**result, 'message': 'No NBFI return exists in this reporting period. Choose Q2 or Q3 2026; no values are fabricated.'}
        # Never substitute Q2 for an arbitrary historical quarter.
        previous = _report(store, '2026Q2') if period == '2026Q3' else None
        def facts(r):
            v = r['values']
            return [v['assets'], v['pastDueAdvances']/v['pledgedAdvances']*100 if v['pledgedAdvances'] else None,
                    v['cash']/v['shortTermPayables'] if v['shortTermPayables'] else None]
        now = facts(current); prior = facts(previous) if previous else [None]*3
        names = [('assets','Reported assets','PHP million','Reported total assets'), ('past_due','Past-due pledged advances','%','Past-due advances / pledged advances ×100; fictional management definition'), ('cash_cover','Cash / short-term payables','×','Cash / short-term payables; not a regulatory LCR')]
        metrics = [{'code': code, 'name': name, 'unit': unit, 'formula': formula, 'current': _value(n), 'previous': _value(p), 'change': _value(n-p) if n is not None and p is not None else None} for (code,name,unit,formula),n,p in zip(names,now,prior)]
        if previous and current['report']['pastDueDefinition'].strip()!=previous['report']['pastDueDefinition'].strip():
            metrics[1].update(previous=None,change=None,
                comparisonIssue='Past-due definitions differ between quarters; no comparable previous value or percentage-point change is calculated.',
                previousDefinition=previous['report']['pastDueDefinition'],currentDefinition=current['report']['pastDueDefinition'])
        rows = []
        for raw in current['report']['locations']:
            city = ' '.join(raw['city'].strip().split()).casefold()
            canonical = 'Quezon City' if city in {'q.c.', 'quezon city'} else None
            rows.append({'branchId': raw['branchId'], 'rawAddress': raw['address'], 'rawCity': raw['city'], 'rawRegion': raw['region'],
                         'candidateCity': canonical, 'candidateRegion': 'NCR' if raw['region'].strip().casefold() == 'ncr' else None,
                         'psgcCode': None, 'status': 'Candidate only · human and official PSGC verification required'})
        sources = [current['source']] + ([previous['source']] if previous else [])
        facts_data = {'period': period, 'metrics': metrics, 'locations': rows, 'sources': sources,
                      'figuresPHPmn': current['report']['figuresPHPmn'], 'referenceDate': current['report']['referenceDate'],
                      'pastDueDefinition': current['report']['pastDueDefinition'],
                      'balanceDifferencePHPmn': _value(current['values']['assets']-current['values']['liabilities']-current['values']['equity'])}
        result.update(facts_data, available=True, factsHash=digest(facts_data), qualityStatus=current['qualityStatus'], message='Fictional management figures; documentary verification remains required.')
    except DomainError as error:
        result['message'] = str(error)
        result['sourceReviewRequired'] = True
    for draft in drafts:
        draft['contextStatus'] = 'current' if result.get('factsHash') == draft['factsHash'] else 'stale'
    return result

def handle(store, actor, command, rid, iid, payload):
    if command not in {'nbfi.saveFollowup','nbfi.reviewFollowup'}:
        return None
    require(iid == ID, 422, 'NBFI_SCOPE', 'Use the fictional NBFI workspace.')
    from .service import PERIODS
    period = payload.get('period')
    require(isinstance(period,str) and period in PERIODS,422,'INVALID_PERIOD','Choose a supported reporting period.')
    data = read(store, period)
    require(data['available'],409,'NBFI_SOURCE_REVIEW','Reconcile the current NBFI source before preparing follow-up.')
    if command == 'nbfi.saveFollowup':
        require(actor['role'] == 'officer',403,'FORBIDDEN','An NBFI officer prepares follow-up wording.')
        require(set(payload) == {'period','factsHash','text','deadline'},400,'UNSUPPORTED_FIELD','Save bounded wording, due date and exact analysis context.')
        require(payload['factsHash'] == data['factsHash'],409,'CONTEXT_CHANGED','The source analysis changed; inspect it before saving new wording.')
        require(isinstance(payload['text'],str) and 0 < len(payload['text'].strip()) <= 12000,422,'INVALID_TEXT','Provide bounded follow-up wording.')
        try:
            require(isinstance(payload['deadline'],str),422,'INVALID_DATE','Choose an ISO due date.')
            dt.date.fromisoformat(payload['deadline'])
        except ValueError:
            raise DomainError(422,'INVALID_DATE','Choose an ISO due date.') from None
        value = {'period':period, 'text':payload['text'].strip(), 'deadline':payload['deadline'], 'factsHash':data['factsHash'],
                 'sources':data['sources'], 'analysis':{k:data[k] for k in ('metrics','locations','figuresPHPmn','referenceDate')},
                 'preparedBy':actor['id'], 'preparedAt':utc_now(), 'status':'awaiting_wording_review', 'executionMode':'human_authored', 'dispatchMode':'not_sent'}
        result = store.create('NBFIFollowupDraft',rid,iid,{**value,'contentHash':digest(value)},immutable=True)
    else:
        require(actor['role'] == 'reviewer',403,'FORBIDDEN','Use a separate NBFI reviewer.')
        require(set(payload) == {'period','draftId','contentHash','decision','reason'},400,'UNSUPPORTED_FIELD','Review the exact saved follow-up wording.')
        require(isinstance(payload['draftId'],str),422,'INVALID_CONTEXT','Choose an exact draft identifier.')
        draft = store.get('NBFIFollowupDraft',payload['draftId'])
        require(draft and draft['institutionId'] == iid and draft['period'] == period and draft['contentHash'] == payload['contentHash'],409,'EXACT_VERSION_MISMATCH','Inspect the exact saved wording version.')
        require(draft['factsHash'] == data['factsHash'],409,'SOURCE_CORRECTED','The source changed. Preserve this history and prepare new wording.')
        require(draft['preparedBy'] != actor['id'],403,'FORBIDDEN','A separate reviewer must inspect the wording.')
        require(isinstance(payload['decision'],str) and payload['decision'] in {'wording_reviewed','returned'} and isinstance(payload['reason'],str) and 0 < len(payload['reason'].strip()) <= 4000,422,'REASON_REQUIRED','Choose a decision and give a rationale.')
        require(not any(r['draftId'] == draft['id'] for r in data['reviews']),409,'ALREADY_REVIEWED','This exact wording has already been reviewed.')
        result = store.create('NBFIFollowupReview',rid,iid,{'period':period,'draftId':draft['id'],'contentHash':draft['contentHash'],'sources':draft['sources'],
            'decision':payload['decision'],'reason':payload['reason'].strip(),'reviewedBy':actor['id'],'reviewedAt':utc_now(),'noAuthorityTransition':True},immutable=True)
    store.audit(actor,command,'NBFIPreparation',rid,iid,details={'period':period,'noAuthorityTransition':True})
    store.outbox('nbfi.preparation_saved',rid,iid,{'command':command})
    return result
