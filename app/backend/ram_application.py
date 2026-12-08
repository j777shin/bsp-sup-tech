"""Separate, exact-version application of a reviewed assessment to the local RAM.

Existing workspaces predate this boundary. Their approved pointer is a labeled
pre-existing RAM baseline, pinned before a subsequent approval changes it. No
historical approval/application record is fabricated or rewritten.
"""
import copy
from .core import require, digest, uid, utc_now


def applied_version_id(assessment):
    return assessment.get('appliedRAMVersionId', assessment.get('approvedVersionId'))


def section_changes(before, after):
    old = {s['id']: s for s in (before or {}).get('sections', [])}
    new = {s['id']: s for s in after.get('sections', [])}
    metadata = {'state', 'reviewedBy', 'reviewedAt', 'carryOrigin', 'baselineSectionId', 'adoptionProvenance'}
    def content(section):
        result = {k: v for k, v in (section or {}).items() if k not in metadata}
        # Reviewed carry-forward and updated are both assessed judgments.
        # Applicability and missing evidence change what the RAM says, even
        # when the officer preserves the rationale, ratings and source IDs.
        state = (section or {}).get('state')
        result['state'] = 'assessed' if state in {'updated', 'carried_forward_reviewed'} else state
        return result
    return [{'sectionId': ref, 'label': (new.get(ref) or old[ref]).get('label', ref),
             'before': copy.deepcopy(old.get(ref)), 'after': copy.deepcopy(new.get(ref))}
            for ref in sorted(set(old) | set(new)) if content(old.get(ref)) != content(new.get(ref))]


def _basis(store, assessment):
    iid = assessment['institutionId']
    version = store.get('AssessmentVersion', assessment.get('approvedVersionId'))
    require(version and version['institutionId'] == iid and version.get('assessmentId') == assessment['id']
            and version.get('period') == assessment.get('period'), 409, 'EXACT_VERSION_MISMATCH',
            'No exact approved assessment is available in this context.')
    review = next((r for r in store.list('Review', iid)
                   if r.get('assessmentId') == assessment['id'] and r.get('versionId') == version['id']
                   and r.get('contentHash') == version['contentHash'] and r.get('status') == 'approved'), None)
    require(review, 409, 'APPROVAL_REQUIRED', 'The exact version needs a recorded human approval before RAM application.')
    for item in version.get('evidenceManifest', []):
        source = store.get('EvidenceVersion', item['versionId'])
        from .evidence import assert_current_inputs
        assert_current_inputs(store, source)
        document = store.get('EvidenceDocument', item.get('documentId'))
        require(source and source['institutionId'] == iid and source.get('documentId') == item.get('documentId')
                and source.get('contentHash', source.get('hash')) == item['contentHash']
                and digest(source.get('content', '')) == item['contentHash'],
                409, 'SOURCE_VERSION_CHANGED', 'Approved evidence no longer matches its frozen manifest.')
        require(document and document['institutionId'] == iid and document.get('currentVersionId') == source['id'],
                409, 'SOURCE_VERSION_CHANGED',
                'An approved source has been corrected. Review the correction in a successor assessment before applying the RAM.')
    return version, review


def read(store, assessment):
    if not assessment:
        return None
    from .core import DomainError
    applied_id = applied_version_id(assessment)
    pending = assessment.get('approvedVersionId') != applied_id
    result = {'assessmentId': assessment['id'], 'approvedVersionId': assessment.get('approvedVersionId'),
              'appliedVersionId': applied_id, 'applicationId': assessment.get('lastRAMApplicationId'),
              'legacyBaseline': not assessment.get('lastRAMApplicationId'), 'pending': pending,
              'canApply': False, 'blockingReason': None, 'sectionChanges': []}
    if pending:
        try:
            version, _ = _basis(store, assessment)
            result['sectionChanges'] = section_changes(store.get('AssessmentVersion', applied_id), version)
            result['canApply'] = True
        except DomainError as error:
            result.update(blockingReason=error.message, blockingCode=error.code)
    return result


def apply(store, actor, assessment, payload):
    # Defense in depth: the service also classifies this as reviewer-only.
    require(actor['role'] == 'reviewer', 403, 'FORBIDDEN', 'RAM application requires the demonstration reviewer role.')
    require(payload.get('versionId') == assessment.get('approvedVersionId'), 409, 'EXACT_VERSION_MISMATCH',
            'Inspect and name the current approved assessment version before applying the RAM.')
    version, review = _basis(store, assessment)
    require(payload.get('contentHash') == version['contentHash'], 409, 'EXACT_VERSION_MISMATCH',
            'RAM application must bind the displayed approved content hash.')
    old_id = applied_version_id(assessment)
    require(old_id != version['id'], 409, 'INVALID_TRANSITION', 'This approved version is already applied to the RAM.')
    old = store.get('AssessmentVersion', old_id)
    require(not old or (old['institutionId'] == assessment['institutionId'] and old.get('assessmentId') == assessment['id']),
            409, 'EXACT_VERSION_MISMATCH', 'The current RAM baseline does not match this assessment.')
    receipt = store.create('RAMApplication', uid('RAMAPP'), assessment['institutionId'], {
        'assessmentId': assessment['id'], 'period': assessment['period'],
        'oldVersionId': old_id, 'oldContentHash': old.get('contentHash') if old else None,
        'newVersionId': version['id'], 'newContentHash': version['contentHash'],
        'approval': {k: copy.deepcopy(review.get(k)) for k in
                     ('id', 'versionId', 'contentHash', 'decidedBy', 'decidedAt', 'reason')},
        'evidenceManifest': copy.deepcopy(version.get('evidenceManifest', [])),
        'sectionChanges': section_changes(old, version), 'appliedBy': actor['id'], 'appliedAt': utc_now(),
        'reason': payload['reason'], 'mode': 'local_synthetic',
    }, immutable=True)
    return receipt
