"""Mocked Azure tool-loop contracts; no account, token or live model is used."""
import copy
import json
import unittest
from unittest.mock import patch

from app.backend import assistant_tools
from app.backend.ai_tool_provider import BoundedAzureProvider
from app.backend.core import DomainError

CONFIG = {'AZURE_OPENAI_ENDPOINT': 'https://synthetic-test.openai.azure.com',
          'AZURE_OPENAI_DEPLOYMENT': 'approved-test-deployment', 'AZURE_OPENAI_API_VERSION': 'v1',
          'AZURE_OPENAI_API_KEY': 'fake-test-only'}
MANIFEST = {'assessmentId': 'ASM-TEST', 'period': '2026Q3', 'section': {'id': 'SEC-TEST', 'rationale': 'Human wording'},
            'evidence': [{'id': 'EV-TEST', 'title': 'Synthetic source', 'content': 'Credit documentation requires verification.',
                          'contentHash': 'test-hash', 'qualityStatus': 'unverified', 'period': '2026Q3'}],
            'observations': [], 'approvedBaseline': {'versionId': 'ASV-TEST', 'section': {'id': 'SEC-TEST'}},
            'methodology': {'templateVersion': 'synthetic-ram/v1'}, 'indicatorCalculations': []}
PROPOSAL = {'proposedWording': 'The working paper requires credit documentation verification.',
            'citations': [{'versionId': 'EV-TEST', 'startLine': 1, 'endLine': 1,
                          'quote': MANIFEST['evidence'][0]['content']}], 'evidenceGaps': ['Independent verification is missing.']}


def tool_response(name='read_evidence_version', arguments=None, call_id='call_1'):
    return {'choices': [{'finish_reason': 'tool_calls', 'message': {'tool_calls': [
        {'id': call_id, 'type': 'function', 'function': {'name': name,
          'arguments': json.dumps({'versionId': 'EV-TEST'} if arguments is None else arguments)}}]}}],
        'usage': {'prompt_tokens': 20, 'completion_tokens': 5, 'total_tokens': 25}}


def final_response():
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(PROPOSAL)}}],
            'usage': {'prompt_tokens': 30, 'completion_tokens': 20, 'total_tokens': 50}}


class BoundedAzureProviderTests(unittest.TestCase):
    def provider(self, responses):
        payloads, executions = [], []
        iterator = iter(responses)
        def transport(url, raw, headers, timeout):
            payloads.append(json.loads(raw))
            return next(iterator)
        def executor(name, arguments):
            result = assistant_tools.execute(MANIFEST, name, arguments)
            executions.append({'name': name, 'arguments': arguments, 'result': result})
            return result
        return BoundedAzureProvider(CONFIG, transport=transport), payloads, executions, executor

    def test_model_selects_scoped_read_tools_then_returns_the_shared_proposal_contract(self):
        provider, payloads, executions, executor = self.provider([
            tool_response(), tool_response('get_approved_assessment', {}, 'call_2'), final_response()])
        self.assertEqual(PROPOSAL, provider.generate(copy.deepcopy(MANIFEST), tool_executor=executor))
        self.assertEqual(['read_evidence_version', 'get_approved_assessment'], [e['name'] for e in executions])
        first_input = json.loads(payloads[0]['messages'][1]['content'])
        self.assertNotIn('lines', first_input['selectedEvidence'][0])
        self.assertNotIn('content', first_input['selectedEvidence'][0])
        self.assertNotIn('approvedBaseline', first_input)
        supplied = [m for m in payloads[-1]['messages'] if m['role'] == 'tool']
        self.assertEqual(MANIFEST['evidence'][0]['content'], json.loads(supplied[0]['content'])['lines'][0]['text'])
        self.assertEqual({'prompt_tokens': 70, 'completion_tokens': 30, 'total_tokens': 100}, provider.execution_metadata['usage'])
        self.assertEqual(3, provider.execution_metadata['modelRequests'])
        self.assertEqual(2, provider.execution_metadata['toolCalls'])
        self.assertTrue(provider.execution_metadata['usageComplete'])
        names = {t['function']['name'] for t in payloads[0]['tools']}
        self.assertEqual({'search_evidence', 'read_evidence_version', 'get_approved_assessment', 'get_methodology_version', 'calculate_indicator'}, names)

    def test_final_bounded_turn_is_reserved_for_grounded_synthesis(self):
        payloads = []
        reads = []
        def transport(url, raw, headers, timeout):
            payload = json.loads(raw); payloads.append(payload)
            if len(payloads) == 1: return tool_response('get_approved_assessment', {}, 'baseline')
            if len(payloads) == 2: return tool_response('search_evidence', {'query':'documentation'}, 'search')
            if len(payloads) == 3: return tool_response(call_id='source')
            return final_response() if payload['tool_choice'] == 'none' else tool_response('get_methodology_version', {}, 'extra')
        def executor(name, arguments):
            reads.append(name)
            return assistant_tools.execute(MANIFEST, name, arguments)
        provider = BoundedAzureProvider(CONFIG, transport=transport)
        self.assertEqual(PROPOSAL, provider.generate(copy.deepcopy(MANIFEST), tool_executor=executor))
        self.assertEqual(4, len(payloads)); self.assertEqual('none', payloads[-1]['tool_choice'])
        self.assertEqual(['get_approved_assessment','search_evidence','read_evidence_version'], reads)
        self.assertEqual(4, provider.execution_metadata['modelRequests']);self.assertEqual(3, provider.execution_metadata['toolCalls'])
        self.assertTrue(any(m['role']=='tool' for m in payloads[-1]['messages']))

    def test_unknown_tools_cross_scope_and_extra_arguments_never_broaden_retrieval(self):
        cases = [(tool_response('approve_assessment', {}), 'AI_INVALID_TOOL'),
                 (tool_response(arguments={'versionId': 'EV-UNSELECTED'}), 'FORBIDDEN'),
                 (tool_response(arguments={'versionId': 'EV-TEST', 'institutionId': 'INS-OTHER'}), 'AI_INVALID_TOOL')]
        for response, code in cases:
            provider, payloads, executions, executor = self.provider([response])
            with self.subTest(code=code), self.assertRaises(DomainError) as raised:
                provider.generate(MANIFEST, tool_executor=executor)
            self.assertEqual(code, raised.exception.code)
            self.assertEqual([], executions)
            self.assertEqual(1, len(payloads))

    def test_repeated_tool_loops_stop_at_configured_model_and_tool_budgets(self):
        provider, payloads, _, executor = self.provider([tool_response(call_id='call_' + str(i)) for i in range(5)])
        with self.assertRaises(DomainError) as raised:
            provider.generate(MANIFEST, tool_executor=executor)
        self.assertEqual('AI_BUDGET_EXCEEDED', raised.exception.code)
        self.assertEqual(assistant_tools.LIMITS['maxModelCalls'], len(payloads))

    def test_a_final_citation_requires_an_actual_authorized_source_read(self):
        provider, _, executions, executor = self.provider([final_response()])
        with self.assertRaises(DomainError) as raised:
            provider.generate(MANIFEST, tool_executor=executor)
        self.assertEqual('AI_INVALID_TOOL', raised.exception.code)
        self.assertEqual([], executions)

    def test_duplicate_tool_ids_and_malformed_json_fail_without_a_second_execution(self):
        duplicate = tool_response(call_id='same_call')
        malformed = tool_response(); malformed['choices'][0]['message']['tool_calls'][0]['function']['arguments'] = '{bad json'
        for responses, expected_executions in [([duplicate, duplicate], 1), ([malformed], 0)]:
            provider, _, executions, executor = self.provider(responses)
            with self.subTest(expected=expected_executions), self.assertRaises(DomainError) as raised:
                provider.generate(MANIFEST, tool_executor=executor)
            self.assertEqual('AI_INVALID_TOOL', raised.exception.code)
            self.assertEqual(expected_executions, len(executions))

    def test_reported_token_overrun_or_elapsed_deadline_stops_before_tool_retrieval(self):
        excess = tool_response(); excess['usage']['completion_tokens'] = assistant_tools.LIMITS['maxCompletionTokens'] + 1
        provider, payloads, executions, executor = self.provider([excess])
        with self.assertRaises(DomainError) as raised:
            provider.generate(MANIFEST, tool_executor=executor)
        self.assertEqual('AI_BUDGET_EXCEEDED', raised.exception.code)
        self.assertEqual([], executions)
        self.assertEqual(1, len(payloads))
        provider, payloads, executions, executor = self.provider([tool_response()])
        with patch('app.backend.ai_tool_provider.monotonic', side_effect=[0, 0, 61]), self.assertRaises(DomainError) as raised:
            provider.generate(MANIFEST, tool_executor=executor)
        self.assertEqual('AI_TIMEOUT', raised.exception.code)
        self.assertEqual([], executions)
        self.assertEqual(1, len(payloads))


if __name__ == '__main__':
    unittest.main()
