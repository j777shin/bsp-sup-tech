"""Selected-case exports preserve scope, exact versions and safe source rendering."""
import pathlib,tempfile,unittest
from app.backend import service,case_brief
from app.backend.core import DomainError
class CaseBriefTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.store=service.initialize(pathlib.Path(self.temp.name)/'case.sqlite3')
  self.query={'institution':'INS-0007','period':'2026Q3','assessment':'ASM-INS-0007'}
 def tearDown(self):self.store.close();self.temp.cleanup()
 def test_brief_identifies_selected_and_approved_versions_and_escapes_text(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query)
  a=d['resources']['Assessment'][0];draft=next(r for r in d['resources']['AssessmentDraft'] if r['id']==a['currentDraftId']);draft['sections'][0]['rationale']='<script>unsafe()</script>'
  html=case_brief.render(d,self.query)
  self.assertIn(a['approvedVersionId'],html);self.assertIn(draft['id'],html);self.assertIn('&lt;script&gt;',html);self.assertNotIn('<script>',html);self.assertIn('No action has been proposed',html);self.assertIn('No assistant run recorded',html)
 def test_explicit_foreign_action_cannot_export_under_selected_case(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query)
  with self.assertRaises(DomainError):case_brief.render(d,{**self.query,'action':'FOREIGN'})
 def test_unrelated_case_terms_are_excluded(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query);d['resources']['Action']=[{'id':'OTHER','concernId':'OTHER','terms':'PRIVATE OTHER CASE'}]
  self.assertNotIn('PRIVATE OTHER CASE',case_brief.render(d,self.query))

 def test_approved_view_does_not_export_an_editable_draft_as_selected(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query)
  a=d['resources']['Assessment'][0];draft=next(r for r in d['resources']['AssessmentDraft'] if r['id']==a['currentDraftId']);draft['sections'][0]['rationale']='UNSAVED VIEW MUST NOT APPEAR'
  html=case_brief.render(d,{**self.query,'view':'approved'})
  self.assertNotIn('UNSAVED VIEW MUST NOT APPEAR',html);self.assertIn('The selected record is the approved assessment',html)
 def test_verified_follow_up_has_current_coverage_and_separate_closure_step(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query)
  d['resources']['Action']=[{'id':'ACT-brief','concernId':'CON-INS-0007','terms':'Obtain reconciliation','status':'under_follow_up','deadline':'2026-12-18','issuedAt':'2026-12-14','requiredItems':[{'label':'Reconciliation'}],'commitments':[{'label':'Verify records','status':'verified_complete'}],'responseCoverage':{'received':1,'accepted':1,'required':1}}]
  html=case_brief.render(d,self.query)
  self.assertIn('1/1 received; 1 accepted',html);self.assertIn('reviewer may authorize action closure; concern review remains separate',html)
 def test_received_follow_up_evidence_is_included_without_replacing_original_basis(self):
  d=service.workspace(self.store,service.IDENTITIES['officer'],self.query)
  d['resources']['Action']=[{'id':'ACT-followup','concernId':'CON-INS-0007','terms':'Obtain complete records','status':'under_follow_up','deadline':'2026-12-18','requiredItems':[],'commitments':[]}]
  d['resources']['Response']=[{'id':'RSP-followup','actionId':'ACT-followup','items':[{'content':'Received updated packet','evidenceVersionIds':['EV-followup']}]}]
  d['resources']['EvidenceVersion'].append({'id':'EV-followup','title':'Complete packet','content':'NEW FOLLOW-UP RECORD supports the response.','version':'1','qualityStatus':'verified','contentHash':'synthetic-hash'})
  html=case_brief.render(d,self.query)
  self.assertIn('NEW FOLLOW-UP RECORD',html);self.assertIn('RSP-followup',html);self.assertIn('Response history and supporting versions',html);self.assertIn('ASV-INS-0007-baseline',html)
