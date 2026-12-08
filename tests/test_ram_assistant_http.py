"""Production HTTP boundaries and restart persistence without a live AI provider."""
import copy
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
import uuid

from app.backend import service

ROOT = pathlib.Path(__file__).resolve().parents[1]
IID = 'INS-0007'
AID = 'ASM-' + IID
EVID = 'EVDV-' + IID + '-1'


class AssistantHTTPTests(unittest.TestCase):
    def setUp(self):
        (ROOT / '.local').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(prefix='assistant-http-', dir=str(ROOT / '.local'))
        self.path = pathlib.Path(self.temp.name) / 'synthetic.sqlite3'
        store = service.initialize(self.path)
        self.assessment = store.get('Assessment', AID)
        self.before = store.get('AssessmentDraft', self.assessment['currentDraftId'])
        self.baseline = store.get('AssessmentVersion', self.assessment['approvedVersionId'])
        store.close()
        self.process = None
        self.log = tempfile.TemporaryFile()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            self.port = sock.getsockname()[1]
        self.base = 'http://127.0.0.1:' + str(self.port)
        self.start()
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.request('/api/session')

    def tearDown(self):
        self.stop()
        self.log.close()
        self.temp.cleanup()

    def start(self):
        environment = {k: v for k, v in os.environ.items() if not k.startswith(('AZURE_OPENAI_', 'BSP_AI_'))}
        self.process = subprocess.Popen([sys.executable, 'app/serve.py', str(self.port), '--demo', '--database', str(self.path)], cwd=ROOT, env=environment, stdout=self.log, stderr=subprocess.STDOUT)
        until = time.monotonic() + 15
        while time.monotonic() < until:
            if self.process.poll() is not None:
                self.fail('Isolated assistant server exited during startup.')
            try:
                with urllib.request.urlopen(self.base + '/app/', timeout=.3) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(.05)
        self.stop()
        self.fail('Isolated assistant server did not start.')

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)

    def request(self, path, payload=None, headers=None, expected=200):
        request_headers = {'Content-Type': 'application/json'} if payload is not None else {}
        request_headers.update(headers or {})
        req = urllib.request.Request(self.base + path, data=json.dumps(payload).encode() if payload is not None else None, headers=request_headers)
        try:
            response = self.client.open(req, timeout=8)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            self.assertEqual(expected, response.status)
            value = response.read().decode()
            return json.loads(value) if 'application/json' in response.headers.get('Content-Type', '') else value

    def request_proposal(self, rid, extra=None, expected=200, key=None):
        payload = {'assessmentId': AID, 'period': '2026Q3', 'sectionId': self.before['sections'][0]['id'], 'evidenceVersionIds': [EVID]}
        payload.update(extra or {})
        return self.request('/api/command', {'command': 'ramAssistant.request', 'resourceId': rid, 'institutionId': IID, 'payload': payload}, {'If-Match': '"0"', 'Idempotency-Key': key or str(uuid.uuid4())}, expected)

    def test_unconfigured_request_is_honest_durable_and_idempotent_through_process_restart(self):
        rid = 'HTTP-ASSISTANT-' + uuid.uuid4().hex[:12]
        key = str(uuid.uuid4())
        first = self.request_proposal(rid, key=key)
        self.assertEqual('not_configured', first['status'])
        self.assertFalse(first.get('currentProposalVersionId'))
        self.assertEqual(first, self.request_proposal(rid, key=key))
        data = self.request('/api/workspace?institution=' + IID + '&period=2026Q3&assessment=' + AID)
        self.assertFalse(data['ramAssistant']['configuration']['configured'])
        self.assertTrue(data['ramAssistant']['configuration']['missingSettings'])
        self.assertEqual('not_configured', next(r for r in data['ramAssistant']['runs'] if r['id'] == rid)['status'])
        self.stop()
        self.start()
        self.assertEqual(first, self.request_proposal(rid, key=key))
        store = service.Store(self.path)
        try:
            self.assertEqual(self.before, store.get('AssessmentDraft', self.before['id']))
            self.assertEqual(self.baseline, store.get('AssessmentVersion', self.baseline['id']))
            self.assertEqual(1, len([r for r in store.list('AssistantRun', IID) if r['id'] == rid]))
            self.assertEqual(0, len(store.list('AssistantProposalVersion', IID)))
        finally:
            store.close()

    def test_client_cannot_choose_a_test_provider_or_cross_authorization_boundaries(self):
        rid = 'HTTP-NO-TEST-PROVIDER'
        error = self.request_proposal(rid, {'provider': 'test', 'simulated': True}, expected=400)
        self.assertIn(error['error']['code'], {'UNSUPPORTED_FIELD', 'SERVER_OWNED_FIELD'})
        self.request('/app/backend/ram_assistant.py', expected=404)
        self.request('/api/session', {'identity': 'restricted'})
        error = self.request_proposal('HTTP-FORBIDDEN', expected=403)
        self.assertEqual('FORBIDDEN', error['error']['code'])
        self.request('/api/evidence/' + EVID + '/content', expected=403)
        self.request('/api/workspace?institution=' + IID + '&period=2026Q3', expected=403)
        self.request('/api/session', {'identity': 'reviewer'})
        self.request_proposal('HTTP-REVIEWER', expected=403)
        store = service.Store(self.path)
        try:
            self.assertEqual([], store.list('AssistantRun', IID))
            self.assertEqual(self.before, store.get('AssessmentDraft', self.before['id']))
        finally:
            store.close()

    def test_parallel_preview_cookie_preserves_the_original_review_session(self):
        self.request('/api/session', {'identity': 'reviewer'})
        original_base = self.base
        other_path = pathlib.Path(self.temp.name) / 'parallel-preview.sqlite3'
        store = service.initialize(other_path)
        store.close()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            other_port = sock.getsockname()[1]
        environment = {k: v for k, v in os.environ.items() if not k.startswith(('AZURE_OPENAI_', 'BSP_AI_'))}
        other = subprocess.Popen([sys.executable, 'app/serve.py', str(other_port), '--demo', '--database', str(other_path),
                                  '--session-cookie-name', 'bsp_evidence_ai_session'], cwd=ROOT, env=environment,
                                 stdout=self.log, stderr=subprocess.STDOUT)
        try:
            self.base = 'http://127.0.0.1:' + str(other_port)
            until = time.monotonic() + 15
            while time.monotonic() < until:
                try:
                    with urllib.request.urlopen(self.base + '/app/', timeout=.3):
                        break
                except OSError:
                    time.sleep(.05)
            self.assertEqual('officer', self.request('/api/session')['actor']['id'])
            self.base = original_base
            self.assertEqual('reviewer', self.request('/api/session')['actor']['id'])
            self.base = 'http://127.0.0.1:' + str(other_port)
            self.assertEqual('officer', self.request('/api/session')['actor']['id'])
        finally:
            self.base = original_base
            other.terminate()
            try:
                other.wait(timeout=5)
            except subprocess.TimeoutExpired:
                other.kill()
                other.wait(timeout=5)


if __name__ == '__main__':
    unittest.main()
