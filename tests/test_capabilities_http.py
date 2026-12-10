"""Actual HTTP authorization, private surfaces, branded downloads and asset packaging."""
import http.cookiejar
import http.server
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from app.backend import service
from app.backend.http import Handler
from app.backend.core import uid


class CapabilityHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.path = pathlib.Path(self.temp.name)/'http.sqlite3'
        self.store = service.initialize(self.path)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler);self.server.database = self.path
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True);self.thread.start()
        self.base = 'http://127.0.0.1:'+str(self.server.server_port)
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.store.close();self.temp.cleanup()

    def get(self, path, body=None, headers=None):
        request = urllib.request.Request(self.base+path, data=json.dumps(body).encode() if body is not None else None, headers={'Content-Type':'application/json', **(headers or {})})
        try:
            with self.client.open(request) as response:return response.status,response.read(),dict(response.headers)
        except urllib.error.HTTPError as e:return e.code,e.read(),dict(e.headers)

    def test_selected_assets_are_local_and_raw_inputs_are_not_public(self):
        for asset, mime in [('bsp-seal-2020.png','image/png'),('bsp-letterhead.jpeg','image/jpeg')]:
            status,data,headers = self.get('/app/assets/brand/'+asset)
            self.assertEqual(200,status);self.assertIn(mime,headers['Content-Type'])
            self.assertEqual(data,(service.ROOT/'app/assets/brand'/asset).read_bytes())
        for path in ('/comms/bsp-logo.jpeg','/email.md','/FCS_Projects_As_of_30_Nov_2026_for_WB.pdf','/BSP_Solution2_Overnight_Implementation_Brief_2026-12-08.md','/app/backend/communications.py'):
            self.assertEqual(404,self.get(path)[0],path)
        self.assertIn(b'/app/assets/brand/bsp-logo.png',self.get('/app/')[1])
        self.assertIn('COPY --chown=demo:demo app/',(service.ROOT/'Dockerfile.demo').read_text())
        self.assertIn('comms',(service.ROOT/'.dockerignore').read_text().splitlines())

    def test_direct_api_export_and_download_recheck_actual_stored_institution(self):
        actor=service.IDENTITIES['dsib-officer']
        def cmd(name,rid,payload):
            row=self.store.lookup(rid)[1]
            return service.command(self.store,actor,{'command':name,'resourceId':rid,'institutionId':'INS-0001','payload':payload},row['revision'] if row else 0,uid('key'))
        row=cmd('capability.saveInputs','CAPIN-INS-0001-2026Q3-idea',{'capabilityId':'idea','period':'2026Q3','asOf':'2026-10-15','currentPercent':'6.8','priorPercent':'6.1'})
        run=cmd('capability.run',row['id'],{'sourceVersionId':row['sourceVersionId']})
        action=cmd('action.propose',uid('ACT'),{'concernId':'CON-INS-0001','findingVersionId':'FNV-INS-0001-baseline','terms':'Fictional information request.','deadline':'2026-12-21','requiredItems':[{'id':'a','label':'Reconciliation'}],'commitments':[{'id':'c','label':'Verify remediation','deadline':'2026-12-21'}]})
        artifact=cmd('communication.prepare',action['id'],{'termsHash':action['termsHash'],'assessmentVersionId':'ASV-INS-0001-baseline'})
        self.assertEqual(401,self.get('/api/communications/'+artifact['id']+'/download')[0])
        self.get('/api/session')  # Standard officer is scoped7/11, not1.
        self.assertEqual(403,self.get('/api/workspace?institution=INS-0001')[0])
        self.assertEqual(403,self.get('/api/export?institution=INS-0001')[0])
        self.assertEqual(403,self.get('/api/evidence/'+run['outputEvidenceVersionId']+'/content')[0])
        self.assertEqual(403,self.get('/api/communications/'+artifact['id']+'/download?institution=INS-0007')[0])
        self.get('/api/session',{'identity':'dsib-officer'})
        status,data,headers=self.get('/api/communications/'+artifact['id']+'/download')
        self.assertEqual(200,status);self.assertIn('synthetic-supervisory-communication.html',headers['Content-Disposition'])
        self.assertIn(action['termsHash'].encode(),data);self.assertIn(artifact['id'].encode(),data);self.assertIn(b'data:image/jpeg;base64,',data)
        self.get('/api/session',{'identity':'officer'})
        self.assertEqual(403,self.get('/api/communications/'+artifact['id']+'/download')[0])
