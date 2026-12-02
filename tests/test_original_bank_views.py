"""Restored original W1/W7/M1 panels read authorized persistent records."""
import copy
import pathlib
import tempfile
import unittest
from decimal import Decimal
from app.backend import service, prototype_views
from app.backend.core import Store, DomainError, uid


class OriginalBankViewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=pathlib.Path(self.temp.name)/'bank-views.sqlite3'
        self.store=service.initialize(self.path)
        self.actor=copy.deepcopy(service.IDENTITIES['officer'])
        self.iid='INS-0007'

    def tearDown(self):
        self.store.close();self.temp.cleanup()

    def data(self,**query):
        return service.workspace(self.store,self.actor,{'institution':self.iid,'period':'2026Q3',**query})

    def command(self,kind,rid,payload,actor=None,revision=None,key=None):
        r=self.store.lookup(rid)[1]
        return service.command(self.store,actor or self.actor,{'command':kind,'resourceId':rid,'institutionId':self.iid,'payload':payload},revision if revision is not None else r['revision'] if r else 0,key or uid('bank-view'))

    def test_additive_source_import_retains_original_fields_and_existing_work(self):
        source=self.store.list('SourceIndicatorValue')
        self.assertEqual(len(source),7455)
        self.assertIn('reference_period',source[0]);self.assertIn('submission_id',source[0])
        added=self.command('tickler.add',uid('TIC'),{'entryDate':'2026-12-14','category':'board_and_management','text':'A local note that must survive additive setup.'})
        self.store.close();self.store=service.initialize(self.path)
        self.assertEqual(self.store.get('TicklerEntry',added['id'])['text'],added['text'])
        self.assertEqual(len(self.store.list('SourceIndicatorValue')),7455)
        self.assertEqual(self.store.get('Concern','CON-'+self.iid)['revision'],1)

    def test_tickler_command_is_persistent_audited_scoped_idempotent_and_server_authored(self):
        rid=uid('TIC');payload={'entryDate':'2026-12-14','category':'news','text':'Deliberately recorded diary text.'};key=uid('repeat')
        first=self.command('tickler.add',rid,payload,revision=0,key=key)
        retry=self.command('tickler.add',rid,payload,revision=0,key=key)
        self.assertEqual(first,retry);self.assertEqual(first['authorId'],'officer')
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM audit WHERE action='tickler.add' AND resource_id=?",(rid,)).fetchone()[0],1)
        self.assertEqual(self.store.conn.execute("SELECT COUNT(*) FROM outbox WHERE kind='tickler.recorded' AND dedupe_key=?",(rid,)).fetchone()[0],1)
        other=Store(self.path)
        self.assertEqual(other.get('TicklerEntry',rid)['text'],payload['text']);other.close()
        with self.assertRaises(DomainError):self.command('tickler.add',uid('TIC'),payload,service.IDENTITIES['reviewer'])
        with self.assertRaises(DomainError):self.command('tickler.add',uid('TIC'),{**payload,'entryDate':'2026-12-15'})
        with self.assertRaises(DomainError):self.command('tickler.add',uid('TIC'),{**payload,'actorId':'reviewer'})

    def test_bank_restores_source_panels_and_live_signal_state(self):
        view=self.data()['prototypeViews'];bank=view['bank']
        self.assertTrue(bank['tickler']);self.assertTrue(bank['coreIndicators']);self.assertTrue(bank['directives'])
        self.assertEqual(bank['metrics']['requestsPending'],len(bank['requests']));self.assertTrue(bank['sourceCAPs']);self.assertIsNotNone(bank['impact'])
        self.assertEqual(bank['metrics']['openSignals'],len(bank['signals']))
        self.assertEqual(bank['metrics']['requestsPending'],len(bank['requests']))
        signal=bank['signals'][0];state=self.store.get('SignalState','SSTATE-'+signal['id'])
        self.store.save('SignalState',state['id'],{**state,'status':'decided'})
        changed=self.data()['prototypeViews']['bank']
        self.assertEqual(changed['metrics']['openSignals'],bank['metrics']['openSignals']-1)
        self.assertTrue(all(item['institutionId']==self.iid for item in changed['tickler']))

    def test_risk_history_and_submission_validation_are_real_and_inspectable(self):
        view=self.data()['prototypeViews'];risk=view['risk']
        npl=next(r for r in risk['analysis']['indicators'] if r['code']=='NPL_RATIO')
        self.assertEqual(npl['observation']['value'],'0.068')
        self.assertGreater(len(npl['series']),2)
        self.assertEqual(npl['comparison']['value'],'0.7')
        self.assertTrue(risk['submissions'])
        for submission in risk['submissions']:
            self.assertEqual(submission['institutionId'],self.iid)
            self.assertTrue('2026-07-01'<=submission['reference_period']<'2026-10-01')
            self.assertTrue(all(v['submission_id']==submission['submission_id'] for v in risk['validations'][submission['submission_id']]))
        self.assertIn('submissionId',npl['observation'])
        self.assertIsNotNone(self.store.get('SourceSubmission',npl['observation']['submissionId']))

    def test_drafting_notice_preserves_originating_assessment_context_across_quarters(self):
        assessment=self.store.get('Assessment','ASM-'+self.iid)
        run=self.command('generation.run',uid('RUN'),{'assessmentId':assessment['id'],'evidenceVersionIds':[],'observationIds':[]})
        other_quarter=self.data(period='2026Q2')
        self.assertFalse(other_quarter['resources'].get('Assessment'))
        notice=next(n for n in other_quarter['prototypeViews']['bank']['notices'] if n['id']=='draft:'+run['id'])
        self.assertEqual(notice['screen'],'drafting')
        self.assertEqual((notice['assessmentId'],notice['concernId'],notice['period']),
                         (assessment['id'],assessment['concernId'],'2026Q3'))
        destination=self.data(period=notice['period'],assessment=notice['assessmentId'],concern=notice['concernId'])
        self.assertEqual(destination['selectedAssessmentId'],assessment['id'])
        self.assertEqual(destination['selectedConcernId'],assessment['concernId'])
        self.assertEqual(destination['period']['id'],'2026Q3')
        self.assertEqual(destination['resources']['Assessment'][0]['currentDraftId'],assessment['currentDraftId'])

    def test_peer_stats_are_only_authorized_subset_or_fully_authorized_source(self):
        view=self.data()['prototypeViews'];stats=view['tables']['PeerStatistic']
        self.assertTrue(stats)
        self.assertTrue(all(r['sourceScope']=='authorized_subset' for r in stats))
        self.assertTrue(all(r['n_institutions']<=2 for r in stats))
        self.assertFalse(any(r.get('institutionId')=='__synthetic_peer_source__' for r in self.data()['resources'].get('SourcePeerStatistic',[])))
        npl=next(r for r in stats if r['indicator_id'].startswith('IND-NPL_RATIO') and r['reference_period']=='2026-09-30')
        self.assertEqual(npl['n_institutions'],2)
        restricted={**self.actor,'institutions':['INS-0007']}
        restricted_data=service.workspace(self.store,restricted,{'institution':self.iid,'period':'2026Q3'})
        one=restricted_data['prototypeViews']['tables']['PeerStatistic']
        self.assertTrue(all(r['n_institutions']<=1 for r in one))
        all_scope={**self.actor,'institutions':[r['institution_id'] for r in service.fixture()['tables']['Institution']]}
        complete=service.workspace(self.store,all_scope,{'institution':self.iid,'period':'2026Q3'})['prototypeViews']['tables']['PeerStatistic']
        self.assertTrue(any(r['sourceScope']=='complete_authorized_peer_group' for r in complete))

    def test_management_department_scope_matches_working_queues_and_source_panels(self):
        self.actor={**self.actor,'institutions':['INS-0001','INS-0007','INS-0011']}
        view=self.data(dept='DEP-FSD2')
        self.assertEqual({r['institution_id'] for r in view['prototypeViews']['management']['banks']},{'INS-0001'})
        self.assertEqual({r['institution_id'] for r in view['portfolio']['institutions']},{'INS-0001'})
        self.assertTrue(all(r['institutionId']=='INS-0001' for r in view['prototypeViews']['management']['signals']['rows']))
        self.assertTrue(all(r['institutionId']=='INS-0001' for r in view['portfolio']['queues']['concerns']))
        self.assertEqual(view['prototypeViews']['management']['metrics']['openSignals'],len(view['prototypeViews']['management']['signals']['open']))
        with self.assertRaises(DomainError):self.data(dept='DEP-HIDDEN')

    def test_peer_context_excludes_ambiguous_members_and_incompatible_definitions(self):
        tables={'Institution':[{'institution_id':'A','peer_group_id':'P'},{'institution_id':'B','peer_group_id':'P'}],
                'PeerGroup':[{'peer_group_id':'P','name':'Permitted peers'}],'IndicatorDefinition':[],'PeerStatistic':[]}
        a={'id':'one','institutionId':'A','indicatorCode':'RATIO','period':'2026Q3','aggregation':'individual','value':'0.1','unit':'%','definitionId':'DEF-1','qualityStatus':'published'}
        b={**a,'id':'two','institutionId':'B','value':'0.2','definitionId':'DEF-2'}
        incompatible=prototype_views._peer_context(tables,[a,b],'A','2026Q3','RATIO',{'A','B'})
        self.assertEqual(incompatible['n'],0);self.assertIsNone(incompatible['median'])
        self.assertIn('different units or indicator definitions',incompatible['note'])
        ambiguous=prototype_views._peer_context(tables,[a,{**a,'id':'other','qualityStatus':'unverified'},b],'A','2026Q3','RATIO',{'A','B'})
        self.assertEqual(ambiguous['n'],1);self.assertEqual(Decimal(ambiguous['median']),Decimal('0.2'))

    def test_source_projection_never_discloses_another_institution_or_unknown_users(self):
        view=self.data()['prototypeViews'];allowed=set(self.actor['institutions'])
        for entity,rows in view['tables'].items():
            if entity in {'IndicatorDefinition','ThresholdRule','PeerStatistic','User','Department','PeerGroup','FinancialGroup','Institution'}:continue
            self.assertTrue(all(r['institutionId'] in allowed for r in rows),entity)
        source_users={r['user_id'] for r in view['tables']['User']}
        self.assertIn(service.fixture()['tables']['Institution'][6]['account_officer_user_id'],source_users)
        self.assertLess(len(source_users),len(service.fixture()['tables']['User']))
        group=view['tables']['FinancialGroup'][0]
        self.assertIn(group['lead_institution_id'],allowed)
        hidden_lead={**self.actor,'institutions':['INS-0005']}
        restricted_view=service.workspace(self.store,hidden_lead,{'institution':'INS-0005','period':'2026Q3'})['prototypeViews']
        for item in restricted_view['tables']['FinancialGroup']:
            self.assertTrue(item['lead_institution_id'] is None or item['lead_institution_id']=='INS-0005')


if __name__=='__main__':unittest.main()
