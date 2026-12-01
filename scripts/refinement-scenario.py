"""Create ONLY a new isolated synthetic database for UI screenshot verification.

Never opens the user's supervision.sqlite3. Existing scenario files are retained.
"""
import copy
import pathlib
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from app.backend.service import ROOT, initialize, command, IDENTITIES, evaluate_overdue
from app.backend.core import require, uid, digest

name=sys.argv[1] if len(sys.argv)>1 else 'refinement-visual.sqlite3'
require(pathlib.Path(name).name==name and name.startswith('refinement-') and name.endswith('.sqlite3'),400,'ISOLATED_SCENARIO_REQUIRED','Use only a refinement-*.sqlite3 filename.')
path=ROOT/'.local'/name
require(not path.is_symlink() and not (ROOT/'.local').is_symlink(),400,'UNSAFE_STORAGE','No symbolic-link storage.')
if path.exists():
    print('Existing isolated scenario retained:',name)
    sys.exit(0)
s=initialize(path)
iid='INS-0007'
def run(name,rid,payload,role='officer'):
    resource=s.lookup(rid)[1]
    return command(s,IDENTITIES[role],{'command':name,'resourceId':rid,'institutionId':iid,'payload':payload},resource['revision'] if resource else 0,uid('visual'))
try:
    a=s.get('Assessment','ASM-'+iid)
    # This second distinct concern/assessment is test-only scenario data.
    with s.transaction():
        cid='CON-visual-collateral'
        s.create('Concern',cid,iid,{'title':'Collateral documentation follow-up','status':'monitoring','ownerId':'officer','signalIds':[],'rationale':'Review the institution’s remaining collateral records against the synthetic source.','nextReviewDate':'2026-12-18','sourceOwnership':'Synthetic reporting team','supervisoryOwnership':'Lara Santos','recordsCustody':'Local synthetic repository'})
        original=s.get('AssessmentVersion',a['approvedVersionId'])
        content={k:copy.deepcopy(v) for k,v in original.items() if k not in {'id','revision','institutionId','contentHash'}}
        content.update(assessmentId='ASM-visual-collateral',concernId=cid)
        content['contentHash']=digest({k:v for k,v in content.items() if k not in {'contentHash','submittedAt','submittedBy'}})
        s.create('AssessmentVersion','ASV-visual-collateral-approved',iid,content,immutable=True)
        s.create('Assessment','ASM-visual-collateral',iid,{'title':'Credit risk and collateral review','concernId':cid,'period':'2026Q3','assessmentType':'continuing_offsite','approvedVersionId':'ASV-visual-collateral-approved','currentDraftId':None,'activeReviewId':None,'lastSubmittedVersionId':None,'policyStatus':'Synthetic demonstration policy awaiting BSP validation.'})
    run('assessment.start','ASM-visual-collateral',{})
    draft=s.get('AssessmentDraft',a['currentDraftId'])
    sections=copy.deepcopy(draft['sections'])
    # Explicitly reviewed synthetic judgments for the independent review example.
    for section in sections:
        section['state']='updated'
        if not section.get('rationale'):section['rationale']='Synthetic officer review of the supplied evidence.'
    sections[0]['rationale']='Credit-file sampling identifies incomplete collateral updates. Follow-up is needed before the completion claim can be verified.'
    run('assessment.save',a['id'],{'sections':sections})
    run('assessment.submit',a['id'],{})
    action=run('action.propose','ACT-visual',{'concernId':'CON-'+iid,'findingVersionId':'FNV-'+iid+'-baseline','terms':'Provide updated credit-file documentation and verify completion of the portfolio review.','deadline':'2026-12-10','requiredItems':[{'id':'portfolio','label':'Portfolio return'},{'id':'minutes','label':'Board review minutes'},{'id':'plan','label':'Remediation plan'}],'commitments':[{'id':'credit-review','label':'Complete and verify the credit-file review','required':True,'deadline':'2026-12-10'}]})
    run('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Reviewed the exact synthetic terms and approved finding.'},'reviewer')
    run('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-2026-014','reason':'Synthetic demonstration; no outbound communication.'})
    action=run('action.respond',action['id'],{'reason':'Two requested items received for supervisory assessment.','items':[{'itemId':'portfolio','content':'Synthetic portfolio return supplied.','evidenceVersionIds':['EVDV-'+iid+'-1']},{'itemId':'minutes','content':'Synthetic board minutes supplied.','evidenceVersionIds':['EVDV-'+iid+'-1']}],'commitmentClaims':['credit-review']})
    run('action.assessResponse',action['id'],{'responseId':action['responseIds'][-1],'itemAssessments':[{'itemId':'portfolio','accepted':True,'reason':'Complete portfolio data received.'},{'itemId':'minutes','accepted':False,'reason':'Approval pages need confirmation.'}],'reason':'Partial evidence remains outstanding.'},'reviewer')
    evaluate_overdue(s,[iid])
    s.set_setting('refinementScenario',{'synthetic':True,'purpose':'Isolated visual verification'})
    print('Created isolated UI scenario:',name)
finally:s.close()
