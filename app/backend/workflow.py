"""Persistent supervisory workflow; demonstration authority policy, pending BSP validation.

All commands execute inside the server's immediate transaction, after scope,
If-Match and idempotency validation. Review and authorization bind immutable
content. No command sends correspondence. Ratings are calculated with the
configured RAM methodology (ram_engine) as a reference for the examiner; the
examiner's recorded rating remains the judgment, and a changed rating that
differs from the calculation needs a recorded reason.
"""
import copy
import re
from .core import DomainError, require, uid, digest, utc_now
from . import ram_engine

SECTION_STATES = {'carried_forward_pending', 'not_assessed', 'evidence_missing', 'carried_forward_reviewed', 'updated', 'not_applicable'}
RISK = {'low', 'moderate', 'above_average', 'high'}
QRM = {'strong', 'acceptable', 'needs_improvement', 'weak'}
COMPOSITE = {'strong', 'adequate', 'needs_improvement', 'weak', 'critical'}


def section_rating_choices(section):
    if section.get('type') == 'ram':
        return RISK
    if section.get('type') == 'support':
        return QRM
    if section.get('targetId') == 'composite':
        return COMPOSITE
    return RISK | QRM | COMPOSITE

ACTION_ACTIVE = {'awaiting_response', 'under_follow_up', 'escalated'}
WORKFLOW_KINDS = {'Concern', 'Assessment', 'AssessmentDraft', 'AssessmentVersion', 'Review', 'Finding', 'FindingVersion', 'Action', 'Response', 'ResponseAssessment', 'ClosureDecision', 'Handback', 'HandbackVersion'}


def _role(actor, role):
    require(actor['role'] == role, 403, 'FORBIDDEN', 'This decision requires the demonstration ' + role + ' role.')


def _text(value, label, required=True, limit=20000):
    require(isinstance(value, str) and len(value) <= limit and (not required or value.strip()), 422, 'DOMAIN_VALIDATION', label + ' is required and must be valid text.')
    return value.strip()


def _date(value):
    import datetime
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 422, 'DOMAIN_VALIDATION', 'Use an ISO calendar date.')
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise DomainError(422, 'DOMAIN_VALIDATION', 'Invalid calendar date.')
    return value


def _fields(payload, allowed):
    require(isinstance(payload, dict), 422, 'DOMAIN_VALIDATION', 'A command payload must be an object.')
    require(not (set(payload) - set(allowed)), 400, 'UNSUPPORTED_FIELD', 'Unsupported fields: ' + ', '.join(sorted(set(payload) - set(allowed))))


def _get(store, kind, resource_id, institution_id):
    require(isinstance(resource_id, str) and 0 < len(resource_id) <= 160, 422, 'DOMAIN_VALIDATION', 'Use a valid resource identifier.')
    row = store.get(kind, resource_id)
    require(row is not None, 404, 'NOT_FOUND', kind + ' was not found.')
    require(row['institutionId'] == institution_id, 422, 'CONTEXT_MISMATCH', 'The resource belongs to a different institution.')
    return row


def _default_locator(version):
    lines = version.get('content', '').splitlines() or ['']
    start = next((i + 1 for i, line in enumerate(lines) if line.startswith('Section 1.')), 1)
    end = next((i for i, line in enumerate(lines[start:], start=start) if line.startswith('Section 2.')), min(len(lines), start + 2))
    return {'section': lines[start - 1] if lines[start - 1] else 'Cited passage', 'startLine': start, 'endLine': max(start, end)}


def _evidence(store, refs, institution_id, required=False, citations=None):
    require(isinstance(refs, list) and len(refs) <= 100 and all(isinstance(x, str) for x in refs), 422, 'DOMAIN_VALIDATION', 'Evidence references must be version identifiers.')
    require(not required or refs, 422, 'EVIDENCE_REQUIRED', 'Evidence is required for this decision.')
    require(len(refs) == len(set(refs)), 422, 'DOMAIN_VALIDATION', 'Duplicate evidence references.')
    versions = {ref: _get(store, 'EvidenceVersion', ref, institution_id) for ref in refs}
    if citations is None:
        citations = [{'versionId': ref, 'locator': _default_locator(version)} for ref, version in versions.items()]
    require(isinstance(citations, list) and len(citations) <= 100, 422, 'INVALID_CITATION', 'Citations must be a bounded array of version passages.')
    locators = {ref: [] for ref in refs}
    for citation in citations:
        require(isinstance(citation, dict) and set(citation) == {'versionId', 'locator'}, 422, 'INVALID_CITATION', 'A citation needs an exact version and locator.')
        ref, locator = citation['versionId'], citation['locator']
        require(isinstance(ref, str) and ref in versions and isinstance(locator, dict) and set(locator) == {'section', 'startLine', 'endLine'}, 422, 'INVALID_CITATION', 'Citations must belong to the selected evidence versions.')
        require(isinstance(locator['section'], str) and 0 < len(locator['section']) <= 300, 422, 'INVALID_CITATION', 'Give the cited section or passage a readable label.')
        start, end = locator['startLine'], locator['endLine']
        lines = max(1, len(versions[ref].get('content', '').splitlines()))
        require(type(start) is int and type(end) is int and 1 <= start <= end <= lines, 422, 'INVALID_CITATION', 'Citation lines must exist within the immutable source version.')
        if locator not in locators[ref]:
            locators[ref].append(copy.deepcopy(locator))
    require(all(locators.values()) or not refs, 422, 'INVALID_CITATION', 'Every selected evidence version needs an inspectable passage locator.')
    return [{'versionId': ref, 'contentHash': version.get('contentHash', version.get('hash')), 'documentId': version.get('documentId'), 'locators': locators[ref]} for ref, version in versions.items()]


def _flatten_citations(manifest):
    return [{'versionId': item['versionId'], 'locator': copy.deepcopy(locator)} for item in manifest for locator in item['locators']]


def _event(store, actor, command, kind, row, reason=None, details=None):
    store.audit(actor, command, kind, row['id'], row['institutionId'], reason=reason, details=details)
    store.outbox('workflow.changed', uid('EVT'), row['institutionId'], {'command': command, 'kind': kind, 'resourceId': row['id'], 'revision': row['revision']})
    return row


def _data(row):
    return {k: copy.deepcopy(v) for k, v in row.items() if k not in {'id', 'institutionId', 'revision'}}


def _save(store, kind, row, patch):
    data = _data(row)
    data.update(copy.deepcopy(patch))
    return store.save(kind, row['id'], data)



# Carry-forward is a confirmation of unchanged approved work, never a completion
# shortcut. Existing drafts are assessed by immutable source identity and content;
# no migration rewrites historical snapshots or supplies a rationale.
_CARRY_METADATA = {'state', 'reviewedBy', 'reviewedAt', 'carryOrigin', 'baselineSectionId', 'adoptionProvenance'}


def _section_content(section):
    return {k: v for k, v in section.items() if k not in _CARRY_METADATA}


def _carry_reason(store, assessment, section, before=None, allow_reviewed=False, allow_unassessed=False):
    baseline_id = assessment.get('approvedVersionId')
    baseline = store.get('AssessmentVersion', baseline_id) if baseline_id else None
    if not baseline or baseline.get('assessmentId') != assessment['id'] or baseline['institutionId'] != assessment['institutionId']:
        return 'No identified approved assessment baseline.'
    source = next((item for item in baseline['sections'] if item['id'] == section['id']), None)
    if source is None:
        return 'This section has not been carried from the approved assessment.'
    current_state = (before or section).get('state')
    if current_state == 'not_assessed' and not allow_unassessed:
        return 'This section is unassessed; review it individually.'
    if current_state == 'carried_forward_pending':
        origin = section.get('carryOrigin', {})
        if origin.get('kind') != 'approved_assessment' or origin.get('versionId') != baseline_id or section.get('baselineSectionId') != section['id']:
            return 'The carried section has no identified approved source.'
    if current_state == 'evidence_missing':
        return 'Evidence is missing; resolve this section individually.'
    if current_state in {'updated', 'not_applicable'}:
        return 'An explicit current judgment is already recorded.'
    if current_state == 'carried_forward_reviewed' and not allow_reviewed:
        return 'This carried section is already reviewed.'
    if source.get('state') in {'not_assessed', 'evidence_missing', 'not_applicable'}:
        return 'The approved source does not contain an assessed judgment to carry.'
    if section.get('type') in {'support', 'overlay'} and section.get('rating') not in tuple(section_rating_choices(section)):
        return 'Review this section rating individually using its own assessment scale.'
    if _section_content(section) != _section_content(source):
        return 'The content differs from the approved baseline; record an updated judgment.'
    if not isinstance(section.get('rationale'), str) or not section['rationale'].strip():
        return 'A supervisory rationale is missing.'
    refs = section.get('evidenceVersionIds', [])
    if not refs:
        return 'Select adequate evidence for this section.'
    try:
        _evidence(store, refs, assessment['institutionId'], required=True, citations=section.get('evidenceCitations'))
    except DomainError:
        return 'Review the selected evidence and its cited passages.'
    for ref in refs:
        version = store.get('EvidenceVersion', ref)
        if not version or version.get('qualityStatus') != 'verified':
            return 'Selected evidence is not verified; assess this section individually.'
        document = store.get('EvidenceDocument', version.get('documentId'))
        if not document or document.get('currentVersionId') != ref:
            return 'Evidence has changed since approval; review the corrected source individually.'
    return None


def carry_forward_preview(store, assessment):
    draft = store.get('AssessmentDraft', assessment.get('currentDraftId')) if assessment.get('currentDraftId') else None
    result = {'assessmentId': assessment['id'], 'baselineVersionId': assessment.get('approvedVersionId'), 'eligible': [], 'manualEligible': [], 'unresolved': [], 'policy': 'Only unchanged sections from the approved assessment with verified current evidence can be reviewed together. Missing or changed work needs an individual judgment.'}
    if not draft or draft.get('status') != 'editable' or assessment.get('activeReviewId'):
        return result
    for section in draft['sections']:
        reason = _carry_reason(store, assessment, section)
        item = {'sectionId': section['id'], 'label': section['label'], 'state': section['state']}
        if _carry_reason(store, assessment, section, allow_reviewed=True, allow_unassessed=True) is None:
            result['manualEligible'].append(item)
        if reason:
            result['unresolved'].append({**item, 'reason': reason})
        else:
            result['eligible'].append({**item, 'baselineSectionId': section['id']})
    return result


def _carry_metadata(section, approved_version):
    source = next((s for s in approved_version['sections'] if s['id'] == section['id']), None) if approved_version else None
    if source and _section_content(section) == _section_content(source):
        section['carryOrigin'] = {'kind': 'approved_assessment', 'versionId': approved_version['id']}
        section['baselineSectionId'] = source['id']
    else:
        section.pop('carryOrigin', None)
        section.pop('baselineSectionId', None)


def seed(store, fixture):
    """Add a prior approved synthetic RAM and an explicitly unreviewed successor.

    Prior approval is scenario history only. It is not inferred from the current
    officer's review or from an alert. RAM/support/overlay content stays distinct.
    """
    tables = fixture['tables']
    for inst in tables['Institution']:
        iid = inst['institution_id']
        aid = 'ASM-' + iid
        if store.get('Assessment', aid):
            continue
        cid = 'CON-' + iid
        evidence = ['EVDV-' + iid + '-1']
        signal_rows = [x for x in tables['Signal'] if x['institution_id'] == iid]
        signals = [x['signal_id'] for x in signal_rows]
        for signal in signal_rows:
            if not store.get('Signal', signal['signal_id']):
                store.create('Signal', signal['signal_id'], iid, {**signal, 'title': signal['title'], 'severity': signal['severity'], 'source': signal['source'], 'scenarioHistory': True}, immutable=True)
        store.create('Concern', cid, iid, {'title': 'Credit quality and supervisory follow-up', 'status': 'investigating', 'ownerId': 'restricted' if iid=='INS-0001' else 'officer', 'signalIds': signals, 'rationale': 'Synthetic continuing offsite investigation; signals inform officer judgment.', 'nextReviewDate': '2026-12-21', 'sourceOwnership': 'DSA / originating evidence owner', 'supervisoryOwnership': 'Assigned account officer', 'recordsCustody': 'Demonstration local repository'})
        ram = next((x for x in tables['RiskAssessment'] if x['institution_id'] == iid), None)
        sections = []
        if ram:
            acts = {x['sig_activity_id']: x for x in tables['SignificantActivity'] if x['institution_id'] == iid}
            for cell in tables['RAMCell']:
                if cell['ram_id'] != ram['ram_id']:
                    continue
                sections.append({'id': cell['cell_id'], 'type': 'ram', 'activityId': cell['sig_activity_id'], 'riskType': cell['risk_type'], 'label': acts.get(cell['sig_activity_id'], {}).get('name', cell['sig_activity_id']) + ' / ' + cell['risk_type'].replace('_', ' '), 'materiality': acts.get(cell['sig_activity_id'], {}).get('materiality'), 'state': 'carried_forward_reviewed' if cell.get('is_in_scope_this_cycle') else 'not_applicable', 'rationale': cell.get('rationale') or 'Synthetic prior assessment outside this cycle.', 'inherentRisk': cell.get('inherent_risk'), 'riskManagement': cell.get('risk_management'), 'netRisk': cell.get('net_risk'), 'evidenceVersionIds': evidence, 'observationIds': cell.get('linked_value_ids', []), 'findingIds': cell.get('linked_finding_ids', [])})
            for support in tables['SupportAssessment']:
                if support['ram_id'] == ram['ram_id']:
                    sections.append({'id': support['support_id'], 'type': 'support', 'label': 'Institutional support / ' + support['component'], 'state': 'carried_forward_reviewed', 'rationale': support.get('rationale') or 'Synthetic prior assessment.', 'rating': support.get('rating'), 'evidenceVersionIds': evidence, 'observationIds': support.get('linked_value_ids', [])})
            for overlay in tables['Override']:
                if overlay['ram_id'] == ram['ram_id']:
                    sections.append({'id': overlay['override_id'], 'type': 'overlay', 'label': 'Supervisory overlay / ' + overlay['target_id'], 'state': 'carried_forward_reviewed', 'rationale': overlay.get('reason') or 'Synthetic overlay for review.', 'rating': overlay.get('proposed_rating'), 'baselineRating': overlay.get('baseline_rating'), 'targetId': overlay.get('target_id'), 'priorApprovalStatus': overlay.get('approval_status'), 'evidenceVersionIds': evidence})
        for section in sections:
            section['evidenceCitations'] = _flatten_citations(_evidence(store, section['evidenceVersionIds'], iid))
        approved_id = 'ASV-' + iid + '-baseline'
        approved_content = {'assessmentId': aid, 'concernId': cid, 'period': '2026Q3', 'sections': sections, 'evidenceManifest': _evidence(store, evidence, iid), 'baselineVersionId': None, 'scenarioHistory': True}
        store.create('AssessmentVersion', approved_id, iid, {**approved_content, 'contentHash': digest(approved_content), 'submittedBy': 'synthetic-fixture', 'submittedAt': '2026-10-20T01:00:00Z'}, immutable=True)
        draft_id = 'DRF-' + iid + '-initial'
        draft_sections = copy.deepcopy(sections)
        for section in draft_sections:
            section['state'] = 'carried_forward_pending'
            section['carryOrigin'] = {'kind': 'approved_assessment', 'versionId': approved_id}
            section['baselineSectionId'] = section['id']
            if _carry_reason(store, {'id': aid, 'institutionId': iid, 'approvedVersionId': approved_id}, section) is not None:
                section['state'] = 'not_assessed'
        store.create('AssessmentDraft', draft_id, iid, {'assessmentId': aid, 'concernId': cid, 'period': '2026Q3', 'baselineVersionId': approved_id, 'sections': draft_sections, 'status': 'editable', 'createdBy': 'synthetic-fixture'})
        store.create('Assessment', aid, iid, {'concernId': cid, 'period': '2026Q3', 'assessmentType': 'continuing_offsite', 'approvedVersionId': approved_id, 'currentDraftId': draft_id, 'activeReviewId': None, 'lastSubmittedVersionId': None, 'policyStatus': 'Demonstration policy awaiting BSP validation; ratings are calculated with the interim BSP RAM methodology as a reference for examiner judgment.'})
        fid = 'FNG-' + iid
        fvid = 'FNV-' + iid + '-baseline'
        wording = next((x for x in tables['Finding'] if x['institution_id'] == iid), {})
        content = {'findingId': fid, 'title': wording.get('title', 'Credit monitoring follow-up'), 'wording': wording.get('description', 'Verify credit monitoring evidence and document the supervisory judgment.'), 'evidenceVersionIds': evidence}
        store.create('FindingVersion', fvid, iid, {**content, 'contentHash': digest(content), 'createdBy': 'synthetic-fixture', 'createdAt': '2026-10-20T01:00:00Z'}, immutable=True)
        store.create('Finding', fid, iid, {'concernId': cid, 'currentVersionId': fvid, 'approvedVersionId': fvid, 'approval': {'actorId': 'synthetic-fixture', 'reason': 'Scenario prior approval', 'contentHash': digest(content), 'versionId': fvid}})


def _validate_sections(store, draft, incoming, actor, institution_id, reviewed_section_ids=None):
    require(isinstance(incoming, list) and len(incoming) <= 250, 422, 'DOMAIN_VALIDATION', 'Sections must be a bounded array.')
    require(all(isinstance(s, dict) and isinstance(s.get('id'), str) for s in incoming), 422, 'DOMAIN_VALIDATION', 'Every section needs a valid identifier.')
    current = {s['id']: s for s in draft['sections']}
    require(len(incoming) == len(current) and {s.get('id') for s in incoming if isinstance(s, dict)} == set(current), 422, 'DOMAIN_VALIDATION', 'Keep the complete RAM, support and overlay section manifest.')
    if reviewed_section_ids is not None:
        require(isinstance(reviewed_section_ids, list) and all(isinstance(value, str) for value in reviewed_section_ids) and len(set(reviewed_section_ids)) == len(reviewed_section_ids) and set(reviewed_section_ids) <= set(current), 422, 'DOMAIN_VALIDATION', 'Choose valid sections to save.')
    result = []
    assessment = _get(store, 'Assessment', draft['assessmentId'], institution_id)
    approved_version = store.get('AssessmentVersion', assessment.get('approvedVersionId')) if assessment.get('approvedVersionId') else None
    editable = {'id', 'state', 'rationale', 'inherentRisk', 'riskManagement', 'netRisk', 'judgmentReason', 'rating', 'evidenceVersionIds', 'evidenceCitations'}
    for raw in incoming:
        require(isinstance(raw, dict), 422, 'DOMAIN_VALIDATION', 'Invalid section.')
        before = current[raw['id']]
        require(all(raw.get(k) == v for k, v in before.items() if k not in editable and k not in {'reviewedBy', 'reviewedAt', 'adoptionProvenance'}), 422, 'DOMAIN_VALIDATION', 'Section structure and source links cannot be changed.')
        require(not (set(raw) - set(before) - editable), 400, 'UNSUPPORTED_FIELD', 'Unsupported section field.')
        state = raw.get('state', before['state'])
        require(isinstance(state, str) and state in SECTION_STATES, 422, 'DOMAIN_VALIDATION', 'Unknown section state.')
        require(state != 'carried_forward_pending' or before['state'] == 'carried_forward_pending', 422, 'INVALID_CARRY_FORWARD', 'Pending carried sections are created only from a verified approved source.')
        rationale = _text(raw.get('rationale', ''), 'Section rationale', required=state != 'not_assessed')
        refs = raw.get('evidenceVersionIds', [])
        citation_manifest = _evidence(store, refs, institution_id, required=state in {'updated', 'carried_forward_reviewed'}, citations=raw.get('evidenceCitations'))
        section = copy.deepcopy(before)
        for key in editable - {'id'}:
            if key in raw:
                section[key] = copy.deepcopy(raw[key])
        section.update({'state': state, 'rationale': rationale, 'evidenceCitations': _flatten_citations(citation_manifest)})
        content_changed = state != before['state'] or _section_content(section) != _section_content(before)
        explicitly_reviewed = reviewed_section_ids is not None and section['id'] in reviewed_section_ids
        if section['type'] == 'ram':
            require(section.get('inherentRisk') in tuple(RISK) or state in {'not_assessed', 'not_applicable', 'evidence_missing'}, 422, 'DOMAIN_VALIDATION', 'Choose a valid inherent risk.')
            require(section.get('riskManagement') in tuple(QRM) or state in {'not_assessed', 'not_applicable', 'evidence_missing'}, 422, 'DOMAIN_VALIDATION', 'Choose a valid quality of risk management.')
            require(section.get('netRisk') in tuple(RISK) or state in {'not_assessed', 'not_applicable', 'evidence_missing'}, 422, 'DOMAIN_VALIDATION', 'Net risk is an explicit officer judgment.')
            if 'judgmentReason' in section:
                section['judgmentReason'] = _text(section['judgmentReason'], 'Judgment reason', required=False, limit=4000) or None
                if section['judgmentReason'] is None or ram_engine.Engine(ram_engine.load()[0]).cell_net(section.get('inherentRisk'), section.get('riskManagement')) == section.get('netRisk'):
                    section.pop('judgmentReason')
            if content_changed or explicitly_reviewed:
                calculated = ram_engine.judgment_required(before, section)
                require(calculated is None, 422, 'JUDGMENT_REASON_REQUIRED', 'The calculated net risk is ' + ram_engine.label('netRisk', calculated) + '. Record why your net-risk judgment differs, or select the calculated rating.')
        else:
            valid = section.get('rating') in tuple(section_rating_choices(section)) or (section.get('rating') is None and state in {'not_assessed', 'evidence_missing', 'not_applicable', 'carried_forward_pending'})
            # Preserve untouched old values for deliberate individual review;
            # unrelated saves never convert them to a default reassuring rating.
            require(valid or not (content_changed or explicitly_reviewed), 422, 'DOMAIN_VALIDATION', 'Choose a valid rating on this section’s own support or overlay scale.')
        if state == 'carried_forward_reviewed' and (content_changed or explicitly_reviewed):
            carry_reason = _carry_reason(store, assessment, section, before=before, allow_reviewed=True, allow_unassessed=True)
            require(carry_reason is None, 422, 'INVALID_CARRY_FORWARD', carry_reason or 'Carry-forward requires an unchanged approved judgment.')
        if content_changed or explicitly_reviewed:
            _carry_metadata(section, approved_version)
        if state in {'updated', 'carried_forward_reviewed', 'not_applicable', 'evidence_missing'} and (content_changed or explicitly_reviewed):
            section['reviewedBy'] = actor['id']
            section['reviewedAt'] = utc_now()
        if state in {'not_assessed', 'carried_forward_pending'} and (content_changed or explicitly_reviewed):
            section.pop('reviewedBy', None)
            section.pop('reviewedAt', None)
        result.append(section)
    return result


def _successor(store, assessment, version, actor):
    sections = copy.deepcopy(version['sections'])
    approved_version = store.get('AssessmentVersion', assessment.get('approvedVersionId')) if assessment.get('approvedVersionId') else None
    for section in sections:
        section['state'] = 'not_assessed'
        section.pop('reviewedBy', None)
        section.pop('reviewedAt', None)
        _carry_metadata(section, approved_version)
        if _carry_reason(store, assessment, section, allow_unassessed=True) is None:
            section['state'] = 'carried_forward_pending'
    draft = store.create('AssessmentDraft', uid('DRF'), assessment['institutionId'], {'assessmentId': assessment['id'], 'concernId': assessment['concernId'], 'period': assessment['period'], 'baselineVersionId': version['id'], 'sections': sections, 'status': 'editable', 'createdBy': actor['id'], 'createdAt': utc_now()})
    return draft


def _submission_contract(store, assessment, draft):
    """Freeze the local demo template/mapping and product-specific review route.

    These are engineering demonstration contracts, not an approved BSP method
    or a statement that the same authority route applies to every product.
    Existing immutable assessment versions remain exactly as originally stored.
    """
    iid = assessment['institutionId']
    baseline = store.get('AssessmentVersion', draft.get('baselineVersionId'))
    previous_contract = (baseline.get('methodology', {}) if baseline and baseline['institutionId'] == iid
                         and baseline.get('assessmentId') == assessment['id'] else {})
    decisions = [d for d in store.list('AssistantDecision', iid) if d.get('decision') == 'accepted'
                 and d.get('assessmentId') == assessment['id'] and d.get('appliedDraftId') == draft['id']]
    # Returned/resubmitted successors retain the exact preparation lineage and
    # definitions already frozen in their declared baseline, even when nobody
    # invokes the assistant again. This is history, not proof of final wording.
    manifest_ids = sorted(set(previous_contract.get('assistantManifestIds', [])) |
                          {d['manifestId'] for d in decisions if d.get('manifestId')})
    definitions = {d['id']: copy.deepcopy(d) for d in previous_contract.get('indicatorDefinitions', [])}
    for manifest_id in manifest_ids:
        manifest = store.get('AssistantManifest', manifest_id)
        if manifest and manifest['institutionId'] == iid:
            for definition in manifest.get('methodology', {}).get('definitions', []):
                definitions[definition['id']] = copy.deepcopy(definition)
    for section in draft['sections']:
        for ref in section.get('observationIds', []):
            observation = store.get('Observation', ref)
            definition = store.get('IndicatorDefinition', observation.get('definitionId')) if observation and observation['institutionId'] == iid else None
            if definition:
                definitions[definition['id']] = {key: copy.deepcopy(definition.get(key)) for key in ('id', 'code', 'unit', 'version', 'status', 'businessValidation')}
    methodology = {'templateVersion': 'synthetic-ram/v1', 'mappingVersion': 'stable-section-identifiers/v1',
                   'status': 'Synthetic demonstration; BSP methodology validation required.',
                   'sectionMappings': [{key: copy.deepcopy(section.get(key)) for key in ('id', 'type', 'activityId', 'riskType', 'targetId')}
                                       for section in draft['sections']],
                   'indicatorDefinitions': [definitions[key] for key in sorted(definitions)],
                   'assistantManifestIds': manifest_ids, 'ramMethodology': ram_engine.contract()}
    authority_route = {'id': 'local-demo-independent-assessment-review/v1', 'product': 'assessment',
                       'preparationRole': 'officer', 'reviewRole': 'reviewer', 'independentReviewerRequired': True,
                       'status': 'Illustrative local demo route; BSP product-specific authority confirmation required.'}
    return {'methodology': methodology, 'authorityRoute': authority_route}


def handle(store, actor, command, resource_id, institution_id, payload):
    if command.startswith('assessment.'):
        return _assessment(store, actor, command, resource_id, institution_id, payload)
    if command.startswith('finding.'):
        return _finding(store, actor, command, resource_id, institution_id, payload)
    if command.startswith('action.'):
        return _action(store, actor, command, resource_id, institution_id, payload)
    if command.startswith('concern.'):
        return _concern(store, actor, command, resource_id, institution_id, payload)
    if command.startswith('handback.'):
        return _handback(store, actor, command, resource_id, institution_id, payload)
    return None


def _assessment(store, actor, command, resource_id, iid, payload):
    assessment = _get(store, 'Assessment', resource_id, iid)
    if command == 'assessment.save':
        _role(actor, 'officer')
        _fields(payload, {'sections', 'sectionIds'})
        require(assessment.get('currentDraftId') and not assessment.get('activeReviewId'), 409, 'INVALID_TRANSITION', 'No editable draft while an exact submission is in review.')
        draft = _get(store, 'AssessmentDraft', assessment['currentDraftId'], iid)
        require(draft['status'] == 'editable', 409, 'INVALID_TRANSITION', 'This draft is frozen.')
        sections = _validate_sections(store, draft, payload.get('sections'), actor, iid, reviewed_section_ids=payload.get('sectionIds'))
        _save(store, 'AssessmentDraft', draft, {'sections': sections, 'updatedBy': actor['id'], 'updatedAt': utc_now()})
        assessment = _save(store, 'Assessment', assessment, {})
        return _event(store, actor, command, 'Assessment', assessment)
    if command == 'assessment.reviewCarried':
        _role(actor, 'officer')
        _fields(payload, {'sectionIds', 'baselineVersionId'})
        require(assessment.get('currentDraftId') and not assessment.get('activeReviewId'), 409, 'INVALID_TRANSITION', 'An editable assessment draft is required.')
        require(payload.get('baselineVersionId') == assessment.get('approvedVersionId'), 409, 'EXACT_VERSION_MISMATCH', 'The approved baseline changed. Review the current baseline before carrying sections.')
        chosen = payload.get('sectionIds')
        require(isinstance(chosen, list) and chosen and len(chosen) <= 250 and all(isinstance(value, str) for value in chosen) and len(set(chosen)) == len(chosen), 422, 'DOMAIN_VALIDATION', 'Choose the carried sections you have reviewed.')
        preview = carry_forward_preview(store, assessment)
        allowed = {item['sectionId'] for item in preview['eligible']}
        require(set(chosen) <= allowed, 422, 'INVALID_CARRY_FORWARD', 'Selected sections include missing, changed or unassessed work that cannot be carried from the approved assessment.')
        draft = _get(store, 'AssessmentDraft', assessment['currentDraftId'], iid)
        sections = copy.deepcopy(draft['sections'])
        for section in sections:
            if section['id'] in chosen:
                section['state'] = 'carried_forward_reviewed'
        validated = _validate_sections(store, draft, sections, actor, iid, reviewed_section_ids=chosen)
        _save(store, 'AssessmentDraft', draft, {'sections': validated, 'updatedBy': actor['id'], 'updatedAt': utc_now()})
        assessment = _save(store, 'Assessment', assessment, {})
        return _event(store, actor, command, 'Assessment', assessment, details={'approvedBaselineVersionId': payload['baselineVersionId'], 'sectionIds': chosen})
    if command == 'assessment.submit':
        _role(actor, 'officer')
        _fields(payload, set())
        require(assessment.get('currentDraftId') and not assessment.get('activeReviewId'), 409, 'INVALID_TRANSITION', 'An editable draft is required and no other review may be open.')
        draft = _get(store, 'AssessmentDraft', assessment['currentDraftId'], iid)
        require(draft['status'] == 'editable', 409, 'INVALID_TRANSITION', 'The draft is already frozen.')
        require(draft['sections'] and all(s['state'] not in {'not_assessed', 'carried_forward_pending'} and s.get('reviewedBy') for s in draft['sections']), 422, 'SECTIONS_NOT_REVIEWED', 'Explicitly review every section before submission.')
        require(all(s.get('rating') in tuple(section_rating_choices(s)) or (s.get('rating') is None and s['state'] in {'evidence_missing', 'not_applicable'}) for s in draft['sections'] if s['type'] in {'support', 'overlay'}), 422, 'DOMAIN_VALIDATION', 'Review support and overlay ratings on their own scales before submission.')
        refs = sorted({ref for s in draft['sections'] for ref in s.get('evidenceVersionIds', [])})
        # Large working papers can cite the same passage in many cells. Bound
        # unique passages, not repeated occurrences, while retaining every
        # section's own exact citation list in the frozen sections.
        citations = [citation for section in draft['sections'] for citation in section.get('evidenceCitations', _flatten_citations(_evidence(store, section.get('evidenceVersionIds', []), iid)))]
        citations = list({digest(citation): citation for citation in citations}.values())
        content = {'assessmentId': assessment['id'], 'concernId': assessment['concernId'], 'period': assessment['period'], 'sections': copy.deepcopy(draft['sections']), 'baselineVersionId': draft['baselineVersionId'], 'evidenceManifest': _evidence(store, refs, iid, citations=citations)}
        content.update(_submission_contract(store, assessment, draft))
        # Freeze the calculation with the exact methodology, so the reviewer
        # approves the ratings, the judgments and the rules that produced them.
        content['ramCalculation'] = ram_engine.calculate(content['sections'])
        version = store.create('AssessmentVersion', uid('ASV'), iid, {**content, 'contentHash': digest(content), 'submittedBy': actor['id'], 'submittedAt': utc_now()}, immutable=True)
        review = store.create('Review', uid('REV'), iid, {'assessmentId': assessment['id'], 'versionId': version['id'], 'contentHash': version['contentHash'], 'baselineVersionId': draft['baselineVersionId'], 'status': 'open', 'submittedBy': actor['id'], 'submittedAt': utc_now(), 'reason': None,
                              'methodologyHash': digest(content['methodology']), 'authorityRouteHash': digest(content['authorityRoute'])})
        _save(store, 'AssessmentDraft', draft, {'status': 'submitted', 'submittedVersionId': version['id']})
        assessment = _save(store, 'Assessment', assessment, {'currentDraftId': None, 'activeReviewId': review['id'], 'lastSubmittedVersionId': version['id']})
        return _event(store, actor, command, 'Assessment', assessment, details={'versionId': version['id'], 'reviewId': review['id'], 'contentHash': version['contentHash']})
    if command in {'assessment.review', 'assessment.withdraw'}:
        _fields(payload, {'decision', 'versionId', 'reason'} if command.endswith('review') else {'reason'})
        require(assessment.get('activeReviewId') and not assessment.get('currentDraftId'), 409, 'INVALID_TRANSITION', 'No open exact-version review exists.')
        review = _get(store, 'Review', assessment['activeReviewId'], iid)
        require(review['status'] == 'open', 409, 'INVALID_TRANSITION', 'This review has already ended.')
        reason = _text(payload.get('reason'), 'Decision reason')
        version = _get(store, 'AssessmentVersion', review['versionId'], iid)
        if command.endswith('review'):
            _role(actor, 'reviewer')
            require(actor['id'] != review['submittedBy'], 403, 'SEPARATION_OF_DUTIES', 'A different reviewer must decide the submission.')
            decision = payload.get('decision')
            require(decision in {'approved', 'returned'}, 422, 'DOMAIN_VALIDATION', 'Choose approve or return.')
            require(payload.get('versionId') == review['versionId'] and review['contentHash'] == version['contentHash'], 409, 'EXACT_VERSION_MISMATCH', 'Review must name the exact submitted immutable version.')
        else:
            _role(actor, 'officer')
            require(actor['id'] == review['submittedBy'], 403, 'FORBIDDEN', 'Only the submitting officer may withdraw this submission.')
            decision = 'withdrawn'
        reviewed_contract = {'reviewedMethodologyHash': digest(version['methodology']) if version.get('methodology') else None,
                             'reviewedAuthorityRouteHash': digest(version['authorityRoute']) if version.get('authorityRoute') else None}
        _save(store, 'Review', review, {'status': decision, 'decidedBy': actor['id'], 'decidedAt': utc_now(), 'reason': reason, **reviewed_contract})
        patch = {'activeReviewId': None}
        if decision == 'approved':
            # Pin the pre-existing RAM before changing the approved assessment.
            # Old databases have no separate RAM pointer; preserve their actual
            # baseline without inventing retrospective application decisions.
            from .ram_application import applied_version_id
            patch['appliedRAMVersionId'] = applied_version_id(assessment)
            patch['approvedVersionId'] = version['id']
            patch['approvedBy'] = actor['id']
            patch['approvedAt'] = utc_now()
        else:
            successor = _successor(store, assessment, version, actor)
            patch['currentDraftId'] = successor['id']
        assessment = _save(store, 'Assessment', assessment, patch)
        return _event(store, actor, command, 'Assessment', assessment, reason, {'decision': decision, 'versionId': version['id'], 'reviewId': review['id'], 'contentHash': version['contentHash'], **reviewed_contract})
    if command == 'assessment.applyRAM':
        _role(actor, 'reviewer')
        _fields(payload, {'versionId', 'contentHash', 'reason'})
        reason = _text(payload.get('reason'), 'RAM application reason')
        from .ram_application import apply
        receipt = apply(store, actor, assessment, {**payload, 'reason': reason})
        assessment = _save(store, 'Assessment', assessment, {
            'appliedRAMVersionId': receipt['newVersionId'], 'lastRAMApplicationId': receipt['id']})
        return _event(store, actor, command, 'Assessment', assessment, reason, {
            'applicationId': receipt['id'], 'oldVersionId': receipt['oldVersionId'],
            'newVersionId': receipt['newVersionId'], 'contentHash': receipt['newContentHash']})
    if command == 'assessment.start':
        _role(actor, 'officer')
        _fields(payload, set())
        require(not assessment.get('activeReviewId') and not assessment.get('currentDraftId'), 409, 'INVALID_TRANSITION', 'Finish the existing draft or review first.')
        baseline = _get(store, 'AssessmentVersion', assessment['approvedVersionId'], iid)
        draft = _successor(store, assessment, baseline, actor)
        assessment = _save(store, 'Assessment', assessment, {'currentDraftId': draft['id']})
        return _event(store, actor, command, 'Assessment', assessment)
    raise DomainError(422, 'UNKNOWN_COMMAND', 'Unknown assessment command.')


def _finding(store, actor, command, resource_id, iid, payload):
    finding = _get(store, 'Finding', resource_id, iid)
    if command == 'finding.save':
        _role(actor, 'officer')
        _fields(payload, {'title', 'wording', 'evidenceVersionIds'})
        content = {'findingId': finding['id'], 'title': _text(payload.get('title'), 'Finding title', limit=500), 'wording': _text(payload.get('wording'), 'Finding wording'), 'evidenceVersionIds': payload.get('evidenceVersionIds', [])}
        _evidence(store, content['evidenceVersionIds'], iid, True)
        version = store.create('FindingVersion', uid('FNV'), iid, {**content, 'contentHash': digest(content), 'createdBy': actor['id'], 'createdAt': utc_now()}, immutable=True)
        finding = _save(store, 'Finding', finding, {'currentVersionId': version['id']})
        return _event(store, actor, command, 'Finding', finding, details={'versionId': version['id'], 'contentHash': version['contentHash']})
    if command == 'finding.approve':
        _role(actor, 'reviewer')
        _fields(payload, {'versionId', 'reason'})
        reason = _text(payload.get('reason'), 'Approval reason')
        require(payload.get('versionId') == finding['currentVersionId'], 409, 'EXACT_VERSION_MISMATCH', 'Approve the current exact finding version.')
        version = _get(store, 'FindingVersion', payload['versionId'], iid)
        require(version['createdBy'] != actor['id'], 403, 'SEPARATION_OF_DUTIES', 'A different reviewer must approve the wording.')
        finding = _save(store, 'Finding', finding, {'approvedVersionId': version['id'], 'approval': {'versionId': version['id'], 'contentHash': version['contentHash'], 'actorId': actor['id'], 'reason': reason, 'recordedAt': utc_now()}})
        return _event(store, actor, command, 'Finding', finding, reason, finding['approval'])
    raise DomainError(422, 'UNKNOWN_COMMAND', 'Unknown finding command.')


def _concern(store, actor, command, resource_id, iid, payload):
    _role(actor, 'officer')
    concern = _get(store, 'Concern', resource_id, iid)
    if command == 'concern.update':
        _fields(payload, {'status', 'ownerId', 'rationale', 'nextReviewDate'})
        require(payload.get('status', concern['status']) in {'investigating', 'monitoring', 'dismissed', 'closed', 'reopened'}, 422, 'DOMAIN_VALIDATION', 'Invalid concern state.')
        reason = _text(payload.get('rationale'), 'Concern rationale')
        owner = payload.get('ownerId', concern['ownerId'])
        from .service import IDENTITIES
        require(owner in IDENTITIES and iid in IDENTITIES[owner]['institutions'],422,'DOMAIN_VALIDATION','Choose a configured owner with permission for this institution.')
        require(payload.get('status') != 'closed' or all(x.get('status') == 'closed' for x in store.list('Action', iid) if x.get('concernId') == resource_id), 409, 'OPEN_ACTIONS', 'Resolve linked actions before explicitly closing this concern.')
        patch = {'status': payload.get('status', concern['status']), 'ownerId': owner, 'rationale': reason, 'nextReviewDate': _date(payload.get('nextReviewDate', concern['nextReviewDate']))}
    elif command == 'concern.link':
        _fields(payload, {'signalIds', 'rationale'})
        signal_ids = payload.get('signalIds')
        require(isinstance(signal_ids, list) and signal_ids and all(isinstance(x, str) for x in signal_ids), 422, 'DOMAIN_VALIDATION', 'Select signals to link.')
        # Signals are immutable imported resources in the persistent service.
        for sig in signal_ids:
            _get(store, 'Signal', sig, iid)
        reason = _text(payload.get('rationale'), 'Link rationale')
        patch = {'signalIds': sorted(set(concern.get('signalIds', []) + signal_ids)), 'linkRationale': reason}
    else:
        raise DomainError(422, 'UNKNOWN_COMMAND', 'Unknown concern command.')
    concern = _save(store, 'Concern', concern, patch)
    return _event(store, actor, command, 'Concern', concern, reason)


def _validate_items(raw, commitments=False):
    require(isinstance(raw, list) and raw and len(raw) <= 100, 422, 'DOMAIN_VALIDATION', 'Provide one or more required items and commitments.')
    result = []
    seen = set()
    for item in raw:
        require(isinstance(item, dict), 422, 'DOMAIN_VALIDATION', 'Invalid item.')
        _fields(item, {'id', 'label', 'required', 'deadline'} if commitments else {'id', 'label'})
        item_id = _text(item.get('id'), 'Item ID', limit=100)
        require(re.fullmatch(r'[A-Za-z0-9_-]+', item_id) and item_id not in seen, 422, 'DOMAIN_VALIDATION', 'Item identifiers must be unique and simple.')
        seen.add(item_id)
        row = {'id': item_id, 'label': _text(item.get('label'), 'Item label', limit=2000)}
        if commitments:
            require(isinstance(item.get('required', True), bool), 422, 'DOMAIN_VALIDATION', 'Required must be a boolean.')
            row.update({'required': item.get('required', True), 'originalDeadline': _date(item.get('deadline')), 'effectiveDeadline': item['deadline'], 'deadline': item['deadline'], 'status': 'open', 'evidenceVersionIds': []})
        result.append(row)
    return result


def _terms_hash(action):
    return digest({'terms': action['terms'], 'findingVersionId': action['findingVersionId'], 'findingContentHash': action['findingContentHash'], 'deadline': action['deadline'], 'requiredItems': action['requiredItems'], 'commitments': [{k: c[k] for k in ('id', 'label', 'required', 'originalDeadline')} for c in action['commitments']]})


def response_item_assessments(response, assessments):
    """Latest explicit decision per received item, preserving partial reviews.

    Immutable records are supplied in storage order. A later partial assessment
    changes its named items only; it never erases another item's prior decision.
    """
    received_ids = {item['itemId'] for item in response.get('items', [])}
    decisions = {}
    for assessment in assessments:
        if (assessment.get('responseId') != response['id'] or
                assessment.get('actionId') != response.get('actionId') or
                assessment.get('institutionId') != response.get('institutionId')):
            continue
        for item in assessment.get('itemAssessments', []):
            if item['itemId'] in received_ids:
                decisions[item['itemId']] = {**item, 'assessmentId': assessment['id'], 'recordedAt': assessment.get('recordedAt'), 'recordedBy': assessment.get('recordedBy')}
    return decisions


def received_accepted(store, action):
    """Current item-level receipt and acceptance derived from immutable records."""
    received, accepted = set(), set()
    response_ids = set(action.get('responseIds', []))
    assessments = store.list('ResponseAssessment', action['institutionId'])
    for response in store.list('Response', action['institutionId']):
        if response['id'] in response_ids and response.get('actionId') == action['id']:
            received.update(x['itemId'] for x in response['items'])
            decisions = response_item_assessments(response, assessments)
            accepted.update(item_id for item_id, decision in decisions.items() if decision['accepted'])
    required = {x['id'] for x in action['requiredItems']}
    return {'received': len(received & required), 'accepted': len(accepted & required), 'required': len(required), 'receivedItemIds': sorted(received & required), 'acceptedItemIds': sorted(accepted & required)}


def _record_outcome(store, actor, action, outcome, reason, closure_id=None, next_review=None):
    """Update the continuing record when follow-up ends or restarts.

    The concern keeps its status: whether it is resolved stays the officer's
    separate judgment. Closure sets the concern's next review date; both closure
    and reopening append to the concern's record and the institution tickler.
    """
    iid = action['institutionId']
    concern = _get(store, 'Concern', action['concernId'], iid)
    from .service import business_date
    today = business_date()
    entry = {'outcome': outcome, 'actionId': action['id'], 'closureDecisionId': closure_id, 'actorId': actor['id'], 'reason': reason, 'recordedAt': utc_now(),
             'previousNextReviewDate': concern.get('nextReviewDate'), 'nextReviewDate': next_review or concern.get('nextReviewDate')}
    text = ('Action closed: ' if outcome == 'closed' else 'Action reopened: ') + action['terms'] + ' — ' + reason + (f' Next concern review {next_review}.' if next_review else '')
    tickler = store.create('TicklerEntry', uid('TIC'), iid, {'entryDate': today, 'entry_date': today, 'category': 'regulatory_interaction', 'text': text, 'authorId': actor['id'], 'author_user_id': actor['id'], 'sourceRef': action['id'], 'source_ref': action['id'], 'closureDecisionId': closure_id, 'recordedAt': utc_now()}, immutable=True)
    entry['ticklerId'] = tickler['id']
    concern = _save(store, 'Concern', concern, {'nextReviewDate': entry['nextReviewDate'], 'outcomeRecord': concern.get('outcomeRecord', []) + [entry]})
    _event(store, actor, 'concern.outcomeRecorded', 'Concern', concern, reason, {k: entry[k] for k in ('outcome', 'actionId', 'closureDecisionId', 'ticklerId', 'previousNextReviewDate', 'nextReviewDate')})
    return {'concernId': concern['id'], 'ticklerId': tickler['id']}


def _action(store, actor, command, resource_id, iid, payload):
    if command == 'action.propose':
        _role(actor, 'officer')
        _fields(payload, {'concernId', 'findingVersionId', 'terms', 'deadline', 'requiredItems', 'commitments', 'assistantDecisionId'})
        require(not store.get('Action', resource_id), 409, 'INVALID_TRANSITION', 'This action already exists.')
        concern = _get(store, 'Concern', payload.get('concernId'), iid)
        require(concern['status'] not in {'closed', 'dismissed'}, 409, 'INVALID_TRANSITION', 'Reopen the concern before proposing another action.')
        version = _get(store, 'FindingVersion', payload.get('findingVersionId'), iid)
        finding = _get(store, 'Finding', version['findingId'], iid)
        require(finding['concernId'] == concern['id'] and finding['approvedVersionId'] == version['id'], 422, 'FINDING_NOT_APPROVED', 'Use an exact approved finding linked to this concern.')
        data = {'concernId': concern['id'], 'findingVersionId': version['id'], 'findingContentHash': version['contentHash'], 'terms': _text(payload.get('terms'), 'Action terms'), 'deadline': _date(payload.get('deadline')), 'requiredItems': _validate_items(payload.get('requiredItems')), 'commitments': _validate_items(payload.get('commitments'), True), 'status': 'proposed', 'proposedBy': actor['id'], 'proposedAt': utc_now(), 'responseIds': [], 'extensions': [], 'closureDecisionIds': []}
        data['ownerId']=actor['id']
        if payload.get('assistantDecisionId'):
            from .action_assistant import action_provenance
            data['preparation'] = action_provenance(store, actor, payload['assistantDecisionId'], iid, concern['id'], version['id'], data['terms'])
        for commitment in data['commitments']:
            commitment['ownerId']=actor['id']
        data['termsHash'] = _terms_hash(data)
        action = store.create('Action', resource_id, iid, data)
        return _event(store, actor, command, 'Action', action)
    action = _get(store, 'Action', resource_id, iid)
    reason = None
    details = None
    if command == 'action.authorize':
        _role(actor, 'reviewer')
        _fields(payload, {'termsHash', 'reason'})
        require(action['status'] == 'proposed', 409, 'INVALID_TRANSITION', 'Only a proposed action can be authorized.')
        require(action['proposedBy'] != actor['id'], 403, 'SEPARATION_OF_DUTIES', 'A different reviewer must authorize the action.')
        require(payload.get('termsHash') == action['termsHash'] == _terms_hash(action), 409, 'EXACT_VERSION_MISMATCH', 'Authorization must bind the exact proposed terms.')
        reason = _text(payload.get('reason'), 'Authorization reason')
        patch = {'status': 'authorized', 'authorization': {'actorId': actor['id'], 'reason': reason, 'termsHash': action['termsHash'], 'recordedAt': utc_now()}}
    elif command == 'action.issue':
        _role(actor, 'officer')
        _fields(payload, {'mode', 'dispatchReference', 'reason'})
        require(action['status'] == 'authorized', 409, 'INVALID_TRANSITION', 'Authorize exact terms before recording issuance.')
        require(payload.get('mode') in {'simulated', 'recorded'}, 422, 'DOMAIN_VALIDATION', 'Choose explicitly simulated issuance or recorded external dispatch.')
        require(action['authorization']['termsHash'] == _terms_hash(action), 409, 'EXACT_VERSION_MISMATCH', 'Authorized terms have changed.')
        reason = _text(payload.get('reason'), 'Issuance reason')
        patch = {'status': 'awaiting_response', 'issuedAt': utc_now(), 'issuance': {'mode': payload['mode'], 'dispatchReference': _text(payload.get('dispatchReference'), 'Dispatch reference', limit=500), 'recordedBy': actor['id'], 'recordedAt': utc_now(), 'termsHash': action['termsHash']}}
    elif command == 'action.respond':
        _role(actor, 'officer')
        _fields(payload, {'items', 'commitmentClaims', 'reason'})
        require(action['status'] in ACTION_ACTIVE and action.get('issuance'), 409, 'INVALID_TRANSITION', 'Response obligations start only after recorded or simulated issuance.')
        raw = payload.get('items')
        require(isinstance(raw, list) and 0 < len(raw) <= 100, 422, 'DOMAIN_VALIDATION', 'Record at least one received item.')
        required_ids = {x['id'] for x in action['requiredItems']}
        seen = set()
        items = []
        for item in raw:
            require(isinstance(item, dict), 422, 'DOMAIN_VALIDATION', 'Invalid response item.')
            _fields(item, {'itemId', 'content', 'evidenceVersionIds'})
            require(item.get('itemId') in required_ids and item['itemId'] not in seen, 422, 'DOMAIN_VALIDATION', 'Use unique requested item identifiers.')
            seen.add(item['itemId'])
            refs = item.get('evidenceVersionIds', [])
            _evidence(store, refs, iid, True)
            items.append({'itemId': item['itemId'], 'content': _text(item.get('content'), 'Received response'), 'evidenceVersionIds': refs})
        claims = payload.get('commitmentClaims', [])
        require(isinstance(claims, list) and all(isinstance(c, str) for c in claims) and set(claims) <= {x['id'] for x in action['commitments']}, 422, 'DOMAIN_VALIDATION', 'Invalid commitment completion claim.')
        reason = _text(payload.get('reason'), 'Receipt note')
        response = store.create('Response', uid('RSP'), iid, {'actionId': action['id'], 'items': items, 'commitmentClaims': claims, 'recordedBy': actor['id'], 'recordedAt': utc_now(), 'reason': reason}, immutable=True)
        commitments = copy.deepcopy(action['commitments'])
        for commitment in commitments:
            if commitment['id'] in claims and commitment['status'] != 'verified_complete':
                commitment['status'] = 'institution_reported_complete'
        patch = {'status': 'under_follow_up' if action['status'] != 'escalated' else 'escalated', 'responseIds': action['responseIds'] + [response['id']], 'commitments': commitments}
        details = {'responseId': response['id']}
    elif command == 'action.assessResponse':
        _role(actor, 'reviewer')
        _fields(payload, {'responseId', 'itemAssessments', 'reason'})
        require(action['status'] in ACTION_ACTIVE, 409, 'INVALID_TRANSITION', 'The action must be in follow-up.')
        response = _get(store, 'Response', payload.get('responseId'), iid)
        require(response['id'] in action['responseIds'] and response['actionId'] == action['id'], 422, 'CONTEXT_MISMATCH', 'This response belongs to another action.')
        raw = payload.get('itemAssessments')
        require(isinstance(raw, list) and raw and len(raw) <= 100, 422, 'DOMAIN_VALIDATION', 'Assess received items explicitly.')
        response_ids = {x['itemId'] for x in response['items']}
        seen, items = set(), []
        for item in raw:
            require(isinstance(item, dict), 422, 'DOMAIN_VALIDATION', 'Invalid response assessment.')
            _fields(item, {'itemId', 'accepted', 'reason'})
            require(item.get('itemId') in response_ids and item['itemId'] not in seen and isinstance(item.get('accepted'), bool), 422, 'DOMAIN_VALIDATION', 'Assess each received item at most once.')
            seen.add(item['itemId'])
            items.append({'itemId': item['itemId'], 'accepted': item['accepted'], 'reason': _text(item.get('reason'), 'Item adequacy rationale')})
        reason = _text(payload.get('reason'), 'Response adequacy rationale')
        assessment = store.create('ResponseAssessment', uid('RSA'), iid, {'actionId': action['id'], 'responseId': response['id'], 'itemAssessments': items, 'recordedBy': actor['id'], 'recordedAt': utc_now(), 'reason': reason}, immutable=True)
        commitments = copy.deepcopy(action['commitments'])
        for c in commitments:
            if c['status'] == 'institution_reported_complete':
                c['status'] = 'under_verification'
        patch = {'commitments': commitments}
        details = {'responseAssessmentId': assessment['id'], 'responseId': response['id']}
    elif command == 'action.verify':
        _role(actor, 'reviewer')
        _fields(payload, {'commitmentId', 'evidenceVersionIds', 'reason'})
        require(action['status'] in ACTION_ACTIVE and action.get('issuance'), 409, 'INVALID_TRANSITION', 'Only issued follow-up obligations can be verified.')
        commitments = copy.deepcopy(action['commitments'])
        commitment = next((c for c in commitments if c['id'] == payload.get('commitmentId')), None)
        require(commitment is not None, 422, 'DOMAIN_VALIDATION', 'Unknown commitment.')
        require(commitment['status'] in {'under_verification', 'institution_reported_complete'}, 409, 'INVALID_TRANSITION', 'Record a completion claim and assess its response before verification.')
        claim_responses = {r['id']: r for r in store.list('Response', iid) if r.get('actionId') == action['id'] and commitment['id'] in r.get('commitmentClaims', [])}
        assessments = store.list('ResponseAssessment', iid)
        adequate_claim = False
        for response in claim_responses.values():
            required_items = {i['itemId'] for i in response['items']}
            decisions = response_item_assessments(response, assessments)
            accepted_items = {item_id for item_id, decision in decisions.items() if decision['accepted']}
            adequate_claim = adequate_claim or required_items <= accepted_items
        require(adequate_claim, 409, 'RESPONSE_NOT_ASSESSED', 'Explicitly accept the received items in this completion claim before verifying it.')
        refs = payload.get('evidenceVersionIds', [])
        _evidence(store, refs, iid, True)
        reason = _text(payload.get('reason'), 'Verification rationale')
        commitment.update({'status': 'verified_complete', 'evidenceVersionIds': refs, 'verifiedBy': actor['id'], 'verifiedAt': utc_now(), 'verificationReason': reason})
        patch = {'commitments': commitments}
        details = {'commitmentId': commitment['id'], 'evidenceVersionIds': refs}
    elif command == 'action.extend':
        _role(actor, 'reviewer')
        _fields(payload, {'commitmentId', 'deadline', 'reason'})
        require(action['status'] in ACTION_ACTIVE and action.get('issuance'), 409, 'INVALID_TRANSITION', 'Only issued follow-up obligations can be extended.')
        commitments = copy.deepcopy(action['commitments'])
        commitment = next((c for c in commitments if c['id'] == payload.get('commitmentId')), None)
        require(commitment is not None and commitment['status'] != 'verified_complete', 409, 'INVALID_TRANSITION', 'Choose an unverified commitment.')
        deadline = _date(payload.get('deadline'))
        require(deadline > commitment['effectiveDeadline'], 422, 'DOMAIN_VALIDATION', 'An extension must be later than the effective deadline.')
        reason = _text(payload.get('reason'), 'Approved extension reason')
        extension = {'id': uid('EXT'), 'commitmentId': commitment['id'], 'previousDeadline': commitment['effectiveDeadline'], 'deadline': deadline, 'approvedBy': actor['id'], 'reason': reason, 'recordedAt': utc_now()}
        commitment['effectiveDeadline'] = deadline
        patch = {'commitments': commitments, 'extensions': action['extensions'] + [extension]}
        details = extension
    elif command == 'action.escalate':
        _role(actor, 'reviewer')
        _fields(payload, {'escalationReviewId', 'reason'})
        require(action['status'] in ACTION_ACTIVE and action.get('issuance'), 409, 'INVALID_TRANSITION', 'Only issued follow-up actions can be escalated.')
        review = _get(store, 'EscalationReview', payload.get('escalationReviewId'), iid)
        require(review.get('actionId') == action['id'] and review.get('status') == 'open', 409, 'INVALID_TRANSITION', 'Choose an open escalation review for this action.')
        commitment = next((c for c in action['commitments'] if c['id'] == review.get('commitmentId')), None)
        require(commitment and commitment['status'] != 'verified_complete' and commitment['effectiveDeadline'] == review.get('deadline'), 409, 'ESCALATION_NO_LONGER_CURRENT', 'The obligation changed after evaluation; review its current deadline and verification status.')
        reason = _text(payload.get('reason'), 'Authorized escalation rationale')
        _save(store, 'EscalationReview', review, {'status': 'escalated', 'decidedBy': actor['id'], 'decidedAt': utc_now(), 'reason': reason})
        store.audit(actor, 'escalation.reviewed', 'EscalationReview', review['id'], iid, reason=reason, details={'actionId': action['id']})
        patch = {'status': 'escalated', 'escalatedBy': actor['id'], 'escalatedAt': utc_now(), 'escalationReason': reason}
        details = {'escalationReviewId': review['id'], 'commitmentId': commitment['id']}
    elif command == 'action.close':
        _role(actor, 'reviewer')
        _fields(payload, {'reason', 'nextReviewDate'})
        require(action['status'] in ACTION_ACTIVE and action.get('issuance'), 409, 'INVALID_TRANSITION', 'Only an issued action in follow-up can be closed.')
        required = [c for c in action['commitments'] if c['required']]
        require(required and all(c['status'] == 'verified_complete' for c in required), 409, 'UNVERIFIED_COMMITMENTS', 'Every required commitment needs evidence-backed verification.')
        coverage = received_accepted(store, action)
        require(coverage['accepted'] == coverage['required'], 409, 'INCOMPLETE_RESPONSE', 'Every required response item must be explicitly accepted.')
        reason = _text(payload.get('reason'), 'Authorized closure rationale')
        from .service import business_date
        require(payload.get('nextReviewDate') not in (None, ''), 422, 'DOMAIN_VALIDATION', 'Set the concern’s next review date to authorize closure.')
        next_review = _date(payload.get('nextReviewDate'))
        require(next_review >= business_date(), 422, 'DOMAIN_VALIDATION', 'Set the concern’s next review on or after today’s business date.')
        decision = store.create('ClosureDecision', uid('CLO'), iid, {'actionId': action['id'], 'concernId': action['concernId'], 'authorizedBy': actor['id'], 'reason': reason, 'recordedAt': utc_now(), 'termsHash': action['termsHash'], 'commitmentManifest': copy.deepcopy(required), 'responseCoverage': coverage, 'nextReviewDate': next_review}, immutable=True)
        patch = {'status': 'closed', 'closedAt': utc_now(), 'closureDecisionIds': action['closureDecisionIds'] + [decision['id']]}
        details = {'closureDecisionId': decision['id'], **_record_outcome(store, actor, action, 'closed', reason, decision['id'], next_review)}
    elif command == 'action.reopen':
        _role(actor, 'reviewer')
        _fields(payload, {'reason'})
        require(action['status'] == 'closed', 409, 'INVALID_TRANSITION', 'Only a closed action can be reopened.')
        reason = _text(payload.get('reason'), 'Reopening rationale')
        commitments = copy.deepcopy(action['commitments'])
        for c in commitments:
            if c['required']:
                c['status'] = 'under_verification'
        patch = {'status': 'under_follow_up', 'commitments': commitments, 'reopenedBy': actor['id'], 'reopenedAt': utc_now(), 'reopenReason': reason}
        details = _record_outcome(store, actor, action, 'reopened', reason)
    else:
        raise DomainError(422, 'UNKNOWN_COMMAND', 'Unknown action command.')
    patch['responseCoverage'] = received_accepted(store, {**action, **patch})
    action = _save(store, 'Action', action, patch)
    return _event(store, actor, command, 'Action', action, reason, details)


def _handback(store, actor, command, resource_id, iid, payload):
    """Optional ownership-transfer package; never a prerequisite for offsite work."""
    if command == 'handback.propose':
        _role(actor, 'officer')
        _fields(payload, {'assessmentVersionId', 'openActionIds', 'receivingPartyId', 'recordsCustodian', 'reason'})
        require(not store.get('Handback', resource_id), 409, 'INVALID_TRANSITION', 'This handback already exists.')
        version = _get(store, 'AssessmentVersion', payload.get('assessmentVersionId'), iid)
        action_ids = payload.get('openActionIds', [])
        require(isinstance(action_ids, list) and all(isinstance(a, str) for a in action_ids), 422, 'DOMAIN_VALIDATION', 'Specify the open-work manifest.')
        actual_open = {a['id'] for a in store.list('Action', iid) if a['status'] != 'closed'}
        require(set(action_ids) == actual_open, 422, 'OPEN_WORK_MANIFEST_MISMATCH', 'The package must explicitly assign all open action records.')
        recipient = _text(payload.get('receivingPartyId'), 'Receiving party')
        from .service import IDENTITIES
        require(recipient in IDENTITIES and recipient != actor['id'] and iid in IDENTITIES[recipient]['institutions'],422,'DOMAIN_VALIDATION','Choose a separate receiving party authorized for this institution.')
        reason = _text(payload.get('reason'), 'Transfer reason')
        work_manifest = [{'actionId': a['id'], 'revision': a['revision'], 'contentHash': digest(_data(a)), 'newOwnerId': recipient, 'commitmentIds': [c['id'] for c in a.get('commitments', []) if c.get('status') != 'verified_complete']} for a in store.list('Action', iid) if a['id'] in actual_open]
        content = {'openWorkManifest': work_manifest, 'assessmentVersionId': version['id'], 'assessmentContentHash': version['contentHash'], 'openActionIds': sorted(action_ids), 'receivingPartyId': recipient, 'recordsCustodian': _text(payload.get('recordsCustodian'), 'Records custodian'), 'reason': reason}
        package = store.create('HandbackVersion', uid('HBV'), iid, {**content, 'contentHash': digest(content), 'createdBy': actor['id'], 'createdAt': utc_now()}, immutable=True)
        handback = store.create('Handback', resource_id, iid, {'versionId': package['id'], 'status': 'awaiting_acceptance', 'receivingPartyId': recipient, 'openActionIds': sorted(action_ids)})
        return _event(store, actor, command, 'Handback', handback, reason)
    handback = _get(store, 'Handback', resource_id, iid)
    if command == 'handback.accept':
        _fields(payload, {'versionId', 'contentHash', 'reason'})
        require(actor['id'] == handback['receivingPartyId'], 403, 'FORBIDDEN', 'Only the named receiving party may accept ownership.')
        require(handback['status'] == 'awaiting_acceptance', 409, 'INVALID_TRANSITION', 'This transfer has already ended.')
        version = _get(store, 'HandbackVersion', handback['versionId'], iid)
        require(payload.get('versionId') == version['id'] and payload.get('contentHash') == version['contentHash'], 409, 'EXACT_VERSION_MISMATCH', 'Accept the exact handback manifest.')
        actual_open = {a['id'] for a in store.list('Action', iid) if a['status'] != 'closed'}
        require(set(version['openActionIds']) == actual_open, 409, 'OPEN_WORK_CHANGED', 'Open work changed; prepare a new package before accepting.')
        for item in version['openWorkManifest']:
            current = _get(store, 'Action', item['actionId'], iid)
            require(current['revision'] == item['revision'] and digest(_data(current)) == item['contentHash'], 409, 'OPEN_WORK_CHANGED', 'An open-work record changed; prepare a new exact package before accepting.')
        reason = _text(payload.get('reason'), 'Acceptance reason')
        for action_id in version['openActionIds']:
            action = _get(store, 'Action', action_id, iid)
            commitments=[{**c,'ownerId':actor['id']} for c in action['commitments']]
            transferred = _save(store, 'Action', action, {'ownerId': actor['id'], 'commitments':commitments,'ownershipAcceptedAt': utc_now(), 'handbackVersionId': version['id']})
            _event(store, actor, 'ownership.transferred', 'Action', transferred, reason, {'handbackVersionId': version['id']})
        handback = _save(store, 'Handback', handback, {'status': 'accepted', 'acceptedBy': actor['id'], 'acceptedAt': utc_now(), 'reason': reason})
        return _event(store, actor, command, 'Handback', handback, reason, {'versionId': version['id'], 'contentHash': version['contentHash']})
    raise DomainError(422, 'UNKNOWN_COMMAND', 'Unknown handback command.')
