"""One bounded Azure explanation over a deliberately captured analytical package.

This produces editable working material, never an assessment or authority action.
The existing Azure transport/schema and exact-citation validator are reused.
"""
from time import monotonic
from .core import Store, require, uid, digest, utc_now, DomainError
from . import ai_provider, evidence, ram_assistant

QUESTIONS = {
 'explain':'Explain the observed change. Separate observed facts, plausible hypotheses, contradictory or missing support, and recommended verification. Do not establish causality or infer an official rating.',
 'comparison':'Compare the two reported quarters and their source basis. Use only supplied deterministic numbers; distinguish real comparability from gaps. Do not calculate new financial ratios.',
 'contradictions':'Check the selected analytical evidence for supporting and contradictory statements and missing documentation. State when contradictory evidence is not supplied rather than fabricating it.'}

def _current_sources(store,actor,manifest):
    ram_assistant._authorized_sources(store,actor,manifest)
    for source in manifest['evidence']:
        document=store.get('EvidenceDocument',source['documentId'])
        require(document and document['currentVersionId']==source['id']==source['documentCurrentVersionId']
                and document['revision']==source['documentRevision'],409,'SOURCE_CORRECTED',
                'The captured analytical document changed. Inspect current evidence and request a fresh explanation.')

def request(store,actor,rid,iid,payload):
    require(actor['role']=='officer',403,'FORBIDDEN','An officer requests an analytical explanation.')
    require(set(payload)=={'indicatorCode','period','captureId','question'},400,'UNSUPPORTED_FIELD','Choose an exact analytical package and question.')
    require(isinstance(payload['question'],str) and payload['question'] in QUESTIONS,422,'INVALID_QUESTION','Choose a supported analytical question.')
    require(all(isinstance(payload[k],str) for k in ('captureId','indicatorCode','period')),422,'INVALID_CONTEXT','Use exact analytical context identifiers.')
    capture=store.get('AnalyticalCapture',payload['captureId'])
    require(capture and capture['institutionId']==iid and capture['period']==payload['period'] and capture['indicatorCode']==payload['indicatorCode'],422,'CONTEXT_MISMATCH','Choose an analytical capture in this institution and period.')
    source=store.get('EvidenceVersion',capture['evidenceVersionId']);evidence.assert_current_inputs(store,source)
    document=store.get('EvidenceDocument',source['documentId'])
    require(document and document['currentVersionId']==source['id'],409,'SOURCE_CORRECTED',
            'This analytical package was corrected. Save fresh analytical evidence before requesting an explanation.')
    source={**source,'documentCurrentVersionId':document['currentVersionId'],'documentRevision':document['revision']}
    status=ai_provider.configuration_status()
    configured=status.get('configured') and not status.get('simulated')
    provider=ai_provider.AzureProvider() if configured else None
    manifest={'useCase':'analytical_explanation','promptVersion':'analytical-investigation/v3','institutionId':iid,'period':capture['period'],'evidence':[source],'observations':[],
              'section':{'id':'analytical-investigation','type':'investigation','label':capture['indicatorCode']+' investigation','rationale':''},
              'instructions':QUESTIONS[payload['question']]+' Produce a useful investigation note, not an approved assessment. Cite exact supporting lines. All data are synthetic; computations are already supplied by the server.'}
    frozen=store.create('AnalyticalExplanationManifest',uid('ANMAN'),iid,{**manifest,'captureId':capture['id'],'manifestHash':digest(manifest)},immutable=True)
    result=store.create('AnalyticalExplanation',rid,iid,{'captureId':capture['id'],'indicatorCode':capture['indicatorCode'],'period':capture['period'],
       'question':payload['question'],'manifestId':frozen['id'],'status':'queued' if configured else 'not_configured',
       'error':None if configured else 'Azure generation is unavailable in this running application. Saved facts and manual investigation notes remain available.',
       'providerConfigurationId':getattr(provider,'configuration_id',None),'model':getattr(provider,'model_id',None),
       'promptVersion':'analytical-investigation/v3','requestedBy':actor['id'],'requestedAt':utc_now(),'dataMode':'synthetic','inferenceMode':'pending' if configured else 'unavailable','externalConnection':'unverified'})
    store.audit(actor,'analytics.explain','AnalyticalExplanation',rid,iid,details={'captureId':capture['id'],'manifestId':frozen['id'],'status':result['status']})
    store.outbox('analytics.explanation_requested',rid,iid,{'runId':rid})
    return result

def process_next(path,provider=None):
    from .service import IDENTITIES
    store=Store(path)
    run=None
    try:
        with store.transaction():
            run=next((r for r in store.list('AnalyticalExplanation') if r['status']=='queued'),None)
            if not run:return False
            actor=IDENTITIES.get(run['requestedBy']);manifest=store.get('AnalyticalExplanationManifest',run['manifestId'])
            try:
                _current_sources(store,actor,manifest)
            except DomainError as error:
                store.save('AnalyticalExplanation',run['id'],{**run,'status':'conflicted' if error.code=='SOURCE_CORRECTED' else 'failed','errorCode':error.code,'error':'The selected source or access changed. Inspect current facts; saved work is preserved.','completedAt':utc_now()})
                store.audit({'id':'analytics-worker'},'analytics.explanation_failed','AnalyticalExplanation',run['id'],run['institutionId'],details={'errorCode':error.code})
                return True
            actual=provider or ai_provider.AzureProvider()
            require(actual.configuration_id==run['providerConfigurationId'],409,'PROVIDER_CONFIGURATION_CHANGED','The Azure routing configuration changed; request a fresh explanation.')
            run=store.save('AnalyticalExplanation',run['id'],{**run,'status':'running','startedAt':utc_now()})
        started=monotonic();output=actual.generate(manifest)
        execution=ram_assistant._execution_metadata(actual,round((monotonic()-started)*1000))
        with store.transaction():
            current=store.get('AnalyticalExplanation',run['id'])
            if current['status']!='running':return True
            actor=IDENTITIES.get(run['requestedBy']);_current_sources(store,actor,manifest)
            validated=ram_assistant.validate_output(store,actor,manifest,output)
            capture=store.get('AnalyticalCapture',run['captureId'])
            from .assistant_tools import quality_issues
            issues=[i for i in quality_issues(manifest,validated) if i['code'] not in {'MISSING_BASELINE_MAPPING','MISSING_ANALYTICAL_INPUT'}]
            version=store.create('AnalyticalExplanationVersion',uid('ANEV'),run['institutionId'],{**validated,'runId':run['id'],'captureId':run['captureId'],'indicatorCode':run['indicatorCode'],'period':run['period'],
                   'evidenceVersionId':capture['evidenceVersionId'],'validation':{'exactPassagesVerified':True,'semanticEntailmentVerified':False,'qualityIssues':issues,'numericCheckPassed':not any(i['severity']=='error' for i in issues)},'dataMode':'synthetic','inferenceMode':'live_model','externalConnection':'connected','execution':execution,'recordedAt':utc_now(),'contentHash':digest(validated)},immutable=True)
            updated=store.save('AnalyticalExplanation',run['id'],{**current,'status':'ready','versionId':version['id'],'inferenceMode':'live_model','externalConnection':'connected','execution':execution,'completedAt':utc_now()})
            store.audit({'id':'analytics-worker'},'analytics.explanation_ready','AnalyticalExplanation',run['id'],run['institutionId'],details={'versionId':version['id'],'captureId':run['captureId'],'execution':execution})
        return True
    except Exception as error:
        if run:
            code=getattr(error,'code','AI_PROVIDER_FAILURE')
            safe=ram_assistant.PROVIDER_ERRORS.get(code,'The explanation did not complete a validated response. Your facts and saved material remain unchanged; manual notes are available.')
            with store.transaction():
                current=store.get('AnalyticalExplanation',run['id'])
                if current and current['status'] in {'queued','running'}:
                    store.save('AnalyticalExplanation',run['id'],{**current,'status':'conflicted' if code=='SOURCE_CORRECTED' else 'failed','errorCode':code,'error':safe,'completedAt':utc_now()})
                    store.audit({'id':'analytics-worker'},'analytics.explanation_failed','AnalyticalExplanation',run['id'],run['institutionId'],details={'errorCode':code})
            return True
        raise
    finally:store.close()

def recover_interrupted(store):
    with store.transaction():
        for run in store.list('AnalyticalExplanation'):
            if run['status']=='running':
                store.save('AnalyticalExplanation',run['id'],{**run,'status':'failed','errorCode':'WORKER_INTERRUPTED','error':'The server stopped during generation. Saved facts and notes are preserved; request a fresh explanation.','completedAt':utc_now()})
                store.audit({'id':'analytics-worker'},'analytics.explanation_interrupted','AnalyticalExplanation',run['id'],run['institutionId'],details={'errorCode':'WORKER_INTERRUPTED'})
