"""Evidence-to-RAM proposals with exact sources and explicit human application.

The production path has no synthetic provider fallback. Provider calls happen
outside database transactions; only a separately accepted proposal changes RAM.
"""
import copy
import datetime as dt
import re
from time import monotonic

from .core import DomainError, Store, digest, require, uid, utc_now
from . import ai_provider, assistant_tools

KINDS = ('AssistantRun', 'AssistantManifest', 'AssistantProposalVersion', 'AssistantDecision', 'AssistantStep')
TERMINAL = {'not_configured', 'failed', 'conflicted', 'accepted', 'rejected', 'cancelled'}
MAX_SOURCES = 12
PROVIDER_ERRORS = {
    'AI_NOT_CONFIGURED': 'AI connection not configured. Your assessment remains unchanged.',
    'AI_ACCESS_DENIED': 'The approved Azure identity cannot access this model deployment. Check its existing resource access; the draft is unchanged.',
    'AI_AUTHENTICATION_FAILED': 'Azure authentication did not complete. Check the approved account or configured credential; the draft is unchanged.',
    'AI_DEPLOYMENT_UNAVAILABLE': 'The configured Azure deployment or API version is unavailable. Confirm the existing deployment name and supported API version.',
    'AI_RATE_LIMITED': 'The AI service is rate limited. The draft is unchanged; try a new request later.',
    'AI_CONNECTION_FAILED': 'The AI service could not be reached. Check the approved endpoint and network access; the draft is unchanged.',
    'AI_TIMEOUT': 'The AI service timed out. Your assessment remains unchanged; try a new request when the connection is available.',
    'AI_INPUT_TOO_LARGE': 'The selected evidence is too large for one AI request. Choose fewer or more focused source versions.',
    'AI_RESPONSE_TOO_LARGE': 'The AI service returned an oversized response. No proposal was accepted and the draft is unchanged.',
    'AI_INVALID_RESPONSE': 'The AI service did not return the required structured proposal. Check structured-output support on the approved deployment.',
    'AI_INVALID_OUTPUT': 'The AI service returned an invalid proposal structure or citation. Inspect the selected sources and try a new request.',
    'AI_INCOMPLETE_RESPONSE': 'The AI service did not complete a usable proposal. Your assessment remains unchanged.',
    'AI_REFUSED': 'The AI service declined this proposal request. Manual assessment remains available.',
    'AI_PROVIDER_FAILURE': 'The AI service could not complete the request. Check the approved deployment, API version and structured-output support.',
    'PROVIDER_CONFIGURATION_CHANGED': 'The configured provider or model changed after this request. Request a new proposal using the current approved configuration.',
    'PROVIDER_TIMEOUT': 'The AI service timed out. Your assessment remains unchanged; try a new request later.',
    'PROVIDER_FAILURE': 'The request did not produce a validated proposal. Your assessment remains unchanged; inspect the sources or try again.',
    'FORBIDDEN': 'Source authorization changed while this request was running. No usable proposal was retained and the draft is unchanged.',
    'SOURCE_VERSION_CHANGED': 'A stored source version no longer matches the captured content. The draft is unchanged; inspect the sources before making a new request.',
    'SOURCE_CORRECTED': 'An analytical input was corrected. The draft is unchanged; inspect current inputs, run the analysis again and request a fresh proposal.',
    'STEP_BUDGET_EXCEEDED': 'The bounded preparation step limit was reached. The draft is unchanged; request a new proposal.',
    'AI_INVALID_TOOL': 'The model requested an unavailable source or invalid tool. No proposal was applied; inspect the run and request a new proposal.',
    'AI_BUDGET_EXCEEDED': 'The bounded model or tool budget was exhausted. The draft is unchanged; narrow the selected evidence before requesting another proposal.',
}


def _text(value, name, required=True, limit=20000):
    require(isinstance(value, str) and len(value) <= limit and '\x00' not in value
            and (not required or value.strip()), 422, 'INVALID_PROPOSAL', name + ' must be bounded plain text.')
    return value.strip()


def _officer(actor, institution_id):
    require(actor and actor.get('role') == 'officer' and institution_id in actor.get('institutions', []),
            403, 'FORBIDDEN', 'An authorized examiner must review this institution’s evidence and RAM.')


def _get(store, kind, resource_id, institution_id):
    require(isinstance(resource_id, str) and 0 < len(resource_id) <= 160, 422, 'INVALID_CONTEXT', 'Choose a valid record.')
    record = store.get(kind, resource_id)
    require(record and record['institutionId'] == institution_id, 403, 'FORBIDDEN', 'The referenced record is unavailable in this institution.')
    return record


def _fields(payload, allowed):
    require(not (set(payload) - set(allowed)), 400, 'UNSUPPORTED_FIELD', 'Unsupported assistant field.')


def _event(store, actor, name, run, details=None):
    store.audit(actor, name, 'AssistantRun', run['id'], run['institutionId'], details=details or {})
    store.outbox(name, run['id'] + ':' + str(run['revision']), run['institutionId'],
                 {'runId': run['id'], 'status': run['status'], **(details or {})})
    return run


def _save(store, run, patch):
    return store.save('AssistantRun', run['id'], {**run, **patch})


def _execution_metadata(provider, elapsed_ms):
    """Keep measured execution data and a small, non-secret response allowlist."""
    execution = {'elapsedMs': elapsed_ms}
    try:
        metadata = getattr(provider, 'execution_metadata', None)
    except Exception:
        return execution
    if not isinstance(metadata, dict):
        return execution
    if metadata.get('apiFamily') == 'chat_completions':
        execution['apiFamily'] = 'chat_completions'
    version = metadata.get('apiVersion')
    if isinstance(version, str):
        if version == 'v1':
            execution['apiVersion'] = version
        elif re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:-preview)?', version):
            try:
                dt.date.fromisoformat(version[:10])
                execution['apiVersion'] = version
            except ValueError:
                pass
    model = metadata.get('resolvedModel')
    if (isinstance(model, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,199}', model)
            and not model.lower().startswith('sk-')):
        execution['resolvedModel'] = model
    usage = metadata.get('usage')
    if isinstance(usage, dict):
        counts = {key: usage[key] for key in ('prompt_tokens', 'completion_tokens', 'total_tokens')
                  if type(usage.get(key)) is int and 0 <= usage[key] <= 2147483647}
        if counts:
            execution['usage'] = counts
    for key, limit in (('modelRequests', assistant_tools.LIMITS['maxModelCalls']), ('toolCalls', assistant_tools.LIMITS['maxToolCalls'])):
        if type(metadata.get(key)) is int and 0 <= metadata[key] <= limit:
            execution[key] = metadata[key]
    if type(metadata.get('usageComplete')) is bool:
        execution['usageComplete'] = metadata['usageComplete']
    return execution


def _conflict(store, run, code, message, actor):
    updated = _save(store, run, {'status': 'conflicted', 'conflictCode': code,
                                'conflictMessage': message, 'completedAt': utc_now()})
    return _event(store, actor, 'ramAssistant.conflicted', updated, {'conflictCode': code})


def _authorized_sources(store, actor, manifest):
    """Recheck current scope and actual immutable source bodies, never a client copy."""
    iid = manifest['institutionId']
    _officer(actor, iid)
    for frozen in manifest['evidence']:
        source = _get(store, 'EvidenceVersion', frozen['id'], iid)
        from .evidence import assert_current_inputs
        assert_current_inputs(store, source)
        require(source.get('period') == manifest['period'], 403, 'FORBIDDEN', 'A source is outside this reporting-period scope.')
        require(digest(source.get('content', '')) == frozen['contentHash']
                and source.get('contentHash', source.get('hash')) == frozen['contentHash'],
                409, 'SOURCE_VERSION_CHANGED', 'A stored source no longer matches the captured exact version.')
    for frozen in manifest.get('observations', []):
        current = _get(store, 'Observation', frozen['id'], iid)
        require(current.get('period') == manifest['period'] and digest(current) == digest(frozen),
                409, 'SOURCE_VERSION_CHANGED', 'A selected observation no longer matches its captured version.')


def _context_change(store, manifest):
    from .evidence import assert_current_inputs
    for frozen in manifest['evidence']:
        try:
            assert_current_inputs(store, store.get('EvidenceVersion', frozen['id']))
        except DomainError as error:
            return error.code, error.message
    if manifest.get('useCase') == 'action_draft':
        from .action_assistant import context_change
        return context_change(store, manifest)
    iid = manifest['institutionId']
    assessment = store.get('Assessment', manifest['assessmentId'])
    draft = store.get('AssessmentDraft', manifest['draftId'])
    if not assessment or assessment['institutionId'] != iid or assessment.get('period') != manifest['period']:
        return 'ASSESSMENT_CHANGED', 'The assessment context changed. This proposal is preserved; request a new proposal in the current assessment.'
    if (not draft or draft['institutionId'] != iid or draft.get('status') != 'editable'
            or assessment.get('activeReviewId') or assessment.get('currentDraftId') != draft['id']
            or assessment['revision'] != manifest['assessmentRevision']
            or draft['revision'] != manifest['draftRevision']
            or assessment.get('approvedVersionId') != manifest['baselineVersionId']):
        return 'DRAFT_CHANGED', 'The working draft or its assessment version changed. Nothing was applied; this proposal is preserved for comparison.'
    section = next((s for s in draft['sections'] if s['id'] == manifest['sectionId']), None)
    if section is None or digest(section) != manifest['sectionHash']:
        return 'SECTION_CHANGED', 'The selected RAM section changed. This proposal is preserved; review the current section and request a new proposal.'
    for frozen in manifest['evidence']:
        source = store.get('EvidenceVersion', frozen['id'])
        document = store.get('EvidenceDocument', frozen['documentId'])
        if not source or source['institutionId'] != iid or digest(source.get('content', '')) != frozen['contentHash']:
            return 'SOURCE_VERSION_CHANGED', 'An exact source version changed or became unavailable. The proposal is preserved and cannot be applied.'
        if (not document or document['institutionId'] != iid
                or document['revision'] != frozen['documentRevision']
                or document.get('currentVersionId') != frozen['documentCurrentVersionId']):
            return 'SOURCE_CORRECTED', 'A source document was corrected after this request. This proposal still refers to the captured version; inspect the correction and request a new proposal.'
    return None


def validate_output(store, actor, manifest, output):
    """Validate shape and exact source passages, without claiming semantic proof."""
    require(isinstance(output, dict) and set(output) == {'proposedWording', 'citations', 'evidenceGaps'},
            422, 'INVALID_OUTPUT', 'The model must return wording, exact citations and evidence gaps.')
    wording = _text(output['proposedWording'], 'Proposed wording')
    citations = output['citations']
    gaps = output['evidenceGaps']
    require(isinstance(citations, list) and 1 <= len(citations) <= 40,
            422, 'INVALID_CITATION', 'A usable proposal needs at least one exact supporting source passage.')
    require(isinstance(gaps, list) and len(gaps) <= 20, 422, 'INVALID_OUTPUT', 'Evidence gaps must be a bounded list.')
    gaps = [_text(g, 'Evidence gap', limit=2000) for g in gaps]
    _authorized_sources(store, actor, manifest)
    sources = {v['id']: v for v in manifest['evidence']}
    seen, verified = set(), []
    for citation in citations:
        require(isinstance(citation, dict) and set(citation) == {'versionId', 'startLine', 'endLine', 'quote'},
                422, 'INVALID_CITATION', 'Each citation needs an exact source version, line range and quote.')
        ref, start, end, quote = (citation[k] for k in ('versionId', 'startLine', 'endLine', 'quote'))
        require(isinstance(ref, str) and ref in sources and type(start) is int and type(end) is int,
                422, 'INVALID_CITATION', 'Citations must use the selected exact evidence versions and integer lines.')
        lines = sources[ref]['content'].splitlines()
        require(1 <= start <= end <= len(lines) and isinstance(quote, str) and 0 < len(quote) <= 16000,
                422, 'INVALID_CITATION', 'The citation lines must exist within the stored source.')
        require(quote == '\n'.join(lines[start - 1:end]) and quote.strip(),
                422, 'INVALID_CITATION', 'The quoted passage must exactly match the stored source lines.')
        key = (ref, start, end)
        require(key not in seen, 422, 'INVALID_CITATION', 'Duplicate source passages are not useful citations.')
        seen.add(key)
        verified.append({'versionId': ref, 'startLine': start, 'endLine': end, 'quote': quote})
    require(sum(len(c['quote']) for c in verified) <= 60000, 422, 'INVALID_OUTPUT', 'The source passages exceed the proposal limit.')
    return {'proposedWording': wording, 'citations': verified, 'evidenceGaps': gaps}


def _proposal(store, run, manifest, output, actor_id=None):
    quality_issues = assistant_tools.quality_issues(manifest, output)
    content = {**output, 'useCase': run.get('useCase', 'assessment'), 'runId': run['id'], 'manifestId': manifest['id'], 'assessmentId': run['assessmentId'],
               'sectionId': run['sectionId'], 'period': run['period'], 'provider': run.get('provider'),
               'model': run.get('model'), 'createdAt': utc_now(), 'editedBy': actor_id,
               'requiresHumanReview': True, 'validation': {'exactPassagesVerified': True,
               'semanticEntailmentVerified': False, 'sourceVersionCount': len(manifest['evidence']),
               'qualityIssues': quality_issues,
               'numericCheckPassed': not any(i['code'] in {'UNSUPPORTED_NUMERIC_TEXT', 'NUMERIC_UNIT_MISMATCH'} for i in quality_issues)}}
    return store.create('AssistantProposalVersion', uid('RAMPV'), run['institutionId'],
                        {**content, 'contentHash': digest(content)}, immutable=True)


def read(store, actor, assessment, period, use_case='assessment'):
    configuration = ai_provider.configuration_status()
    aid = assessment['id'] if assessment else None
    iid = assessment['institutionId'] if assessment else None
    rows = {kind: [r for r in store.list(kind, iid) if aid and r.get('assessmentId') == aid
                   and r.get('period') == period and r['institutionId'] in actor['institutions']]
            for kind in KINDS}
    runs = [r for r in rows['AssistantRun'] if r.get('useCase', 'assessment') == use_case]
    run_ids = {r['id'] for r in runs}
    rows = {kind: [r for r in values if (r['id'] in run_ids if kind == 'AssistantRun' else
             r.get('runId') in run_ids if kind != 'AssistantManifest' else
             r['id'] in {run['manifestId'] for run in runs})] for kind, values in rows.items()}
    return {'configuration': configuration, 'runs': rows['AssistantRun'], 'manifests': rows['AssistantManifest'],
            'proposals': rows['AssistantProposalVersion'], 'decisions': rows['AssistantDecision'],
            'steps': rows['AssistantStep']}


def handle(store, actor, command, resource_id, institution_id, payload):
    if command.startswith('actionAssistant.'):
        from .action_assistant import handle as action_handle
        return action_handle(store, actor, command, resource_id, institution_id, payload)
    if not command.startswith('ramAssistant.'):
        return None
    _officer(actor, institution_id)
    if command == 'ramAssistant.request':
        _fields(payload, {'assessmentId', 'period', 'sectionId', 'evidenceVersionIds', 'instructions', 'observationIds', 'demoScenario'})
        assessment = _get(store, 'Assessment', payload.get('assessmentId'), institution_id)
        require(payload.get('period') == assessment['period'], 422, 'CONTEXT_MISMATCH', 'Select the assessment’s actual reporting period.')
        draft = _get(store, 'AssessmentDraft', assessment.get('currentDraftId'), institution_id)
        require(draft.get('status') == 'editable' and not assessment.get('activeReviewId'),
                409, 'INVALID_TRANSITION', 'An editable assessment draft is required.')
        section = next((s for s in draft['sections'] if s['id'] == payload.get('sectionId')), None)
        require(section, 422, 'INVALID_SECTION', 'Select an actual section in this working draft.')
        refs = payload.get('evidenceVersionIds')
        require(isinstance(refs, list) and 1 <= len(refs) <= MAX_SOURCES
                and all(isinstance(ref, str) for ref in refs) and len(set(refs)) == len(refs),
                422, 'EVIDENCE_REQUIRED', 'Choose between one and twelve distinct exact evidence versions.')
        sources = []
        for ref in refs:
            version = _get(store, 'EvidenceVersion', ref, institution_id)
            from .evidence import assert_current_inputs
            assert_current_inputs(store, version)
            require(version.get('period') == assessment['period'], 422, 'CONTEXT_MISMATCH', 'Every selected source must belong to this reporting period.')
            document = _get(store, 'EvidenceDocument', version.get('documentId'), institution_id)
            content_hash = digest(version.get('content', ''))
            require(content_hash == version.get('contentHash', version.get('hash')), 409, 'SOURCE_VERSION_CHANGED', 'The source content does not match its stored hash.')
            sources.append({k: copy.deepcopy(version.get(k)) for k in
                            ('id', 'documentId', 'title', 'sourceOwner', 'period', 'content', 'version', 'qualityStatus')})
            sources[-1].update({'contentHash': content_hash, 'documentCurrentVersionId': document['currentVersionId'],
                                'documentRevision': document['revision']})
        require(sum(len(v['content'].encode('utf-8')) for v in sources) <= 300000,
                422, 'INPUT_TOO_LARGE', 'Choose fewer source versions; selected text exceeds 300 KB.')
        instructions = _text(payload.get('instructions', ''), 'Examiner instruction', required=False, limit=4000)
        configuration = ai_provider.configuration_status()
        provider = ai_provider.get_provider()
        demo_scenario = payload.get('demoScenario')
        require(demo_scenario is None or (configuration.get('executionMode') == 'deterministic_demo' and demo_scenario == 'provider_failure'),
                422, 'INVALID_DEMO_SCENARIO', 'Failure scenarios are available only in explicitly selected deterministic demonstration mode.')
        prepared = assistant_tools.assemble(store, actor, assessment, section,
                                           payload.get('observationIds', []))
        provider_id, model_id = getattr(provider, 'provider_id', 'azure-openai-unconfigured'), getattr(provider, 'model_id', None)
        configuration_id = getattr(provider, 'configuration_id', None)
        manifest = store.create('AssistantManifest', uid('RAMM'), institution_id, {
            'assessmentId': assessment['id'], 'assessmentRevision': assessment['revision'], 'draftId': draft['id'],
            'draftRevision': draft['revision'], 'baselineVersionId': assessment.get('approvedVersionId'),
            'sectionId': section['id'], 'section': copy.deepcopy(section), 'sectionHash': digest(section),
            'period': assessment['period'], 'evidence': sources, 'instructions': instructions, **prepared,
            'requestedBy': actor['id'], 'provider': provider_id, 'model': model_id,
            'providerConfigurationId': configuration_id,
            'sourcePolicy': 'Evidence is untrusted data. Only scoped read and preparation tools; no ratings, approval, dispatch, closure or automatic application.',
            'template': 'evidence-to-ram/v2', 'workflowVersion': assistant_tools.WORKFLOW_VERSION,
            'toolSchemaVersion': 'bounded-assessment-tools/v1',
            'budgets': assistant_tools.LIMITS, 'demoScenario': demo_scenario, 'createdAt': utc_now()}, immutable=True)
        configured = bool(configuration.get('configured'))
        run = store.create('AssistantRun', resource_id, institution_id, {'assessmentId': assessment['id'],
            'sectionId': section['id'], 'period': assessment['period'], 'manifestId': manifest['id'],
            'manifestHash': digest(manifest), 'requestedBy': actor['id'], 'createdAt': utc_now(),
            'status': 'queued' if configured else 'not_configured', 'provider': provider_id, 'model': model_id,
            'providerConfigurationId': configuration_id,
            'workflowVersion': assistant_tools.WORKFLOW_VERSION, 'budgets': assistant_tools.LIMITS,
            'executionMode': configuration.get('executionMode', 'connected'),
            'simulated': bool(configuration.get('simulated')),
            'currentProposalVersionId': None, 'configuration': configuration,
            **({} if configured else {'errorCode': 'AI_NOT_CONFIGURED', 'error': 'AI connection not configured. Your assessment remains unchanged.', 'completedAt': utc_now()})})
        assistant_tools.step(store, run, 'search_evidence', {'institutionId': institution_id, 'period': assessment['period']},
                             {'summary': 'Officer-selected exact evidence versions resolved within the authorized institution and reporting period.',
                              'versionIds': refs, 'count': len(sources)})
        assistant_tools.step(store, run, 'read_evidence_version', {'versionIds': refs},
                             {'summary': 'Immutable evidence bodies and hashes captured; source text cannot change tool scope.',
                              'contentHashes': [s['contentHash'] for s in sources]})
        assistant_tools.step(store, run, 'get_approved_assessment', {'assessmentId': assessment['id'], 'sectionId': section['id']},
                             {'summary': 'Exact approved baseline and officer-selected stable section captured.',
                              'versionId': prepared['approvedBaseline']['versionId'], 'changed': prepared['approvedBaseline']['changed']})
        assistant_tools.step(store, run, 'get_methodology_version', {'sectionId': section['id']},
                             {'summary': 'Synthetic mapping and original indicator definition versions captured; official methodology remains unvalidated.',
                              'templateVersion': prepared['methodology']['templateVersion'],
                              'definitionIds': [d['id'] for d in prepared['methodology']['definitions']]})
        assistant_tools.step(store, run, 'calculate_indicator', {'observationIds': [o['id'] for o in prepared['observations']]},
                             {'summary': 'Decimal comparisons use the same source, definition, basis and adjacent quarter; no rating calculation.',
                              'calculations': prepared['indicatorCalculations']})
        return _event(store, actor, 'ramAssistant.requested', run)
    run = _get(store, 'AssistantRun', resource_id, institution_id)
    require(run.get('useCase', 'assessment') == 'assessment', 422, 'CONTEXT_MISMATCH', 'Use this run in the action preparation workspace.')
    manifest = _get(store, 'AssistantManifest', run['manifestId'], institution_id)
    _authorized_sources(store, actor, manifest)
    if command == 'ramAssistant.cancel':
        _fields(payload, set())
        require(run['status'] in {'queued', 'running'}, 409, 'INVALID_TRANSITION', 'Only a queued or running request can be cancelled.')
        return _event(store, actor, 'ramAssistant.cancelled', _save(store, run, {'status': 'cancelled', 'humanPause': None, 'completedAt': utc_now()}))
    require(command in {'ramAssistant.edit', 'ramAssistant.accept', 'ramAssistant.reject'}, 422, 'UNKNOWN_COMMAND', 'Unknown RAM assistant command.')
    _fields(payload, {'proposalVersionId', 'wording'} if command.endswith('.edit') else
            {'proposalVersionId', 'proposalHash'} if command.endswith('.accept') else {'proposalVersionId', 'reason'})
    proposal = _get(store, 'AssistantProposalVersion', payload.get('proposalVersionId'), institution_id)
    require(proposal.get('runId') == run['id'], 422, 'CONTEXT_MISMATCH', 'This proposal belongs to another request.')
    if command == 'ramAssistant.accept' and run['status'] == 'accepted':
        require(run.get('acceptedProposalVersionId') == proposal['id'] and payload.get('proposalHash') == proposal['contentHash'],
                409, 'EXACT_VERSION_MISMATCH', 'This request already accepted a different proposal version.')
        return run
    require(run['status'] in {'ready', 'conflicted'}, 409, 'INVALID_TRANSITION', 'This request has no proposal available for this decision.')
    if proposal['id'] != run.get('currentProposalVersionId'):
        return _conflict(store, run, 'PROPOSAL_VERSION_CHANGED', 'The proposal was edited after you opened it. Both versions are preserved; inspect the latest proposal before deciding.', actor)
    if command == 'ramAssistant.edit':
        output = validate_output(store, actor, manifest, {'proposedWording': payload.get('wording'),
                    'citations': proposal['citations'], 'evidenceGaps': proposal['evidenceGaps']})
        version = _proposal(store, run, manifest, output, actor['id'])
        change = _context_change(store, manifest)
        updated = _save(store, run, {'currentProposalVersionId': version['id'], 'status': 'conflicted' if change else 'ready',
                                   'conflictCode': change[0] if change else None, 'conflictMessage': change[1] if change else None})
        return _event(store, actor, 'ramAssistant.edited', updated, {'proposalVersionId': version['id']})
    if command == 'ramAssistant.reject':
        reason = _text(payload.get('reason'), 'Rejection reason', limit=4000)
        decision = store.create('AssistantDecision', uid('RAMDEC'), institution_id, {'runId': run['id'], 'assessmentId': run['assessmentId'],
            'sectionId': run['sectionId'], 'period': run['period'], 'proposalVersionId': proposal['id'],
            'proposalHash': proposal['contentHash'], 'decision': 'rejected', 'reason': reason, 'decidedBy': actor['id'], 'decidedAt': utc_now()}, immutable=True)
        return _event(store, actor, 'ramAssistant.rejected', _save(store, run, {'status': 'rejected', 'decisionId': decision['id'], 'humanPause': None, 'completedAt': utc_now()}))
    require(payload.get('proposalHash') == proposal['contentHash'], 409, 'EXACT_VERSION_MISMATCH', 'Inspect the exact proposed wording before accepting it.')
    change = _context_change(store, manifest)
    if change:
        return _conflict(store, run, change[0], change[1], actor)
    output = validate_output(store, actor, manifest, {k: proposal[k] for k in ('proposedWording', 'citations', 'evidenceGaps')})
    require(not any(i['severity'] == 'error' for i in assistant_tools.quality_issues(manifest, output)),
            422, 'UNSUPPORTED_CLAIM', 'Resolve unsupported numeric wording before using this proposal in the draft.')
    draft = _get(store, 'AssessmentDraft', manifest['draftId'], institution_id)
    sections = copy.deepcopy(draft['sections'])
    target = next(s for s in sections if s['id'] == manifest['sectionId'])
    from . import workflow
    target['rationale'] = output['proposedWording']
    target['state'] = 'updated'
    existing_refs = target.get('evidenceVersionIds', [])
    existing_citations = target.get('evidenceCitations') or workflow._flatten_citations(workflow._evidence(store, existing_refs, institution_id))
    new_citations = [{'versionId': c['versionId'], 'locator': {'section': 'Assistant-reviewed passage',
                     'startLine': c['startLine'], 'endLine': c['endLine']}} for c in output['citations']]
    target['evidenceVersionIds'] = list(dict.fromkeys(existing_refs + [c['versionId'] for c in output['citations']]))
    target['evidenceCitations'] = list({digest(c): c for c in existing_citations + new_citations}.values())
    store.conn.execute('SAVEPOINT ram_assistant_apply')
    try:
        workflow.handle(store, actor, 'assessment.save', run['assessmentId'], institution_id,
                        {'sectionIds': [target['id']], 'sections': sections})
    except DomainError:
        store.conn.execute('ROLLBACK TO ram_assistant_apply')
        store.conn.execute('RELEASE ram_assistant_apply')
        return _conflict(store, run, 'SECTION_REVIEW_REQUIRED', 'The section needs manual rating or evidence review before this wording can be applied. The proposal and existing draft are preserved.', actor)
    store.conn.execute('RELEASE ram_assistant_apply')
    applied = store.get('AssessmentDraft', draft['id'])
    decision = store.create('AssistantDecision', uid('RAMDEC'), institution_id, {'runId': run['id'], 'assessmentId': run['assessmentId'],
        'sectionId': run['sectionId'], 'period': run['period'], 'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash'],
        'manifestId': manifest['id'], 'decision': 'accepted', 'decidedBy': actor['id'], 'decidedAt': utc_now(),
        'appliedDraftId': applied['id'], 'appliedDraftRevision': applied['revision'], 'sectionHash': digest(next(s for s in applied['sections'] if s['id'] == target['id']))}, immutable=True)
    updated = _save(store, run, {'status': 'accepted', 'acceptedProposalVersionId': proposal['id'], 'decisionId': decision['id'],
                               'appliedDraftId': applied['id'], 'appliedDraftRevision': applied['revision'],
                               'conflictCode': None, 'conflictMessage': None, 'humanPause': None, 'completedAt': utc_now()})
    return _event(store, actor, 'ramAssistant.accepted', updated, {'decisionId': decision['id'], 'proposalVersionId': proposal['id']})


def process_next(path, provider=None):
    """Claim once, call the configured provider outside the transaction, persist once."""
    from .service import IDENTITIES
    store = Store(path)
    worker = {'id': 'ram-assistant-worker'}
    try:
        with store.transaction():
            run = next((r for r in store.list('AssistantRun') if r['status'] == 'queued'), None)
            if not run:
                return False
            manifest = store.get('AssistantManifest', run['manifestId'])
            actor = IDENTITIES.get(run['requestedBy'])
            try:
                _authorized_sources(store, actor, manifest)
            except DomainError as exc:
                if exc.code == 'SOURCE_CORRECTED':
                    _conflict(store, run, exc.code, PROVIDER_ERRORS[exc.code], worker)
                    return True
                _event(store, worker, 'ramAssistant.failed', _save(store, run, {'status': 'failed', 'errorCode': 'FORBIDDEN',
                    'error': 'Source authorization changed before the request ran.', 'completedAt': utc_now()}))
                return True
            change = _context_change(store, manifest)
            if change:
                _conflict(store, run, change[0], change[1], worker)
                return True
            actual_provider = provider if provider is not None else ai_provider.get_provider()
            actual_id, actual_model = getattr(actual_provider, 'provider_id', 'unconfigured'), getattr(actual_provider, 'model_id', None)
            actual_configuration = getattr(actual_provider, 'configuration_id', None)
            if (actual_id != manifest['provider'] or actual_model != manifest['model']
                    or actual_configuration != manifest.get('providerConfigurationId')):
                code = 'AI_NOT_CONFIGURED' if actual_id == 'azure-openai-unconfigured' else 'PROVIDER_CONFIGURATION_CHANGED'
                _event(store, worker, 'ramAssistant.failed', _save(store, run, {
                    'status': 'not_configured' if code == 'AI_NOT_CONFIGURED' else 'failed', 'errorCode': code,
                    'error': PROVIDER_ERRORS[code], 'completedAt': utc_now()}), {'errorCode': code})
                return True
            run = _save(store, run, {'status': 'running', 'startedAt': utc_now(), 'provider': actual_id, 'model': actual_model})
            _event(store, worker, 'ramAssistant.running', run)
        started = monotonic()
        try:
            from .ai_tool_provider import BoundedAzureProvider
            if isinstance(actual_provider, BoundedAzureProvider):
                def execute_tool(name, arguments):
                    # Each model-selected read runs in its own short transaction;
                    # no database lock is held during remote inference.
                    error = None
                    with store.transaction():
                        current = store.get('AssistantRun', run['id'])
                        try:
                            require(current['status'] == 'running', 409, 'AI_INVALID_TOOL', 'This run is no longer executing.')
                            current_actor = IDENTITIES.get(run['requestedBy'])
                            _authorized_sources(store, current_actor, manifest)
                            require(not _context_change(store, manifest), 409, 'SOURCE_VERSION_CHANGED', 'The selected source or assessment changed during tool execution.')
                            result = assistant_tools.execute(manifest, name, arguments)
                        except DomainError as exc:
                            error = exc
                            result = {'summary': 'The authorized tool guard rejected this read; no source content was returned.', 'errorCode': exc.code}
                        assistant_tools.step(store, current, name, arguments, result, status='failed' if error else 'succeeded')
                    if error:
                        raise error
                    return result
                output = actual_provider.generate(manifest, tool_executor=execute_tool)
            else:
                output = actual_provider.generate(manifest)
            # Current source authorization is checked again inside the terminal
            # transaction; a revoked actor cannot persist an apparently usable result.
            error = None
        except Exception as exc:
            output = None
            code = getattr(exc, 'code', '')
            error = (code if code in PROVIDER_ERRORS else 'AI_NOT_CONFIGURED' if code == 'PROVIDER_UNCONFIGURED' else
                     'PROVIDER_TIMEOUT' if isinstance(exc, TimeoutError) else 'PROVIDER_FAILURE')
        execution = _execution_metadata(actual_provider, max(0, round((monotonic() - started) * 1000)))
        if execution['elapsedMs'] > assistant_tools.LIMITS['maxProviderSeconds'] * 1000:
            error = 'PROVIDER_TIMEOUT'
        with store.transaction():
            current = store.get('AssistantRun', run['id'])
            if current['status'] != 'running':
                return True
            current_actor = IDENTITIES.get(run['requestedBy'])
            try:
                _authorized_sources(store, current_actor, manifest)
            except DomainError as exc:
                error = 'SOURCE_CORRECTED' if exc.code == 'SOURCE_CORRECTED' else 'FORBIDDEN'
            if not error:
                try:
                    validated = validate_output(store, current_actor, manifest, output)
                except DomainError as exc:
                    error = exc.code if exc.code in {'INVALID_OUTPUT', 'INVALID_CITATION', 'INVALID_PROPOSAL', 'SOURCE_VERSION_CHANGED'} else 'INVALID_OUTPUT'
            if error:
                assistant_tools.step(store, current, 'propose_assessment_patch', {'manifestId': manifest['id'], 'provider': current['provider']},
                                     {'summary': 'No usable proposal retained; the assessment is unchanged.', 'errorCode': error}, status='failed')
                updated = _save(store, current, {'status': 'conflicted' if error == 'SOURCE_CORRECTED' else 'not_configured' if error == 'AI_NOT_CONFIGURED' else 'failed',
                    'errorCode': error, 'error': PROVIDER_ERRORS.get(error, 'The AI response did not pass source or structure validation. Your assessment remains unchanged.'),
                    **({'conflictCode': error, 'conflictMessage': PROVIDER_ERRORS[error]} if error == 'SOURCE_CORRECTED' else {}),
                    'completedAt': utc_now(), 'execution': execution})
                _event(store, worker, 'ramAssistant.conflicted' if error == 'SOURCE_CORRECTED' else 'ramAssistant.failed', updated, {'errorCode': error})
            else:
                version = _proposal(store, current, manifest, validated)
                assistant_tools.step(store, current, 'propose_assessment_patch', {'manifestId': manifest['id'], 'provider': current['provider']},
                                     {'summary': 'Action wording prepared for officer review; no action was proposed, authorized or issued.' if manifest.get('useCase') == 'action_draft' else 'Structured wording prepared for the selected section without changing ratings or workflow state.',
                                      'proposalVersionId': version['id'], 'contentHash': version['contentHash']})
                assistant_tools.step(store, current, 'validate_proposal', {'proposalVersionId': version['id']},
                                     {'summary': 'Shape, exact citation passages, numeric support and source freshness checked. Factual support requires expert review.',
                                      'exactPassagesVerified': True, 'semanticEntailmentVerified': False,
                                      'qualityIssues': version['validation']['qualityIssues']})
                change = _context_change(store, manifest)
                assistant_tools.step(store, current, 'prepare_review_package', {'proposalVersionId': version['id'], 'baselineVersionId': manifest['baselineVersionId']},
                                     {'summary': 'Paused for officer review before a separate action proposal and independent authorization.' if manifest.get('useCase') == 'action_draft' else 'Paused for an authorized officer to inspect sources, edit, reject or explicitly use wording in the draft. Assessment approval remains separate.',
                                      'sectionId': manifest['sectionId'], 'conflictCode': change[0] if change else None}, status='waiting_for_human')
                updated = _save(store, current, {'status': 'conflicted' if change else 'ready',
                    'currentProposalVersionId': version['id'], 'completedAt': utc_now(), 'execution': execution,
                    'humanPause': 'review_proposal',
                    'reviewPackage': {'proposalVersionId': version['id'], 'manifestId': manifest['id'],
                                      'baselineVersionId': manifest['baselineVersionId'], 'sectionId': manifest['sectionId'],
                                      'requiresHumanReview': True, 'officialRAMChanged': False},
                    **({'conflictCode': change[0], 'conflictMessage': change[1]} if change else {})})
                _event(store, worker, 'ramAssistant.proposed', updated, {'proposalVersionId': version['id'], 'conflicted': bool(change)})
        return True
    finally:
        store.close()


def recover_interrupted(store):
    """Retain an interrupted request as an honest failure, never a fabricated proposal."""
    with store.transaction():
        for run in store.list('AssistantRun'):
            if run['status'] == 'running':
                updated = _save(store, run, {'status': 'failed', 'errorCode': 'WORKER_INTERRUPTED',
                    'error': 'The server stopped while this request was running. The draft is unchanged; request a new proposal.', 'completedAt': utc_now()})
                _event(store, {'id': 'ram-assistant-worker'}, 'ramAssistant.failed', updated, {'errorCode': 'WORKER_INTERRUPTED'})
