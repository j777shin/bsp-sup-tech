import copy
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from app.backend import service,supervisory_tasks,capabilities
from app.backend.core import DomainError,uid

class InstitutionWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'institutions.sqlite3';self.s=service.initialize(self.path)
    def tearDown(self):self.s.close();self.temp.cleanup()
    def read(self,actor='officer',**query):return service.workspace(self.s,service.IDENTITIES[actor],{'institution':'INS-0007','period':'2026Q3','hub':'1',**query})
    def cmd(self,name,rid,payload,actor='officer',iid='INS-0007',key=None,revision=None):
        row=self.s.lookup(rid)[1]
        return service.command(self.s,service.IDENTITIES[actor],{'command':name,'resourceId':rid,'institutionId':iid,'payload':payload},revision if revision is not None else row['revision'] if row else 0,key or uid('key'))
    def note(self,tool='virtual-assistant',refs=None):return self.cmd('task.saveNote',uid('NOTE'),{'period':'2026Q3','tool':tool,'text':'Inspect the source and resolve documentary gaps before judgment.','evidenceVersionIds':['EVDV-INS-0007-1'] if refs is None else refs})
    def action_reply(self):
        a=self.cmd('action.propose',uid('ACT'),{'concernId':'CON-INS-0007','findingVersionId':'FNV-INS-0007-baseline','terms':'Provide return reconciliation and board review evidence.','deadline':'2026-12-21','requiredItems':[{'id':'return','label':'Portfolio reconciliation'},{'id':'board','label':'Board review evidence'}],'commitments':[{'id':'verify','label':'Verify remediation','deadline':'2026-12-21'}]})
        a=self.cmd('action.authorize',a['id'],{'termsHash':a['termsHash'],'reason':'Independent exact terms review.'},actor='reviewer')
        self.cmd('action.issue',a['id'],{'mode':'simulated','dispatchReference':'SIM-INSTITUTIONS-NO-SEND','reason':'Synthetic simulated issuance.'})
        self.respond(a['id'])
        return self.s.get('Action',a['id']),self.s.list('Response','INS-0007')[-1]
    def respond(self,aid):return self.cmd('action.respond',aid,{'items':[{'itemId':'return','content':'Fictional portfolio reconciliation received. Board evidence remains outstanding.','evidenceVersionIds':['EVDV-INS-0007-1']}],'commitmentClaims':[],'reason':'Actual partial synthetic response.'})
    def prepare(self,a,r):return self.cmd('replyReview.prepare',uid('RR'),{'period':'2026Q3','actionId':a['id'],'responseId':r['id']})
    def draft(self,review):return self.cmd('replyReview.save',uid('DRAFT'),{'period':'2026Q3','reviewId':review['id'],'text':review['proposedText']+' Request the outstanding board evidence.'})

    def test_master_coverage_scoped_search_filters_and_profile(self):
        d=self.read('portfolio-viewer');h=d['institutionHub'];self.assertEqual(21,len(h['rows']));self.assertEqual(6,len(h['coverage']['types']));self.assertFalse(h['coverage']['authoritative']);self.assertIn('NBFI',h['coverage']['rosterGap'])
        self.assertEqual({'INS-0007','INS-0011'},{b['institution_id'] for b in self.read()['institutionHub']['rows']})
        self.assertEqual('Sample Thrift Bank 07',self.read('portfolio-viewer',instSearch='INS-0007')['institutionHub']['matches'][0]['name'])
        self.assertEqual(7,len(self.read('portfolio-viewer',instClass='rural_bank')['institutionHub']['matches']))
        self.assertTrue(all(b['financialStatus']=='partial' for b in self.read('portfolio-viewer',instData='partial')['institutionHub']['matches']))
        for bank in h['rows']:
            selected=self.read('portfolio-viewer',institution=bank['institution_id'])
            self.assertEqual(bank['institution_id'],selected['institutionHub']['profile']['institution_id'])
            if bank['institution_id']=='NBFI-0001':
                self.assertIsNone(selected['institutionHub']['financial']);self.assertTrue(selected['nbfi']['available'])
            else:self.assertEqual(bank['institution_id'],selected['institutionHub']['financial']['id'])
        with self.assertRaises(DomainError):self.read(institution='INS-0001')
    def test_institution_without_financial_results_remains_in_authorized_directory(self):
        document=service.fixture();document['tables']['IndicatorValue']=[r for r in document['tables']['IndicatorValue'] if r['institution_id']!='INS-0020']
        path=pathlib.Path(self.temp.name)/'no-financial.sqlite3'
        with patch.object(service,'fixture',return_value=document):
            s=service.initialize(path)
            try:d=service.workspace(s,service.IDENTITIES['portfolio-viewer'],{'institution':'INS-0020','period':'2026Q3','hub':'1','instData':'unavailable'})
            finally:s.close()
        self.assertEqual(21,d['institutionHub']['coverage']['authorizedCount']);self.assertEqual(['INS-0020'],[b['institution_id'] for b in d['institutionHub']['matches']]);self.assertEqual(0,d['institutionHub']['profile']['availableMetrics'])
    def test_historical_context_has_no_current_assessment_or_saved_output(self):
        self.note();d=self.read(period='2024Q2');self.assertEqual('2024Q2',d['institutionHub']['period']);self.assertEqual(0,d['institutionHub']['profile']['assessmentCount']);self.assertEqual([],d['supervisoryTasks']['notes'])
        c=capabilities.read(self.s,service.IDENTITIES['dsib-officer'],'INS-0001','2024Q2',service.fixture())
        self.assertFalse(next(r for r in c['capabilities'] if r['id']=='idea')['eligible'])
    def test_source_retrieval_and_saved_material_are_exact_scoped_and_durable(self):
        d=self.read(question='credit documentation');self.assertTrue(d['supervisoryTasks']['matches'])
        for m in d['supervisoryTasks']['matches']:
            source=self.s.get('EvidenceVersion',m['versionId']);self.assertEqual('INS-0007',source['institutionId']);self.assertEqual(source['content'].splitlines()[m['startLine']-1],m['quote'])
        note=self.note();self.assertEqual('human_authored',note['inferenceMode']);before=self.s.get('Assessment','ASM-INS-0007')
        self.s.close();self.s=service.initialize(self.path);self.assertEqual(note,self.s.get('SupervisoryTaskNote',note['id']));self.assertEqual(before,self.s.get('Assessment','ASM-INS-0007'))
    def test_note_authorization_replay_and_current_sources(self):
        payload={'period':'2026Q3','tool':'brains','text':'Human working scope.','evidenceVersionIds':[]};rid=uid('NOTE');key=uid('key');self.cmd('task.saveNote',rid,payload,key=key)
        with self.assertRaises(DomainError) as error:self.cmd('task.saveNote',rid,payload,actor='portfolio-viewer',key=key,revision=0)
        self.assertEqual(403,error.exception.status)
        with self.assertRaises(DomainError):self.note(refs=['EVDV-INS-0001-1'])
        with self.assertRaises(DomainError):self.note(refs=[])
        n=self.note();v=self.s.get('EvidenceVersion',n['sources'][0]['versionId'])
        self.cmd('evidence.correct',v['documentId'],{'version':'2','content':'Corrected synthetic source.','reason':'New exact version.'})
        self.assertEqual('stale',next(row for row in self.read()['supervisoryTasks']['notes'] if row['id']==n['id'])['sourceStatus'])
        with self.assertRaises(DomainError):self.note()
    def test_reply_preparation_and_exact_wording_review_do_not_apply_authority(self):
        action,response=self.action_reply();assessment=self.s.get('Assessment','ASM-INS-0007');review=self.prepare(action,response)
        self.assertFalse(review['semanticAdequacyVerified']);self.assertEqual('not_in_selected_reply',review['rows'][1]['state']);self.assertEqual('FNV-INS-0007-baseline',review['findingVersionId'])
        draft=self.draft(review);payload={'period':'2026Q3','reviewId':review['id'],'draftId':draft['id'],'contentHash':draft['contentHash'],'decision':'wording_reviewed','reason':'Exact proposed response inspected; adequacy remains separate.'}
        rid=uid('DEC');key=uid('key');decision=self.cmd('replyReview.review',rid,payload,actor='reviewer',key=key)
        self.assertEqual(decision,self.cmd('replyReview.review',rid,payload,actor='reviewer',key=key,revision=0))
        self.assertEqual(action,self.s.get('Action',action['id']));self.assertEqual(assessment,self.s.get('Assessment',assessment['id']));self.assertEqual([],self.s.list('ResponseAssessment','INS-0007'));self.assertEqual([],self.s.list('RAMApplication','INS-0007'))
        with self.assertRaises(DomainError):self.cmd('replyReview.review',uid('DEC'),payload,actor='reviewer')
    def test_reply_review_rejects_wrong_context_role_and_hash(self):
        a,r=self.action_reply();review=self.prepare(a,r);draft=self.draft(review)
        with self.assertRaises(DomainError):self.cmd('replyReview.prepare',uid('RR'),{'period':'2026Q2','actionId':a['id'],'responseId':r['id']})
        payload={'period':'2026Q3','reviewId':review['id'],'draftId':draft['id'],'contentHash':'wrong','decision':'wording_reviewed','reason':'Inspect exact proposal.'}
        for actor in ('officer','reviewer','portfolio-viewer'):
            with self.assertRaises(DomainError):self.cmd('replyReview.review',uid('DEC'),payload,actor=actor)
        self.assertEqual([],self.s.list('ReplyResponseDecision','INS-0007'))
    def test_new_reply_and_corrected_source_block_old_proposed_response(self):
        a,r=self.action_reply();review=self.prepare(a,r);draft=self.draft(review)
        self.respond(a['id'])
        with self.assertRaises(DomainError) as error:self.draft(review)
        self.assertEqual('REPLY_CHANGED',error.exception.code)
        a=self.s.get('Action',a['id']);r=self.s.list('Response','INS-0007')[-1];fresh=self.prepare(a,r)
        source=self.s.get('EvidenceVersion',fresh['sources'][0]['versionId'])
        self.cmd('evidence.correct',source['documentId'],{'version':'2','content':'Updated reporting source.','reason':'Corrected response support.'})
        with self.assertRaises(DomainError):self.draft(fresh)
        old=self.s.get('ReplyResponseDraft',draft['id']);self.assertEqual(draft,old)
        self.assertTrue(all(r['contextStatus']=='stale' for r in self.read()['supervisoryTasks']['replyReviews']))
        self.assertIn(review['id'],{r['id'] for r in self.s.list('CorrectionNotice','INS-0007')[-1]['affectedWork']})
    def test_malformed_preparation_is_domain_error_and_has_no_side_effects(self):
        for payload in ({'period':'2026Q3','actionId':[],'responseId':'bad'},{'period':'2026Q3','actionId':'bad','responseId':{}},{'period':'2026Q3','reviewId':[]}):
            with self.assertRaises(DomainError):self.cmd('replyReview.prepare' if 'actionId' in payload else 'replyReview.save',uid('RR'),payload)
        self.assertEqual([],self.s.list('ReplyReview','INS-0007'))

    def test_corrected_analytical_inputs_are_not_returned_as_current_inquiry_support(self):
        a=self.read();metric=a['institutionHub']['financial']['selected']
        capture=self.cmd('analytics.capture',uid('ANCAP'),{'period':'2026Q3','indicatorCode':'NPL_RATIO','factsHash':metric['factsHash']})
        self.assertTrue(any(m['versionId']==capture['evidenceVersionId'] for m in self.read(question='current published value')['supervisoryTasks']['matches']))
        self.cmd('analytics.adjust','ANIN-INS-0007-2026Q3-NPL_RATIO',{'period':'2026Q3','indicatorCode':'NPL_RATIO','factsHash':metric['factsHash'],'valuePercent':'7.8','reason':'Synthetic source correction.'})
        current=self.read(question='current published value')['supervisoryTasks']
        self.assertFalse(any(m['versionId']==capture['evidenceVersionId'] for m in current['matches']));self.assertGreater(current['staleSourceCount'],0)
        self.assertTrue(self.s.get('EvidenceVersion',capture['evidenceVersionId']))
