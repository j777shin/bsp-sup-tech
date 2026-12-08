import http.cookiejar
import http.server
import json
import pathlib
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from app.backend.http import Handler
from app.backend.service import initialize

class HttpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        path=pathlib.Path(self.temp.name)/'isolated.sqlite3'
        initialize(path).close()
        self.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.database=path
        self.server.allowed_hosts={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        self.server.allowed_origins={f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'}
        self.server.secure_cookie=False
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
        self.client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.temp.cleanup()

    def request(self,path,body=None,headers=None):
        request=urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json',**(headers or {})})
        try:
            with self.client.open(request) as response:return response.status,response.read(),dict(response.headers)
        except urllib.error.HTTPError as error:return error.code,error.read(),dict(error.headers)

    def test_sessions_permissions_files_export_and_csrf(self):
        self.assertEqual(self.request('/api/workspace')[0],401)
        status,_,headers=self.request('/api/session')
        self.assertEqual(status,200);self.assertIn('HttpOnly',headers['Set-Cookie'])
        self.assertEqual(self.request('/api/workspace?institution=INS-0001')[0],403)
        self.assertEqual(self.request('/api/export?institution=INS-0001')[0],403)
        self.assertEqual(self.request('/api/evidence/EVDV-INS-0001-1/content')[0],403)
        self.assertEqual(self.request('/api/evidence/EVDV-INS-0007-1/content')[0],200)
        self.assertEqual(self.request('/api/evidence/EVDV-INS-0007-1/download')[2]['Content-Type'],'text/plain; charset=utf-8')
        for path in ('/.env','/.git/config','/app/backend/core.py','/synthetic/output/dsp_synthetic_data.json','/app/../.env','/app/%2e%2e/.git/config'):
            self.assertEqual(self.request(path)[0],404,path)
        self.assertEqual(self.request('/api/session',{'identity':'reviewer'}, {'Origin':'https://other.example'})[0],403)
        self.assertEqual(self.request('/api/session',{'identity':'restricted'})[0],200)
        self.assertEqual(self.request('/api/evidence/EVDV-INS-0007-1/content')[0],403)
        self.assertEqual(self.request('/api/workspace?institution=INS-0001')[0],200)
        bootstrap=json.loads(self.request('/api/bootstrap')[1])
        self.assertEqual([r['institution_id'] for r in bootstrap['tables']['Institution']],['INS-0001'])

    def test_command_precondition_and_server_owned_authority(self):
        self.request('/api/session')
        cmd={'command':'assessment.start','resourceId':'ASM-INS-0007','institutionId':'INS-0007','payload':{}}
        self.assertEqual(self.request('/api/command',cmd,{'Idempotency-Key':'test-command-key'})[0],428)
        cmd['payload']['role']='reviewer'
        status,body,_=self.request('/api/command',cmd,{'Idempotency-Key':'test-command-key','If-Match':'"1"'})
        self.assertEqual(status,400);self.assertEqual(json.loads(body)['error']['code'],'SERVER_OWNED_FIELD')

    def test_https_reverse_proxy_origin_and_secure_session_cookie(self):
        self.server.allowed_hosts={'demo.example'}
        self.server.allowed_origins={'https://demo.example'}
        self.server.secure_cookie=True
        self.server.session_cookie_name='bsp_proxy_session'
        status,_,headers=self.request('/api/session',{'identity':'officer'},{'Host':'demo.example','Origin':'https://demo.example'})
        self.assertEqual(status,200)
        self.assertTrue(headers['Set-Cookie'].startswith('bsp_proxy_session='))
        self.assertIn('; Secure',headers['Set-Cookie'])
        self.assertEqual(self.request('/api/session',headers={'Host':'other.example'})[0],403)
        self.assertEqual(self.request('/api/session',headers={'Host':'demo.example','Origin':'https://other.example'})[0],403)

if __name__=='__main__':unittest.main()
