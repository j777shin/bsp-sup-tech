"""Readable, authorized snapshot of one selected synthetic supervisory case."""
from html import escape
from .core import require

def render(data, query):
    resources = data['resources']
    rows = lambda kind: resources.get(kind, [])
    get = lambda kind, ref: next((r for r in rows(kind) if r['id'] == ref), None)
    assessment = get('Assessment', query.get('assessment') or data.get('selectedAssessmentId'))
    require(assessment, 422, 'ASSESSMENT_REQUIRED', 'Select one assessment before downloading its case brief.')
    concern = get('Concern', assessment['concernId'])
    approved = get('AssessmentVersion', assessment.get('approvedVersionId'))
    from .ram_application import applied_version_id
    applied = get('AssessmentVersion', applied_version_id(assessment))
    applications = [r for r in rows('RAMApplication') if r.get('assessmentId') == assessment['id']]
    draft = get('AssessmentDraft', assessment.get('currentDraftId'))
    review = get('Review', assessment.get('activeReviewId'))
    submitted = get('AssessmentVersion', review.get('versionId')) if review else None
    selected = applied if query.get('view') == 'ram' else approved if query.get('view') == 'approved' else submitted or draft or approved
    actions = [a for a in rows('Action') if a['concernId'] == assessment['concernId']]
    if query.get('action'):
        actions = [a for a in actions if a['id'] == query['action']]
        require(actions, 422, 'CONTEXT_MISMATCH', 'The selected action does not belong to this assessment concern.')
    runs = [r for r in rows('AssistantRun') if r['assessmentId'] == assessment['id'] and r['period'] == assessment['period']]
    evidence_ids = set()
    def refs(value):
        if isinstance(value, dict):
            if value.get('versionId') and get('EvidenceVersion', value['versionId']): evidence_ids.add(value['versionId'])
            for k, v in value.items():
                if k == 'evidenceVersionIds': evidence_ids.update(v)
                refs(v)
        elif isinstance(value, list):
            for item in value: refs(item)
    responses = [r for r in rows('Response') if r.get('actionId') in {a['id'] for a in actions}]
    refs(selected); refs(applied); refs(applications); refs(actions); refs(responses)
    current_proposals = {r.get('acceptedProposalVersionId') or r.get('currentProposalVersionId') for r in runs}
    proposals = [p for p in rows('AssistantProposalVersion') if p['id'] in current_proposals]
    people = {p['id']:p['name'] for p in data.get('directory', [])}
    refs(proposals)
    def t(value): return escape(str(value if value is not None else 'Not recorded'))
    def table(headers, values):
        return '<table><thead><tr>'+''.join('<th>'+t(h)+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+t(v)+'</td>' for v in row)+'</tr>' for row in values)+'</tbody></table>'
    issues = ['Concern remains '+concern['status']+'.', 'Synthetic data and local demo identities; institutional connectors are unconfigured.', 'Citations and numerical checks do not replace supervisory judgment.']
    for a in actions:
        coverage = a.get('responseCoverage', {})
        next_step = 'reviewer authorizes exact terms before officer issuance' if a['status']=='proposed' else 'officer records authorized issuance' if a['status']=='authorized' else 'reviewer may authorize action closure; concern review remains separate' if all(c.get('status')=='verified_complete' for c in a.get('commitments',[])) else 'officer obtains missing items; reviewer assesses adequacy and independently verifies commitments'
        issues.append(a['id']+': '+str(coverage.get('received',0))+'/'+str(coverage.get('required',len(a.get('requiredItems',[]))))+' received; '+str(coverage.get('accepted',0))+' accepted. Next: '+next_step+'.')
        issues += [a['id']+': '+c['label']+' — '+c.get('status','unverified').replace('_',' ') for c in a.get('commitments',[]) if c.get('status') != 'verified_complete']
    modes = sorted({r.get('executionMode', 'not recorded')+' / '+r.get('provider','not recorded') for r in runs})
    html = '<!doctype html><html lang="en"><meta charset="utf-8"><title>Synthetic supervisory case brief</title><style>body{font:16px/1.5 system-ui;max-width:1100px;margin:40px auto;padding:0 24px;color:#122b45}h1,h2{color:#073149}table{border-collapse:collapse;width:100%;margin:16px 0}th,td{border:1px solid #cdd8e3;text-align:left;vertical-align:top;padding:10px;min-width:95px;overflow-wrap:anywhere}th:first-child,td:first-child{min-width:140px}p,li{white-space:pre-wrap;overflow-wrap:anywhere}.note{background:#edf4fa;padding:16px}a{color:#065f85}@media print{body{margin:0;font-size:11px}tr{break-inside:avoid}}</style>'
    html += '<h1>Supervisory case brief</h1><p class="note">Fictional institution · synthetic case snapshot · no official BSP decision or external issuance.</p>'
    html += '<h2>'+t(data['institution']['name'])+'</h2><p>'+t(assessment.get('title') or concern.get('title') or 'Selected supervisory assessment')+' · '+t(assessment['period'])+' · Snapshot '+t(data['clock'].get('businessDate'))+' (scenario date)</p>'
    html += table(['Assessment','Selected record','Approved assessment','Applied RAM basis','AI execution modes'], [[assessment['id'],(selected or {}).get('id'),assessment.get('approvedVersionId'),applied_version_id(assessment),', '.join(modes) or 'No assistant run recorded']])
    html += '<p>The selected record is '+('the applied RAM' if query.get('view') == 'ram' else 'the approved assessment' if selected is approved else 'an exact submission awaiting independent review' if selected is submitted else 'an editable working draft')+'. Using assistant wording does not approve an assessment. Assessment approval and RAM application are separate human decisions.</p>'
    html += '<h2>RAM application</h2><p>'+('Approved assessment awaiting RAM application; the previous RAM remains in effect.' if assessment.get('approvedVersionId') != applied_version_id(assessment) else 'The applied RAM matches the approved assessment.')+'</p>'
    if not applications:
        html += '<p>Pre-existing RAM baseline; no historical application receipt is claimed.</p>'
    for receipt in applications:
        html += '<h3>Application '+t(receipt['id'])+'</h3>'+table(['Previous version / hash','Applied version / hash','Actor / time','Reason'],[[str(receipt.get('oldVersionId'))+' / '+str(receipt.get('oldContentHash')),receipt['newVersionId']+' / '+receipt['newContentHash'],people.get(receipt['appliedBy'],receipt['appliedBy'])+' / '+receipt['appliedAt'],receipt['reason']]])
        html += table(['Changed section','Previous judgment','Applied judgment'],[[c['label'],str(c.get('before')),str(c.get('after'))] for c in receipt['sectionChanges']])
    html += '<h2>Assessment changes and judgment</h2>'
    comparison = get('AssessmentVersion', (selected or {}).get('baselineVersionId')) or approved
    baseline = {s['id']:s for s in (comparison or {}).get('sections',[])}
    sections = (selected or {}).get('sections',[])
    changed = [s for s in sections if any(s.get(k) != baseline.get(s['id'],{}).get(k) for k in ('rationale','inherentRisk','riskManagement','netRisk','rating','citations'))]
    html += '<p>Comparison record: '+t((comparison or {}).get('id'))+'. This is the declared submission baseline, which may be an earlier returned submission; the separately applied RAM basis is named above.</p>'
    html += table(['Changed section','Baseline rationale','Selected rationale / judgment'],[[s.get('label',s['id']),baseline.get(s['id'],{}).get('rationale','No baseline'),s.get('rationale')] for s in changed]) if changed else '<p>No additional rationale or rating change from the declared baseline.</p>'
    html += '<details><summary>All '+str(len(sections))+' selected assessment sections</summary>'+table(['Section','Rationale','State / rating'],[[s.get('label',s['id']),s.get('rationale'),s.get('state','')+' / '+str(s.get('netRisk') or s.get('rating') or 'Not assigned')] for s in sections])+'</details>'
    html += '<h2>Action draft and follow-up</h2>'
    html += table(['Action / owner','Terms','State / deadline','Required information','Verification'], [[a['id']+' / '+people.get(a.get('ownerId',a.get('proposedBy')),a.get('ownerId','Unassigned')),a['terms'],a['status'].replace('_',' ')+' / '+a['deadline'],'; '.join(i['label'] for i in a.get('requiredItems',[])),'; '.join(c['label']+': '+c.get('status','unverified').replace('_',' ') for c in a.get('commitments',[]))] for a in actions]) if actions else '<p>No action has been proposed for this concern.</p>'
    if responses:
        html += '<details><summary>Response history and supporting versions</summary>'+table(['Response','Items received / exact supporting versions'], [[r['id'], '; '.join(i['content']+' — '+', '.join(i.get('evidenceVersionIds',[])) for i in r.get('items',[]))] for r in responses])+'</details>'
    action_runs = [r for r in runs if r.get('useCase') == 'action_draft']
    for run in action_runs:
        p = get('AssistantProposalVersion', run.get('acceptedProposalVersionId') or run.get('currentProposalVersionId'))
        if p: html += '<h3>Prepared action wording — '+t(run['status'])+'</h3><p>'+t(p['proposedWording'])+'</p><p>Proposal '+t(p['id'])+' · '+t(run.get('executionMode'))+' · adoption is separate from action authorization.</p><h4>Evidence gaps recorded at preparation (historical)</h4><ul>'+''.join('<li>'+t(g)+'</li>' for g in p.get('evidenceGaps',[]))+'</ul>'
    html += '<h2>Open issues and supervisory checks</h2><ul>'+''.join('<li>'+t(i)+'</li>' for i in dict.fromkeys(issues))+'</ul>'
    html += '<h2>Exact supporting references</h2>'
    for ref in sorted(evidence_ids):
        source = get('EvidenceVersion', ref)
        if source:
            html += '<article id="'+t(ref)+'"><h3>'+t(source['title'])+'</h3><p>Version '+t(source.get('version'))+' · '+t(ref)+' · '+t(source.get('qualityStatus'))+' · Hash '+t(source.get('contentHash', source.get('hash')))+'</p><ol>'+''.join('<li>'+t(line)+'</li>' for line in source['content'].splitlines())+'</ol></article>'
    html += '<h2>Exact proposal citation destinations</h2>'
    for proposal in proposals:
        html += '<p>'+t(proposal['id'])+'</p><ul>'+''.join('<li><a href="#'+t(c['versionId'])+'">'+t(c['versionId'])+' · lines '+t(c['startLine'])+'–'+t(c['endLine'])+'</a><p>'+t(c['quote'])+'</p></li>' for c in proposal.get('citations',[]))+'</ul>'
    html += '<h2>Preparation and decision provenance</h2>'+table(['Run','Use case / mode','State','Exact proposal / human decision'], [[r['id'],r.get('useCase','assessment')+' / '+r.get('executionMode','not recorded'),r['status'],str(r.get('acceptedProposalVersionId') or r.get('currentProposalVersionId') or '')+' / '+str(r.get('decisionId') or '')] for r in runs])
    html += '<p>Provider configuration is not evidence of successful inference. This brief contains saved records only; unsaved form edits are excluded. Historical versions remain in the application and JSON export.</p></html>'
    return html
