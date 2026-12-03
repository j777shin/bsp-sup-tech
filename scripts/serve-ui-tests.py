"""Fresh, fixed-purpose UI test storage; never uses the interactive demo DB."""
import os
import pathlib
import sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
# Browser regression tests never inherit a live Azure connection.
for key in tuple(os.environ):
    if key.startswith('AZURE_OPENAI_'):os.environ.pop(key)
local=root/'.local'
if local.is_symlink():sys.exit('Refusing symlink local storage.')
local.mkdir(exist_ok=True)
for name in ('ui-test.sqlite3','ui-test.sqlite3-wal','ui-test.sqlite3-shm'):
    path=local/name
    if path.is_symlink():sys.exit('Refusing symlink test database.')
    if path.exists():path.unlink()
port=int(os.environ.get('BSP_UI_PORT','8781'))
if not 1024<=port<=65535:sys.exit('Invalid local test port.')
sys.argv=[str(root/'app/serve.py'),str(port),'--demo','--session-cookie-name','bsp_evidence_ai_ui8781','--database',str(local/'ui-test.sqlite3')]
from app.backend.http import main
main()
