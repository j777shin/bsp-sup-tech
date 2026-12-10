#!/usr/bin/env python3
"""Author only this isolated synthetic model/report in the existing approved workspace.

Default is a local plan. --create performs authorized remote authoring; tokens stay
in memory and curl stdin. No unrelated item, permission, capacity or account writes.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import pathlib
import subprocess
import sys
import time
import urllib.parse
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
WORKSPACE = '9c640a15-1952-4921-a6d8-a307a175881d'
NAME = 'BSP Solution 2 Synthetic Analytics'
CODES = ('NPL_RATIO', 'CAR', 'LCR', 'ROA')
TOKENS = {}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def snapshot():
    raw = (ROOT/'synthetic/output/dsp_synthetic_data.json').read_bytes()
    doc = json.loads(raw)
    definitions = {r['indicator_id']: r for r in doc['tables']['IndicatorDefinition'] if r['code'] in CODES}
    periods = [{'period': '%dQ%d' % (2023+(q+3)//4, (q+3)%4+1), 'quarter_order': q,
                'label': '%d Q%d' % (2023+(q+3)//4, (q+3)%4+1)} for q in range(12)]
    allowed = {p['period'] for p in periods}
    latest = {}
    for r in doc['tables']['IndicatorValue']:
        definition = definitions.get(r['indicator_id'])
        if not definition:
            continue
        date = dt.date.fromisoformat(r['reference_period'])
        period = '%dQ%d' % (date.year, (date.month-1)//3+1)
        if period not in allowed:
            continue
        # Latest within each exact source/definition series, never sum/mean ratios.
        key = (r['institution_id'], period, definition['code'], r['indicator_id'], r['source_system'])
        prior = latest.get(key)
        if prior and prior['reference_period'] == r['reference_period'] and prior['value'] != r['value']:
            raise ValueError('Conflicting same-date observations require explicit reconciliation.')
        if prior is None or r['reference_period'] > prior['reference_period']:
            latest[key] = r
    facts = []
    for key, r in sorted(latest.items()):
        facts.append(dict(zip(('institution_id','period','indicator_code','definition_id','source_system'), key),
                          reference_date=r['reference_period'], source_value_id=r['value_id'],
                          value_percentage=float(Decimal(str(r['value']))*100) if r['value'] is not None else None,
                          source_value=r['value'], unit=definitions[r['indicator_id']]['unit']))
    # This fixture has one source series per metric/bank/quarter; refuse silent pooling if that changes.
    series = [(r['institution_id'],r['period'],r['indicator_code']) for r in facts]
    if len(series) != len(set(series)):
        raise ValueError('Multiple source series need a report-level series selector before authoring.')
    tables = {
        'Institutions': [{'institution_id': r['institution_id'], 'name': r['name'],
                          'institution_type': r['institution_type'], 'peer_group_id': r['peer_group_id'],
                          'assets_php_bn': r['total_assets_php_bn']} for r in doc['tables']['Institution']],
        'Metrics': [{k:r[k] for k in ('code','name','unit','direction')} for r in definitions.values()
                    if r['indicator_id'] == next(x['indicator_id'] for x in definitions.values() if x['code']==r['code'])],
        'Periods': periods, 'Facts': facts}
    return {'schema': 'bsp-powerbi-synthetic/v1', 'dataMode': 'Synthetic fictional institutions; no BSP service connected',
            'fixtureSha256': hashlib.sha256(raw).hexdigest(),
            'tablesSha256': hashlib.sha256(canonical(tables).encode()).hexdigest(),
            'tables': tables, 'aggregation': 'Unweighted median of available reported percentages; no pooled denominator',
            'quarterRule': 'Latest dated observation per exact institution/metric/source/definition series in each quarter'}


TYPES = {'assets_php_bn':'double','quarter_order':'int64','value_percentage':'double','source_value':'double'}


def model_definition(source):
    tables = []
    for name, rows in source['tables'].items():
        keys = list(rows[0])
        columns = [{'name': k, 'dataType': TYPES.get(k,'string'), 'sourceColumn': k,
                    'summarizeBy': 'none'} for k in keys]
        if name == 'Periods':
            next(c for c in columns if c['name']=='label')['sortByColumn'] = 'quarter_order'
        def m(value):
            if value is None: return 'null'
            if isinstance(value, (int,float)): return str(value)
            return '"'+str(value).replace('"','""')+'"'
        typed = ', '.join(k+' = '+('number' if TYPES.get(k) else 'text') for k in keys)
        expression = '#table(type table ['+typed+'], {'+', '.join('{'+', '.join(m(r[k]) for k in keys)+'}' for r in rows)+'})'
        table = {'name': name, 'columns': columns, 'partitions':[{'name':name,'mode':'import','source':{'type':'m','expression':[expression]}}]}
        if name == 'Facts':
            table['measures'] = [
                {'name':'Median percentage','expression':'IF(HASONEVALUE(Metrics[code]), MEDIAN(Facts[value_percentage]), BLANK())','formatString':'0.00"%"'},
                {'name':'Observation count','expression':'COUNT(Facts[value_percentage])','formatString':'0'},
                {'name':'Institution count','expression':'DISTINCTCOUNT(Facts[institution_id])','formatString':'0'}]
        tables.append(table)
    relationships = [{'name':'Facts_'+target,'fromTable':'Facts','fromColumn':column,'toTable':target,'toColumn':to,
                      'crossFilteringBehavior':'oneDirection'} for target,column,to in
                     [('Institutions','institution_id','institution_id'),('Periods','period','period'),('Metrics','indicator_code','code')]]
    return {'compatibilityLevel':1600, 'model': {'culture':'en-US','defaultPowerBIDataSourceVersion':'powerBI_V3',
            'tables':tables,'relationships':relationships,
            'annotations':[{'name':'BSP_Synthetic_Source_SHA256','value':source['tablesSha256']},
                           {'name':'BSP_Data_Mode','value':source['dataMode']}]}}


def part(path, value):
    return {'path':path,'payload':base64.b64encode(canonical(value).encode()).decode(),'payloadType':'InlineBase64'}


def report_definition(model_id):
    # Modern PBIR: an actual chart and table, not an empty report shell.
    def field(table, column, measure=False):
        return {('Measure' if measure else 'Column'):{'Expression':{'SourceRef':{'Entity':table}},'Property':column}}
    def projection(table, column, measure=False):
        labels={('Institutions','name'):'Institution',('Metrics','name'):'Metric',('Periods','label'):'Quarter',
                ('Facts','Median percentage'):'Reported percentage',('Facts','Observation count'):'Available observations'}
        return {'field':field(table,column,measure),'queryRef':table+'.'+column,'nativeQueryRef':labels.get((table,column),column)}
    def visual(name, kind, x, y, w, h, roles):
        return {'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.1.0/schema.json',
                'name':name,'position':{'x':x,'y':y,'z':0,'height':h,'width':w,'tabOrder':0},
                'visual':{'visualType':kind,'query':{'queryState':{role:{'projections':projections} for role,projections in roles.items()}},
                          'drillFilterOtherVisuals':True}}
    definitions = [
        part('definition.pbir', {'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json',
                                'version':'4.0','datasetReference':{'byConnection':{'connectionString':'semanticmodelid='+model_id}}}),
        part('definition/version.json',{'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json','version':'2.0.0'}),
        part('definition/report.json',{'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/2.0.0/schema.json',
                                      'themeCollection':{'baseTheme':{'name':'CY24SU02','reportVersionAtImport':'5.55','type':'SharedResources'}}}),
        part('definition/pages/pages.json',{'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.0.0/schema.json',
                                           'pageOrder':['BSPOverview'],'activePageName':'BSPOverview'}),
        part('definition/pages/BSPOverview/page.json',{'$schema':'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json',
                  'name':'BSPOverview','displayName':'Synthetic portfolio | reported ratios','displayOption':'FitToPage','width':1280,'height':800}),
        part('definition/pages/BSPOverview/visuals/BankComparison/visual.json',visual('BankComparison','clusteredBarChart',20,20,760,390,
             {'Category':[projection('Institutions','name')],'Y':[projection('Facts','Median percentage',True)]})),
        part('definition/pages/BSPOverview/visuals/QuarterTrend/visual.json',visual('QuarterTrend','lineChart',800,20,460,390,
             {'Category':[projection('Periods','label')],'Y':[projection('Facts','Median percentage',True)]})),
        part('definition/pages/BSPOverview/visuals/SourceValues/visual.json',visual('SourceValues','tableEx',20,430,1240,350,
             {'Values':[projection('Institutions','name'),projection('Metrics','name'),projection('Periods','label'),
                        projection('Facts','Median percentage',True),projection('Facts','Observation count',True)]}))]
    return {'format':'PBIR','parts':definitions}


def token(resource):
    if resource not in TOKENS:
        p = subprocess.run(['az','account','get-access-token','--resource',resource,'-o','json'],capture_output=True,text=True,timeout=35)
        if p.returncode: raise RuntimeError('Existing Azure CLI identity could not obtain requested audience token.')
        TOKENS[resource] = json.loads(p.stdout)['accessToken']
    return TOKENS[resource]


def request(method, url, body=None):
    parts=urllib.parse.urlsplit(url)
    # Fabric returns this trusted regional operation URL in its Location header.
    # Restrict the additional host to read-only operation/result paths.
    regional=(method=='GET' and parts.hostname=='wabi-us-east2-redirect.analysis.windows.net' and
              __import__('re').fullmatch(r'/v1/operations/[0-9a-f-]{36}(?:/result)?',parts.path))
    if (parts.scheme!='https' or parts.username or parts.password or parts.port not in (None,443) or
            not (parts.hostname in {'api.fabric.microsoft.com','api.powerbi.com'} or regional)):
        raise RuntimeError('Unapproved API host.')
    audience = 'https://analysis.windows.net/powerbi/api' if parts.hostname=='api.powerbi.com' else 'https://api.fabric.microsoft.com/'
    config = 'url = '+json.dumps(url)+'\nrequest = '+json.dumps(method)+'\nheader = "Authorization: Bearer '+token(audience)+'"\n'
    if body is not None:
        config += 'header = "Content-Type: application/json"\ndata = '+json.dumps(canonical(body))+'\n'
    p = subprocess.run(['/usr/bin/curl','--silent','--show-error','--max-time','55','--config','-','--dump-header','-','--write-out','\n%{http_code}'],
                       input=config,capture_output=True,text=True,timeout=60)
    if p.returncode: raise RuntimeError('Trusted HTTPS API transport failed.')
    raw,_,status = p.stdout.rpartition('\n')
    # curl may print proxy CONNECT headers before the actual response.
    blocks = raw.replace('\r\n','\n').split('\n\n'); content=blocks[-1]; header='\n\n'.join(blocks[:-1])
    try: data=json.loads(content) if content.strip() else {}
    except ValueError: data={}
    headers={line.split(':',1)[0].lower():line.split(':',1)[1].strip() for line in header.splitlines() if ':' in line}
    code=int(status)
    if code >= 400:
        error=data.get('error',data); print('API_FAILURE',{'http':code,'code':error.get('errorCode',error.get('code')),'message':error.get('message')})
        raise RuntimeError('Approved API returned HTTP '+str(code))
    return code,data,headers


def create(kind, payload):
    status,data,headers=request('POST','https://api.fabric.microsoft.com/v1/workspaces/'+WORKSPACE+'/'+kind,payload)
    for _ in range(24):
        if status != 202: return data
        location=headers.get('location')
        if not location: raise RuntimeError('Async API omitted operation location.')
        if location.startswith('/v1/operations/'):
            location='https://api.fabric.microsoft.com'+location
        time.sleep(min(15,int(headers.get('retry-after','5'))))
        status,data,headers=request('GET',location)
        if data.get('status')=='Succeeded':
            if kind.endswith('/updateDefinition'):return {}
            _,data,_=request('GET',location.rstrip('/')+'/result');return data
        if data.get('status') in ('Failed','Cancelled'):
            print('OWN_OPERATION_FAILED',data.get('error',{}))
            raise RuntimeError('Remote item creation operation failed.')
        if data.get('status') in ('Running','NotStarted'): status=202;headers['location']=location
    raise RuntimeError('Remote item creation did not finish in the bounded polling window.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--create',action='store_true');parser.add_argument('--resume-model');args=parser.parse_args()
    source=snapshot();(HERE/'source-snapshot.json').write_text(json.dumps(source,indent=2)+'\n')
    print('SYNTHETIC_PLAN',{'institutions':len(source['tables']['Institutions']),'periods':len(source['tables']['Periods']),
                            'metrics':len(source['tables']['Metrics']),'facts':len(source['tables']['Facts']),'sha256':source['tablesSha256']})
    if not args.create:return
    manifest_path=HERE/'published.json'
    if manifest_path.exists():raise RuntimeError('Published manifest already exists; refuse duplicate/unreviewed remote writes.')
    if args.resume_model:
        if not __import__('re').fullmatch('[0-9a-f-]{36}',args.resume_model):raise RuntimeError('Invalid model identity.')
        _,model,_=request('GET','https://api.fabric.microsoft.com/v1/workspaces/'+WORKSPACE+'/semanticModels/'+args.resume_model)
        if model.get('displayName')!=NAME+' Model':raise RuntimeError('Resume is restricted to this exact isolated synthetic model name.')
    else:
        model=create('semanticModels',{'displayName':NAME+' Model','description':'Fictional BSP prototype. Unweighted medians; no institutional data or official ratings.',
                                      'definition':{'parts':[part('model.bim',model_definition(source)),part('definition.pbism',{'version':'5.0','settings':{'qnaEnabled':False}})]}})
    mid=model['id']; now=dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z')
    manifest={'schema':'bsp-powerbi-published/v1','workspaceId':WORKSPACE,'semanticModelId':mid,'modelName':NAME+' Model',
              'source':{k:v for k,v in source.items() if k!='tables'},'publishedAt':now,'reportId':None}
    manifest_path.write_text(json.dumps(manifest,indent=2)+'\n');print('OWN_MODEL_CREATED',{'id':mid})
    # The import partition is a self-contained #table of synthetic constants.
    request('POST','https://api.powerbi.com/v1.0/myorg/groups/'+WORKSPACE+'/datasets/'+mid+'/refreshes',{'type':'full'})
    report=create('reports',{'displayName':NAME,'description':'Fictional synthetic portfolio; source snapshot pinned. Filters are presentation, not authorization.',
                             'definition':report_definition(mid)})
    rid=report['id'];manifest['reportId']=rid;manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')
    _,readback,_=request('GET','https://api.powerbi.com/v1.0/myorg/groups/'+WORKSPACE+'/reports/'+rid)
    if readback.get('datasetId') != mid:raise RuntimeError('Readback model binding mismatch.')
    manifest.update({'reportName':readback['name'],'embedUrl':readback['embedUrl'],'webUrl':readback['webUrl'],
                     'verifiedAt':dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z')})
    manifest_path.write_text(json.dumps(manifest,indent=2)+'\n')
    print('OWN_REPORT_CREATED',{'reportId':rid,'semanticModelId':mid,'embedUrl':manifest['embedUrl']})


if __name__=='__main__':
    main()
