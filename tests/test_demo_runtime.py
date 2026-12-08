"""Actual API process + separate worker process share persistent demo storage."""
import http.cookiejar
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from app.backend import service

ROOT = service.ROOT


class DemoRuntimeTests(unittest.TestCase):
    def test_external_job_owner_health_assets_and_persistence(self):
        (ROOT / '.local').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='runtime-', dir=str(ROOT / '.local')) as directory:
            database = pathlib.Path(directory) / 'demo.sqlite3'
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            environment = {k: v for k, v in os.environ.items() if not k.startswith(('AZURE_OPENAI_', 'BSP_AI_'))}
            arguments = [sys.executable, 'app/serve.py', str(port), '--demo', '--database', str(database),
                         '--assistant-mode', 'demo', '--workers', 'external', '--session-cookie-name', 'bsp_runtime_test']
            base = 'http://127.0.0.1:' + str(port)
            client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

            def request(path, body=None, headers=None):
                req = urllib.request.Request(base + path,
                    data=json.dumps(body).encode() if body else None,
                    headers={'Content-Type': 'application/json', **(headers or {})})
                with client.open(req, timeout=5) as response:
                    value = response.read()
                    return json.loads(value) if 'application/json' in response.headers['Content-Type'] else (value, response.headers)

            with tempfile.TemporaryFile() as log:
                process = subprocess.Popen(arguments, cwd=ROOT, env=environment, stdout=log, stderr=log)
                try:
                    deadline = time.monotonic() + 15
                    while True:
                        try:
                            health = request('/api/health')
                            break
                        except OSError:
                            if process.poll() is not None or time.monotonic() > deadline:
                                self.fail('Separate-runtime API failed to start.')
                            time.sleep(.05)
                    self.assertEqual('external', health['workers'])
                    self.assertEqual('deterministic_demo', health['assistant']['executionMode'])
                    self.assertFalse(health['assistant']['connectionVerified'])
                    image, headers = request('/app/assets/brand/bsp-logo.png')
                    self.assertEqual('image/png', headers['Content-Type'])
                    self.assertTrue(image.startswith(b'\x89PNG\r\n\x1a\n'))
                    self.assertIn("img-src 'self' data:", headers['Content-Security-Policy'])
                    request('/api/session')
                    data = request('/api/workspace?institution=INS-0007&period=2026Q3')
                    assessment = data['resources']['Assessment'][0]
                    draft = next(d for d in data['resources']['AssessmentDraft'] if d['id'] == assessment['currentDraftId'])
                    body = {'command': 'ramAssistant.request', 'resourceId': 'RUN-external-runtime',
                            'institutionId': 'INS-0007', 'payload': {'assessmentId': assessment['id'],
                            'period': '2026Q3', 'sectionId': draft['sections'][0]['id'],
                            'evidenceVersionIds': ['EVDV-INS-0007-1']}}
                    queued = request('/api/command', body, {'If-Match': '"0"', 'Idempotency-Key': 'runtime-queue-1'})
                    self.assertEqual('queued', queued['status'])
                    result = subprocess.run([sys.executable, '-m', 'app.backend.worker', '--database', str(database),
                                             '--assistant-mode', 'demo'], cwd=ROOT, env=environment,
                                            capture_output=True, text=True, timeout=20)
                    self.assertEqual(0, result.returncode, result.stderr)
                    self.assertTrue(json.loads(result.stdout)['assistantProcessed'])
                    # Restart the actual API and reuse its persisted session.
                    process.terminate()
                    process.wait(timeout=5)
                    process = subprocess.Popen(arguments, cwd=ROOT, env=environment, stdout=log, stderr=log)
                    deadline = time.monotonic() + 10
                    while True:
                        try:
                            after = request('/api/workspace?institution=INS-0007&period=2026Q3')
                            break
                        except OSError:
                            if process.poll() is not None or time.monotonic() > deadline:
                                self.fail('Runtime API restart failed.')
                            time.sleep(.05)
                    run = next(r for r in after['ramAssistant']['runs'] if r['id'] == queued['id'])
                    self.assertEqual('ready', run['status'])
                    self.assertEqual('review_proposal', run['humanPause'])
                    self.assertTrue(run['simulated'])
                    self.assertEqual(draft, next(d for d in after['resources']['AssessmentDraft'] if d['id'] == draft['id']))
                    # A different published Host is never accepted as an origin.
                    with self.assertRaises(urllib.error.HTTPError) as denied:
                        request('/api/health', headers={'Host': 'other.example'})
                    self.assertEqual(403, denied.exception.code)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
