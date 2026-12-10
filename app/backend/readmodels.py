"""Authorized portfolio queues. Read inside the caller's snapshot transaction.

Ownership is displayed as recorded; an eligible role pool is never described as
personal assignment. Open-work queues deliberately span originating quarters.
"""
import json
from .core import require, utc_now

OPEN_CONCERNS = frozenset({'investigating', 'open', 'monitoring', 'in_review'})
OPEN_REVIEWS = frozenset({'open', 'pending'})
WORK_TYPES = frozenset({'all', 'draft', 'review', 'response', 'follow_up', 'concern', 'action'})


def concern_matches(concern, selected='open'):
    if selected == 'monitoring':
        return concern.get('status') == 'monitoring'
    if selected == 'closed':
        return concern.get('status') in {'closed', 'dismissed'}
    if selected == 'all':
        return True
    return concern.get('status') not in {'closed', 'dismissed'}


def portfolio(store, actor, query, fixture, clock):
    from .service import overdue_rows, business_date, IDENTITIES
    from .workflow import ACTION_ACTIVE, response_item_assessments, received_accepted
    from .indicator_views import resolve_analysis
    scopes = set(actor['institutions'])
    department = query.get('dept') or None
    if department:
        permitted_departments = {institution['department_id'] for institution in fixture['tables']['Institution'] if institution['institution_id'] in scopes}
        require(department in permitted_departments,422,'INVALID_DEPARTMENT','Choose a permitted department.')
        scopes = {institution['institution_id'] for institution in fixture['tables']['Institution'] if institution['institution_id'] in scopes and institution['department_id']==department}
    institution_filter = query.get('workInstitution') or None
    require(not institution_filter or institution_filter in scopes, 403, 'FORBIDDEN', 'This identity cannot access that portfolio filter.')
    scope = query.get('workScope') or ('pool' if actor['role'] == 'reviewer' else 'assigned')
    work_type = query.get('workType', 'all')
    management_filter = query.get('managementQueue', 'reviews')
    require(scope in {'assigned', 'pool', 'all'}, 422, 'INVALID_FILTER', 'Choose assigned work, the eligible pool, or all permitted work.')
    require(work_type in WORK_TYPES, 422, 'INVALID_FILTER', 'Choose a supported work type.')
    require(management_filter in {'reviews', 'overdue', 'escalations'}, 422, 'INVALID_FILTER', 'Choose a management queue.')
    instant = clock.get('evaluationInstant') if isinstance(clock, dict) else clock
    instant = instant or '2026-12-14T01:00:00Z'
    today = business_date(instant)
    institutions = [i for i in fixture['tables']['Institution'] if i['institution_id'] in scopes]
    institution_map = {i['institution_id']: i for i in institutions}
    permitted_people = {key: value['name'] for key, value in IDENTITIES.items()}
    system_people = {'synthetic-seed':'Scenario setup','synthetic-fixture':'Scenario history','overdue-worker':'Follow-up evaluation','generation-worker':'Drafting service'}
    fixture_people = {p['user_id']: p['display_name'] for p in fixture['tables'].get('User', [])}
    resources = {}
    for row in store.conn.execute('SELECT * FROM resources ORDER BY rowid'):
        if row['institution_id'] in scopes:
            resources.setdefault(row['kind'], []).append(store._row(row))
    indexes = {kind: {r['id']: r for r in records} for kind, records in resources.items()}
    def lookup(kind, key):
        return indexes.get(kind, {}).get(key, {})
    def owner_name(owner):
        if not owner:
            return 'Unassigned'
        if owner in permitted_people:
            return permitted_people[owner]
        if owner in system_people:
            return system_people[owner]
        if owner in fixture_people:
            permitted_people[owner] = fixture_people[owner]
            return fixture_people[owner]
        return 'Unassigned'
    def destination(resource, assessment=None):
        concern_id = resource.get('concernId') or (assessment or {}).get('concernId')
        concern = lookup('Concern', concern_id)
        return {'institutionId': resource['institutionId'], 'institutionName': institution_map.get(resource['institutionId'], {}).get('name', 'Institution'),
                'concernId': concern_id, 'concernTitle': concern.get('title'), 'assessmentId': (assessment or {}).get('id'),
                'period': resource.get('period') or (assessment or {}).get('period') or query.get('period', '2026Q3')}
    def row(kind, resource, title, screen, owner=None, due=None, assessment=None, extra=None):
        assigned = owner == actor['id']
        known_owner = bool(owner and owner not in system_people)
        return {**destination(resource, assessment), 'id': kind+':'+resource['id'], 'resourceId': resource['id'], 'type': kind,
                'title': title, 'status': resource.get('status', 'open'), 'ownerId': owner if known_owner else None,
                'ownerName': (owner_name(owner) if owner in IDENTITIES or owner in fixture_people else 'Recorded owner') if known_owner else 'Unassigned', 'assignment': 'assigned' if assigned else 'other' if known_owner else 'pool',
                'dueDate': due or None, 'isOverdue': bool(due and due < today), 'destinationScreen': screen, **(extra or {})}
    concerns = resources.get('Concern', [])
    concern_rows = []
    tasks = []
    for c in concerns:
        linked_assessments = [a for a in resources.get('Assessment', []) if a.get('concernId') == c['id']]
        linked = linked_assessments[0] if len(linked_assessments) == 1 else None
        item = row('concern', c, c.get('title', 'Supervisory concern'), 'w3', c.get('ownerId'), c.get('nextReviewDate'), linked, {'concernId': c['id']})
        concern_rows.append(item)
        if actor['role'] == 'officer' and concern_matches(c):
            tasks.append(item)
    for a in resources.get('Assessment', []):
        draft = lookup('AssessmentDraft', a.get('currentDraftId'))
        if draft and draft.get('status') == 'editable' and actor['role'] == 'officer':
            owner = draft.get('assignedTo') or draft.get('preparedBy')
            if not owner:
                creator = IDENTITIES.get(draft.get('createdBy'))
                owner = creator['id'] if creator and creator.get('role') == 'officer' and a['institutionId'] in creator.get('institutions', []) else None
            tasks.append(row('draft', a, a.get('title') or lookup('Concern', a.get('concernId')).get('title', 'Assessment draft'), 'w2', owner, a.get('dueDate'), a, {'status': 'draft', 'draftId': draft['id']}))
    review_rows = []
    for review in resources.get('Review', []):
        if review.get('status') not in OPEN_REVIEWS:
            continue
        a = lookup('Assessment', review.get('assessmentId'))
        if not a:
            continue
        version = lookup('AssessmentVersion', review.get('versionId'))
        item = row('review', review, a.get('title') or lookup('Concern', a.get('concernId')).get('title', 'Assessment review'), 'w5',
                   review.get('reviewerId') or review.get('assignedTo') or review.get('reviewer_user_id'), review.get('dueDate') or review.get('dueAt'), a,
                   {'reviewId': review['id'], 'versionId': review.get('versionId'), 'baselineVersionId': review.get('baselineVersionId'), 'period': version.get('period') or a.get('period')})
        review_rows.append(item)
        if actor['role'] == 'reviewer':
            tasks.append(item)
    response_rows = []
    for response in resources.get('Response', []):
        action = lookup('Action', response.get('actionId'))
        if not action or action.get('status') not in ACTION_ACTIVE:
            continue
        received_ids = {item['itemId'] for item in response.get('items', [])}
        decisions = response_item_assessments(response, resources.get('ResponseAssessment', []))
        unassessed_ids = received_ids - set(decisions)
        if not unassessed_ids:
            continue
        item = row('response', response, action.get('terms', 'Institution response'), 'w6', response.get('assignedTo'), None, extra={'actionId': action['id'], 'concernId': action.get('concernId'), 'status': 'awaiting_assessment', 'responseId': response['id'], 'receivedCount': len(received_ids), 'assessedCount': len(decisions), 'unassessedItemIds': sorted(unassessed_ids)})
        response_rows.append(item)
        if actor['role'] == 'reviewer':
            tasks.append(item)
    for action in resources.get('Action', []):
        if action.get('status') == 'proposed' and actor['role'] == 'reviewer':
            tasks.append(row('action', action, action.get('terms', 'Action authorization'), 'w6', action.get('reviewerId'), None, extra={'actionId': action['id']}))
        if action.get('status') == 'authorized' and actor['role'] == 'officer':
            tasks.append(row('action', action, action.get('terms', 'Record action issuance'), 'w6', action.get('ownerId') or action.get('proposedBy'), None, extra={'actionId': action['id']}))
        if not action.get('issuedAt') or action.get('status') not in {'awaiting_response', 'under_follow_up', 'escalated'}:
            continue
        if actor['role'] == 'officer':
            for commitment in action.get('commitments', []):
                if commitment.get('status') == 'verified_complete':
                    continue
                item = row('follow_up', action, commitment.get('label', 'Commitment follow-up'), 'w6', action.get('ownerId') or action.get('proposedBy'), commitment.get('effectiveDeadline') or commitment.get('deadline'), extra={'actionId': action['id'], 'commitmentId': commitment['id'], 'status': commitment.get('status', 'open')})
                item['id'] += ':'+commitment['id']
                tasks.append(item)
        if actor['role'] == 'reviewer' and action.get('issuance'):
            # These are eligible team decisions, not invented personal
            # assignments or new deadlines. Match the existing command gates:
            # a completion claim must have accepted item-level adequacy before
            # evidence-backed verification can be undertaken.
            assessments = resources.get('ResponseAssessment', [])
            responses = [response for response in resources.get('Response', []) if response.get('actionId') == action['id']]
            for commitment in action.get('commitments', []):
                if commitment.get('status') not in {'under_verification', 'institution_reported_complete'}:
                    continue
                adequate_claim = False
                for response in responses:
                    if commitment['id'] not in response.get('commitmentClaims', []):
                        continue
                    required_items = {item['itemId'] for item in response.get('items', [])}
                    decisions = response_item_assessments(response, assessments)
                    accepted_items = {item_id for item_id, decision in decisions.items() if decision['accepted']}
                    adequate_claim = adequate_claim or required_items <= accepted_items
                if adequate_claim:
                    item = row('follow_up', action, 'Verify completion · '+commitment.get('label', 'Commitment'), 'w6',
                               extra={'actionId': action['id'], 'commitmentId': commitment['id'], 'status': commitment['status'], 'followUpKind': 'verification'})
                    item['id'] += ':verification:'+commitment['id']
                    tasks.append(item)
            required_commitments = [commitment for commitment in action.get('commitments', []) if commitment.get('required')]
            coverage = received_accepted(store, action)
            if required_commitments and all(commitment.get('status') == 'verified_complete' for commitment in required_commitments) and coverage['accepted'] == coverage['required']:
                item = row('follow_up', action, 'Review closure · '+action.get('terms', 'Supervisory action'), 'w6',
                           extra={'actionId': action['id'], 'status': 'awaiting_closure', 'followUpKind': 'closure'})
                item['id'] += ':closure'
                tasks.append(item)
    overdue = []
    for obligation in overdue_rows(store, scopes, instant):
        action = lookup('Action', obligation['actionId'])
        item = row('follow_up', action, obligation.get('label', 'Required commitment'), 'w6', action.get('ownerId') or action.get('proposedBy'), obligation['deadline'], extra={**obligation, 'actionId': action['id'], 'concernId': action.get('concernId')})
        item['id'] += ':'+obligation['commitmentId']
        overdue.append(item)
    escalations = []
    for review in resources.get('EscalationReview', []):
        if review.get('status') != 'open':
            continue
        action = lookup('Action', review.get('actionId'))
        if not action:
            continue
        item = row('escalation', review, review.get('label', 'Escalation review'), 'm1', review.get('reviewerId'), review.get('deadline'), extra={'actionId': action['id'], 'concernId': action.get('concernId'), 'escalationReviewId': review['id']})
        escalations.append(item)
    def permitted_filter(rows):
        return [r for r in rows if not institution_filter or r['institutionId'] == institution_filter]
    tasks = permitted_filter(tasks)
    work_search = str(query.get('workSearch') or '').strip().casefold()
    if work_search:
        tasks = [r for r in tasks if work_search in ' '.join(str(r.get(k) or '') for k in ('title','institutionName','ownerName')).casefold()]
    scoped = [r for r in tasks if scope == 'all' or r['assignment'] == scope]
    work_rows = [r for r in scoped if work_type == 'all' or r['type'] == work_type]
    work_rows.sort(key=lambda r: (r['dueDate'] is None, r['dueDate'] or '', r['institutionName'], r['title']))
    reviews, overdue, escalations, concern_rows, response_rows = map(permitted_filter, (review_rows, overdue, escalations, concern_rows, response_rows))
    management_rows = {'reviews': reviews, 'overdue': overdue, 'escalations': escalations}[management_filter]
    institution_summaries = []
    for institution in institutions:
        iid = institution['institution_id']
        assessments = [a for a in resources.get('Assessment', []) if a['institutionId'] == iid]
        approved = []
        for assessment in assessments:
            version = lookup('AssessmentVersion', assessment.get('approvedVersionId'))
            if not version or version.get('institutionId') != iid or version.get('assessmentId') != assessment['id']:
                continue
            approved.append({'assessmentId': assessment['id'], 'versionId': version['id'],
                             'concernId': assessment.get('concernId'), 'title': assessment.get('title') or lookup('Concern', assessment.get('concernId')).get('title', 'Supervisory assessment'),
                             'period': version.get('period') or assessment.get('period'),
                             'approvedAt': version.get('approvedAt') or assessment.get('approvedAt'),
                             'submittedAt': version.get('submittedAt')})
        # Historical approvals can lack timestamps. Prefer the latest declared
        # approved reporting period; within that period use a recorded approval
        # date if known, then a stable assessment reference. Submission is never
        # treated as an approval timestamp.
        approved.sort(key=lambda item: (item.get('period') or '', item.get('approvedAt') or '', item['assessmentId']), reverse=True)
        evidence = [e for e in resources.get('EvidenceDocument', []) if e['institutionId'] == iid]
        last_received = max((e.get('receivedDate') for e in evidence if e.get('receivedDate')), default=None)
        institution_summaries.append({**institution, 'openConcerns': sum(concern_matches(c) for c in concerns if c['institutionId'] == iid),
                'openActions': sum(a.get('status') != 'closed' for a in resources.get('Action', []) if a['institutionId'] == iid),
                'editableDrafts': sum(bool(a.get('currentDraftId')) for a in assessments), 'openReviews': sum(r['institutionId'] == iid for r in review_rows),
                'evidenceCount': len(evidence), 'latestEvidenceReceived': last_received,
                'lastApprovedAssessment': approved[0] if approved else None, 'approvedAssessmentOrder': 'reporting_period_then_recorded_approval',
                'assessments': [{**{k:a.get(k) for k in ('id','title','period','concernId','approvedVersionId','currentDraftId','activeReviewId')},
                                 'appliedRAMVersionId': a.get('appliedRAMVersionId', a.get('approvedVersionId')),
                                 'ramApplicationPending': a.get('approvedVersionId') != a.get('appliedRAMVersionId', a.get('approvedVersionId'))}
                                for a in assessments]})
    audit = []
    for event in store.conn.execute('SELECT * FROM audit ORDER BY sequence DESC'):
        if event['institution_id'] not in scopes or institution_filter and event['institution_id'] != institution_filter:
            continue
        item = dict(event)
        item['actorName'] = owner_name(item['actor_id'])
        item['institutionName'] = institution_map.get(item['institution_id'], {}).get('name', 'Institution')
        item['details'] = json.loads(item['details'])
        audit.append(item)
    analysis_iid = query.get('institution', actor['institutions'][0])
    analysis_basis = query.get('analysisBasis', 'individual')
    analysis_period = query.get('period', '2026Q3')
    selection_prefix = f'observation.{analysis_iid}.{analysis_period}.{analysis_basis}.'
    selected_observations = {key[len(selection_prefix):]: value for key, value in query.items() if key.startswith(selection_prefix)}
    analysis = resolve_analysis([observation for observation in resources.get('Observation', []) if observation['institutionId'] == analysis_iid],
                                [evaluation for evaluation in resources.get('Evaluation', []) if evaluation['institutionId'] == analysis_iid],
                                store.list('IndicatorDefinition'), analysis_iid, analysis_period, analysis_basis, selected_observations)
    return {'snapshot': {'recordedAt': utc_now(), 'evaluationInstant': instant, 'businessDate': today},
            'scope': {'mode': 'portfolio', 'institutionId': institution_filter, 'authorizedInstitutionCount': len(scopes), 'periodScope': 'All open obligations, across originating periods'},
            'people': permitted_people, 'owners': [{'id':v['id'],'name':v['name']} for v in IDENTITIES.values() if query.get('institution', actor['institutions'][0]) in v['institutions']], 'institutions': institution_summaries,
            'analysis': analysis,
            'queues': {'tasks': tasks, 'assigned': [r for r in tasks if r['assignment'] == 'assigned'], 'pool': [r for r in tasks if r['assignment'] == 'pool'],
                       'reviews': reviews, 'overdue': overdue, 'escalations': escalations, 'concerns': concern_rows, 'responses': response_rows},
            'work': {'scope': scope, 'filter': work_type, 'rows': work_rows, 'count': len(work_rows), 'counts': {kind: sum(kind == 'all' or r['type'] == kind for r in scoped) for kind in WORK_TYPES}},
            'management': {'filter': management_filter, 'rows': management_rows, 'count': len(management_rows), 'counts': {'reviews': len(reviews), 'overdue': len(overdue), 'escalations': len(escalations)}},
            'audit': audit}
