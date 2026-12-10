import csv
import json
import io
import tempfile
import pathlib
import unittest
import copy
import subprocess
import time
from unittest.mock import patch
from app.backend import service, analytics, evidence, ai_provider, analytics_assistant
from app.backend.core import DomainError,uid

class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'analytics.sqlite3';self.s=service.initialize(self.path)
    def tearDown(self):self.s.close();self.temp.cleanup()
    def read(self,actor='officer',**q):return analytics.read(self.s,service.IDENTITIES[actor],{'institution':'INS-0007','period':'2026Q3',**q},service.fixture())
    def cmd(self,name,rid,payload,actor='officer',iid='INS-0007',key=None,revision=None):
        row=self.s.lookup(rid)[1]
        return service.command(self.s,service.IDENTITIES[actor],{'command':name,'resourceId':rid,'institutionId':iid,'payload':payload},revision if revision is not None else row['revision'] if row else 0,key or uid('key'))
    def capture(self):
        m=self.read()['detail']['selected'];return self.cmd('analytics.capture',uid('ANCAP'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','factsHash':m['factsHash']})
    def adjust(self,value='7.2'):
        m=self.read()['detail']['selected'];return self.cmd('analytics.adjust','ANIN-INS-0007-2026Q3-NPL_RATIO',{'indicatorCode':'NPL_RATIO','period':'2026Q3','factsHash':m['factsHash'],'valuePercent':value,'reason':'Synthetic report reconciliation for this exact source.'})
    def test_consistent_filters_periods_medians_and_export(self):
        all_=self.read('portfolio-viewer');self.assertEqual(20,len(all_['rows']));self.assertEqual('4.05',all_['summary']['currentMedian']);self.assertEqual(12,len(all_['trend']))
        thrift=self.read('portfolio-viewer',analyticsType='thrift_bank');self.assertLess(len(thrift['rows']),20);self.assertTrue(all(r['institutionType']=='thrift_bank' for r in thrift['rows']))
        bank=self.read('portfolio-viewer',analyticsInstitution='INS-0007');self.assertEqual(1,len(bank['rows']));self.assertEqual('6.8',bank['summary']['currentMedian'])
        prior=self.read('portfolio-viewer',analyticsInstitution='INS-0007',period='2026Q2');self.assertEqual('6.1',prior['summary']['currentMedian'])
        export=list(csv.DictReader(io.StringIO(analytics.export_csv(bank))));self.assertEqual(1,len(export));self.assertEqual('6.8',export[0]['NPL_RATIO (%)']);self.assertEqual('0.7',export[0]['Change (pp)'])
        historic=self.read('portfolio-viewer',period='2024Q2');self.assertTrue(historic['rows']);self.assertIsNone(historic['detail']['assessment'])
        self.assertEqual('2024Q2',service.workspace(self.s,service.IDENTITIES['officer'],{'institution':'INS-0007','period':'2024Q2'})['period']['id'])
    def test_analytics_workspace_keeps_large_legacy_history_out_of_interactive_payload(self):
        d=service.workspace(self.s,service.IDENTITIES['portfolio-viewer'],{'institution':'INS-0007','period':'2026Q3','analytics':'1'})
        self.assertEqual(20,len(d['analytics']['rows']));self.assertLess(len(json.dumps(d).encode()),2_000_000)
        self.assertTrue(d['ramApplication']);self.assertTrue(d['resources']['EvidenceVersion'])

    def test_monthly_closing_policy_missing_denominators_and_peer_scope(self):
        d=self.read(metric='LCR');m=d['detail']['selected'];self.assertEqual('2026-09-30',m['current']['referenceDate']);self.assertEqual('131',m['current']['value'])
        self.assertEqual(2,m['peer']['authorizedMembers']);self.assertIn('no pooled ratios',d['method'])
        rural=self.read('portfolio-viewer',analyticsType='rural_bank',metric='LCR');self.assertGreater(rural['summary']['missing'],0)
        for r in rural['rows']:
            metric=next(m for m in r['metrics'] if m['code']=='LCR')
            if metric['current']['quality']=='missing':self.assertIsNone(metric['current']['value'])
        self.assertEqual(2,len(self.read()['rows']))
        with self.assertRaises(DomainError):self.read(analyticsInstitution='INS-0001')
        with self.assertRaises(DomainError):self.cmd('overdue.evaluate','readonly',{},actor='portfolio-viewer')
        with self.assertRaises(DomainError):self.cmd('analytics.capture','readonly',{},actor='portfolio-viewer')
    def test_capture_context_is_stable_and_corrections_invalidate_derived_work_without_rewriting(self):
        assessment=self.s.get('Assessment','ASM-INS-0007');capture=self.capture();source=self.s.get('EvidenceVersion',capture['evidenceVersionId']);before=source.copy()
        self.assertEqual(capture['factsHash'],self.read()['detail']['selected']['factsHash'])
        self.assertTrue(all(self.s.get('EvidenceVersion',r['versionId'])['institutionId']=='INS-0007' for r in source['provenance']['inputs']))
        self.adjust();m=self.read()['detail']['selected'];self.assertEqual('7.2',m['current']['value']);self.assertEqual('1.1',m['change']);self.assertTrue(m['current']['working'])
        with self.assertRaises(DomainError) as e:evidence.assert_current_inputs(self.s,source)
        self.assertEqual('SOURCE_CORRECTED',e.exception.code);self.assertEqual(before,self.s.get('EvidenceVersion',source['id']));self.assertEqual(assessment,self.s.get('Assessment',assessment['id']))
        self.assertTrue(any(r['id']==capture['evidenceVersionId'] for r in self.s.list('CorrectionNotice','INS-0007')[-1]['affectedWork']))
        self.s.close();self.s=service.initialize(self.path);self.assertEqual('7.2',self.read()['detail']['selected']['current']['value'])
    def test_generic_source_correction_requires_reconciliation_then_recovers(self):
        capture=self.capture();source=self.s.get('EvidenceVersion',capture['evidenceVersionId']);ref=source['provenance']['inputs'][-1]
        self.cmd('evidence.correct',ref['documentId'],{'version':'2','content':'Reporting team corrected the synthetic source; numerical reconciliation needed.','reason':'Source correction.'})
        self.assertEqual('source_review_required',self.read()['detail']['selected']['current']['quality'])
        self.assertTrue(self.read()['nativeAdjustments'])
        with self.assertRaises(DomainError):self.capture()
        self.adjust('7.3');self.assertEqual('7.3',self.read()['detail']['selected']['current']['value']);self.assertTrue(self.capture()['evidenceVersionId'])
        adjusted=self.read()['detail']['selected']['current']
        doc=self.s.get('EvidenceVersion',adjusted['evidenceVersionId'])['documentId']
        self.cmd('evidence.correct',doc,{'version':'5','content':'A later correction requires reconciliation.','reason':'Corrected working source.'})
        self.assertEqual('source_review_required',self.read()['detail']['selected']['current']['quality']);self.assertTrue(self.read()['nativeAdjustments'])
    def test_equal_date_conflicts_are_not_averaged_or_silently_selected(self):
        old=self.s.get('SourceIndicatorValue','IV-0007-NPL_RATIO-2026Q3')
        with self.s.transaction():self.s.create('SourceIndicatorValue','IV-CONFLICT','INS-0007',{**old,'value':'.09'},immutable=True)
        current=self.read()['detail']['selected']['current'];self.assertIsNone(current['value']);self.assertEqual('ambiguous',current['quality'])
    def test_real_baselines_are_scope_correct_reproducible_and_input_sensitive(self):
        dsib=self.read('portfolio-viewer',institution='INS-0001')['detail']['selected']['baseline'];self.assertTrue(dsib['anomaly']);self.assertIsNone(dsib['forecast'])
        initial=self.read()['detail']['selected']['baseline'];self.assertIsNone(initial['anomaly']);self.assertEqual(4,len(initial['forecast']['points']));self.assertEqual(2,initial['forecast']['backtestN'])
        self.adjust('7.4');changed=self.read()['detail']['selected']['baseline'];self.assertNotEqual(initial['forecast']['points'],changed['forecast']['points']);self.assertEqual(changed,self.read()['detail']['selected']['baseline'])
    def test_baselines_never_mix_series_or_compress_missing_quarters(self):
        original=self.read()['detail']['selected']['series']
        for field,value in [('definitionId','new-definition'),('source','different-source'),('unit','different-unit'),('value',None)]:
            changed=copy.deepcopy(original);changed[-1][field]=value
            self.assertEqual({'anomaly':None,'forecast':None},analytics._baseline(changed,'INS-0007','thrift_bank'))
            self.assertEqual({'anomaly':None,'forecast':None},analytics._baseline(changed,'INS-0001','universal_commercial_bank'))
        missing=copy.deepcopy(original);missing[-3]['value']=None
        self.assertIsNone(analytics._baseline(missing,'INS-0007','thrift_bank')['forecast'])
        # Actual source-definition succession yields the same unavailable result.
        doc=service.fixture();old=next(d for d in doc['tables']['IndicatorDefinition'] if d['code']=='NPL_RATIO')
        successor={**old,'indicator_id':'IND-NPL-ANALYTICS-NEXT','effective_from':'2026-07-01','version':old['version']+1};old['effective_to']='2026-07-01';doc['tables']['IndicatorDefinition'].append(successor)
        raw=self.s.get('SourceIndicatorValue','IV-0007-NPL_RATIO-2026Q3')
        with self.s.transaction():self.s.create('SourceIndicatorValue','IV-SUCCESSOR','INS-0007',{**raw,'indicator_id':successor['indicator_id']},immutable=True)
        selected=analytics.read(self.s,service.IDENTITIES['officer'],{'institution':'INS-0007','period':'2026Q3'},doc)['detail']['selected']
        self.assertEqual(successor['indicator_id'],selected['definitionId']);self.assertIsNone(selected['change']);self.assertIsNone(selected['baseline']['forecast'])

    def test_external_worker_restart_reports_interruption_and_preserves_saved_context(self):
        folder=service.ROOT/'.local';folder.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='analytics-restart-',dir=folder) as tmp:
            path=pathlib.Path(tmp)/'worker.sqlite3';s=service.initialize(path)
            capture=s.create('AnalyticalCapture','CAPTURE-RESTART','INS-0007',{'period':'2026Q3','indicatorCode':'NPL_RATIO'},immutable=True)
            note=s.create('AnalyticalNote','NOTE-RESTART','INS-0007',{'text':'Officer material retained.','period':'2026Q3','indicatorCode':'NPL_RATIO','captureId':capture['id']},immutable=True)
            s.create('AnalyticalExplanation','RUN-RESTART','INS-0007',{'status':'running','requestedBy':'officer','captureId':capture['id'],'period':'2026Q3','indicatorCode':'NPL_RATIO'});s.close()
            process=subprocess.Popen(['python3','-m','app.backend.worker','--watch','--assistant-mode','demo','--database',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                end=time.monotonic()+10
                while time.monotonic()<end:
                    s=service.initialize(path);run=s.get('AnalyticalExplanation','RUN-RESTART');s.close()
                    if run['status']=='failed':break
                    time.sleep(.1)
                self.assertEqual('failed',run['status']);self.assertEqual('WORKER_INTERRUPTED',run['errorCode'])
                s=service.initialize(path);self.assertEqual(note,s.get('AnalyticalNote',note['id']));self.assertEqual(capture,s.get('AnalyticalCapture',capture['id']));s.close()
            finally:process.terminate();process.wait(timeout=10)

    def test_invalid_adjustments_and_stale_facts_are_atomic(self):
        original=self.read()['detail']['selected']['factsHash']
        for value in ['NaN','101','-1','infinity']:
            with self.assertRaises(DomainError):self.adjust(value)
        self.assertEqual([],self.s.list('AnalyticalInput','INS-0007'));self.adjust()
        with self.assertRaises(DomainError) as e:self.cmd('analytics.capture',uid('ANCAP'),{'period':'2026Q3','indicatorCode':'NPL_RATIO','factsHash':original})
        self.assertEqual('ANALYTICS_CHANGED',e.exception.code)
    def test_live_boundary_explanation_validates_exact_sources_preserves_notes_and_detects_delayed_correction(self):
        capture=self.capture();source=self.s.get('EvidenceVersion',capture['evidenceVersionId']);test=self
        class Fake:
            configuration_id='fixture-config';model_id='test-only-not-live';execution_metadata={'usage':{'total_tokens':5},'apiFamily':'chat_completions'}
            def generate(self,manifest):return {'proposedWording':'Observed analytical change; causes remain unverified.','citations':[{'versionId':source['id'],'startLine':1,'endLine':3,'quote':'\n'.join(source['content'].splitlines()[:3])}],'evidenceGaps':['Corroborating documentation was not supplied.']}
        fake=Fake();payload={'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'question':'explain'}
        with patch.object(ai_provider,'configuration_status',return_value={'configured':True,'simulated':False}),patch.object(ai_provider,'AzureProvider',return_value=fake):
            run=self.cmd('analytics.explain',uid('ANEXP'),payload);analytics_assistant.process_next(self.path,provider=fake)
            saved=self.s.get('AnalyticalExplanation',run['id']);self.assertEqual('ready',saved['status']);v=self.s.get('AnalyticalExplanationVersion',saved['versionId'])
            note=self.cmd('analytics.saveNote',uid('NOTE'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'text':v['proposedWording']+' Human edited.'})
            delayed=self.cmd('analytics.explain',uid('ANEXP'),payload);self.adjust('7.5');analytics_assistant.process_next(self.path,provider=fake)
            self.assertEqual('conflicted',self.s.get('AnalyticalExplanation',delayed['id'])['status']);self.assertEqual(note,self.s.get('AnalyticalNote',note['id']))
        self.assertEqual([],self.s.list('RAMApplication','INS-0007'))
    def test_unavailable_explanation_is_honest_and_manual_material_persists(self):
        capture=self.capture()
        with patch.object(ai_provider,'configuration_status',return_value={'configured':False}):
            run=self.cmd('analytics.explain',uid('ANEXP'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'question':'comparison'})
        self.assertEqual('not_configured',run['status']);self.assertEqual('unavailable',run['inferenceMode'])
        note=self.cmd('analytics.saveNote',uid('NOTE'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'text':'Manual investigation remains available.'});self.s.close();self.s=service.initialize(self.path);self.assertEqual(note,self.s.get('AnalyticalNote',note['id']))

    def test_captured_document_correction_before_or_during_inference_cannot_publish_old_explanation(self):
        for timing in ('before_request','queued','during_generation'):
            with self.subTest(timing=timing):
                capture=self.capture();source=self.s.get('EvidenceVersion',capture['evidenceVersionId']);test=self
                note=self.cmd('analytics.saveNote',uid('NOTE'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'text':'Retain this exact saved investigation material.'})
                def correct():test.cmd('evidence.correct',source['documentId'],{'version':'2','content':'Corrected analytical package; inspect before using.','reason':'Synthetic captured document correction.'})
                class Fake:
                    configuration_id='correction-test';model_id='test-only-not-live'
                    def generate(self,manifest):
                        if timing=='during_generation':correct()
                        return {'proposedWording':'Original analytical package, now requiring verification.','citations':[{'versionId':source['id'],'startLine':1,'endLine':3,'quote':'\n'.join(source['content'].splitlines()[:3])}],'evidenceGaps':['Verification required.']}
                fake=Fake()
                with patch.object(ai_provider,'configuration_status',return_value={'configured':True,'simulated':False}),patch.object(ai_provider,'AzureProvider',return_value=fake):
                    if timing=='before_request':
                        correct()
                        with self.assertRaises(DomainError) as error:self.cmd('analytics.explain',uid('ANEXP'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'question':'explain'})
                        self.assertEqual('SOURCE_CORRECTED',error.exception.code);continue
                    run=self.cmd('analytics.explain',uid('ANEXP'),{'indicatorCode':'NPL_RATIO','period':'2026Q3','captureId':capture['id'],'question':'explain'})
                    if timing=='queued':correct()
                    analytics_assistant.process_next(self.path,provider=fake)
                result=self.s.get('AnalyticalExplanation',run['id']);self.assertEqual('conflicted',result['status']);self.assertEqual('SOURCE_CORRECTED',result['errorCode']);self.assertFalse(result.get('versionId'))
                self.assertEqual(source,self.s.get('EvidenceVersion',source['id']));self.assertEqual(note,self.s.get('AnalyticalNote',note['id']))
