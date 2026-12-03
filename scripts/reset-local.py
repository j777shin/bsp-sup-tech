"""Remove one stopped, checkout-local demo database. Never accepts a URL/path."""
import pathlib
import sys
root=pathlib.Path(__file__).resolve().parents[1]
name=sys.argv[1] if len(sys.argv)>1 else 'supervision.sqlite3'
if pathlib.Path(name).name!=name or not name.endswith('.sqlite3'):
    sys.exit('Pass only a .sqlite3 file name inside .local, never a path or URL.')
base=(root/'.local').resolve()
path=base/name
if (root/'.local').is_symlink() or path.is_symlink():
    sys.exit('Refusing symbolic-link storage.')
# Exclusive lock refuses removal while a live SQLite operation has the file locked.
if path.exists():
    import sqlite3
    connection=sqlite3.connect(str(path),timeout=0,isolation_level=None)
    try:
        connection.execute('BEGIN EXCLUSIVE')
        connection.execute('ROLLBACK')
    except sqlite3.Error:
        sys.exit('Database is busy. Stop the local application first.')
    finally:connection.close()
for suffix in ('','-wal','-shm'):
    candidate=pathlib.Path(str(path)+suffix)
    if candidate.is_symlink():sys.exit('Refusing symbolic-link storage.')
    if candidate.exists():candidate.unlink()
print('Reset local database:',path)
print('Start python3 app/serve.py --demo to recreate the synthetic seed.')
