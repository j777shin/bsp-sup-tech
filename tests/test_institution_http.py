import http.cookiejar
import http.server
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch
from app.backend import service
from app.backend.http import Handler
from app.backend.core import uid

class InstitutionHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'institutions-http.sqlite3';service.initialize(self.path).close()
        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.database=self.path;self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base='http://127.0.0.1:'+str(self.server.server_port);self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
    def request(self,path,body=None,headers=None):
        r=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
        try:
            with self.client.open(r) as f:return f.status,json.load(f),dict(f.headers)
        except urllib.error.HTTPError as e:return e.code,json.load(e),dict(e.headers)
    def test_directory_scope_search_and_period_are_enforced_at_http_boundary(self):
        url='/api/workspace?institution=INS-0007&period=2026Q3&hub=1'
        self.assertEqual(401,self.request(url)[0]);self.request('/api/session')
        code,d,headers=self.request(url);self.assertEqual(200,code);self.assertEqual(2,len(d['institutionHub']['rows']));self.assertEqual('no-store',headers['Cache-Control'])
        self.assertEqual(403,self.request('/api/workspace?institution=INS-0001&period=2026Q3&hub=1')[0])
        self.request('/api/session',{'identity':'portfolio-viewer'});code,d,_=self.request(url+'&instSearch=INS-0012')
        self.assertEqual(21,d['institutionHub']['coverage']['authorizedCount']);self.assertEqual(['INS-0012'],[r['institution_id'] for r in d['institutionHub']['matches']])
        code,d,_=self.request('/api/workspace?institution=INS-0012&period=2024Q2&hub=1');self.assertEqual('2024Q2',d['institutionHub']['period']);self.assertEqual(0,d['institutionHub']['profile']['assessmentCount'])
    def test_saved_material_replay_cannot_bypass_a_changed_readonly_session(self):
        self.request('/api/session');rid=uid('NOTE');key=uid('key')
        body={'command':'task.saveNote','resourceId':rid,'institutionId':'INS-0007','payload':{'period':'2026Q3','tool':'brains','text':'Human scoping material, not an approval.','evidenceVersionIds':[]}}
        headers={'If-Match':'"0"','Idempotency-Key':key}
        code,saved,_=self.request('/api/command',body,headers);self.assertEqual(200,code)
        self.assertEqual(saved,self.request('/api/command',body,headers)[1])
        self.request('/api/session',{'identity':'portfolio-viewer'});self.assertEqual(403,self.request('/api/command',body,headers)[0])
        self.request('/api/session',{'identity':'officer'});code,d,_=self.request('/api/workspace?institution=INS-0007&period=2026Q2&hub=1');self.assertEqual([],d['supervisoryTasks']['notes'])
        s=service.initialize(self.path);self.assertEqual(1,len(s.list('SupervisoryTaskNote','INS-0007')));self.assertEqual([],s.list('RAMApplication','INS-0007'));s.close()

    def test_nbfi_http_scope_and_published_bank_report_rejection_precede_token_issuance(self):
        url='/api/workspace?institution=NBFI-0001&period=2026Q3&hub=1'
        self.request('/api/session');self.assertEqual(403,self.request(url)[0])
        self.request('/api/session',{'identity':'nbfi-officer'});status,data,_=self.request(url)
        self.assertEqual(200,status);self.assertTrue(data['nbfi']['available']);self.assertEqual([],data['selectionOptions']['assessments'])
        self.assertEqual(403,self.request('/api/evidence/EVDV-INS-0007-1/content')[0])
        self.request('/api/session',{'identity':'portfolio-viewer'})
        with patch('app.backend.powerbi.embed') as embed:
            status,data,_=self.request('/api/powerbi/embed?institution=NBFI-0001&period=2026Q3')
            self.assertEqual(422,status);self.assertEqual('NOT_APPLICABLE',data['error']['code']);embed.assert_not_called()
