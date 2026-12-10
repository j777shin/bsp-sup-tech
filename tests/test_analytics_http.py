import csv
import io
import json
import pathlib
import tempfile
import threading
import http.server
import http.cookiejar
import urllib.request
import urllib.error
import unittest
from unittest.mock import patch
from app.backend import service,powerbi
from app.backend.http import Handler

class AnalyticsHTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'http.sqlite3';service.initialize(self.path).close()
        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.database=self.path
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base='http://127.0.0.1:'+str(self.server.server_port)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()
    def request(self,path,body=None):
        r=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
        try:
            with self.client.open(r) as f:return f.status,f.read(),dict(f.headers)
        except urllib.error.HTTPError as e:return e.code,e.read(),dict(e.headers)
    def test_filtered_export_scope_and_actual_values(self):
        url='/api/analytics/export?institution=INS-0007&period=2026Q3&analyticsInstitution=INS-0007&metric=NPL_RATIO'
        self.assertEqual(401,self.request(url)[0]);self.request('/api/session')
        status,body,headers=self.request(url);self.assertEqual(200,status);self.assertIn('text/csv',headers['Content-Type']);self.assertIn('no-store',headers['Cache-Control'])
        rows=list(csv.DictReader(io.StringIO(body.decode())));self.assertEqual(1,len(rows));self.assertEqual('6.8',rows[0]['NPL_RATIO (%)']);self.assertEqual('0.7',rows[0]['Change (pp)'])
        self.assertEqual(403,self.request('/api/analytics/export?analyticsInstitution=INS-0001')[0])
        self.assertEqual(403,self.request('/api/analytics/export?institution=INS-0001')[0])
    def test_real_embed_route_auth_scope_no_cache_and_audit_without_token(self):
        self.assertEqual(401,self.request('/api/powerbi/embed')[0]);self.request('/api/session')
        with patch.object(powerbi,'_token',side_effect=AssertionError('Partial scope must fail before auth')):
            self.assertEqual(403,self.request('/api/powerbi/embed')[0])
        self.request('/api/session',{'identity':'portfolio-viewer'})
        model=powerbi.status(service.IDENTITIES['portfolio-viewer']);token='fixture-scoped-view-only-never-real'
        with patch.object(powerbi,'embed',return_value={**model,'accessToken':token,'expiration':'2026-12-15T00:00:00Z','allowEdit':False}):
            status,body,headers=self.request('/api/powerbi/embed?period=2026Q2&analyticsInstitution=INS-0001')
        self.assertEqual(200,status);self.assertIn('no-store',headers['Cache-Control']);self.assertEqual(token,json.loads(body)['accessToken'])
        self.assertIn('frame-src https://app.powerbi.com',headers['Content-Security-Policy'])
        store=service.initialize(self.path);event=store.conn.execute("select details from audit where action='powerbi.view_token_issued'").fetchone();self.assertIsNotNone(event);self.assertNotIn(token,event['details']);self.assertEqual('2026Q2',json.loads(event['details'])['filters']['period']);store.close()
        self.assertNotIn(token,self.request('/api/workspace?institution=INS-0001&period=2026Q3&analytics=1')[1].decode())
