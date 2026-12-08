"""Reviewer work stays actionable through adequacy, verification and closure."""
import pathlib
import tempfile
import unittest
from app.backend import service
from app.backend.core import DomainError, uid


class ReviewerWorkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = service.initialize(pathlib.Path(self.temp.name)/'reviewer-work.sqlite3')
        self.iid = 'INS-0007'
        self.evidence = 'EVDV-'+self.iid+'-1'

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self, name, resource_id, payload, role='officer'):
        resource = self.store.lookup(resource_id)[1]
        return service.command(self.store, service.IDENTITIES[role], {'command':name,'resourceId':resource_id,'institutionId':self.iid,'payload':payload}, resource['revision'] if resource else 0, uid('reviewer-work'))

    def queue(self, actor=None, **query):
        data = service.workspace(self.store, actor or service.IDENTITIES['reviewer'], {'institution':self.iid,'period':'2026Q3','workScope':'pool','workType':'follow_up',**query})
        work = data['portfolio']['work']
        self.assertEqual(work['count'],len(work['rows']))
        self.assertEqual(work['counts']['follow_up'],work['count'])
        return work['rows']

    def propose(self):
        return self.command('action.propose',uid('ACT'),{'concernId':'CON-'+self.iid,'findingVersionId':'FNV-'+self.iid+'-baseline','terms':'Review required returns and verify completed remediation.','deadline':'2026-12-20','requiredItems':[{'id':'first','label':'Portfolio return'},{'id':'second','label':'Review record'}],'commitments':[{'id':'cap','label':'Verify remediation','required':True,'deadline':'2026-12-20'}]})

    def issue(self, action):
        self.command('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Terms reviewed'},'reviewer')
        return self.command('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-REVIEWER-WORK','reason':'Local synthetic issuance'})

    def respond(self, action, items=('first','second'), claim=True):
        saved = self.command('action.respond',action['id'],{'items':[{'itemId':item,'content':'Synthetic supporting return','evidenceVersionIds':[self.evidence]} for item in items],'commitmentClaims':['cap'] if claim else [],'reason':'Institution receipt and completion statement'})
        return saved['responseIds'][-1]

    def assess(self, action, response_id, decisions):
        return self.command('action.assessResponse',action['id'],{'responseId':response_id,'itemAssessments':[{'itemId':item,'accepted':accepted,'reason':'Item-level adequacy reviewed'} for item,accepted in decisions],'reason':'Coverage and adequacy assessed'},'reviewer')

    def test_real_chain_keeps_verification_then_closure_in_eligible_pool(self):
        action = self.propose()
        self.assertFalse(self.queue())
        self.command('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Exact action authorized'},'reviewer')
        self.assertFalse(self.queue())
        action = self.command('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-CHAIN','reason':'Explicit synthetic dispatch'})
        response_id = self.respond(action)
        self.assertFalse(self.queue(), 'A self-reported completion has no accepted adequacy yet.')
        self.assess(action,response_id,[('first',True)])
        self.assertFalse(self.queue(), 'Partial adequacy cannot make the claim verifiable.')
        self.assess(action,response_id,[('second',True)])
        rows = self.queue()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['followUpKind'],'verification')
        self.assertEqual(rows[0]['commitmentId'],'cap')
        self.assertEqual(rows[0]['actionId'],action['id'])
        self.assertEqual(rows[0]['destinationScreen'],'w6')
        self.assertEqual(rows[0]['institutionId'],self.iid)
        self.assertEqual(rows[0]['assignment'],'pool')
        self.assertIsNone(rows[0]['ownerId'])
        self.assertIsNone(rows[0]['dueDate'], 'No reviewer deadline is inferred from the institution commitment.')
        self.assertFalse(rows[0]['isOverdue'])
        # Reassessing a named item must remove readiness immediately, while
        # retaining the other item's accepted decision.
        self.assess(action,response_id,[('first',False)])
        self.assertFalse(self.queue())
        with self.assertRaises(DomainError) as caught:
            self.command('action.verify',action['id'],{'commitmentId':'cap','evidenceVersionIds':[self.evidence],'reason':'This inadequate claim must be refused'},'reviewer')
        self.assertEqual(caught.exception.code,'RESPONSE_NOT_ASSESSED')
        self.assess(action,response_id,[('first',True)])
        self.assertEqual(len(self.queue()),1)
        self.command('action.verify',action['id'],{'commitmentId':'cap','evidenceVersionIds':[self.evidence],'reason':'Independent evidence confirms remediation'},'reviewer')
        closure = self.queue()
        self.assertEqual(len(closure),1)
        self.assertEqual(closure[0]['followUpKind'],'closure')
        self.assertEqual(closure[0]['status'],'awaiting_closure')
        self.assertIsNone(closure[0]['dueDate'])
        self.command('action.close',action['id'],{'reason':'All required work verified and required information accepted', 'nextReviewDate': '2027-03-31'},'reviewer')
        self.assertFalse(self.queue())

    def test_verification_requires_accepted_specific_claim_and_closure_requires_full_coverage(self):
        action = self.issue(self.propose())
        without_claim = self.respond(action,('first',),claim=False)
        self.assess(action,without_claim,[('first',True)])
        self.assertFalse(self.queue(), 'Accepted content without a completion claim is not verification work.')
        claim = self.respond(action,('first',),claim=True)
        self.assess(action,claim,[('first',False)])
        self.assertFalse(self.queue(), 'An accepted unrelated response cannot validate a rejected completion claim.')
        self.assess(action,claim,[('first',True)])
        self.assertEqual(self.queue()[0]['followUpKind'],'verification')
        self.command('action.verify',action['id'],{'commitmentId':'cap','evidenceVersionIds':[self.evidence],'reason':'The specific accepted claim supports verification'},'reviewer')
        self.assertFalse(self.queue(), 'Verification alone cannot make closure ready with a required item outstanding.')
        remaining = self.respond(action,('second',),claim=False)
        self.assess(action,remaining,[('second',True)])
        self.assertEqual(self.queue()[0]['followUpKind'],'closure')

    def test_reviewer_follow_up_is_role_and_institution_scoped(self):
        action = self.issue(self.propose())
        response_id = self.respond(action)
        self.assess(action,response_id,[('first',True),('second',True)])
        self.assertEqual(len(self.queue()),1)
        self.assertFalse(self.queue(workInstitution='INS-0011'))
        self.assertFalse(self.queue(workScope='assigned'), 'An eligible decision is not a personal assignment.')
        officer_rows = self.queue(actor=service.IDENTITIES['officer'],workScope='all')
        self.assertTrue(all(row.get('followUpKind') not in {'verification','closure'} for row in officer_rows))
        restricted = {**service.IDENTITIES['reviewer'],'institutions':['INS-0011']}
        data = service.workspace(self.store,restricted,{'institution':'INS-0011','period':'2026Q3','workScope':'all','workType':'follow_up'})
        self.assertFalse(data['portfolio']['work']['rows'])


if __name__=='__main__':unittest.main()
