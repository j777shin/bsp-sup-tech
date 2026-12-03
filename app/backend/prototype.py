"""Persistent counterparts of the verified pre-upgrade W3/W4/W8 prototype.

Imports are additive synthetic history. Existing immutable Signal records remain
source snapshots; mutable SignalState records hold triage. Signal summaries are
separate from assessment drafting and never exercise supervisory action authority.
"""
import copy
import datetime as dt
import re
from .core import DomainError, require, uid, digest, utc_now

BASELINE = 'b4708b73d984ef460676c8985959518b58b4cdcb'
IMPORT_KEY = 'prototype.original-records.v1'
DECISIONS = {'dismiss', 'log_event', 'enhanced_monitoring', 'request_to_bank', 'deep_dive', 'propose_examination', 'escalate_to_rmod'}
DEMO_OWNER = {'USR-LSANTOS': 'officer', 'USR-TVILLANUEVA': 'reviewer'}


def _role(actor, roles):
    require(actor.get('role') in roles, 403, 'FORBIDDEN', 'This local demonstration role cannot perform that operation.')


def _text(value, name, required=True, limit=20000):
    require(isinstance(value, str) and len(value) <= limit and (not required or value.strip()), 422, 'VALIDATION_ERROR', name + ' must be valid text.')
    return value.strip()


def _date(value, name='Date', optional=False):
    if optional and value in (None, ''):
        return None
    require(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), 422, 'VALIDATION_ERROR', name + ' must be a calendar date.')
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        raise DomainError(422, 'VALIDATION_ERROR', name + ' is not a calendar date.')
    return value


def _fields(payload, allowed):
    require(isinstance(payload, dict) and not (set(payload) - set(allowed)), 400, 'UNSUPPORTED_FIELD', 'Unsupported command fields; actor and authority are server-owned.')


def _get(store, kind, rid, iid):
    require(isinstance(rid, str) and 0 < len(rid) <= 160, 422, 'VALIDATION_ERROR', 'Choose a valid record.')
    row = store.get(kind, rid)
    require(row, 404, 'NOT_FOUND', kind + ' was not found.')
    require(row['institutionId'] == iid, 403, 'FORBIDDEN', 'The record belongs to a different institution.')
    return row


def _body(row):
    return {k: copy.deepcopy(v) for k, v in row.items() if k not in {'id', 'revision', 'institutionId'}}


def _save(store, kind, row, patch):
    return store.save(kind, row['id'], {**_body(row), **copy.deepcopy(patch)})


def _event(store, actor, command, kind, row, reason=None, details=None):
    store.audit(actor, command, kind, row['id'], row['institutionId'], reason=reason, details=details)
    store.outbox('prototype.changed', uid('EVT'), row['institutionId'], {'command': command, 'kind': kind, 'resourceId': row['id'], 'revision': row['revision']})
    return row


def _evidence(store, ids, iid, required=True):
    require(isinstance(ids, list) and len(ids) <= 50 and all(isinstance(x, str) for x in ids) and len(set(ids)) == len(ids), 422, 'VALIDATION_ERROR', 'Choose distinct evidence versions.')
    require(not required or ids, 422, 'EVIDENCE_REQUIRED', 'Select the relevant received evidence.')
    return [_get(store, 'EvidenceVersion', rid, iid) for rid in ids]


def signal_context(store, signal, fixture):
    """Source trace is read-only and institution checked at each source hop."""
    iid = signal['institutionId']
    value = store.get('SourceIndicatorValue', signal.get('indicator_value_id')) if signal.get('indicator_value_id') else None
    if value and value['institutionId'] != iid:
        value = None
    definition_id = value.get('indicator_id') if value else None
    definition = store.get('IndicatorDefinition', definition_id) if definition_id else None
    rule = store.get('RuleVersion', signal.get('threshold_id')) if signal.get('threshold_id') else None
    if rule and rule['institutionId'] not in (None, iid):
        rule = None
    if rule:
        original_rule = next((r for r in fixture['tables']['ThresholdRule'] if r['threshold_id'] == rule['id']), None)
        if original_rule:
            rule = {**rule, 'actionOnBreach': original_rule.get('action_on_breach'), 'decideWithinDays': original_rule.get('decide_within_days'), 'guidanceMode': 'Original synthetic rule guidance; not a validated BSP deadline.'}
    submission_id = signal.get('submission_id') or (value or {}).get('submission_id')
    submission = store.get('SourceSubmission', submission_id) if submission_id else None
    if submission and submission['institutionId'] != iid:
        submission = None
    news = [store.get('NewsItem', nid) for nid in (signal.get('news_ids') or [])]
    news = [n for n in news if n and n['institutionId'] == iid]
    return {'indicator': {**value, 'definition': definition} if value else None, 'rule': rule, 'submission': submission, 'news': news, 'sourcePayload': signal.get('source_payload')}


def _signal_snapshot(store, signal, fixture):
    state = store.get('SignalState', 'SSTATE-' + signal['id'])
    context = signal_context(store, signal, fixture)
    return {'signalId': signal['id'], 'stateId': state['id'] if state else None, 'stateRevision': state['revision'] if state else None,
            'status': state['status'] if state else signal['status'], 'title': signal['title'], 'detail': signal.get('detail'),
            'source': signal['source'], 'detectedAt': signal.get('detected_at'), 'sourceHash': digest(_body(signal)), 'context': context}


def _line(snapshot, index):
    indicator = snapshot['context']['indicator']
    news = snapshot['context']['news']
    source = (indicator or {}).get('source_system') or ('SFI Pulse' if snapshot['source'] == 'sfi_pulse' else snapshot['source'].replace('_', ' ').title())
    source_date = (indicator or {}).get('reference_period') or (max((n.get('published_at', '') for n in news), default='')[:10]) or (snapshot.get('detectedAt') or '')[:10]
    return {'id': 'line-' + str(index), 'text': snapshot['title'] + (' — ' + snapshot['detail'] if snapshot.get('detail') else ''),
            'signalId': snapshot['signalId'], 'sourceLabel': source, 'sourceDate': source_date, 'sourceHash': snapshot['sourceHash']}


def seed(store, fixture):
    """Versioned, missing-record-only import; never reseed or replace user work."""
    if store.setting(IMPORT_KEY):
        return
    tables, counts = fixture['tables'], {}
    def add(kind, rid, iid, data, immutable=False):
        existing_kind, existing = store.lookup(rid)
        require(not existing or existing_kind == kind, 409, 'IMPORT_ID_CONFLICT', 'Original record identifier conflicts with another resource kind.')
        if not existing:
            store.create(kind, rid, iid, data, immutable=immutable)
            counts[kind] = counts.get(kind, 0) + 1
    for row in tables['Signal']:
        iid, rid = row['institution_id'], row['signal_id']
        add('Signal', rid, iid, {**row, 'scenarioHistory': True}, True)
        signal = store.get('Signal', rid)
        add('SignalState', 'SSTATE-' + rid, iid, {'signalId': rid, 'status': signal['status'], 'ownerId': DEMO_OWNER.get(signal.get('assigned_to_user_id'), signal.get('assigned_to_user_id')),
            'assignedUserId': signal.get('assigned_to_user_id'), 'decideBy': signal.get('decide_by'), 'sourceReference': rid, 'scenarioHistory': True})
    signal_scopes = {r['signal_id']: r['institution_id'] for r in tables['Signal']}
    for row in tables['SignalDecision']:
        iid = signal_scopes.get(row['signal_id'])
        if iid:
            add('SignalDecision', row['decision_id'], iid, {**row, 'signalId': row['signal_id'], 'decisionType': row['decision_type'], 'reason': row['reason'], 'actorId': row['decided_by_user_id'], 'recordedAt': row['decided_at'], 'followUpDue': row.get('follow_up_due'), 'activityId': row.get('activity_id'), 'ticklerId': row.get('tickler_entry_id'), 'scenarioHistory': True}, True)
    for row in tables['NewsItem']:
        add('NewsItem', row['news_id'], row['institution_id'], {**row, 'scenarioHistory': True}, True)
    for row in tables['InformationRequest']:
        evidence_ids = [e['evidence_id'] for e in tables['EvidenceItem'] if e.get('rfi_id') == row['rfi_id'] and e['institution_id'] == row['institution_id']]
        add('InformationRequest', row['rfi_id'], row['institution_id'], {**row, 'item': row['item'], 'status': row['status'], 'dueDate': row.get('due_at'), 'activityId': row.get('activity_id'), 'channel': row.get('channel'),
            'receivedEvidenceVersionIds': [], 'acceptedEvidenceVersionIds': [], 'historicalEvidenceIds': evidence_ids, 'receiptComplete': bool(row.get('received_at')), 'historicalSentAt': row.get('sent_at'), 'receivedAt': row.get('received_at'),
            'issuance': None, 'issuedAt': row.get('sent_at'), 'requestedBy': row.get('requested_by_user_id'), 'sourceReference': row['rfi_id'], 'scenarioHistory': True, 'receiptBasis': 'Historical metadata; original file unavailable' if evidence_ids else None})
    for row in tables['EvidenceItem']:
        add('EvidenceItem', row['evidence_id'], row['institution_id'], {**row, 'requestId': row.get('rfi_id'), 'contentAvailable': False, 'availabilityReason': 'The original prototype contains only placeholder file references. Import actual synthetic text separately.', 'scenarioHistory': True}, True)
    for row in tables['AISummary']:
        iid, sid = row['institution_id'], row['summary_id']
        if store.get('SignalSummary', sid):
            continue
        items = sorted([r for r in tables['AISummaryItem'] if r['summary_id'] == sid], key=lambda r: r['order'])
        manifest, lines = [], []
        for item in items:
            signal = store.get('Signal', item['signal_id'])
            require(signal and signal['institutionId'] == iid, 422, 'IMPORT_CITATION_INVALID', 'An original summary citation is outside its institution.')
            snapshot = _signal_snapshot(store, signal, fixture)
            manifest.append(snapshot)
            lines.append({'id': item['item_id'], 'text': item['text'], 'signalId': item['signal_id'], 'sourceLabel': item['source_label'], 'sourceDate': item['source_date'], 'sourceHash': snapshot['sourceHash']})
        version_id = 'SSV-' + sid + '-baseline'
        content = {'summaryId': sid, 'periodStart': row['period_start'], 'periodEnd': row['period_end'], 'lines': lines, 'signalManifest': manifest, 'suggestedNextStep': row.get('suggested_next_step'),
                   'editedText': row.get('edited_text'), 'provider': 'Historical synthetic prototype fixture', 'model': None, 'legacyModelLabel': row.get('model_id'), 'template': row.get('prompt_version'), 'simulated': True, 'scenarioHistory': True}
        add('SignalSummaryVersion', version_id, iid, {**content, 'contentHash': digest(content), 'generatedAt': row['generated_at']}, True)
        add('SignalSummary', sid, iid, {'currentVersionId': version_id, 'approvedVersionId': version_id if row['status'] in {'approved', 'edited_and_approved'} else None, 'status': row['status'],
            'periodStart': row['period_start'], 'periodEnd': row['period_end'], 'generatedAt': row['generated_at'], 'simulated': True, 'scenarioHistory': True, 'sourceReference': sid})
        if row.get('reviewed_at'):
            add('SignalSummaryReview', 'SSR-' + sid + '-baseline', iid, {'summaryId': sid, 'versionId': version_id, 'contentHash': digest(content), 'decision': row['status'], 'reason': row.get('review_reason'), 'actorId': row.get('reviewed_by_user_id'), 'recordedAt': row['reviewed_at'], 'scenarioHistory': True}, True)
    store.set_setting(IMPORT_KEY, {'version': 1, 'baselineCommit': BASELINE, 'importedAt': utc_now(), 'created': counts, 'policy': 'Only missing original synthetic records; no existing record overwritten.'})
    store.audit({'id': 'prototype-history-import'}, 'prototype.history_imported', 'PrototypeImport', IMPORT_KEY, None, details={'baselineCommit': BASELINE, 'created': counts})
    store.outbox('prototype.history_imported', IMPORT_KEY, None, {'baselineCommit': BASELINE, 'created': counts})


def read(store, actor, query, fixture, clock):
    iid = query.get('institution') or actor['institutions'][0]
    require(iid in actor['institutions'], 403, 'FORBIDDEN', 'This institution is not permitted.')
    for names, kind in [(('signal', 'sig'), 'Signal'), (('request',), 'InformationRequest'), (('summary', 's'), 'SignalSummary')]:
        selected = next((query[name] for name in names if query.get(name)), None)
        if selected:
            linked = store.get(kind, selected)
            require(linked, 404, 'NOT_FOUND', 'The referenced supervisory record was not found.')
            require(linked['institutionId'] in actor['institutions'], 403, 'FORBIDDEN', 'The referenced record is outside your permitted institutions.')
            require(linked['institutionId'] == iid, 422, 'CONTEXT_MISMATCH', 'The referenced record belongs to a different selected institution.')
    signals = []
    states = {s['signalId']: s for s in store.list('SignalState', iid)}
    decisions = store.list('SignalDecision', iid)
    concerns = store.list('Concern', iid)
    for signal in store.list('Signal', iid):
        state = states.get(signal['id'])
        signals.append({**signal, 'stateId': state['id'] if state else None, 'stateRevision': state['revision'] if state else None,
            'status': state['status'] if state else signal['status'], 'sourceStatus': signal['status'], 'ownerId': state.get('ownerId') if state else None, 'decideBy': state.get('decideBy') if state else signal.get('decide_by'), 'detectedAt': signal.get('detected_at'),
            'context': signal_context(store, signal, fixture), 'decisions': [d for d in decisions if d['signalId'] == signal['id']], 'linkedConcernIds': [c['id'] for c in concerns if signal['id'] in c.get('signalIds', [])],
            'followUps': [r for r in store.list('SignalFollowUp', iid) if r['signalId'] == signal['id']]})
    requests = []
    today = clock['businessDate']
    for request in store.list('InformationRequest', iid):
        dispatched = bool(request.get('issuance') or request.get('historicalSentAt'))
        requests.append({**request, 'isOverdue': bool(dispatched and not request.get('receiptComplete') and request.get('dueDate') and request['dueDate'] < today),
                         'receivedCount': len(request.get('receivedEvidenceVersionIds', [])), 'acceptedCount': len(request.get('acceptedEvidenceVersionIds', [])),
                         'receipts': [r for r in store.list('InformationRequestReceipt', iid) if r['requestId'] == request['id']],
                         'assessments': [r for r in store.list('InformationRequestAssessment', iid) if r['requestId'] == request['id']]})
    legacy_evidence = [{**row, 'supportsFindingIds': [finding['finding_id'] for finding in fixture['tables']['Finding'] if finding['institution_id'] == iid and row['id'] in finding.get('evidence_ids', [])]} for row in store.list('EvidenceItem', iid)]
    activities = [{**row, 'sourceFindingCount': sum(finding['institution_id'] == iid and finding.get('activity_id') == row['id'] for finding in fixture['tables']['Finding'])} for row in store.list('SupervisoryActivity', iid)]
    bank_filter = query.get('signalInstitution')
    require(not bank_filter or bank_filter in actor['institutions'], 403, 'FORBIDDEN', 'This signal bank filter is outside your permitted portfolio.')
    names = {row['institution_id']: row['name'] for row in fixture['tables']['Institution'] if row['institution_id'] in actor['institutions']}
    people = {row['user_id']: row['display_name'] for row in fixture['tables']['User']}
    signal_queue = []
    summary_queue = []
    for bank_id in actor['institutions']:
        for signal in store.list('Signal', bank_id):
            state = store.get('SignalState', 'SSTATE-' + signal['id'])
            if bank_filter and bank_filter != bank_id:
                continue
            signal_queue.append({'id': signal['id'], 'institutionId': bank_id, 'institutionName': names.get(bank_id), 'stateId': state['id'] if state else None, 'stateRevision': state['revision'] if state else None,
                'status': state['status'] if state else signal['status'], 'ownerId': state.get('ownerId') if state else None, 'ownerName': people.get(signal.get('assigned_to_user_id'), 'Unassigned'), 'source': signal['source'], 'title': signal['title'], 'detail': signal.get('detail'), 'severity': signal['severity'], 'detectedAt': signal.get('detected_at'), 'decideBy': state.get('decideBy') if state else signal.get('decide_by')})
        for summary in store.list('SignalSummary', bank_id):
            current_version = store.get('SignalSummaryVersion', summary.get('currentVersionId'))
            valid_version = current_version and current_version['institutionId'] == bank_id and current_version.get('summaryId') == summary['id']
            summary_queue.append({**summary, 'institutionName': names.get(bank_id), 'lineCount': len(current_version.get('lines', [])) if valid_version else None})
    return {'baselineCommit': BASELINE, 'signals': signals, 'signalQueue': signal_queue, 'summaryQueue': summary_queue, 'requests': requests, 'summaries': store.list('SignalSummary', iid), 'summaryVersions': store.list('SignalSummaryVersion', iid), 'summaryReviews': store.list('SignalSummaryReview', iid),
            'legacyEvidence': legacy_evidence, 'activities': activities, 'capabilities': {'triage': 'Working local persistence', 'requestExchange': 'Manually recorded or simulated; no messages sent', 'signalSummaries': 'Simulated', 'externalSources': 'Unconfigured'}}


def handle(store, actor, command, resource_id, iid, payload):
    if command.startswith('signal.'):
        return _signal_command(store, actor, command, resource_id, iid, payload)
    if command.startswith('request.'):
        return _request_command(store, actor, command, resource_id, iid, payload)
    if command.startswith('signalSummary.'):
        return _summary_command(store, actor, command, resource_id, iid, payload)
    return None


def _signal_command(store, actor, command, rid, iid, payload):
    _role(actor, {'officer'})
    state = _get(store, 'SignalState', rid, iid)
    signal = _get(store, 'Signal', state['signalId'], iid)
    if command == 'signal.startReview':
        _fields(payload, set())
        require(state['status'] == 'new', 409, 'INVALID_TRANSITION', 'Only a new signal can start review.')
        state = _save(store, 'SignalState', state, {'status': 'in_review', 'reviewStartedBy': actor['id'], 'reviewStartedAt': utc_now()})
        return _event(store, actor, command, 'SignalState', state)
    if command == 'signal.decide':
        _fields(payload, {'decisionType', 'reason', 'followUpDue', 'plannedQuarter'})
        require(state['status'] in {'new', 'in_review'}, 409, 'INVALID_TRANSITION', 'This signal already has a terminal triage decision.')
        decision = payload.get('decisionType')
        require(isinstance(decision, str) and decision in DECISIONS, 422, 'VALIDATION_ERROR', 'Choose a supported signal decision.')
        reason = _text(payload.get('reason'), 'Decision rationale')
        due = _date(payload.get('followUpDue'), 'Follow-up date', optional=True)
        activity_id = tickler_id = followup_id = None
        from .service import business_date
        if decision == 'log_event':
            tickler_id = uid('TIC')
            today = business_date()
            entry = store.create('TicklerEntry', tickler_id, iid, {'entryDate': today, 'entry_date': today, 'category': 'news' if signal['source'] == 'sfi_pulse' else 'other', 'text': 'Logged from signal: ' + signal['title'], 'authorId': actor['id'], 'author_user_id': actor['id'], 'sourceRef': signal['id'], 'source_ref': signal['id'], 'recordedAt': utc_now()})
            _event(store, actor, 'signal.tickler_recorded', 'TicklerEntry', entry, reason)
        if decision == 'propose_examination':
            quarter = payload.get('plannedQuarter')
            require(isinstance(quarter, str) and re.fullmatch(r'20\d{2}Q[1-4]', quarter), 422, 'VALIDATION_ERROR', 'Choose the proposed examination quarter.')
            activity_id = uid('ACT')
            activity = store.create('SupervisoryActivity', activity_id, iid, {'title': 'Proposed targeted examination: ' + signal['title'], 'activity_type': 'onsite_examination_targeted', 'planned_quarter': quarter, 'start_date': None, 'end_date': None, 'status': 'proposed', 'lead_user_id': actor['id'], 'team_user_ids': [], 'originSignalId': signal['id'], 'authorityStatus': 'Proposal only; examination authorization is not configured.'})
            _event(store, actor, 'signal.examination_proposed', 'SupervisoryActivity', activity, reason)
        if decision in {'enhanced_monitoring', 'request_to_bank', 'deep_dive', 'escalate_to_rmod'}:
            followup_id = uid('SIGWORK')
            work = store.create('SignalFollowUp', followup_id, iid, {'signalId': signal['id'], 'type': decision, 'reason': reason, 'dueDate': due, 'ownerId': actor['id'], 'status': 'open', 'authorityStatus': 'Recorded follow-up work; no outbound communication or automatic rating/action approval.'})
            _event(store, actor, 'signal.follow_up_recorded', 'SignalFollowUp', work, reason)
        event = store.create('SignalDecision', uid('DEC'), iid, {'signalId': signal['id'], 'decisionType': decision, 'reason': reason, 'actorId': actor['id'], 'recordedAt': utc_now(), 'followUpDue': due, 'activityId': activity_id, 'ticklerId': tickler_id, 'followUpId': followup_id}, immutable=True)
        state = _save(store, 'SignalState', state, {'status': 'escalated' if decision == 'escalate_to_rmod' else 'decided', 'lastDecisionId': event['id'], 'lastDecidedAt': event['recordedAt']})
        return _event(store, actor, command, 'SignalState', state, reason, {'decisionId': event['id'], 'activityId': activity_id, 'ticklerId': tickler_id, 'followUpId': followup_id})
    raise DomainError(422, 'UNKNOWN_COMMAND', 'Unsupported signal command.')


def _request_command(store, actor, command, rid, iid, payload):
    if command == 'request.create':
        _role(actor, {'officer'})
        _fields(payload, {'item', 'dueDate', 'activityId', 'channel', 'signalId'})
        activity_id = payload.get('activityId') or None
        signal_id = payload.get('signalId') or None
        if activity_id:
            _get(store, 'SupervisoryActivity', activity_id, iid)
        if signal_id:
            _get(store, 'Signal', signal_id, iid)
        channel = payload.get('channel', 'existing_channel')
        require(isinstance(channel, str) and channel in {'existing_channel', 'email', 'portal', 'hard_copy', 'other'}, 422, 'VALIDATION_ERROR', 'Choose an exchange channel.')
        request = store.create('InformationRequest', rid, iid, {'item': _text(payload.get('item'), 'Requested item'), 'dueDate': _date(payload.get('dueDate'), 'Due date', optional=True), 'activityId': activity_id, 'signalId': signal_id, 'channel': channel,
            'status': 'draft', 'createdBy': actor['id'], 'requestedBy': actor['id'], 'createdAt': utc_now(), 'receivedEvidenceVersionIds': [], 'acceptedEvidenceVersionIds': [], 'receiptComplete': False, 'issuance': None, 'historicalEvidenceIds': []})
        return _event(store, actor, command, 'InformationRequest', request)
    request = _get(store, 'InformationRequest', rid, iid)
    reason = _text(payload.get('reason'), 'Request record rationale')
    if command == 'request.issue':
        _role(actor, {'officer'})
        _fields(payload, {'mode', 'dispatchReference', 'reason'})
        require(request['status'] == 'draft', 409, 'INVALID_TRANSITION', 'Only a draft request can record dispatch.')
        require(isinstance(payload.get('mode'), str) and payload.get('mode') in {'simulated', 'recorded'}, 422, 'VALIDATION_ERROR', 'Choose simulated exchange or an existing external dispatch record.')
        issuance = {'mode': payload['mode'], 'dispatchReference': _text(payload.get('dispatchReference'), 'Dispatch reference', limit=500), 'recordedBy': actor['id'], 'recordedAt': utc_now(), 'authority': 'Record only; this operation neither authorizes nor sends correspondence.'}
        request = _save(store, 'InformationRequest', request, {'status': 'sent', 'issuance': issuance, 'issuedAt': issuance['recordedAt']})
    elif command == 'request.receive':
        _role(actor, {'officer'})
        _fields(payload, {'evidenceVersionIds', 'reason', 'complete'})
        require(request.get('issuance') or request.get('historicalSentAt'), 409, 'INVALID_TRANSITION', 'Record the existing dispatch or an explicit simulation before receipt.')
        require(request['status'] not in {'accepted', 'closed'}, 409, 'INVALID_TRANSITION', 'This request is already accepted.')
        refs = payload.get('evidenceVersionIds', [])
        _evidence(store, refs, iid)
        complete = payload.get('complete', True)
        require(isinstance(complete, bool), 422, 'VALIDATION_ERROR', 'Receipt completeness must be explicit.')
        all_refs = list(dict.fromkeys(request.get('receivedEvidenceVersionIds', []) + refs))
        receipt = store.create('InformationRequestReceipt', uid('RFIR'), iid, {'requestId': rid, 'evidenceVersionIds': refs, 'complete': complete, 'reason': reason, 'recordedBy': actor['id'], 'recordedAt': utc_now()}, immutable=True)
        request = _save(store, 'InformationRequest', request, {'status': 'received' if complete else 'partially_received', 'receivedEvidenceVersionIds': all_refs, 'receiptComplete': complete, 'receivedAt': receipt['recordedAt'], 'receiptBasis': 'Explicit versioned evidence receipt'})
    elif command == 'request.assess':
        _role(actor, {'reviewer'})
        _fields(payload, {'acceptedEvidenceVersionIds', 'reason'})
        received = request.get('receivedEvidenceVersionIds', [])
        require(received, 409, 'INVALID_TRANSITION', 'Receive inspectable evidence before assessing adequacy.')
        accepted = payload.get('acceptedEvidenceVersionIds', [])
        _evidence(store, accepted, iid, required=False)
        require(set(accepted) <= set(received), 422, 'CONTEXT_MISMATCH', 'Only evidence actually received for this request can be accepted.')
        store.create('InformationRequestAssessment', uid('RFIA'), iid, {'requestId': rid, 'receivedEvidenceVersionIds': received, 'acceptedEvidenceVersionIds': accepted, 'reason': reason, 'recordedBy': actor['id'], 'recordedAt': utc_now()}, immutable=True)
        request = _save(store, 'InformationRequest', request, {'status': 'accepted' if request.get('receiptComplete') and set(accepted) == set(received) else 'under_review', 'acceptedEvidenceVersionIds': accepted})
    else:
        raise DomainError(422, 'UNKNOWN_COMMAND', 'Unsupported request command.')
    return _event(store, actor, command, 'InformationRequest', request, reason)


def _summary_command(store, actor, command, rid, iid, payload):
    from .service import fixture, EVALUATION_INSTANT
    if command == 'signalSummary.generate':
        _role(actor, {'officer'})
        _fields(payload, {'signalIds', 'periodStart', 'periodEnd'})
        ids = payload.get('signalIds')
        require(isinstance(ids, list) and 0 < len(ids) <= 50 and all(isinstance(x, str) for x in ids) and len(set(ids)) == len(ids), 422, 'VALIDATION_ERROR', 'Select the signals to summarize.')
        start, end = _date(payload.get('periodStart'), 'Period start'), _date(payload.get('periodEnd'), 'Period end')
        require((dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days == 6, 422, 'VALIDATION_ERROR', 'A weekly signal summary covers seven calendar days.')
        manifest = []
        for signal_id in ids:
            signal = _get(store, 'Signal', signal_id, iid)
            detected = (signal.get('detected_at') or '')[:10]
            require(start <= detected <= end, 422, 'CONTEXT_MISMATCH', 'A selected signal was detected outside this summary week.')
            manifest.append(_signal_snapshot(store, signal, fixture()))
        lines = [_line(snapshot, index + 1) for index, snapshot in enumerate(manifest)]
        content = {'summaryId': rid, 'periodStart': start, 'periodEnd': end, 'lines': lines, 'signalManifest': manifest, 'suggestedNextStep': 'Review the cited signals and record a separate supervisory decision for each concern.', 'editedText': None,
            'provider': 'deterministic-signal-summary/v1', 'model': None, 'template': 'weekly-signals/v1', 'simulated': True, 'scenarioEvaluationInstant': EVALUATION_INSTANT}
        version = store.create('SignalSummaryVersion', uid('SSV'), iid, {**content, 'contentHash': digest(content), 'generatedAt': utc_now()}, immutable=True)
        summary = store.create('SignalSummary', rid, iid, {'currentVersionId': version['id'], 'approvedVersionId': None, 'status': 'draft_unreviewed', 'periodStart': start, 'periodEnd': end, 'generatedAt': version['generatedAt'], 'simulated': True, 'createdBy': actor['id']})
        return _event(store, actor, command, 'SignalSummary', summary, details={'versionId': version['id'], 'contentHash': version['contentHash'], 'provider': content['provider']})
    if command == 'signalSummary.review':
        _role(actor, {'officer', 'reviewer'})
        _fields(payload, {'versionId', 'decision', 'reason', 'editedText'})
        summary = _get(store, 'SignalSummary', rid, iid)
        require(summary['status'] == 'draft_unreviewed', 409, 'INVALID_TRANSITION', 'This summary already has a review decision.')
        require(payload.get('versionId') == summary['currentVersionId'], 409, 'EXACT_VERSION_MISMATCH', 'Review the exact displayed summary version.')
        version = _get(store, 'SignalSummaryVersion', summary['currentVersionId'], iid)
        require(version['summaryId'] == rid, 422, 'CONTEXT_MISMATCH', 'Summary version belongs to another record.')
        decision = payload.get('decision')
        require(isinstance(decision, str) and decision in {'approved', 'rejected'}, 422, 'VALIDATION_ERROR', 'Choose approval or rejection.')
        reason = _text(payload.get('reason'), 'Review rationale')
        edited = _text(payload.get('editedText', ''), 'Edited wording', required=False)
        if edited:
            content = _body(version)
            content.pop('contentHash', None)
            content.pop('generatedAt', None)
            content.update({'editedText': edited, 'previousVersionId': version['id'], 'editedBy': actor['id']})
            version = store.create('SignalSummaryVersion', uid('SSV'), iid, {**content, 'contentHash': digest(content), 'generatedAt': utc_now()}, immutable=True)
        # Recheck every captured signal citation before any derived disclosure.
        for line in version['lines']:
            signal = _get(store, 'Signal', line['signalId'], iid)
            require(digest(_body(signal)) == line['sourceHash'], 409, 'CITATION_CHANGED', 'The cited signal source changed unexpectedly.')
        status = 'edited_and_approved' if decision == 'approved' and edited else decision
        review = store.create('SignalSummaryReview', uid('SSR'), iid, {'summaryId': rid, 'versionId': version['id'], 'reviewedDisplayedVersionId': payload['versionId'], 'contentHash': version['contentHash'], 'decision': status, 'reason': reason, 'actorId': actor['id'], 'recordedAt': utc_now()}, immutable=True)
        patch = {'status': status, 'currentVersionId': version['id'], 'reviewedAt': review['recordedAt'], 'reviewedBy': actor['id']}
        if decision == 'approved':
            patch['approvedVersionId'] = version['id']
            from .service import business_date
            today = business_date()
            text = edited or '\n'.join(line['text'] for line in version['lines'])
            tickler = store.create('TicklerEntry', uid('TIC'), iid, {'entryDate': today, 'entry_date': today, 'category': 'other', 'text': text, 'authorId': actor['id'], 'author_user_id': actor['id'], 'sourceRef': rid, 'source_ref': rid, 'summaryVersionId': version['id'], 'recordedAt': utc_now(), 'simulatedSource': True})
            patch['ticklerId'] = tickler['id']
            _event(store, actor, 'signalSummary.tickler_recorded', 'TicklerEntry', tickler, reason, {'summaryVersionId': version['id']})
        summary = _save(store, 'SignalSummary', summary, patch)
        return _event(store, actor, command, 'SignalSummary', summary, reason, {'reviewId': review['id'], 'versionId': version['id'], 'contentHash': version['contentHash']})
    raise DomainError(422, 'UNKNOWN_COMMAND', 'Unsupported signal-summary command.')
