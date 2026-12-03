"""Persisted, authorized source panels retained from the original prototype.

Source snapshots are synthetic imports, not live connectors or new approvals.
Local tickler additions are real append-only commands through the normal
concurrency, idempotency and audit transaction boundary.
"""
import datetime as dt
from decimal import Decimal
from .core import require, DomainError, digest, utc_now
from .indicator_views import resolve_analysis

CATEGORIES = {'board_and_management','strategy','market_event','news','regulatory_interaction','other'}
SOURCE_KINDS = {
 'ImpactRating':('ImpactRating','impact_rating_id'), 'Submission':('SourceSubmission','submission_id'),
 'IndicatorValue':('SourceIndicatorValue','value_id'), 'ValidationIssue':('ValidationIssue','validation_id'),
 'SupervisoryActivity':('SupervisoryActivity','activity_id'), 'TicklerEntry':('TicklerEntry','entry_id'),
 'RiskAssessment':('SourceAssessment','ram_id'), 'Override':('SourceOverride','override_id'),
 'CorrectiveAction':('SourceCorrectiveAction','cap_item_id'), 'SupervisoryDecision':('SourceDecision','sup_decision_id'),
 'Finding':('SourceFinding','finding_id'), 'ReviewTask':('SourceReviewTask','review_id'),
 'IndicatorDefinition':('SourceIndicatorDefinition','indicator_id'), 'ThresholdRule':('SourceThresholdRule','threshold_id'),
 'PeerStatistic':('SourcePeerStatistic','peer_stat_id'),
}
DIRECT_IDS = {'ImpactRating','Submission','IndicatorValue','ValidationIssue','SupervisoryActivity','TicklerEntry'}
GLOBAL_METADATA = {'IndicatorDefinition','ThresholdRule'}
PRIVATE_PEER_SCOPE = '__synthetic_peer_source__'


def _date(value):
    require(isinstance(value,str),422,'INVALID_DATE','Choose a calendar date.')
    try:return dt.date.fromisoformat(value)
    except ValueError:raise DomainError(422,'INVALID_DATE','Choose a valid calendar date.')


def seed(store, fixture):
    if store.setting('prototype-source-v1'):
        return
    tables=fixture['tables']
    institutions={r['institution_id']:r for r in tables['Institution']}
    ram={r['ram_id']:r['institution_id'] for r in tables['RiskAssessment']}
    submissions={r['submission_id']:r['institution_id'] for r in tables['Submission']}
    overrides={r['override_id']:ram.get(r['ram_id']) for r in tables['Override']}
    findings={r['finding_id']:r['institution_id'] for r in tables['Finding']}
    decisions={r['sup_decision_id']:r['institution_id'] for r in tables['SupervisoryDecision']}
    activities={r['activity_id']:r['institution_id'] for r in tables['SupervisoryActivity']}
    object_scopes={'risk_assessment':ram,'override':overrides,'finding':findings,'supervisory_decision':decisions,'report_of_examination':activities}
    for entity,(kind,pk) in SOURCE_KINDS.items():
        for source in tables[entity]:
            iid=source.get('institution_id')
            if entity=='ValidationIssue':iid=submissions.get(source['submission_id'])
            elif entity=='Override':iid=ram.get(source['ram_id'])
            elif entity=='ReviewTask':iid=object_scopes.get(source['object_type'],{}).get(source['object_id'])
            elif entity=='PeerStatistic':iid=PRIVATE_PEER_SCOPE
            if entity not in GLOBAL_METADATA and entity!='PeerStatistic' and iid not in institutions:
                continue
            rid=source[pk] if entity in DIRECT_IDS else 'SRC-'+source[pk]
            if store.lookup(rid)[1]:
                continue
            content={**source,'sourceMode':'synthetic_fixture','scenarioHistory':True,'originId':source[pk]}
            if entity=='TicklerEntry':content.update(entryDate=source['entry_date'],authorId=source['author_user_id'],sourceRef=source.get('source_ref'))
            store.create(kind,rid,iid,content,immutable=entity!='SupervisoryActivity')
    store.set_setting('prototype-source-v1',{'recordedAt':utc_now(),'fixture':'b4708b7 original synthetic source tables'})


def handle(store,actor,command,resource_id,institution_id,payload):
    if command!='tickler.add':return None
    require(actor['role']=='officer',403,'FORBIDDEN','Only an authorized officer can add a supervisory diary entry.')
    require(not(set(payload)-{'entryDate','category','text'}),400,'UNSUPPORTED_FIELD','The server records the author and recording time.')
    category=payload.get('category')
    require(category in CATEGORIES,422,'INVALID_CATEGORY','Choose a diary category.')
    date=_date(payload.get('entryDate'))
    from .service import business_date
    require(date<=dt.date.fromisoformat(business_date()),422,'FUTURE_ENTRY','The diary entry cannot be after the scenario business date.')
    text=payload.get('text')
    require(isinstance(text,str) and 0<len(text.strip())<=20000,422,'INVALID_TEXT','Enter diary text of at most 20,000 characters.')
    row=store.create('TicklerEntry',resource_id,institution_id,{'entryDate':date.isoformat(),'entry_date':date.isoformat(),'category':category,'text':text.strip(),'authorId':actor['id'],'author_user_id':actor['id'],'sourceRef':None,'source_ref':None,'recordedAt':utc_now(),'sourceMode':'local_record'},immutable=True)
    store.audit(actor,'tickler.add','TicklerEntry',row['id'],institution_id,reason='Officer diary entry recorded')
    store.outbox('tickler.recorded',row['id'],institution_id,{'entryId':row['id']})
    return row


def _rank(tier):return {'light':0,'standard':1,'full':2}.get(tier,-1)


def _projection(store, actor, fixture):
    scopes=set(actor['institutions']); original=fixture['tables']; result={}
    for entity,(kind,pk) in SOURCE_KINDS.items():
        result[entity]=[r for r in store.list(kind) if r['institutionId'] in scopes or entity in GLOBAL_METADATA]
    for kind,entity in [('Signal','Signal'),('InformationRequest','InformationRequest'),('SignalDecision','SignalDecision')]:
        result[entity]=[r for r in store.list(kind) if r['institutionId'] in scopes]
    # Signal status and ownership belong to the mutable supervisory state.
    states={r.get('signalId'):r for r in store.list('SignalState') if r['institutionId'] in scopes}
    result['Signal']=[{**r,'status':states.get(r['id'],{}).get('status',r.get('status')),'decide_by':states.get(r['id'],{}).get('decideBy',r.get('decide_by')),'assigned_to_user_id':states.get(r['id'],{}).get('ownerId',r.get('assigned_to_user_id'))} for r in result['Signal']]
    result['SignalDecision']=[{**r,'signal_id':r.get('signal_id',r.get('signalId')),'decision_type':r.get('decision_type',r.get('decisionType')),'decided_by_user_id':r.get('decided_by_user_id',r.get('actorId')),'decided_at':r.get('decided_at',r.get('recordedAt'))} for r in result['SignalDecision']]
    institutions=[r for r in original['Institution'] if r['institution_id'] in scopes]
    result['Institution']=institutions
    peer_ids={r['peer_group_id'] for r in institutions}; group_ids={r.get('group_id') for r in institutions}
    result['PeerGroup']=[r for r in original['PeerGroup'] if r['peer_group_id'] in peer_ids]
    result['FinancialGroup']=[{**r,'lead_institution_id':r['lead_institution_id'] if r['lead_institution_id'] in scopes else None} for r in original['FinancialGroup'] if r['group_id'] in group_ids]
    user_ids={r['account_officer_user_id'] for r in institutions}
    for rows in result.values():
        for row in rows:
            for key,value in row.items():
                if (key.endswith('_user_id') or key in {'authorId','ownerId','recordedBy'}) and isinstance(value,str):user_ids.add(value)
                elif key.endswith('_user_ids') and isinstance(value,list):user_ids.update(value)
    result['User']=[r for r in original['User'] if r['user_id'] in user_ids]
    department_ids={r['department_id'] for r in institutions}|{r['department_id'] for r in result['User']}
    result['Department']=[r for r in original['Department'] if r['department_id'] in department_ids]
    # Published full-peer source aggregates are disclosed only when every peer
    # institution is authorized. Other views receive their permitted subset.
    permitted_peers=[]
    all_banks=original['Institution']
    for row in store.list('SourcePeerStatistic'):
        members={r['institution_id'] for r in all_banks if r['peer_group_id']==row['peer_group_id']}
        if row['peer_group_id'] in peer_ids and members<=scopes:
            permitted_peers.append({**row,'sourceScope':'complete_authorized_peer_group'})
    # Where the full source aggregate is not authorized, calculate an explicitly
    # scoped distribution from persisted observations of permitted members only.
    complete_groups={row['peer_group_id'] for row in permitted_peers}
    institution_by_id={row['institution_id']:row for row in institutions}
    observations=[row for row in store.list('Observation') if row['institutionId'] in scopes and row.get('aggregation','individual')=='individual']
    groups={}
    for observation in observations:
        peer_id=institution_by_id[observation['institutionId']]['peer_group_id']
        if peer_id in complete_groups:continue
        groups.setdefault((peer_id,observation['indicatorCode'],observation['period']),[]).append(observation)
    for (peer_id,code,period),records in groups.items():
        member_records={}
        for observation in records:member_records.setdefault(observation['institutionId'],[]).append(observation)
        chosen=[values[0] for values in member_records.values() if len(values)==1 and values[0].get('value') is not None and values[0].get('qualityStatus') in {'published','verified'}]
        compatible=len({(row.get('unit'),row.get('definitionId')) for row in chosen})<=1
        values=sorted(Decimal(row['value']) for row in chosen) if compatible else []
        def percentile(p):
            if not values:return None
            position=Decimal(len(values)-1)*p;left=int(position);fraction=position-left
            return str(values[left]+(values[min(left+1,len(values)-1)]-values[left])*fraction)
        year,quarter=int(period[:4]),int(period[-1]);end=dt.date(year+1,1,1) if quarter==4 else dt.date(year,quarter*3+1,1)
        reference=(end-dt.timedelta(days=1)).isoformat()
        definition_id=chosen[0]['definitionId'] if chosen and compatible else records[0]['definitionId']
        permitted_peers.append({'id':'SUBSET-PEER-'+digest([peer_id,code,period])[:20],'peer_stat_id':'SUBSET-PEER-'+digest([peer_id,code,period])[:20],
                'peer_group_id':peer_id,'indicator_id':definition_id,'reference_period':reference,'median':percentile(Decimal('.5')),'p25':percentile(Decimal('.25')),'p75':percentile(Decimal('.75')),
                'n_institutions':len(values),'authorized_members':len({row['institution_id'] for row in institutions if row['peer_group_id']==peer_id}),
                'sourceScope':'authorized_subset','sourceMode':'authorized_subset','qualityReason':None if values else 'INCOMPARABLE_DEFINITIONS' if not compatible else 'NO_UNAMBIGUOUS_VALUES',
                'calculation':'Linear interpolation of persisted, distinct observations from permitted members; no full-peer aggregate disclosed.'})
    result['PeerStatistic']=permitted_peers
    return result


def _history(store,tables,iid):
    native=[r for r in store.list('Observation',iid)]
    source_definitions={r['indicator_id']:r for r in tables['IndicatorDefinition']}
    for observation in native:
        candidates=[row for row in tables['IndicatorValue'] if row['institutionId']==iid and source_definitions.get(row['indicator_id'],{}).get('code')==observation['indicatorCode'] and row.get('source_system')==observation.get('source') and row.get('reference_period')==observation.get('observationDate')]
        if len(candidates)==1:
            observation['submissionId']=candidates[0].get('submission_id')
            observation['sourceValueId']=candidates[0]['id']
    native_keys={(r['indicatorCode'],r['period'],r.get('source'),r.get('aggregation','individual')) for r in native}
    definition_rows={r['indicator_id']:r for r in tables['IndicatorDefinition']}
    source=[]
    for row in tables['IndicatorValue']:
        if row['institutionId']!=iid:continue
        definition=definition_rows.get(row['indicator_id'])
        if not definition:continue
        day=row['reference_period']; period=day[:4]+'Q'+str((int(day[5:7])-1)//3+1)
        code=definition['code']; key=(code,period,row.get('source_system'),'individual')
        if key in native_keys:continue
        active=definition['status']=='approved' and definition['effective_from']<=day and (not definition.get('effective_to') or day<definition['effective_to'])
        source.append({'id':row['id'],'institutionId':iid,'indicatorCode':code,'definitionId':row['indicator_id'],'period':period,'observationDate':day,'value':str(row['value']) if row.get('value') is not None else None,'unit':definition['unit'],'source':row.get('source_system'),'aggregation':'individual','groupId':None,'qualityStatus':'published' if active else 'unverified','qualityReason':None if active else 'SOURCE_DEFINITION_REQUIRES_VALIDATION','submissionId':row.get('submission_id'),'sourceSnapshot':True})
    return native+source


def _peer_context(tables,observations,iid,period,code,scopes):
    institution=next(r for r in tables['Institution'] if r['institution_id']==iid)
    peer=next((r for r in tables['PeerGroup'] if r['peer_group_id']==institution['peer_group_id']),None)
    definitions={row['indicator_id']:row for row in tables['IndicatorDefinition']}
    published=[row for row in tables['PeerStatistic'] if row.get('sourceScope')=='complete_authorized_peer_group' and row['peer_group_id']==institution['peer_group_id'] and definitions.get(row['indicator_id'],{}).get('code')==code and row['reference_period'][:4]+'Q'+str((int(row['reference_period'][5:7])-1)//3+1)==period]
    if len(published)==1:
        row=published[0]
        return {'name':peer['name'] if peer else 'Peer group','scope':'Published synthetic peer distribution','n':row['n_institutions'],'authorizedMembers':row['n_institutions'],'unit':definitions.get(row['indicator_id'],{}).get('unit'),'median':str(row['median']),'p25':str(row['p25']),'p75':str(row['p75']),'note':'Original published source aggregate; every member of this peer group is in the authorized institution scope.'}
    allowed={r['institution_id'] for r in tables['Institution'] if r['peer_group_id']==institution['peer_group_id']}
    chosen=[]
    for member in allowed:
        candidates=[r for r in observations if r['institutionId']==member and r['indicatorCode']==code and r['period']==period and r.get('aggregation','individual')=='individual']
        if len(candidates)==1 and candidates[0].get('value') is not None and candidates[0].get('qualityStatus') in {'published','verified'}:chosen.append(candidates[0])
    compatible=len({(row.get('unit'),row.get('definitionId')) for row in chosen})<=1
    values=sorted(Decimal(row['value']) for row in chosen) if compatible else []
    def percentile(p):
        if not values:return None
        position=Decimal(len(values)-1)*p; left=int(position); fraction=position-left
        return str(values[left]+(values[min(left+1,len(values)-1)]-values[left])*fraction)
    return {'name':peer['name'] if peer else 'Peer group','scope':'Authorized member subset','n':len(values),'authorizedMembers':len(allowed),'unit':chosen[0].get('unit') if chosen and compatible else None,'median':percentile(Decimal('.5')),'p25':percentile(Decimal('.25')),'p75':percentile(Decimal('.75')),'note':'No distribution is calculated because the available observations use different units or indicator definitions.' if not compatible else 'Calculated from distinct, available observations for permitted members only; not the full published peer distribution.'}


def read(store,actor,query,fixture,clock):
    from .service import PERIODS,business_date,overdue_rows
    from .readmodels import concern_matches
    tables=_projection(store,actor,fixture); iid=query.get('institution',actor['institutions'][0]); period=query.get('period','2026Q3'); bounds=PERIODS[period]
    bank=next(r for r in tables['Institution'] if r['institution_id']==iid)
    people={r['user_id']:r['display_name'] for r in tables['User']}
    from .service import IDENTITIES
    people.update({key:value['name'] for key,value in IDENTITIES.items()})
    departments={r['department_id']:r for r in tables['Department']}
    definitions=[r for r in tables['IndicatorDefinition'] if r['status']=='approved' and r['effective_from']<=clock['businessDate'] and (not r.get('effective_to') or r['effective_to']>=bounds['start'])]
    by_code={}
    for row in definitions:
        if row['code'] not in by_code or row['version']>by_code[row['code']]['version']:by_code[row['code']]=row
    observations=_history(store,tables,iid)
    basis=query.get('analysisBasis','individual'); prefix=f'observation.{iid}.{period}.{basis}.'; selected={key[len(prefix):]:value for key,value in query.items() if key.startswith(prefix)}
    analysis=resolve_analysis(observations,store.list('Evaluation',iid),store.list('IndicatorDefinition'),iid,period,basis,selected)
    applicable=[r for r in by_code.values() if _rank(bank['proportionality_tier'])>=_rank(r['min_proportionality_tier'])]
    applicable_codes={r['code'] for r in applicable}
    disabled=[r for r in by_code.values() if r['code'] not in applicable_codes]
    signals=[r for r in tables['Signal'] if r['institutionId']==iid and r.get('status') in {'new','in_review'}]
    tickler=sorted([r for r in tables['TicklerEntry'] if r['institutionId']==iid],key=lambda r:(r.get('entryDate',r.get('entry_date','')),r.get('recordedAt',''),r['id']),reverse=True)
    impacts=sorted([r for r in tables['ImpactRating'] if r['institutionId']==iid and r['effective_from']<=clock['businessDate']],key=lambda r:r['effective_from'],reverse=True)
    source_ram=next((r for r in tables['RiskAssessment'] if r['institutionId']==iid),None)
    activities=sorted([r for r in tables['SupervisoryActivity'] if r['institutionId']==iid],key=lambda r:r.get('planned_quarter',''))
    next_exam=next((r for r in activities if r.get('status')=='planned' and 'examination' in r.get('activity_type','')),None)
    directives=[r for r in tables['SupervisoryDecision'] if r['institutionId']==iid and r.get('status')=='outstanding']
    caps=[r for r in tables['CorrectiveAction'] if r['institutionId']==iid and r.get('status')!='validated_closed']
    requests=[r for r in tables['InformationRequest'] if r['institutionId']==iid and r.get('status') in {'draft','sent','partially_received','overdue','proposed','awaiting_response'}]
    group_members=[r for r in tables['Institution'] if bank.get('group_id') and r.get('group_id')==bank['group_id']]
    current_observations=[r for inst in actor['institutions'] for r in store.list('Observation',inst)]
    peers={code:_peer_context(tables,current_observations,iid,period,code,set(actor['institutions'])) for code in applicable_codes}
    submissions=sorted([r for r in tables['Submission'] if r['institutionId']==iid and bounds['start']<=r['reference_period']<bounds['end']],key=lambda r:(r['reference_period'],r.get('submitted_at','')),reverse=True)
    validations={r['submission_id']:[] for r in submissions}
    for row in tables['ValidationIssue']:
        if row['submission_id'] in validations:validations[row['submission_id']].append(row)
    notices=[]
    for signal in [r for r in tables['Signal'] if r['institutionId']==iid]:
        notices.append({'id':'signal:'+signal['id'],'at':signal.get('detected_at'),'text':'Signal recorded: '+signal['title'],'screen':'w3','signalId':signal['id'],'source':'synthetic_source'})
    for review in store.list('Review',iid):
        assessment=store.get('Assessment',review.get('assessmentId')) or {}
        version=store.get('AssessmentVersion',review.get('versionId')) or {}
        notices.append({'id':'review:'+review['id'],'at':review.get('decidedAt') or version.get('submittedAt'),'text':'Assessment review: '+review.get('status','open'),'screen':'w5','assessmentId':assessment.get('id'),'concernId':assessment.get('concernId'),'period':version.get('period'),'reviewId':review['id'],'source':'local_record'})
    for action in store.list('Action',iid):
        notices.append({'id':'action:'+action['id'],'at':action.get('issuedAt') or action.get('proposedAt'),'text':'Supervisory action '+action.get('status','proposed')+': '+action.get('terms',''),'screen':'w6','actionId':action['id'],'concernId':action.get('concernId'),'source':'local_record'})
    for run in store.list('GenerationRun',iid):
        manifest=store.get('GenerationManifest',run.get('manifestId')) or {}
        assessment=store.get('Assessment',manifest.get('assessmentId')) or {}
        notices.append({'id':'draft:'+run['id'],'at':run.get('completedAt') or run.get('createdAt'),'text':'Simulated drafting run: '+run.get('status','queued'),'screen':'drafting','assessmentId':manifest.get('assessmentId'),'concernId':assessment.get('concernId'),'period':assessment.get('period'),'source':'local_record'})
    for impact in impacts:
        notices.append({'id':'impact:'+impact['id'],'at':impact.get('published_at'),'text':'Source impact rating published: '+impact['rating'],'screen':'w1','source':'synthetic_source'})
    notices=sorted([r for r in notices if r.get('at')],key=lambda r:r['at'],reverse=True)
    dept=query.get('dept') or ''
    permitted_departments={r['department_id'] for r in tables['Institution']}
    require(not dept or dept in permitted_departments,422,'INVALID_DEPARTMENT','Choose a permitted department.')
    management_banks=[r for r in tables['Institution'] if (not dept or r['department_id']==dept) and (not query.get('workInstitution') or r['institution_id']==query['workInstitution'])]
    management_ids={r['institution_id'] for r in management_banks}
    management_signals=[r for r in tables['Signal'] if r['institutionId'] in management_ids]
    open_signals=[r for r in management_signals if r.get('status') in {'new','in_review'}]
    today=clock['businessDate']
    source_submissions=[r for r in tables['Submission'] if r['institutionId'] in management_ids and r['reference_period']>=bounds['start'] and r['reference_period']<bounds['end']]
    late_reports=[r for r in source_submissions if r.get('submitted_at') and r.get('due_at') and r['submitted_at']>r['due_at']]
    live_assessments=[r for r in store.list('Assessment') if r['institutionId'] in management_ids]
    reviews=[r for r in store.list('Review') if r['institutionId'] in management_ids and r.get('status') in {'open','pending'}]
    heatmap=[]
    for inst in management_banks:
        native=store.list('Observation',inst['institution_id']); evals=store.list('Evaluation',inst['institution_id'])
        resolved=resolve_analysis(native,evals,store.list('IndicatorDefinition'),inst['institution_id'],period,'individual',{})
        source_assessment=next((r for r in tables['RiskAssessment'] if r['institutionId']==inst['institution_id']),None)
        impact=sorted([r for r in tables['ImpactRating'] if r['institutionId']==inst['institution_id']],key=lambda r:r['effective_from'],reverse=True)
        heatmap.append({'institution':inst,'indicators':{r['code']:r for r in resolved['indicators']},'sourceAssessment':source_assessment,'impact':impact[0] if impact else None,'openSignals':sum(r['institutionId']==inst['institution_id'] for r in open_signals)})
    def counts(records,key):
        result={}
        for r in records:result[r.get(key,'unknown')]=result.get(r.get(key,'unknown'),0)+1
        return result
    decisions=[r for r in tables['SignalDecision'] if r['institutionId'] in management_ids]
    overlays=[r for r in tables['Override'] if r['institutionId'] in management_ids]
    pipeline=[r for r in tables['SupervisoryActivity'] if r['institutionId'] in management_ids and r.get('status') in {'planned','in_progress','in_review','proposed'} and r.get('activity_type',r.get('activityType'))!='offsite_review']
    late_signals=[r for r in open_signals if r.get('decide_by') and r['decide_by']<today]
    return {'tables':tables,'bank':{'identity':bank,'department':departments.get(bank['department_id']),'peerGroup':next((r for r in tables['PeerGroup'] if r['peer_group_id']==bank['peer_group_id']),None),'accountOfficerName':people.get(bank['account_officer_user_id'],'Unassigned'),'impact':impacts[0] if impacts else None,'sourceAssessment':source_ram,'analysis':analysis,'coreIndicators':[r for r in analysis['indicators'] if r['code'] in {d['code'] for d in applicable if d['is_core']}],'applicability':{'applies':len(applicable),'coreApplies':sum(r['is_core'] for r in applicable),'coreTotal':sum(r['is_core'] for r in by_code.values()),'disabled':disabled},'tickler':tickler,'notices':notices,'signals':signals,'directives':directives,'sourceCAPs':caps,'requests':requests,'activities':activities,'nextExam':next_exam,'groupMembers':group_members,'people':people,'collaboration':{'siteExists':bool(bank['srep_site_exists']),'departmentLive':bool(departments.get(bank['department_id'],{}).get('is_srep_live')),'sitePath':'SReP › '+departments.get(bank['department_id'],{}).get('code','')+' › '+bank['short_name'],'team':departments.get(bank['department_id'],{}).get('code','')+' supervision','channel':bank['short_name']+' supervision'},'metrics':{'openSignals':len(signals),'outstandingDirectives':len(directives),'sourceCAPOpen':len(caps),'sourceCAPOverdue':sum(r['status']=='overdue' for r in caps),'requestsPending':len(requests)}},
     'risk':{'analysis':analysis,'applicability':{'applies':len(applicable),'disabled':disabled,'definitions':applicable},'submissions':submissions,'validations':validations,'peers':peers},
     'management':{'departments':[r for r in tables['Department'] if r['department_id'] in permitted_departments],'banks':management_banks,'people':people,'indicators':[r for r in by_code.values() if r['is_core']],'heatmap':heatmap,'signals':{'rows':management_signals,'open':open_signals,'late':late_signals,'byStatus':counts(management_signals,'status'),'bySource':counts(management_signals,'source'),'decisions':counts(decisions,'decision_type'),'age':{'upTo7':sum(0<=(dt.date.fromisoformat(today)-dt.date.fromisoformat(r['detected_at'][:10])).days<=7 for r in open_signals),'8to30':sum(7<(dt.date.fromisoformat(today)-dt.date.fromisoformat(r['detected_at'][:10])).days<=30 for r in open_signals),'over30':sum((dt.date.fromisoformat(today)-dt.date.fromisoformat(r['detected_at'][:10])).days>30 for r in open_signals)}},'assessmentDistribution':{'current':counts(live_assessments,'assessmentType'),'sourceStatus':counts([r for r in tables['RiskAssessment'] if r['institutionId'] in management_ids],'status'),'sourceComposite':counts([r for r in tables['RiskAssessment'] if r['institutionId'] in management_ids],'composite_final'),'sourceOverlays':counts(overlays,'approval_status')},'reviews':reviews,'activities':pipeline,'lateReports':late_reports,'sourceSubmissions':source_submissions,'metrics':{'openSignals':len(open_signals),'pastDecideBy':len(late_signals),'decidedSignals':sum(r.get('status') in {'decided','escalated'} for r in management_signals),'totalSignals':len(management_signals),'lateReports':len(late_reports),'reportedSubmissions':len(source_submissions),'latestBreaches':sum(r['evaluation'].get('status')=='breach' for h in heatmap for r in h['indicators'].values() if r.get('evaluation'))},'filters':{'department':dept,'period':period,'institution':query.get('workInstitution') or None}}}
