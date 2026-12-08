"""Action preparation controls using explicit deterministic demo; no live inference."""
import pathlib,tempfile,unittest
from app.backend import service,ai_provider,ram_assistant
from app.backend.core import uid,DomainError

class ActionAssistantTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.temp.name)/'action.sqlite3';self.s=service.initialize(self.path);ai_provider.configure_execution_mode('demo')
  self.a=self.s.get('Assessment','ASM-INS-0007');self.v=self.s.get('AssessmentVersion',self.a['approvedVersionId'])
  self.f=next(f for f in self.s.list('Finding','INS-0007') if f.get('approvedVersionId') and f['concernId']==self.a['concernId'])
 def tearDown(self):
  ai_provider.configure_execution_mode('connected');self.s.close();self.temp.cleanup()
 def cmd(self,name,rid,payload,role='officer'):
  _,r=self.s.lookup(rid)
  return service.command(self.s,service.IDENTITIES[role],{'command':name,'resourceId':rid,'institutionId':'INS-0007','payload':payload},r['revision'] if r else 0,uid('key'))
 def ready(self):
  r=self.cmd('actionAssistant.request',uid('ACTRUN'),{'assessmentId':self.a['id'],'period':'2026Q3','sectionId':self.v['sections'][0]['id'],'findingVersionId':self.f['approvedVersionId'],'evidenceVersionIds':['EVDV-INS-0007-1']})
  ram_assistant.process_next(self.path);r=self.s.get('AssistantRun',r['id']);self.assertEqual(r['status'],'ready',r);return r,self.s.get('AssistantProposalVersion',r['currentProposalVersionId'])
 def test_edit_adopt_and_separately_propose_preserves_approval_controls(self):
  before=self.s.list('Action');r,p=self.ready()
  self.cmd('actionAssistant.edit',r['id'],{'proposalVersionId':p['id'],'wording':p['proposedWording']+' Officer reviewed the selected passage.'})
  r=self.s.get('AssistantRun',r['id']);p=self.s.get('AssistantProposalVersion',r['currentProposalVersionId'])
  r=self.cmd('actionAssistant.accept',r['id'],{'proposalVersionId':p['id'],'proposalHash':p['contentHash']});self.assertEqual(before,self.s.list('Action'))
  action=self.cmd('action.propose',uid('ACT'),{'concernId':self.a['concernId'],'findingVersionId':self.f['approvedVersionId'],'terms':p['proposedWording'],'assistantDecisionId':r['decisionId'],'deadline':'2027-01-15','requiredItems':[{'id':'item1','label':'Reconciliation'}],'commitments':[{'id':'c1','label':'Reconcile records','required':True,'deadline':'2027-01-15'}]})
  self.assertEqual(action['status'],'proposed');self.assertEqual(action['preparation']['runId'],r['id']);self.assertNotIn('issuedAt',action)
  self.assertEqual(self.s.get('Assessment',self.a['id'])['approvedVersionId'],self.v['id'])
  with self.assertRaises(DomainError):self.cmd('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Officer cannot authorize'})
 def test_wrong_use_case_and_reviewer_cannot_adopt(self):
  r,p=self.ready()
  for name,role in [('ramAssistant.accept','officer'),('actionAssistant.accept','reviewer')]:
   with self.assertRaises(DomainError):self.cmd(name,r['id'],{'proposalVersionId':p['id'],'proposalHash':p['contentHash']},role)
 def test_changed_source_prevents_adoption(self):
  r,p=self.ready();doc=self.s.get('EvidenceDocument','EVD-INS-0007-1')
  if not doc:doc=self.s.get('EvidenceDocument',self.s.get('EvidenceVersion','EVDV-INS-0007-1')['documentId'])
  with self.s.transaction():self.s.save('EvidenceDocument',doc['id'],doc)
  result=self.cmd('actionAssistant.accept',r['id'],{'proposalVersionId':p['id'],'proposalHash':p['contentHash']});self.assertEqual(result['status'],'conflicted')
 def test_numeric_claim_requires_support_before_adoption(self):
  r,p=self.ready()
  self.cmd('actionAssistant.edit',r['id'],{'proposalVersionId':p['id'],'wording':'The NPL ratio is 99.9%.'})
  r=self.s.get('AssistantRun',r['id']);p=self.s.get('AssistantProposalVersion',r['currentProposalVersionId'])
  with self.assertRaises(DomainError):self.cmd('actionAssistant.accept',r['id'],{'proposalVersionId':p['id'],'proposalHash':p['contentHash']})
  self.assertEqual(self.s.get('AssistantRun',r['id'])['status'],'ready')
 def test_visible_provider_failure_has_no_fallback_proposal(self):
  r=self.cmd('actionAssistant.request',uid('ACTRUN'),{'assessmentId':self.a['id'],'period':'2026Q3','sectionId':self.v['sections'][0]['id'],'findingVersionId':self.f['approvedVersionId'],'evidenceVersionIds':['EVDV-INS-0007-1'],'demoScenario':'provider_failure'})
  ram_assistant.process_next(self.path);r=self.s.get('AssistantRun',r['id'])
  self.assertEqual(r['status'],'failed');self.assertTrue(r['error']);self.assertIsNone(r['currentProposalVersionId'])
