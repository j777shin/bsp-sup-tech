"""Persistent demo jobs: python3 -m app.backend.worker --help."""
import argparse
import json
import pathlib
import signal
import threading
from .core import require
from .service import ROOT, initialize, evaluate_overdue


def cycle(database):
    from .generation import process_next as generation_next
    from .ram_assistant import process_next as assistant_next
    generated = generation_next(database)
    assisted = assistant_next(database)
    from .analytics_assistant import process_next as analytics_next
    analytics_next(database)
    store = initialize(database)
    try:
        overdue = evaluate_overdue(store)
    finally:
        store.close()
    return {'generationProcessed': bool(generated), 'assistantProcessed': bool(assisted),
            'escalationReviewsCreated': len(overdue['created']), 'asOf': overdue['asOf']}


def main():
    parser = argparse.ArgumentParser(description='One synthetic job cycle, or a single persistent worker with --watch')
    parser.add_argument('--database', default=str(ROOT / '.local/supervision.sqlite3'))
    parser.add_argument('--assistant-mode', choices=('connected', 'demo'), default='connected')
    parser.add_argument('--watch', action='store_true', help='Poll generation queues and evaluate deadlines until stopped')
    parser.add_argument('--interval', type=float, default=1, help='Polling seconds, 0.2..60 (default 1)')
    args = parser.parse_args()
    parser.error('--interval must be between 0.2 and 60 seconds.') if not 0.2 <= args.interval <= 60 else None
    candidate = pathlib.Path(args.database).absolute()
    require(not any(p.is_symlink() for p in [candidate, *candidate.parents] if p != ROOT),
            400, 'UNSAFE_DATABASE', 'Local storage must not use symbolic links.')
    path = candidate.resolve()
    require((ROOT / '.local').resolve() in path.parents, 400, 'UNSAFE_DATABASE',
            'Database must be inside this checkout’s .local directory.')
    require(path.is_file(), 400, 'LOCAL_DATABASE_REQUIRED', 'Start the local demo before running the worker.')
    from .ai_provider import configure_execution_mode
    configure_execution_mode(args.assistant_mode)
    store = initialize(path)
    if args.watch:
        # The demo has one queue owner. An external-mode API never recovers
        # a live worker's runs. A replacement worker reports interrupted calls.
        from .generation import recover_interrupted
        from .ram_assistant import recover_interrupted as recover_assistant
        recover_interrupted(store)
        recover_assistant(store)
        from .analytics_assistant import recover_interrupted as recover_analytics
        recover_analytics(store)
    store.close()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    while True:
        try:
            result = cycle(path)
            if not args.watch or result['generationProcessed'] or result['assistantProcessed'] or result['escalationReviewsCreated']:
                print(json.dumps(result), flush=True)
        except Exception:
            if not args.watch:
                raise
            print('{"status":"cycle_failed","message":"Retrying next cycle; inspect persisted run status."}', flush=True)
        if not args.watch or stop.wait(args.interval):
            break


if __name__ == '__main__':
    main()
