"""Authorized master coverage and task navigation; never an official BSP register."""
from collections import Counter
from . import analytics,evidence as evidence_module,nbfi
from .core import digest,require,DomainError

ROSTER_GAP = 'Authoritative BSP institution IDs, licensing/status history, complete bank/NBFI coverage, official DSIB designations and a dated roster feed were not supplied.'

def read(store,actor,query,document):
    iid=query['institution'];period=query['period']
    master=document['tables']['Institution'];permitted=[b for b in master if b['institution_id'] in actor['institutions']]
    bank_ids=[b['institution_id'] for b in permitted if b['institution_type'] in nbfi.BANK_TYPES]
    financial=analytics.read(store,{**actor,'institutions':bank_ids},{'institution':iid if iid in bank_ids else bank_ids[0],'period':period},document) if bank_ids else None
    metrics={r['id']:r for r in financial['rows']} if financial else {};rows=[]
    for bank in permitted:
        bid=bank['institution_id'];metric=metrics.get(bid,{})
        points=[m['current'] for m in metric.get('metrics',[])]
        available=sum(p.get('value') is not None for p in points)
        state='source_review_required' if any(p.get('quality') in {'ambiguous','source_review_required'} for p in points) else 'complete' if available==4 else 'partial' if available else 'unavailable'
        count=4
        if bid==nbfi.ID:
            data=nbfi.read(store,period);count=3
            available=sum(m['current'] is not None for m in data['metrics'])
            state='source_review_required' if data.get('sourceReviewRequired') else 'complete' if available==count else 'partial' if available else 'unavailable'
        assessments=[a for a in store.list('Assessment',bid) if a['period']==period]
        evidence=[e for e in store.list('EvidenceVersion',bid) if e.get('period')==period]
        current_ids={d['currentVersionId'] for d in store.list('EvidenceDocument',bid)}
        fresh=[]
        for version in evidence:
            if version['id'] not in current_ids:continue
            try:evidence_module.assert_current_inputs(store,version);fresh.append(version)
            except DomainError:pass
        actions=[a for a in store.list('Action',bid) if a.get('status')!='closed']
        concerns=[c for c in store.list('Concern',bid) if c.get('status') not in {'closed','dismissed'}]
        rows.append({**bank,'financialStatus':state,'availableMetrics':available,'metricCount':count,
                     'evidenceCount':len(fresh),'assessmentCount':len(assessments),
                     'openConcerns':len(concerns),'openActions':len(actions),
                     'nextReview':min((c['nextReviewDate'] for c in concerns if c.get('nextReviewDate')),default=None)})
    selected=next(b for b in rows if b['institution_id']==iid)
    search=query.get('instSearch','');require(isinstance(search,str) and len(search)<=200,422,'INVALID_FILTER','Use a name or reference of up to200 characters.')
    matches=[b for b in rows if (not search or search.casefold() in (b['name']+' '+b['short_name']+' '+b['institution_id']).casefold())
             and (not query.get('instClass') or b['institution_type']==query['instClass'])
             and (not query.get('instGroup') or b.get('group_id')==query['instGroup'])
             and (not query.get('instData') or b['financialStatus']==query['instData'])]
    users={r['user_id']:r['display_name'] for r in document['tables']['User']}
    departments={r['department_id']:r for r in document['tables']['Department']}
    return {'coverage':{'source':'synthetic/output/dsp_synthetic_data.json · Institution + synthetic/nbfi_demo.json',
            'generatedBy':document['meta']['generated_by'],'asOf':document['meta']['as_of'],
            'dataMode':'Synthetic fictional institutions','masterCount':len(master),'authorizedCount':len(rows),
            'types':dict(Counter(b['institution_type'] for b in permitted)),
            'bankCount':sum(b['institution_type'] in nbfi.BANK_TYPES for b in master),'nbfiCount':sum(b['institution_id']==nbfi.ID for b in master),
            'authoritative':False,'rosterGap':ROSTER_GAP,'masterHash':digest(master)},
            'rows':rows,'matches':matches,'profile':{**selected,'accountOfficer':users.get(selected['account_officer_user_id'],'Unassigned'),
            'department':departments.get(selected['department_id'],{}),'syntheticDSIB':iid=='INS-0001'},
            'period':period,'financial':financial['detail'] if financial and iid in bank_ids else None}
