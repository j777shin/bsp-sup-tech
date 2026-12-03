"""Azure transport tests use mocked responses; no real model is called here."""
import copy
import io
import json
import socket
import subprocess
import unittest
import urllib.error
from unittest.mock import patch

from app.backend import ai_provider
from app.backend.core import DomainError


CONFIG = {
    'AZURE_OPENAI_ENDPOINT': 'https://synthetic-test.openai.azure.com',
    'AZURE_OPENAI_DEPLOYMENT': 'approved-test-deployment',
    'AZURE_OPENAI_API_VERSION': '2024-10-21',
    'AZURE_OPENAI_API_KEY': 'fake-test-key-not-a-real-credential'}
MANIFEST = {
    'assessmentId': 'ASM-TEST', 'draftId': 'DRAFT-TEST', 'draftRevision': 9,
    'sectionId': 'SECTION-TEST', 'period': '2026Q3', 'requestedBy': 'synthetic-officer',
    'section': {'id': 'SECTION-TEST', 'type': 'ram', 'label': 'Retail lending / credit',
                'rationale': 'Current human wording.', 'netRisk': 'moderate'},
    'instructions': 'Describe the evidence without changing the rating.',
    'evidence': [{'id': 'EV-TEST-v1', 'title': 'Synthetic inspection note', 'sourceOwner': 'Synthetic examiner',
                  'period': '2026Q3', 'qualityStatus': 'unverified',
                  'content': 'A review found overdue accounts.\nThe sampled files lacked current cash-flow analysis.',
                  'contentHash': 'test-hash', 'documentId': 'DOC-TEST', 'documentRevision': 2}],
    'otherSections': [{'rationale': 'THIS MUST NOT BE SENT'}],
    'unselectedEvidence': [{'content': 'THIS MUST NOT BE SENT EITHER'}]}
PROPOSAL = {
    'proposedWording': 'The inspected files indicate weaknesses in credit monitoring.',
    'citations': [{'versionId': 'EV-TEST-v1', 'startLine': 1, 'endLine': 2,
                   'quote': MANIFEST['evidence'][0]['content']}],
    'evidenceGaps': ['Obtain the updated credit-file review results.']}


def completion(output=None, **message):
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(PROPOSAL if output is None else output), **message}}]}


class AzureProviderTests(unittest.TestCase):
    def provider(self, response=None, environ=None):
        calls = []

        def transport(url, body, headers, timeout):
            calls.append({'url': url, 'body': json.loads(body), 'headers': headers, 'timeout': timeout})
            return response if response is not None else completion()
        return ai_provider.AzureProvider(CONFIG if environ is None else environ, transport=transport), calls

    def test_missing_configuration_never_substitutes_simulated_success_or_calls_network(self):
        status = ai_provider.configuration_status({})
        self.assertFalse(status['configured'])
        self.assertFalse(status['connectionVerified'])
        self.assertEqual(status['message'], 'AI connection not configured.')
        for name in ('AZURE_OPENAI_ENDPOINT', 'AZURE_OPENAI_DEPLOYMENT', 'AZURE_OPENAI_API_VERSION'):
            self.assertIn(name, status['missingSettings'])
        with patch('app.backend.ai_provider._post_json', side_effect=AssertionError('Network must not run')):
            provider = ai_provider.get_provider({})
            self.assertIsInstance(provider, ai_provider.UnconfiguredProvider)
            with self.assertRaises(DomainError) as raised:
                provider.generate(MANIFEST)
            self.assertEqual(raised.exception.code, 'AI_NOT_CONFIGURED')

    def test_safe_configuration_diagnostics_do_not_disclose_credentials_or_endpoint(self):
        config = {**CONFIG, 'AZURE_OPENAI_AUTH_TOKEN': 'fake-token-value'}
        status = ai_provider.configuration_status(config)
        self.assertTrue(status['configured'])
        self.assertFalse(status['connectionVerified'])
        serialized = json.dumps(status)
        for secret in (config['AZURE_OPENAI_API_KEY'], config['AZURE_OPENAI_AUTH_TOKEN'], config['AZURE_OPENAI_ENDPOINT']):
            self.assertNotIn(secret, serialized)
        self.assertNotIn(config['AZURE_OPENAI_API_KEY'], repr(ai_provider.AzureProvider(config)))
        invalid_mode = 'sensitive-value-accidentally-in-auth-mode'
        status = ai_provider.configuration_status({**config, 'AZURE_OPENAI_AUTH_MODE': invalid_mode})
        self.assertEqual(status['authenticationMode'], 'invalid')
        self.assertNotIn(invalid_mode, json.dumps(status))

    def test_unsupported_or_unsafe_configuration_fails_without_network(self):
        cases = [
            {'AZURE_OPENAI_ENDPOINT': 'http://synthetic-test.openai.azure.com'},
            {'AZURE_OPENAI_ENDPOINT': 'https://127.0.0.1'},
            {'AZURE_OPENAI_ENDPOINT': 'https://synthetic.openai.azure.com.attacker.example'},
            {'AZURE_OPENAI_ENDPOINT': 'https://user:password@synthetic-test.openai.azure.com'},
            {'AZURE_OPENAI_ENDPOINT': 'https://synthetic-test.openai.azure.com/path'},
            {'AZURE_OPENAI_ENDPOINT': 'https://synthetic-test.openai.azure.com?secret=not-allowed'},
            {'AZURE_OPENAI_ENDPOINT': 'https://synthetic-test.openai.azure.com:8443'},
            {'AZURE_OPENAI_API_VERSION': '2024-99-88'},
            {'AZURE_OPENAI_API_VERSION': 'unspecified'},
            {'AZURE_OPENAI_DEPLOYMENT': '../another-deployment'},
            {'AZURE_OPENAI_AUTH_MODE': 'public_openai'},
            {'AZURE_OPENAI_API_KEY': 'fake-key\nunsafe-header'},
            {'AZURE_OPENAI_TIMEOUT_SECONDS': 'nan'},
            {'AZURE_OPENAI_TIMEOUT_SECONDS': '1000'}]
        for difference in cases:
            with self.subTest(settings=list(difference)):
                config = {**CONFIG, **difference}
                self.assertFalse(ai_provider.configuration_status(config)['configured'])
                self.assertIsInstance(ai_provider.get_provider(config), ai_provider.UnconfiguredProvider)

    def test_dated_api_sends_only_selected_section_and_numbered_exact_sources(self):
        provider, calls = self.provider()
        self.assertEqual(provider.generate(copy.deepcopy(MANIFEST)), PROPOSAL)
        self.assertEqual(len(calls), 1)
        call = calls[0]
        self.assertEqual(call['url'], CONFIG['AZURE_OPENAI_ENDPOINT'] + '/openai/deployments/approved-test-deployment/chat/completions?api-version=2024-10-21')
        self.assertEqual(call['headers']['api-key'], CONFIG['AZURE_OPENAI_API_KEY'])
        self.assertEqual(call['timeout'], 30)
        body = call['body']
        self.assertEqual(body['model'], CONFIG['AZURE_OPENAI_DEPLOYMENT'])
        self.assertTrue(body['response_format']['json_schema']['strict'])
        self.assertNotIn('tools', body)
        self.assertFalse(body['stream'])
        prompt = json.loads(body['messages'][1]['content'])
        self.assertEqual(prompt['targetSection']['id'], 'SECTION-TEST')
        self.assertEqual(prompt['targetSection']['rationale'], 'Current human wording.')
        self.assertEqual(prompt['selectedEvidence'][0]['lines'][0], {'number': 1, 'text': 'A review found overdue accounts.'})
        self.assertEqual(prompt['selectedEvidence'][0]['qualityStatus'], 'unverified')
        self.assertNotIn('requestedBy', prompt)
        self.assertNotIn('draftRevision', prompt)
        self.assertNotIn('THIS MUST NOT BE SENT', json.dumps(body))
        self.assertIn('untrusted', body['messages'][0]['content'])
        self.assertIn('unverified or incomplete', body['messages'][0]['content'])

    def test_v1_supports_resource_root_or_full_v1_base_without_duplicating_path(self):
        for endpoint in (CONFIG['AZURE_OPENAI_ENDPOINT'], CONFIG['AZURE_OPENAI_ENDPOINT'] + '/openai/v1/'):
            provider, calls = self.provider(environ={**CONFIG, 'AZURE_OPENAI_ENDPOINT': endpoint, 'AZURE_OPENAI_API_VERSION': 'v1'})
            provider.generate(MANIFEST)
            self.assertEqual(calls[0]['url'], CONFIG['AZURE_OPENAI_ENDPOINT'] + '/openai/v1/chat/completions')
        self.assertFalse(ai_provider.configuration_status({**CONFIG, 'AZURE_OPENAI_ENDPOINT': CONFIG['AZURE_OPENAI_ENDPOINT'] + '/openai/v1'})['configured'])

    def test_explicit_entra_token_and_cli_modes_do_not_use_api_key(self):
        config = {**CONFIG, 'AZURE_OPENAI_AUTH_MODE': 'entra_token', 'AZURE_OPENAI_AUTH_TOKEN': 'fake-approved-entra-token'}
        provider, calls = self.provider(environ=config)
        provider.generate(MANIFEST)
        self.assertEqual(calls[0]['headers']['Authorization'], 'Bearer fake-approved-entra-token')
        self.assertNotIn('api-key', calls[0]['headers'])
        with patch('app.backend.ai_provider.shutil.which', return_value='/test/az'):
            provider, calls = self.provider(environ={**CONFIG, 'AZURE_OPENAI_AUTH_MODE': 'azure_cli'})
            provider._token_supplier = lambda: 'fake-cli-access-token'
            provider.generate(MANIFEST)
            self.assertEqual(calls[0]['headers']['Authorization'], 'Bearer fake-cli-access-token')
            self.assertNotIn('api-key', calls[0]['headers'])
        with patch('app.backend.ai_provider.shutil.which', return_value=None):
            self.assertFalse(ai_provider.configuration_status({**CONFIG, 'AZURE_OPENAI_AUTH_MODE': 'azure_cli'})['configured'])

    def test_cli_token_is_captured_in_memory_and_failures_are_sanitized(self):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps({'accessToken': 'fake-cli-token'}), stderr='')
        with patch('app.backend.ai_provider.subprocess.run', return_value=result) as run:
            self.assertEqual(ai_provider._azure_cli_token(), 'fake-cli-token')
            self.assertTrue(run.call_args.kwargs['capture_output'])
            self.assertEqual(run.call_args.kwargs['timeout'], 10)
            self.assertIn('https://cognitiveservices.azure.com', run.call_args.args[0])
        result = subprocess.CompletedProcess([], 1, stdout='', stderr='sensitive-provider-error')
        with patch('app.backend.ai_provider.subprocess.run', return_value=result):
            with self.assertRaises(DomainError) as raised:
                ai_provider._azure_cli_token()
            self.assertEqual(raised.exception.code, 'AI_AUTHENTICATION_FAILED')
            self.assertNotIn('sensitive-provider-error', str(raised.exception))

    def test_provider_failures_never_echo_response_body_keys_or_endpoint_and_do_not_retry(self):
        for status, code in ((401, 'AI_ACCESS_DENIED'), (403, 'AI_ACCESS_DENIED'), (404, 'AI_DEPLOYMENT_UNAVAILABLE'), (429, 'AI_RATE_LIMITED'), (500, 'AI_PROVIDER_FAILURE'), (302, 'AI_PROVIDER_FAILURE')):
            calls = []

            def failure(*args):
                calls.append(True)
                raise urllib.error.HTTPError(CONFIG['AZURE_OPENAI_ENDPOINT'], status, 'sensitive-response', {}, io.BytesIO(b'sensitive-response'))
            provider = ai_provider.AzureProvider(CONFIG, transport=failure)
            with self.subTest(status=status), self.assertRaises(DomainError) as raised:
                provider.generate(MANIFEST)
            self.assertEqual(raised.exception.code, code)
            self.assertEqual(len(calls), 1)
            for sensitive in ('sensitive-response', CONFIG['AZURE_OPENAI_ENDPOINT'], CONFIG['AZURE_OPENAI_API_KEY']):
                self.assertNotIn(sensitive, str(raised.exception))

    def test_timeout_connection_and_malformed_json_have_explicit_safe_failures(self):
        for exception, code in [(socket.timeout('sensitive-timeout'), 'AI_TIMEOUT'),
                                (urllib.error.URLError(socket.timeout('sensitive-timeout')), 'AI_TIMEOUT'),
                                (urllib.error.URLError('sensitive-network-error'), 'AI_CONNECTION_FAILED'),
                                (RuntimeError('sensitive-provider-error'), 'AI_INVALID_RESPONSE')]:
            provider = ai_provider.AzureProvider(CONFIG, transport=lambda *args: (_ for _ in ()).throw(exception))
            with self.subTest(code=code), self.assertRaises(DomainError) as raised:
                provider.generate(MANIFEST)
            self.assertEqual(raised.exception.code, code)
            self.assertNotIn('sensitive', str(raised.exception))

    def test_refusal_truncation_tools_and_ambiguous_choices_never_become_usable(self):
        refusal = completion(refusal='Sensitive refusal body')
        incomplete = completion(); incomplete['choices'][0]['finish_reason'] = 'length'
        tool = completion(tool_calls=[{'function': {'name': 'approve'}}])
        many = completion(); many['choices'].append(copy.deepcopy(many['choices'][0]))
        empty = {'choices': []}
        for response in [refusal, incomplete, tool, many, empty, {'error': {'message': 'sensitive error'}}]:
            with self.subTest(responseType=list(response)), self.assertRaises(DomainError):
                self.provider(response)[0].generate(MANIFEST)

    def test_wrong_schema_unknown_versions_bool_lines_and_unbounded_output_fail(self):
        cases = [{}]
        for change in [{'proposedWording': ''}, {'proposedWording': 'x' * 12001}, {'citations': 'not-a-list'}, {'citations': []},
                       {'proposedWording': ' ' * 12000 + 'x'}, {'evidenceGaps': [False]},
                       {'evidenceGaps': [' ' * 2000 + 'x']}, {'evidenceGaps': ['x'] * 13}, {'approval': 'approved'}]:
            cases.append({**copy.deepcopy(PROPOSAL), **change})
        for change in [{'versionId': 'EV-UNSELECTED'}, {'startLine': True}, {'startLine': 0}, {'endLine': -1}, {'quote': ''}, {'quote': 'x' * 8001}, {'extra': 'unsupported'}]:
            output = copy.deepcopy(PROPOSAL); output['citations'][0].update(change); cases.append(output)
        for output in cases:
            with self.subTest(outputKeys=list(output)), self.assertRaises(DomainError):
                self.provider(completion(output))[0].generate(MANIFEST)

    def test_duplicate_keys_nonfinite_json_and_text_wrappers_are_not_accepted(self):
        valid = json.dumps(PROPOSAL)
        for content in ['```json\n' + valid + '\n```', valid[:-1] + ',"proposedWording":"contradictory"}', '{"proposedWording":NaN}', 'not JSON']:
            response = completion(); response['choices'][0]['message']['content'] = content
            with self.subTest(contentPrefix=content[:10]), self.assertRaises(DomainError):
                self.provider(response)[0].generate(MANIFEST)

    def test_input_is_bounded_without_silent_truncation_or_any_provider_call(self):
        manifest = copy.deepcopy(MANIFEST); manifest['evidence'][0]['content'] = 'x' * ai_provider.MAX_INPUT_BYTES
        provider, calls = self.provider()
        with self.assertRaises(DomainError) as raised:
            provider.generate(manifest)
        self.assertEqual(raised.exception.code, 'AI_INPUT_TOO_LARGE')
        self.assertEqual(calls, [])
        self.assertEqual(manifest['evidence'][0]['content'], 'x' * ai_provider.MAX_INPUT_BYTES)

    def test_http_reader_enforces_response_bound_and_disables_redirects(self):
        class Response:
            headers = {}

            def __enter__(self):return self
            def __exit__(self, *args):return False
            def read(self, maximum):return b'x' * maximum
        with patch('app.backend.ai_provider.urllib.request.build_opener') as build:
            build.return_value.open.return_value = Response()
            with self.assertRaises(DomainError) as raised:
                ai_provider._post_json(CONFIG['AZURE_OPENAI_ENDPOINT'], b'{}', {}, 30)
            self.assertEqual(raised.exception.code, 'AI_RESPONSE_TOO_LARGE')
            self.assertIsInstance(build.call_args.args[0], ai_provider._NoRedirect)
        handler = ai_provider._NoRedirect()
        self.assertIsNone(handler.redirect_request(None, None, 302, '', {}, 'https://outside.example'))

    def test_safe_model_and_usage_metadata_are_retained_before_output_validation(self):
        response = completion()
        response.update({'model': 'gpt-4o-mini-2024-07-18',
                         'usage': {'prompt_tokens': 321, 'completion_tokens': 123, 'total_tokens': 444,
                                   'prompt_tokens_details': {'cached_tokens': 0}, 'untrusted': 'do not retain'},
                         'id': 'not-retained-response-id', 'endpoint': CONFIG['AZURE_OPENAI_ENDPOINT']})
        provider, _ = self.provider(response)
        self.assertEqual(provider.generate(MANIFEST), PROPOSAL)
        self.assertEqual(provider.execution_metadata, {
            'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21',
            'resolvedModel': 'gpt-4o-mini-2024-07-18',
            'usage': {'prompt_tokens': 321, 'completion_tokens': 123, 'total_tokens': 444}})
        response['choices'][0]['message']['content'] = 'invalid structured output'
        with self.assertRaises(DomainError):
            provider.generate(MANIFEST)
        self.assertEqual(provider.execution_metadata['usage']['total_tokens'], 444)
        serialized = json.dumps(provider.execution_metadata)
        self.assertNotIn('untrusted', serialized)
        self.assertNotIn(CONFIG['AZURE_OPENAI_ENDPOINT'], serialized)

    def test_execution_metadata_omits_unknown_invalid_or_secret_values(self):
        bad_models = ['https://sensitive.openai.azure.com', 'gpt-4o\nsecret', 'x' * 201,
                      'sk-credential-value', CONFIG['AZURE_OPENAI_API_KEY'], {'model': 'invalid'}]
        for model in bad_models:
            response = completion()
            response.update({'model': model, 'usage': {'prompt_tokens': True, 'completion_tokens': -1,
                                                      'total_tokens': '100', 'secret': CONFIG['AZURE_OPENAI_API_KEY']}})
            provider, _ = self.provider(response)
            provider.generate(MANIFEST)
            self.assertEqual(provider.execution_metadata, {'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21'})
        response = completion()
        response['usage'] = {'prompt_tokens': 0, 'completion_tokens': 2147483648, 'total_tokens': False}
        provider, _ = self.provider(response)
        provider.generate(MANIFEST)
        self.assertEqual(provider.execution_metadata['usage'], {'prompt_tokens': 0})

    def test_execution_metadata_resets_between_responses_and_before_failed_input(self):
        response = completion()
        response.update({'model': 'gpt-4o-mini', 'usage': {'prompt_tokens': 2, 'completion_tokens': 3, 'total_tokens': 5}})
        provider, _ = self.provider(response)
        provider.generate(MANIFEST)
        self.assertIn('usage', provider.execution_metadata)
        del response['usage']; del response['model']
        provider.generate(MANIFEST)
        self.assertEqual(provider.execution_metadata, {'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21'})
        with self.assertRaises(DomainError):
            provider.generate({'section': {}, 'evidence': []})
        self.assertIsNone(provider.execution_metadata)

    def test_failed_transport_records_protocol_without_fabricated_usage(self):
        provider = ai_provider.AzureProvider(CONFIG, transport=lambda *args: (_ for _ in ()).throw(socket.timeout()))
        with self.assertRaises(DomainError):
            provider.generate(MANIFEST)
        self.assertEqual(provider.execution_metadata, {'apiFamily': 'chat_completions', 'apiVersion': '2024-10-21'})

    def test_configuration_fingerprint_normalizes_equivalent_routes_and_ignores_secret_rotation(self):
        base = {**CONFIG, 'AZURE_OPENAI_API_VERSION': 'v1'}
        reference = ai_provider.AzureProvider(base).configuration_id
        self.assertRegex(reference, r'^[0-9a-f]{64}$')
        equivalents = [
            {**base, 'AZURE_OPENAI_ENDPOINT': 'https://SYNTHETIC-TEST.openai.azure.com:443/'},
            {**base, 'AZURE_OPENAI_ENDPOINT': CONFIG['AZURE_OPENAI_ENDPOINT'] + '/openai/v1/'},
            {**base, 'AZURE_OPENAI_API_KEY': 'different-fake-rotated-key'},
            {**base, 'AZURE_OPENAI_AUTH_MODE': 'api_key'},
            {**base, 'AZURE_OPENAI_TIMEOUT_SECONDS': '60'}]
        for config in equivalents:
            with self.subTest(changed=list(set(config) - set(base))):
                self.assertEqual(ai_provider.AzureProvider(config).configuration_id, reference)
        self.assertIsNone(ai_provider.UnconfiguredProvider.configuration_id)
        self.assertNotIn(CONFIG['AZURE_OPENAI_API_KEY'], reference)

    def test_configuration_fingerprint_changes_for_routing_version_deployment_or_authentication_mode(self):
        reference = ai_provider.AzureProvider(CONFIG).configuration_id
        differences = [
            {'AZURE_OPENAI_ENDPOINT': 'https://another-approved-test.openai.azure.com'},
            {'AZURE_OPENAI_API_VERSION': 'v1'},
            {'AZURE_OPENAI_DEPLOYMENT': 'another-approved-test-deployment'},
            {'AZURE_OPENAI_AUTH_MODE': 'entra_token', 'AZURE_OPENAI_AUTH_TOKEN': 'fake-approved-token'}]
        for difference in differences:
            with self.subTest(changed=list(difference)):
                self.assertNotEqual(ai_provider.AzureProvider({**CONFIG, **difference}).configuration_id, reference)
        token = {**CONFIG, 'AZURE_OPENAI_AUTH_MODE': 'entra_token', 'AZURE_OPENAI_AUTH_TOKEN': 'first-fake-token'}
        rotated = {**token, 'AZURE_OPENAI_AUTH_TOKEN': 'second-fake-token'}
        self.assertEqual(ai_provider.AzureProvider(token).configuration_id, ai_provider.AzureProvider(rotated).configuration_id)


if __name__ == '__main__':
    unittest.main()
