"""Scoped supervisory analytics over immutable synthetic reporting snapshots.

Published ratios are not pooled ratios: no underlying denominators are supplied.
All displayed financial values, deltas, medians and baselines are computed here.
"""
import csv
import datetime as dt
import io
from decimal import Decimal, localcontext
from .core import require, digest, uid, utc_now, DomainError
from . import evidence, indicators

CODES = ('NPL_RATIO', 'CAR', 'LCR', 'ROA')
QUARTERS = tuple(shift for shift in [f'{y}Q{q}' for y in range(2023,2027) for q in range(1,5)] if '2023Q4' <= shift <= '2026Q3')
BOUNDS = {'NPL_RATIO': (0, 100), 'CAR': (0, 100), 'LCR': (0, 10000), 'ROA': (-100, 100)}

def dec(value):
    return Decimal(str(value))

def txt(value):
    return indicators.decimal_text(value) if value is not None else None

def quarter(day):
    return day[:4] + 'Q' + str((int(day[5:7]) - 1) // 3 + 1)

def shift(period, n):
    i = int(period[:4]) * 4 + int(period[-1]) - 1 + n
    return f'{i//4}Q{i%4+1}'

def median(values):
    values = sorted(values)
    if not values: return None
    i = len(values)//2
    return values[i] if len(values)%2 else (values[i-1]+values[i])/2

def _source_doc(source_id):
    return 'EVDOC-AN-' + source_id

def _point(store, rows, definition, period, adjustment=None):
    candidates = [r for r in rows if quarter(r['reference_period']) == period]
    if not candidates:
        return {'period': period, 'value': None, 'quality': 'missing', 'reason': 'No usable reported observation with an approved definition', 'sourceRefs': []}
    series = {(r.get('source_system'), r['indicator_id']) for r in candidates}
    if len(series) != 1:
        return {'period': period, 'value': None, 'quality': 'ambiguous', 'reason': 'Conflicting source series require review', 'sourceRefs': [r['id'] for r in candidates]}
    day = max(r['reference_period'] for r in candidates)
    closing = [r for r in candidates if r['reference_period'] == day]
    if len(closing) != 1:
        return {'period': period, 'value': None, 'quality': 'ambiguous', 'reason': 'Conflicting observations on the closing date', 'sourceRefs': [r['id'] for r in closing]}
    row = closing[0]
    value = dec(row['value'])*100 if row.get('value') is not None else None
    point = {'period': period, 'value': txt(value), 'rawValue': str(row['value']) if row.get('value') is not None else None,
             'unit': '%', 'referenceDate': day, 'sourceId': row['id'], 'sourceHash': digest(row),
             'source': row.get('source_system'), 'definitionId': row['indicator_id'], 'submissionId': row.get('submission_id'),
             'quality': 'reported' if value is not None else 'missing', 'sourceRefs': [row['id']], 'working': False}
    document = store.get('EvidenceDocument', _source_doc(row['id']))
    current = store.get('EvidenceVersion', document['currentVersionId']) if document else None
    if adjustment:
        point['adjustment'] = adjustment
        if not current or current['id'] != adjustment['sourceEvidenceVersionId'] or not current.get('analyticalSource'):
            return {**point, 'value': None, 'quality': 'source_review_required', 'reason': 'Working source corrected outside analytics; inspect and save a reconciled input.'}
        point.update(value=adjustment['valuePercent'], rawValue=txt(dec(adjustment['valuePercent'])/100),
                     working=True, quality='working_adjustment', evidenceVersionId=current['id'])
    elif current:
        if not current.get('analyticalSource') or current['analyticalSource'].get('rawValue') != point['rawValue']:
            return {**point, 'value': None, 'quality': 'source_review_required', 'reason': 'Source document corrected; an officer must reconcile the numerical input.'}
        point['evidenceVersionId'] = current['id']
    return point

def _baseline(series, iid, bank_type):
    # A baseline cannot mix definitions/sources, compress gaps or project from
    # an older observation while pretending the current quarter was available.
    suffix=[]
    current=series[-1] if series else {}
    identity=tuple(current.get(k) for k in ('source','definitionId','unit'))
    expected=current.get('period')
    for point in reversed(series):
        if point.get('value') is None or point['period']!=expected or tuple(point.get(k) for k in ('source','definitionId','unit'))!=identity:break
        suffix.append(point);expected=shift(point['period'],-1)
    usable=[(p['period'],dec(p['value'])) for p in reversed(suffix)]
    result = {'anomaly': None, 'forecast': None}
    if iid == 'INS-0001' and len(usable) >= 7:
        history = [v for _, v in usable[:-1]][-8:]
        centre = median(history); mad = median([abs(v-centre) for v in history])
        score = (usable[-1][1]-centre)/(Decimal('1.4826')*mad) if mad else None
        result['anomaly'] = {'method': 'Historical median / MAD robust z-score', 'trainingPoints': len(history),
                             'median': txt(centre), 'mad': txt(mad), 'score': txt(score.quantize(Decimal('.01'))) if score is not None else None,
                             'flag': abs(score) >= Decimal('3.5') if score is not None else None,
                             'note': 'IDeA-inspired statistical screen for the explicit synthetic DSIB only; 3.5 is a declared prototype statistical cut-off, not BSP risk policy or a trained BSP model.'}
    if bank_type in {'rural_bank', 'thrift_bank'} and len(usable) >= 8 and all(shift(usable[i-1][0],1)==usable[i][0] for i in range(1,len(usable))):
        def fit(values, horizon):
            n = Decimal(len(values)); xm = (n-1)/2; ym = sum(values)/n
            slope = sum((Decimal(i)-xm)*(v-ym) for i,v in enumerate(values))/sum((Decimal(i)-xm)**2 for i in range(len(values)))
            return [ym+slope*(Decimal(len(values)+i)-xm) for i in range(horizon)]
        values = [v for _,v in usable][-12:]
        predicted = fit(values,4); prior_predictions = fit(values[:-2],2)
        mae = sum(abs(a-b) for a,b in zip(prior_predictions,values[-2:]))/2
        naive = sum(abs(values[-3]-v) for v in values[-2:])/2
        result['forecast'] = {'method': 'Ordinary least-squares linear trend baseline', 'trainingPoints': len(values),
                              'points': [{'period':shift(usable[-1][0],i+1), 'value':txt(v.quantize(Decimal('.01'))) if 0 <= v <= 100 else None} for i,v in enumerate(predicted)],
                              'backtestMAE':txt(mae.quantize(Decimal('.01'))), 'persistenceMAE':txt(naive.quantize(Decimal('.01'))), 'backtestN':2,
                              'note':'ALERT-inspired four-quarter NPL baseline for rural/thrift banks. Two held-out historical quarters are an exploratory check, not evidence of BSP forecasting accuracy.'}
    return result

def _own_facts(metric):
    def stable(value):
        if isinstance(value,dict):return {k:stable(v) for k,v in value.items() if k!='evidenceVersionId'}
        if isinstance(value,list):return [stable(v) for v in value]
        return value
    return stable({k:metric[k] for k in ('code','name','definitionId','formula','direction','current','previous','change','movement','series','baseline')})

def read(store, actor, query, fixture):
    period = query.get('period','2026Q3'); require(period in QUARTERS,422,'INVALID_PERIOD','Choose a supported working quarter.')
    kind = query.get('analyticsType',''); selected = query.get('analyticsInstitution',''); code = query.get('metric','NPL_RATIO')
    require(code in CODES,422,'INVALID_METRIC','Choose one of the four defined reporting indicators.')
    from .nbfi import BANK_TYPES,ID as NBFI_ID
    banks = [b for b in fixture['tables']['Institution'] if b['institution_id'] in actor['institutions'] and b['institution_type'] in BANK_TYPES]
    if query.get('institution')==NBFI_ID or query.get('analyticsInstitution')==NBFI_ID:
        require(NBFI_ID in actor['institutions'],403,'FORBIDDEN','This institution is outside your permitted portfolio.')
        require(False,422,'NOT_APPLICABLE','Use the NBFI workspace. Bank ratios and the published20-bank Power BI snapshot do not cover this NBFI.')
    types = sorted({b['institution_type'] for b in banks})
    require(not kind or kind in types,422,'INVALID_FILTER','Choose an authorized institution type.')
    require(not selected or selected in {b['institution_id'] for b in banks},403,'FORBIDDEN','This institution is outside your permitted portfolio.')
    filtered = [b for b in banks if (not kind or b['institution_type']==kind) and (not selected or b['institution_id']==selected)]
    defs = {d['indicator_id']:d for d in fixture['tables']['IndicatorDefinition']}
    definitions = {c:next(d for d in defs.values() if d['code']==c and d['status']=='approved') for c in CODES}
    sources = [r for r in store.list('SourceIndicatorValue') if r['institutionId'] in actor['institutions'] and defs.get(r['indicator_id'],{}).get('code') in CODES and quarter(r['reference_period'])<=period]
    grouped = {}
    for r in sources:
        definition=defs[r['indicator_id']]
        if definition['status']=='approved' and definition['effective_from']<=r['reference_period'] and (not definition.get('effective_to') or r['reference_period']<definition['effective_to']):
            grouped.setdefault((r['institutionId'],definition['code']),[]).append(r)
    adjustments = {(a['institutionId'],a['period'],a['indicatorCode']):a for a in store.list('AnalyticalInput') if a['institutionId'] in actor['institutions']}
    quarters = sorted({quarter(r['reference_period']) for r in sources})[-12:]
    prepared = {}
    for b in banks:
        iid=b['institution_id']; metrics=[]
        for c in CODES:
            definition=definitions[c]; rows=grouped.get((iid,c),[])
            series=[_point(store,rows,definition,q,adjustments.get((iid,q,c))) for q in quarters]
            by_q={p['period']:p for p in series}; current=by_q.get(period,{'period':period,'value':None,'quality':'missing'}); previous=by_q.get(shift(period,-1),{'period':shift(period,-1),'value':None,'quality':'missing'})
            definition=defs.get(current.get('definitionId'),definition)
            compatible=current.get('source')==previous.get('source') and current.get('definitionId')==previous.get('definitionId')
            delta=dec(current['value'])-dec(previous['value']) if current['value'] is not None and previous['value'] is not None and compatible else None
            movement='missing' if delta is None else 'stable' if delta==0 else 'adverse' if ((delta>0)==(definition['direction']=='higher_is_worse')) else 'improved'
            metric={'code':c,'name':definition['name'],'unit':'%','definitionId':definition['indicator_id'],'formula':definition['formula'],'direction':definition['direction'],
                    'current':current,'previous':previous,'change':txt(delta),'movement':movement,'series':series,
                    'baseline':_baseline(series,iid,b['institution_type']) if c=='NPL_RATIO' else {'anomaly':None,'forecast':None}}
            metric['factsHash']=digest(_own_facts(metric)); metrics.append(metric)
        concerns=[r for r in store.list('Concern',iid) if r['status'] not in {'closed','dismissed'}]
        adverse=sum(m['movement']=='adverse' for m in metrics)
        prepared[iid]={'id':iid,'name':b['name'],'institutionType':b['institution_type'],'peerGroupId':b['peer_group_id'],'assetsBn':str(b['total_assets_php_bn']),
                       'metrics':metrics,'openConcerns':len(concerns),'adverseCount':adverse,'priorityReason':f'{adverse} adverse indicator movement(s); {len(concerns)} outstanding concern(s)'}
    rows=[prepared[b['institution_id']] for b in filtered]
    rows.sort(key=lambda r:(-r['adverseCount'],-r['openConcerns'],r['name']))
    def aggregate(q):
        values=[dec(m['value']) for r in rows for metric in r['metrics'] if metric['code']==code for m in metric['series'] if m['period']==q and m['value'] is not None]
        return {'period':q,'value':txt(median(values)),'n':len(values)}
    trend=[aggregate(q) for q in quarters]; cur=aggregate(period); prev=aggregate(shift(period,-1))
    iid=query.get('institution') or (banks[0]['institution_id'] if banks else None)
    require(iid in prepared,403,'FORBIDDEN','Choose an authorized institution.')
    detail=prepared[iid].copy();bank=next(b for b in banks if b['institution_id']==iid)
    detail['selected']=next(m.copy() for m in detail['metrics'] if m['code']==code)
    for metric in detail['metrics']:
        peer_banks=[b for b in banks if b['peer_group_id']==bank['peer_group_id']]
        values=[dec(m['current']['value']) for b in peer_banks for m in prepared[b['institution_id']]['metrics'] if m['code']==metric['code'] and m['current']['value'] is not None and m['current'].get('definitionId')==metric['current'].get('definitionId')]
        metric['peer']={'median':txt(median(values)),'n':len(values),'authorizedMembers':len(peer_banks),'scope':'Authorized members of the same fixture peer group, including selected institution; unweighted median.'}
    detail['selected']=next(m for m in detail['metrics'] if m['code']==code)
    detail['concerns']=[r for r in store.list('Concern',iid) if r['status'] not in {'closed','dismissed'}]
    detail['signals']=[r for r in store.list('Signal',iid) if r.get('indicator_id')==definitions[code]['indicator_id'] and r.get('status') not in {'closed','dismissed'}][:12]
    assessments=[a for a in store.list('Assessment',iid) if a['period']==period]
    detail['assessment']=assessments[0] if len(assessments)==1 else None
    if detail['assessment']:
        a=detail['assessment'];detail['approvedVersion']=store.get('AssessmentVersion',a.get('approvedVersionId')) if a.get('approvedVersionId') else None
    detail['captures']=[r for r in store.list('AnalyticalCapture',iid) if r['period']==period and r['indicatorCode']==code]
    detail['notes']=[r for r in store.list('AnalyticalNote',iid) if r['period']==period and r['indicatorCode']==code]
    detail['explanations']=[r for r in store.list('AnalyticalExplanation',iid) if r['period']==period and r['indicatorCode']==code]
    detail['explanationVersions']=[r for r in store.list('AnalyticalExplanationVersion',iid) if r['period']==period and r['indicatorCode']==code]
    return {'filters':{'period':period,'institutionType':kind,'institutionId':selected,'indicatorCode':code},
            'options':{'periods':list(reversed(QUARTERS)),'types':types,'institutions':[{'id':b['institution_id'],'name':b['name'],'type':b['institution_type']} for b in banks],
                       'metrics':[{'code':c,'name':definitions[c]['name'],'unit':'%'} for c in CODES]},
            'scope':{'authorizedCount':len(banks),'filteredCount':len(rows),'readOnly':actor['role'] not in {'officer','reviewer'}},
            'summary':{'available':cur['n'],'missing':len(rows)-cur['n'],'currentMedian':cur['value'],'previousMedian':prev['value'],'previousN':prev['n'],
                       'change':txt(dec(cur['value'])-dec(prev['value'])) if cur['value'] is not None and prev['value'] is not None else None,
                       'deteriorating':sum(any(m['movement']=='adverse' for m in r['metrics']) for r in rows),'concerns':sum(r['openConcerns'] for r in rows)},
            'rows':rows,'trend':trend,'detail':detail,'nativeAdjustments':any(p.get('working') or p.get('quality')=='source_review_required' for r in rows for m in r['metrics'] for p in m['series']),
            'method':'Published fraction ratios ×100. Latest dated observation in each quarter within an exact source/definition series; conflicting series are unavailable. Unweighted medians omit missing values and show n; no pooled ratios or invented denominators. Adjacent-quarter changes are percentage points. Review order is adverse movement count then open concern count, not a risk rating.'}

def _ensure_source(store, actor, iid, point, metric):
    doc_id=_source_doc(point['sourceId']); doc=store.get('EvidenceDocument',doc_id)
    if doc:return store.get('EvidenceVersion',doc['currentVersionId'])
    content=f"SYNTHETIC REPORTED ANALYTICAL SOURCE\nInstitution: {iid}\nIndicator: {metric['name']} ({metric['code']})\nReporting quarter: {point['period']}\nReference date: {point['referenceDate']}\nReported value: {point['value']}%\nOriginal fraction ratio: {point['rawValue']}\nSource system: {point['source']}\nImmutable source value: {point['sourceId']}\nSource hash: {point['sourceHash']}\nDefinition: {point['definitionId']}\nSubmission: {point.get('submissionId')}\nFormula definition: {metric['formula']}\nUnderlying numerator/denominator are not supplied; no pooled ratio is calculated."
    item=evidence._normalize({'documentId':doc_id,'title':metric['name']+' — analytical source','sourceOwner':point['source'] or 'Synthetic reporting source','period':point['period'],'receivedDate':point['referenceDate'],'version':'1','content':content,'qualityStatus':'verified'},iid,0)
    item['analyticalSource']={'rawValue':point['rawValue'],'sourceId':point['sourceId']}
    return evidence._write_version(store,actor,iid,item)[0]

def handle(store, actor, command, rid, iid, payload):
    if command=='analytics.explain':
        from .analytics_assistant import request
        return request(store,actor,rid,iid,payload)
    if command not in {'analytics.adjust','analytics.capture','analytics.saveNote'}:return None
    require(actor['role']=='officer',403,'FORBIDDEN','An officer saves analytical sources and working material.')
    from .service import fixture
    code=payload.get('indicatorCode');period=payload.get('period')
    require(isinstance(code,str) and code in CODES and isinstance(period,str) and period in QUARTERS,422,'INVALID_CONTEXT','Choose a supported indicator and working quarter.')
    data=read(store,actor,{'institution':iid,'period':period,'metric':code},fixture());metric=data['detail']['selected'];current=metric['current']
    if command=='analytics.saveNote':
        require(set(payload)=={'indicatorCode','period','captureId','text'},400,'UNSUPPORTED_FIELD','Save only text and its exact analytical context.')
        capture=store.get('AnalyticalCapture',payload['captureId']);require(capture and capture['institutionId']==iid and capture['indicatorCode']==code and capture['period']==period,422,'CONTEXT_MISMATCH','Choose the saved analytical context.')
        require(isinstance(payload['text'],str) and 0<len(payload['text'].strip())<=20000,422,'INVALID_TEXT','Give bounded investigation notes.')
        result=store.create('AnalyticalNote',rid,iid,{'indicatorCode':code,'period':period,'captureId':capture['id'],'text':payload['text'].strip(),'savedBy':actor['id'],'savedAt':utc_now()},immutable=True)
    else:
        require(payload.get('factsHash')==metric['factsHash'],409,'ANALYTICS_CHANGED','The analytical inputs changed. Inspect the current facts before saving.')
        require(current.get('sourceId'),422,'SOURCE_UNAVAILABLE','A unique reported source is required.')
        if command=='analytics.adjust':
            require(set(payload)=={'indicatorCode','period','factsHash','valuePercent','reason'},400,'UNSUPPORTED_FIELD','Use the reported percentage and a reason.')
            require(rid==f'ANIN-{iid}-{period}-{code}',422,'CONTEXT_MISMATCH','Use the exact analytical input identifier.')
            value=indicators.decimal(payload['valuePercent']);low,high=BOUNDS[code];require(low<=value<=high,422,'INVALID_VALUE','Value is outside the defined prototype reporting bounds.')
            require(isinstance(payload['reason'],str) and 0<len(payload['reason'].strip())<=2000,422,'REASON_REQUIRED','Explain this synthetic working adjustment.')
            original=_ensure_source(store,actor,iid,{**current,'value':current.get('value') or current.get('adjustment',{}).get('valuePercent')},metric)
            doc=store.get('EvidenceDocument',original['documentId']);label=str(doc['revision']+1)
            while any(v['documentId']==doc['id'] and v['version']==label for v in store.list('EvidenceVersion',iid)):label=str(int(label)+1)
            content=f"SYNTHETIC WORKING REPORTING ADJUSTMENT — not an official return\nInstitution: {iid}\nIndicator: {metric['name']} ({code}); reporting quarter: {period}\nReference date: {current['referenceDate']}\nWorking reported value: {txt(value)}%\nOriginal immutable source value: {current['sourceId']} / {current['sourceHash']}\nPrior displayed fraction: {current.get('rawValue')}\nReason: {payload['reason'].strip()}\nNumerator/denominator not supplied. This adjustment changes analytical working views, not an approved assessment or RAM."
            item=evidence._normalize({'documentId':doc['id'],'title':metric['name']+' — working analytical source','sourceOwner':'Officer supplied synthetic working input','period':period,'receivedDate':current['referenceDate'],'version':label,'content':content,'qualityStatus':'unverified'},iid,0)
            item['analyticalSource']={'rawValue':txt(value/100),'sourceId':current['sourceId']};item['reason']=payload['reason'].strip()
            source=evidence._write_version(store,actor,iid,item,correction=True)[0]
            values={'indicatorCode':code,'period':period,'valuePercent':txt(value),'sourceId':current['sourceId'],'sourceEvidenceVersionId':source['id'],'reason':payload['reason'].strip(),'updatedAt':utc_now(),'updatedBy':actor['id']}
            result=store.save('AnalyticalInput',rid,values) if store.get('AnalyticalInput',rid) else store.create('AnalyticalInput',rid,iid,values)
        else:
            require(set(payload)=={'indicatorCode','period','factsHash'},400,'UNSUPPORTED_FIELD','Capture only the exact selected analytical facts.')
            require(current['value'] is not None,409,'SOURCE_REVIEW_REQUIRED','Reconcile the source before capturing analytical evidence.')
            inputs=[]
            for point in metric['series']:
                if point['value'] is None or not point.get('sourceId'):continue
                source=_ensure_source(store,actor,iid,point,metric);evidence.assert_current_inputs(store,source)
                inputs.append({'versionId':source['id'],'documentId':source['documentId'],'contentHash':source['contentHash']})
            facts=_own_facts(metric)
            content=f"SYNTHETIC ANALYTICAL REVIEW\nInstitution: {iid}; period: {period}\nIndicator: {metric['name']}\nCurrent {'working' if current.get('working') else 'published synthetic'} reported value: {current['value']}%; previous quarter: {metric['previous']['value']}%; change: {metric['change']} percentage points.\nMovement: {metric['movement']}; direction: {metric['direction']}.\nMethod: latest reported quarter observation; comparison is adjacent quarter in the same source/definition.\nUnderlying source quality: {'officer-supplied working adjustment; verification pending' if current.get('working') else 'synthetic reporting snapshot'}.\nHistorical support:\n"+'\n'.join(f"{p['period']}: {p['value']}%; reference {p.get('referenceDate')}; source {p.get('sourceId')}" for p in metric['series'])+f"\nStatistical baseline (exploratory only): {metric['baseline']}\nForecast points apply only to their listed future quarters; no current-period forecast, confidence interval or significance test is supplied. Prototype statistical flags are exploratory; they do not establish an official risk, significance or causal conclusion.\nObservations are distinct from hypotheses. No cause, misconduct or official rating is inferred. Peer values are excluded from this institution evidence package to preserve access boundaries."
            item=evidence._normalize({'documentId':'EVDOC-'+rid,'title':metric['name']+' — captured analytical review','sourceOwner':'Local supervisory analytics over synthetic reports','period':period,'receivedDate':current['referenceDate'],'version':'1','content':content,'qualityStatus':'verified'},iid,0)
            if any(store.get('EvidenceVersion',ref['versionId']).get('qualityStatus')!='verified' for ref in inputs):item['qualityStatus']='unverified'
            item['provenance']={'inputs':inputs,'analyticalCaptureId':rid,'dataMode':'synthetic','inferenceMode':'deterministic_calculation','factsHash':metric['factsHash']}
            output=evidence._write_version(store,actor,iid,item)[0]
            result=store.create('AnalyticalCapture',rid,iid,{'indicatorCode':code,'period':period,'factsHash':metric['factsHash'],'evidenceVersionId':output['id'],'facts':facts,'recordedAt':utc_now(),'recordedBy':actor['id']},immutable=True)
    store.audit(actor,command,'AnalyticalCapture' if command=='analytics.capture' else 'AnalyticalInput' if command=='analytics.adjust' else 'AnalyticalNote',result['id'],iid,details={'period':period,'indicatorCode':code})
    store.outbox('analytics.changed',uid('EVT'),iid,{'resourceId':result['id'],'command':command})
    return result

def export_csv(data):
    out=io.StringIO();writer=csv.writer(out)
    writer.writerow(['Institution ID','Institution','Institution type','Period',*[c+' (%)' for c in CODES],'Selected metric','Previous selected (%)','Change (pp)','Open concerns','Review reason'])
    for row in data['rows']:
        selected=next(m for m in row['metrics'] if m['code']==data['filters']['indicatorCode'])
        writer.writerow([row['id'],row['name'],row['institutionType'],data['filters']['period'],*[m['current']['value'] if m['current']['value'] is not None else '' for m in row['metrics']],selected['code'],selected['previous']['value'] or '',selected['change'] or '',row['openConcerns'],row['priorityReason']])
    return out.getvalue()
