#!/usr/bin/env python3
"""Isolated local verification harness; shared application integration is lead-owned.

127.0.0.1:8853 only. A clearly labeled local portfolio-demo sign-in creates a
private HttpOnly/SameSite cookie. No identity/credential is embedded in HTML.
No institutional system writes or database sharing. Never deploy this harness.
"""
import http.cookies
import http.server
import json
import pathlib
import secrets
import sys

ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.backend import powerbi
from app.backend.core import DomainError

SESSIONS=set()
COOKIE='bsp_powerbi_8853_session'
ACTOR={'id':'powerbi-verification','role':'analyst','institutions':sorted(powerbi.ALL_INSTITUTIONS)}
HTML='''<!doctype html><html lang="en"><meta charset="utf-8"><title>BSP Power BI verification</title>
<style>body{font:16px system-ui;margin:24px;color:#15314b}button,select{padding:9px;margin:4px}iframe{border:0}h2{margin-bottom:6px}.muted{color:#526379}p{line-height:1.5}.notice{padding:12px;background:#fff1d6}.panel-header{display:flex;justify-content:space-between}</style>
<h1>Isolated Power BI component verification</h1><p>Local full-portfolio demo identity. Fictional source snapshot. This harness does not change native application state.</p>
<button id="signin">Sign in as portfolio demo viewer</button><label>Quarter <select id="period"><option>2026Q3</option><option>2026Q2</option></select></label>
<label>Metric <select id="metric"><option>NPL_RATIO</option><option>CAR</option><option>LCR</option><option>ROA</option></select></label>
<label>Institution type <select id="type"><option value="">All</option><option>universal_commercial_bank</option><option>rural_bank</option></select></label>
<label>Institution <select id="institution"><option value="">All</option><option value="INS-0001">Sample Orient Bank</option></select></label><main id="component"></main>
<script src="/app/assets/vendor/powerbi-client-2.25.0.min.js"></script><script type="module">
import {renderPowerBI,bindPowerBI} from '/app/js/workspace/powerbi.js';
let cleanup;async function show(){const r=await fetch('/api/powerbi/status',{cache:'no-store'});const data=await r.json();cleanup?.();document.querySelector('#component').innerHTML=renderPowerBI(data);cleanup=bindPowerBI(document.querySelector('#component'),{filters:{period:document.querySelector('#period').value,indicatorCode:document.querySelector('#metric').value,institutionType:document.querySelector('#type').value,institutionId:document.querySelector('#institution').value}});}
document.querySelector('#signin').onclick=async()=>{await fetch('/api/session',{method:'POST'});await show();};for(const id of ['period','metric','type','institution'])document.querySelector('#'+id).onchange=show;
</script></html>'''


class Handler(http.server.BaseHTTPRequestHandler):
    def actor(self):
        cookie=http.cookies.SimpleCookie(self.headers.get('Cookie',''))
        entry=cookie.get(COOKIE)
        return ACTOR if entry and entry.value in SESSIONS else None

    def reply(self,status,data,content_type='application/json',cookie=None):
        raw=data.encode() if isinstance(data,str) else json.dumps(data,allow_nan=False).encode()
        self.send_response(status);self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        if cookie:self.send_header('Set-Cookie',cookie)
        self.end_headers();self.wfile.write(raw)

    def do_POST(self):
        if self.path!='/api/session':self.reply(404,{'message':'Unknown route'});return
        token=secrets.token_urlsafe(32);SESSIONS.add(token)
        self.reply(200,{'identity':'Local synthetic full-portfolio viewer'},cookie=COOKIE+'='+token+'; Path=/; HttpOnly; SameSite=Strict')

    def do_GET(self):
        if self.path=='/':self.reply(200,HTML,'text/html; charset=utf-8');return
        assets={'/app/js/workspace/powerbi.js':'app/js/workspace/powerbi.js',
                '/app/assets/vendor/powerbi-client-2.25.0.min.js':'app/assets/vendor/powerbi-client-2.25.0.min.js'}
        if self.path in assets:self.reply(200,(ROOT/assets[self.path]).read_text(),'text/javascript');return
        try:
            if self.path=='/api/powerbi/status':self.reply(200,powerbi.status(self.actor()));return
            if self.path=='/api/powerbi/embed':self.reply(200,powerbi.embed(self.actor()));return
        except DomainError as error:self.reply(error.status,{'error':{'code':error.code,'message':error.message}});return
        self.reply(404,{'message':'Unknown route'})

    def log_message(self,format,*args):
        # Do not log cookies, request/response bodies, or authentication data.
        return


if __name__=='__main__':
    print('Power BI verification: http://127.0.0.1:8853/ (isolated harness)',flush=True)
    http.server.ThreadingHTTPServer(('127.0.0.1',8853),Handler).serve_forever()
