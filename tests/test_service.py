import concurrent.futures
import copy
import json
import pathlib
import sqlite3
import tempfile
import unittest
from app.backend.core import Store, DomainError, uid
from app.backend import service, generation

class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)/'test.sqlite3'
        self.store=service.initialize(self.path)
        self.officer=copy.deepcopy(service.IDENTITIES['officer'])
        self.reviewer=copy.deepcopy(service.IDENTITIES['reviewer'])
        self.inst='INS-0007'

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def command(self,cmd,rid,payload,actor=None,rev=None,key=None):
        resource=self.store.lookup(rid)[1]
        return service.command(self.store,actor or self.officer,{'command':cmd,'resourceId':rid,'institutionId':self.inst,'payload':payload},rev if rev is not None else resource['revision'] if resource else 0,key or uid('retry'))

    def test_concurrent_retry_and_reauthorization(self):
        body={'command':'concern.update','resourceId':'CON-'+self.inst,'institutionId':self.inst,'payload':{'status':'monitoring','rationale':'Evidence monitored','nextReviewDate':'2026-12-20','ownerId':'officer'}}
        rev=self.store.get('Concern',body['resourceId'])['revision']
        def submit():
            store=Store(self.path)
            try:return service.command(store,self.officer,body,rev,'same-concurrent-command')
            finally:store.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:submit(),range(4)))
        self.assertEqual(len({json.dumps(r,sort_keys=True) for r in results}),1)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='concern.update'").fetchone()[0],1)
        changed=copy.deepcopy(body);changed['payload']['rationale']='Different'
        with self.assertRaises(DomainError) as caught:service.command(self.store,self.officer,changed,rev,'same-concurrent-command')
        self.assertEqual(caught.exception.code,'IDEMPOTENCY_MISMATCH')
        revoked={**self.officer,'institutions':['INS-0011']}
        with self.assertRaises(DomainError) as caught:service.command(self.store,revoked,body,rev,'same-concurrent-command')
        self.assertEqual(caught.exception.status,403)

    def test_simultaneous_import_retries_have_one_version_and_receipt(self):
        payload={'items':[{'title':'Concurrent import','sourceOwner':'Synthetic institution','period':'2026Q3','receivedDate':'2026-10-20','version':'1','content':'Synthetic source.\nPrecise passage.','qualityStatus':'unverified'}]}
        body={'command':'evidence.import','resourceId':'IMPORT-concurrent','institutionId':self.inst,'payload':payload}
        before=len(self.store.list('EvidenceVersion',self.inst))
        def submit():
            store=Store(self.path)
            try:return service.command(store,self.officer,body,0,'concurrent-import-key')
            finally:store.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(lambda _:submit(),range(4)))
        self.assertEqual(len({json.dumps(r,sort_keys=True) for r in results}),1)
        self.assertEqual(len(self.store.list('EvidenceVersion',self.inst)),before+1)
        self.assertEqual(len(self.store.list('EvidenceImportBatch',self.inst)),1)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM commands WHERE resource_id='IMPORT-concurrent'").fetchone()[0],1)

    def test_extension_races_overdue_evaluation_without_stale_obligation(self):
        action=self.make_action()
        action=self.command('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Exact terms reviewed'},self.reviewer)
        action=self.command('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-RACE','reason':'Local scenario'})
        def evaluate():
            store=Store(self.path)
            try:return service.evaluate_overdue(store,[self.inst])
            finally:store.close()
        def extend():
            store=Store(self.path)
            try:return service.command(store,self.reviewer,{'command':'action.extend','resourceId':action['id'],'institutionId':self.inst,'payload':{'commitmentId':'cap','deadline':'2026-12-21','reason':'Approved extension racing evaluation'}},action['revision'],'extension-race-key')
            finally:store.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(evaluate),pool.submit(extend)]
            for result in results:result.result()
        service.evaluate_overdue(self.store,[self.inst])
        self.assertEqual(service.metrics(self.store,[self.inst],service.PERIODS['2026Q3'])['overdueCAP'],0)
        self.assertFalse([r for r in self.store.list('EscalationReview',self.inst) if r['status']=='open'])
        saved=self.store.get('Action',action['id'])
        self.assertEqual(saved['commitments'][0]['originalDeadline'],'2026-12-10')
        self.assertEqual(saved['commitments'][0]['effectiveDeadline'],'2026-12-21')

    def test_stale_invalid_and_atomic_failures(self):
        rid='ASM-'+self.inst
        with self.assertRaises(DomainError) as caught:self.command('assessment.submit',rid,{},rev=0)
        self.assertEqual(caught.exception.code,'STALE_RESOURCE')
        count=self.store.conn.execute('SELECT COUNT(*) FROM audit').fetchone()[0]
        with self.assertRaises(DomainError):self.command('assessment.submit',rid,{})
        self.assertEqual(self.store.conn.execute('SELECT COUNT(*) FROM audit').fetchone()[0],count)
        self.assertIsNone(self.store.get('Assessment',rid)['activeReviewId'])
        with self.assertRaises(DomainError) as caught:self.command('assessment.start',rid,{})
        self.assertEqual(caught.exception.code,'INVALID_TRANSITION')

    def test_scoped_context_bootstrap_export_and_immutable(self):
        with self.assertRaises(DomainError):service.workspace(self.store,self.officer,{'institution':'INS-0001'})
        with self.assertRaises(DomainError):service.workspace(self.store,self.officer,{'institution':self.inst,'concern':'CON-INS-0011'})
        doc=service.filtered_fixture(self.officer)
        self.assertEqual({r['institution_id'] for r in doc['tables']['Institution']},set(self.officer['institutions']))
        self.assertFalse(doc['tables']['AuditEvent'])
        version=self.store.list('EvidenceVersion',self.inst)[0]
        with self.assertRaises(DomainError):self.store.save('EvidenceVersion',version['id'],{'content':'tamper'})
        with self.assertRaises(sqlite3.IntegrityError):self.store.conn.execute('DELETE FROM audit')
        reopened=Store(self.path)
        self.assertEqual(reopened.get('EvidenceVersion',version['id']),version)
        reopened.close()

    def make_action(self):
        rid=uid('ACT')
        return self.command('action.propose',rid,{'concernId':'CON-'+self.inst,'findingVersionId':'FNV-'+self.inst+'-baseline','terms':'Provide documents and remediate missing collateral records.','deadline':'2026-12-10','requiredItems':[{'id':'one','label':'First'},{'id':'two','label':'Second'},{'id':'three','label':'Third'}], 'commitments':[{'id':'cap','label':'Remediation','required':True,'deadline':'2026-12-10'}]})

    def test_issuance_eligibility_metrics_worker_extension_and_parallel_jobs(self):
        action=self.make_action()
        self.assertFalse(service.overdue_rows(self.store,[self.inst]))
        action=self.command('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Exact terms reviewed'},self.reviewer)
        self.assertFalse(service.overdue_rows(self.store,[self.inst]))
        action=self.command('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-TEST','reason':'Synthetic issuance'})
        metric=service.metrics(self.store,[self.inst],service.PERIODS['2026Q3'])
        self.assertEqual(metric['overdueCAP'],len(metric['overdueDrilldown']))
        self.assertEqual(metric['overdueCAP'],1)
        def run():
            s=Store(self.path)
            try:return service.evaluate_overdue(s,[self.inst])
            finally:s.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(lambda _:run(),range(3)))
        self.assertEqual(sum(len(r['created']) for r in results),1)
        self.command('action.extend',action['id'],{'commitmentId':'cap','deadline':'2026-12-21','reason':'Evidence-backed approved extension'},self.reviewer)
        self.assertFalse(service.overdue_rows(self.store,[self.inst]))
        self.assertEqual(service.business_date(),'2026-12-14')
        self.assertEqual(service.business_date('2026-12-13T16:00:00Z'),'2026-12-14')
        self.assertFalse(service.overdue_rows(self.store,[self.inst],'2026-12-21T01:00:00Z'))
        self.assertEqual(len(service.overdue_rows(self.store,[self.inst],'2026-12-22T01:00:00Z')),1)

    def test_generation_failure_success_immutability_and_adoption_conflict(self):
        aid='ASM-'+self.inst
        source=self.store.list('Observation',self.inst)[0]['id']
        payload={'assessmentId':aid,'evidenceVersionIds':['EVDV-'+self.inst+'-1'],'observationIds':[source]}
        run=self.command('generation.run',uid('RUN'),{**payload,'simulateFailure':True})
        generation.process_next(self.path)
        self.assertEqual(self.store.get('GenerationRun',run['id'])['status'],'failed')
        run=self.command('generation.run',uid('RUN'),payload)
        generation.process_next(self.path)
        succeeded=self.store.get('GenerationRun',run['id'])
        self.assertEqual(succeeded['status'],'succeeded')
        manifest=self.store.get('GenerationManifest',run['manifestId'])
        invalid={'text':'bad','citationVersionIds':['EVDV-INS-0001-1'],'numericClaims':[]}
        with self.assertRaises(DomainError):generation.validate_output(self.store,self.officer,self.inst,manifest,invalid)
        bad_claim={**succeeded['output'],'numericClaims':[{'observationId':source,'value':'999'}]}
        self.assertTrue(generation.validate_output(self.store,self.officer,self.inst,manifest,bad_claim)['unsupportedClaims'])
        draft=self.store.get('AssessmentDraft',self.store.get('Assessment',aid)['currentDraftId'])
        sections=copy.deepcopy(draft['sections']);sections[0]['rationale']='Human edits must survive.'
        self.command('assessment.save',aid,{'sections':sections})
        with self.assertRaises(DomainError) as caught:self.command('generation.adopt',aid,{'runId':run['id'],'sectionId':sections[0]['id']})
        self.assertEqual(caught.exception.code,'STALE_RESOURCE')
        self.assertEqual(self.store.get('AssessmentDraft',draft['id'])['sections'][0]['rationale'],'Human edits must survive.')
        # Regeneration captures the edited draft and adoption appends, preserving human wording.
        run2=self.command('generation.run',uid('RUN'),payload)
        generation.process_next(self.path)
        self.command('generation.adopt',aid,{'runId':run2['id'],'sectionId':sections[0]['id']})
        self.assertTrue(self.store.get('AssessmentDraft',draft['id'])['sections'][0]['rationale'].startswith('Human edits must survive.'))
        self.assertTrue(self.store.list('GenerationAdoption',self.inst))

if __name__=='__main__':unittest.main()
