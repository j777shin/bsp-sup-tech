/** Assessment selection, one-editor RAM workbench and exact-submission review. */
import { esc, text, label, status, date, dateTime, periodLabel, list, find, selectedAssessment, selectedConcern, head, section, table, field, area, options, submit, reason, empty, resourceForm, versionDetails, person } from '../components.js';
import { evidenceChoice, citations } from '../evidence.js';
import * as original from './ram-context.js';
import * as ramAssistant from './ram-assistant.js';
import * as ramApplication from './ram-application.js';
import * as calc from './ram-calculation.js';

const STATES=['carried_forward_pending','not_assessed','evidence_missing','carried_forward_reviewed','updated','not_applicable'];
const RISKS=['credit','market','operational','conduct','money_laundering'];
const RISK_RATINGS=['low','moderate','above_average','high'];
const SUPPORT_RATINGS=['strong','acceptable','needs_improvement','weak'];
function sectionRatings(s){
  const choices=s.type==='support'?SUPPORT_RATINGS:s.targetId==='composite'?['strong','adequate','needs_improvement','weak','critical']:[...new Set([...SUPPORT_RATINGS,...RISK_RATINGS,'adequate','critical'])];
  return s.rating&&!choices.includes(s.rating)?[...choices,[s.rating,`${String(s.rating).replaceAll("_"," ")} · saved rating requires review`]]:choices;
}
const completed=s=>['carried_forward_reviewed','updated','not_applicable'].includes(s.state);
const recordTitle=(a,d)=>a.title||(d&&find(d,'Concern',a.concernId)?.title)||'Supervisory assessment';
const formAttrs=(kind,a,extra='')=>`data-form="${kind}" data-id="${esc(a.id)}" data-resource-id="${esc(a.id)}" data-assessment-id="${esc(a.id)}" ${extra}`;
function versionName(d,id) {
  if(!id)return 'None';
  const versions=list(d,'AssessmentVersion').filter(v=>v.assessmentId===selectedAssessment(d)?.id);
  const i=versions.findIndex(v=>v.id===id);
  return i>=0?`Version ${i+1}`:'Assessment version';
}
function contextLinks(d,a,route,href) {
  return `<nav class="record-tabs" aria-label="Assessment views"><a href="${href('w2',{assessment:a.id,concern:a.concernId,review:'',view:''})}" ${route.screen==='w2'?'aria-current="page"':''}>Working paper</a><a href="${href('w5',{assessment:a.id,concern:a.concernId,review:d.selectedReviewId||''})}" ${route.screen==='w5'?'aria-current="page"':''}>Review & history</a><a href="${href('evidence',{assessment:a.id,concern:a.concernId})}">Evidence</a><a href="${href('concerns',{assessment:a.id,concern:a.concernId})}">Concern</a></nav>`;
}
function selection(d,route,href) {
  const candidates=d.selectionOptions?.assessments||list(d,'Assessment');
  return head(d,'Assessments & reviews','Select the assessment you want to work on.')+section('Assessments',table(['Assessment','Concern','Period','Open'],candidates.map(a=>[text(recordTitle(a,d)),text(find(d,'Concern',a.concernId)?.title||a.concernId),text(periodLabel(a.period)),`<a class="button-link" href="${href(route.screen==='drafting'?'drafting':'w2',{assessment:a.id,concern:a.concernId,review:'',section:''})}">Open assessment</a>`]),{empty:'No assessment is available for this institution and reporting period.'}))+`<p><a href="${href('w5',{assessment:'',concern:'',review:'',workType:'review'})}">Open the review queue</a></p>`;
}
function summary(d,a,draft,approved,submitted) {
  const sections=draft?.sections||submitted?.sections||approved?.sections||[], count=sections.filter(completed).length;
  return `<div class="assessment-summary"><div><span class="summary-label">Authoritative assessment</span><strong>${approved?(a.approvedAt?'Approved · '+date(a.approvedAt):'Approved · date not recorded'):'No approved assessment'}</strong><span>${approved?versionName(d,approved.id):'Approval pending'}</span></div><div><span class="summary-label">Current work</span><strong>${draft?'Draft':a.activeReviewId?'Awaiting review':submitted?'Review completed':'No draft'}</strong><span>${draft?`${count} of ${sections.length} sections complete`:submitted?'Submitted '+date(submitted.submittedAt):'Create a draft to continue'}</span></div><div><span class="summary-label">Save state</span><strong>${draft?.updatedAt?'Saved '+dateTime(draft.updatedAt):draft?'Saved draft':'Read only'}</strong><span>${draft?'Changes require Save section.':'Submitted and approved content is preserved.'}</span></div></div>`;
}
function continuity(d,a,version,href,{review=false,editable=false}={}) {
  const refs=[...new Set((version?.sections||[]).flatMap(s=>s.evidenceVersionIds||[]))];
  const changed=refs.filter(id=>{const v=find(d,'EvidenceVersion',id);return v&&find(d,'EvidenceDocument',v.documentId)?.currentVersionId!==id;});
  const incomplete=(version?.sections||[]).filter(s=>!completed(s)).length;
  return `<section class="assessment-continuity" aria-label="Evidence, assessment and next action"><article><span class="eyebrow">01 · Evidence</span><h3>${refs.length} cited ${refs.length===1?'version':'versions'}</h3><p>${changed.length?`${changed.length} earlier source ${changed.length===1?'version requires':'versions require'} review.`:'Inspect source passages and selected versions.'}</p><a href="${href('evidence',{assessment:a.id,concern:a.concernId})}">${changed.length?'Source changed · inspect evidence':'Open evidence library'}</a></article><article><span class="eyebrow">02 · Assessment</span><h3>${review?'Frozen submission':editable?'Working draft':'Preserved assessment'}</h3><p>${review?'Compare the exact submission with its declared approved baseline.':editable?`${incomplete} ${incomplete===1?'section needs':'sections need'} attention. Save each judgment deliberately.`:'The approved version keeps its original evidence lineage.'}</p><a href="${href('w2',{assessment:a.id,concern:a.concernId,view:review?'approved':a.approvedVersionId?'approved':'',section:''})}">Inspect approved baseline</a></article><article><span class="eyebrow">03 · Human decision</span><h3>${review?'Independent review':a.activeReviewId?'Awaiting review':editable?'Prepare for review':'Assessment history'}</h3><p>${review?'Return or approve only the displayed submitted version.':editable?'Resolve gaps, then submit the saved assessment for review.':'Assessment approval, action issuance and verified closure are separate decisions.'}</p><a href="${href('w5',{assessment:a.id,concern:a.concernId,review:a.activeReviewId||''})}">Open review & history</a></article></section>${changed.length?'<p class="notice notice-warning" role="status"><strong>Source changed</strong> · This assessment cites an earlier source version. Inspect the correction before deciding; historical judgments retain their original citations.</p>':''}`;
}
function matrix(d,version,a,route,href,editable) {
  const sections=version?.sections||[], ram=sections.filter(s=>s.type==='ram');
  const activities=[...new Map(ram.map(s=>[s.activityId,s.label.split(' / ')[0]])).entries()],areas=calc.riskAreas(d,RISKS),calculated=calc.calculation(d,version);
  const cells=activities.map(([id,title])=>`<tr><th scope="row">${text(title)}</th>${areas.map(([risk])=>{
    const s=ram.find(cell=>cell.activityId===id&&cell.riskType===risk);
    if(!s)return '<td class="matrix-empty">Not in scope</td>';
    return `<td><a class="matrix-cell ${s.id===route.query.section?'is-selected':''}" href="${href('w2',{assessment:a.id,concern:a.concernId,section:s.id,view:route.query.view||'',assistantRun:'',assistantProposal:''})}" data-section-link="${esc(s.id)}"><strong>${s.state==='not_applicable'?'Not applicable':calc.rating(d,'netRisk',s.netRisk)}</strong><span>${label(s.state)}</span>${calc.matrixCell(d,version,s)}</a></td>`;
  }).join('')}${calculated?calc.activityNet(d,version,id):''}</tr>`).join('');
  return section('Risk assessment matrix',`<p class="matrix-guidance">${editable?'Select a risk area to review its ratings, rationale and evidence.':'Select a risk area to inspect its preserved judgment and evidence.'}</p><div class="table-scroll"><table class="assessment-matrix${calculated?' has-calculation':''}"><caption class="visually-hidden">Significant activities by risk area</caption><thead><tr><th scope="col">Significant activity</th>${areas.map(([r,title])=>`<th scope="col">${title?text(title):label(r)}</th>`).join('')}${calculated?'<th scope="col">Activity net risk <span class="cell-detail">Calculated</span></th>':''}</tr></thead><tbody>${cells}</tbody>${calc.overallRow(d,version,areas)}</table></div><div class="matrix-legend"><span>Section progress:</span><span>Not assessed</span><span>Evidence missing</span><span>Carried forward · review needed</span><span>Carried forward · reviewed</span><span>Updated</span><span>Not applicable</span></div>`)+section('Institutional support',table(['Component','Rating','Section progress','Review'],sections.filter(s=>s.type==='support').map(s=>[text(s.label.split(' / ').at(-1)),calc.rating(d,'support',s.rating),status(s.state),`<a href="${href('w2',{assessment:a.id,concern:a.concernId,section:s.id,view:route.query.view||'',assistantRun:'',assistantProposal:''})}" data-section-link="${esc(s.id)}">${editable?'Review section':'Inspect section'}</a>`])))+section('Supervisory overlays',table(['Overlay','Proposed judgment','Section progress','Review'],sections.filter(s=>s.type==='overlay').map(s=>[text(s.label),label(s.rating),status(s.state),`<a href="${href('w2',{assessment:a.id,concern:a.concernId,section:s.id,view:route.query.view||'',assistantRun:'',assistantProposal:''})}" data-section-link="${esc(s.id)}">${editable?'Review overlay':'Inspect overlay'}</a>`]),{empty:'No supervisory overlay is recorded for this assessment.'}));
}
function locatorFields(d,refs,existing=[]) {
  return refs.map(ref=>{
    const v=find(d,'EvidenceVersion',ref),citation=existing.find(c=>c.versionId===ref),l=citation?.locator||v?.locator||{};
    return `<fieldset class="citation-editor" data-citation-version="${esc(ref)}"><legend>${text(v?.title||ref)} · Version ${text(v?.version)}</legend><div class="form-grid">${field('citationSection:'+ref,'Cited section',l.section||'Selected passage')}${field('citationStart:'+ref,'First cited line',l.startLine||1,'number')}${field('citationEnd:'+ref,'Last cited line',l.endLine||Math.max(1,v?.content?.split('\n').length||1),'number')}</div></fieldset>`;
  }).join('');
}
function sectionContent(d,s) {
  if(!s)return empty('Select a section from the matrix or institutional support.');
  return `<div class="section-state">${status(s.state)}</div><dl class="judgment-fields">${s.type==='ram'?`<dt>Inherent risk</dt><dd>${calc.rating(d,'inherentRisk',s.inherentRisk)}</dd><dt>Risk management</dt><dd>${calc.rating(d,'qrm',s.riskManagement)}</dd><dt>Net risk</dt><dd>${calc.rating(d,'netRisk',s.netRisk)}</dd>${s.judgmentReason?`<dt>Judgment reason</dt><dd class="preserve-lines">${text(s.judgmentReason)}</dd>`:''}`:`<dt>Rating</dt><dd>${s.type==='support'?calc.rating(d,'support',s.rating):label(s.rating)}</dd>`}<dt>Rationale</dt><dd class="preserve-lines">${text(s.rationale)}</dd>${s.overlayReason?`<dt>Approved overlay rationale</dt><dd class="preserve-lines">${text(s.overlayReason)}</dd>`:''}</dl><h3>Selected evidence</h3>${citations(d,s.evidenceCitations?.length?s.evidenceCitations:s.evidenceVersionIds)}`;
}
function editor(d,a,draft,s,editable) {
  if(!s)return section('Section review',empty('Select a matrix cell or support section to review its current judgment.'));
  if(!editable)return section(text(s.label),sectionContent(d,s));
  const candidate=d.carryForwardPreview?.manualEligible?.some(item=>item.sectionId===s.id),allowCarried=candidate||s.state==='carried_forward_reviewed';
  return section(text(s.label),`${s.overlayReason?`<p class="notice"><strong>Independently approved overlay</strong> · ${text(s.overlayReason)}. The original section rationale is retained below.</p>`:''}<form ${formAttrs('assessment-section',a,`data-section-id="${esc(s.id)}" data-draft-id="${esc(draft.id)}"`)} class="assessment-editor"><div class="editor-save-state" aria-live="polite" data-save-feedback>Saved section · ${label(s.state)}</div><label>Section progress<select name="state">${options(STATES.filter(state=>(state!=='carried_forward_pending'||s.state==='carried_forward_pending')&&(state!=='carried_forward_reviewed'||allowCarried)),s.state)}</select></label>${candidate?'<p class="field-help">This unchanged section can be carried from the approved assessment. Select Updated if your judgment, rationale or evidence changes.</p>':''}<div class="form-grid">${s.type==='ram'?`<label>Inherent risk<select name="inherentRisk">${options(calc.choices(d,'inherentRisk',RISK_RATINGS),s.inherentRisk)}</select></label><label>Risk management<select name="riskManagement">${options(calc.choices(d,'qrm',SUPPORT_RATINGS),s.riskManagement)}</select></label><label>Net risk<select name="netRisk">${options(calc.choices(d,'netRisk',RISK_RATINGS),s.netRisk)}</select></label>`:`<label>Rating<select name="rating">${options(s.type==='support'?calc.choices(d,'support',sectionRatings(s).filter(x=>!Array.isArray(x))).concat(sectionRatings(s).filter(Array.isArray)):sectionRatings(s),s.rating)}</select></label>`}</div>${calc.judgmentField(d,s)}${area('rationale','Current rationale',s.rationale,false)}${evidenceChoice(d,'evidenceVersionIds',s.evidenceVersionIds||[])}<details class="citation-locations"><summary>Cited passages</summary><div data-citation-fields>${locatorFields(d,s.evidenceVersionIds||[],s.evidenceCitations||[])}</div></details><div class="form-actions">${submit('Save section')}</div></form>`);
}
function carryPreview(d,a) {
  const preview=d.carryForwardPreview;
  if(!preview)return '';
  return `<details class="carry-forward-panel"><summary>Review unchanged carried sections <span class="muted">${preview.eligible.length} eligible</span></summary><p>Only the selected unchanged sections below will become reviewed. Their existing rationale and evidence stay intact. Missing evidence and changed judgments require individual review.</p>${preview.eligible.length?`<form ${formAttrs('assessment-carried',a)}><fieldset><legend>Sections from the approved assessment</legend>${preview.eligible.map(s=>`<label class="check"><input type="checkbox" name="sectionIds" value="${esc(s.sectionId)}">${text(s.label)}</label>`).join('')}</fieldset><div class="form-actions"><button type="button" data-select-eligible>Select eligible sections</button>${submit('Review selected sections')}</div></form>`:empty('No unchanged sections are eligible for review together.')}<details><summary>Sections left unchanged by this action</summary>${table(['Section','Reason'],preview.unresolved.map(s=>[text(s.label),text(s.reason)]))}</details></details>`;
}
function returnedFeedback(d,a,draft,href) {
  if(!draft)return '';
  const returned=list(d,'Review').find(r=>r.assessmentId===a.id&&r.status==='returned'&&r.versionId===draft.baselineVersionId);
  if(!returned)return '';
  return `<section class="panel returned-feedback" aria-label="Reviewer feedback"><span class="eyebrow">Returned for revision</span><h2>Reviewer feedback</h2><p class="preserve-lines">${text(returned.reason||'Review the returned submission before revising.')}</p><p class="small muted">${person(d,returned.decidedBy)} · ${dateTime(returned.decidedAt)} · Applies to the exact returned submission.</p><a href="${href('w5',{assessment:a.id,concern:a.concernId,review:returned.id})}">Inspect the returned review</a></section>`;
}
function workbench(d,route,href) {
  const a=selectedAssessment(d,route);if(!a)return selection(d,route,href);
  const draft=find(d,'AssessmentDraft',a.currentDraftId),approved=find(d,'AssessmentVersion',a.approvedVersionId),submitted=find(d,'AssessmentVersion',a.lastSubmittedVersionId),review=find(d,'Review',a.activeReviewId),officer=d.actor.role==='officer';
  const version=route.query.view==='ram'?find(d,'AssessmentVersion',d.ramApplication?.appliedVersionId):route.query.view==='approved'?approved:draft||submitted||approved;
  const editable=Boolean(draft&&officer&&version===draft),chosen=(version?.sections||[]).find(s=>s.id===route.query.section);
  const unresolved=(draft?.sections||[]).filter(s=>!completed(s)),notAssessed=(draft?.sections||[]).filter(s=>['not_assessed','carried_forward_pending'].includes(s.state)).length;
  const primary=editable?`<form ${formAttrs('assessment-submit',a)} class="heading-action"><button type="submit" class="primary" ${notAssessed?'disabled':''}>Submit for review</button></form>`:review?`<a class="btn primary" href="${href('w5',{assessment:a.id,concern:a.concernId,review:review.id})}">Open review</a>`:!draft&&officer?`<form ${formAttrs('assessment-start',a)} class="heading-action">${submit('Start draft')}</form>`:'';
  return `<nav class="breadcrumbs" aria-label="Breadcrumb"><a href="${href('home',{assessment:'',concern:'',review:''})}">My work</a><span>/</span><a href="${href('w1',{assessment:'',concern:'',view:'detail'})}">${text(d.institution.name)}</a><span>/</span><span>Assessment</span></nav>`+head(d,recordTitle(a,d),`${d.institution.name} · ${periodLabel(a.period)}`,primary)+caseBrief(d,route)+contextLinks(d,a,route,href)+summary(d,a,draft,approved,submitted)+ramApplication.render(d,a,href,versionName)+continuity(d,a,version,href,{editable})+calc.summary(d,version)+original.ramContext(d,a,version)+
    `<div class="workbench-toolbar"><span>${unresolved.length?`${unresolved.length} sections need attention`:'All sections complete'}</span><a href="${href('w2',{assessment:a.id,concern:a.concernId,view:route.query.view==='approved'?'':'approved',section:chosen?.id||''})}">${route.query.view==='approved'?'View current work':'View approved assessment'}</a>${editable?`<a class="secondary-action" href="${href('w2',{assessment:a.id,concern:a.concernId,section:chosen?.id||'',assistant:'1',assistantRun:'',assistantProposal:''})}">Propose update from evidence</a><a class="secondary-action" href="${href('drafting',{assessment:a.id,concern:a.concernId,section:chosen?.id||''})}">Drafting assistance <span class="small">· Simulated</span></a>`:''}</div>`+
    (route.query.view==='ram'?'<p class="notice" data-applied-ram-view>Applied RAM · exact version preserved separately from the latest assessment approval.</p>':route.query.view==='approved'?'<p class="notice">Approved assessment · changes are made in the separate working draft.</p>':returnedFeedback(d,a,draft,href))+
    `<div class="assessment-workbench"><div class="assessment-paper">${matrix(d,version,a,route,href,editable)}${editable?carryPreview(d,a):''}</div><aside class="assessment-section-panel" aria-label="Selected assessment section">${chosen?calc.cellHeader(d,a,version,chosen):''}${chosen?.type==='ram'?calc.cellCalculation(d,version,chosen):''}${editor(d,a,draft,chosen,editable)}${chosen?calc.cellHistory(d,a,chosen,versionName):''}${original.sectionContext(d,chosen,href)}</aside></div>`+
    (review&&officer?`<details class="panel"><summary>Withdraw submission</summary><form ${formAttrs('assessment-withdraw',a)}>${reason('Reason for withdrawal')}${submit('Withdraw for revision')}</form></details>`:'')+
    ramAssistant.render(d,a,draft,chosen,route,href,editable)+original.overlayPanel(d,a,draft,chosen,editable)+versionDetails({assessment:a.id,approvedVersion:a.approvedVersionId,appliedRAMVersion:d.ramApplication?.appliedVersionId,draft:a.currentDraftId,submittedVersion:a.lastSubmittedVersionId,review:a.activeReviewId,fingerprint:version?.contentHash})+
    `<details class="panel"><summary>How assessment review works</summary><p>Review RAM, institutional support and overlays. Carry-forward confirms an unchanged approved judgment. A changed rationale, rating or evidence needs an updated section. Submission preserves the exact working paper and cited evidence for a separate reviewer.</p></details>`;
}
function reviewQueue(d,route,href) {
  const rows=d.portfolio?.queues?.reviews||[];
  return head(d,'Awaiting review','Open reviews across permitted institutions and originating periods.')+`<p class="scope-label">${d.actor.role==='reviewer'?'Reviews available to your team':'Reviews in your permitted portfolio'} · ${rows.length} awaiting review</p>`+section('Review queue',table(['Assessment','Institution','Period','Availability','Due','Open'],rows.map(r=>[text(r.title),text(r.institutionName),text(periodLabel(r.period)),r.assignment==='pool'?'Team review pool':'Assigned to '+text(r.ownerName),date(r.dueDate),`<a href="${href('w5',{institution:r.institutionId,period:r.period,assessment:r.assessmentId,concern:r.concernId,review:r.reviewId||r.resourceId,section:''})}">Review submission</a>`]),{empty:'No reviews are awaiting a decision in this queue.'}));
}
function comparable(s) {
  if(!s)return null;
  return Object.fromEntries(Object.entries(s).filter(([key])=>!['reviewedBy','reviewedAt','carryOrigin','baselineSectionId','adoptionProvenance'].includes(key)));
}
function judgmentSummary(s) {
  if(!s)return 'No baseline section';
  return `${s.type==='ram'?label(s.netRisk):label(s.rating)}${s.judgmentReason?' · judgment recorded':''}<span class="cell-detail">${label(s.state)}</span>`;
}
function findingPanel(d,a) {
  const findings=list(d,'Finding').filter(f=>f.concernId===a.concernId);
  return section('Finding wording',findings.map(f=>{
    const current=find(d,'FindingVersion',f.currentVersionId),approved=f.approvedVersionId===f.currentVersionId;
    return `<article class="finding-summary"><h3>${text(current?.title)}</h3><p class="preserve-lines">${text(current?.wording)}</p><p>${status(approved?'approved':'pending')} ${approved?'Approved wording':'Revised wording requires its own approval'}</p>${citations(d,current?.evidenceVersionIds||[])}${d.actor.role==='reviewer'&&!approved?`<form data-form="finding-approve" data-id="${esc(f.id)}" data-resource-id="${esc(f.id)}" data-assessment-id="${esc(a.id)}">${reason('Reason for approving this wording')}${submit('Approve finding wording')}</form>`:''}${d.actor.role==='officer'?`<details><summary>Revise finding</summary><form data-form="finding-save" data-id="${esc(f.id)}" data-resource-id="${esc(f.id)}" data-assessment-id="${esc(a.id)}">${field('title','Finding title',current?.title)}${area('wording','Finding wording',current?.wording)}${evidenceChoice(d,'evidenceVersionIds',current?.evidenceVersionIds||[])}${submit('Save revised finding')}</form></details>`:''}${versionDetails({currentVersion:f.currentVersionId,approvedVersion:f.approvedVersionId})}</article>`;
  }).join('')||empty('No finding is linked to this concern.'));
}
function reviewDetail(d,route,href) {
  const a=selectedAssessment(d,route);if(!a)return selection(d,route,href);
  const r=find(d,'Review',route.query.review||d.selectedReviewId),submitted=find(d,'AssessmentVersion',r?.versionId),baseline=find(d,'AssessmentVersion',r?.baselineVersionId);
  if(!r||!submitted)return head(d,'Assessment review',recordTitle(a,d))+contextLinks(d,a,route,href)+ramApplication.render(d,a,href,versionName)+empty('This assessment has no selected submitted review.')+findingPanel(d,a);
  const rows=submitted.sections.map(s=>({section:s,before:baseline?.sections.find(b=>b.id===s.id),changed:JSON.stringify(comparable(s))!==JSON.stringify(comparable(baseline?.sections.find(b=>b.id===s.id)))}));
  const changed=rows.filter(row=>row.changed),filter=route.query.compare||'changed',visible=filter==='all'?rows:rows.filter(row=>filter==='unchanged'?!row.changed:row.changed);
  const chosen=rows.find(row=>row.section.id===route.query.reviewSection)||visible.find(()=>true);
  const decide=d.actor.role==='reviewer'&&r.status==='open'&&a.activeReviewId===r.id;
  return `<nav class="breadcrumbs" aria-label="Breadcrumb"><a href="${href('w5',{assessment:'',concern:'',review:'',reviewSection:''})}">Awaiting review</a><span>/</span><span>${text(d.institution.name)}</span></nav>`+head(d,'Review assessment',`${recordTitle(a,d)} · ${periodLabel(a.period)} · Submitted ${date(submitted.submittedAt)}`)+contextLinks(d,a,route,href)+continuity(d,a,submitted,href,{review:true})+calc.summary(d,submitted)+
    `<div class="review-summary">${status(r.status)}<span>${changed.length} changed · ${rows.length-changed.length} unchanged sections</span><span>Declared baseline · ${baseline?versionName(d,baseline.id):'No baseline'}</span></div>`+
    `<nav class="filter-tabs" aria-label="Comparison filter">${[['changed','Changed'],['unchanged','Unchanged'],['all','All sections']].map(([value,title])=>`<a href="${href('w5',{assessment:a.id,concern:a.concernId,review:r.id,compare:value})}" ${filter===value?'aria-current="page"':''}>${title}</a>`).join('')}</nav>`+
    (chosen?`<section class="panel"><h2>${text(chosen.section.label)}</h2><div class="review-comparison"><article><h3>Declared baseline</h3>${sectionContent(d,chosen.before)}</article><article><h3>Submitted assessment</h3>${sectionContent(d,chosen.section)}</article></div></section>`:'')+
    section('Sections',table(['Section','Baseline','Submitted','Comparison'],visible.map(row=>[`<a href="${href('w5',{assessment:a.id,concern:a.concernId,review:r.id,compare:filter,reviewSection:row.section.id})}">${text(row.section.label)}</a>`,judgmentSummary(row.before),judgmentSummary(row.section),row.changed?'Changed':'Unchanged']),{empty:filter==='changed'?'No section content changed from the declared baseline. Open Unchanged to review carried judgments.':'No sections match this comparison.'}))+
    (decide?section('Review decision',`<form ${formAttrs('assessment-review',a,`data-review-id="${esc(r.id)}" data-version-id="${esc(r.versionId)}" data-save-requires-decision="true"`)}>${reason('Decision rationale')}<div class="form-actions"><button type="submit" name="decision" value="returned">Return for revision</button><button type="submit" name="decision" value="approved" class="primary">Approve assessment</button></div><p class="field-help">Your decision applies to the displayed submission. A confirmation identifies the assessment and submitted version.</p></form>`):'')+
    ramApplication.render(d,a,href,versionName)+findingPanel(d,a)+section('Review history',table(['Submitted','Decision','Reviewer','Rationale'],list(d,'Review').filter(item=>item.assessmentId===a.id).map(item=>[date(item.submittedAt),status(item.status),person(d,item.decidedBy),text(item.reason)])))+
    versionDetails({assessment:a.id,submittedVersion:r.versionId,baselineVersion:r.baselineVersionId,review:r.id,fingerprint:submitted.contentHash});
}
function drafting(d,route,href) {
  const a=selectedAssessment(d,route);if(!a)return selection(d,route,href);
  const draft=find(d,'AssessmentDraft',a.currentDraftId),currentSection=draft?.sections.find(s=>s.id===route.query.section),manifests=list(d,'GenerationManifest').filter(m=>m.assessmentId===a.id),manifestIds=new Set(manifests.map(m=>m.id)),runs=list(d,'GenerationRun').filter(r=>manifestIds.has(r.manifestId));
  return `<nav class="breadcrumbs" aria-label="Breadcrumb"><a href="${href('w2',{assessment:a.id,concern:a.concernId,section:route.query.section||''})}">Return to assessment</a><span>/</span><span>Drafting assistance</span></nav>`+head(d,'Drafting assistance','Preview suggested wording, check its sources, then choose whether to insert it.')+`<p>${status('Simulated','capability')} Deterministic assistance · no live model connection</p>`+
    (draft&&d.actor.role==='officer'?section('Prepare a suggestion',`<form ${formAttrs('drafting-run',a)}><p>Choose the evidence to include. The assessment and concern are captured with these sources.</p>${evidenceChoice(d)}<details><summary>Include reported observations</summary><fieldset><legend>Observations for ${text(periodLabel(a.period))}</legend>${list(d,'Observation').filter(o=>o.period===a.period).map(o=>`<label class="check"><input type="checkbox" name="observationIds" value="${esc(o.id)}">${text(o.indicatorCode)} · ${o.unit==='%'?(Number(o.value)*100).toFixed(1)+'%':text(o.value)} · ${text(periodLabel(o.period))}</label>`).join('')}</fieldset></details>${submit('Prepare draft suggestion')}</form>`):empty('Drafting assistance is available to the officer while an assessment draft is editable.'))+
    runs.slice().reverse().map(run=>{const manifest=manifests.find(m=>m.id===run.manifestId),output=run.output;return section('Draft suggestion',`<div class="drafting-run-heading">${status(run.status)}<span>Requested ${dateTime(run.createdAt)}</span></div>${output?`<div class="drafting-preview preserve-lines">${text(output.text)}</div>${citations(d,output.citationVersionIds||[])}${output.missingEvidence?.length?`<p class="notice">${text(output.missingEvidence.join(' '))}</p>`:''}${output.unsupportedClaims?.length?'<p class="notice">Some numeric claims are unsupported. This suggestion cannot be inserted.</p>':''}`:`<p>${text(run.error||'The suggestion is being prepared.')}</p>`}<details><summary>Sources and provenance</summary><dl class="metadata"><dt>Assessment</dt><dd>${text(recordTitle(a,d))} · ${text(periodLabel(a.period))}</dd><dt>Evidence</dt><dd>${manifest?.evidence?.length||0} selected versions</dd><dt>Observations</dt><dd>${manifest?.observations?.length||0} supplied values</dd><dt>Baseline</dt><dd>${versionName(d,manifest?.baselineVersionId)}</dd><dt>Adapter</dt><dd>Simulated deterministic adapter</dd></dl>${versionDetails({run:run.id,manifest:run.manifestId,draft:manifest?.draftId,provider:run.provider})}</details>${run.status==='succeeded'&&draft&&d.actor.role==='officer'?`<form ${formAttrs('drafting-adopt',a,`data-run-id="${esc(run.id)}"`)}><label>Insert into section<select name="sectionId" required>${options([['','Choose a section'],...draft.sections.map(s=>[s.id,s.label])],currentSection?.id||'')}</select></label><button type="submit" class="primary" ${output?.unsupportedClaims?.length?'disabled':''}>Insert into assessment draft</button></form>`:''}${['queued','running'].includes(run.status)&&d.actor.role==='officer'?`<form data-form="drafting-cancel" data-id="${esc(run.id)}" data-resource-id="${esc(run.id)}" data-assessment-id="${esc(a.id)}"><button type="submit">Cancel suggestion</button></form>`:''}`);}).join('')+`<button type="button" data-refresh-drafting>Refresh suggestion status</button>`;
}
function caseBrief(d,route){const a=selectedAssessment(d,route);return a?`<p class="case-download"><a class="btn" href="/api/export?${new URLSearchParams({institution:a.institutionId,period:a.period,assessment:a.id,view:route.query.view||'',format:'brief'})}" download>Download case brief</a><span class="field-help">Saved assessment, approved comparison, sources, action wording and open issues · HTML for reading or printing</span></p>`:'';}
export function render(d,route,href) {
  if(route.screen==='drafting')return drafting(d,route,href);
  if(route.screen==='w5')return route.query.assessment||route.query.review?reviewDetail(d,route,href):reviewQueue(d,route,href);
  return workbench(d,route,href);
}
function readCitations(form,refs,d,existing=[]) {
  const values=new FormData(form);
  return refs.map(versionId=>({versionId,locator:{section:values.get('citationSection:'+versionId)||existing.find(c=>c.versionId===versionId)?.locator?.section||find(d,'EvidenceVersion',versionId)?.locator?.section||'Selected passage',startLine:Number(values.get('citationStart:'+versionId)||existing.find(c=>c.versionId===versionId)?.locator?.startLine||find(d,'EvidenceVersion',versionId)?.locator?.startLine||1),endLine:Number(values.get('citationEnd:'+versionId)||existing.find(c=>c.versionId===versionId)?.locator?.endLine||find(d,'EvidenceVersion',versionId)?.locator?.endLine||1)}}));
}
export function bind(root,api) {
  const {state,command,announce}=api,d=state.data,a=selectedAssessment(d,state.route);
  original.bind(root,api);ramAssistant.bind(root,api);ramApplication.bind(root,api);calc.bind(root,api);
  root.querySelector('[data-refresh-drafting]')?.addEventListener('click',()=>api.refreshPage());
  root.querySelectorAll('[data-select-eligible]').forEach(button=>button.onclick=()=>{button.form.querySelectorAll('[name=sectionIds]').forEach(input=>{input.checked=true;input.dispatchEvent(new Event('change',{bubbles:true}));});});
  root.querySelectorAll('form[data-form]').forEach(form=>{
    const kind=form.dataset.form;
    if(!['assessment-section','assessment-carried','assessment-submit','assessment-start','assessment-withdraw','assessment-review','finding-save','finding-approve','drafting-run','drafting-adopt','drafting-cancel'].includes(kind))return;
    const target=form.dataset.resourceId;
    const assessment=target===a?.id?a:null;
    if(kind==='assessment-section')form.addEventListener('change',event=>{
      if(event.target.name!=='evidenceVersionIds')return;
      const draft=find(d,'AssessmentDraft',assessment.currentDraftId),s=draft.sections.find(item=>item.id===form.dataset.sectionId),refs=[...form.querySelectorAll('[name=evidenceVersionIds]:checked')].map(input=>input.value),previous=readCitations(form,refs,d,s.evidenceCitations||[]);
      form.querySelector('[data-citation-fields]').innerHTML=locatorFields(d,refs,previous);
    });
    resourceForm(form,assessment||find(d,kind==='drafting-cancel'?'GenerationRun':'Finding',target),async submitter=>{
      if(!form.reportValidity())return null;
      const f=new FormData(form),values=Object.fromEntries(f),selectedIds=f.getAll('evidenceVersionIds');
      try {
        if(kind==='assessment-section') {
          const draft=find(d,'AssessmentDraft',assessment.currentDraftId),sectionId=form.dataset.sectionId,section=draft.sections.find(s=>s.id===sectionId);
          const patch=Object.fromEntries(Object.entries(values).filter(([key])=>['state','rationale','inherentRisk','riskManagement','netRisk','judgmentReason','rating'].includes(key)));
          if(patch.state==='carried_forward_reviewed'&&(['rationale','inherentRisk','riskManagement','netRisk','rating'].some(key=>key in patch&&patch[key]!==section[key])||(patch.judgmentReason||'')!==(section.judgmentReason||''))){announce('A changed judgment needs the Updated section state. Your text is preserved.',true);return null;}
          return command('assessment.save',assessment,{sectionIds:[sectionId],sections:draft.sections.map(s=>s.id===sectionId?{...s,...patch,evidenceVersionIds:selectedIds,evidenceCitations:readCitations(form,selectedIds,d,section.evidenceCitations||[])}:s)},form);
        }
        if(kind==='assessment-carried') {
          const ids=f.getAll('sectionIds'),preview=d.carryForwardPreview,selected=preview.eligible.filter(s=>ids.includes(s.sectionId));
          if(!selected.length){announce('Choose the unchanged sections you reviewed.',true);return null;}
          if(!await api.confirm({title:'Review carried sections',message:`Mark ${selected.length} unchanged sections reviewed from the approved assessment? Missing, changed and unselected sections will keep their current progress.`,confirmLabel:'Confirm review'}))return null;
          return command('assessment.reviewCarried',assessment,{sectionIds:ids,baselineVersionId:preview.baselineVersionId},form);
        }
        if(kind==='assessment-submit') {
          if(!await api.confirm({title:'Submit assessment',message:`Submit ${recordTitle(assessment,d)} for ${periodLabel(assessment.period)} at ${d.institution.name}? This working paper will be preserved for a separate reviewer.`,confirmLabel:'Submit for review'}))return null;
          return command('assessment.submit',assessment,{},form);
        }
        if(kind==='assessment-start')return command('assessment.start',assessment,{},form);
        if(kind==='assessment-withdraw') {
          if(!await api.confirm({title:'Withdraw submission',message:'Return the current submission to a successor working draft? The submitted content and review history will remain preserved.',confirmLabel:'Withdraw submission'}))return null;
          return command('assessment.withdraw',assessment,{reason:values.reason},form);
        }
        if(kind==='assessment-review') {
          const decision=submitter?.value;
          if(!['approved','returned'].includes(decision)){announce('Choose Approve assessment or Return for revision to save this decision.',true);return null;}
          const r=find(d,'Review',form.dataset.reviewId),title=decision==='approved'?'Approve assessment':'Return for revision';
          if(!await api.confirm({title,message:`${title} — ${recordTitle(assessment,d)}, ${periodLabel(assessment.period)}, ${d.institution.name}, ${versionName(d,r.versionId)} submitted ${dateTime(find(d,'AssessmentVersion',r.versionId)?.submittedAt)}? This decision applies only to the displayed submitted version.`,confirmLabel:title}))return null;
          return command('assessment.review',assessment,{decision,versionId:form.dataset.versionId,reason:values.reason},form);
        }
        if(kind==='finding-save')return command('finding.save',find(d,'Finding',target),{title:values.title,wording:values.wording,evidenceVersionIds:selectedIds},form);
        if(kind==='finding-approve') {
          const finding=find(d,'Finding',target);
          if(!await api.confirm({title:'Approve finding wording',message:'Approve the displayed revised finding wording and its selected evidence?',confirmLabel:'Approve wording'}))return null;
          return command('finding.approve',finding,{versionId:finding.currentVersionId,reason:values.reason},form);
        }
        if(kind==='drafting-run')return command('generation.run',null,{assessmentId:assessment.id,evidenceVersionIds:selectedIds,observationIds:f.getAll('observationIds'),simulateFailure:Boolean(state.demo?.simulateFailure)},form,'RUN-'+crypto.randomUUID());
        if(kind==='drafting-cancel')return command('generation.cancel',find(d,'GenerationRun',target),{},form);
        if(kind==='drafting-adopt') {
          if(!await api.confirm({title:'Insert suggestion',message:'Append the previewed suggestion to the selected section? Review and save your current judgment before submission.',confirmLabel:'Insert into draft'}))return null;
          return command('generation.adopt',assessment,{runId:form.dataset.runId,sectionId:values.sectionId},form);
        }
      } catch(error){announce(error.message,true);return null;}
      return null;
    });
  });
}
