"""Tests-only provider injection; never imported by the application preview.

This local test service uses synthetic fixtures and an explicit test provider.
There is no environment or HTTP flag that enables this provider in app/serve.py.
"""
import os
import pathlib
import sys
from unittest.mock import patch

root = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from app.backend import ai_provider, ram_assistant
from app.backend.core import DomainError
from app.backend.http import main


class BrowserTestProvider:
    provider_id = 'test-browser-fixture-only'
    model_id = 'automated-test-double'

    def generate(self, manifest):
        instruction = manifest.get('instructions', '')
        if 'TEST_PROVIDER_FAILURE' in instruction:
            raise DomainError(502, 'PROVIDER_FAILURE', 'A test-only provider failure.')
        if 'TEST_PROVIDER_TIMEOUT' in instruction:
            raise DomainError(504, 'PROVIDER_TIMEOUT', 'A test-only timeout.')
        source = manifest['evidence'][0]
        lines = source['content'].splitlines()
        mechanical = 'TEST_MIXED_NEWLINES' in instruction
        selected = 2 if mechanical else next((index for index, line in enumerate(lines, 1) if 'Credit file review' in line), 1)
        end = selected if mechanical else min(selected + 2, len(lines))
        quote = '\n'.join(lines[selected-1:end])
        wording = ('Automated test of exact source-line display only. No supervisory conclusion is proposed.' if mechanical else
                   'Automated test proposal: the source identifies sampled credit files requiring updated collateral documentation. Obtain current follow-up evidence and verify the institution’s completion claim before reaching a final supervisory judgment.')
        return {
            'proposedWording': wording,
            'citations': [{'versionId': 'UNAUTHORIZED-TEST-SOURCE' if 'TEST_INVALID_CITATION' in instruction else source['id'],
                           'startLine': selected, 'endLine': end, 'quote': quote}],
            'evidenceGaps': ['This source fixture only tests line display; substantive evidence is not provided.' if mechanical else
                             'Obtain current follow-up evidence before final supervisory judgment.']}


local = root / '.local'
if local.is_symlink():
    sys.exit('Refusing symlink test storage.')
local.mkdir(exist_ok=True)
for suffix in ('', '-wal', '-shm'):
    path = local / ('assistant-ui-test.sqlite3' + suffix)
    if path.is_symlink():
        sys.exit('Refusing symlink test database.')
    if path.exists():
        path.unlink()
port = int(os.environ.get('BSP_ASSISTANT_UI_PORT', '8782'))
if not 1024 <= port <= 65535:
    sys.exit('Invalid local assistant test port.')
configuration = {'configured': True, 'provider': BrowserTestProvider.provider_id,
                 'status': 'test_only', 'testOnly': True, 'missingSettings': [], 'issues': [],
                 'connectionVerified': False, 'message': 'Automated test provider; no live model call.'}
sys.argv = [str(root / 'app/serve.py'), str(port), '--demo', '--session-cookie-name', 'bsp_evidence_ai_ui8782', '--database', str(local / 'assistant-ui-test.sqlite3')]
with patch.object(ai_provider, 'configuration_status', return_value=configuration), \
        patch.object(ai_provider, 'get_provider', side_effect=lambda: BrowserTestProvider()):
    main()
