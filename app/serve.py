"""Serve the repository root for the prototype, with caching turned off.

python3 -m http.server lets the browser keep old copies of the JS modules,
so an edited screen can fail to load until a hard refresh. This sends
Cache-Control: no-store on every file instead.

    python3 app/serve.py            # http://127.0.0.1:8765/app/
    python3 app/serve.py 9000
"""
import functools
import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


class NoCache(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    handler = functools.partial(NoCache, directory=str(ROOT))
    try:
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as e:
        if e.errno != 48 and e.errno != 98:  # address in use (macOS, Linux)
            raise
        sys.exit(f"Port {port} is already in use. The prototype may already be running: "
                 f"open http://127.0.0.1:{port}/app/\nOr start on another port: python3 app/serve.py {port + 1}")
    with srv:
        print(f"Serving {ROOT} at http://127.0.0.1:{port}/app/ (Ctrl+C to stop)")
        srv.serve_forever()
