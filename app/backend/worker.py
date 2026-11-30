"""Idempotent local overdue evaluation: python3 -m app.backend.worker."""
from .core import Store, require
from .service import ROOT, initialize, evaluate_overdue

def main():
    path = ROOT/'.local/supervision.sqlite3'
    require(path.exists(),400,'LOCAL_DATABASE_REQUIRED','Start the local demo before running the worker.')
    store = initialize(path)
    try:
        result = evaluate_overdue(store)
        print('Escalation reviews created:',len(result['created']),'as of',result['asOf'])
    finally:
        store.close()

if __name__=='__main__':
    main()
