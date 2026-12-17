"""Start the prototype on 127.0.0.1 with isolated, short-lived demo databases.

    python3 app/serve.py                 # 30-minute browser sessions, port 8800
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.backend.http import serve  # noqa: E402
from app.backend.sessions import SessionRegistry  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SESSION_DIR = os.path.join(ROOT, "var", "sessions")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Synthetic supervision prototype")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    ap.add_argument("--public-origin", help="additional exact origin allowed behind a trusted reverse proxy")
    ap.add_argument("--session-dir", default=DEFAULT_SESSION_DIR, help="directory for temporary session databases")
    ap.add_argument("--session-idle-minutes", type=int, default=30, help="reset inactive sessions after this many minutes")
    args = ap.parse_args(argv)
    sessions = SessionRegistry(args.session_dir, idle_timeout=args.session_idle_minutes * 60)
    server = None
    try:
        server = serve(None, args.port, args.host, args.public_origin, sessions=sessions)
        print(f"Prototype on {args.public_origin or f'http://{args.host}:{args.port}'}/  "
              f"(isolated synthetic sessions; {args.session_idle_minutes}-minute idle expiry)")
        server.serve_forever()
    finally:
        if server:
            server.server_close()
        sessions.close()


if __name__ == "__main__":
    main()
