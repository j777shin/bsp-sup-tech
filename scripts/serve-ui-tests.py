"""Fresh, fixed-purpose UI test storage; never uses the interactive demo DB."""
import pathlib
import sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
local=root/'.local'
if local.is_symlink():sys.exit('Refusing symlink local storage.')
local.mkdir(exist_ok=True)
for name in ('ui-test.sqlite3','ui-test.sqlite3-wal','ui-test.sqlite3-shm'):
    path=local/name
    if path.is_symlink():sys.exit('Refusing symlink test database.')
    if path.exists():path.unlink()
sys.argv=[str(root/'app/serve.py'),'8766','--demo','--database',str(local/'ui-test.sqlite3')]
from app.backend.http import main
main()
