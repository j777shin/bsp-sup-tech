"""Loopback-only HTTP server for the prototype: a JSON API and the static screen.

Adapted from the main prototype's transport (security headers, Host and Origin checks, no
logging of bodies). Demo identity comes from the X-Demo-User header the screen sends: this is a
local demo, not authentication.
"""
import http.server
from http.cookies import CookieError, SimpleCookie
import json
import mimetypes
import os
import re
import sys
import threading
import urllib.parse
import uuid

from .core import DomainError, require
from .sessions import SessionRegistry
from .service import Service

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
MAX_BODY = 64 * 1024
SESSION_COOKIE = "bsp_demo_session"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "BSP-Alt/0.1"

    def log_message(self, fmt, *args):
        sys.stderr.write(f"{self.command} {self.path.split('?')[0]}\n")

    def send(self, status, content, content_type="application/json; charset=utf-8", headers=None):
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False, allow_nan=False).encode()
        elif isinstance(content, str):
            content = content.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(content)

    def checks(self):
        port = self.server.server_port
        allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        public_origin = getattr(self.server, "public_origin", None)
        if public_origin:
            allowed_hosts.add(urllib.parse.urlsplit(public_origin).netloc)
        require(self.headers.get("Host", "") in allowed_hosts, 403, "INVALID_HOST",
                "This host may not reach the prototype.")
        origin = self.headers.get("Origin")
        allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        if public_origin:
            allowed_origins.add(public_origin)
        require(not origin or origin in allowed_origins, 403, "INVALID_ORIGIN",
                "Cross-origin requests are refused.")

    def body(self):
        require(self.headers.get("Content-Type", "").split(";")[0] == "application/json", 415, "UNSUPPORTED_CONTENT",
                "Send application/json.")
        length = int(self.headers.get("Content-Length") or 0)
        require(0 < length <= MAX_BODY, 413, "BODY_SIZE", "The request body must be between 1 byte and 64 KiB.")
        try:
            data = json.loads(self.rfile.read(length))
        except ValueError:
            raise DomainError(400, "INVALID_JSON", "The body is not valid JSON.")
        require(isinstance(data, dict), 422, "INVALID_BODY", "Send a JSON object.")
        return data

    def if_match(self):
        value = (self.headers.get("If-Match") or "").strip('"')
        require(value.isdigit(), 428, "IF_MATCH_REQUIRED", "Send If-Match with the revision you loaded.")
        return int(value)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def session_token(self, method, path):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            pass
        morsel = cookies.get(SESSION_COOKIE)
        token = morsel.value if morsel else None
        if token:
            try:
                token = SessionRegistry.normalize_token(token)
            except DomainError:
                token = None
        if not token:
            require(method == "GET" and path == "/api/session", 401, "SESSION_REQUIRED",
                    "Load the demo session before using this endpoint.")
            token = str(uuid.uuid4())
            cookie = f"{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict"
            if self.server.secure_cookie:
                cookie += "; Secure"
            return token, cookie
        return token, None

    def route(self, method):
        try:
            self.checks()
            path = urllib.parse.urlparse(self.path).path
            if not path.startswith("/api/"):
                require(method == "GET", 405, "METHOD", "Not allowed.")
                return self.static(path)
            user = self.headers.get("X-Demo-User")
            key = self.headers.get("Idempotency-Key")
            if self.server.sessions:
                token, cookie = self.session_token(method, path)
                starts_session = method == "GET" and path == "/api/session"
                with self.server.sessions.access(token, create=starts_session) as svc:
                    result = self.api(method, path, svc, user, key)
                headers = {"Set-Cookie": cookie} if cookie else None
            else:
                with self.server.lock:
                    result = self.api(method, path, self.server.service, user, key)
                headers = None
            self.send(200, result, headers=headers)
        except DomainError as e:
            self.send(e.status, {"error": {"code": e.code, "message": e.message}})
        except Exception:  # never leak internals
            import traceback
            traceback.print_exc()
            self.send(500, {"error": {"code": "INTERNAL", "message": "Something went wrong on the server. Nothing was saved."}})

    def api(self, method, path, svc, user, key):
        if method == "GET" and path == "/api/session":
            return svc.session(user)
        if method == "GET" and path == "/api/notifications":
            return svc.notifications(user)
        if method == "GET" and path == "/api/work":
            return svc.work(user)
        m = re.fullmatch(r"/api/cases/([A-Za-z0-9\-]+)", path)
        if m and method == "GET":
            return svc.case_view(m.group(1), user)
        m = re.fullmatch(r"/api/cases/([A-Za-z0-9\-]+)/actions", path)
        if m and method == "POST":
            return svc.draft_action(m.group(1), user, self.if_match(), key)
        m = re.fullmatch(r"/api/actions/([A-Za-z0-9\-]+)/(edits|submit|decision)", path)
        if m and method == "POST":
            aid, what = m.groups()
            if what == "edits":
                return svc.edit_action(aid, user, self.if_match(), key, self.body())
            if what == "submit":
                return svc.submit_action(aid, user, self.if_match(), key)
            return svc.decide_action(aid, user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/actions/([A-Za-z0-9\-]+)/(proof-checks|verifications)", path)
        if m and method == "POST":
            aid, what = m.groups()
            if what == "proof-checks":
                return svc.run_proof_check(aid, user, self.if_match(), key)
            return svc.decide_obligation(aid, user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/cases/([A-Za-z0-9\-]+)/closure", path)
        if m and method == "POST":
            return svc.recommend_closure(m.group(1), user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/closures/([A-Za-z0-9\-]+)/decision", path)
        if m and method == "POST":
            return svc.decide_closure(m.group(1), user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/records-packages/([A-Za-z0-9\-]+)/acceptance", path)
        if m and method == "POST":
            return svc.accept_package(m.group(1), user, self.if_match(), key)
        m = re.fullmatch(r"/api/extensions/([A-Za-z0-9\-]+)/decision", path)
        if m and method == "POST":
            return svc.decide_extension(m.group(1), user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/requests/([A-Za-z0-9\-]+)/matches", path)
        if m and method == "POST":
            return svc.match_item(m.group(1), user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/review-rounds/([A-Za-z0-9\-]+)(/agent-runs|/decisions|/audit|/return|/draft-edits|/submit)?",
                         path)
        if m:
            rid, tail = m.groups()
            if method == "GET" and not tail:
                return svc.round_view(rid, user)
            if method == "GET" and tail == "/audit":
                svc.user(user)
                return svc.audit(rid)
            if method == "POST" and tail == "/agent-runs":
                return svc.run_check(rid, user, self.if_match(), key)
            if method == "POST" and tail == "/decisions":
                return svc.decide(rid, user, self.if_match(), key, self.body())
            if method == "POST" and tail == "/return":
                return svc.return_round(rid, user, self.if_match(), key, self.body())
            if method == "POST" and tail == "/draft-edits":
                return svc.edit_draft(rid, user, self.if_match(), key, self.body())
            if method == "POST" and tail == "/submit":
                return svc.submit_draft(rid, user, self.if_match(), key)
        m = re.fullmatch(r"/api/assessments/([A-Za-z0-9\-]+)(/approval)?", path)
        if m:
            aid, tail = m.groups()
            if method == "GET" and not tail:
                return svc.assessment_view(aid, user)
            if method == "POST" and tail == "/approval":
                return svc.approve(aid, user, self.if_match(), key, self.body())
        m = re.fullmatch(r"/api/agent-runs/([A-Za-z0-9\-]+)", path)
        if m and method == "GET":
            svc.user(user)
            return svc.agent_run(m.group(1))
        raise DomainError(404, "NOT_FOUND", "No such endpoint.")

    def static(self, path):
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.realpath(os.path.join(WEB, name))
        require(full.startswith(os.path.realpath(WEB) + os.sep) and os.path.isfile(full), 404, "NOT_FOUND", "Not found.")
        with open(full, "rb") as f:
            self.send(200, f.read(), (mimetypes.guess_type(full)[0] or "application/octet-stream") +
                      ("; charset=utf-8" if full.endswith((".html", ".css", ".js")) else ""))


def serve(store, port, host="127.0.0.1", public_origin=None, sessions=None):
    require((store is None) != (sessions is None), 500, "SERVER_CONFIGURATION",
            "Provide either a shared store or a session registry.")
    secure_cookie = False
    if public_origin:
        parsed = urllib.parse.urlsplit(public_origin)
        require(
            parsed.scheme in {"http", "https"} and parsed.netloc and
            parsed.username is None and parsed.password is None and
            parsed.path in {"", "/"} and not parsed.query and not parsed.fragment,
            400, "INVALID_PUBLIC_ORIGIN", "Use an origin containing only an http(s) scheme and host."
        )
        public_origin = f"{parsed.scheme}://{parsed.netloc}"
        secure_cookie = parsed.scheme == "https"
    server = http.server.ThreadingHTTPServer((host, port), Handler)
    server.service = Service(store) if store is not None else None
    server.sessions, server.lock = sessions, threading.Lock()
    server.public_origin, server.secure_cookie = public_origin, secure_cookie
    return server
