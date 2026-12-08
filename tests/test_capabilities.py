"""Scope, provenance, correction and saved communication checks for synthetic examples."""
import copy
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from app.backend import service, ai_provider, ram_assistant, capabilities, communications, evidence
from app.backend.core import DomainError, uid, digest


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'cap.sqlite3'
        self.s = service.initialize(self.path)
        ai_provider.configure_execution_mode('demo')

    def tearDown(self):
        self.s.close(); self.temp.cleanup(); ai_provider.configure_execution_mode('connected')

    def cmd(self, name, rid, payload, identity='dsib-officer', iid='INS-0001', revision=None, key=None):
        row = self.s.lookup(rid)[1]
        return service.command(self.s, service.IDENTITIES[identity], {'command': name, 'resourceId': rid, 'institutionId': iid, 'payload': payload},
                               revision if revision is not None else row['revision'] if row else 0, key or uid('key'))

    def inputs(self, cap='idea', iid='INS-0001', identity='dsib-officer', **patch):
        payload = {'capabilityId': cap, 'period': '2026Q3', 'asOf': '2026-10-15'}
        payload.update({'headline': 'Fictional recovery', 'excerpt': 'Profit improved with growth; risk and loss remain a concern.'} if cap == 'pulse' else {'currentPercent': '6.8', 'priorPercent': '6.1'})
        payload.update(patch)
        return self.cmd('capability.saveInputs', f'CAPIN-{iid}-2026Q3-{cap}', payload, identity, iid)

    def analyze(self, row, identity='dsib-officer'):
        return self.cmd('capability.run', row['id'], {'sourceVersionId': row['sourceVersionId']}, identity, row['institutionId'])

    def ready(self, run):
        a = self.s.get('Assessment', 'ASM-INS-0001');draft = self.s.get('AssessmentDraft', a['currentDraftId'])
        requested = self.cmd('ramAssistant.request', uid('RAMRUN'), {'assessmentId': a['id'], 'period': '2026Q3', 'sectionId': draft['sections'][0]['id'], 'evidenceVersionIds': [run['outputEvidenceVersionId']]})
        ram_assistant.process_next(self.path)
        result = self.s.get('AssistantRun', requested['id'])
        self.assertEqual('ready', result['status'], result)
        return result, self.s.get('AssistantProposalVersion', result['currentProposalVersionId'])

    def test_all_ten_portfolio_entries_and_supporting_systems_are_source_classified(self):
        d = service.workspace(self.s, service.IDENTITIES['dsib-officer'], {'institution': 'INS-0001', 'period': '2026Q3'})['capabilityPortfolio']
        self.assertEqual(10, len(d['capabilities']));self.assertEqual(7, len(d['supportingSystems']))
        by_id = {c['id']: c for c in d['capabilities']}
        self.assertIn('DSIBs only', by_id['idea']['institutionScope'])
        self.assertIn('four quarters', by_id['alert']['institutionScope'])
        self.assertEqual('Planning / data gathering', by_id['safr']['bspStatus'])
        self.assertTrue(all(c['externalConnection'] == 'unavailable' and c['bspModelVersion'] is None for c in d['capabilities']))
        self.assertFalse(by_id['alert']['eligible']);self.assertTrue(by_id['idea']['eligible'])

    def test_scope_denies_wrong_institution_capability_and_replay_role(self):
        with self.assertRaises(DomainError): self.inputs(iid='INS-0007', identity='officer')
        with self.assertRaises(DomainError): self.inputs(cap='alert')
        with self.assertRaises(DomainError): self.inputs(iid='INS-0002', identity='dsib-officer')
        row = self.inputs();key = uid('retry');payload = {'sourceVersionId': row['sourceVersionId']}
        result = self.cmd('capability.run', row['id'], payload, key=key)
        self.assertEqual(result, self.cmd('capability.run', row['id'], payload, key=key, revision=row['revision']))
        self.assertEqual(1, len(self.s.list('CapabilityRun', 'INS-0001')))
        with self.assertRaises(DomainError): self.cmd('capability.run', row['id'], payload, 'dsib-reviewer', key=key)
        with self.assertRaises(DomainError): service.workspace(self.s, service.IDENTITIES['officer'], {'institution': 'INS-0001'})

    def test_changed_inputs_change_decimal_result_and_preserve_exact_history(self):
        row = self.inputs();first = self.analyze(row);old = self.s.get('EvidenceVersion', first['outputEvidenceVersionId'])
        self.assertEqual('0.7', first['calculation']['changePP'])
        corrected = self.inputs(currentPercent='7.2');second = self.analyze(corrected)
        self.assertEqual('1.1', second['calculation']['changePP'])
        self.assertEqual(old, self.s.get('EvidenceVersion', old['id']))
        self.assertEqual(first['inputs'][0]['contentHash'], self.s.get('EvidenceVersion', first['inputs'][0]['versionId'])['contentHash'])
        with self.assertRaises(DomainError): evidence.assert_current_inputs(self.s, old)
        d = capabilities.read(self.s, service.IDENTITIES['dsib-officer'], 'INS-0001', '2026Q3', service.fixture())
        self.assertTrue(d['runs'][0]['stale']);self.assertFalse(d['runs'][1]['stale'])

    def test_generic_evidence_correction_can_recover_through_current_capability_inputs(self):
        row = self.inputs()
        source = self.s.get('EvidenceVersion', row['sourceVersionId'])
        # Reserve the next numeric label independently of the capability record.
        corrected = self.cmd('evidence.correct', source['documentId'], {'version': '2', 'content': source['content'].replace('6.8%', '7.0%'), 'reason': 'Corrected through the existing evidence workflow.'})['version']
        with self.assertRaises(DomainError) as caught: self.analyze(self.s.get('CapabilityInput', row['id']))
        self.assertEqual('SOURCE_CORRECTED', caught.exception.code)
        current = self.inputs(currentPercent='7.2'); rerun = self.analyze(current)
        self.assertEqual('1.1', rerun['calculation']['changePP'])
        self.assertNotEqual(corrected['id'], current['sourceVersionId'])
        self.assertEqual(corrected, self.s.get('EvidenceVersion', corrected['id']))
        self.assertEqual(source, self.s.get('EvidenceVersion', source['id']))

    def test_invalid_inputs_fail_without_partial_evidence_or_runs(self):
        for patch in ({'capabilityId': []}, {'period': {}}, {'currentPercent': 'NaN'}, {'currentPercent': '101'}, {'priorPercent': '-1'}, {'asOf': '2026-02-30'}):
            with self.subTest(patch=patch), self.assertRaises(DomainError): self.inputs(**patch)
        self.assertEqual([], self.s.list('CapabilityInput', 'INS-0001'))
        self.assertEqual([], self.s.list('CapabilityRun', 'INS-0001'))

    def test_alert_four_quarters_and_pulse_term_counts_are_illustrative(self):
        alert = self.analyze(self.inputs(cap='alert', iid='INS-0007', identity='officer'), identity='officer')
        self.assertEqual(['2026Q4', '2027Q1', '2027Q2', '2027Q3'], [p['period'] for p in alert['calculation']['horizon']])
        pulse = self.analyze(self.inputs(cap='pulse'))
        self.assertEqual(3, pulse['calculation']['negativeTerms']);self.assertEqual(3, pulse['calculation']['positiveTerms'])
        self.assertEqual('illustrative_algorithm', pulse['inferenceMode']);self.assertEqual('unavailable', pulse['externalConnection'])

    def test_output_can_be_edited_adopted_and_saved_without_approving_ram(self):
        output = self.analyze(self.inputs());before = self.s.get('Assessment', 'ASM-INS-0001')
        r, p = self.ready(output)
        self.cmd('ramAssistant.edit', r['id'], {'proposalVersionId': p['id'], 'wording': p['proposedWording']+' Officer reviewed this illustrative result; obtain additional support.'})
        r = self.s.get('AssistantRun', r['id']);p = self.s.get('AssistantProposalVersion', r['currentProposalVersionId'])
        result = self.cmd('ramAssistant.accept', r['id'], {'proposalVersionId': p['id'], 'proposalHash': p['contentHash']})
        self.assertEqual('accepted', result['status'])
        after = self.s.get('Assessment', before['id']);self.assertEqual(before['approvedVersionId'], after['approvedVersionId'])
        self.assertEqual([], self.s.list('RAMApplication', 'INS-0001'))
        self.s.close();self.s = service.initialize(self.path)
        draft = self.s.get('AssessmentDraft', after['currentDraftId'])
        self.assertIn(output['outputEvidenceVersionId'], draft['sections'][0]['evidenceVersionIds'])

    def test_corrected_underlying_source_rejects_pending_adoption_and_new_requests(self):
        output = self.analyze(self.inputs());r, p = self.ready(output)
        a = self.s.get('Assessment', 'ASM-INS-0001');before = self.s.get('AssessmentDraft', a['currentDraftId'])
        self.inputs(currentPercent='7.3')
        with self.assertRaises(DomainError) as caught:
            self.cmd('ramAssistant.accept', r['id'], {'proposalVersionId': p['id'], 'proposalHash': p['contentHash']})
        self.assertEqual('SOURCE_CORRECTED', caught.exception.code)
        with self.assertRaises(DomainError): self.ready(output)
        self.assertEqual(before, self.s.get('AssessmentDraft', before['id']))
        notice = self.s.list('CorrectionNotice', 'INS-0001')[-1]
        self.assertTrue(any(x['kind'] == 'CapabilityRun' for x in notice['affectedWork']))

    def test_input_correction_before_or_during_worker_has_explicit_recovery_conflict(self):
        for timing in ('before', 'during'):
            with self.subTest(timing=timing):
                output = self.analyze(self.inputs())
                a = self.s.get('Assessment', 'ASM-INS-0001'); draft = self.s.get('AssessmentDraft', a['currentDraftId'])
                run = self.cmd('ramAssistant.request', uid('RAMRUN'), {'assessmentId': a['id'], 'period': '2026Q3', 'sectionId': draft['sections'][0]['id'], 'evidenceVersionIds': [output['outputEvidenceVersionId']]})
                provider = ai_provider.get_provider(); generate = provider.generate
                def delayed(manifest):
                    self.inputs(currentPercent='7.7')
                    return generate(manifest)
                if timing == 'before': self.inputs(currentPercent='7.6')
                with patch.object(provider, 'generate', side_effect=delayed if timing == 'during' else generate):
                    ram_assistant.process_next(self.path, provider=provider)
                saved = self.s.get('AssistantRun', run['id'])
                self.assertEqual('conflicted', saved['status']);self.assertEqual('SOURCE_CORRECTED', saved['conflictCode'])
                self.assertIn('run the analysis again', saved['conflictMessage'])
                self.assertFalse(saved.get('currentProposalVersionId'))
                self.assertEqual(draft, self.s.get('AssessmentDraft', draft['id']))

    def test_corrected_underlying_source_blocks_ram_application_but_preserves_approval(self):
        output = self.analyze(self.inputs());r, p = self.ready(output)
        self.cmd('ramAssistant.accept', r['id'], {'proposalVersionId': p['id'], 'proposalHash': p['contentHash']})
        a = self.s.get('Assessment', 'ASM-INS-0001');draft = self.s.get('AssessmentDraft', a['currentDraftId'])
        sections = copy.deepcopy(draft['sections'])
        for s in sections:
            if s['state'] == 'carried_forward_pending': s['state'] = 'carried_forward_reviewed'
        self.cmd('assessment.save', a['id'], {'sections': sections})
        a = self.cmd('assessment.submit', a['id'], {})
        approved = self.cmd('assessment.review', a['id'], {'decision': 'approved', 'versionId': a['lastSubmittedVersionId'], 'reason': 'Synthetic reviewer inspected exact evidence.'}, 'dsib-reviewer')
        version = self.s.get('AssessmentVersion', approved['approvedVersionId'])
        self.inputs(currentPercent='7.3')
        with self.assertRaises(DomainError): self.cmd('assessment.applyRAM', a['id'], {'versionId': version['id'], 'contentHash': version['contentHash'], 'reason': 'Cannot apply corrected derived evidence.'}, 'dsib-reviewer')
        self.assertEqual(version, self.s.get('AssessmentVersion', version['id']))
        self.assertEqual([], self.s.list('RAMApplication', 'INS-0001'))

    def action(self):
        return self.cmd('action.propose', uid('ACT'), {'concernId': 'CON-INS-0001', 'findingVersionId': 'FNV-INS-0001-baseline', 'terms': 'Provide reconciliation and board review evidence.', 'deadline': '2026-12-21', 'requiredItems': [{'id': 'return', 'label': 'Portfolio reconciliation'}, {'id': 'board', 'label': 'Board review evidence'}], 'commitments': [{'id': 'fix', 'label': 'Verify remediation', 'deadline': '2026-12-21'}]})

    def test_communication_is_frozen_branded_and_cannot_authorize_or_issue(self):
        a = self.action();payload = {'termsHash': a['termsHash'], 'assessmentVersionId': 'ASV-INS-0001-baseline'}
        concern_status_before = self.s.get('Concern', a['concernId'])['status']
        key = uid('artifact');saved = self.cmd('communication.prepare', a['id'], payload, key=key)
        self.assertEqual(saved, self.cmd('communication.prepare', a['id'], payload, key=key))
        artifact = self.s.get('CommunicationArtifact', saved['id']);html = communications.render(artifact)
        self.assertIn('data:image/jpeg;base64,', html);self.assertIn(a['termsHash'], html);self.assertIn('2026-12-21', html)
        self.assertIn('manual action originally binds its finding only', html)
        self.assertEqual(a, self.s.get('Action', a['id']))
        with self.assertRaises(DomainError): self.cmd('communication.prepare', a['id'], payload, 'dsib-reviewer')
        with self.assertRaises(DomainError): self.cmd('communication.prepare', a['id'], payload, 'officer')
        with self.assertRaises(DomainError): self.s.save('CommunicationArtifact', saved['id'], {'status': 'issued'})
        a = self.cmd('action.authorize', a['id'], {'termsHash': a['termsHash'], 'reason': 'Independent terms authorization.'}, 'dsib-reviewer')
        a = self.cmd('action.issue', a['id'], {'mode': 'simulated', 'dispatchReference': 'SIM-OVERNIGHT', 'reason': 'Explicit synthetic dispatch only.'})
        a = self.cmd('action.respond', a['id'], {'items': [{'itemId': 'return', 'content': 'Fictional return received.', 'evidenceVersionIds': ['EVDV-INS-0001-1']}], 'commitmentClaims': ['fix'], 'reason': 'Partial response recorded.'})
        later = self.cmd('communication.prepare', a['id'], payload)
        snapshot = self.s.get('CommunicationArtifact', later['id'])
        self.assertEqual(['board'], [i['id'] for i in snapshot['coverage']['missingItems']])
        self.assertEqual(['return'], [i['id'] for i in snapshot['coverage']['awaitingAdequacy']])
        self.assertEqual(0, snapshot['coverage']['accepted']);self.assertEqual('institution_reported_complete', snapshot['coverage']['unverifiedCommitments'][0]['status'])
        self.assertEqual(html, communications.render(self.s.get('CommunicationArtifact', saved['id'])))
        self.assertNotEqual(digest(artifact), digest(snapshot))
        # Reconcile with main's continuing-record closure: preparing a frozen
        # communication must not replace next-review/tickler closure controls.
        a = self.cmd('action.respond', a['id'], {'items': [{'itemId': 'board', 'content': 'Fictional board packet for explicit human review.', 'evidenceVersionIds': ['EVDV-INS-0001-1']}], 'reason': 'Complete the requested response.'})
        for response_id in a['responseIds']:
            response = self.s.get('Response', response_id)
            a = self.cmd('action.assessResponse', a['id'], {'responseId': response_id, 'itemAssessments': [{'itemId': item['itemId'], 'accepted': True, 'reason': 'Explicit synthetic adequacy review.'} for item in response['items']], 'reason': 'Each received item inspected.'}, 'dsib-reviewer')
        a = self.cmd('action.verify', a['id'], {'commitmentId': 'fix', 'evidenceVersionIds': ['EVDV-INS-0001-1'], 'reason': 'Independent evidence-backed verification.'}, 'dsib-reviewer')
        with self.assertRaises(DomainError): self.cmd('action.close', a['id'], {'reason': 'Next review date is required.'}, 'dsib-reviewer')
        close_key = uid('closure');close_payload = {'reason': 'Close only after acceptance and independent verification.', 'nextReviewDate': '2027-03-31'}
        revision = a['revision']
        closed = self.cmd('action.close', a['id'], close_payload, 'dsib-reviewer', key=close_key)
        self.assertEqual(closed, self.cmd('action.close', a['id'], close_payload, 'dsib-reviewer', revision=revision, key=close_key))
        concern = self.s.get('Concern', a['concernId'])
        self.assertEqual(concern_status_before, concern['status']);self.assertEqual('2027-03-31', concern['nextReviewDate'])
        self.assertEqual(['closed'], [r['outcome'] for r in concern['outcomeRecord']])
        self.assertEqual(1, len([t for t in self.s.list('TicklerEntry', 'INS-0001') if t.get('sourceRef') == a['id']]))
        closed_artifact = self.cmd('communication.prepare', a['id'], payload)
        closed_snapshot = self.s.get('CommunicationArtifact', closed_artifact['id'])
        closed_html = communications.render(closed_snapshot)
        self.assertEqual('closed', closed_snapshot['action']['status'])
        self.assertEqual('2027-03-31', closed_snapshot['concern']['nextReviewDate'])
        self.assertEqual(snapshot, self.s.get('CommunicationArtifact', later['id']))
        self.assertEqual(html, communications.render(self.s.get('CommunicationArtifact', saved['id'])))
        self.cmd('action.reopen', a['id'], {'reason': 'New fictional follow-up evidence requires another review.'}, 'dsib-reviewer')
        self.assertEqual(['closed', 'reopened'], [r['outcome'] for r in self.s.get('Concern', a['concernId'])['outcomeRecord']])
        self.assertEqual(snapshot, self.s.get('CommunicationArtifact', later['id']))
        self.assertEqual(closed_html, communications.render(self.s.get('CommunicationArtifact', closed_artifact['id'])))
