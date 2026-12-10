"""Scope, binding and pinned-data checks. Mocked auth is not a live render claim."""
import copy
import datetime as dt
import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from app.backend import powerbi
from app.backend.core import DomainError

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bsp_powerbi_provision',ROOT/'scripts/powerbi/provision.py')
provision=importlib.util.module_from_spec(spec);spec.loader.exec_module(provision)
FULL={'id':'portfolio-viewer','role':'analyst','institutions':sorted(powerbi.ALL_INSTITUTIONS)}
PARTIAL={'id':'officer','role':'officer','institutions':['INS-0007','INS-0011']}


class PowerBITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        path=pathlib.Path(self.temp.name)
        self.source=provision.snapshot()
        self.manifest={'workspaceId':powerbi.WORKSPACE,'reportId':'11111111-1111-1111-1111-111111111111',
                       'semanticModelId':'22222222-2222-2222-2222-222222222222','reportName':provision.NAME,
                       'embedUrl':'https://app.powerbi.com/reportEmbed?reportId=11111111-1111-1111-1111-111111111111',
                       'webUrl':'https://app.powerbi.com/groups/'+powerbi.WORKSPACE+'/reports/11111111-1111-1111-1111-111111111111',
                       'publishedAt':'2026-12-08T00:00:00Z','verifiedAt':'2026-12-08T00:00:00Z',
                       'source':{k:v for k,v in self.source.items() if k!='tables'}}
        self.published=path/'published.json';self.snapshot=path/'source.json'
        self.write()
        for name,value in [('PUBLISHED',self.published),('SNAPSHOT',self.snapshot)]:
            p=patch.object(powerbi,name,value);p.start();self.addCleanup(p.stop)

    def write(self):
        self.published.write_text(json.dumps(self.manifest));self.snapshot.write_text(json.dumps(self.source))

    def readback(self, metadata, token):
        return {'id':metadata['reportId'],'datasetId':metadata['semanticModelId'],'embedUrl':metadata['embedUrl']}

    def scoped(self, metadata, operator):
        expires=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=10)).isoformat().replace('+00:00','Z')
        return {'token':'fake-report-scoped-token-not-real','expiration':expires}

    def test_anonymous_cannot_obtain_status_or_token(self):
        for call in (powerbi.status,powerbi.embed):
            with self.assertRaises(DomainError) as e:call(None)
            self.assertEqual(e.exception.status,401)

    def test_partial_scope_denied_before_auth_or_network(self):
        for actor in (PARTIAL,{'role':'analyst','institutions':FULL['institutions'][:-1]}, {'role':'reviewer','institutions':[]}):
            status=powerbi.status(actor)
            self.assertFalse(status['available']);self.assertNotIn('embedUrl',status);self.assertNotIn('reportId',status)
            with self.assertRaises(DomainError) as e:
                powerbi.embed(actor,token_supplier=lambda:self.fail('Auth must not run'))
            self.assertEqual(e.exception.code,'POWERBI_SCOPE_REQUIRED')

    def test_full_scope_status_contains_no_token_and_exact_source_identity(self):
        result=powerbi.status(FULL)
        self.assertTrue(result['available']);self.assertNotIn('accessToken',result)
        self.assertEqual(result['source']['tablesSha256'],self.source['tablesSha256'])
        self.assertEqual(result['filterMap']['period'],{'table':'Periods','column':'period'})

    def test_native_corrections_are_explicit_mismatch(self):
        result=powerbi.status(FULL,native_adjustments=True)
        self.assertTrue(result['nativeAdjustments']);self.assertFalse(result['reportReflectsNativeAdjustments'])
        self.assertIn('differ',result['snapshotNotice'])

    def test_embed_returns_token_only_after_exact_binding_readback(self):
        operator='fake-operator-bearer-not-real'
        result=powerbi.embed(FULL,token_supplier=lambda:(operator,'2099-01-01T00:00:00Z'),report_reader=self.readback,embed_token_supplier=self.scoped)
        self.assertEqual(result['accessToken'],'fake-report-scoped-token-not-real');self.assertEqual(result['tokenType'],'Embed')
        self.assertFalse(result['allowEdit']);self.assertNotIn(operator,json.dumps(result))
        self.assertEqual(result['scope'],{'reports':[self.manifest['reportId']],'datasets':[self.manifest['semanticModelId']]})

    def test_operator_bearer_echo_is_never_returned(self):
        operator='fake-sensitive-operator-token'
        def echoed(meta, token):return {**self.scoped(meta,token),'token':token}
        with self.assertRaises(DomainError) as error:
            powerbi.embed(FULL,token_supplier=lambda:(operator,'2099-01-01T00:00:00Z'),report_reader=self.readback,embed_token_supplier=echoed)
        self.assertEqual(error.exception.code,'POWERBI_TOKEN_INVALID');self.assertNotIn(operator,str(error.exception))

    def test_generate_token_uses_only_exact_view_report_and_dataset(self):
        from unittest.mock import MagicMock
        opener=MagicMock();opener.open.return_value.__enter__.return_value.read.return_value=json.dumps(self.scoped({},'')).encode()
        with patch('app.backend.powerbi.urllib.request.build_opener',return_value=opener):
            powerbi._generate_token(self.manifest,'fake-operator')
        request=opener.open.call_args.args[0]
        self.assertEqual(request.full_url,'https://api.powerbi.com/v1.0/myorg/GenerateToken')
        self.assertEqual(json.loads(request.data),{'datasets':[{'id':self.manifest['semanticModelId']}],
                         'reports':[{'id':self.manifest['reportId'],'allowEdit':False}],'lifetimeInMinutes':15})

    def test_unbounded_or_expired_embed_token_expiration_is_rejected(self):
        for expiration in ('2099-01-01T00:00:00Z','2000-01-01T00:00:00Z','not-a-time'):
            with self.assertRaises(DomainError):
                powerbi.embed(FULL,token_supplier=lambda:('operator','ignored'),report_reader=self.readback,
                              embed_token_supplier=lambda meta,token:{'token':'fake-scoped-token-not-real','expiration':expiration})

    def test_wrong_report_model_or_url_is_rejected(self):
        for key in ('id','datasetId','embedUrl'):
            def wrong(meta,tok):
                result=self.readback(meta,tok);result[key]='unexpected';return result
            with self.assertRaises(DomainError) as e:
                powerbi.embed(FULL,token_supplier=lambda:('fake','2099-01-01T00:00:00Z'),report_reader=wrong)
            self.assertEqual(e.exception.code,'POWERBI_REPORT_CHANGED')

    def test_tampered_snapshot_does_not_receive_token(self):
        self.source['tables']['Facts'][0]['value_percentage']=999;self.write()
        result=powerbi.status(FULL);self.assertEqual(result['code'],'POWERBI_SNAPSHOT_INVALID')
        with self.assertRaises(DomainError):powerbi.embed(FULL,token_supplier=lambda:self.fail('Auth must not run'))

    def test_untrusted_or_wrong_report_url_fails_closed(self):
        for url in ('https://app.powerbi.com.evil.invalid/reportEmbed?reportId='+self.manifest['reportId'],
                    'http://app.powerbi.com/reportEmbed?reportId='+self.manifest['reportId'],
                    'https://app.powerbi.com/reportEmbed?reportId=other'):
            self.manifest['embedUrl']=url;self.write();self.assertFalse(powerbi.status(FULL)['available'])

    def test_cli_failure_does_not_reflect_sensitive_stderr(self):
        p=subprocess.CompletedProcess([],1,'','private-token-or-account-detail')
        with patch('app.backend.powerbi.subprocess.run',return_value=p):
            with self.assertRaises(DomainError) as e:powerbi._token()
        self.assertNotIn('private-token',str(e.exception));self.assertEqual(e.exception.code,'POWERBI_AUTHENTICATION_FAILED')

    def test_expired_cli_token_rejected(self):
        data={'accessToken':'fake-valid-shaped-token','expires_on':1}
        with patch('app.backend.powerbi.subprocess.run',return_value=subprocess.CompletedProcess([],0,json.dumps(data),'')):
            with self.assertRaises(DomainError):powerbi._token()

    def test_snapshot_has_exact_coverage_and_preserves_missing_lcr(self):
        tables=self.source['tables']
        self.assertEqual(len(tables['Institutions']),20);self.assertEqual(len(tables['Periods']),12);self.assertEqual(len(tables['Metrics']),4)
        self.assertEqual(tables['Periods'][0]['period'],'2023Q4');self.assertEqual(tables['Periods'][-1]['period'],'2026Q3')
        facts=tables['Facts'];self.assertEqual(len(facts),876)
        self.assertEqual(len([r for r in facts if r['indicator_code']=='LCR']),13*12)
        self.assertEqual(len({(r['institution_id'],r['period'],r['indicator_code']) for r in facts}),len(facts))
        for r in facts:
            self.assertAlmostEqual(r['value_percentage'],100*r['source_value'])
            self.assertTrue(r['source_value_id']);self.assertTrue(r['definition_id']);self.assertTrue(r['source_system'])

    def test_model_uses_explicit_relationships_and_unweighted_median(self):
        model=provision.model_definition(self.source)['model'];self.assertEqual(len(model['relationships']),3)
        facts=next(t for t in model['tables'] if t['name']=='Facts')
        median=next(m for m in facts['measures'] if m['name']=='Median percentage')
        self.assertEqual(median['expression'],'IF(HASONEVALUE(Metrics[code]), MEDIAN(Facts[value_percentage]), BLANK())')
        self.assertNotIn('Web.Contents',json.dumps(model));self.assertNotIn('Sql.Database',json.dumps(model))

    def test_pbir_has_real_visuals_and_exact_model_binding(self):
        import base64
        definition=provision.report_definition(self.manifest['semanticModelId'])
        parts={p['path']:json.loads(base64.b64decode(p['payload'])) for p in definition['parts']}
        self.assertEqual(parts['definition.pbir']['datasetReference']['byConnection']['connectionString'],'semanticmodelid='+self.manifest['semanticModelId'])
        visuals=[v for k,v in parts.items() if k.endswith('/visual.json')]
        self.assertEqual(len(visuals),3);self.assertIn('lineChart',[v['visual']['visualType'] for v in visuals])


if __name__=='__main__':unittest.main()
