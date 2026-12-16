"""Start the prototype on 127.0.0.1. Builds the supervisory record from the fixtures first.

    python3 app/serve.py                 # fresh record from data/synthetic, port 8800
    python3 app/serve.py --keep          # keep the existing record (and its audit log)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.backend import loader  # noqa: E402
from app.backend.core import Store  # noqa: E402
from app.backend.http import serve  # noqa: E402

DEFAULT_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "var", "record.sqlite")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Synthetic supervision prototype")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--host", default="127.0.0.1", help="bind address (default: 127.0.0.1)")
    ap.add_argument("--public-origin", help="additional exact origin allowed behind a trusted reverse proxy")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--keep", action="store_true", help="reuse the existing record instead of rebuilding it")
    args = ap.parse_args(argv)
    store = Store(args.db) if args.keep and os.path.exists(args.db) else loader.build(args.db)
    server = serve(store, args.port, args.host, args.public_origin)
    print(f"Prototype on {args.public_origin or f'http://{args.host}:{args.port}'}/  "
          f"(record: {os.path.relpath(args.db)}; synthetic data only)")
    server.serve_forever()


if __name__ == "__main__":
    main()
