import {render as actionAssistant,bind as bindActionAssistant} from './action-assistant.js';
import {actionTabs,sourceActionView,bindActionSources} from './action-sources.js';
import { esc, text, label, status, date, dateTime, periodLabel, person, list, find, selectedAssessment, selectedConcern, head, section, table, field, area, options, submit, reason, empty, asOf, versionDetails } from '../components.js';
import { evidenceChoice, citations } from '../evidence.js';

const activeStates = ['awaiting_response', 'under_follow_up', 'escalated'];
const owner = (d, id) => d.portfolio?.people?.[id] ? text(d.portfolio.people[id].replace(/ \(demo\)$/, '')) : person(d, id);
const excerpt = (value, count = 92) => String(value || 'Supervisory action').length > count ? String(value).slice(0, count - 1) + '…' : String(value || 'Supervisory action');
const coverage = action => ({ received: 0, accepted: 0, required: action.requiredItems?.length || 0, receivedItemIds: [], acceptedItemIds: [], ...(action.responseCoverage || {}) });
const required = action => (action.commitments || []).filter(c => c.required);
const progress = action => `${required(action).filter(c => c.status === 'verified_complete').length}/${required(action).length} verified`;
function effectiveDeadline(action) {
  const deadlines = required(action).filter(c => c.status !== 'verified_complete').map(c => c.effectiveDeadline || c.deadline).filter(Boolean).sort();
  return deadlines[0] || action.deadline;
}
function due(d, action) {
  const value = effectiveDeadline(action);
  const eligible = Boolean(action.issuedAt) && activeStates.includes(action.status);
  const outstanding=required(action).filter(commitment=>commitment.status!=='verified_complete');
  if(eligible&&required(action).length&&!outstanding.length)return '<span>All required commitments verified</span>';
  const overdue = eligible && outstanding.some(commitment=>(commitment.effectiveDeadline||commitment.deadline)<d.clock?.businessDate);
  return `<span class="deadline-date">${date(value)}</span>${overdue ? ' <span class="deadline-overdue">· Overdue</span>' : !eligible && action.status !== 'closed' ? '<span class="small muted">Not active until issued</span>' : ''}`;
}
function form(type, action, content, extra = '', className = '') {
  return `<form data-form="${type}" data-id="${esc(action?.id || '')}" data-resource-id="${esc(action?.id || '')}" ${extra} class="${className}">${content}<p class="field-error" data-action-error role="alert" hidden></p></form>`;
}
function responseDecisions(d, response) {
  const received = new Set(response.items.map(item => item.itemId));
  const decisions = new Map();
  // Match the server's insertion-ordered immutable item-decision history.
  for (const assessment of list(d, 'ResponseAssessment')) {
    if (assessment.responseId !== response.id || assessment.actionId !== response.actionId || assessment.institutionId !== response.institutionId) continue;
    for (const item of assessment.itemAssessments || []) if (received.has(item.itemId)) decisions.set(item.itemId, item);
  }
  return decisions;
}
function adequateClaim(d, action, commitmentId) {
  return list(d, 'Response').filter(response => response.actionId === action.id && response.commitmentClaims?.includes(commitmentId)).some(response => {
    const decisions = responseDecisions(d, response);
    return response.items.every(item => decisions.get(item.itemId)?.accepted === true);
  });
}
function responseHistory(d, action) {
  const reviewer = d.actor.role === 'reviewer';
  return list(d, 'Response').filter(response => response.actionId === action.id).map((response, index) => {
    const assessments = list(d, 'ResponseAssessment').filter(assessment => assessment.responseId === response.id && assessment.actionId === action.id && assessment.institutionId === response.institutionId);
    const decisions = responseDecisions(d, response);
    const assessedCount = response.items.filter(item => decisions.has(item.itemId)).length;
    const progress = assessedCount === response.items.length ? 'Assessed' : assessedCount ? 'Partially assessed' : 'Awaiting assessment';
    return `<details class="record-panel" data-response-record="${esc(response.id)}"><summary>Response ${index + 1} · ${date(response.recordedAt)} · ${progress} · ${assessedCount}/${response.items.length} items assessed</summary><p class="small muted">Recorded by ${owner(d, response.recordedBy)} · ${dateTime(response.recordedAt)}</p>${response.items.map(item => {
      const definition = action.requiredItems.find(value => value.id === item.itemId);
      const decision = decisions.get(item.itemId);
      return `<article class="response-item" data-response-item-status="${esc(item.itemId)}"><h4>${text(definition?.label || 'Requested information')}</h4><p>${text(item.content)}</p>${citations(d, item.evidenceVersionIds)}<p class="small">Adequacy · ${decision ? decision.accepted ? 'Accepted' : 'Needs follow-up' : 'Not yet assessed'}${decision ? ' · ' + text(decision.reason) : ''}</p></article>`;
    }).join('')}<p><b>Completion claims:</b> ${(response.commitmentClaims || []).map(id => text(action.commitments.find(c => c.id === id)?.label || 'Commitment')).join(', ') || 'None'}</p>${reviewer && activeStates.includes(action.status) ? `<details class="edit-panel"><summary>${assessedCount === response.items.length ? 'Record a revised adequacy assessment' : assessedCount ? 'Assess remaining response items' : 'Assess response'}</summary><p class="small muted">Choose the items you assessed. Leaving an item unchanged preserves its earlier decision; items without a decision stay in the assessment queue.</p>${form('action-assess-response', action, response.items.map(item => {
      const decision = decisions.get(item.itemId);
      return `<fieldset class="form-grid"><legend>${text(action.requiredItems.find(value => value.id === item.itemId)?.label || 'Received item')} · ${decision ? decision.accepted ? 'Accepted' : 'Needs follow-up' : 'Not assessed'}</legend><label>Adequacy<select name="decision-${esc(item.itemId)}"><option value="">${decision ? 'Keep existing decision' : 'Leave unassessed'}</option>${options([['accepted', 'Accept as adequate'], ['not_adequate', 'Needs follow-up']], '')}</select></label>${area('itemReason-' + item.itemId, 'Item assessment rationale', decision?.reason || '', false)}</fieldset>`;
    }).join('') + reason('Overall coverage and adequacy rationale') + submit('Save response assessment'), `data-response="${esc(response.id)}"`)}</details>` : ''}${assessments.length ? `<details><summary>Assessment history · ${assessments.length}</summary>${table(['Recorded (UTC)', 'Reviewer', 'Item decisions', 'Rationale'], assessments.map(value => [dateTime(value.recordedAt), owner(d, value.recordedBy), (value.itemAssessments || []).map(item => `${text(action.requiredItems.find(required => required.id === item.itemId)?.label || item.itemId)} · ${item.accepted ? 'Accepted' : 'Needs follow-up'} · ${text(item.reason)}`).join('<br>'), text(value.reason)]))}</details>` : ''}</details>`;
  }).join('') || empty('No response has been recorded.');
}

function responseForm(d, action) {
  return `<details class="edit-panel" id="record-response"><summary>Record response</summary><p class="small muted">Select the items actually received and attach relevant evidence to each. Receipt and an institution’s completion claim require separate assessment.</p>${form('action-response', action, (action.requiredItems || []).map(item => `<fieldset data-response-item="${esc(item.id)}"><legend>${text(item.label)}</legend><label class="check"><input type="checkbox" name="receivedItems" value="${esc(item.id)}">Included in this response</label><div class="form-grid" data-response-content>${area('content-' + item.id, 'Received content', '', false)}${evidenceChoice(d, 'evidence-' + item.id)}</div></fieldset>`).join('') + `<fieldset><legend>Institution completion claims</legend>${action.commitments.map(commitment => `<label class="check"><input type="checkbox" name="commitmentClaims" value="${esc(commitment.id)}" ${commitment.status === 'verified_complete' ? 'disabled' : ''}>${text(commitment.label)}</label>`).join('')}</fieldset>` + reason('Receipt note') + submit('Record response'))}</details>`;
}
function commitmentControls(d, action) {
  return action.commitments.filter(commitment => commitment.status !== 'verified_complete').map(commitment => `<details class="record-panel"><summary>${text(commitment.label)} · ${label(commitment.status)}</summary>${adequateClaim(d, action, commitment.id) && ['institution_reported_complete', 'under_verification'].includes(commitment.status) ? `<details class="edit-panel"><summary>Verify completion</summary>${form('action-verify', action, evidenceChoice(d) + reason('Evidence-backed verification rationale') + submit('Verify completion'), `data-commitment="${esc(commitment.id)}"`)}</details>` : '<p class="small muted">Assess and accept the received items in this completion claim before independent verification.</p>'}<details class="edit-panel"><summary>Approve deadline extension</summary>${form('action-extend', action, field('deadline', 'Approved extended deadline', '', 'date') + `<p class="small muted">Current deadline ${date(commitment.effectiveDeadline || commitment.deadline)}. The original deadline stays in the record.</p>` + reason('Extension rationale') + submit('Approve extension'), `data-commitment="${esc(commitment.id)}"`)}</details></details>`).join('');
}
function actionDetail(d, action, href) {
  const reviewer = d.actor.role === 'reviewer';
  const c = coverage(action);
  const canClose = required(action).length > 0 && required(action).every(commitment => commitment.status === 'verified_complete') && c.accepted === c.required;
  const concern = find(d, 'Concern', action.concernId);
  const finding = find(d, 'FindingVersion', action.findingVersionId);
  const events = (d.audit || []).filter(event => (event.resource_id || event.resourceId) === action.id);
  const eventLabels = { 'action.propose': 'Action proposed', 'action.authorize': 'Action authorized', 'action.issue': 'Issuance recorded', 'action.respond': 'Response recorded', 'action.assessResponse': 'Response assessed', 'action.verify': 'Commitment verified', 'action.extend': 'Deadline extended', 'action.close': 'Closure authorized', 'action.reopen': 'Action reopened', 'action.escalate': 'Escalation authorized', 'ownership.transferred': 'Ownership transferred' };
  let controls = '';
  if (reviewer && action.status === 'proposed') controls += `<details class="edit-panel" open><summary>Authorize action</summary>${form('action-authorize', action, reason('Authorization rationale') + submit('Authorize action'))}</details>`;
  if (!reviewer && action.status === 'authorized') controls += `<details class="edit-panel" open><summary>Record issuance</summary>${form('action-issue', action, `<label>Issuance mode<select name="mode">${options([['simulated', 'Simulated issuance'], ['recorded', 'Record an external dispatch']], 'simulated')}</select></label><p class="small muted">Simulation records this demonstration without sending a message. Recorded dispatch requires a reference to an external issuance.</p>` + field('dispatchReference', 'Dispatch or simulation reference') + reason('Issuance note') + submit('Record issuance'), '', 'form-grid')}</details>`;
  if (!reviewer && activeStates.includes(action.status)) controls += responseForm(d, action);
  if (reviewer && activeStates.includes(action.status)) controls += commitmentControls(d, action) + (canClose ? `<details class="edit-panel"><summary>Authorize closure</summary>${form('action-close', action, field('nextReviewDate', 'Next concern review', concern?.nextReviewDate || '', 'date') + `<p class="small muted">Closure updates the concern’s next review and adds an entry to the institution tickler. The concern’s status stays the officer’s separate judgment.</p>` + reason('Closure decision rationale') + submit('Authorize closure'), '', 'form-grid')}</details>` : '<p class="next-step">Closure requires every required commitment verified and every required information item accepted.</p>');
  if (reviewer && action.status === 'closed') controls += `<details class="edit-panel"><summary>Reopen action</summary>${form('action-reopen', action, reason('Reopening rationale') + submit('Reopen action'))}</details>`;
  return `<div class="record-breadcrumb"><a href="${href('w6', { action: '', compose: '' })}">Actions register</a><span aria-hidden="true">/</span><span>Selected action</span></div>` + section('Action follow-up', `<div class="record-heading"><h2 class="action-terms">${text(action.terms)}</h2><div class="inline-meta">${status(action.status)}${action.issuance?.mode === 'simulated' ? status('Simulated') : ''}<span>Owner · ${owner(d, action.ownerId || action.proposedBy)}</span></div></div><dl class="metadata"><dt>Concern</dt><dd><a href="${href('w3', { concern: action.concernId, assessment: '' })}">${text(concern?.title || 'Linked concern')}</a></dd><dt>Approved finding</dt><dd>${text(finding?.title)}</dd><dt>Authorization</dt><dd>${action.authorization ? owner(d, action.authorization.actorId) + ' · ' + date(action.authorization.recordedAt) : 'Awaiting authorization'}</dd><dt>Issuance</dt><dd>${action.issuance ? label(action.issuance.mode) + ' · ' + text(action.issuance.dispatchReference) : 'Not issued'}</dd><dt>Response deadline</dt><dd>${date(action.deadline)}</dd></dl>${versionDetails({ action: action.id, revision: action.revision, approvedFindingVersion: action.findingVersionId, authorizedTerms: action.termsHash })}`) +
    section('Required information', `<div class="coverage-strip"><span><b>${c.received}/${c.required}</b> received</span><span><b>${c.accepted}/${c.required}</b> accepted</span><span><b>${progress(action)}</b></span></div>${table(['Required item', 'Receipt', 'Adequacy'], (action.requiredItems || []).map(item => [text(item.label), c.receivedItemIds.includes(item.id) ? 'Received' : 'Not received', c.acceptedItemIds.includes(item.id) ? 'Accepted' : 'Not accepted']))}`) +
    section('Commitments', table(['Commitment', 'Owner', 'State', 'Original due date', 'Effective due date', 'Verification evidence'], action.commitments.map(commitment => [text(commitment.label), owner(d, commitment.ownerId || action.ownerId || action.proposedBy), status(commitment.status), date(commitment.originalDeadline || commitment.deadline), date(commitment.effectiveDeadline || commitment.deadline), citations(d, commitment.evidenceVersionIds) || 'None']))) +
    (controls ? section('Next action', controls) : '') + section('Responses and assessment', responseHistory(d, action)) + communicationPanel(d,action) +
    `<details class="panel"><summary>History and approved extensions</summary>${action.extensions?.length ? table(['Commitment', 'Previous due date', 'Approved due date', 'Reviewer', 'Rationale'], action.extensions.map(extension => [text(action.commitments.find(c => c.id === extension.commitmentId)?.label), date(extension.previousDeadline), date(extension.deadline), owner(d, extension.approvedBy), text(extension.reason)])) : '<p class="small muted">No deadline extensions have been approved.</p>'}${table(['Recorded (UTC)', 'Event', 'Actor', 'Rationale'], events.map(event => [dateTime(event.recorded_at || event.recordedAt), text(eventLabels[event.action] || 'Record updated'), owner(d, event.actor_id || event.actorId), text(event.reason)]))}${list(d, 'ClosureDecision').filter(decision => decision.actionId === action.id).map(decision => `<article><h3>Closure decision · ${date(decision.recordedAt)}</h3><p>${text(decision.reason)} · ${owner(d, decision.authorizedBy)}</p>${decision.nextReviewDate ? `<p class="small muted">Concern next review set to ${date(decision.nextReviewDate)}</p>` : ''}</article>`).join('')}</details>`;
}
function communicationPanel(d,action){
 const c=coverage(action),a=list(d,'Assessment').find(a=>a.concernId===action.concernId),basis=action.preparation?.approvedAssessmentVersionId||a?.approvedVersionId;
 const artifacts=list(d,'CommunicationArtifact').filter(r=>r.actionId===action.id);
 const missing=action.requiredItems.filter(i=>!c.receivedItemIds.includes(i.id)),pending=action.requiredItems.filter(i=>c.receivedItemIds.includes(i.id)&&!c.acceptedItemIds.includes(i.id));
 return section('Communication and response comparison',`<p>ERRA-inspired proposed prototype fit · deterministic request coverage. Data: synthetic · Inference: deterministic calculation · External connection: unavailable; action dispatch simulation is separate. This comparison does not assess semantic adequacy or close work.</p>${table(['Request coverage','Items'],[['Not received',text(missing.map(i=>i.label).join('; ')||'None')],['Received, awaiting human acceptance',text(pending.map(i=>i.label).join('; ')||'None')],['Commitments awaiting verification',text(action.commitments.filter(c=>c.status!=='verified_complete').map(c=>c.label).join('; ')||'None')]])}<p>Prepare a real standalone HTML draft containing this exact saved action, requested evidence, deadlines and versioned basis. No signature or external transmission is created.</p>${d.actor.role==='officer'&&basis?`<form data-form="communication-prepare" data-id="${esc(action.id)}" data-resource-id="${esc(action.id)}" data-basis="${esc(basis)}"><label class="check"><input type="checkbox" required>I inspected these saved terms and the selected approved assessment context.</label>${submit('Save communication draft')}</form>`:'<p>An officer and approved assessment context are required to prepare the draft.</p>'}${artifacts.length?`<ul>${artifacts.map(r=>`<li><a href="/api/communications/${encodeURIComponent(r.id)}/download" download>Download saved communication draft</a> · ${text(r.id)} · action revision ${text(r.action.revision)} · ${dateTime(r.preparedAt)}</li>`).join('')}</ul>`:''}`);
}
function proposal(d, route) {
  const concerns = list(d, 'Concern').filter(concern => !['closed', 'dismissed'].includes(concern.status));
  const chosenConcern = selectedConcern(d, route);
  const findings = list(d, 'Finding').filter(finding => finding.approvedVersionId && (!chosenConcern || finding.concernId === chosenConcern.id));
  return `<details class="panel edit-panel" id="propose-action" ${route.query.compose === 'action' ? 'open' : ''}><summary>Propose action</summary><p class="small muted">Link the proposed terms to an open concern and separately approved finding. Authorization and issuance follow as distinct steps.</p>${actionAssistant(d,route)}${form('action-propose', null, `${route.query.actionAssistantDecision?`<input type="hidden" name="assistantDecisionId" value="${esc(route.query.actionAssistantDecision)}">`:''}<label>Concern<select name="concernId" required><option value="">Choose an open concern</option>${options(concerns.map(concern => [concern.id, concern.title]), chosenConcern?.id || '')}</select></label><label>Approved finding<select name="findingVersionId" required><option value="">Choose an approved finding</option>${options(findings.map(finding => [finding.approvedVersionId, find(d, 'FindingVersion', finding.approvedVersionId)?.title || 'Approved finding']), '')}</select></label>` + area('terms', 'Proposed action terms') + field('deadline', 'Proposed response and commitment deadline', '', 'date') + area('requiredItems', 'Required information — one item per line') + area('commitments', 'Required commitments — one per line') + submit('Propose action'), '', 'form-grid')}</details>`;
}
function transferPackage(d, record, index, href) {
  const version = find(d, 'HandbackVersion', record.versionId);
  if (!version) return empty('The transfer package is unavailable.');
  const assessmentVersion = find(d, 'AssessmentVersion', version.assessmentVersionId);
  const assessment = find(d, 'Assessment', assessmentVersion?.assessmentId);
  const manifest = version.openWorkManifest || [];
  const currentOpenIds = list(d, 'Action').filter(action => action.status !== 'closed').map(action => action.id).sort();
  const packageOpenIds = [...(version.openActionIds || [])].sort();
  const unchanged = JSON.stringify(currentOpenIds) === JSON.stringify(packageOpenIds) && manifest.every(item => find(d, 'Action', item.actionId)?.revision === item.revision);
  const awaiting = record.status === 'awaiting_acceptance';
  const receivingParty = owner(d, version.receivingPartyId);
  const assessmentLabel = assessment ? `${text(assessment.title || 'Supervisory assessment')} · ${periodLabel(assessmentVersion.period)} · Version ${list(d, 'AssessmentVersion').filter(item => item.assessmentId === assessmentVersion.assessmentId).findIndex(item => item.id === assessmentVersion.id) + 1}` : text(version.assessmentVersionId);
  const rows = manifest.map(item => {
    const action = find(d, 'Action', item.actionId);
    const sameRevision = action?.revision === item.revision;
    const title = sameRevision ? excerpt(action.terms) : 'Action ' + item.actionId;
    const actionLabel = action ? `<a href="${href('w6', { action: item.actionId, concern: action.concernId, assessment: '' })}">${text(title)}</a>` : text(title);
    const commitments = (item.commitmentIds || []).map(id => sameRevision ? action.commitments.find(commitment => commitment.id === id)?.label || id : id);
    return [actionLabel, `Revision ${text(item.revision)}${versionDetails({ action: item.actionId, contentHash: item.contentHash })}`, owner(d, item.newOwnerId), commitments.length ? `<ul>${commitments.map(value => `<li>${text(value)}</li>`).join('')}</ul>` : 'None', sameRevision ? 'Unchanged' : 'Changed since preparation'];
  });
  const acceptance = awaiting && record.receivingPartyId === d.actor.id && unchanged ? form('handback-accept', record, '<label class="check"><input type="checkbox" name="reviewedPackage" required>I reviewed the assessment version and open-work manifest above.</label>' + reason('Acceptance rationale') + submit('Accept package and open-work ownership')) : '';
  return `<details class="record-panel" data-handback-package="${esc(record.id)}"><summary>Transfer ${index + 1} · ${label(record.status)} · ${receivingParty}</summary><dl class="metadata"><dt>Assessment version</dt><dd>${assessmentLabel}</dd><dt>Receiving owner</dt><dd>${receivingParty}</dd><dt>Records custodian</dt><dd>${text(version.recordsCustodian)}</dd><dt>Prepared</dt><dd>${dateTime(version.createdAt)} · ${owner(d, version.createdBy)}</dd><dt>Transfer rationale</dt><dd>${text(version.reason)}</dd></dl><h3>Exact open-work manifest</h3><p class="small muted">This preserved package names each action revision, receiving owner and unverified commitment. Acceptance applies to this package only.</p><div class="handback-manifest">${table(['Open action', 'Work snapshot', 'Receiving owner', 'Unverified commitments', 'Current condition'], rows, { empty: 'No open actions are included in this transfer package.' })}</div><div class="handback-version-details">${versionDetails({ package: record.id, packageVersion: version.id, packageContentHash: version.contentHash, assessmentVersion: version.assessmentVersionId, assessmentContentHash: version.assessmentContentHash })}</div>${awaiting && !unchanged ? '<p class="notice">Open work changed after this package was prepared. Prepare a new package before accepting ownership.</p>' : ''}${acceptance}</details>`;
}
function handback(d, route, href) {
  const versions = list(d, 'AssessmentVersion');
  const assessment = selectedAssessment(d, route);
  const openActions = list(d, 'Action').filter(action => action.status !== 'closed');
  const recipients = (d.portfolio?.owners || []).filter(identity => identity.id !== d.actor.id).map(identity => [identity.id, identity.name.replace(/ \(demo\)$/, '')]);
  const proposal = d.actor.role === 'officer' && recipients.length ? `<details class="edit-panel"><summary>Prepare transfer package</summary><p>All ${openActions.length} open actions for this institution will be included with their exact versions.</p>${table(['Open action', 'Owner', 'State'], openActions.map(action => [text(excerpt(action.terms)), owner(d, action.ownerId || action.proposedBy), status(action.status)]))}${form('handback-propose', null, `<label>Assessment version<select name="assessmentVersionId" required><option value="">Choose an assessment version</option>${options(versions.map(version => [version.id, `${find(d, 'Assessment', version.assessmentId)?.title || 'Assessment'} · ${periodLabel(version.period)} · Version ${versions.filter(item => item.assessmentId === version.assessmentId).findIndex(item => item.id === version.id) + 1} · ${version.id === assessment?.approvedVersionId ? 'Last approved' : 'Submitted'} · ${date(version.submittedAt)}`]), '')}</select></label><label>Receiving party<select name="receivingPartyId" required><option value="">Choose an authorized recipient</option>${options(recipients, '')}</select></label>` + field('recordsCustodian', 'Records custodian') + '<label class="check"><input type="checkbox" name="reviewedManifest" required>I reviewed the listed open work and receiving ownership.</label>' + reason('Transfer rationale') + submit('Prepare handback package'))}</details>` : d.actor.role === 'officer' ? '<p>No other authorized recipient is configured for this institution.</p>' : '';
  return `<details class="panel conditional-transfer"><summary>Ownership transfer · when needed</summary><p class="small muted">Prepare a package for examination completion or an explicit transfer. Ordinary offsite follow-up does not require handback. Records custody remains separate.</p>${list(d, 'Handback').map((record, index) => transferPackage(d, record, index, href)).join('')}${proposal}</details>`;
}

export function render(d, route, href) {
  const source=sourceActionView(d,route,href);if(source!==null)return actionTabs(route,href)+source;
  const actions = list(d, 'Action');
  const selected = find(d, 'Action', route.query.action);
  const primary = d.actor.role === 'officer' ? '<button type="button" class="btn primary" data-open-proposal>Propose action</button>' : '';
  return actionTabs(route,href)+head(d, 'Actions & follow-up', 'Open work for this institution across originating periods.', primary) + `<p class="queue-scope">${asOf(d)}</p>` +
    (!selected ? section('Actions register', `<div class="table-toolbar"><label>Find an action<input type="search" data-action-search data-ui-only="true" value="${esc(route.query.actionSearch || '')}" placeholder="Terms or concern"></label><label>State<select data-action-state data-ui-only="true">${options([['open', 'Open actions'], ['closed', 'Closed actions'], ['all', 'All actions']], route.query.actionStatus || 'open')}</select></label><span class="small muted" data-action-count></span></div>${actions.length ? `<div class="table-scroll" tabindex="0" role="region" aria-label="Actions register, scrollable table"><table class="actions-register" data-sortable><thead><tr>${['Action', 'Owner', 'State / issuance', 'Due date', 'Response coverage', 'Verification'].map(title => `<th scope="col" data-sort>${title}</th>`).join('')}</tr></thead><tbody>${actions.map(action => { const c = coverage(action); return `<tr data-action-row data-action-status="${esc(action.status)}" data-action-search="${esc((action.terms + ' ' + (find(d, 'Concern', action.concernId)?.title || '')).toLocaleLowerCase())}"><th scope="row"><a href="${href('w6', { action: action.id, concern: action.concernId, assessment: '', compose: '' })}">${text(excerpt(action.terms))}</a></th><td>${owner(d, action.ownerId || action.proposedBy)}</td><td>${status(action.status)}<span class="small muted">${action.issuance ? label(action.issuance.mode) : 'Not issued'}</span></td><td>${due(d, action)}</td><td>${c.received}/${c.required} received<br>${c.accepted}/${c.required} accepted</td><td>${progress(action)}</td></tr>`; }).join('')}</tbody></table></div>` : empty('No supervisory actions have been proposed.')}<p class="small muted" data-action-empty hidden>No actions match these filters.</p>`) : '') +
    (selected ? actionDetail(d, selected, href) : route.query.action ? section('Action unavailable', empty('This action is unavailable in the selected institution.')) : '') +
    (d.actor.role === 'officer' ? proposal(d, route) : '') + handback(d, route, href);
}

export function bind(root, api) {
  bindActionSources(root,api);
  const d = api.state.data;
  const search = root.querySelector('[data-action-search]');
  const state = root.querySelector('[data-action-state]');
  const filter = () => {
    const query = search.value.trim().toLocaleLowerCase(); let visible = 0;
    root.querySelectorAll('[data-action-row]').forEach(row => { const stateMatch = state.value === 'all' || (state.value === 'closed' ? row.dataset.actionStatus === 'closed' : row.dataset.actionStatus !== 'closed'); row.hidden = !stateMatch || !row.dataset.actionSearch.includes(query); visible += Number(!row.hidden); });
    root.querySelector('[data-action-count]').textContent = `${visible} of ${list(d, 'Action').length} actions`;
    root.querySelector('[data-action-empty]').hidden = visible > 0 || !list(d, 'Action').length;
    Object.assign(api.state.route.query, { actionSearch: search.value, actionStatus: state.value });
    history.replaceState(null, '', api.href('w6', { actionSearch: search.value, actionStatus: state.value }));
  };
  if (search) { search.oninput = filter; state.onchange = filter; filter(); }
  root.querySelector('[data-open-proposal]')?.addEventListener('click', () => { const panel = root.querySelector('#propose-action'); panel.open = true; panel.scrollIntoView({ block: 'start' }); panel.querySelector('select').focus(); });
  root.querySelectorAll('[data-response-item]').forEach(item => {
    const included = item.querySelector('input[name=receivedItems]');
    const toggle = () => { item.querySelectorAll('[data-response-content] input,[data-response-content] textarea').forEach(control => { control.disabled = !included.checked; }); item.querySelector('textarea').required = included.checked; item.querySelector('[data-response-content]').hidden = !included.checked; };
    included.addEventListener('change', toggle); toggle();
  });
  const proposalForm = root.querySelector('form[data-form="action-propose"]');
  if (proposalForm) {
    proposalForm.elements.concernId.onchange = () => {
      const selectedConcern = proposalForm.elements.concernId.value;
      proposalForm.elements.findingVersionId.innerHTML = '<option value="">Choose an approved finding</option>' + options(list(d, 'Finding').filter(finding => finding.concernId === selectedConcern && finding.approvedVersionId).map(finding => [finding.approvedVersionId, find(d, 'FindingVersion', finding.approvedVersionId)?.title || 'Approved finding']), '');
    };
  }
  root.querySelectorAll('form[data-form]').forEach(formElement => {
    formElement.querySelectorAll('select[name^="decision-"]').forEach(select => { select.addEventListener('change', () => { const itemId = select.name.slice('decision-'.length); const rationale = formElement.elements.namedItem('itemReason-' + itemId); if (rationale) rationale.required = Boolean(select.value); }); });
    formElement.save = async () => {
      if (!formElement.reportValidity()) return null;
      const f = new FormData(formElement), values = Object.fromEntries(f), type = formElement.dataset.form;
      const action = find(d, 'Action', formElement.dataset.id);
      const getAll = name => f.getAll(name);
      const error = formElement.querySelector('[data-action-error]');
      if (error) error.hidden = true;
      const validation = message => { if (error) { error.hidden = false; error.textContent = message; error.tabIndex = -1; error.focus(); } else api.announce(message, true); return null; };
      const call = (name, resource, payload, id = null) => api.command(name, resource, payload, formElement, id);
      if (type === 'communication-prepare') return call('communication.prepare',action,{termsHash:action.termsHash,assessmentVersionId:formElement.dataset.basis});
      if (type === 'action-propose') return call('action.propose', null, { concernId: values.concernId, findingVersionId: values.findingVersionId, terms: values.terms, ...(values.assistantDecisionId?{assistantDecisionId:values.assistantDecisionId}:{}), deadline: values.deadline, requiredItems: values.requiredItems.split('\n').filter(value => value.trim()).map((value, index) => ({ id: 'item-' + (index + 1), label: value.trim() })), commitments: values.commitments.split('\n').filter(value => value.trim()).map((value, index) => ({ id: 'commit-' + (index + 1), label: value.trim(), required: true, deadline: values.deadline })) }, formElement.dataset.createId ||= 'ACT-' + crypto.randomUUID());
      if (type === 'action-authorize') {
        if (!(await api.confirm({ title: 'Authorize this action?', message: action.terms, confirmLabel: 'Authorize action' }))) return null;
        return call('action.authorize', action, { reason: values.reason, termsHash: action.termsHash });
      }
      if (type === 'action-issue') return call('action.issue', action, { mode: values.mode, dispatchReference: values.dispatchReference, reason: values.reason });
      if (type === 'action-response') {
        const received = getAll('receivedItems');
        if (!received.length) return validation('Select at least one item actually received.');
        if (received.some(id => !getAll('evidence-' + id).length)) return validation('Choose relevant evidence for each received item.');
        return call('action.respond', action, { reason: values.reason, items: received.map(itemId => ({ itemId, content: values['content-' + itemId], evidenceVersionIds: getAll('evidence-' + itemId) })), commitmentClaims: getAll('commitmentClaims') });
      }
      if (type === 'action-assess-response') {
        const response = find(d, 'Response', formElement.dataset.response);
        const assessedItems = response.items.filter(item => ['accepted', 'not_adequate'].includes(values['decision-' + item.itemId]));
        if (!assessedItems.length) return validation('Choose at least one received item to assess.');
        if (assessedItems.some(item => !values['itemReason-' + item.itemId]?.trim())) return validation('Give a rationale for each item you assessed.');
        return call('action.assessResponse', action, { responseId: response.id, itemAssessments: assessedItems.map(item => ({ itemId: item.itemId, accepted: values['decision-' + item.itemId] === 'accepted', reason: values['itemReason-' + item.itemId] })), reason: values.reason });
      }
      if (type === 'action-verify') {
        if (!getAll('evidenceVersionIds').length) return validation('Choose the evidence supporting independent verification.');
        return call('action.verify', action, { commitmentId: formElement.dataset.commitment, evidenceVersionIds: getAll('evidenceVersionIds'), reason: values.reason });
      }
      if (type === 'action-extend') return call('action.extend', action, { commitmentId: formElement.dataset.commitment, deadline: values.deadline, reason: values.reason });
      if (type === 'action-close' || type === 'action-reopen') {
        const closing = type === 'action-close';
        if (!(await api.confirm({ title: closing ? 'Authorize closure?' : 'Reopen this action?', message: closing ? `Every required commitment is verified and every required item accepted. The concern’s next review becomes ${values.nextReviewDate ? date(values.nextReviewDate) : 'the date you set'} and the closure is added to the tickler. The concern itself stays open until the officer resolves it.` : 'Previous closure decisions remain in history. Required commitments return to verification. The reopening is added to the concern record and tickler.', confirmLabel: closing ? 'Authorize closure' : 'Reopen action' }))) return null;
        return call(closing ? 'action.close' : 'action.reopen', action, closing ? { reason: values.reason, nextReviewDate: values.nextReviewDate } : { reason: values.reason });
      }
      if (type === 'handback-propose') return call('handback.propose', null, { assessmentVersionId: values.assessmentVersionId, openActionIds: list(d, 'Action').filter(action => action.status !== 'closed').map(action => action.id), receivingPartyId: values.receivingPartyId, recordsCustodian: values.recordsCustodian, reason: values.reason }, formElement.dataset.createId ||= 'HANDBACK-' + crypto.randomUUID());
      if (type === 'handback-accept') {
        const packageRecord = find(d, 'Handback', formElement.dataset.id), version = find(d, 'HandbackVersion', packageRecord.versionId);
        if (!(await api.confirm({ title: 'Accept this ownership transfer?', message: 'Accept the exact assessment and open-action manifest shown in this package. Records custody stays separate.', confirmLabel: 'Accept ownership' }))) return null;
        return call('handback.accept', packageRecord, { versionId: version.id, contentHash: version.contentHash, reason: values.reason });
      }
      return null;
    };
    formElement.onsubmit = async event => {
      event.preventDefault();
      const result = await formElement.save();
      if (result && formElement.dataset.form === 'action-propose') { const value = result.result || result; location.hash = api.href('w6', { action: value.id, concern: value.concernId, assessment: '', compose: '' }); }
      return result;
    };
  });
  bindActionAssistant(root,api);
}
