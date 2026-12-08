"""Portfolio queues retain authorization, real ownership and count destinations."""
import copy
import pathlib
import tempfile
import unittest
from app.backend import service, readmodels
from app.backend.core import DomainError, uid


class ReadModelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = service.initialize(pathlib.Path(self.temp.name)/'portfolio.sqlite3')
        self.actor = copy.deepcopy(service.IDENTITIES['officer'])
        self.reviewer = copy.deepcopy(service.IDENTITIES['reviewer'])
        self.clock = {'evaluationInstant': service.EVALUATION_INSTANT}

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def portfolio(self, query=None, actor=None):
        with self.store.transaction():
            return readmodels.portfolio(self.store, actor or self.actor, {'institution':'INS-0007','period':'2026Q3',**(query or {})}, service.fixture(), self.clock)

    def add_review(self, iid, suffix, period, owner=None):
        concern_id = 'CON-'+suffix
        self.store.create('Concern', concern_id, iid, {'title':'Independent concern '+suffix,'status':'investigating','ownerId':'officer'})
        aid, vid, rid = 'ASM-'+suffix, 'ASV-'+suffix, 'REV-'+suffix
        self.store.create('Assessment', aid, iid, {'title':'Assessment '+suffix,'concernId':concern_id,'period':period,'currentDraftId':None,'activeReviewId':rid})
        self.store.create('AssessmentVersion', vid, iid, {'assessmentId':aid,'concernId':concern_id,'period':period,'sections':[]}, immutable=True)
        self.store.create('Review', rid, iid, {'assessmentId':aid,'versionId':vid,'status':'open',**({'reviewerId':owner} if owner else {})})
        return rid, aid

    def test_personal_work_does_not_claim_unassigned_seed_drafts(self):
        personal = self.portfolio({'workScope':'assigned'})
        self.assertTrue(personal['work']['rows'])
        self.assertTrue(all(r['ownerId']==self.actor['id'] for r in personal['work']['rows']))
        self.assertFalse(any(r['type']=='draft' for r in personal['work']['rows']))
        pool = self.portfolio({'workScope':'pool','workType':'draft'})
        self.assertTrue(pool['work']['rows'])
        self.assertTrue(all(r['assignment']=='pool' and r['ownerName']=='Unassigned' for r in pool['work']['rows']))
        self.assertTrue(all(r['dueDate'] is None for r in pool['work']['rows']))

    def test_counts_open_exact_review_destinations_across_periods(self):
        first = self.add_review('INS-0007','same-period-second','2026Q3')
        second = self.add_review('INS-0011','prior-period','2026Q2','reviewer')
        result = self.portfolio({'workScope':'all','workType':'review'},self.reviewer)
        self.assertEqual(result['work']['count'],2)
        self.assertEqual(result['work']['counts']['review'],len(result['work']['rows']))
        self.assertEqual(result['management']['counts']['reviews'],len(result['queues']['reviews']))
        destinations = {(r['reviewId'],r['assessmentId'],r['period']) for r in result['queues']['reviews']}
        self.assertIn((first[0],first[1],'2026Q3'),destinations)
        self.assertIn((second[0],second[1],'2026Q2'),destinations)
        self.assertEqual(len(result['queues']['assigned']),1)
        self.assertEqual(len(result['queues']['pool']),1)
        self.assertTrue(all(r['dueDate'] is None for r in result['queues']['reviews']))

    def test_concern_with_multiple_assessments_does_not_link_an_arbitrary_first(self):
        self.store.create('Assessment','ASM-second-shared-concern','INS-0007',{'title':'Separate same-period assessment','concernId':'CON-INS-0007','period':'2026Q3','currentDraftId':None,'activeReviewId':None})
        result=self.portfolio({'workScope':'assigned','workType':'concern'})
        item=next(r for r in result['queues']['concerns'] if r['concernId']=='CON-INS-0007')
        self.assertIsNone(item['assessmentId'])
        self.assertEqual(item['destinationScreen'],'w3')
        self.assertEqual(item['concernId'],'CON-INS-0007')
        work=next(r for r in result['work']['rows'] if r['concernId']=='CON-INS-0007')
        self.assertIsNone(work['assessmentId'])

    def test_all_summary_type_counts_equal_filtered_queue(self):
        self.add_review('INS-0007','review','2026Q3')
        for actor in (self.actor,self.reviewer):
            result=self.portfolio({'workScope':'all'},actor)
            for kind,count in result['work']['counts'].items():
                filtered=self.portfolio({'workScope':'all','workType':kind},actor)
                self.assertEqual(count,filtered['work']['count'])
                self.assertEqual(filtered['work']['count'],len(filtered['work']['rows']))

    def test_closed_concerns_excluded_from_open_work_and_filters_agree(self):
        self.store.create('Concern','CON-closed','INS-0007',{'title':'Closed historical work','status':'closed','ownerId':'officer'})
        self.store.create('Concern','CON-monitor','INS-0007',{'title':'Monitoring work','status':'monitoring','ownerId':'officer'})
        result=self.portfolio({'workScope':'assigned','workType':'concern'})
        self.assertNotIn('CON-closed',{r['concernId'] for r in result['work']['rows']})
        self.assertIn('CON-monitor',{r['concernId'] for r in result['work']['rows']})
        queue=result['queues']['concerns']
        self.assertEqual(sum(readmodels.concern_matches(r,'open') for r in queue),result['work']['count'])
        self.assertEqual(sum(readmodels.concern_matches(r,'closed') for r in queue),1)
        self.assertEqual(sum(readmodels.concern_matches(r,'monitoring') for r in queue),1)

    def test_overdue_queue_uses_shared_issuance_and_effective_deadline_rules(self):
        for suffix,state,issued in [('proposed','proposed',False),('authorized','authorized',False),('not-issued','awaiting_response',False),('issued','under_follow_up',True)]:
            self.store.create('Action','ACT-'+suffix,'INS-0007',{'terms':'Follow-up '+suffix,'status':state,'issuedAt':'2026-12-01T00:00:00Z' if issued else None,'proposedBy':'officer','concernId':'CON-INS-0007','commitments':[{'id':'cap','label':'Verify evidence','required':True,'status':'open','originalDeadline':'2026-12-01','effectiveDeadline':'2026-12-10'},{'id':'extended','label':'Extended','required':True,'status':'open','originalDeadline':'2026-12-01','effectiveDeadline':'2026-12-20'},{'id':'verified','label':'Done','required':True,'status':'verified_complete','effectiveDeadline':'2026-12-01'}]})
        result=self.portfolio({'managementQueue':'overdue'})
        self.assertEqual(result['management']['count'],1)
        self.assertEqual(result['management']['count'],len(service.overdue_rows(self.store,self.actor['institutions'])))
        self.assertEqual(result['management']['rows'][0]['actionId'],'ACT-issued')
        self.assertEqual(result['management']['rows'][0]['dueDate'],'2026-12-10')

    def test_older_unassessed_response_leaves_work_queue_when_action_closes(self):
        def command(name, resource_id, payload, actor=None):
            resource=self.store.lookup(resource_id)[1]
            return service.command(self.store,actor or self.actor,{'command':name,'resourceId':resource_id,'institutionId':'INS-0007','payload':payload},resource['revision'] if resource else 0,uid('response-history'))
        action=command('action.propose',uid('ACT'),{'concernId':'CON-INS-0007','findingVersionId':'FNV-INS-0007-baseline','terms':'Provide a portfolio return and verify its remediation.','deadline':'2026-12-20','requiredItems':[{'id':'return','label':'Portfolio return'}],'commitments':[{'id':'verify','label':'Verify remediation','required':True,'deadline':'2026-12-20'}]})
        command('action.authorize',action['id'],{'termsHash':action['termsHash'],'reason':'Terms reviewed'},self.reviewer)
        command('action.issue',action['id'],{'mode':'simulated','dispatchReference':'SIM-RESPONSE-HISTORY','reason':'Local synthetic scenario'})
        first=command('action.respond',action['id'],{'items':[{'itemId':'return','content':'Initial return awaiting independent assessment','evidenceVersionIds':['EVDV-INS-0007-1']}],'commitmentClaims':[],'reason':'Initial receipt'})
        first_id=first['responseIds'][-1]
        second=command('action.respond',action['id'],{'items':[{'itemId':'return','content':'Complete replacement return supporting verification','evidenceVersionIds':['EVDV-INS-0007-1']}],'commitmentClaims':['verify'],'reason':'Later complete receipt'})
        second_id=second['responseIds'][-1]
        command('action.assessResponse',action['id'],{'responseId':second_id,'itemAssessments':[{'itemId':'return','accepted':True,'reason':'Complete replacement is adequate'}],'reason':'Adequacy assessed on the replacement'},self.reviewer)
        active=self.portfolio({'workScope':'pool','workType':'response'},self.reviewer)
        self.assertEqual({r['responseId'] for r in active['work']['rows']},{first_id})
        command('action.verify',action['id'],{'commitmentId':'verify','evidenceVersionIds':['EVDV-INS-0007-1'],'reason':'Independent source verifies completion'},self.reviewer)
        command('action.close',action['id'],{'reason':'Required receipt accepted and commitment independently verified', 'nextReviewDate': '2027-03-31'},self.reviewer)
        closed=self.portfolio({'workScope':'pool','workType':'response'},self.reviewer)
        self.assertEqual(closed['work']['count'],0)
        self.assertFalse(closed['queues']['responses'])
        self.assertIsNotNone(self.store.get('Response',first_id))
        self.assertFalse([r for r in self.store.list('ResponseAssessment','INS-0007') if r['responseId']==first_id])

    def test_partial_response_assessments_remain_queued_until_each_received_item_has_a_decision(self):
        def command(name, rid, payload, actor=None):
            resource = self.store.lookup(rid)[1]
            return service.command(self.store, actor or self.actor, {'command': name, 'resourceId': rid, 'institutionId': 'INS-0007', 'payload': payload}, resource['revision'] if resource else 0, uid('partial-review'))
        action = command('action.propose', uid('ACT'), {'concernId': 'CON-INS-0007', 'findingVersionId': 'FNV-INS-0007-baseline', 'terms': 'Provide two independently assessed synthetic items.', 'deadline': '2026-12-20', 'requiredItems': [{'id': 'one', 'label': 'First return'}, {'id': 'two', 'label': 'Second return'}], 'commitments': [{'id': 'verify', 'label': 'Verify both items', 'required': True, 'deadline': '2026-12-20'}]})
        command('action.authorize', action['id'], {'termsHash': action['termsHash'], 'reason': 'Exact terms reviewed'}, self.reviewer)
        command('action.issue', action['id'], {'mode': 'simulated', 'dispatchReference': 'SIM-PARTIAL-ITEM-REVIEW', 'reason': 'Isolated synthetic scenario'})
        received = command('action.respond', action['id'], {'items': [{'itemId': item_id, 'content': 'Synthetic evidence for ' + item_id, 'evidenceVersionIds': ['EVDV-INS-0007-1']} for item_id in ('one', 'two')], 'commitmentClaims': ['verify'], 'reason': 'Both requested items received'})
        response_id = received['responseIds'][-1]
        def assess(item_id, accepted):
            return command('action.assessResponse', action['id'], {'responseId': response_id, 'itemAssessments': [{'itemId': item_id, 'accepted': accepted, 'reason': 'Explicit individual adequacy decision'}], 'reason': 'Review selected item only'}, self.reviewer)
        first = assess('one', True)
        snapshot = copy.deepcopy(self.store.list('ResponseAssessment', 'INS-0007'))
        pending = self.portfolio({'workScope': 'pool', 'workType': 'response'}, self.reviewer)
        self.assertEqual(pending['work']['count'], 1)
        self.assertEqual(pending['work']['counts']['response'], len(pending['queues']['responses']))
        item = pending['queues']['responses'][0]
        self.assertEqual(item['responseId'], response_id)
        self.assertEqual(item['receivedCount'], 2)
        self.assertEqual(item['assessedCount'], 1)
        self.assertEqual(item['unassessedItemIds'], ['two'])
        self.assertEqual(first['responseCoverage']['acceptedItemIds'], ['one'])
        second = assess('two', False)
        self.assertEqual(second['responseCoverage']['acceptedItemIds'], ['one'])
        complete_review = self.portfolio({'workScope': 'pool', 'workType': 'response'}, self.reviewer)
        self.assertEqual(complete_review['work']['count'], 0)
        self.assertFalse(complete_review['queues']['responses'])
        with self.assertRaises(DomainError) as caught:
            command('action.verify', action['id'], {'commitmentId': 'verify', 'evidenceVersionIds': ['EVDV-INS-0007-1'], 'reason': 'Inadequate second item cannot verify completion'}, self.reviewer)
        self.assertEqual(caught.exception.code, 'RESPONSE_NOT_ASSESSED')
        accepted = assess('two', True)
        self.assertEqual(accepted['responseCoverage']['acceptedItemIds'], ['one', 'two'])
        revoked = assess('one', False)
        self.assertEqual(revoked['responseCoverage']['acceptedItemIds'], ['two'])
        accepted = assess('one', True)
        self.assertEqual(accepted['responseCoverage']['accepted'], 2)
        for original in snapshot:
            self.assertEqual(self.store.get('ResponseAssessment', original['id']), original)
        command('action.verify', action['id'], {'commitmentId': 'verify', 'evidenceVersionIds': ['EVDV-INS-0007-1'], 'reason': 'Both independently assessed source items verify completion'}, self.reviewer)
        closed = command('action.close', action['id'], {'reason': 'Every required item accepted and commitment verified', 'nextReviewDate': '2027-03-31'}, self.reviewer)
        self.assertEqual(closed['status'], 'closed')

    def test_workspace_derives_existing_partial_coverage_without_rewriting_cached_domain_state(self):
        def command(name, rid, payload, actor=None):
            resource = self.store.lookup(rid)[1]
            return service.command(self.store, actor or self.actor, {'command': name, 'resourceId': rid, 'institutionId': 'INS-0007', 'payload': payload}, resource['revision'] if resource else 0, uid('legacy-coverage'))
        action = command('action.propose', uid('ACT'), {'concernId': 'CON-INS-0007', 'findingVersionId': 'FNV-INS-0007-baseline', 'terms': 'Review two synthetic source items.', 'deadline': '2026-12-20', 'requiredItems': [{'id': 'one', 'label': 'First return'}, {'id': 'two', 'label': 'Second return'}], 'commitments': [{'id': 'verify', 'label': 'Independent verification', 'required': True, 'deadline': '2026-12-20'}]})
        command('action.authorize', action['id'], {'termsHash': action['termsHash'], 'reason': 'Synthetic exact terms reviewed'}, self.reviewer)
        command('action.issue', action['id'], {'mode': 'simulated', 'dispatchReference': 'SIM-HISTORICAL-CACHE', 'reason': 'Isolated compatibility regression'})
        action = command('action.respond', action['id'], {'items': [{'itemId': item_id, 'content': 'Synthetic submitted return', 'evidenceVersionIds': ['EVDV-INS-0007-1']} for item_id in ('one', 'two')], 'commitmentClaims': ['verify'], 'reason': 'Both required items received'})
        response_id = action['responseIds'][-1]
        for item_id in ('one', 'two'):
            action = command('action.assessResponse', action['id'], {'responseId': response_id, 'itemAssessments': [{'itemId': item_id, 'accepted': True, 'reason': 'Independent adequate-item decision'}], 'reason': 'Partial assessment of this item'}, self.reviewer)
        # Reproduce the historical whole-response cache while retaining the
        # complete immutable item decisions as the source of truth.
        action = self.store.save('Action', action['id'], {**action, 'responseCoverage': {'received': 2, 'accepted': 1, 'required': 2, 'receivedItemIds': ['one', 'two'], 'acceptedItemIds': ['two']}})
        before = self.store.get('Action', action['id'])
        audit_before = [tuple(r) for r in self.store.conn.execute('SELECT * FROM audit')]
        outbox_before = [tuple(r) for r in self.store.conn.execute('SELECT * FROM outbox')]
        changes_before = self.store.conn.total_changes
        data = service.workspace(self.store, self.reviewer, {'institution': 'INS-0007', 'period': '2026Q3'})
        visible = next(a for a in data['resources']['Action'] if a['id'] == action['id'])
        self.assertEqual(visible['responseCoverage']['accepted'], 2)
        self.assertEqual(visible['responseCoverage']['acceptedItemIds'], ['one', 'two'])
        self.assertEqual(visible['revision'], before['revision'])
        self.assertEqual(self.store.get('Action', action['id']), before)
        self.assertEqual(self.store.conn.total_changes, changes_before)
        self.assertEqual([tuple(r) for r in self.store.conn.execute('SELECT * FROM audit')], audit_before)
        self.assertEqual([tuple(r) for r in self.store.conn.execute('SELECT * FROM outbox')], outbox_before)

    def test_reviewer_created_return_draft_is_in_officer_pool_until_explicit_assignment(self):
        from app.backend.workflow import carry_forward_preview
        aid = 'ASM-INS-0007'
        def command(name, payload, actor=None):
            current = self.store.get('Assessment', aid)
            return service.command(self.store, actor or self.actor, {'command': name, 'resourceId': aid, 'institutionId': 'INS-0007', 'payload': payload}, current['revision'], uid('returned-pool'))
        preview = carry_forward_preview(self.store, self.store.get('Assessment', aid))
        command('assessment.reviewCarried', {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [s['sectionId'] for s in preview['eligible']]})
        submitted = command('assessment.submit', {})
        review = self.store.get('Review', submitted['activeReviewId'])
        returned = command('assessment.review', {'versionId': review['versionId'], 'decision': 'returned', 'reason': 'Return to an eligible officer for revision'}, self.reviewer)
        draft = self.store.get('AssessmentDraft', returned['currentDraftId'])
        self.assertEqual(draft['createdBy'], self.reviewer['id'])
        pool = self.portfolio({'workScope': 'pool', 'workType': 'draft'})
        task = next(r for r in pool['work']['rows'] if r['assessmentId'] == aid)
        self.assertEqual(task['assignment'], 'pool')
        self.assertIsNone(task['ownerId'])
        personal = self.portfolio({'workScope': 'assigned', 'workType': 'draft'})
        self.assertNotIn(aid, {r['assessmentId'] for r in personal['work']['rows']})
        self.assertFalse(self.portfolio({'workScope': 'pool', 'workType': 'draft'}, self.reviewer)['work']['rows'])
        self.store.save('AssessmentDraft', draft['id'], {**draft, 'assignedTo': self.actor['id']})
        assigned = self.portfolio({'workScope': 'assigned', 'workType': 'draft'})
        task = next(r for r in assigned['work']['rows'] if r['assessmentId'] == aid)
        self.assertEqual(task['ownerId'], self.actor['id'])
        self.assertNotIn(aid, {r['assessmentId'] for r in self.portfolio({'workScope': 'pool', 'workType': 'draft'})['work']['rows']})

    def test_officer_created_successor_remains_personally_assigned(self):
        from app.backend.workflow import carry_forward_preview
        aid = 'ASM-INS-0007'
        def command(name, payload, actor=None):
            current = self.store.get('Assessment', aid)
            return service.command(self.store, actor or self.actor, {'command': name, 'resourceId': aid, 'institutionId': 'INS-0007', 'payload': payload}, current['revision'], uid('officer-successor'))
        preview = carry_forward_preview(self.store, self.store.get('Assessment', aid))
        command('assessment.reviewCarried', {'baselineVersionId': preview['baselineVersionId'], 'sectionIds': [s['sectionId'] for s in preview['eligible']]})
        submitted = command('assessment.submit', {})
        review = self.store.get('Review', submitted['activeReviewId'])
        command('assessment.review', {'versionId': review['versionId'], 'decision': 'approved', 'reason': 'Approved exact synthetic submission'}, self.reviewer)
        created = command('assessment.start', {})
        self.assertEqual(self.store.get('AssessmentDraft', created['currentDraftId'])['createdBy'], self.actor['id'])
        assigned = self.portfolio({'workScope': 'assigned', 'workType': 'draft'})
        self.assertIn(aid, {r['assessmentId'] for r in assigned['work']['rows']})

    def test_authorization_filters_all_queues_audit_and_history(self):
        self.add_review('INS-0007','hidden','2026Q3')
        restricted={**self.reviewer,'institutions':['INS-0011']}
        result=self.portfolio(actor=restricted)
        self.assertEqual({i['institution_id'] for i in result['institutions']},{'INS-0011'})
        for rows in result['queues'].values():
            self.assertTrue(all(r['institutionId']=='INS-0011' for r in rows))
        self.assertTrue(all(e['institution_id']=='INS-0011' for e in result['audit']))
        self.assertFalse(result['analysis']['observations'])
        with self.assertRaises(DomainError) as caught:self.portfolio({'workInstitution':'INS-0007'},restricted)
        self.assertEqual(caught.exception.status,403)

    def test_work_search_and_institution_count_destinations(self):
        result=self.portfolio({'workScope':'all','workInstitution':'INS-0007','workSearch':'credit'})
        self.assertTrue(all(r['institutionId']=='INS-0007' for r in result['work']['rows']))
        self.assertEqual(result['work']['count'],len(result['work']['rows']))
        self.assertEqual(result['work']['counts']['all'],result['work']['count'])
        for r in result['work']['rows']:
            self.assertIn('credit',(r['title']+' '+r['institutionName']+' '+r['ownerName']).lower())
        for invalid in [{'workScope':'everyone'},{'workType':'fake'},{'managementQueue':'fake'}]:
            with self.assertRaises(DomainError):self.portfolio(invalid)

    def test_institution_approved_summary_uses_other_period_version_and_real_approval_dates(self):
        # The selected Q2 workspace does not disclose a Q3 assessment as its
        # selected workbench; the institution summary still reads all permitted
        # assessment/version indexes and picks the latest approved period.
        self.store.create('Concern','CON-prior-period','INS-0007',{'title':'Prior-period concern','status':'closed','ownerId':'officer'})
        self.store.create('AssessmentVersion','ASV-prior-period','INS-0007',{'assessmentId':'ASM-prior-period','concernId':'CON-prior-period','period':'2026Q2','submittedAt':'2026-12-13T00:00:00Z'},immutable=True)
        self.store.create('Assessment','ASM-prior-period','INS-0007',{'title':'Earlier approved quarter','concernId':'CON-prior-period','period':'2026Q2','approvedVersionId':'ASV-prior-period','approvedAt':'2026-12-14T00:00:00Z','currentDraftId':None,'activeReviewId':None})
        data=service.workspace(self.store,self.actor,{'institution':'INS-0007','period':'2026Q2','assessment':'ASM-prior-period','concern':'CON-prior-period'})
        self.assertEqual(data['selectedAssessmentId'],'ASM-prior-period')
        self.assertNotIn('ASV-INS-0007-baseline',{v['id'] for v in data['resources'].get('AssessmentVersion',[])})
        institution=next(i for i in data['portfolio']['institutions'] if i['institution_id']=='INS-0007')
        latest=institution['lastApprovedAssessment']
        self.assertEqual(latest['versionId'],'ASV-INS-0007-baseline')
        self.assertEqual(latest['period'],'2026Q3')
        self.assertIsNone(latest['approvedAt'])
        self.assertIsNotNone(latest['submittedAt'])
        self.assertEqual(institution['approvedAssessmentOrder'],'reporting_period_then_recorded_approval')
        # A recorded approval timestamp is used only for the exact authoritative
        # pointer, and wins within the same approved reporting period.
        original=self.store.get('Assessment','ASM-INS-0007')
        self.store.save('Assessment',original['id'],{**original,'approvedAt':'2026-12-12T03:00:00Z'})
        result=self.portfolio({'period':'2026Q2'})
        latest=next(i for i in result['institutions'] if i['institution_id']=='INS-0007')['lastApprovedAssessment']
        self.assertEqual(latest['approvedAt'],'2026-12-12T03:00:00Z')
        restricted=self.portfolio(actor={**self.actor,'institutions':['INS-0011']})
        self.assertTrue(all(i['institution_id']!='INS-0007' for i in restricted['institutions']))

    def test_real_history_includes_both_periods_without_mutating_selected_period(self):
        result=self.portfolio()
        self.assertTrue({'2026Q2','2026Q3'} <= {o['period'] for o in result['analysis']['observations']})
        current=[o for o in result['analysis']['observations'] if o['indicatorCode']=='NPL_RATIO' and o['period']=='2026Q3'][0]
        evaluation=[e for e in result['analysis']['evaluations'] if e['observationId']==current['id']][0]
        self.assertEqual(current['value'],'0.068')
        self.assertEqual(evaluation['percentagePointChange'],'0.7')


if __name__=='__main__':unittest.main()
