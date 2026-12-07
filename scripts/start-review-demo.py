"""Start a local synthetic colleague review; --fresh creates new storage, never deletes."""
import argparse,datetime,pathlib,sys
root=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from app.backend.http import main
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fresh',action='store_true',help='Create a new timestamped synthetic database; preserve all earlier sessions.')
parser.add_argument('--port',type=int,default=8784)
args=parser.parse_args()
if not 1024<=args.port<=65535:parser.error('Choose a local port between 1024 and 65535.')
base=root/'.local'
if base.is_symlink():parser.error('Refusing symlink storage.')
base.mkdir(exist_ok=True)
name='jeongmin-review-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.sqlite3' if args.fresh else 'jeongmin-review.sqlite3'
print('Review URL: http://127.0.0.1:'+str(args.port)+'/app/#/home?workInstitution=INS-0007&workScope=all',flush=True)
print('Fresh sessions preserve all earlier databases. Fictional institution: Sample Thrift Bank 07; Q3 2026; scenario date shown in the app.',flush=True)
sys.argv=[str(root/'app/serve.py'),str(args.port),'--demo','--assistant-mode','demo','--database',str(base/name),'--session-cookie-name','bsp_jeongmin_'+str(args.port)]
main()
