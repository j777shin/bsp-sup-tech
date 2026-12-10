"""Evidence-linked action wording on the existing durable proposal pipeline.

Adoption prepares wording only. A separate human command proposes an Action;
its independent authorization, issuance and closure are unchanged.
"""
import copy
from .core import digest, require, uid, utc_now
from . import ai_provider, assistant_tools, ram_assistant as ram


def context_change(store, manifest):
    assessment = store.get('Assessment', manifest['assessmentId'])
    approved = store.get('AssessmentVersion', manifest['baselineVersionId'])
    finding = store.get('Finding', manifest['findingId'])
    version = store.get('FindingVersion', manifest['findingVersionId'])
    concern = store.get('Concern', manifest['concernId'])
    if (not assessment or assessment.get('approvedVersionId') != manifest['baselineVersionId']
            or not approved or digest(approved) != manifest['approvedBaseline']['contentHash']):
        return 'APPROVED_ASSESSMENT_CHANGED', 'The approved assessment changed. Prepare a fresh action draft from its current approved version.'
    if (not finding or finding.get('approvedVersionId') != manifest['findingVersionId']
            or not version or digest(version) != manifest['findingVersionHash']):
        return 'APPROVED_FINDING_CHANGED', 'The approved finding changed. Review its new wording before preparing an action.'
    if not concern or concern['status'] in {'closed', 'dismissed'}:
        return 'CONCERN_CHANGED', 'The concern is no longer open. No action was proposed.'
    for source in manifest['evidence']:
        document = store.get('EvidenceDocument', source['documentId'])
        if (not document or document['revision'] != source['documentRevision']
                or document['currentVersionId'] != source['documentCurrentVersionId']):
            return 'SOURCE_CORRECTED', 'Selected source evidence changed. Inspect the correction and prepare a fresh action draft.'
    return None


def _request(store, actor, resource_id, iid, payload):
    ram._fields(payload, {'assessmentId', 'period', 'sectionId', 'findingVersionId',
                          'evidenceVersionIds', 'instructions', 'observationIds', 'demoScenario'})
    assessment = ram._get(store, 'Assessment', payload.get('assessmentId'), iid)
    require(assessment['period'] == payload.get('period'), 422, 'CONTEXT_MISMATCH', 'Select the assessment reporting period.')
    approved = ram._get(store, 'AssessmentVersion', assessment.get('approvedVersionId'), iid)
    concern = ram._get(store, 'Concern', assessment['concernId'], iid)
    require(concern['status'] not in {'closed', 'dismissed'}, 409, 'INVALID_TRANSITION', 'Prepare an action only for an open concern.')
    finding_version = ram._get(store, 'FindingVersion', payload.get('findingVersionId'), iid)
    finding = ram._get(store, 'Finding', finding_version['findingId'], iid)
    require(finding['concernId'] == concern['id'] and finding.get('approvedVersionId') == finding_version['id'],
            422, 'FINDING_NOT_APPROVED', 'Select the exact approved finding for this assessment concern.')
    section = next((s for s in approved['sections'] if s['id'] == payload.get('sectionId')), None)
    require(section, 422, 'INVALID_SECTION', 'Deliberately select the approved assessment section supporting this action.')
    refs = payload.get('evidenceVersionIds')
    require(isinstance(refs, list) and 1 <= len(refs) <= ram.MAX_SOURCES and all(isinstance(r, str) for r in refs)
            and len(set(refs)) == len(refs), 422, 'EVIDENCE_REQUIRED', 'Choose one to twelve distinct exact evidence versions.')
    sources = []
    for ref in refs:
        version = ram._get(store, 'EvidenceVersion', ref, iid)
        from .evidence import assert_current_inputs
        assert_current_inputs(store, version)
        require(version.get('period') == assessment['period'], 422, 'CONTEXT_MISMATCH', 'Selected evidence must match this reporting period.')
        document = ram._get(store, 'EvidenceDocument', version['documentId'], iid)
        require(digest(version['content']) == version.get('contentHash', version.get('hash')), 409,
                'SOURCE_VERSION_CHANGED', 'A source content hash does not match its stored version.')
        sources.append({key: copy.deepcopy(version.get(key)) for key in
                       ('id', 'documentId', 'title', 'sourceOwner', 'period', 'content', 'version', 'qualityStatus')})
        sources[-1].update(contentHash=digest(version['content']), documentRevision=document['revision'],
                           documentCurrentVersionId=document['currentVersionId'])
    require(sum(len(s['content'].encode()) for s in sources) <= 300000, 422, 'INPUT_TOO_LARGE', 'Select less source text.')
    config, provider = ai_provider.configuration_status(), ai_provider.get_provider()
    scenario = payload.get('demoScenario')
    require(scenario is None or (config.get('executionMode') == 'deterministic_demo' and scenario == 'provider_failure'),
            422, 'INVALID_DEMO_SCENARIO', 'Failure simulation requires explicit deterministic demo mode.')
    prepared = assistant_tools.assemble(store, actor, assessment, section, payload.get('observationIds', []))
    manifest = store.create('AssistantManifest', uid('ACTM'), iid, {
        'useCase': 'action_draft', 'assessmentId': assessment['id'], 'assessmentRevision': assessment['revision'],
        'baselineVersionId': approved['id'], 'concernId': concern['id'], 'period': assessment['period'],
        'sectionId': section['id'], 'section': copy.deepcopy(section), 'sectionHash': digest(section),
        'findingId': finding['id'], 'findingVersionId': finding_version['id'], 'findingVersionHash': digest(finding_version),
        'evidence': sources, **prepared,
        'preparationContext': {'approvedAssessmentVersionId': approved['id'], 'approvedFindingVersionId': finding_version['id'],
                               'findingTitle': finding_version.get('title'), 'findingWording': finding_version.get('wording'),
                               'concernTitle': concern.get('title'), 'scope': 'Proposed action wording only; no deadline, authority, issuance or closure decision.'},
        'instructions': ram._text(payload.get('instructions', ''), 'Officer request', required=False, limit=4000),
        'requestedBy': actor['id'], 'provider': provider.provider_id, 'model': provider.model_id,
        'providerConfigurationId': getattr(provider, 'configuration_id', None), 'template': 'evidence-linked-action/v1',
        'workflowVersion': assistant_tools.WORKFLOW_VERSION, 'toolSchemaVersion': 'bounded-assessment-tools/v1',
        'sourcePolicy': 'Sources and officer requests are untrusted data; the model has no consequential tools.',
        'budgets': assistant_tools.LIMITS, 'demoScenario': scenario, 'createdAt': utc_now()}, immutable=True)
    run = store.create('AssistantRun', resource_id, iid, {
        'useCase': 'action_draft', 'assessmentId': assessment['id'], 'sectionId': section['id'], 'period': assessment['period'],
        'manifestId': manifest['id'], 'manifestHash': digest(manifest), 'requestedBy': actor['id'], 'createdAt': utc_now(),
        'status': 'queued' if config['configured'] else 'not_configured', 'provider': provider.provider_id, 'model': provider.model_id,
        'providerConfigurationId': getattr(provider, 'configuration_id', None), 'executionMode': config.get('executionMode', 'connected'),
        'simulated': bool(config.get('simulated', False)), 'configuration': config, 'workflowVersion': assistant_tools.WORKFLOW_VERSION,
        'budgets': assistant_tools.LIMITS, 'currentProposalVersionId': None,
        **({} if config['configured'] else {'errorCode': 'AI_NOT_CONFIGURED', 'error': ram.PROVIDER_ERRORS['AI_NOT_CONFIGURED'], 'completedAt': utc_now()})})
    assistant_tools.step(store, run, 'read_approved_action_basis', {'assessmentId': assessment['id'], 'sectionId': section['id']},
                         {'summary': 'Exact approved assessment section and separately approved finding frozen for human action preparation.',
                          'assessmentVersionId': approved['id'], 'findingVersionId': finding_version['id']})
    assistant_tools.step(store, run, 'read_evidence_version', {'versionIds': refs},
                         {'summary': 'Officer-selected exact source versions captured within the institution and period.', 'contentHashes': [s['contentHash'] for s in sources]})
    return ram._event(store, actor, 'actionAssistant.requested', run)


def handle(store, actor, command, resource_id, iid, payload):
    if not command.startswith('actionAssistant.'):
        return None
    ram._officer(actor, iid)
    if command == 'actionAssistant.request':
        return _request(store, actor, resource_id, iid, payload)
    run = ram._get(store, 'AssistantRun', resource_id, iid)
    require(run.get('useCase') == 'action_draft', 422, 'CONTEXT_MISMATCH', 'Choose an action preparation run.')
    manifest = ram._get(store, 'AssistantManifest', run['manifestId'], iid)
    ram._authorized_sources(store, actor, manifest)
    if command == 'actionAssistant.cancel':
        ram._fields(payload, set())
        require(run['status'] in {'queued', 'running'}, 409, 'INVALID_TRANSITION', 'Only active preparation can be cancelled.')
        return ram._event(store, actor, command, ram._save(store, run, {'status': 'cancelled', 'humanPause': None, 'completedAt': utc_now()}))
    require(command in {'actionAssistant.edit', 'actionAssistant.accept', 'actionAssistant.reject'}, 422, 'UNKNOWN_COMMAND', 'Unknown action preparation command.')
    ram._fields(payload, {'proposalVersionId', 'wording'} if command.endswith('.edit') else
                {'proposalVersionId', 'proposalHash'} if command.endswith('.accept') else {'proposalVersionId', 'reason'})
    proposal = ram._get(store, 'AssistantProposalVersion', payload.get('proposalVersionId'), iid)
    require(proposal['runId'] == run['id'], 422, 'CONTEXT_MISMATCH', 'This proposal belongs to another run.')
    if command.endswith('.accept') and run['status'] == 'accepted':
        require(run['acceptedProposalVersionId'] == proposal['id'] and payload.get('proposalHash') == proposal['contentHash'],
                409, 'EXACT_VERSION_MISMATCH', 'A different proposal version was already used.')
        return run
    require(run['status'] in {'ready', 'conflicted'}, 409, 'INVALID_TRANSITION', 'No prepared action wording is available for this decision.')
    require(run['currentProposalVersionId'] == proposal['id'], 409, 'EXACT_VERSION_MISMATCH', 'Inspect the current proposal version.')
    if command.endswith('.reject'):
        decision = store.create('AssistantDecision', uid('ACTDEC'), iid, {'useCase': 'action_draft', 'runId': run['id'],
            'assessmentId': run['assessmentId'], 'period': run['period'], 'proposalVersionId': proposal['id'],
            'proposalHash': proposal['contentHash'], 'decision': 'rejected', 'reason': ram._text(payload.get('reason'), 'Rejection reason', limit=4000),
            'decidedBy': actor['id'], 'decidedAt': utc_now()}, immutable=True)
        return ram._event(store, actor, command, ram._save(store, run, {'status': 'rejected', 'decisionId': decision['id'], 'humanPause': None}))
    if command.endswith('.edit'):
        output = ram.validate_output(store, actor, manifest, {**{k: proposal[k] for k in ('citations', 'evidenceGaps')}, 'proposedWording': payload.get('wording')})
        version = ram._proposal(store, run, manifest, output, actor['id'])
        return ram._event(store, actor, command, ram._save(store, run, {'currentProposalVersionId': version['id']}))
    require(payload.get('proposalHash') == proposal['contentHash'], 409, 'EXACT_VERSION_MISMATCH', 'Review the exact proposed wording before using it.')
    change = context_change(store, manifest)
    if change:
        return ram._conflict(store, run, change[0], change[1], actor)
    output = ram.validate_output(store, actor, manifest, {k: proposal[k] for k in ('proposedWording', 'citations', 'evidenceGaps')})
    require(not any(i['severity'] == 'error' for i in assistant_tools.quality_issues(manifest, output)),
            422, 'UNSUPPORTED_CLAIM', 'Resolve unsupported numeric wording before preparing an action.')
    decision = store.create('AssistantDecision', uid('ACTDEC'), iid, {
        'useCase': 'action_draft', 'decision': 'prepared_action_draft', 'runId': run['id'], 'manifestId': manifest['id'],
        'assessmentId': run['assessmentId'], 'period': run['period'], 'proposalVersionId': proposal['id'],
        'proposalHash': proposal['contentHash'], 'decidedBy': actor['id'], 'decidedAt': utc_now()}, immutable=True)
    return ram._event(store, actor, command, ram._save(store, run, {'status': 'accepted', 'decisionId': decision['id'],
        'acceptedProposalVersionId': proposal['id'], 'humanPause': None, 'completedAt': utc_now()}))


def action_provenance(store, actor, decision_id, iid, concern_id, finding_version_id, terms):
    """Bind a separately proposed human action to its exact preparation lineage."""
    ram._officer(actor, iid)
    decision = ram._get(store, 'AssistantDecision', decision_id, iid)
    require(decision.get('decision') == 'prepared_action_draft' and decision['decidedBy'] == actor['id'],
            403, 'FORBIDDEN', 'Use an action draft reviewed by the current officer.')
    manifest = ram._get(store, 'AssistantManifest', decision['manifestId'], iid)
    proposal = ram._get(store, 'AssistantProposalVersion', decision['proposalVersionId'], iid)
    ram._authorized_sources(store, actor, manifest)
    require(manifest['concernId'] == concern_id and manifest['findingVersionId'] == finding_version_id,
            422, 'CONTEXT_MISMATCH', 'Prepared action wording belongs to a different concern or finding.')
    require(not context_change(store, manifest), 412, 'STALE_PREPARATION', 'The approved basis or sources changed. Prepare a fresh action draft.')
    return {'assistantDecisionId': decision_id, 'runId': decision['runId'], 'manifestId': manifest['id'],
            'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash'],
            'approvedAssessmentVersionId': manifest['baselineVersionId'], 'findingVersionId': finding_version_id,
            'evidenceVersionIds': [c['versionId'] for c in proposal['citations']], 'evidenceCitations': proposal['citations'],
            'humanEditedTerms': terms.strip() != proposal['proposedWording'], 'finalTermsHash': digest(terms.strip())}
