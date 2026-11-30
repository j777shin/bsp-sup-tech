"""Application orchestration, local sessions, authorization and command transactions."""
import datetime as dt
import json
import pathlib
import re
import secrets
from .core import Store, DomainError, require, digest, utc_now, uid

ROOT = pathlib.Path(__file__).resolve().parents[2]
EVALUATION_INSTANT = '2026-12-14T01:00:00Z'
BUSINESS_TIMEZONE = 'Asia/Manila'
PERIODS = {'2026Q3': {'id':'2026Q3','start':'2026-07-01','end':'2026-10-01'},
           '2026Q2': {'id':'2026Q2','start':'2026-04-01','end':'2026-07-01'}}
IDENTITIES = {
 'officer': {'id':'officer','name':'Lara Santos (demo)','role':'officer','institutions':['INS-0007','INS-0011']},
 'reviewer': {'id':'reviewer','name':'Teresa Villanueva (demo)','role':'reviewer','institutions':['INS-0007','INS-0011']},
 'restricted': {'id':'restricted','name':'Restricted officer (demo)','role':'officer','institutions':['INS-0001']},
}


def fixture():
    doc = json.loads((ROOT/'synthetic/output/dsp_synthetic_data.json').read_text())
    bank = next(x for x in doc['tables']['Institution'] if x['institution_id']=='INS-0007')
    bank.update(name='Sample Thrift Bank — Review Fixture', short_name='STB')
    return doc


def initialize(path):
    from . import evidence, indicators, workflow
    store = Store(path)
    with store.transaction():
        if not store.setting('seeded'):
            doc = fixture()
            evidence.seed(store, doc)
            indicators.seed(store, doc)
            workflow.seed(store, doc)
            store.set_setting('seeded', {'fixture':'synthetic-v1','recordedAt':utc_now()})
    return store


def authorize(actor, institution_id):
    require(institution_id in actor['institutions'],403,'FORBIDDEN','This identity cannot access this institution.')


def session(store, token):
    if not token:
        return None
    row = store.conn.execute('SELECT * FROM sessions WHERE token_hash=? AND expires_at>?', (digest(token),utc_now())).fetchone()
    if not row:
        return None
    # Resolve the current server policy every time, including replayed commands.
    return IDENTITIES.get(row['identity_id'])


def new_session(store, identity):
    require(identity in IDENTITIES,422,'INVALID_IDENTITY','Choose a configured local demonstration identity.')
    token = secrets.token_urlsafe(32)
    expires = (dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=8)).isoformat().replace('+00:00','Z')
    store.conn.execute('INSERT INTO sessions VALUES(?,?,?,?)',(digest(token),identity,utc_now(),expires))
    return token, IDENTITIES[identity]


def session_info(actor):
    return {'actor':actor,'identities':[{'id':v['id'],'name':v['name'],'role':v['role']} for v in IDENTITIES.values()],
            'mode':'Local demo identity','dataMode':'Synthetic','authentication':'Server session; enterprise SSO unconfigured'}


def filtered_fixture(actor):
    doc = fixture()
    tables = doc['tables']
    scopes = set(actor['institutions'])
    # References without institution_id are included only when their parent survives.
    selected = {}
    for name, rows in tables.items():
        selected[name] = [r for r in rows if 'institution_id' not in r or r['institution_id'] in scopes]
    relationships = {
      'ValidationIssue':('submission_id','Submission','submission_id'),
      'RAMCell':('ram_id','RiskAssessment','ram_id'), 'SupportAssessment':('ram_id','RiskAssessment','ram_id'),
      'Override':('ram_id','RiskAssessment','ram_id'), 'AISummaryItem':('summary_id','AISummary','summary_id'),
      'SignalDecision':('signal_id','Signal','signal_id')}
    for name,(fk,parent,pk) in relationships.items():
        ids = {r[pk] for r in selected[parent]}
        selected[name] = [r for r in selected[name] if r[fk] in ids]
    # Historical review/audit payloads can carry identifiers of otherwise hidden resources.
    selected['ReviewTask'] = []
    selected['AuditEvent'] = []
    groups = {r.get('group_id') for r in selected['Institution']}
    selected['FinancialGroup'] = [{**r,'lead_institution_id':r['lead_institution_id'] if r['lead_institution_id'] in scopes else None} for r in tables['FinancialGroup'] if r['group_id'] in groups]
    # Peer aggregates use the full synthetic sector; disclosure isn't authorized by a bank scope.
    selected['PeerStatistic'] = []
    doc['tables'] = selected
    doc['model']['scenario_seeds'] = [r for r in doc['model']['scenario_seeds'] if r.get('institution_id') in scopes]
    doc['meta'] = {**doc['meta'],'row_counts':{k:len(v) for k,v in selected.items()},'note':'Historical synthetic reference; operational changes use the persistent workspace.'}
    return doc


def eligible(action):
    return bool(action.get('issuedAt')) and action.get('status') in ('awaiting_response','under_follow_up','escalated')


def business_date(instant=EVALUATION_INSTANT):
    # Fixed UTC+8 has no DST in Asia/Manila. Accept only timezone-aware ISO instants.
    parsed = dt.datetime.fromisoformat(instant.replace('Z','+00:00'))
    require(parsed.tzinfo is not None,422,'INVALID_CLOCK','Business clock requires a timezone.')
    return parsed.astimezone(dt.timezone(dt.timedelta(hours=8))).date().isoformat()


def overdue_rows(store, scopes, instant=EVALUATION_INSTANT):
    today = business_date(instant)
    result = []
    for inst in scopes:
        for action in store.list('Action',inst):
            if not eligible(action):
                continue
            for commitment in action.get('commitments',[]):
                deadline = commitment.get('effectiveDeadline') or commitment.get('deadline')
                if commitment.get('required',True) and commitment.get('status')!='verified_complete' and deadline and deadline < today:
                    result.append({'actionId':action['id'],'commitmentId':commitment['id'],'institutionId':inst,
                                   'deadline':deadline,'status':commitment.get('status'),'label':commitment.get('label','Required commitment')})
    return result


def metrics(store, scopes, period, instant=EVALUATION_INSTANT):
    reviews = [r for inst in scopes for r in store.list('Review',inst) if r.get('status') in ('open','pending')]
    overdue = overdue_rows(store,scopes,instant)
    return {'pendingReviews':len({r['id'] for r in reviews}), 'overdueCAP':len({(r['actionId'],r['commitmentId']) for r in overdue}),
            'reviewDrilldown':reviews,'overdueDrilldown':overdue,'asOf':instant,'businessDate':business_date(instant),'period':period,
            'definitions':{'pendingReviews':'Distinct open assessment review IDs in the selected institution. All open work, regardless of originating quarter.',
            'overdueCAP':'Distinct required, unverified commitments before the business date, after issuance and in an eligible follow-up state. All open obligations; not limited to the originating quarter.'}}


def workspace(store,actor,query):
    inst = query.get('institution') or actor['institutions'][0]
    authorize(actor,inst)
    document=fixture()
    permitted_institutions=[i for i in document['tables']['Institution'] if i['institution_id'] in actor['institutions']]
    permitted_group_ids={i.get('group_id') for i in permitted_institutions}
    groups=[{**g,'lead_institution_id':g['lead_institution_id'] if g['lead_institution_id'] in actor['institutions'] else None} for g in document['tables']['FinancialGroup'] if g['group_id'] in permitted_group_ids]
    group_id=query.get('group')
    group=next((g for g in groups if g['group_id']==group_id),None) if group_id else None
    if group_id:
        require(group,403,'FORBIDDEN','This identity has no permitted members in the selected group.')
        permitted_institutions=[i for i in permitted_institutions if i.get('group_id')==group_id]
        require(inst in {i['institution_id'] for i in permitted_institutions},422,'CONTEXT_MISMATCH','The institution is outside the selected group.')
    period_id = query.get('period','2026Q3')
    require(period_id in PERIODS,422,'INVALID_PERIOD','Choose a supported reporting period.')
    for name,kind in [('concern','Concern'),('assessment','Assessment')]:
        if query.get(name):
            value = store.get(kind,query[name])
            require(value and value['institutionId']==inst,422,'CONTEXT_MISMATCH',name+' does not belong to this institution.')
            if name=='assessment':
                require(value.get('period')==period_id,422,'CONTEXT_MISMATCH','Assessment belongs to a different reporting period.')
    concern_id=query.get('concern')
    assessment_id=query.get('assessment')
    if assessment_id and concern_id:
        require(store.get('Assessment',assessment_id).get('concernId')==concern_id,422,'CONTEXT_MISMATCH','The assessment is linked to a different concern.')
    with store.transaction():
        resources = {}
        for row in store.conn.execute('SELECT * FROM resources WHERE institution_id=? OR institution_id IS NULL ORDER BY rowid',(inst,)):
            resource=store._row(row)
            if row['kind'] in ('Observation','Evaluation','Assessment') and resource.get('period') != period_id:
                continue
            resources.setdefault(row['kind'],[]).append(resource)
        result_metrics = metrics(store,[inst],PERIODS[period_id])
        events = [dict(r) for r in store.conn.execute('SELECT * FROM audit WHERE institution_id=? ORDER BY sequence DESC LIMIT 100',(inst,))]
    institutions = permitted_institutions
    return {'actor':actor,'institutions':institutions,'allPermittedInstitutions':[i for i in document['tables']['Institution'] if i['institution_id'] in actor['institutions']],'groups':groups,'group':group,'groupCoverage':{'authorizedMembers':len(permitted_institutions) if group else None,'description':'Only authorized member institutions are shown; judgments remain institution-specific.'},'institution':next(i for i in institutions if i['institution_id']==inst),
            'period':PERIODS[period_id],'resources':resources,'metrics':result_metrics,'audit':events,
            'clock':{'evaluationInstant':EVALUATION_INSTANT,'businessTimezone':BUSINESS_TIMEZONE,'businessDate':business_date(),'mode':'Scenario clock'},
            'capabilities':{'workflow':'Working','evidence':'Working','manualImport':'Working','indicators':'Working','identity':'Local demo identity',
                            'AI':'Simulated','externalIssuance':'Simulated or manually recorded','enterpriseSSO':'Disabled','externalConnectors':'Planned'}}


FORBIDDEN_FIELDS = {'actor','actorId','actor_id','role','approvedBy','approved_by','approved_by_user_id','reviewerId','authority'}


def command(store, actor, body, expected_revision, key):
    from . import workflow, evidence, indicators, generation
    require(isinstance(body,dict),422,'VALIDATION_ERROR','Command body must be an object.')
    require(not (FORBIDDEN_FIELDS & body.keys()),400,'SERVER_OWNED_FIELD','Actor and authority fields are server-owned.')
    cmd, rid, inst, payload = (body.get(k) for k in ('command','resourceId','institutionId','payload'))
    require(isinstance(cmd,str) and isinstance(rid,str) and 0<len(rid)<=160 and isinstance(payload,dict),422,'VALIDATION_ERROR','Provide command, resourceId, institutionId and payload.')
    require(not (FORBIDDEN_FIELDS & payload.keys()),400,'SERVER_OWNED_FIELD','Actor and authority fields are server-owned.')
    authorize(actor, inst)
    require(isinstance(key,str) and 8<=len(key)<=200,400,'IDEMPOTENCY_REQUIRED','An Idempotency-Key is required.')
    require(isinstance(expected_revision,int) and expected_revision>=0,428,'PRECONDITION_REQUIRED','If-Match must contain the resource revision.')
    reviewer_commands={'assessment.review','finding.approve','action.authorize','action.assessResponse','action.verify','action.extend','action.close','action.reopen','action.escalate','rule.publish'}
    officer_prefixes=('assessment.','finding.','action.','concern.','evidence.','indicators.','generation.','handback.propose')
    if cmd in reviewer_commands:
        require(actor['role']=='reviewer',403,'FORBIDDEN','This command requires the demonstration reviewer role.')
    elif cmd.startswith(officer_prefixes):
        require(actor['role']=='officer',403,'FORBIDDEN','This command requires the demonstration officer role.')
    method = 'POST:/api/command'
    payload_hash = digest(body)
    with store.transaction():
        # Authorization must precede receipt replay, and resource permissions are checked again.
        _, resource = store.lookup(rid)
        if resource:
            require(resource['institutionId']==inst,403,'FORBIDDEN','Resource is outside the selected institution.')
        receipt = store.conn.execute('SELECT * FROM commands WHERE actor_id=? AND method=? AND resource_id=? AND command_key=?',
                                     (actor['id'],method,rid,key)).fetchone()
        if receipt:
            require(receipt['payload_hash']==payload_hash,409,'IDEMPOTENCY_MISMATCH','The command key was already used with different content.')
            return json.loads(receipt['result'])
        require((resource['revision'] if resource else 0)==expected_revision,412,'STALE_RESOURCE','This resource changed. Keep your text and reload or compare before saving.')
        result = evaluate_overdue_in_transaction(store,[inst]) if cmd=='overdue.evaluate' else None
        for module in (() if result is not None else (workflow,evidence,indicators,generation)):
            result = module.handle(store,actor,cmd,rid,inst,payload)
            if result is not None:
                break
        require(result is not None,422,'UNKNOWN_COMMAND','This command is not supported.')
        store.conn.execute('INSERT INTO commands VALUES(?,?,?,?,?,?,?)', (actor['id'],method,rid,key,payload_hash,json.dumps(result),utc_now()))
        return result


def evaluate_overdue_in_transaction(store, scopes, instant=EVALUATION_INSTANT):
    created = []
    rows = overdue_rows(store,set(scopes),instant)
    active_ids = {'ESC-'+digest([r['actionId'],r['commitmentId'],r['deadline']])[:24] for r in rows}
    for inst in set(scopes):
        for previous in store.list('EscalationReview',inst):
            if previous.get('status')=='open' and previous['id'] not in active_ids:
                store.save('EscalationReview',previous['id'],{**previous,'status':'no_longer_overdue','evaluatedAt':instant})
                store.audit({'id':'overdue-worker'},'escalation_review_cleared','EscalationReview',previous['id'],inst,reason='The current effective obligation is no longer overdue.')
                store.outbox('escalation_review_cleared',previous['id']+':'+str(previous['revision']+1),inst,{'reviewId':previous['id'],'asOf':instant})
    for row in rows:
        rid = 'ESC-'+digest([row['actionId'],row['commitmentId'],row['deadline']])[:24]
        if store.get('EscalationReview',rid):
            continue
        work = store.create('EscalationReview',rid,row['institutionId'],{**row,'status':'open','evaluationInstant':instant,'createdAt':utc_now()})
        store.audit({'id':'overdue-worker'},'escalation_review_created','EscalationReview',rid,row['institutionId'],details=row)
        store.outbox('escalation_review',rid,row['institutionId'],row)
        created.append(work)
    return {'created':created,'asOf':instant}


def evaluate_overdue(store, scopes=None, instant=EVALUATION_INSTANT):
    scopes = scopes if scopes is not None else [r['institutionId'] for r in store.list('Assessment')]
    with store.transaction():
        return evaluate_overdue_in_transaction(store,scopes,instant)
