import copy
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from app.backend import service, nbfi, analytics, capabilities, powerbi
from app.backend.core import DomainError, uid, digest

class NBFITests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'nbfi.sqlite3'
        self.s=service.initialize(self.path)
    def tearDown(self):
        self.s.close();self.temp.cleanup()
    def read(self,who='nbfi-officer',period='2026Q3',**q):
        return service.workspace(self.s,service.IDENTITIES[who],{'institution':nbfi.ID,'period':period,'hub':'1',**q})
    def cmd(self,name,payload,who='nbfi-officer',rid=None,key=None):
        rid=rid or uid('NB');old=self.s.lookup(rid)[1]
        return service.command(self.s,service.IDENTITIES[who],{'command':name,'resourceId':rid,'institutionId':nbfi.ID,'payload':payload},old['revision'] if old else 0,key or uid('key'))
    def draft(self):
        d=self.read()['nbfi']
        return self.cmd('nbfi.saveFollowup',{'period':'2026Q3','factsHash':d.get('factsHash'),'text':'Reconcile the reported pledged advances and verify the candidate branch locations.','deadline':'2026-12-21'})
    def review(self,draft,**overrides):
        return self.cmd('nbfi.reviewFollowup',{'period':'2026Q3','draftId':draft['id'],'contentHash':draft['contentHash'],'decision':'wording_reviewed','reason':'Exact wording and source evidence inspected; no dispatch or authority decision.',**overrides},who='nbfi-reviewer')
    def correct(self,content):
        return self.cmd('evidence.correct',{'version':'2','content':content,'reason':'Correct the fictional NBFI documentary return.'},rid='EVDOC-NBFI-2026Q3')['version']
    def test_additive_upgrade_preserves_every_bank_resource_and_source_correction(self):
        self.s.close();self.path=pathlib.Path(self.temp.name)/'old.sqlite3'
        # Model old startup without deleting any immutable production records.
        with patch.object(nbfi,'seed',return_value=None):self.s=service.initialize(self.path)
        before=[tuple(r) for r in self.s.conn.execute("SELECT * FROM resources WHERE institution_id LIKE 'INS-%' ORDER BY kind,id")]
        self.s.close();self.s=service.initialize(self.path)
        self.assertEqual(2,len(self.s.list('EvidenceDocument',nbfi.ID)))
        self.assertEqual(before,[tuple(r) for r in self.s.conn.execute("SELECT * FROM resources WHERE institution_id LIKE 'INS-%' ORDER BY kind,id")])
        source=json.loads(self.s.get('EvidenceVersion',self.s.get('EvidenceDocument','EVDOC-NBFI-2026Q3')['currentVersionId'])['content']);source['figuresPHPmn']['pastDueAdvances']='20';v=self.correct(json.dumps(source))
        self.s.close();self.s=service.initialize(self.path)
        self.assertEqual(v['id'],self.s.get('EvidenceDocument','EVDOC-NBFI-2026Q3')['currentVersionId'])
        self.assertEqual('16.00',self.read()['nbfi']['metrics'][1]['current'])
    def test_nbfi_is_discoverable_but_banks_and_published_snapshot_remain_bank_only(self):
        d=service.workspace(self.s,service.IDENTITIES['portfolio-viewer'],{'institution':'INS-0007','period':'2026Q3','hub':'1','analytics':'1'})
        self.assertEqual((21,20,1),(d['institutionHub']['coverage']['masterCount'],d['institutionHub']['coverage']['bankCount'],d['institutionHub']['coverage']['nbfiCount']))
        self.assertEqual(20,len(d['analytics']['rows']));self.assertEqual('6.8',next(r for r in d['analytics']['rows'] if r['id']=='INS-0007')['metrics'][0]['current']['value'])
        self.assertNotIn(nbfi.ID,powerbi.ALL_INSTITUTIONS)
        self.assertEqual(20,len(service.fixture()['tables']['Institution']))
        with self.assertRaises(DomainError) as error:self.read('officer')
        self.assertEqual(403,error.exception.status)
        rows=self.read('portfolio-viewer',instClass='pawnshop_nbfi')['institutionHub']['matches']
        self.assertEqual([nbfi.ID],[r['institution_id'] for r in rows])
    def test_descriptive_arithmetic_and_candidate_locations_are_exact_and_not_regulatory(self):
        d=self.read()['nbfi'];self.assertTrue(d['available'])
        self.assertEqual(['150.00','12.00','1.00'],[m['current'] for m in d['metrics']])
        self.assertEqual(['30.00','4.22','-0.80'],[m['change'] for m in d['metrics']])
        self.assertEqual('0.00',d['balanceDifferencePHPmn']);self.assertEqual(2,len(d['sources']))
        self.assertTrue(all(r['psgcCode'] is None and r['candidateCity']=='Quezon City' for r in d['locations']))
        self.assertIn('not a bank NPL',d['pastDueDefinition'])
        q2=self.read(period='2026Q2')['nbfi'];self.assertTrue(all(m['previous'] is None for m in q2['metrics']))
        old=self.read(period='2024Q2')['nbfi'];self.assertFalse(old['available']);self.assertEqual([],old['metrics'])
    def test_bank_models_rules_and_authority_commands_are_rejected_on_server(self):
        for name in ('indicators.import','rule.publish','analytics.capture','analytics.adjust','capability.saveInputs','assessment.start','assessment.applyRAM','generation.request','action.propose','ramAssistant.request'):
            with self.subTest(name=name),self.assertRaises(DomainError) as error:self.cmd(name,{})
            self.assertEqual('NOT_APPLICABLE',error.exception.code)
        for code in ('idea','alert','pulse'):
            self.assertFalse(capabilities.eligible(nbfi.catalogue(service.fixture()),nbfi.ID,code))
        with self.assertRaises(DomainError) as error:analytics.read(self.s,service.IDENTITIES['portfolio-viewer'],{'institution':nbfi.ID},service.fixture())
        self.assertEqual('NOT_APPLICABLE',error.exception.code)
        for route in ('w1','w2','w3','w5','w6','m1'):
            d=self.read(route=route);self.assertEqual({},d['prototypeViews']);self.assertIsNone(d['selectedAssessmentId'])
        for kind in ('Assessment','AssessmentVersion','FindingVersion','Rule','Observation','RAMApplication','Action'):
            self.assertEqual([],self.s.list(kind,nbfi.ID),kind)
    def test_followup_versions_review_retry_scope_and_restart_preserve_no_authority(self):
        draft=self.draft();review=self.review(draft)
        self.assertEqual(draft['contentHash'],review['contentHash']);self.assertTrue(review['noAuthorityTransition'])
        self.assertEqual('not_sent',draft['dispatchMode'])
        with self.assertRaises(DomainError):self.review(draft)
        with self.assertRaises(DomainError):self.review(draft,contentHash='wrong')
        with self.assertRaises(DomainError):self.cmd('nbfi.reviewFollowup',{},who='nbfi-officer')
        with self.assertRaises(DomainError):self.cmd('nbfi.saveFollowup',{},who='portfolio-viewer')
        self.s.close();self.s=service.initialize(self.path)
        self.assertEqual(draft,self.s.get('NBFIFollowupDraft',draft['id']))
        self.assertEqual('current',self.read()['nbfi']['drafts'][0]['contextStatus'])
        self.assertEqual([],self.s.list('RAMApplication',nbfi.ID));self.assertEqual([],self.s.list('Action',nbfi.ID))
    def test_corrected_source_preserves_old_work_but_blocks_new_review_and_stale_save(self):
        draft=self.draft();before=self.read()['nbfi'];source=json.loads(self.s.get('EvidenceVersion',before['sources'][0]['versionId'])['content']);source['figuresPHPmn']['pastDueAdvances']='20';self.correct(json.dumps(source))
        self.assertEqual('stale',self.read()['nbfi']['drafts'][0]['contextStatus'])
        with self.assertRaises(DomainError) as error:self.review(draft)
        self.assertEqual('SOURCE_CORRECTED',error.exception.code)
        with self.assertRaises(DomainError):self.cmd('nbfi.saveFollowup',{'period':'2026Q3','factsHash':before['factsHash'],'text':'Old context','deadline':'2026-12-21'})
        self.assertEqual(draft,self.s.get('NBFIFollowupDraft',draft['id']))
        self.assertIn(draft['id'],{r['id'] for r in self.s.list('CorrectionNotice',nbfi.ID)[-1]['affectedWork']})
    def test_unreadable_or_unbounded_source_does_not_fall_back_to_valid_old_values(self):
        initial=self.s.get('EvidenceVersion',self.s.get('EvidenceDocument','EVDOC-NBFI-2026Q3')['currentVersionId'])
        self.correct('not valid JSON');d=self.read()['nbfi'];self.assertFalse(d['available']);self.assertTrue(d['sourceReviewRequired']);self.assertEqual([],d['metrics'])
        with self.assertRaises(DomainError):self.draft()
        self.assertEqual(initial,self.s.get('EvidenceVersion',initial['id']))
    def test_same_request_replay_returns_one_draft_and_unauthorized_replay_is_denied(self):
        data=self.read()['nbfi'];payload={'period':'2026Q3','factsHash':data['factsHash'],'text':'Review documentary support.','deadline':'2026-12-21'};rid=uid('NB');key=uid('key')
        first=self.cmd('nbfi.saveFollowup',payload,rid=rid,key=key)
        # HTTP retries keep the original If-Match instead of reading the new resource revision.
        body={'command':'nbfi.saveFollowup','resourceId':rid,'institutionId':nbfi.ID,'payload':payload}
        self.assertEqual(first,service.command(self.s,service.IDENTITIES['nbfi-officer'],body,0,key))
        with self.assertRaises(DomainError):service.command(self.s,service.IDENTITIES['officer'],body,0,key)
        with self.assertRaises(DomainError):service.command(self.s,service.IDENTITIES['portfolio-viewer'],body,0,key)
        self.assertEqual(1,len(self.s.list('NBFIFollowupDraft',nbfi.ID)))

    def test_changed_management_definition_does_not_create_a_false_quarter_comparison(self):
        source=self.s.get('EvidenceVersion',self.s.get('EvidenceDocument','EVDOC-NBFI-2026Q2')['currentVersionId'])
        report=json.loads(source['content']);report['pastDueDefinition']='More than90days past the redemption date; different fictional management definition.'
        self.cmd('evidence.correct',{'version':'2','content':json.dumps(report),'reason':'Correct the prior management definition.'},rid=source['documentId'])
        data=self.read()['nbfi'];metric=data['metrics'][1]
        self.assertEqual('12.00',metric['current']);self.assertIsNone(metric['previous']);self.assertIsNone(metric['change'])
        self.assertIn('definitions differ',metric['comparisonIssue']);self.assertEqual(report['pastDueDefinition'],metric['previousDefinition']);self.assertIn('30days',metric['currentDefinition'].replace(' ',''))
        self.assertEqual('30.00',data['metrics'][0]['change']);self.assertEqual('-0.80',data['metrics'][2]['change'])

    def test_duplicate_documentary_fields_are_ambiguous_instead_of_last_value_wins(self):
        source=self.s.get('EvidenceVersion',self.s.get('EvidenceDocument','EVDOC-NBFI-2026Q3')['currentVersionId'])
        contradictory=source['content'].replace('"assets": "150"','"assets": "150", "assets": "999"')
        self.assertNotEqual(source['content'],contradictory);self.correct(contradictory)
        data=self.read()['nbfi'];self.assertFalse(data['available']);self.assertTrue(data['sourceReviewRequired']);self.assertEqual([],data['metrics'])
        with self.assertRaises(DomainError):self.draft()
        self.assertEqual(source,self.s.get('EvidenceVersion',source['id']))
