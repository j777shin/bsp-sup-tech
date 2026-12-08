/** Human-controlled RAM application, separate from assessment approval. */
import {esc,text,find,list,section,table,reason,submit,person,dateTime,versionDetails,resourceForm,LABELS} from '../components.js';
import {citations} from '../evidence.js';

function judgment(s){
  if(!s)return 'No section';
  const fields=[['Section state',LABELS[s.state]||s.state],['Inherent risk',s.inherentRisk],['Risk management',s.riskManagement],['Net risk',s.netRisk],['Rating',s.rating],['Materiality',s.materiality],['Approved overlay rationale',s.overlayReason]];
  return [s.rationale||'No rationale',...fields.filter(([,v])=>v!=null).map(([k,v])=>`${k}: ${String(v).replaceAll('_',' ')}`),
    `Evidence versions: ${(s.evidenceVersionIds||[]).join(', ')||'None'}`,
    `Passages: ${(s.evidenceCitations||[]).map(c=>`${c.versionId} lines ${c.locator.startLine}–${c.locator.endLine}`).join('; ')||'None'}`].join(' · ');
}
export function render(d,a,href,versionName){
  const state=d.ramApplication;if(!state||state.assessmentId!==a.id)return '';
  const approved=find(d,'AssessmentVersion',state.approvedVersionId);
  const receipts=list(d,'RAMApplication').filter(r=>r.assessmentId===a.id);
  const changes=state.sectionChanges||[];
  const sectionCount=`${changes.length} ${changes.length===1?'section':'sections'}`;
  const receiptCount=`${receipts.length} ${receipts.length===1?'receipt':'receipts'}`;
  const exactCitations=(approved?.evidenceManifest||[]).flatMap(e=>(e.locators||[]).map(locator=>({versionId:e.versionId,locator})));
  const links=`<a href="${href('w2',{assessment:a.id,concern:a.concernId,view:'approved',section:''})}">Inspect approved assessment</a> · <a href="${href('w2',{assessment:a.id,concern:a.concernId,view:'ram',section:''})}">Inspect applied RAM</a>`;
  return section('RAM application',`<div data-ram-application><p class="notice ${state.pending?'notice-warning':''}" role="status">${state.pending?'<strong>Approved assessment awaiting RAM application.</strong> The previously applied RAM remains in effect.':'The applied RAM matches the approved assessment.'} ${state.legacyBaseline?'The existing RAM baseline predates application tracking; no historical application receipt is claimed.':''}</p><dl class="metadata"><dt>Approved assessment</dt><dd>${text(versionName(d,state.approvedVersionId))}</dd><dt>Applied RAM</dt><dd>${text(versionName(d,state.appliedVersionId))}</dd></dl><p>${links}</p><p class="field-help">Local synthetic workflow · provisional reviewer authority, awaiting BSP validation. Applying the RAM does not authorize or issue an action.</p>${state.pending?`${state.blockingReason?`<p class="notice notice-warning" role="alert">${text(state.blockingReason)}</p><p><a href="${href('evidence',{assessment:a.id,concern:a.concernId})}">Inspect current and cited sources</a></p>`:''}<details><summary>Compare approved changes with applied RAM · ${sectionCount}</summary>${table(['Section','Applied RAM judgment','Approved judgment'],changes.map(c=>[text(c.label),text(judgment(c.before)),text(judgment(c.after))]),{empty:'No rationale, rating or source changes; this operation still records the exact new version.'})}${citations(d,exactCitations)}</details>${d.actor.role==='reviewer'&&state.canApply?`<form data-form="ram-apply" data-resource-id="${esc(a.id)}" data-assessment-id="${esc(a.id)}"><label class="check"><input type="checkbox" name="inspected" required>I compared the approved assessment with the applied RAM and inspected its exact evidence.</label>${reason('Reason for applying this approved version')}${submit('Apply approved version to RAM')}</form>`:state.canApply?'<p>An authorized reviewer must apply this approved version separately.</p>':''}`:''}${receipts.length?`<details><summary>RAM application history · ${receiptCount}</summary>${receipts.map(r=>`<article><h3>${text(versionName(d,r.oldVersionId))} → ${text(versionName(d,r.newVersionId))}</h3><p>${person(d,r.appliedBy)} · ${dateTime(r.appliedAt)}</p><p class="preserve-lines">${text(r.reason)}</p>${table(['Changed section','Previous judgment','Applied judgment'],r.sectionChanges.map(c=>[text(c.label),text(judgment(c.before)),text(judgment(c.after))]))}${versionDetails(r,'Exact application receipt')}</article>`).join('')}</details>`:''}</div>`);
}
export function bind(root,api){
  const form=root.querySelector('form[data-form="ram-apply"]');if(!form)return;
  const d=api.state.data,a=find(d,'Assessment',form.dataset.resourceId),approved=find(d,'AssessmentVersion',a?.approvedVersionId);
  resourceForm(form,a,async()=>{
    if(!form.reportValidity())return null;
    if(!await api.confirm({title:'Apply approved version to RAM',message:`Apply the exact approved assessment ${approved.id} (${approved.contentHash}) to the RAM for ${d.institution.name}, ${a.period}? The previous RAM and this decision will remain in history.`,confirmLabel:'Apply to RAM'}))return null;
    try{return await api.command('assessment.applyRAM',a,{versionId:approved.id,contentHash:approved.contentHash,reason:new FormData(form).get('reason')},form);}
    catch(error){api.announce(error.message,true);return null;}
  });
}
