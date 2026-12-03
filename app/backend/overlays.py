"""Explicit supervisory overlays, independently reviewed against an exact draft.

The original prototype's separate overlay action is retained without restoring
its memory writes or treating illustrative SAFr calculations as approved policy.
"""
import copy

from .core import require, digest, utc_now
from .workflow import _evidence, _flatten_citations, _text, section_rating_choices


def seed(store, fixture):
    # Historical source overlays are preserved by prototype_views. They do not
    # become new live approvals or modify an existing officer's working paper.
    return None


def read(store, actor, query, fixture, clock):
    permitted = set(actor['institutions'])
    institutions = {i['institution_id']: i['name'] for i in fixture['tables']['Institution']}
    rows = []
    for proposal in store.list('OverlayProposal'):
        if proposal['institutionId'] not in permitted:
            continue
        version = store.get('OverlayVersion', proposal['versionId'])
        assessment = store.get('Assessment', version['assessmentId'])
        rows.append({**proposal, 'version': version,
                     'institutionName': institutions.get(proposal['institutionId'], 'Institution'),
                     'assessmentTitle': assessment.get('title') or 'Supervisory assessment'})
    return {'proposals': rows, 'policy': 'Local demonstration: an officer proposes an overlay and an independent reviewer decides the exact version. BSP authority and scales remain unvalidated.'}


def handle(store, actor, command, resource_id, institution_id, payload):
    if command not in {'overlay.propose', 'overlay.review'}:
        return None
    require(institution_id in actor.get('institutions', []), 403, 'FORBIDDEN', 'This institution is outside your scope.')
    if command == 'overlay.propose':
        require(actor['role'] == 'officer', 403, 'FORBIDDEN', 'An officer must propose an overlay.')
        require(not set(payload) - {'assessmentId', 'sectionId', 'proposedRating', 'reason', 'evidenceVersionIds'}, 400, 'UNSUPPORTED_FIELD', 'Unsupported overlay field.')
        assessment = store.get('Assessment', payload.get('assessmentId'))
        require(assessment and assessment['institutionId'] == institution_id, 422, 'CONTEXT_MISMATCH', 'Choose an assessment in this institution.')
        draft = store.get('AssessmentDraft', assessment.get('currentDraftId'))
        require(draft and draft.get('status') == 'editable' and not assessment.get('activeReviewId'), 409, 'INVALID_TRANSITION', 'Overlays require an editable assessment draft.')
        target = next((s for s in draft['sections'] if s['id'] == payload.get('sectionId')), None)
        composite = payload.get('sectionId') == 'composite'
        require(target is not None or composite, 422, 'DOMAIN_VALIDATION', 'Choose a RAM, support or composite target.')
        rating = payload.get('proposedRating')
        choices = section_rating_choices({'type': 'overlay', 'targetId': 'composite'} if composite else target)
        require(isinstance(rating, str) and rating in choices, 422, 'DOMAIN_VALIDATION', 'Choose a valid proposed rating for this target.')
        reason = _text(payload.get('reason'), 'Overlay rationale')
        refs = payload.get('evidenceVersionIds', [])
        evidence = _evidence(store, refs, institution_id, required=True)
        content = {'assessmentId': assessment['id'], 'assessmentRevision': assessment['revision'],
                   'draftId': draft['id'], 'draftRevision': draft['revision'], 'period': assessment['period'],
                   'baselineVersionId': assessment.get('approvedVersionId'), 'sectionId': payload['sectionId'],
                   'sectionLabel': 'Composite supervisory judgment' if composite else target['label'],
                   'targetType': 'composite' if composite else target['type'],
                   'baselineRating': None if composite else target.get('netRisk') if target['type'] == 'ram' else target.get('rating'),
                   'targetSnapshot': copy.deepcopy(target), 'proposedRating': rating, 'reason': reason,
                   'evidenceVersionIds': refs, 'evidenceManifest': evidence,
                   'proposedBy': actor['id'], 'proposedAt': utc_now()}
        version = store.create('OverlayVersion', resource_id+'-v1', institution_id, {**content, 'contentHash': digest(content)}, immutable=True)
        result = store.create('OverlayProposal', resource_id, institution_id, {'assessmentId': assessment['id'], 'period': assessment['period'], 'versionId': version['id'], 'status': 'pending', 'proposedBy': actor['id']})
        store.audit(actor, command, 'OverlayProposal', resource_id, institution_id, reason=reason, details={'versionId': version['id'], 'contentHash': version['contentHash'], 'draftId': draft['id']})
        store.outbox('overlay.review_requested', resource_id, institution_id, {'proposalId': resource_id, 'versionId': version['id']})
        return result
    require(actor['role'] == 'reviewer', 403, 'FORBIDDEN', 'An independent reviewer must decide the overlay.')
    require(not set(payload) - {'decision', 'reason', 'proposalHash'}, 400, 'UNSUPPORTED_FIELD', 'Unsupported overlay decision field.')
    proposal = store.get('OverlayProposal', resource_id)
    require(proposal and proposal['institutionId'] == institution_id, 404, 'NOT_FOUND', 'Overlay proposal not found.')
    require(proposal['status'] == 'pending', 409, 'INVALID_TRANSITION', 'This overlay already has a decision.')
    version = store.get('OverlayVersion', proposal['versionId'])
    require(version['proposedBy'] != actor['id'], 403, 'SELF_APPROVAL', 'The proposer cannot approve their own overlay.')
    require(payload.get('proposalHash') == version['contentHash'], 409, 'EXACT_VERSION_MISMATCH', 'Review the displayed exact overlay version.')
    decision = payload.get('decision')
    require(decision in {'approved', 'returned'}, 422, 'DOMAIN_VALIDATION', 'Choose approve or return.')
    reason = _text(payload.get('reason'), 'Overlay decision rationale')
    if decision == 'approved':
        assessment = store.get('Assessment', version['assessmentId'])
        draft = store.get('AssessmentDraft', assessment.get('currentDraftId'))
        require(draft and not assessment.get('activeReviewId') and assessment['currentDraftId'] == version['draftId'] and assessment['revision'] == version['assessmentRevision'] and draft['revision'] == version['draftRevision'], 409, 'EXACT_VERSION_MISMATCH', 'The working paper changed after this proposal. Return it and prepare an overlay against the current draft.')
        sections = copy.deepcopy(draft['sections'])
        if version['targetType'] == 'composite':
            target = {'id': 'OVR-'+proposal['id'], 'type': 'overlay', 'label': 'Composite supervisory judgment', 'targetId': 'composite', 'rating': version['proposedRating'], 'rationale': version['reason'], 'evidenceVersionIds': version['evidenceVersionIds'], 'evidenceCitations': _flatten_citations(version['evidenceManifest'])}
            sections.append(target)
        else:
            target = next(s for s in sections if s['id'] == version['sectionId'])
            require(target == version['targetSnapshot'], 409, 'EXACT_VERSION_MISMATCH', 'The overlay target changed.')
            target['netRisk' if target['type'] == 'ram' else 'rating'] = version['proposedRating']
            target['evidenceVersionIds'] = list(dict.fromkeys(target.get('evidenceVersionIds', []) + version['evidenceVersionIds']))
            citations = target.get('evidenceCitations', []) + _flatten_citations(version['evidenceManifest'])
            target['evidenceCitations'] = list({digest(citation): citation for citation in citations}.values())
        target.update({'state': 'updated', 'reviewedBy': version['proposedBy'], 'reviewedAt': version['proposedAt'],
                       'overlayReason': version['reason'], 'overlayVersionId': version['id'], 'overlayApprovedBy': actor['id']})
        store.save('AssessmentDraft', draft['id'], {**draft, 'sections': sections, 'updatedAt': utc_now(), 'updatedBy': actor['id']})
        store.save('Assessment', assessment['id'], assessment)
    result = store.save('OverlayProposal', resource_id, {**proposal, 'status': decision, 'decidedBy': actor['id'], 'decidedAt': utc_now(), 'decisionReason': reason, 'decidedHash': version['contentHash']})
    store.audit(actor, command, 'OverlayProposal', resource_id, institution_id, reason=reason, details={'decision': decision, 'versionId': version['id'], 'contentHash': version['contentHash']})
    store.outbox('overlay.decided', resource_id, institution_id, {'proposalId': resource_id, 'decision': decision})
    return result
