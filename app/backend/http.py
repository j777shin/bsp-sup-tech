"""HTTP transport for local demos and trusted reverse-proxy deployments."""
import argparse
import http.cookies
import http.server
import json
import mimetypes
import pathlib
import re
import sqlite3
import sys
import threading
import urllib.parse
from .core import DomainError, require, utc_now
from . import service

MAX_BODY = 1024 * 1024


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = 'BSP-Local/1'

    def log_message(self, fmt, *args):
        # Never log request bodies, cookies or query content.
        sys.stderr.write('%s %s\n' % (self.command, self.path.split('?')[0]))

    def send(self, status, content, content_type='application/json; charset=utf-8', cookie=None, filename=None):
        if isinstance(content,(dict,list)):
            content = json.dumps(content,ensure_ascii=False,allow_nan=False).encode()
        elif isinstance(content,str):
            content = content.encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length',str(len(content)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' https://*.analysis.windows.net https://*.powerbi.com; frame-src https://app.powerbi.com https://*.analysis.windows.net; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if cookie:
            cookie_name = getattr(self.server, 'session_cookie_name', 'bsp_session')
            secure = '; Secure' if getattr(self.server, 'secure_cookie', False) else ''
            self.send_header('Set-Cookie',f'{cookie_name}={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800{secure}')
        if filename:
            self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(content)

    def origin_check(self):
        host = self.headers.get('Host','')
        allowed_hosts = getattr(
            self.server, 'allowed_hosts',
            {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'},
        )
        allowed_origins = getattr(
            self.server, 'allowed_origins',
            {f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}'},
        )
        require(host in allowed_hosts,403,'INVALID_HOST','This host may not access the service.')
        origin = self.headers.get('Origin')
        require(not origin or origin in allowed_origins,403,'INVALID_ORIGIN','Cross-origin requests are not permitted.')
        require(self.headers.get('Sec-Fetch-Site') not in ('cross-site',),403,'INVALID_ORIGIN','Cross-site requests are not permitted.')

    def body(self):
        require(self.headers.get('Content-Type','').split(';')[0]=='application/json',415,'UNSUPPORTED_CONTENT','Use application/json.')
        try:
            length = int(self.headers.get('Content-Length','0'))
        except ValueError:
            raise DomainError(400,'INVALID_LENGTH','Invalid content length.')
        require(0<length<=MAX_BODY,413,'IMPORT_TOO_LARGE','Request must be between 1 byte and 1 MiB.')
        try:
            return json.loads(self.rfile.read(length),parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
        except (ValueError,UnicodeError):
            raise DomainError(400,'INVALID_JSON','Provide valid JSON without non-finite numbers.')

    def do_GET(self):
        self.route('GET')

    def do_POST(self):
        self.route('POST')

    def route(self,method):
        store = None
        try:
            self.origin_check()
            path = urllib.parse.urlsplit(self.path).path
            if not path.startswith('/api/'):
                require(method=='GET',405,'METHOD_NOT_ALLOWED','Method not allowed.')
                self.static(path)
                return
            store = service.Store(self.server.database)
            if path == '/api/health' and method == 'GET':
                from .ai_provider import configuration_status
                store.conn.execute('SELECT 1').fetchone()
                self.send(200, {'status': 'ok', 'dataMode': 'synthetic',
                                'identityMode': 'local_demo',
                                'assistant': configuration_status(),
                                'workers': getattr(self.server, 'worker_mode', 'embedded'),
                                'externalIntegrations': 'unconfigured'})
                return
            cookie = http.cookies.SimpleCookie()
            try:
                cookie.load(self.headers.get('Cookie',''))
            except http.cookies.CookieError:
                pass
            cookie_name = getattr(self.server, 'session_cookie_name', 'bsp_session')
            actor = service.session(store,cookie.get(cookie_name).value if cookie.get(cookie_name) else None)
            if path=='/api/session':
                if method=='POST':
                    body = self.body()
                    require(isinstance(body,dict) and set(body)=={'identity'},422,'INVALID_IDENTITY','Provide only the demo identity.')
                    token,actor = service.new_session(store,body['identity'])
                    self.send(200,service.session_info(actor),cookie=token)
                elif not actor:
                    token,actor = service.new_session(store,'officer')
                    self.send(200,service.session_info(actor),cookie=token)
                else:
                    self.send(200,service.session_info(actor))
                return
            require(actor,401,'SESSION_REQUIRED','Open the local demo session first.')
            if method=='GET' and path=='/api/bootstrap':
                self.send(200,service.filtered_fixture(actor))
            elif method=='GET' and path=='/api/workspace':
                query = {k:v[-1] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
                self.send(200,service.workspace(store,actor,query))
            elif method=='GET' and re.fullmatch(r'/api/evidence/[A-Za-z0-9_-]+/(content|download)',path):
                rid = path.split('/')[3]
                version = store.get('EvidenceVersion',rid)
                require(version,404,'NOT_FOUND','Evidence version not found.')
                service.authorize(actor,version['institutionId'])
                self.send(200,version['content'],'text/plain; charset=utf-8',filename='synthetic-evidence.txt' if path.endswith('/download') else None)
            elif method=='POST' and path=='/api/command':
                body = self.body()
                match = re.fullmatch(r'"(\d+)"',self.headers.get('If-Match',''))
                revision = int(match[1]) if match else None
                result = service.command(store,actor,body,revision,self.headers.get('Idempotency-Key'))
                self.send(200,result)
            elif method=='GET' and re.fullmatch(r'/api/communications/[A-Za-z0-9_-]+/download', path):
                from .communications import render
                artifact = store.get('CommunicationArtifact', path.split('/')[3])
                require(artifact, 404, 'NOT_FOUND', 'Saved communication not found.')
                service.authorize(actor, artifact['institutionId'])
                self.send(200, render(artifact), 'text/html; charset=utf-8', filename='synthetic-supervisory-communication.html')
            elif method=='GET' and path=='/api/powerbi/embed':
                from . import analytics, powerbi
                query = {k:v[-1] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
                data=analytics.read(store,actor,query,service.fixture())
                embedded=powerbi.embed(actor,native_adjustments=data['nativeAdjustments'])
                with store.transaction():
                    store.audit(actor,'powerbi.view_token_issued','PowerBIReport',embedded['reportId'],None,details={'reportId':embedded['reportId'],'semanticModelId':embedded['semanticModelId'],'filters':data['filters'],'snapshot':embedded['source']['tablesSha256'],'expiration':embedded['expiration'],'scope':'all 20 fictional institutions; visual selections not captured'})
                self.send(200,embedded)
            elif method=='GET' and path=='/api/analytics/export':
                from .analytics import read, export_csv
                query = {k:v[-1] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
                self.send(200, export_csv(read(store,actor,query,service.fixture())), 'text/csv; charset=utf-8', filename='filtered-supervisory-analytics.csv')
            elif method=='GET' and path=='/api/export':
                query = {k:v[-1] for k,v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).items()}
                data = service.workspace(store,actor,query)
                if query.get('format') == 'brief':
                    from .case_brief import render
                    self.send(200,render(data,query),'text/html; charset=utf-8',filename='synthetic-case-brief.html')
                else:
                    self.send(200,data,filename='synthetic-supervision.json')
            else:
                raise DomainError(404,'NOT_FOUND','Endpoint not found.')
        except DomainError as exc:
            self.send(exc.status,{'error':{'code':exc.code,'message':exc.message}})
        except (ValueError,TypeError,KeyError) as exc:
            self.send(422,{'error':{'code':'VALIDATION_ERROR','message':'Invalid command content; check the fields and resource relationships.'}})
        except sqlite3.Error:
            self.send(503,{'error':{'code':'STORAGE_UNAVAILABLE','message':'The local database is busy or unavailable. Retry with the same command key.'}})
        except Exception:
            import traceback
            traceback.print_exc()
            self.send(500,{'error':{'code':'INTERNAL_ERROR','message':'An unexpected error occurred. Your command can be retried with the same key.'}})
        finally:
            if store:
                store.close()

    def static(self,path):
        if path in ('/','/app','/app/'):
            path = '/app/index.html'
        decoded = urllib.parse.unquote(path)
        require(decoded.startswith('/app/') and not any(p.startswith('.') for p in pathlib.PurePosixPath(decoded).parts),404,'NOT_FOUND','Asset not found.')
        target = (service.ROOT/decoded.lstrip('/')).resolve()
        base = (service.ROOT/'app').resolve()
        require(base in target.parents and target.is_file() and target.suffix in ('.js','.css','.html','.svg','.png','.jpeg','.jpg','.ico','.woff2') and 'backend' not in target.parts,404,'NOT_FOUND','Asset not found.')
        self.send(200,target.read_bytes(),mimetypes.guess_type(str(target))[0] or 'application/octet-stream')


def main():
    parser = argparse.ArgumentParser(description='Synthetic supervision application')
    parser.add_argument('port',nargs='?',type=int,default=8765)
    parser.add_argument('--demo',action='store_true',help='Explicitly enable synthetic local identities and fixture seed')
    parser.add_argument('--database',default=str(service.ROOT/'.local/supervision.sqlite3'))
    parser.add_argument('--session-cookie-name',default='bsp_session',help='Use a distinct cookie name for parallel local previews')
    parser.add_argument('--assistant-mode',choices=('connected','demo'),default='connected',help='Explicit deterministic demonstration or approved connected provider; never automatic fallback')
    parser.add_argument('--workers',choices=('embedded','external'),default='embedded',help='Run generation jobs here or in the separate demo worker')
    parser.add_argument('--container-demo',action='store_true',help='Bind inside a demo container; publish its port on host loopback only')
    parser.add_argument('--public-port',type=int,help='Loopback published port for the container demo (same as internal port by default)')
    parser.add_argument('--host',default='127.0.0.1',help='Bind address; public deployment should only use an internal container network')
    parser.add_argument('--public-origin',help='Exact HTTPS origin allowed through a trusted reverse proxy')
    args = parser.parse_args()
    parser.error('Session cookie name must contain 1–80 letters, numbers, underscores or hyphens.') if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',args.session_cookie_name) else None
    parser.error('Local demo identities must be explicitly enabled with --demo.') if not args.demo else None
    parser.error('Use ports between 1024 and 65535.') if not 1024 <= args.port <= 65535 or (args.public_port is not None and not 1024 <= args.public_port <= 65535) else None
    parser.error('--public-port requires --container-demo.') if args.public_port is not None and not args.container_demo else None
    if args.public_origin:
        try:
            origin = urllib.parse.urlsplit(args.public_origin)
            valid_origin = (
                origin.scheme == 'https'
                and origin.hostname
                and origin.port is None
                and origin.netloc == origin.hostname
                and origin.path in ('', '/')
                and not origin.query
                and not origin.fragment
            )
        except ValueError:
            valid_origin = False
        if not valid_origin:
            parser.error('--public-origin must be an HTTPS origin without credentials or a port')
        allowed_host = origin.hostname.lower()
        allowed_origin = 'https://' + allowed_host
        secure_cookie = True
    else:
        allowed_host = None
        allowed_origin = None
        secure_cookie = False
    candidate=pathlib.Path(args.database).absolute()
    require(not (service.ROOT/'.local').is_symlink() and not any(p.is_symlink() for p in [candidate,*candidate.parents] if p!=service.ROOT),400,'UNSAFE_DATABASE','Local storage must not use symbolic links.')
    database = candidate.resolve()
    # A separate, checkout-local directory is the only allowed database destination.
    require((service.ROOT/'.local').resolve() in database.parents,400,'UNSAFE_DATABASE','Database must be inside this checkout’s .local directory.')
    from .ai_provider import configure_execution_mode
    configure_execution_mode(args.assistant_mode)
    store = service.initialize(database)
    from .generation import recover_interrupted
    if args.workers == 'embedded':
        recover_interrupted(store)
    from .ram_assistant import recover_interrupted as recover_assistant
    if args.workers == 'embedded':
        recover_assistant(store)
        from .analytics_assistant import recover_interrupted as recover_analytics
        recover_analytics(store)
    store.close()
    bind_host = '0.0.0.0' if args.container_demo else args.host
    server = http.server.ThreadingHTTPServer((bind_host,args.port),Handler)
    server.database = database
    server.session_cookie_name = args.session_cookie_name
    server.public_port = args.public_port or args.port
    server.worker_mode = args.workers
    public_port = args.public_port or args.port
    server.allowed_hosts = {allowed_host} if allowed_host else {f'127.0.0.1:{public_port}',f'localhost:{public_port}'}
    server.allowed_origins = {allowed_origin} if allowed_origin else {f'http://127.0.0.1:{public_port}',f'http://localhost:{public_port}'}
    server.secure_cookie = secure_cookie
    server.worker_mode = args.workers
    print(f'Synthetic supervision listening on {bind_host}:{args.port}\nDatabase: {database}\nIdentity: local demo sessions; not enterprise authentication',flush=True)
    stop = threading.Event()
    def background():
        from .generation import process_next
        while not stop.wait(1):
            try:
                process_next(database)
            except Exception:
                # A failed iteration is retried; no business approval is exercised.
                pass
    worker = threading.Thread(target=background, daemon=True)
    if args.workers == 'embedded':
        worker.start()
    def assistant_background():
        from .ram_assistant import process_next
        while not stop.wait(1):
            try:
                process_next(database)
                from .analytics_assistant import process_next as explain_next
                explain_next(database)
            except Exception:
                # Provider details and source text never go to request logs.
                # Claimed runs remain recoverable after a process interruption.
                pass
    assistant_worker = threading.Thread(target=assistant_background, daemon=True)
    if args.workers == 'embedded':
        assistant_worker.start()
    try:
        with server:
            server.serve_forever()
    finally:
        stop.set()
        if args.workers == 'embedded':
            worker.join(timeout=3)
            assistant_worker.join(timeout=3)
