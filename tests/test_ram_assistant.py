"""Exact-source RAM proposals; every provider double is restricted to tests."""
import copy
import pathlib
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from app.backend import ai_provider, ram_assistant, service
from app.backend.core import DomainError, Store, uid

IID = 'INS-0007'
AID = 'ASM-' + IID
SOURCE = 'EVDV-' + IID + '-1'


class TestProvider:
    provider_id = 'test-double-only'
    model_id = 'unit-test'

    def __init__(self, callback=None):
        self.calls = 0
        self.callback = callback
        self.manifest = None

    def generate(self, manifest):
        self.calls += 1
        self.manifest = copy.deepcopy(manifest)
        if self.callback:
            self.callback(manifest)
        source = manifest['evidence'][0]
        return {'proposedWording': 'The source records documentation gaps. Completion remains subject to supervisory verification.',
                'citations': [{'versionId': source['id'], 'startLine': 6, 'endLine': 8,
                               'quote': '\n'.join(source['content'].splitlines()[5:8])}],
                'evidenceGaps': ['Independent verification of the completion claim is not included.']}


class RamAssistantTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'ram-assistant.sqlite3'
        self.store = service.initialize(self.path)
        self.identities = copy.deepcopy(service.IDENTITIES)
        self.actor = copy.deepcopy(service.IDENTITIES['officer'])
        self.provider = TestProvider()
        self.config_patch = patch.object(ai_provider, 'configuration_status', return_value={
            'configured': True, 'provider': 'Automated test double', 'missingSettings': [], 'issues': [], 'testOnly': True})
        self.provider_patch = patch.object(ai_provider, 'get_provider', side_effect=lambda: self.provider)
        self.config_patch.start()
        self.provider_patch.start()

    def tearDown(self):
        self.config_patch.stop()
        self.provider_patch.stop()
        service.IDENTITIES.clear()
        service.IDENTITIES.update(self.identities)
        self.store.close()
        self.temp.cleanup()

    def cmd(self, name, rid, payload, actor=None, revision=None, key=None, iid=IID):
        row = self.store.lookup(rid)[1]
        return service.command(self.store, actor or self.actor, {
            'command': name, 'resourceId': rid, 'institutionId': iid, 'payload': payload},
            revision if revision is not None else row['revision'] if row else 0, key or uid('assistant-key'))

    def draft(self):
        return self.store.get('AssessmentDraft', self.store.get('Assessment', AID)['currentDraftId'])

    def queue(self, **changes):
        payload = {'assessmentId': AID, 'period': '2026Q3', 'sectionId': self.draft()['sections'][0]['id'],
                   'evidenceVersionIds': [SOURCE], 'instructions': 'Identify source-supported wording and gaps.'}
        payload.update(changes)
        return self.cmd('ramAssistant.request', uid('RAMRUN'), payload)

    def ready(self, **changes):
        run = self.queue(**changes)
        self.assertTrue(ram_assistant.process_next(self.path, provider=self.provider))
        run = self.store.get('AssistantRun', run['id'])
        self.assertEqual('ready', run['status'], run)
        return run, self.store.get('AssistantProposalVersion', run['currentProposalVersionId'])

    def accept(self, run, proposal, **changes):
        payload = {'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash']}
        payload.update(changes)
        return self.cmd('ramAssistant.accept', run['id'], payload)

    def correct_source(self):
        return self.cmd('evidence.correct', 'EVDOC-' + IID, {
            'version': '2', 'content': 'Corrected synthetic review.\nThe previous completion claim requires additional evidence.',
            'reason': 'A later correction must not silently replace a proposed source.'})

    def manual_edit(self, section_index=0):
        draft = self.draft()
        sections = copy.deepcopy(draft['sections'])
        sections[section_index]['state'] = 'updated'
        sections[section_index]['rationale'] = 'Human wording saved after the proposal request.'
        return self.cmd('assessment.save', AID, {'sectionIds': [sections[section_index]['id']], 'sections': sections})

    def test_valid_proposal_exact_passages_and_accept_changes_only_selected_draft_section(self):
        before = self.draft()
        approved = self.store.list('AssessmentVersion', IID)
        run, proposal = self.ready()
        self.assertEqual(before, self.draft())
        self.assertEqual(1, self.provider.calls)
        self.assertNotIn('sections', self.provider.manifest)
        self.assertNotIn('concern', self.provider.manifest)
        self.assertEqual([SOURCE], [s['id'] for s in self.provider.manifest['evidence']])
        self.assertTrue(proposal['validation']['exactPassagesVerified'])
        self.assertFalse(proposal['validation']['semanticEntailmentVerified'])
        accepted = self.accept(run, proposal)
        self.assertEqual('accepted', accepted['status'])
        after = self.draft()
        self.assertEqual(before['revision'] + 1, after['revision'])
        self.assertEqual(proposal['proposedWording'], after['sections'][0]['rationale'])
        for field in ('inherentRisk', 'riskManagement', 'netRisk', 'observationIds', 'findingIds', 'materiality'):
            self.assertEqual(before['sections'][0].get(field), after['sections'][0].get(field))
        self.assertEqual(before['sections'][1:], after['sections'][1:])
        self.assertEqual(approved, self.store.list('AssessmentVersion', IID))
        self.assertTrue(any(c['locator']['startLine'] == 6 and c['locator']['endLine'] == 8
                            for c in after['sections'][0]['evidenceCitations']))
        self.assertEqual(1, len(self.store.list('AssistantDecision', IID)))
        self.assertTrue(any(r['action'] == 'ramAssistant.accepted' for r in
                            self.store.conn.execute('SELECT action FROM audit')))

    def test_invalid_or_missing_citations_never_produce_a_usable_proposal(self):
        before = self.draft()
        cases = [
            lambda c: [],
            lambda c: [{**c[0], 'versionId': 'EVDV-INS-0011-1'}],
            lambda c: [{**c[0], 'quote': 'Invented passage'}],
            lambda c: [{**c[0], 'startLine': True}],
            lambda c: [{**c[0], 'endLine': 500}],
            lambda c: [c[0], c[0]],
        ]
        normal = TestProvider()
        for corrupt in cases:
            class InvalidProvider(TestProvider):
                def generate(inner, manifest):
                    output = normal.generate(manifest)
                    output['citations'] = corrupt(output['citations'])
                    return output
            with self.subTest(corruption=corrupt):
                self.provider = InvalidProvider()
                run = self.queue()
                ram_assistant.process_next(self.path, provider=self.provider)
                failed = self.store.get('AssistantRun', run['id'])
                self.assertEqual('failed', failed['status'])
                self.assertEqual('INVALID_CITATION', failed['errorCode'])
                self.assertIsNone(failed['currentProposalVersionId'])
        self.assertEqual(before, self.draft())
        self.assertFalse(self.store.list('AssistantProposalVersion', IID))

    def test_scope_period_role_and_client_provider_fields_are_enforced_before_queueing(self):
        before = len(self.store.list('AssistantRun'))
        for change, expected in [({'evidenceVersionIds': ['EVDV-INS-0011-1']}, 403),
                                 ({'period': '2026Q2'}, 422), ({'sectionId': 'missing'}, 422),
                                 ({'evidenceVersionIds': []}, 422), ({'provider': 'fake'}, 400),
                                 ({'simulateFailure': True}, 400)]:
            with self.subTest(change=change), self.assertRaises(DomainError) as error:
                self.queue(**change)
            self.assertEqual(expected, error.exception.status)
        for actor in [service.IDENTITIES['restricted'], service.IDENTITIES['reviewer']]:
            with self.assertRaises(DomainError):
                self.cmd('ramAssistant.request', uid('RUN'), {'assessmentId': AID, 'period': '2026Q3',
                         'sectionId': self.draft()['sections'][0]['id'], 'evidenceVersionIds': [SOURCE]}, actor=actor)
        self.assertEqual(before, len(self.store.list('AssistantRun')))

    def test_unconfigured_request_is_persisted_honestly_without_model_or_draft_change(self):
        before = self.draft()
        with patch.object(ai_provider, 'configuration_status', return_value={
                'configured': False, 'missingSettings': ['AZURE_OPENAI_ENDPOINT'], 'provider': 'Azure OpenAI', 'issues': []}), \
             patch.object(ai_provider, 'get_provider', return_value=ai_provider.UnconfiguredProvider()):
            run = self.queue()
        self.assertEqual('not_configured', run['status'])
        self.assertEqual('AI_NOT_CONFIGURED', run['errorCode'])
        self.assertIsNone(run['currentProposalVersionId'])
        self.assertNotIn('execution', run)
        self.assertIsNotNone(self.store.get('AssistantManifest', run['manifestId']))
        self.assertFalse(ram_assistant.process_next(self.path, provider=self.provider))
        self.assertEqual(0, self.provider.calls)
        self.assertEqual(before, self.draft())

    def test_edit_reject_and_version_history_persist_without_touching_assessment(self):
        before = self.draft()
        run, original = self.ready()
        wording = 'Human-edited rationale; every cited passage remains available for review.'
        edited = self.cmd('ramAssistant.edit', run['id'], {'proposalVersionId': original['id'], 'wording': wording})
        version = self.store.get('AssistantProposalVersion', edited['currentProposalVersionId'])
        self.assertEqual(wording, version['proposedWording'])
        self.assertEqual(self.actor['id'], version['editedBy'])
        self.assertEqual(original, self.store.get('AssistantProposalVersion', original['id']))
        self.assertNotEqual(original['contentHash'], version['contentHash'])
        rejected = self.cmd('ramAssistant.reject', run['id'], {'proposalVersionId': version['id'], 'reason': 'Sources are insufficient for this wording.'})
        self.assertEqual('rejected', rejected['status'])
        self.assertEqual(before, self.draft())
        self.assertEqual(2, len(self.store.list('AssistantProposalVersion', IID)))
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual('rejected', self.store.get('AssistantRun', run['id'])['status'])
        self.assertEqual(version, self.store.get('AssistantProposalVersion', version['id']))
        with self.assertRaises(DomainError):
            self.accept(rejected, version)

    def test_stale_draft_or_source_keeps_proposal_and_conflict_without_applying(self):
        run, proposal = self.ready()
        self.manual_edit()
        saved = self.draft()
        conflicted = self.accept(run, proposal)
        self.assertEqual('conflicted', conflicted['status'])
        self.assertEqual('DRAFT_CHANGED', conflicted['conflictCode'])
        self.assertEqual(saved, self.draft())
        self.assertEqual(proposal, self.store.get('AssistantProposalVersion', proposal['id']))
        second, second_proposal = self.ready()
        self.correct_source()
        conflicted = self.accept(second, second_proposal)
        self.assertEqual('SOURCE_CORRECTED', conflicted['conflictCode'])
        self.assertEqual(saved, self.draft())
        self.assertEqual(second_proposal, self.store.get('AssistantProposalVersion', second_proposal['id']))

    def test_explicit_older_source_is_valid_until_a_later_correction(self):
        self.correct_source()
        run, proposal = self.ready()
        manifest = self.store.get('AssistantManifest', run['manifestId'])
        self.assertEqual(SOURCE, manifest['evidence'][0]['id'])
        self.assertNotEqual(SOURCE, manifest['evidence'][0]['documentCurrentVersionId'])
        self.assertEqual('accepted', self.accept(run, proposal)['status'])

    def test_changed_context_during_call_preserves_a_validated_but_conflicted_proposal(self):
        self.provider = TestProvider(callback=lambda _manifest: self.manual_edit(1))
        run = self.queue()
        ram_assistant.process_next(self.path, provider=self.provider)
        current = self.store.get('AssistantRun', run['id'])
        self.assertEqual('conflicted', current['status'])
        self.assertIsNotNone(current['currentProposalVersionId'])
        self.assertEqual('Human wording saved after the proposal request.', self.draft()['sections'][1]['rationale'])
        self.assertNotEqual(self.store.get('AssistantProposalVersion', current['currentProposalVersionId'])['proposedWording'],
                            self.draft()['sections'][0]['rationale'])

    def test_permission_revocation_before_or_during_generation_drops_usable_output(self):
        original_actor = copy.deepcopy(service.IDENTITIES['officer'])
        run = self.queue()
        service.IDENTITIES['officer'] = {**original_actor, 'institutions': ['INS-0011']}
        ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual(0, self.provider.calls)
        self.assertEqual('FORBIDDEN', self.store.get('AssistantRun', run['id'])['errorCode'])
        service.IDENTITIES['officer'] = original_actor
        self.provider = TestProvider(callback=lambda _m: service.IDENTITIES.update({
            'officer': {**original_actor, 'role': 'reviewer'}}))
        during = self.queue()
        ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual('FORBIDDEN', self.store.get('AssistantRun', during['id'])['errorCode'])
        self.assertFalse(self.store.list('AssistantProposalVersion', IID))

    def test_provider_failure_timeout_or_invalid_shape_preserves_assessment_and_sanitizes_error(self):
        before = self.draft()
        for error in [RuntimeError('secret-provider-detail must not persist'), TimeoutError('secret timeout')]:
            class BrokenProvider(TestProvider):
                def generate(inner, manifest):
                    raise error
            self.provider = BrokenProvider()
            run = self.queue()
            ram_assistant.process_next(self.path, provider=self.provider)
            failed = self.store.get('AssistantRun', run['id'])
            self.assertEqual('failed', failed['status'])
            self.assertNotIn('secret', str(failed))
            self.assertEqual('PROVIDER_TIMEOUT' if isinstance(error, TimeoutError) else 'PROVIDER_FAILURE', failed['errorCode'])
        class InvalidShape(TestProvider):
            def generate(inner, manifest):
                return {'proposedWording': 'Missing the required source schema.'}
        self.provider = InvalidShape()
        run = self.queue()
        ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual('INVALID_OUTPUT', self.store.get('AssistantRun', run['id'])['errorCode'])
        self.assertEqual(before, self.draft())

    def test_safe_provider_access_diagnostics_survive_without_any_raw_exception_text(self):
        before = self.draft()
        for code in ('AI_ACCESS_DENIED', 'AI_AUTHENTICATION_FAILED', 'AI_DEPLOYMENT_UNAVAILABLE',
                     'AI_RATE_LIMITED', 'AI_CONNECTION_FAILED', 'AI_TIMEOUT', 'AI_INVALID_OUTPUT', 'AI_PROVIDER_FAILURE'):
            class AccessFailure(TestProvider):
                def generate(inner, manifest):
                    raise DomainError(503, code, 'secret-body-token-endpoint must never be persisted')
            self.provider = AccessFailure()
            run = self.queue()
            ram_assistant.process_next(self.path, provider=self.provider)
            result = self.store.get('AssistantRun', run['id'])
            self.assertEqual(code, result['errorCode'])
            self.assertEqual(ram_assistant.PROVIDER_ERRORS[code], result['error'])
            self.assertNotIn('secret-body-token-endpoint', str(result))
        self.assertEqual(before, self.draft())

    def test_queued_request_cannot_silently_switch_the_approved_model_configuration(self):
        run = self.queue()
        different = TestProvider()
        different.model_id = 'different-model-after-restart'
        ram_assistant.process_next(self.path, provider=different)
        self.assertEqual(0, different.calls)
        result = self.store.get('AssistantRun', run['id'])
        self.assertEqual('PROVIDER_CONFIGURATION_CHANGED', result['errorCode'])
        self.assertIsNone(result['currentProposalVersionId'])
        self.assertNotIn('execution', result)

    def test_endpoint_or_api_binding_change_cannot_reuse_a_queued_deployment_name(self):
        self.provider.configuration_id = 'a' * 64
        run = self.queue()
        manifest = self.store.get('AssistantManifest', run['manifestId'])
        self.assertEqual('a' * 64, manifest['providerConfigurationId'])
        self.assertEqual('a' * 64, run['providerConfigurationId'])
        different_endpoint = TestProvider()
        different_endpoint.configuration_id = 'b' * 64
        self.assertEqual(self.provider.model_id, different_endpoint.model_id)
        self.assertEqual(self.provider.provider_id, different_endpoint.provider_id)
        ram_assistant.process_next(self.path, provider=different_endpoint)
        result = self.store.get('AssistantRun', run['id'])
        self.assertEqual('PROVIDER_CONFIGURATION_CHANGED', result['errorCode'])
        self.assertEqual(0, different_endpoint.calls)
        self.assertNotIn('execution', result)

        # A queued record from before configuration binding also needs a fresh
        # request when a real provider now reports an explicit resource binding.
        self.provider = TestProvider()
        old = self.queue()
        provider_with_binding = TestProvider()
        provider_with_binding.configuration_id = 'c' * 64
        ram_assistant.process_next(self.path, provider=provider_with_binding)
        self.assertEqual('PROVIDER_CONFIGURATION_CHANGED', self.store.get('AssistantRun', old['id'])['errorCode'])
        self.assertEqual(0, provider_with_binding.calls)

        self.provider = provider_with_binding
        current, proposal = self.ready()
        self.assertEqual('c' * 64, current['providerConfigurationId'])
        self.assertEqual('accepted', self.accept(current, proposal)['status'])

    def test_evidence_period_is_enforced_and_line_numbers_follow_actual_splitlines(self):
        imported = self.cmd('evidence.import', uid('IMPORT'), {'items': [{
            'documentId': 'EVDOC-other-period', 'title': 'Earlier reporting-period source', 'sourceOwner': 'Synthetic team',
            'period': '2026Q2', 'receivedDate': '2026-07-01', 'version': '1', 'content': 'Earlier period\nSecond line.'}]})
        version = next(v for v in self.store.list('EvidenceVersion', IID) if v['documentId'] == 'EVDOC-other-period')
        with self.assertRaises(DomainError) as error:
            self.queue(evidenceVersionIds=[version['id']])
        self.assertEqual('CONTEXT_MISMATCH', error.exception.code)
        self.cmd('evidence.import', uid('IMPORT'), {'items': [{
            'documentId': 'EVDOC-line-ending', 'title': 'Source with preserved logical lines', 'sourceOwner': 'Synthetic team',
            'period': '2026Q3', 'receivedDate': '2026-10-01', 'version': '1', 'content': 'First\rSecond\u2028Third'}]})
        version = next(v for v in self.store.list('EvidenceVersion', IID) if v['documentId'] == 'EVDOC-line-ending')
        run = self.queue(evidenceVersionIds=[version['id']])
        manifest = self.store.get('AssistantManifest', run['manifestId'])
        validated = ram_assistant.validate_output(self.store, self.actor, manifest, {
            'proposedWording': 'Human review must inspect the cited logical source lines.',
            'citations': [{'versionId': version['id'], 'startLine': 2, 'endLine': 3, 'quote': 'Second\nThird'}], 'evidenceGaps': []})
        self.assertEqual('Second\nThird', validated['citations'][0]['quote'])

    def test_provider_call_has_no_database_write_lock_and_cancelled_run_cannot_complete(self):
        run_id = [None]
        def callback(_manifest):
            other = sqlite3.connect(str(self.path), timeout=1, isolation_level=None)
            other.execute('BEGIN IMMEDIATE')
            other.execute('ROLLBACK')
            other.close()
            self.cmd('ramAssistant.cancel', run_id[0], {})
        self.provider = TestProvider(callback=callback)
        before = self.draft()
        run = self.queue()
        run_id[0] = run['id']
        ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual('cancelled', self.store.get('AssistantRun', run['id'])['status'])
        self.assertNotIn('execution', self.store.get('AssistantRun', run['id']))
        self.assertFalse(self.store.list('AssistantProposalVersion', IID))
        self.assertEqual(before, self.draft())

    def test_execution_latency_and_reported_usage_survive_accept_retry_and_restart(self):
        class MeteredProvider(TestProvider):
            execution_metadata = {
                'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21',
                'resolvedModel': 'gpt-4.1-2025-04-14',
                'usage': {'prompt_tokens': 120, 'completion_tokens': 30, 'total_tokens': 150,
                          'unknown_detail': 'secret-not-to-persist'},
                'endpoint': 'https://secret-not-to-persist.example', 'headers': {'api-key': 'secret-not-to-persist'},
                'elapsedMs': 'untrusted-provider-value',
            }
        self.provider = MeteredProvider()
        run = self.queue()
        self.assertNotIn('execution', run)
        with patch.object(ram_assistant, 'monotonic', side_effect=[100.0, 100.125]):
            ram_assistant.process_next(self.path, provider=self.provider)
        run = self.store.get('AssistantRun', run['id'])
        expected = {'elapsedMs': 125, 'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21',
                    'resolvedModel': 'gpt-4.1-2025-04-14',
                    'usage': {'prompt_tokens': 120, 'completion_tokens': 30, 'total_tokens': 150}}
        self.assertEqual('ready', run['status'])
        self.assertEqual(expected, run['execution'])
        self.assertNotIn('secret-not-to-persist', str(run))
        proposal = self.store.get('AssistantProposalVersion', run['currentProposalVersionId'])
        before = self.draft()
        accepted = self.accept(run, proposal)
        self.assertEqual(expected, accepted['execution'])
        self.assertEqual(accepted, self.accept(accepted, proposal))
        self.assertEqual(before['revision'] + 1, self.draft()['revision'])
        self.assertEqual(1, len(self.store.list('AssistantDecision', IID)))
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual(expected, self.store.get('AssistantRun', run['id'])['execution'])
        self.assertNotIn('execution', proposal)

    def test_failed_and_invalid_proposals_keep_measured_execution_without_changing_ram(self):
        before = self.draft()
        for invalid_output in (False, True):
            class MeteredFailure(TestProvider):
                execution_metadata = {'apiFamily': 'chat_completions', 'apiVersion': 'v1',
                                      'usage': {'prompt_tokens': 5, 'completion_tokens': 0, 'total_tokens': 5}}

                def generate(inner, manifest):
                    if invalid_output:
                        return {'proposedWording': 'Missing required citations and gaps.'}
                    raise DomainError(503, 'AI_ACCESS_DENIED', 'secret-provider-response must not persist')
            self.provider = MeteredFailure()
            run = self.queue()
            with patch.object(ram_assistant, 'monotonic', side_effect=[200.0, 201.5]):
                ram_assistant.process_next(self.path, provider=self.provider)
            failed = self.store.get('AssistantRun', run['id'])
            self.assertEqual('failed', failed['status'])
            self.assertEqual('INVALID_OUTPUT' if invalid_output else 'AI_ACCESS_DENIED', failed['errorCode'])
            self.assertEqual({'elapsedMs': 1500, 'apiFamily': 'chat_completions', 'apiVersion': 'v1',
                              'usage': {'prompt_tokens': 5, 'completion_tokens': 0, 'total_tokens': 5}}, failed['execution'])
            self.assertNotIn('secret-provider-response', str(failed))
            self.assertIsNone(failed['currentProposalVersionId'])
        self.assertEqual(before, self.draft())

    def test_execution_metadata_rejects_unsafe_values_and_never_invents_missing_usage(self):
        class UnsafeMetadata(TestProvider):
            execution_metadata = {'apiFamily': 'https://private.example', 'apiVersion': '2026-02-30',
                                  'resolvedModel': 'sk-secret-value',
                                  'usage': {'prompt_tokens': True, 'completion_tokens': -1, 'total_tokens': 2147483648,
                                            'arbitrary': 'secret-value'},
                                  'arbitrary': {'key': 'secret-value'}}
        self.provider = UnsafeMetadata()
        run = self.queue()
        with patch.object(ram_assistant, 'monotonic', side_effect=[10.0, 10.05]):
            ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual({'elapsedMs': 50}, self.store.get('AssistantRun', run['id'])['execution'])

        class PartialMetadata(TestProvider):
            execution_metadata = {'apiFamily': 'chat_completions', 'apiVersion': '2025-04-01-preview',
                                  'resolvedModel': 'https://private.example/model',
                                  'usage': {'prompt_tokens': 0, 'completion_tokens': False}}
        self.provider = PartialMetadata()
        run = self.queue()
        with patch.object(ram_assistant, 'monotonic', side_effect=[20.0, 20.001]):
            ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual({'elapsedMs': 1, 'apiFamily': 'chat_completions', 'apiVersion': '2025-04-01-preview',
                          'usage': {'prompt_tokens': 0}}, self.store.get('AssistantRun', run['id'])['execution'])

        class BrokenMetadata(TestProvider):
            @property
            def execution_metadata(inner):
                raise RuntimeError('metadata-secret must not break terminal persistence')
        self.provider = BrokenMetadata()
        run = self.queue()
        with patch.object(ram_assistant, 'monotonic', side_effect=[30.0, 30.001]):
            ram_assistant.process_next(self.path, provider=self.provider)
        self.assertEqual({'elapsedMs': 1}, self.store.get('AssistantRun', run['id'])['execution'])

    def test_duplicate_acceptance_same_or_new_key_never_creates_duplicate_revision(self):
        run, proposal = self.ready()
        before = self.draft()
        payload = {'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash']}
        first = self.cmd('ramAssistant.accept', run['id'], payload, revision=run['revision'], key='accept-original-key')
        retry = self.cmd('ramAssistant.accept', run['id'], payload, revision=run['revision'], key='accept-original-key')
        fresh_key = self.cmd('ramAssistant.accept', run['id'], payload, key='accept-new-retry-key')
        self.assertEqual(first, retry)
        self.assertEqual(first, fresh_key)
        self.assertEqual(before['revision'] + 1, self.draft()['revision'])
        self.assertEqual(1, len(self.store.list('AssistantDecision', IID)))
        self.assertEqual(1, self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='ramAssistant.accepted'").fetchone()[0])

    def test_competing_acceptance_has_one_effect_and_restart_retains_exact_result(self):
        run, proposal = self.ready()
        before = self.draft()
        barrier, results = threading.Barrier(2), []
        def accept_worker():
            store = Store(self.path)
            try:
                barrier.wait()
                result = service.command(store, self.actor, {'command': 'ramAssistant.accept', 'resourceId': run['id'],
                    'institutionId': IID, 'payload': {'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash']}},
                    run['revision'], 'concurrent-same-key')
                results.append(result['status'])
            finally:
                store.close()
        threads = [threading.Thread(target=accept_worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(10)
        self.assertEqual(['accepted', 'accepted'], sorted(results))
        self.assertEqual(before['revision'] + 1, self.draft()['revision'])
        self.store.close()
        self.store = service.initialize(self.path)
        self.assertEqual('accepted', self.store.get('AssistantRun', run['id'])['status'])
        self.assertEqual(proposal['id'], self.store.list('AssistantDecision', IID)[0]['proposalVersionId'])
        with self.assertRaises(DomainError):
            self.cmd('ramAssistant.accept', run['id'], {'proposalVersionId': proposal['id'], 'proposalHash': proposal['contentHash']},
                     actor=service.IDENTITIES['reviewer'], revision=run['revision'], key='concurrent-same-key')

    def test_interrupted_run_is_honest_failure_and_workspace_does_not_leak_other_assessments(self):
        run = self.queue()
        self.store.save('AssistantRun', run['id'], {**run, 'status': 'running'})
        ram_assistant.recover_interrupted(self.store)
        self.assertEqual('WORKER_INTERRUPTED', self.store.get('AssistantRun', run['id'])['errorCode'])
        self.assertFalse(ram_assistant.process_next(self.path, provider=self.provider))
        visible = service.workspace(self.store, self.actor, {'institution': IID, 'period': '2026Q3', 'assessment': AID})
        self.assertEqual([run['id']], [r['id'] for r in visible['ramAssistant']['runs']])
        other_period = service.workspace(self.store, self.actor, {'institution': IID, 'period': '2026Q2'})
        self.assertFalse(other_period['ramAssistant']['runs'])
        self.assertFalse(other_period['resources']['AssistantManifest'])


if __name__ == '__main__':
    unittest.main()
