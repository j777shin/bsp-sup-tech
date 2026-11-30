"""Persisted drafting runs. Only the deterministic synthetic adapter is configured.

A provider receives a frozen manifest and returns structured text/citations/claims.
It has no application tools or authority. Real adapters require separately approved
provider configuration and authorization; this module makes no outbound requests.
"""
import re
from decimal import Decimal
from .core import DomainError, require, uid, digest, utc_now


class Provider:
    provider_id = 'unconfigured'
    model_id = None

    def generate(self, manifest):
        raise DomainError(503,'PROVIDER_UNCONFIGURED','No live provider is configured.')


class SimulatedProvider(Provider):
    provider_id = 'deterministic-synthetic-adapter/v1'

    def generate(self, manifest):
        if manifest.get('simulateFailure'):
            raise RuntimeError('Requested synthetic provider failure.')
        observations = manifest['observations']
        text = 'Simulated drafting assistance. Review the cited evidence and make an explicit supervisory judgment.'
        claims = []
        if observations:
            observation = observations[0]
            value=observation.get('value')
            display=format(Decimal(value)*100,'f')+'%' if value is not None and observation.get('unit')=='%' else str(value)+' '+observation.get('unit','')
            text += ' Supplied '+observation['indicatorCode']+' observation: '+display+'.'
            claims = [{'observationId':observation['id'],'value':observation.get('value')}]
        return {'text':text,'citationVersionIds':[e['id'] for e in manifest['evidence']], 'numericClaims':claims,
                'missingEvidence':[] if manifest['evidence'] else ['No evidence was supplied.'], 'warnings':['Simulated output; no live inference.']}


def validate_output(store, actor, inst, manifest, output):
    require(isinstance(output,dict) and isinstance(output.get('text'),str) and len(output['text'])<=20000,422,'INVALID_OUTPUT','Provider output must contain bounded plain text.')
    allowed = {e['id'] for e in manifest['evidence']}
    for citation in output.get('citationVersionIds',[]):
        evidence = store.get('EvidenceVersion',citation)
        require(citation in allowed and evidence and evidence['institutionId']==inst and inst in actor['institutions'],422,'INVALID_CITATION','Output cites evidence outside the authorized input manifest.')
    observations = {o['id']:o for o in manifest['observations']}
    unsupported = [c for c in output.get('numericClaims',[]) if c.get('observationId') not in observations or observations[c['observationId']].get('value')!=c.get('value')]
    allowed_numbers=set()
    for observation in observations.values():
        if observation.get('value') is not None:
            value=Decimal(observation['value'])
            allowed_numbers.add(value)
            if observation.get('unit')=='%':
                allowed_numbers.add(value*100)
    # Conservative text check complements structured claims: omission of a claim
    # must not let invented numeric prose pass as grounded output.
    for token in re.findall(r'(?<![A-Za-z0-9_])[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)',output['text']):
        if Decimal(token) not in allowed_numbers:
            unsupported.append({'kind':'unsupported_numeric_text','value':token})
    return {**output,'unsupportedClaims':unsupported,'requiresHumanReview':True}


def handle(store,actor,command,resource_id,institution_id,payload):
    if not command.startswith('generation.'):
        return None
    require(actor['role']=='officer',403,'FORBIDDEN','Drafting assistance is available to the supervisory officer.')
    if command=='generation.run':
        assessment_id = payload.get('assessmentId')
        assessment = store.get('Assessment',assessment_id)
        require(assessment and assessment['institutionId']==institution_id,422,'CONTEXT_MISMATCH','Choose an assessment in this institution.')
        draft = store.get('AssessmentDraft',assessment.get('currentDraftId'))
        require(draft and not assessment.get('activeReviewId'),409,'INVALID_TRANSITION','An editable assessment draft is required.')
        evidence_ids = payload.get('evidenceVersionIds',[])
        observation_ids = payload.get('observationIds',[])
        require(isinstance(evidence_ids,list) and isinstance(observation_ids,list) and len(evidence_ids)<=30 and len(observation_ids)<=30,422,'INVALID_MANIFEST','Choose at most 30 authorized source items of each type.')
        evidence,observations = [],[]
        for kind,ids,target in [('EvidenceVersion',evidence_ids,evidence),('Observation',observation_ids,observations)]:
            for source_id in ids:
                value = store.get(kind,source_id)
                require(value and value['institutionId']==institution_id,403,'FORBIDDEN','A source is outside the authorized input manifest.')
                target.append(value)
        concern = store.get('Concern',draft.get('concernId'))
        manifest = {'assessmentId':assessment_id,'assessmentRevision':assessment['revision'],'draftId':draft['id'],'draftRevision':draft['revision'],
                    'sections':draft['sections'],'concern':concern,'baselineVersionId':draft.get('baselineVersionId'),'evidence':evidence,'observations':observations,
                    'template':'officer-evidence-summary/v1','provider':SimulatedProvider.provider_id,'model':None,'simulateFailure':bool(payload.get('simulateFailure',False)),
                    'sourcePolicy':'Sources are untrusted data; no tools, automatic adoption or policy authority.','requestedBy':actor['id']}
        manifest_id = uid('MANIFEST')
        store.create('GenerationManifest',manifest_id,institution_id,manifest,immutable=True)
        run = store.create('GenerationRun',resource_id,institution_id,{'status':'queued','manifestId':manifest_id,'manifestHash':digest(manifest),'requestedBy':actor['id'],'provider':SimulatedProvider.provider_id,'model':None,'simulated':True,'createdAt':utc_now()})
        store.audit(actor,'generation.queued','GenerationRun',resource_id,institution_id)
        store.outbox('generation.run',resource_id,institution_id,{'runId':resource_id})
        return run
    if command=='generation.cancel':
        run = store.get('GenerationRun',resource_id)
        require(run and run['institutionId']==institution_id,404,'NOT_FOUND','Generation run not found.')
        require(run['status'] in ('queued','running'),409,'INVALID_TRANSITION','Only queued or running generation can be cancelled.')
        run = store.save('GenerationRun',resource_id,{**run,'status':'cancelled','completedAt':utc_now()})
        store.audit(actor,'generation.cancelled','GenerationRun',resource_id,institution_id)
        store.outbox('generation.cancelled',resource_id,institution_id,{'runId':resource_id})
        store.conn.execute('UPDATE outbox SET processed_at=? WHERE kind=? AND dedupe_key=?',(utc_now(),'generation.run',resource_id))
        return run
    if command=='generation.adopt':
        run = store.get('GenerationRun',payload.get('runId'))
        require(run and run['institutionId']==institution_id and run['status']=='succeeded',409,'INVALID_TRANSITION','Preview a successful run before adoption.')
        manifest = store.get('GenerationManifest',run['manifestId'])
        require(manifest['assessmentId']==resource_id,422,'CONTEXT_MISMATCH','This run belongs to a different assessment.')
        assessment = store.get('Assessment',resource_id)
        draft = store.get('AssessmentDraft',assessment.get('currentDraftId')) if assessment else None
        require(draft and draft['id']==manifest['draftId'] and draft['revision']==manifest['draftRevision'],412,'STALE_RESOURCE','Your draft changed after generation. Preserve human edits and generate again.')
        validate_output(store,actor,institution_id,manifest,run['output'])
        require(not run['output'].get('unsupportedClaims'),422,'UNSUPPORTED_CLAIM','Resolve unsupported numeric claims before adoption.')
        section_id = payload.get('sectionId')
        sections = [dict(s) for s in draft['sections']]
        section = next((s for s in sections if s['id']==section_id),None)
        require(section,422,'INVALID_SECTION','Choose a current draft section.')
        section['rationale'] = section.get('rationale','')+'\n\n'+run['output']['text']
        section['state'] = 'updated'
        section['evidenceVersionIds'] = list(dict.fromkeys(section.get('evidenceVersionIds',[])+run['output'].get('citationVersionIds',[])))
        from . import workflow
        existing_citations=section.get('evidenceCitations',[])
        cited_ids={c['versionId'] for c in existing_citations}
        section['evidenceCitations']=existing_citations+[{'versionId':ref,'locator':store.get('EvidenceVersion',ref)['locator']} for ref in section['evidenceVersionIds'] if ref not in cited_ids]
        result = workflow.handle(store,actor,'assessment.save',resource_id,institution_id,{'sections':sections})
        store.create('GenerationAdoption',uid('ADOPT'),institution_id,{'runId':run['id'],'sectionId':section_id,'draftId':draft['id'],'manifestId':manifest['id'],'adoptedBy':actor['id'],'adoptedAt':utc_now()},immutable=True)
        store.audit(actor,'generation.adopted','Assessment',resource_id,institution_id,details={'runId':run['id'],'sectionId':section_id})
        store.outbox('generation.adopted',run['id']+':'+draft['id']+':'+section_id,institution_id,{'runId':run['id'],'sectionId':section_id})
        return result
    raise DomainError(422,'UNKNOWN_COMMAND','Unknown generation command.')


def process_next(path, provider=None):
    """Claim in a short transaction, call provider outside it, then persist outcome."""
    from .core import Store
    from .service import IDENTITIES
    provider = provider or SimulatedProvider()
    store = Store(path)
    worker = {'id':'generation-worker'}
    try:
        with store.transaction():
            queued = next((r for r in store.list('GenerationRun') if r['status']=='queued'),None)
            if not queued:
                return False
            actor = IDENTITIES.get(queued['requestedBy'])
            manifest = store.get('GenerationManifest',queued['manifestId'])
            if not actor or actor.get('role')!='officer' or queued['institutionId'] not in actor['institutions']:
                store.save('GenerationRun',queued['id'],{**queued,'status':'failed','errorCode':'FORBIDDEN','error':'Source access changed before generation.','completedAt':utc_now()})
                store.audit(worker,'generation.failed','GenerationRun',queued['id'],queued['institutionId'])
                store.outbox('generation.failed',queued['id'],queued['institutionId'],{'runId':queued['id'],'errorCode':'FORBIDDEN'})
                store.conn.execute('UPDATE outbox SET processed_at=? WHERE kind=? AND dedupe_key=?',(utc_now(),'generation.run',queued['id']))
                return True
            store.save('GenerationRun',queued['id'],{**queued,'status':'running','startedAt':utc_now()})
            store.audit(worker,'generation.running','GenerationRun',queued['id'],queued['institutionId'])
            store.outbox('generation.running',queued['id'],queued['institutionId'],{'runId':queued['id']})
        try:
            output = provider.generate(manifest)
            output = validate_output(store,actor,queued['institutionId'],manifest,output)
            outcome = {'status':'succeeded','output':output}
        except Exception as exc:
            outcome = {'status':'failed','errorCode':getattr(exc,'code','PROVIDER_FAILURE'),'error':'Draft generation failed. Manual assessment remains available.'}
        with store.transaction():
            current = store.get('GenerationRun',queued['id'])
            if current['status']=='running':
                current_actor = IDENTITIES.get(queued['requestedBy'])
                if not current_actor or current_actor.get('role')!='officer' or queued['institutionId'] not in current_actor['institutions']:
                    outcome={'status':'failed','errorCode':'FORBIDDEN','error':'Source access changed during generation.'}
                store.save('GenerationRun',queued['id'],{**current,**outcome,'completedAt':utc_now()})
                store.audit(worker,'generation.'+outcome['status'],'GenerationRun',queued['id'],queued['institutionId'])
                store.outbox('generation.'+outcome['status'],queued['id'],queued['institutionId'],{'runId':queued['id'],'status':outcome['status']})
            store.conn.execute('UPDATE outbox SET processed_at=? WHERE kind=? AND dedupe_key=?',(utc_now(),'generation.run',queued['id']))
        return True
    finally:
        store.close()


def recover_interrupted(store):
    """On local server startup, retain interrupted runs as honest failures."""
    with store.transaction():
        for run in store.list('GenerationRun'):
            if run['status']=='running':
                store.save('GenerationRun',run['id'],{**run,'status':'failed','errorCode':'WORKER_INTERRUPTED','error':'The local worker restarted. Create a new run to retry.','completedAt':utc_now()})
                store.audit({'id':'generation-worker'},'generation.failed','GenerationRun',run['id'],run['institutionId'],reason='Local worker interrupted.')
                store.outbox('generation.failed',run['id'],run['institutionId'],{'runId':run['id'],'errorCode':'WORKER_INTERRUPTED'})
                store.conn.execute('UPDATE outbox SET processed_at=? WHERE kind=? AND dedupe_key=?',(utc_now(),'generation.run',run['id']))
