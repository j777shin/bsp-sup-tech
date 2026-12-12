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
# Historical reporting quarters are readable; assessment continuation still
# requires an actual matching saved assessment, never a fabricated baseline.
for _year in range(2023,2027):
    for _q in range(1,5):
        _period=f'{_year}Q{_q}'
        if '2023Q4' <= _period <= '2026Q3' and _period not in PERIODS:
            _start=dt.date(_year,(_q-1)*3+1,1)
            _end=dt.date(_year+1,1,1) if _q==4 else dt.date(_year,_q*3+1,1)
            PERIODS[_period]={'id':_period,'start':_start.isoformat(),'end':_end.isoformat()}
IDENTITIES = {
 'portfolio-viewer': {'id':'portfolio-viewer','name':'Portfolio analyst · read only (demo)','role':'analyst','institutions':[f'INS-{n:04}' for n in range(1,21)]+['NBFI-0001']},
 'nbfi-officer': {'id':'nbfi-officer','name':'NBFI case officer (demo)','role':'officer','institutions':['NBFI-0001']},
 'nbfi-reviewer': {'id':'nbfi-reviewer','name':'NBFI case reviewer (demo)','role':'reviewer','institutions':['NBFI-0001']},
 'officer': {'id':'officer','name':'Lara Santos (demo)','role':'officer','institutions':['INS-0007','INS-0011']},
 'reviewer': {'id':'reviewer','name':'Teresa Villanueva (demo)','role':'reviewer','institutions':['INS-0007','INS-0011']},
 'restricted': {'id':'restricted','name':'Restricted officer (demo)','role':'officer','institutions':['INS-0001']},
 'dsib-officer': {'id':'dsib-officer','name':'DSIB case officer (demo)','role':'officer','institutions':['INS-0001']},
 'dsib-reviewer': {'id':'dsib-reviewer','name':'DSIB case reviewer (demo)','role':'reviewer','institutions':['INS-0001']},
}


def fixture():
    return json.loads((ROOT/'synthetic/output/dsp_synthetic_data.json').read_text())


def initialize(path):
    from . import evidence, indicators, workflow, prototype, prototype_views, overlays, nbfi
    store = Store(path)
    with store.transaction():
        doc = fixture()
        if not store.setting('seeded'):
            evidence.seed(store, doc)
            indicators.seed(store, doc)
            workflow.seed(store, doc)
            store.set_setting('seeded', {'fixture':'synthetic-v1','recordedAt':utc_now()})
        # Versioned additive history imports: only missing records are created.
        # Existing mutable work and immutable snapshots are never replaced.
        prototype_views.seed(store, doc)
        prototype.seed(store, doc)
        overlays.seed(store, doc)
        # Keep NBFI out of every historical bank-rule/assessment seed loop.
        nbfi.seed(store)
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
    from .nbfi import catalogue
    doc = catalogue(fixture())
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


def workspace(store, actor, query):
    """Read one authorized snapshot and resolve explicit/unique context only.

    Queues remain available through the portfolio read model. A selected record
    is never inferred from the order of the stored Assessment or Concern arrays.
    """
    inst = query.get('institution') or actor['institutions'][0]
    # Original signal/summary deep links predate an institution query. Resolve
    # only the exact referenced object, then enforce the normal bank scope.
    if query.get('resolvePrototypeContext') == '1':
        selected = next(((kind, query[name]) for name, kind in
                         [('signal', 'Signal'), ('sig', 'Signal'),
                          ('summary', 'SignalSummary'), ('s', 'SignalSummary')]
                         if query.get(name)), None)
        if selected:
            linked = store.get(*selected)
            require(linked, 404, 'NOT_FOUND', 'The referenced supervisory record is unavailable.')
            authorize(actor, linked['institutionId'])
            inst = linked['institutionId']
            query = {**query, 'institution': inst}
    authorize(actor, inst)
    from . import nbfi
    document = nbfi.catalogue(fixture())
    all_permitted = [i for i in document['tables']['Institution'] if i['institution_id'] in actor['institutions']]
    permitted_institutions = list(all_permitted)
    permitted_group_ids = {i.get('group_id') for i in permitted_institutions}
    groups = [{**g, 'lead_institution_id': g['lead_institution_id'] if g['lead_institution_id'] in actor['institutions'] else None} for g in document['tables']['FinancialGroup'] if g['group_id'] in permitted_group_ids]
    group_id = query.get('group')
    group = next((g for g in groups if g['group_id'] == group_id), None) if group_id else None
    if group_id:
        require(group, 403, 'FORBIDDEN', 'This identity has no permitted members in the selected group.')
        permitted_institutions = [i for i in permitted_institutions if i.get('group_id') == group_id]
        require(inst in {i['institution_id'] for i in permitted_institutions}, 422, 'CONTEXT_MISMATCH', 'The institution is outside the selected group.')
    period_id = query.get('period', '2026Q3')
    require(period_id in PERIODS, 422, 'INVALID_PERIOD', 'Choose a supported reporting period.')
    clock = {'evaluationInstant': EVALUATION_INSTANT, 'businessTimezone': BUSINESS_TIMEZONE, 'businessDate': business_date(), 'mode': 'Scenario clock'}
    with store.transaction():
        resources = {}
        for row in store.conn.execute('SELECT * FROM resources WHERE institution_id=? OR institution_id IS NULL ORDER BY rowid', (inst,)):
            resource = store._row(row)
            if row['kind'] in ('Observation', 'Evaluation') and resource.get('period') != period_id:
                continue
            resources.setdefault(row['kind'], []).append(resource)
        # Coverage is a read model of immutable response/item decisions. Old
        # cached totals remain untouched, including in existing local databases.
        from .workflow import received_accepted
        for action in resources.get('Action', []):
            action['responseCoverage'] = received_accepted(store, action)
        assessment_candidates = [a for a in resources.get('Assessment', []) if a.get('period') == period_id]
        concerns = resources.get('Concern', [])
        requested_assessment, requested_concern, requested_review = (query.get(k) for k in ('assessment', 'concern', 'review'))
        assessment = concern = review = None
        assessment_selection = concern_selection = 'none'
        if requested_concern:
            concern = next((c for c in concerns if c['id'] == requested_concern), None)
            require(concern, 422, 'CONTEXT_MISMATCH', 'The concern does not belong to this institution.')
            concern_selection = 'explicit'
        if requested_review:
            review = next((r for r in resources.get('Review', []) if r['id'] == requested_review), None)
            require(review, 422, 'CONTEXT_MISMATCH', 'The review does not belong to this institution.')
            require(not requested_assessment or requested_assessment == review.get('assessmentId'), 422, 'CONTEXT_MISMATCH', 'The review belongs to a different assessment.')
            requested_assessment = review.get('assessmentId')
        if requested_assessment:
            assessment = next((a for a in assessment_candidates if a['id'] == requested_assessment), None)
            require(assessment, 422, 'CONTEXT_MISMATCH', 'The assessment does not belong to this institution and reporting period.')
            require(not concern or assessment.get('concernId') == concern['id'], 422, 'CONTEXT_MISMATCH', 'The assessment is linked to a different concern.')
            assessment_selection = 'explicit'
        else:
            candidates = [a for a in assessment_candidates if not concern or a.get('concernId') == concern['id']]
            if len(candidates) == 1:
                assessment, assessment_selection = candidates[0], 'unique'
            elif len(candidates) > 1:
                assessment_selection = 'ambiguous'
        if assessment:
            linked_concern = next((c for c in concerns if c['id'] == assessment.get('concernId')), None)
            require(linked_concern, 422, 'CONTEXT_MISMATCH', 'The assessment has no valid linked concern in this institution.')
            concern = linked_concern
            if concern_selection != 'explicit':
                concern_selection = 'assessment'
            if review:
                require(review.get('assessmentId') == assessment['id'], 422, 'CONTEXT_MISMATCH', 'The review belongs to a different assessment.')
                submitted = store.get('AssessmentVersion', review.get('versionId'))
                require(submitted and submitted.get('assessmentId') == assessment['id'] and submitted.get('period') == period_id and submitted['institutionId'] == inst, 422, 'CONTEXT_MISMATCH', 'The submitted review version does not match this assessment context.')
            elif assessment.get('activeReviewId'):
                review = next((r for r in resources.get('Review', []) if r['id'] == assessment['activeReviewId']), None)
        elif not concern:
            if len(concerns) == 1:
                concern, concern_selection = concerns[0], 'unique'
            elif len(concerns) > 1:
                concern_selection = 'ambiguous'
        selectable_assessments = [a for a in assessment_candidates if not requested_concern or a.get('concernId') == requested_concern]
        resources['Assessment'] = [assessment] if assessment else selectable_assessments
        if assessment:
            aid = assessment['id']
            for kind in ('AssessmentDraft', 'AssessmentVersion', 'Review', 'RAMApplication', 'CommunicationArtifact'):
                resources[kind] = [r for r in resources.get(kind, []) if r.get('assessmentId') == aid]
            manifests = [r for r in resources.get('GenerationManifest', []) if r.get('assessmentId') == aid]
            manifest_ids = {r['id'] for r in manifests}
            resources['GenerationManifest'] = manifests
            resources['GenerationRun'] = [r for r in resources.get('GenerationRun', []) if r.get('manifestId') in manifest_ids]
            resources['GenerationAdoption'] = [r for r in resources.get('GenerationAdoption', []) if r.get('manifestId') in manifest_ids]
        result_metrics = metrics(store, [inst], PERIODS[period_id])
        events = [dict(r) for r in store.conn.execute('SELECT * FROM audit WHERE institution_id=? ORDER BY sequence DESC LIMIT 100', (inst,))]
        from .workflow import carry_forward_preview
        carry_preview = carry_forward_preview(store, assessment) if assessment else None
        from .readmodels import portfolio
        lean=query.get('analytics')=='1' or query.get('hub')=='1' or inst==nbfi.ID
        portfolio_data = {} if lean else portfolio(store, actor, query, document, clock)
        from . import prototype, prototype_views, overlays, ram_assistant, action_assistant
        prototype_data = {} if lean else prototype.read(store, actor, query, document, clock)
        original_views = {} if lean else prototype_views.read(store, actor, query, document, clock)
        overlay_data = overlays.read(store, actor, query, document, clock)
        assistant_data = ram_assistant.read(store, actor, assessment, period_id)
        action_assistant_data = ram_assistant.read(store, actor, assessment, period_id, use_case='action_draft')
        from .ram_application import read as read_ram_application
        ram_application_data = read_ram_application(store, assessment)
        from . import ram_engine
        ram_calculation_data = ram_engine.read(store, assessment)
        from . import capabilities
        capability_data = capabilities.read(store, actor, inst, period_id, document)
        from . import analytics
        bank_ids=[b['institution_id'] for b in all_permitted if b['institution_type'] in nbfi.BANK_TYPES]
        bank_actor={**actor,'institutions':bank_ids}
        bank_query={**query,'institution':inst if inst in bank_ids else (bank_ids[0] if bank_ids else inst)}
        analytics_data = analytics.read(store, bank_actor, bank_query, fixture()) if query.get('analytics') == '1' and bank_ids else None
        from . import powerbi
        powerbi_data = powerbi.status(actor,native_adjustments=analytics_data['nativeAdjustments']) if analytics_data else None
        from . import institution_workspace,supervisory_tasks
        hub_data=institution_workspace.read(store,actor,{**query,'institution':inst,'period':period_id},document) if query.get('hub')=='1' or inst==nbfi.ID else None
        task_data=supervisory_tasks.read(store,actor,inst,period_id,document,query.get('question','')) if query.get('hub')=='1' or inst==nbfi.ID else None
        nbfi_data=nbfi.read(store,period_id) if inst==nbfi.ID else None
        for version in resources.get('EvidenceVersion', []):
            if version.get('provenance', {}).get('inputs'):
                try:
                    from .evidence import assert_current_inputs
                    assert_current_inputs(store, version)
                    version['derivedInputStatus'] = 'current'
                except DomainError:
                    version['derivedInputStatus'] = 'stale'
        for artifact in resources.get('CommunicationArtifact', []):
            artifact.pop('issuerLogo', None)
        # Proposal provenance is scoped to the selected assessment and period,
        # including when this institution has several same-period assessments.
        for kind in ram_assistant.KINDS:
            resources[kind] = [r for r in resources.get(kind, []) if assessment
                               and r.get('assessmentId') == assessment['id'] and r.get('period') == period_id]
    return {
        'actor': actor, 'institutions': permitted_institutions, 'allPermittedInstitutions': all_permitted,
        'groups': groups, 'group': group,
        'groupCoverage': {'authorizedMembers': len(permitted_institutions) if group else None, 'description': 'Only authorized member institutions are shown; judgments remain institution-specific.'},
        'institution': next(i for i in permitted_institutions if i['institution_id'] == inst), 'period': PERIODS[period_id],
        'periods':[PERIODS[k] for k in sorted(PERIODS,reverse=True)],
        'selectedAssessmentId': assessment['id'] if assessment else None, 'selectedConcernId': concern['id'] if concern else None,
        'selectedReviewId': review['id'] if review else None,
        'selection': {'assessment': assessment_selection, 'concern': concern_selection},
        'selectionOptions': {'assessments': [{'id': a['id'], 'title': a.get('title') or 'Supervisory assessment', 'period': a.get('period'), 'concernId': a.get('concernId')} for a in selectable_assessments],
                             'concerns': [{'id': c['id'], 'title': c['title'], 'status': c['status']} for c in concerns]},
        'carryForwardPreview': carry_preview, 'resources': resources, 'metrics': result_metrics, 'portfolio': portfolio_data,
        'prototype': prototype_data, 'prototypeViews': original_views, 'overlays': overlay_data,
        'ramAssistant': assistant_data,
        'actionAssistant': action_assistant_data,
        'ramApplication': ram_application_data,
        'ramCalculation': ram_calculation_data,
        'capabilityPortfolio': capability_data,
        'analytics': analytics_data,
        'powerbi': powerbi_data,
        'institutionHub':hub_data,'supervisoryTasks':task_data,'nbfi':nbfi_data,
        'audit': events, 'clock': clock,
        'directory': [{'id': p['id'], 'name': p['name'], 'role': p['role']} for p in IDENTITIES.values() if set(p['institutions']) & set(actor['institutions'])],
        'capabilities': {'workflow': 'Working', 'evidence': 'Working', 'manualImport': 'Working', 'indicators': 'Working', 'identity': 'Local demo identity',
                         'AI': 'Legacy drafting and signal summaries are simulated',
                         'evidenceToRAM': assistant_data['configuration'].get('message', 'AI connection not configured.'),
                         'externalIssuance': 'Simulated or manually recorded', 'enterpriseSSO': 'Disabled', 'externalConnectors': 'Planned'}}


FORBIDDEN_FIELDS = {'actor','actorId','actor_id','role','approvedBy','approved_by','approved_by_user_id','reviewerId','authority'}


def command(store, actor, body, expected_revision, key):
    from . import workflow, evidence, indicators, generation, prototype, prototype_views, overlays, ram_assistant, action_assistant, capabilities, communications, analytics, supervisory_tasks, nbfi
    require(isinstance(body,dict),422,'VALIDATION_ERROR','Command body must be an object.')
    require(not (FORBIDDEN_FIELDS & body.keys()),400,'SERVER_OWNED_FIELD','Actor and authority fields are server-owned.')
    cmd, rid, inst, payload = (body.get(k) for k in ('command','resourceId','institutionId','payload'))
    require(isinstance(cmd,str) and isinstance(rid,str) and 0<len(rid)<=160 and isinstance(payload,dict),422,'VALIDATION_ERROR','Provide command, resourceId, institutionId and payload.')
    require(not (FORBIDDEN_FIELDS & payload.keys()),400,'SERVER_OWNED_FIELD','Actor and authority fields are server-owned.')
    authorize(actor, inst)
    require(actor['role'] in {'officer','reviewer'},403,'FORBIDDEN','This portfolio identity has read-only access.')
    if inst==nbfi.ID:
        require(cmd.startswith(('nbfi.','evidence.')) or cmd=='task.saveNote' and payload.get('tool')=='virtual-assistant',422,'NOT_APPLICABLE','Bank rules, models, assessment/RAM and action authorities are not applicable to this NBFI example. Use exact-source NBFI preparation and independent wording review.')
    require(isinstance(key,str) and 8<=len(key)<=200,400,'IDEMPOTENCY_REQUIRED','An Idempotency-Key is required.')
    require(isinstance(expected_revision,int) and expected_revision>=0,428,'PRECONDITION_REQUIRED','If-Match must contain the resource revision.')
    reviewer_commands={'assessment.review','assessment.applyRAM','finding.approve','action.authorize','action.assessResponse','action.verify','action.extend','action.close','action.reopen','action.escalate','rule.publish','request.assess','overlay.review','replyReview.review','nbfi.reviewFollowup'}
    officer_prefixes=('assessment.','finding.','action.','concern.','evidence.','indicators.','generation.','handback.propose','signal.','request.','signalSummary.generate','tickler.','overlay.propose','ramAssistant.','actionAssistant.','capability.','communication.','analytics.','task.','replyReview.','nbfi.')
    if cmd == 'signalSummary.review':
        require(actor['role'] in {'officer', 'reviewer'},403,'FORBIDDEN','This local demonstration role cannot review a signal summary.')
    elif cmd in reviewer_commands:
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
        for module in (() if result is not None else (workflow,evidence,indicators,generation,prototype,prototype_views,overlays,ram_assistant,action_assistant,capabilities,communications,analytics,supervisory_tasks,nbfi)):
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
