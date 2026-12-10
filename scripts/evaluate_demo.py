"""Replay one complete synthetic case using the application command boundary.

No network or live provider is used. Storage is temporary unless the caller
explicitly supplies a new, isolated evaluation-*.sqlite3 under .local/.
"""
import argparse
import copy
import json
import pathlib
import sqlite3
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.backend import ai_provider, integrations, ram_assistant, service, workflow
from app.backend.core import DomainError, digest, uid, utc_now

IID, PERIOD = 'INS-0007', '2026Q3'
AID, CID = 'ASM-' + IID, 'CON-' + IID
DOCUMENT = 'EVDOC-evaluation-credit-working-paper'


class Evaluation:
    def __init__(self, path, checkpoint_directory=None):
        self.path = pathlib.Path(path)
        self.store = service.initialize(self.path)
        self.results = []
        self.checkpoint_directory = checkpoint_directory
        self.checkpoints = {}

    def checkpoint(self, name):
        """Optional visual evidence snapshot, copied after committed commands."""
        if self.checkpoint_directory is None:
            return
        target = self.checkpoint_directory / (name + '.sqlite3')
        if target.exists() or target.is_symlink():
            raise ValueError('Checkpoint output already exists; existing storage is preserved.')
        with sqlite3.connect(str(target)) as destination:
            self.store.conn.backup(destination)
        self.checkpoints[name] = str(target.relative_to(ROOT))

    def check(self, case_id, requirements, expected, actual, passed):
        self.results.append({'id': case_id, 'requirements': requirements,
                             'expected': expected, 'actual': actual,
                             'status': 'passed' if passed else 'failed'})
        if not passed:
            raise AssertionError(case_id + ': ' + str(actual))

    def command(self, name, resource_id, payload=None, role='officer', revision=None, key=None):
        resource = self.store.lookup(resource_id)[1]
        return service.command(self.store, service.IDENTITIES[role], {
            'command': name, 'resourceId': resource_id,
            'institutionId': IID, 'payload': payload or {}},
            revision if revision is not None else resource['revision'] if resource else 0,
            key or uid('evaluation-command'))

    def denied(self, case_id, requirements, expected_code, callback):
        audit_before = self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0]
        try:
            callback()
        except DomainError as error:
            unchanged = audit_before == self.store.conn.execute('SELECT count(*) FROM audit').fetchone()[0]
            self.check(case_id, requirements, {'code': expected_code, 'noPartialAudit': True},
                       {'code': error.code, 'httpStatus': error.status, 'noPartialAudit': unchanged},
                       error.code == expected_code and unchanged)
        else:
            self.check(case_id, requirements, expected_code, 'command unexpectedly succeeded', False)

    def draft(self):
        assessment = self.store.get('Assessment', AID)
        return self.store.get('AssessmentDraft', assessment['currentDraftId'])

    def request(self, source_id, **changes):
        payload = {'assessmentId': AID, 'period': PERIOD,
                   'sectionId': self.draft()['sections'][0]['id'],
                   'evidenceVersionIds': [source_id],
                   'observationIds': ['OBS-' + IID + '-NPL_RATIO-2026Q3'],
                   'instructions': 'Identify source-supported wording, working-paper mapping and unresolved gaps.'}
        payload.update(changes)
        run = self.command('ramAssistant.request', uid('RAMRUN-evaluation'), payload)
        if run['status'] == 'queued':
            ram_assistant.process_next(self.path)
        return self.store.get('AssistantRun', run['id'])

    def proposal(self, run):
        return self.store.get('AssistantProposalVersion', run['currentProposalVersionId'])

    def accept(self, run):
        proposal = self.proposal(run)
        return self.command('ramAssistant.accept', run['id'], {
            'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash']})

    def review_unchanged_sections(self, stage):
        assessment = self.store.get('Assessment', AID)
        preview = workflow.carry_forward_preview(self.store, assessment)
        if preview['eligible']:
            self.command('assessment.reviewCarried', AID, {
                'baselineVersionId': assessment['approvedVersionId'],
                'sectionIds': [row['sectionId'] for row in preview['eligible']]})
        self.check('review-eligible-carry-forward-' + stage, ['BSP-002', 'BSP-003', 'BSP-006'],
                   'Only eligible unchanged synthetic sections are explicitly reviewed',
                   {'eligibleReviewed': len(preview['eligible']),
                    'unreviewed': sum(s['state'] in {'not_assessed', 'carried_forward_pending'}
                                      for s in self.draft()['sections'])},
                   all(s['state'] not in {'not_assessed', 'carried_forward_pending'} for s in self.draft()['sections']))

    def run(self):
        initial = copy.deepcopy(self.store.get('Assessment', AID))
        prior = self.store.get('AssessmentVersion', initial['approvedVersionId'])
        imported = self.command('evidence.import', 'IMPORT-evaluation-credit', {'items': [{
            'documentId': DOCUMENT, 'title': 'Synthetic credit/ECL working paper',
            'sourceOwner': 'Synthetic institution reporting team', 'period': PERIOD,
            'receivedDate': '2026-10-15', 'version': '1', 'qualityStatus': 'unverified',
            'content': 'Synthetic credit/ECL working paper.\n'
                       'Observation: monitoring inputs require documented reconciliation.\n'
                       'Completion claim: records supplied; independent verification remains outstanding.\n'
                       'Gap: updated approval pages are missing.\n'
                       'No official supervisory rating or threshold is calculated.'}]})
        source_id = imported['versionIds'][0]
        source = copy.deepcopy(self.store.get('EvidenceVersion', source_id))
        run = self.request(source_id)
        self.check('bounded-draft', ['BSP-001', 'BSP-002', 'BSP-034', 'BSP-035', 'BSP-037', 'BSP-038', 'BSP-044'],
                   'Explicit deterministic provider proposes cited draft; approved RAM is unchanged',
                   {'status': run['status'], 'provider': run['provider'],
                    'approvedUnchanged': initial['approvedVersionId'] == self.store.get('Assessment', AID)['approvedVersionId']},
                   run['status'] == 'ready' and prior == self.store.get('AssessmentVersion', prior['id']))
        manifest = self.store.get('AssistantManifest', run['manifestId'])
        calculation = manifest['indicatorCalculations'][0]
        validation = self.proposal(run)['validation']
        self.check('governed-numeric-and-quality-boundaries', ['BSP-019', 'BSP-034', 'BSP-035', 'BSP-038', 'BSP-039'],
                   'Source decimals compare to a governed 0.7pp change; exact citation checks do not assert semantic truth',
                   {'sourceValue': calculation['value'], 'sourceChange': calculation['change'],
                    'percentagePointChange': calculation['percentagePointChange'],
                    'exactPassagesVerified': validation['exactPassagesVerified'],
                    'semanticEntailmentVerified': validation['semanticEntailmentVerified'],
                    'qualityIssueCodes': [issue['code'] for issue in validation.get('qualityIssues', [])]},
                   calculation['value'] == '0.068' and calculation['change'] == '0.007'
                   and calculation['percentagePointChange'] == '0.7' and validation['exactPassagesVerified']
                   and not validation['semanticEntailmentVerified']
                   and any(issue['code'] == 'MISSING_VERIFICATION' for issue in validation.get('qualityIssues', [])))
        rejected = self.command('ramAssistant.reject', run['id'], {
            'proposalVersionId': self.proposal(run)['id'],
            'reason': 'Synthetic reviewer exercise: wording needs a more focused explanation before use.'})
        self.check('human-rejection', ['BSP-006', 'BSP-036'], 'rejected without adopting', rejected['status'], rejected['status'] == 'rejected')
        accepted_run = self.request(source_id)
        edited = self.command('ramAssistant.edit', accepted_run['id'], {
            'proposalVersionId': self.proposal(accepted_run)['id'],
            'wording': 'The cited working paper records reconciliation needs and missing approval pages. '
                       'The institution completion claim remains unverified; no rating change is proposed.'})
        accepted = self.accept(edited)
        self.check('human-edit-and-adopt', ['BSP-003', 'BSP-004', 'BSP-006', 'BSP-036'],
                   'Only explicit acceptance updates the selected editable section', accepted['status'], accepted['status'] == 'accepted')
        self.review_unchanged_sections('initial')
        first = self.command('assessment.submit', AID)
        first_version = self.store.get('AssessmentVersion', first['lastSubmittedVersionId'])
        self.denied('self-approval-denied', ['BSP-006', 'BSP-030', 'BSP-032', 'BSP-036'], 'FORBIDDEN',
                    lambda: self.command('assessment.review', AID, {'decision': 'approved',
                        'versionId': first_version['id'], 'reason': 'Officer cannot approve own submission.'}))
        self.command('assessment.review', AID, {'decision': 'returned', 'versionId': first_version['id'],
            'reason': 'Clarify that completion remains unverified and record the missing-source follow-up.'}, 'reviewer')
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        sections[0].update(state='updated', rationale=sections[0]['rationale'] + ' Obtain approval pages before independent verification.')
        assessment_before_save = self.store.get('Assessment', AID)
        self.command('assessment.save', AID, {'sectionIds': [sections[0]['id']], 'sections': sections})
        manual = copy.deepcopy(self.draft())
        self.denied('stale-save-denied', ['BSP-006', 'BSP-038', 'BSP-043'], 'STALE_RESOURCE',
                    lambda: self.command('assessment.save', AID, {'sections': sections}, revision=assessment_before_save['revision']))
        failed = self.request(source_id, demoScenario='provider_failure')
        self.check('provider-failure-preserves-manual-work', ['BSP-037', 'BSP-039', 'BSP-040', 'BSP-044'],
                   {'status': 'failed', 'errorCode': 'AI_CONNECTION_FAILED', 'manualUnchanged': True},
                   {'status': failed['status'], 'errorCode': failed.get('errorCode'), 'manualUnchanged': manual == self.draft()},
                   failed['status'] == 'failed' and failed.get('errorCode') == 'AI_CONNECTION_FAILED' and manual == self.draft())
        stale = self.request(source_id)
        sections = copy.deepcopy(self.draft()['sections'])
        sections[0]['rationale'] += ' This manual addition must survive a late proposal.'
        self.command('assessment.save', AID, {'sectionIds': [sections[0]['id']], 'sections': sections})
        manual = copy.deepcopy(self.draft())
        conflicted = self.accept(stale)
        self.check('late-proposal-does-not-overwrite', ['BSP-006', 'BSP-036', 'BSP-038'],
                   {'status': 'conflicted', 'code': 'DRAFT_CHANGED', 'manualUnchanged': True},
                   {'status': conflicted['status'], 'code': conflicted.get('conflictCode'), 'manualUnchanged': manual == self.draft()},
                   conflicted['status'] == 'conflicted' and conflicted.get('conflictCode') == 'DRAFT_CHANGED' and manual == self.draft())
        self.review_unchanged_sections('resubmission')
        submitted = self.command('assessment.submit', AID)
        version_id = submitted['lastSubmittedVersionId']
        self.checkpoint('01-submitted-review')
        self.denied('wrong-version-approval-denied', ['BSP-003', 'BSP-004', 'BSP-006', 'BSP-036'], 'EXACT_VERSION_MISMATCH',
                    lambda: self.command('assessment.review', AID, {'decision': 'approved', 'versionId': first_version['id'],
                        'reason': 'An earlier returned version cannot substitute for this submission.'}, 'reviewer'))
        body = {'decision': 'approved', 'versionId': version_id, 'reason': 'Exact revised synthetic assessment and source lineage reviewed.'}
        approval_revision, approval_key = submitted['revision'], 'evaluation-exact-approval'
        approved = self.command('assessment.review', AID, body, 'reviewer', approval_revision, approval_key)
        replay = self.command('assessment.review', AID, body, 'reviewer', approval_revision, approval_key)
        version = self.store.get('AssessmentVersion', version_id)
        self.check('approved-assessment-and-retry', ['BSP-004', 'BSP-006', 'BSP-017', 'BSP-036', 'BSP-043'],
                   'Approval points to the frozen revised assessment once, preserving the separately applied RAM',
                   {'approvedVersionId': approved['approvedVersionId'], 'replaySame': approved == replay,
                    'sourceInManifest': any(e['versionId'] == source_id for e in version['evidenceManifest'])},
                   approved == replay and approved['approvedVersionId'] == version_id and
                   prior == self.store.get('AssessmentVersion', prior['id']) and
                   any(e['versionId'] == source_id and e['contentHash'] == source['contentHash'] and e['locators'] for e in version['evidenceManifest']))
        final_review = self.store.get('Review', submitted['activeReviewId'])
        methodology = version.get('methodology', {})
        authority = version.get('authorityRoute', {})
        self.check('version-bound-methodology-and-authority', ['BSP-004', 'BSP-006', 'BSP-007', 'BSP-019', 'BSP-040'],
                   'Exact demo methodology/mapping and illustrative authority hashes are reviewed; return/resubmit keeps assistant lineage',
                   {'templateVersion': methodology.get('templateVersion'), 'mappingVersion': methodology.get('mappingVersion'),
                    'independentReviewerRequired': authority.get('independentReviewerRequired'),
                    'methodologyHashMatches': final_review.get('reviewedMethodologyHash') == digest(methodology),
                    'authorityHashMatches': final_review.get('reviewedAuthorityRouteHash') == digest(authority),
                    'assistantLineageRetained': accepted['manifestId'] in methodology.get('assistantManifestIds', [])},
                   methodology.get('templateVersion') == 'synthetic-ram/v1' and
                   methodology.get('mappingVersion') == 'stable-section-identifiers/v1' and
                   authority.get('independentReviewerRequired') is True and
                   final_review.get('reviewedMethodologyHash') == digest(methodology) and
                   final_review.get('reviewedAuthorityRouteHash') == digest(authority) and
                   accepted['manifestId'] in methodology.get('assistantManifestIds', []))
        self.check('approval-preserves-applied-ram', ['BSP-004', 'BSP-006', 'BSP-036'],
                   'Assessment approval leaves the previous RAM in effect until explicit application',
                   {'appliedRAMVersionId': approved.get('appliedRAMVersionId'), 'priorVersionId': prior['id']},
                   approved.get('appliedRAMVersionId') == prior['id'])
        apply_body = {'versionId': version_id, 'contentHash': version['contentHash'],
                      'reason': 'Explicitly apply the exact approved synthetic assessment after inspecting changes and sources.'}
        apply_key = uid('apply-retry')
        applied = self.command('assessment.applyRAM', AID, apply_body, 'reviewer', approved['revision'], apply_key)
        apply_replay = self.command('assessment.applyRAM', AID, apply_body, 'reviewer', approved['revision'], apply_key)
        ram_receipt = self.store.get('RAMApplication', applied['lastRAMApplicationId'])
        self.check('controlled-ram-application-and-retry', ['BSP-004', 'BSP-006', 'BSP-036', 'BSP-043'],
                   'Separate authorized application records immutable old/new versions and replays once',
                   {'appliedVersionId': applied['appliedRAMVersionId'], 'applicationId': ram_receipt['id'],
                    'replaySame': applied == apply_replay, 'receiptCount': len(self.store.list('RAMApplication', IID))},
                   applied == apply_replay and applied['appliedRAMVersionId'] == version_id
                   and ram_receipt['oldVersionId'] == prior['id'] and len(self.store.list('RAMApplication', IID)) == 1)
        self.checkpoint('02-approved-ram')

        action_id = 'ACT-evaluation-credit-follow-up'
        action = self.command('action.propose', action_id, {
            'concernId': CID, 'findingVersionId': 'FNV-' + IID + '-baseline',
            'terms': 'Obtain the reconciled monitoring return, approval pages and remediation record; independently verify completion.',
            'deadline': '2026-12-10',
            'requiredItems': [{'id': item, 'label': label} for item, label in [
                ('return', 'Reconciled monitoring return'), ('approval', 'Approval pages'), ('remediation', 'Remediation record')]],
            'commitments': [{'id': 'verify-credit', 'label': 'Verify the reconciled credit monitoring records', 'required': True, 'deadline': '2026-12-10'}]})
        self.denied('issue-before-authorization-denied', ['BSP-007', 'BSP-008', 'BSP-036'], 'INVALID_TRANSITION',
                    lambda: self.command('action.issue', action_id, {'mode': 'simulated', 'dispatchReference': 'SIM-EVALUATION-ONLY', 'reason': 'Cannot issue before review.'}))
        action = self.command('action.authorize', action_id, {'termsHash': action['termsHash'], 'reason': 'Independent review of these exact synthetic terms.'}, 'reviewer')
        self.check('authorization-separate-from-issuance', ['BSP-007', 'BSP-014', 'BSP-036'],
                   {'status': 'authorized', 'notIssued': True},
                   {'status': action['status'], 'notIssued': not action.get('issuance')},
                   action['status'] == 'authorized' and not action.get('issuance'))
        issued = self.command('action.issue', action_id, {'mode': 'simulated', 'dispatchReference': 'SIM-EVALUATION-ONLY', 'reason': 'Synthetic demonstration; no communication is transmitted.'})
        self.check('simulated-issuance', ['BSP-008', 'BSP-044'], 'simulated', issued['issuance']['mode'], issued['issuance']['mode'] == 'simulated')
        delivery = integrations.prepare_action_delivery(self.store, service.IDENTITIES['officer'], action_id, issued['revision'])
        self.denied('unconfigured-connector-denied', ['BSP-042', 'BSP-043', 'BSP-044'], 'INTEGRATION_NOT_CONFIGURED',
                    lambda: integrations.dispatch(self.store, service.IDENTITIES['officer'], delivery['id'], delivery['revision']))
        self.denied('connector-restricted-scope-denied', ['BSP-030', 'BSP-032', 'BSP-043'], 'FORBIDDEN',
                    lambda: integrations.dispatch(self.store, service.IDENTITIES['restricted'], delivery['id'], delivery['revision'], integrations.SimulatedConnector()))
        self.denied('connector-stale-write-denied', ['BSP-038', 'BSP-043'], 'STALE_RESOURCE',
                    lambda: integrations.dispatch(self.store, service.IDENTITIES['officer'], delivery['id'], 0, integrations.SimulatedConnector()))
        delivery = integrations.dispatch(self.store, service.IDENTITIES['officer'], delivery['id'], delivery['revision'], integrations.SimulatedConnector(), 'unavailable')
        self.check('connector-outage-visible', ['BSP-040', 'BSP-043', 'BSP-044'],
                   {'status': 'retryable_failure', 'noDestinationRecord': True},
                   {'status': delivery['status'], 'noDestinationRecord': not self.store.list('DemoConnectorRecord', IID)},
                   delivery['status'] == 'retryable_failure' and not self.store.list('DemoConnectorRecord', IID))
        delivery = integrations.dispatch(self.store, service.IDENTITIES['officer'], delivery['id'], delivery['revision'], integrations.SimulatedConnector(), 'lost_acknowledgment')
        self.check('lost-acknowledgment-visible', ['BSP-040', 'BSP-043'], 'unknown outcome', delivery['status'], delivery['status'] == 'unknown')
        self.denied('unknown-outcome-cannot-redeliver', ['BSP-036', 'BSP-043'], 'RECONCILIATION_REQUIRED',
                    lambda: integrations.dispatch(self.store, service.IDENTITIES['officer'], delivery['id'], delivery['revision'], integrations.SimulatedConnector()))
        delivery = integrations.reconcile(self.store, service.IDENTITIES['officer'], delivery['id'], delivery['revision'], integrations.SimulatedConnector())
        repeated_preparation = integrations.prepare_action_delivery(self.store, service.IDENTITIES['officer'], action_id, issued['revision'])
        receipt = self.store.list('DemoConnectorRecord', IID)[0]
        self.check('reconcile-original-key-without-duplicate', ['BSP-040', 'BSP-043', 'BSP-044'],
                   'One durable simulated receipt; source action unchanged',
                   {'status': delivery['status'], 'destinationRecords': len(self.store.list('DemoConnectorRecord', IID)),
                    'sameIdempotencyKey': receipt['idempotencyKey'] == delivery['idempotencyKey'],
                    'sourceActionUnchanged': issued == self.store.get('Action', action_id)},
                   delivery['status'] == 'acknowledged' and len(self.store.list('DemoConnectorRecord', IID)) == 1 and
                   receipt['idempotencyKey'] == delivery['idempotencyKey'] and delivery == repeated_preparation and
                   issued == self.store.get('Action', action_id))
        first_response = self.command('action.respond', action_id, {
            'items': [{'itemId': item, 'content': 'Synthetic institution record supplied.', 'evidenceVersionIds': [source_id]} for item in ('return', 'approval')],
            'commitmentClaims': ['verify-credit'], 'reason': 'Partial response plus an institution completion claim.'})
        partial = self.command('action.assessResponse', action_id, {
            'responseId': first_response['responseIds'][-1],
            'itemAssessments': [{'itemId': 'return', 'accepted': True, 'reason': 'Reconciled return inspected.'},
                                {'itemId': 'approval', 'accepted': False, 'reason': 'Approval pages remain incomplete.'}],
            'reason': 'Only one of the required items is adequate.'}, 'reviewer')
        coverage = partial['responseCoverage']
        self.check('partial-receipt-is-not-completion', ['BSP-013', 'BSP-014'],
                   {'received': 2, 'accepted': 1, 'required': 3}, coverage,
                   all(coverage[k] == v for k, v in {'received': 2, 'accepted': 1, 'required': 3}.items()))
        self.checkpoint('03-partial-follow-up')
        self.denied('premature-closure-denied', ['BSP-013', 'BSP-014', 'BSP-036'], 'UNVERIFIED_COMMITMENTS',
                    lambda: self.command('action.close', action_id, {'reason': 'Receipt and an institution claim cannot authorize closure.', 'nextReviewDate': '2027-03-31'}, 'reviewer'))
        completed = self.command('action.respond', action_id, {
            'items': [{'itemId': item, 'content': 'Complete synthetic record supplied for independent assessment.', 'evidenceVersionIds': [source_id]} for item in ('return', 'approval', 'remediation')],
            'commitmentClaims': ['verify-credit'], 'reason': 'Complete response for a separate adequacy decision.'})
        self.command('action.assessResponse', action_id, {
            'responseId': completed['responseIds'][-1],
            'itemAssessments': [{'itemId': item, 'accepted': True, 'reason': 'Synthetic item inspected and accepted.'} for item in ('return', 'approval', 'remediation')],
            'reason': 'All required synthetic response items are adequate.'}, 'reviewer')
        self.denied('officer-verification-denied', ['BSP-013', 'BSP-030', 'BSP-036'], 'FORBIDDEN',
                    lambda: self.command('action.verify', action_id, {'commitmentId': 'verify-credit', 'evidenceVersionIds': [source_id], 'reason': 'Officer cannot independently verify own follow-up.'}))
        self.command('action.verify', action_id, {'commitmentId': 'verify-credit', 'evidenceVersionIds': [source_id],
            'reason': 'Independent review of the synthetic evidence supports completion.'}, 'reviewer')
        closed = self.command('action.close', action_id, {'reason': 'All required response items accepted and required commitments independently verified.', 'nextReviewDate': '2027-03-31'}, 'reviewer')
        self.check('verified-action-closure', ['BSP-013', 'BSP-014', 'BSP-036'],
                   'Closed action, separate open concern retained',
                   {'actionStatus': closed['status'], 'concernStatus': self.store.get('Concern', CID)['status']},
                   closed['status'] == 'closed' and self.store.get('Concern', CID)['status'] != 'closed')
        self.checkpoint('04-verified-follow-up')

        self.command('assessment.start', AID)
        pending_source_proposal = self.request(source_id)
        self.command('evidence.correct', DOCUMENT, {'version': '2',
            'content': 'Corrected synthetic working paper.\nThe earlier completion statement requires a new review.',
            'reason': 'Source owner corrected the completion statement after the earlier assessment.'})
        notice = next(n for n in self.store.list('CorrectionNotice', IID) if n['documentId'] == DOCUMENT)
        self.check('source-correction-preserves-history', ['BSP-006', 'BSP-017', 'BSP-018'],
                   'Correction identifies approved work while preserving exact historical source and assessment',
                   {'noticeStatus': notice['status'], 'affectedKinds': sorted(set(r['kind'] for r in notice['affectedWork'])),
                    'sourceUnchanged': source == self.store.get('EvidenceVersion', source_id),
                    'approvedUnchanged': version == self.store.get('AssessmentVersion', version_id)},
                   source == self.store.get('EvidenceVersion', source_id) and version == self.store.get('AssessmentVersion', version_id)
                   and any(r['id'] == version_id for r in notice['affectedWork']))
        draft_before_correction_apply = copy.deepcopy(self.draft())
        corrected_conflict = self.accept(pending_source_proposal)
        self.check('corrected-source-proposal-cannot-apply', ['BSP-006', 'BSP-017', 'BSP-018', 'BSP-038'],
                   {'status': 'conflicted', 'code': 'SOURCE_CORRECTED', 'draftUnchanged': True},
                   {'status': corrected_conflict['status'], 'code': corrected_conflict.get('conflictCode'),
                    'draftUnchanged': draft_before_correction_apply == self.draft()},
                   corrected_conflict['status'] == 'conflicted' and corrected_conflict.get('conflictCode') == 'SOURCE_CORRECTED'
                   and draft_before_correction_apply == self.draft())
        self.denied('restricted-scope-denied', ['BSP-030', 'BSP-032', 'BSP-041'], 'FORBIDDEN',
                    lambda: service.workspace(self.store, service.IDENTITIES['restricted'], {'institution': IID, 'period': PERIOD, 'assessment': AID}))

        package = service.workspace(self.store, service.IDENTITIES['reviewer'], {'institution': IID, 'period': PERIOD, 'assessment': AID, 'concern': CID})
        reopened_package = json.loads(json.dumps(package))
        export_version = next(v for v in reopened_package['resources']['AssessmentVersion'] if v['id'] == version_id)
        self.check('portable-scoped-package', ['BSP-040', 'BSP-049'],
                   'Reopened JSON contains exact approved version, citations, review and action history',
                   {'versionMatches': version == export_version,
                    'reviews': len(reopened_package['resources']['Review']),
                    'closedActionPresent': any(a['id'] == action_id and a['status'] == 'closed' for a in reopened_package['resources']['Action'])},
                   version == export_version and len(reopened_package['resources']['Review']) >= 2 and
                   any(a['id'] == action_id and a['status'] == 'closed' for a in reopened_package['resources']['Action']))
        self.store.close()
        self.store = service.initialize(self.path)
        self.check('restart-preserves-decisions', ['BSP-006', 'BSP-037', 'BSP-043', 'BSP-050'],
                   'Reinitialization preserves approved/applied versions, application receipt, closed action and accepted proposal',
                   {'approvedVersionId': self.store.get('Assessment', AID)['approvedVersionId'],
                    'actionStatus': self.store.get('Action', action_id)['status'],
                    'assistantStatus': self.store.get('AssistantRun', accepted['id'])['status']},
                   self.store.get('Assessment', AID)['approvedVersionId'] == version_id and
                   self.store.get('Assessment', AID)['appliedRAMVersionId'] == version_id and
                   self.store.get('RAMApplication', ram_receipt['id']) == ram_receipt and
                   self.store.get('Action', action_id)['status'] == 'closed' and
                   self.store.get('AssistantRun', accepted['id'])['status'] == 'accepted')
        return package


def evaluate(path, checkpoint_directory=None):
    """Return a summary and portable package; unexpected failures are explicit."""
    ai_provider.configure_execution_mode('demo')
    evaluation = Evaluation(path, checkpoint_directory)
    package = None
    failure = None
    try:
        package = evaluation.run()
    except Exception as error:
        failure = {'type': type(error).__name__, 'message': str(error)}
    finally:
        evaluation.store.close()
        ai_provider.configure_execution_mode('connected')
    report = {'schemaVersion': 'bsp-synthetic-evaluation-v1', 'recordedAt': utc_now(),
              'institutionId': IID, 'period': PERIOD, 'businessClock': service.EVALUATION_INSTANT,
              'mode': 'Explicit deterministic demo; synthetic data; no network/model inference',
              'status': 'failed' if failure else 'passed', 'cases': evaluation.results,
              'passed': sum(case['status'] == 'passed' for case in evaluation.results),
              'failed': sum(case['status'] == 'failed' for case in evaluation.results),
              'coverageNote': 'Requirement IDs identify exercised aspects, not complete BSP acceptance or approval of proposed policy, methodology or integration contracts.',
              'requirementsExercised': sorted({r for case in evaluation.results for r in case['requirements']}),
              'unverified': ['Connected Azure inference and BSP source-system access',
                             'Semantic accuracy and policy/methodology approval by BSP experts',
                             'Production operations and enterprise identity']}
    if failure:
        report['failure'] = failure
    if package is not None:
        report['packageHash'] = digest(package)
    if evaluation.checkpoints:
        report['checkpoints'] = evaluation.checkpoints
    return report, package


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='.local/demo-evaluation.json')
    parser.add_argument('--package', default='.local/demo-evaluation-package.json')
    parser.add_argument('--keep-database', help='Create a NEW .local/evaluation-*.sqlite3; existing files are refused.')
    parser.add_argument('--checkpoint-directory', help='Create a NEW .local/evaluation-* directory with review/approved/partial/verified snapshots.')
    args = parser.parse_args()
    local = ROOT / '.local'
    if local.is_symlink():
        parser.error('Symbolic-link local storage is refused.')
    local.mkdir(exist_ok=True)
    checkpoints = None
    if args.checkpoint_directory:
        checkpoints = pathlib.Path(args.checkpoint_directory).absolute()
        if checkpoints.parent != local or not checkpoints.name.startswith('evaluation-') or checkpoints.exists() or checkpoints.is_symlink():
            parser.error('Use a new .local/evaluation-* directory; existing storage is preserved.')
        checkpoints.mkdir()
    if args.keep_database:
        path = pathlib.Path(args.keep_database).absolute()
        if path.parent != local or not path.name.startswith('evaluation-') or path.suffix != '.sqlite3' or path.exists() or path.is_symlink():
            parser.error('Use a new .local/evaluation-*.sqlite3 path; existing storage is preserved.')
        report, package = evaluate(path, checkpoints)
    else:
        with tempfile.TemporaryDirectory(prefix='evaluation-', dir=str(local)) as directory:
            report, package = evaluate(pathlib.Path(directory) / 'case.sqlite3', checkpoints)
    for target, value in ((args.output, report), (args.package, package)):
        if value is not None:
            path = pathlib.Path(target)
            if path.is_symlink():
                parser.error('Symbolic-link output is refused.')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')
    print(json.dumps({'status': report['status'], 'passed': report['passed'], 'failed': report['failed'], 'output': args.output, **({'failure': report['failure']} if report.get('failure') else {})}))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
