"""Authenticated access to one pinned synthetic Power BI report.

The report contains all twenty fictional institutions. Report filters are never
an authorization boundary, so partial bank scopes cannot receive a report token.
No token is returned by status(), persisted, or sent to logging. HTTP integration
must use the normal server session and Cache-Control: no-store for embed().
"""
import datetime as dt
import hashlib
import json
import pathlib
import re
import secrets
import subprocess
import urllib.parse
import urllib.request
from .core import DomainError, require

ROOT = pathlib.Path(__file__).resolve().parents[2]
PUBLISHED = ROOT/'scripts/powerbi/published.json'
SNAPSHOT = ROOT/'scripts/powerbi/source-snapshot.json'
WORKSPACE = '9c640a15-1952-4921-a6d8-a307a175881d'
ALL_INSTITUTIONS = frozenset('INS-%04d' % i for i in range(1,21))
FILTER_MAP = {'period':{'table':'Periods','column':'period'},
              'institutionType':{'table':'Institutions','column':'institution_type'},
              'institutionId':{'table':'Institutions','column':'institution_id'},
              'indicatorCode':{'table':'Metrics','column':'code'}}
_UUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')


def _eligible(actor):
    return isinstance(actor,dict) and ALL_INSTITUTIONS <= set(actor.get('institutions',[]))


def _manifest():
    try:
        manifest = json.loads(PUBLISHED.read_text())
        source = json.loads(SNAPSHOT.read_text())
        raw = json.dumps(source['tables'],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
        require(hashlib.sha256(raw).hexdigest()==manifest['source']['tablesSha256'],503,'POWERBI_SNAPSHOT_INVALID','The pinned analytical snapshot could not be verified.')
        require(manifest['workspaceId']==WORKSPACE and all(_UUID.fullmatch(manifest.get(k,'')) for k in ('reportId','semanticModelId')),
                503,'POWERBI_NOT_CONFIGURED','A verified synthetic report is not configured.')
        url=urllib.parse.urlsplit(manifest['embedUrl'])
        require(url.scheme=='https' and url.hostname=='app.powerbi.com' and url.path=='/reportEmbed' and
                urllib.parse.parse_qs(url.query).get('reportId')==[manifest['reportId']] and not url.username and not url.password,
                503,'POWERBI_INVALID_URL','The configured report embed route is invalid.')
        web=urllib.parse.urlsplit(manifest['webUrl'])
        require(web.scheme=='https' and web.hostname=='app.powerbi.com' and not web.username and not web.password and
                web.path=='/groups/'+WORKSPACE+'/reports/'+manifest['reportId'],
                503,'POWERBI_INVALID_URL','The configured authenticated report link is invalid.')
        return manifest
    except DomainError:
        raise
    except Exception:
        raise DomainError(503,'POWERBI_NOT_CONFIGURED','A verified synthetic report is not configured.') from None


def status(actor, *, native_adjustments=False):
    require(actor is not None,401,'UNAUTHENTICATED','Sign in to view analytical report access.')
    result={'configured':False,'available':False,'dataMode':'Synthetic fictional institutions',
            'requiresFullPortfolioScope':True,'filterMap':FILTER_MAP,
            'nativeAdjustments':bool(native_adjustments),'reportReflectsNativeAdjustments':False,
            'contextNotice':'Native structured facts provide the assistant context. Power BI visual selections are not assistant context.',
            'snapshotNotice':('Working corrections differ from this fixed Power BI snapshot. Use native analytics for corrected values.'
                              if native_adjustments else 'Power BI uses a pinned source snapshot; native working corrections are not synchronized.'),
            'tokenType':'Embed'}
    if not _eligible(actor):
        return {**result,'code':'POWERBI_SCOPE_REQUIRED','message':'This report includes all 20 fictional institutions. A full portfolio identity is required; filters cannot restrict access.'}
    try:
        manifest=_manifest()
    except DomainError as error:
        return {**result,'code':error.code,'message':error.message}
    return {**result,'configured':True,'available':True,'message':'Real Power BI report with a pinned synthetic source snapshot.',
            **{k:manifest[k] for k in ('workspaceId','reportId','semanticModelId','reportName','embedUrl','webUrl','publishedAt','verifiedAt','source')}}


def _token():
    try:
        process=subprocess.run(['az','account','get-access-token','--resource','https://analysis.windows.net/powerbi/api','-o','json'],
                               capture_output=True,text=True,timeout=20,check=False)
        require(process.returncode==0,503,'POWERBI_AUTHENTICATION_FAILED','The approved Power BI identity could not authenticate. Native analysis remains available.')
        data=json.loads(process.stdout)
        token=data.get('accessToken')
        require(isinstance(token,str) and 20<len(token)<=65536 and not any(ord(c)<33 for c in token),
                503,'POWERBI_AUTHENTICATION_FAILED','Power BI authentication returned no usable token.')
        expires=int(data['expires_on'])
        require(expires>int(dt.datetime.now(dt.timezone.utc).timestamp())+60,
                503,'POWERBI_AUTHENTICATION_FAILED','The approved Power BI session must be refreshed.')
        return token, dt.datetime.fromtimestamp(expires,dt.timezone.utc).isoformat().replace('+00:00','Z')
    except DomainError:
        raise
    except Exception:
        raise DomainError(503,'POWERBI_AUTHENTICATION_FAILED','The approved Power BI identity could not authenticate. Native analysis remains available.') from None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _read_report(manifest, token):
    url='https://api.powerbi.com/v1.0/myorg/groups/'+WORKSPACE+'/reports/'+manifest['reportId']
    request=urllib.request.Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/json'})
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request,timeout=20) as response:
            raw=response.read(1024*1024+1)
            require(len(raw)<=1024*1024,502,'POWERBI_METADATA_INVALID','Power BI report metadata exceeded the supported size.')
            return json.loads(raw)
    except DomainError:
        raise
    except Exception:
        raise DomainError(503,'POWERBI_REPORT_UNAVAILABLE','The configured Power BI report could not be verified. Native analysis remains available.') from None


def _generate_token(manifest, operator_token):
    # The privileged operator bearer never crosses the server boundary. The
    # issued token permits viewing exactly this synthetic report and model.
    body={'datasets':[{'id':manifest['semanticModelId']}],
          'reports':[{'id':manifest['reportId'],'allowEdit':False}], 'lifetimeInMinutes':15}
    request=urllib.request.Request('https://api.powerbi.com/v1.0/myorg/GenerateToken',
            data=json.dumps(body,allow_nan=False).encode(),
            headers={'Authorization':'Bearer '+operator_token,'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.build_opener(_NoRedirect()).open(request,timeout=20) as response:
            raw=response.read(1024*1024+1)
            require(len(raw)<=1024*1024,502,'POWERBI_TOKEN_INVALID','Power BI returned an invalid scoped token response.')
            return json.loads(raw)
    except DomainError:
        raise
    except Exception:
        raise DomainError(503,'POWERBI_SCOPED_TOKEN_UNAVAILABLE','A report-scoped Power BI view token could not be issued. Native analysis remains available.') from None


def embed(actor, *, native_adjustments=False, token_supplier=None, report_reader=None, embed_token_supplier=None):
    require(actor is not None,401,'UNAUTHENTICATED','Sign in to view the analytical report.')
    require(_eligible(actor),403,'POWERBI_SCOPE_REQUIRED','This full portfolio report requires access to all 20 fictional institutions. Report filters are not security.')
    result=status(actor,native_adjustments=native_adjustments)
    require(result['available'],503,result.get('code','POWERBI_NOT_CONFIGURED'),result['message'])
    operator_token,_=(token_supplier or _token)()
    report=(report_reader or _read_report)(result,operator_token)
    require(report.get('id')==result['reportId'] and report.get('datasetId')==result['semanticModelId'] and
            report.get('embedUrl')==result['embedUrl'],503,'POWERBI_REPORT_CHANGED','The report or semantic-model binding changed. Reverify the pinned report before embedding.')
    scoped=(embed_token_supplier or _generate_token)(result,operator_token)
    token,expiration=scoped.get('token'),scoped.get('expiration')
    require(isinstance(token,str) and 20<len(token)<=65536 and not any(ord(c)<33 for c in token) and
            not secrets.compare_digest(token,operator_token),502,'POWERBI_TOKEN_INVALID','Power BI returned no usable report-scoped view token.')
    try:
        # Azure timestamps may contain seven fractional digits; Python 3.9
        # accepts six. Keep the bounded timestamp, never infer a lifetime.
        normalized=re.sub(r'(\.\d{6})\d+(?=Z|[+-])',r'\1',expiration)
        expires=dt.datetime.fromisoformat(normalized.replace('Z','+00:00'))
        seconds=(expires-dt.datetime.now(dt.timezone.utc)).total_seconds()
        valid=expires.tzinfo is not None and 30<seconds<=16*60
    except Exception:
        valid=False
    require(valid,502,'POWERBI_TOKEN_INVALID','Power BI returned no valid bounded view-token expiration.')
    return {**result,'accessToken':token,'expiration':expiration,'allowEdit':False,
            'scope':{'reports':[result['reportId']],'datasets':[result['semanticModelId']]}}
