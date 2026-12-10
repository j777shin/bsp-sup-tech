"""Verify durable workflow records through real HTTP server process restarts."""
import copy
import http.cookiejar
import json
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


class ProcessRestartTests(unittest.TestCase):
    def request_json(self, client, base, path, payload=None):
        headers = {'Content-Type': 'application/json'} if payload is not None else {}
        request = urllib.request.Request(base + path, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
        with client.open(request, timeout=3) as response:
            return json.load(response)

    def start_server(self, path, log, port):
        process = subprocess.Popen([sys.executable, 'app/serve.py', str(port), '--demo', '--database', str(path)], cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
        base = 'http://127.0.0.1:' + str(port)
        until = time.monotonic() + 10
        while time.monotonic() < until:
            if process.poll() is not None:
                log.flush()
                log.seek(0)
                self.fail('Local server stopped during startup: ' + log.read().decode(errors='replace'))
            try:
                with urllib.request.urlopen(base + '/app/', timeout=0.3) as response:
                    if response.status == 200:
                        return process, base
            except (OSError, urllib.error.URLError):
                time.sleep(0.05)
        self.stop_server(process)
        self.fail('Local HTTP server did not become ready within 10 seconds.')

    @staticmethod
    def stop_server(process):
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

    def test_approved_assessment_and_closed_action_survive_process_restart_and_second_session(self):
        (ROOT / '.local').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='restart-test-', dir=str(ROOT / '.local')) as directory:
            path = pathlib.Path(directory) / 'restart.sqlite3'
            store = service.initialize(path)
            process = None
            try:
                def command(name, payload=None, resource_id=AID, identity='officer'):
                    _, existing = store.lookup(resource_id)
                    return service.command(store, service.IDENTITIES[identity], {'command': name, 'resourceId': resource_id, 'institutionId': IID, 'payload': payload or {}}, existing['revision'] if existing else 0, 'restart-' + uuid.uuid4().hex)

                draft = store.get('AssessmentDraft', store.get('Assessment', AID)['currentDraftId'])
                sections = copy.deepcopy(draft['sections'])
                for section in sections:
                    section['state'] = 'carried_forward_reviewed'
                sections[0].update(state='updated', rationale='Officer reviewed the exact synthetic evidence before submission.')
                command('assessment.save', {'sections': sections})
                submitted = command('assessment.submit')
                review = store.get('Review', submitted['activeReviewId'])
                approved = command('assessment.review', {'decision': 'approved', 'versionId': review['versionId'], 'reason': 'Independent reviewer approved the exact submitted version.'}, identity='reviewer')
                version = store.get('AssessmentVersion', approved['approvedVersionId'])
                self.assertIsNone(approved['activeReviewId'])
                self.assertEqual(review['versionId'], version['id'])
                self.assertNotEqual(version['id'], approved['appliedRAMVersionId'])
                applied = command('assessment.applyRAM', {'versionId': version['id'], 'contentHash': version['contentHash'],
                    'reason': 'Explicitly apply the approved version before exercising process restart.'}, identity='reviewer')
                application = store.get('RAMApplication', applied['lastRAMApplicationId'])

                finding = store.get('Finding', 'FNG-' + IID)
                action = command('action.propose', {'concernId': 'CON-' + IID, 'findingVersionId': finding['approvedVersionId'], 'terms': 'Supply the synthetic portfolio return and correct monitoring.', 'deadline': '2026-12-10', 'requiredItems': [{'id': 'portfolio', 'label': 'Verified portfolio return'}], 'commitments': [{'id': 'monitoring', 'label': 'Correct and verify monitoring', 'required': True, 'deadline': '2026-12-10'}]}, resource_id='ACT-process-restart')
                action_id = action['id']
                command('action.authorize', {'termsHash': action['termsHash'], 'reason': 'Exact action terms authorized for this synthetic scenario.'}, resource_id=action_id, identity='reviewer')
                command('action.issue', {'mode': 'simulated', 'dispatchReference': 'DEMO-RESTART-DISPATCH', 'reason': 'Explicit local simulation; no communication is sent.'}, resource_id=action_id)
                action = command('action.respond', {'items': [{'itemId': 'portfolio', 'content': 'Synthetic portfolio return received.', 'evidenceVersionIds': [EVID]}], 'commitmentClaims': ['monitoring'], 'reason': 'Synthetic institution response and completion claim recorded.'}, resource_id=action_id)
                response_id = action['responseIds'][-1]
                command('action.assessResponse', {'responseId': response_id, 'itemAssessments': [{'itemId': 'portfolio', 'accepted': True, 'reason': 'Coverage and adequacy independently assessed.'}], 'reason': 'Required response evidence is adequate.'}, resource_id=action_id, identity='reviewer')
                command('action.verify', {'commitmentId': 'monitoring', 'evidenceVersionIds': [EVID], 'reason': 'Independent evidence-backed verification completed.'}, resource_id=action_id, identity='reviewer')
                closed = command('action.close', {'reason': 'All required evidence accepted and commitment independently verified.', 'nextReviewDate': '2027-03-31'}, resource_id=action_id, identity='reviewer')
                self.assertEqual(closed['status'], 'closed')
                response = store.get('Response', response_id)
                closure = store.get('ClosureDecision', closed['closureDecisionIds'][-1])
                expected = {'Assessment': applied, 'AssessmentVersion': version, 'RAMApplication': application, 'Action': closed, 'Response': response, 'ClosureDecision': closure}
                store.close()
                store = None

                with socket.socket() as listener:
                    listener.bind(('127.0.0.1', 0))
                    port = listener.getsockname()[1]
                officer_client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                reviewer_client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
                with open(pathlib.Path(directory) / 'server.log', 'w+b') as log:
                    process, base = self.start_server(path, log, port)
                    officer_session = self.request_json(officer_client, base, '/api/session', {'identity': 'officer'})
                    self.assertEqual(officer_session['actor']['id'], 'officer')
                    before = self.request_json(officer_client, base, '/api/workspace?institution=' + IID + '&period=2026Q3')
                    for kind, resource in expected.items():
                        self.assertEqual(next(r for r in before['resources'][kind] if r['id'] == resource['id']), resource)
                    first_pid = process.pid
                    self.stop_server(process)
                    process = None

                    process, base = self.start_server(path, log, port)
                    self.assertNotEqual(process.pid, first_pid)
                    # The previously issued server session is stored, not process memory.
                    continued_session = self.request_json(officer_client, base, '/api/session')
                    self.assertEqual(continued_session['actor']['id'], 'officer')
                    reviewer_session = self.request_json(reviewer_client, base, '/api/session', {'identity': 'reviewer'})
                    self.assertEqual(reviewer_session['actor']['id'], 'reviewer')
                    after = self.request_json(reviewer_client, base, '/api/workspace?institution=' + IID + '&period=2026Q3')
                    self.assertEqual(after['actor']['role'], 'reviewer')
                    for kind, resource in expected.items():
                        self.assertEqual(next(r for r in after['resources'][kind] if r['id'] == resource['id']), resource)
                    persisted_version = next(r for r in after['resources']['AssessmentVersion'] if r['id'] == version['id'])
                    self.assertEqual(persisted_version['contentHash'], version['contentHash'])
                    self.assertEqual(after['metrics']['pendingReviews'], 0)
                    self.assertEqual(after['metrics']['overdueCAP'], 0)
                    with reviewer_client.open(base + '/api/evidence/' + EVID + '/content', timeout=3) as document:
                        self.assertEqual(document.headers.get_content_type(), 'text/plain')
                        self.assertIn('NPL ratio: 6.8%', document.read().decode())
                    self.stop_server(process)
                    process = None
            finally:
                self.stop_server(process)
                if store is not None:
                    store.close()


if __name__ == '__main__':
    unittest.main()
