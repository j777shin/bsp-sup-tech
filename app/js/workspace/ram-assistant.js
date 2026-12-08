/** Evidence-to-RAM proposals stay separate until an officer deliberately applies one. */
import {esc,text,label,status,dateTime,periodLabel,list,find,section,table,area,options,resourceForm,versionDetails} from '../components.js';
import {evidenceChoice,citations} from '../evidence.js';

const STATUS={queued:'Queued',running:'Preparing proposal',ready:'Ready for your review',not_configured:'AI connection not configured',failed:'Proposal unavailable',conflicted:'Not applied · context changed',accepted:'Applied to working draft',rejected:'Rejected',cancelled:'Cancelled'};
const editableStatus=new Set(['ready']);
const stateBadge=run=>`<span class="status status-${run.status==='accepted'?'positive':['failed','conflicted'].includes(run.status)?'warning':'neutral'}">${text(STATUS[run.status]||run.status)}</span>`;
const attrs=(type,a,draft,s,run=null)=>`data-form="ram-assistant-${type}" data-assessment-id="${esc(a.id)}" data-draft-id="${esc(draft?.id||'')}" data-section-id="${esc(s?.id||run?.sectionId||'')}" ${run?`data-resource-id="${esc(run.id)}"`:''}`;
const assistantData=d=>d.ramAssistant||{configuration:{configured:false,missingSettings:[]},runs:[],manifests:[],proposals:[],decisions:[]};
const runHref=(href,a,run,extra={})=>href('w2',{assessment:a.id,concern:a.concernId,section:run.sectionId,view:'',assistant:'1',assistantRun:run.id,assistantProposal:'',assistantEvidence:'',...extra});

function connection(config){
  if(config.executionMode==='deterministic_demo')return '<div class="assistant-demo-note" role="status"><strong>Deterministic demo · no live model call</strong><p>Bounded tools prepare a cited review package from your selected synthetic sources. Inspect every claim before using it in the working draft.</p></div>';
  if(config.testOnly||String(config.provider||'').startsWith('test'))return '<p class="assistant-test-note" role="status">Automated test provider · no live model call. This output is only for verifying the workflow.</p>';
  if(config.configured)return `<p class="small muted">${text(config.provider||'Approved Azure connection')} · ${text(config.message||'Connection settings are present; access is not yet verified.')} Proposals require your review before they change a RAM section.</p>`;
  return `<div class="assistant-connection" role="status"><strong>AI connection not configured</strong><p>Your RAM section stays unchanged. An administrator must supply the approved Azure connection.</p>${config.missingSettings?.length||config.issues?.length?`<details><summary>Connection settings needed</summary>${config.missingSettings?.length?`<ul>${config.missingSettings.map(name=>`<li><code>${text(name)}</code></li>`).join('')}</ul>`:''}${(config.issues||[]).map(issue=>`<p>${text(issue)}</p>`).join('')}</details>`:''}</div>`;
}

function requestForm(d,a,draft,s,route){
  const allowed=list(d,'EvidenceVersion').filter(v=>v.period===a.period&&v.institutionId===a.institutionId);
  const scope={...d,resources:{...d.resources,EvidenceVersion:allowed}};
  const config=assistantData(d).configuration||{};
  const observations=list(d,'Observation').filter(o=>o.period===a.period);
  let explicit=allowed.some(v=>v.id===route.query.assistantEvidence)?[route.query.assistantEvidence]:[];
  const analyticalNote=list(d,'AnalyticalNote').find(n=>n.id===route.query.analyticalNote&&n.institutionId===a.institutionId&&n.period===a.period)||list(d,'SupervisoryTaskNote').find(n=>n.id===route.query.supervisoryNote&&n.institutionId===a.institutionId&&n.period===a.period);
  const taskSources=analyticalNote?.sources;
  const taskSourcesCurrent=taskSources?.every(ref=>allowed.some(v=>v.id===ref.versionId&&find(d,'EvidenceDocument',v.documentId)?.currentVersionId===v.id&&v.derivedInputStatus!=='stale'));
  if(taskSources)explicit=taskSourcesCurrent?taskSources.map(ref=>ref.versionId):[];
  return `<details class="assistant-request" ${!route.query.assistantRun?'open':''}><summary>Request a proposed section update</summary><p>Choose the exact evidence versions for ${text(periodLabel(a.period))}. The assistant proposes wording only; you retain responsibility for ratings and supervisory judgment.</p><form ${attrs('request',a,draft,s)}>${evidenceChoice(scope,'evidenceVersionIds',explicit)}${observations.length?`<details class="assistant-observations"><summary>Include analytical observations · ${observations.length} available</summary><fieldset><legend>Explicit source values for ${text(periodLabel(a.period))}</legend>${observations.map(o=>`<label class="check"><input type="checkbox" name="observationIds" value="${esc(o.id)}">${text(o.indicatorCode)} · ${o.value==null?'Unavailable':o.unit==='%'?(Number(o.value)*100).toFixed(1)+'%':text(o.value)} · ${text(o.source||'Synthetic observation')}</label>`).join('')}</fieldset><p class="field-help">Calculations retain their source units. These synthetic observations do not establish an official risk rating.</p></details>`:''}${taskSources&&!taskSourcesCurrent?'<p class="notice notice-warning">Saved task sources changed. Inspect current evidence and revise the working material before requesting new wording.</p>':''}${area('instructions','What should the proposed wording address?',analyticalNote?.text||'',false)}<p class="field-help">Save or discard any unsaved RAM section edits first. The bounded run records selected source versions, observations and the saved section. ${config.executionMode==='deterministic_demo'?'This demo runs locally without model inference.':'The configured provider receives the authorized source manifest.'}</p>${config.executionMode==='deterministic_demo'?'<label class="assistant-scenario">Demo exception<select name="demoScenario"><option value="">Normal preparation</option><option value="provider_failure">Simulated provider failure</option></select></label>':''}<button type="submit" class="primary">Request proposed update</button></form></details>`;
}

function sourcePassages(d,proposal){
  return section('Supporting source passages',(proposal.citations||[]).map((citation,index)=>{
    const version=find(d,'EvidenceVersion',citation.versionId);
    const locator={section:'Supporting passage '+(index+1),startLine:citation.startLine,endLine:citation.endLine};
    return `<article class="assistant-passage"><h4>Source ${index+1} · ${text(version?.title||'Stored evidence')}</h4><p class="small muted">Version ${text(version?.version||'unavailable')} · ${text(version?.sourceOwner)} · ${text(periodLabel(version?.period))} · lines ${text(citation.startLine)}–${text(citation.endLine)}</p><blockquote class="preserve-lines">${text(citation.quote)}</blockquote>${citations(d,[{versionId:citation.versionId,locator}])}</article>`;
  }).join('')||'<p>No verified supporting passage is available. This proposal cannot be applied.</p>');
}

function qualityChecks(proposal) {
  const v=proposal.validation||{},issues=v.qualityIssues||[];
  return `<section class="assistant-checks" aria-label="Proposal checks"><h3>Check required</h3><div class="check-summary"><span>${v.exactPassagesVerified?'Exact source passages checked':'Inspect source passages'}</span><span>${v.numericCheckPassed?'Numeric source check passed':'Check numbers and units'}</span><span>Human judgment required</span></div><p class="field-help">Citation and numeric checks do not establish that a claim follows from its sources. Semantic support and completeness require your review.</p>${issues.length?`<ul>${issues.map(issue=>`<li><strong>${text(issue.severity==='error'?'Check required':issue.code==='CONFLICTING_EVIDENCE'?'Conflicting evidence':'Review note')}</strong> · ${text(issue.message)}</li>`).join('')}</ul>`:''}</section>`;
}
function workflowTrace(data,run) {
  const steps=(data.steps||[]).filter(s=>s.runId===run.id).sort((a,b)=>a.sequence-b.sequence);
  if(!steps.length)return '';
  return `<details class="assistant-workflow"><summary>Bounded workflow · ${steps.length} recorded steps</summary><p class="field-help">Authorized inputs, tool results and the review pause are persisted with this request.</p><ol>${steps.map(step=>`<li class="workflow-step"><div><strong>${text(label(step.tool))}</strong><span class="status status-${step.status==='failed'?'warning':'neutral'}">${text(({succeeded:'Completed',failed:'Failed',waiting_for_human:'Awaiting human review'})[step.status]||label(step.status))}</span></div><p>${text(step.result?.summary||step.result?.message||step.result?.status||'Recorded tool result')}</p><details><summary>Inspect tool inputs and result</summary><pre>${text(JSON.stringify({input:step.input,result:step.result},null,2))}</pre></details></li>`).join('')}</ol></details>`;
}

function proposalDetail(d,a,draft,s,run,proposal,manifest,route,href,editable){
  const data=assistantData(d),current=proposal.id===run.currentProposalVersionId,canDecide=current&&editable&&editableStatus.has(run.status)&&d.actor.role==='officer';
  const before=manifest?.section||manifest?.sectionSnapshot||manifest?.targetSection||manifest?.targetSnapshot||s;
  const versions=data.proposals.filter(p=>p.runId===run.id);
  const canReject=current&&['ready','conflicted'].includes(run.status)&&d.actor.role==='officer';
  const rejectForm=`<details class="assistant-rejection"><summary>Reject this proposal</summary><form ${attrs('reject',a,draft,s,run)} data-proposal-version="${esc(proposal.id)}">${area('reason','Reason for rejection')}<button type="submit">Reject proposal</button></form></details>`;
  const decisions=data.decisions.filter(item=>item.runId===run.id);
  return `<div class="assistant-proposal" data-assistant-proposal="${esc(proposal.id)}"><div class="assistant-comparison"><article><h3>Current saved section</h3><p class="preserve-lines" data-assistant-current>${text(s?.rationale||'This section is not in the current working draft.')}</p>${before?.rationale&&before.rationale!==s?.rationale?`<details><summary>Section when this proposal was requested</summary><p class="preserve-lines">${text(before.rationale)}</p></details>`:''}</article><article><h3>Proposed wording</h3><p class="preserve-lines" data-assistant-wording>${text(proposal.proposedWording)}</p><p class="small muted">${proposal.editedBy?'Includes saved human edits.':run.executionMode==='deterministic_demo'?'Deterministically prepared wording.':'Model-proposed wording.'} Check whether the evidence supports each statement.</p></article></div>${sourcePassages(d,proposal)}${qualityChecks(proposal)}${section('Evidence gaps',proposal.evidenceGaps?.length?`<ul class="assistant-gaps">${proposal.evidenceGaps.map(gap=>`<li>${text(gap)}</li>`).join('')}</ul>`:'<p>No evidence gaps were identified in this proposal. This does not establish that the evidence is complete.</p>')}${canDecide?`<section class="assistant-human-review"><h3>Review the proposed change</h3><form ${attrs('edit',a,draft,s,run)} data-proposal-version="${esc(proposal.id)}"><label>Proposed section wording<textarea name="wording" required maxlength="20000">${esc(proposal.proposedWording)}</textarea></label><div class="form-actions"><button type="submit">Save proposed wording</button><button type="button" data-discard-assistant-edit>Discard unsaved proposal edits</button></div><p class="field-help">Saving this wording creates a proposal version. It does not change the RAM.</p></form><form ${attrs('accept',a,draft,s,run)} data-proposal-version="${esc(proposal.id)}" data-proposal-hash="${esc(proposal.contentHash)}"><p class="assistant-unsaved-warning" data-assistant-unsaved hidden>Save or discard your revised proposal before accepting it.</p><label class="check"><input type="checkbox" name="reviewed" required data-ui-only="true">I reviewed the wording, source passages and evidence gaps.</label><button type="submit" class="primary">Use in draft</button><p class="field-help">This replaces only this section’s rationale and adds its cited source passages. Ratings and previously submitted or approved versions stay intact.</p></form></section>`:''}${canReject?rejectForm:''}${versions.length>1?`<details class="assistant-version-history"><summary>Proposal version history</summary>${table(['Saved','Wording','Open'],versions.map(version=>[dateTime(version.createdAt),version.id===run.currentProposalVersionId?'Current proposal':'Earlier immutable proposal',`<a href="${runHref(href,a,run,{assistantProposal:version.id})}">Inspect ${version.id===run.currentProposalVersionId?'current':'earlier'} version</a>`]))}</details>`:''}${decisions.length?`<details><summary>Human decisions</summary>${table(['Decision','Recorded','Reason'],decisions.map(item=>[label(item.outcome||item.decision||item.status),dateTime(item.decidedAt||item.createdAt||item.recordedAt),text(item.reason||item.message||'Exact proposal reviewed')]))}</details>`:''}${versionDetails({run:run.id,proposal:proposal.id,proposalHash:proposal.contentHash,manifest:manifest?.id,draft:manifest?.draftId,draftRevision:manifest?.draftRevision},'Proposal and source version details')}</div>`;
}

export function render(d,a,draft,s,route,href,editable){
  if(route.query.assistant!=='1')return '';
  const data=assistantData(d),config=data.configuration||{},runs=data.runs.filter(run=>run.assessmentId===a.id),requestedRun=runs.find(item=>item.id===route.query.assistantRun),run=requestedRun&&s&&requestedRun.sectionId===s.id?requestedRun:null;
  if(route.query.view==='approved')return `<section class="panel ram-assistant" id="ram-assistant"><h2 id="ram-assistant-title">Evidence-to-RAM assistant</h2><p>This is the preserved approved assessment. Review proposed changes in the separate working draft.</p><a href="${href('w2',{assessment:a.id,concern:a.concernId,section:s?.id||'',view:'',assistant:'1',assistantRun:requestedRun?.id||'',assistantProposal:''})}">Open the working draft assistant</a></section>`;
  const selected=data.proposals.find(item=>item.id===(route.query.assistantProposal||run?.currentProposalVersionId)&&item.runId===run?.id);
  const manifest=data.manifests.find(item=>item.id===run?.manifestId);
  const selectedRuns=s?runs.filter(item=>item.sectionId===s.id):runs;
  const pickSection=!s&&draft?`<form data-assistant-section-picker class="filter-bar"><label>RAM section<select name="sectionId" required>${options([['','Choose a section'],...draft.sections.map(item=>[item.id,item.label])])}</select></label><button type="submit">Open section</button></form>`:'';
  const problem=run&&['not_configured','failed','conflicted'].includes(run.status)?`<div class="assistant-outcome assistant-outcome-warning" role="status"><strong>${run.status==='conflicted'?(selected?'Not applied — the proposal is preserved':'Not applied — source or context changed'):STATUS[run.status]}</strong><p>${manifest?.demoScenario==='provider_failure'?'<strong>Simulated provider failure · local demo.</strong> ':''}${text(run.conflictMessage||run.error||'Your RAM section has not changed.')}</p>${run.status==='conflicted'?'<p>Inspect the current section and source versions, then request a fresh proposal when ready.</p>':''}</div>`:'';
  const terminal=run?.status==='accepted'?'<p class="assistant-outcome assistant-outcome-success" role="status">Applied to the working draft. Review the saved section before submitting the assessment.</p>':run?.status==='rejected'?'<p class="assistant-outcome" role="status">Proposal rejected. The RAM section was not changed.</p>':'';
  return `<section class="panel ram-assistant" id="ram-assistant" data-assistant-run="${esc(run?.id||'')}" aria-labelledby="ram-assistant-title"><header class="assistant-heading"><div><h2 id="ram-assistant-title" tabindex="-1">Evidence-to-RAM assistant</h2><p>${text(d.institution.name)} · ${text(periodLabel(a.period))} · ${text(a.title||find(d,'Concern',a.concernId)?.title||'Supervisory assessment')}</p>${s?`<p><strong>${text(s.label)}</strong></p>`:''}</div><a href="${href('w2',{assessment:a.id,concern:a.concernId,section:s?.id||'',assistant:'',assistantRun:'',assistantProposal:'',assistantEvidence:''})}">Return to working paper</a></header>${connection(config)}${pickSection}${s&&editable?requestForm(d,a,draft,s,route):s?'<p>A proposal can be requested only for an editable working draft by an authorized examiner.</p>':'<p>Select a section to request an update and inspect its saved wording.</p>'}${run?`<div class="assistant-run-heading">${stateBadge(run)}<span>Requested ${dateTime(run.createdAt)}</span></div>${problem}${terminal}${workflowTrace(data,run)}${['queued','running'].includes(run.status)?`<p role="status">The proposal is being prepared. Your working section remains unchanged.</p><form ${attrs('cancel',a,draft,s,run)}><button type="submit">Cancel request</button></form>`:''}${selected?proposalDetail(d,a,draft,s,run,selected,manifest,route,href,editable):''}${!selected&&run.status==='ready'?'<p class="form-error">The proposal version is unavailable. Refresh before continuing.</p>':''}`:requestedRun?`<p class="form-error">This proposal belongs to a different RAM section. It cannot be applied from this section.</p><p><a href="${runHref(href,a,requestedRun)}">Open the proposal’s RAM section</a></p>`:route.query.assistantRun?'<p class="form-error">This request is unavailable in the selected assessment, institution or reporting period.</p>':''}<details class="assistant-run-history" ${!run&&selectedRuns.length?'open':''}><summary>Section proposal history · ${selectedRuns.length}</summary>${table(['Requested','Section','Outcome','Open'],selectedRuns.map(item=>[dateTime(item.createdAt),text(draft?.sections.find(section=>section.id===item.sectionId)?.label||item.sectionId),stateBadge(item),`<a href="${runHref(href,a,item)}">Inspect request</a>`]),{empty:'No proposals have been requested for this section.'})}</details><button type="button" data-refresh-ram-assistant>Refresh proposal status</button></section>`;
}

export function bind(root,api){
  const panel=root.querySelector('#ram-assistant');if(!panel||api.state.route.query.view==='approved'){api.state.assistantViewKey=null;return;}
  const {state}=api,a=find(state.data,'Assessment',panel.querySelector('[data-assessment-id]')?.dataset.assessmentId||state.data.selectedAssessmentId);
  panel.querySelector('[data-refresh-ram-assistant]').onclick=()=>api.refreshPage();
  const picker=panel.querySelector('[data-assistant-section-picker]');if(picker)picker.onsubmit=event=>{event.preventDefault();if(!picker.reportValidity())return;api.navigate(api.href('w2',{assessment:a.id,concern:a.concernId,section:new FormData(picker).get('sectionId'),assistant:'1',assistantRun:'',assistantProposal:''}));};
  const unsavedSection=()=>[...root.querySelectorAll('form[data-form=assessment-section]')].some(form=>state.localEdits.has(form.dataset.editKey));
  const blockedBySection=()=>{if(!unsavedSection())return false;api.announce('Save or discard your RAM section edits before requesting or applying a proposal.',true);return true;};
  panel.querySelectorAll('form[data-form^=ram-assistant-]').forEach(form=>{
    const kind=form.dataset.form.replace('ram-assistant-',''),run=assistantData(state.data).runs.find(item=>item.id===form.dataset.resourceId);
    resourceForm(form,run||null,async()=>{
      if(!form.reportValidity())return null;
      const f=new FormData(form);let payload={},command=kind;
      if(kind==='request'){
        if(blockedBySection())return null;
        const observationIds=f.getAll('observationIds');if(observationIds.length>12){api.announce('Choose at most twelve exact observation versions.',true);return null;}
        const ids=f.getAll('evidenceVersionIds');if(!ids.length||ids.length>12){api.announce('Choose between one and twelve exact evidence versions for this reporting period.',true);return null;}
        payload={assessmentId:form.dataset.assessmentId,period:state.route.query.period,sectionId:form.dataset.sectionId,evidenceVersionIds:ids,instructions:f.get('instructions')||'',observationIds,...(f.get('demoScenario')?{demoScenario:f.get('demoScenario')}:{})};
      }else if(kind==='edit')payload={proposalVersionId:form.dataset.proposalVersion,wording:f.get('wording')};
      else if(kind==='accept'){
        if(blockedBySection())return null;
        const edit=panel.querySelector('form[data-form=ram-assistant-edit]');if(edit&&edit.elements.wording.value!==assistantData(state.data).proposals.find(item=>item.id===form.dataset.proposalVersion)?.proposedWording){api.announce('Save or discard your revised proposal before accepting it.',true);return null;}
        if(!await api.confirm({title:'Apply this proposed wording?',message:`${a.title||find(state.data,'Concern',a.concernId)?.title||'Supervisory assessment'} · ${periodLabel(run.period)} · ${find(state.data,'AssessmentDraft',a.currentDraftId)?.sections.find(section=>section.id===run.sectionId)?.label||run.sectionId} · ${state.data.institution.name}. Replace this section’s saved rationale with the exact reviewed proposal? Ratings and previously submitted or approved versions are preserved.`,confirmLabel:'Apply to working draft'}))return null;
        payload={proposalVersionId:form.dataset.proposalVersion,proposalHash:form.dataset.proposalHash};
      }else if(kind==='reject'){
        if(!await api.confirm({title:'Reject this proposal?',message:'Keep the proposal and rejection reason in history. The RAM section stays unchanged. Any unsaved proposal wording will be discarded.',confirmLabel:'Reject proposal'}))return null;
        payload={proposalVersionId:form.dataset.proposalVersion,reason:f.get('reason')};
      }else if(kind!=='cancel')return null;
      const result=await api.command('ramAssistant.'+command,run||null,payload,form,kind==='request'?(form.dataset.createId||='RAMRUN-'+crypto.randomUUID()):null);
      if(!result)return null;
      const saved=result.result||result;
      if(kind==='reject'){const edit=panel.querySelector('form[data-form=ram-assistant-edit]');if(edit)api.discardForm(edit);}
      if(kind==='request')await api.navigate(api.href('w2',{assessment:form.dataset.assessmentId,section:form.dataset.sectionId,assistant:'1',assistantRun:saved.id,assistantProposal:'',assistantEvidence:''}));
      if(saved.status==='conflicted')api.announce('Not applied. '+(saved.conflictMessage||'The section or source versions changed. Your proposal is preserved.'),true);
      else if(saved.status==='not_configured')api.announce('AI connection not configured. Your request was recorded and the RAM section is unchanged.');
      else if(kind==='accept'&&saved.status==='accepted')api.announce('Reviewed wording applied to this working section.');
      else if(kind==='edit')api.announce('Proposed wording saved. The RAM section is unchanged.');
      return result;
    });
  });
  const edit=panel.querySelector('form[data-form=ram-assistant-edit]'),accept=panel.querySelector('form[data-form=ram-assistant-accept]');
  if(edit&&accept){
    const saved=assistantData(state.data).proposals.find(item=>item.id===edit.dataset.proposalVersion)?.proposedWording;
    const update=()=>{const dirty=edit.elements.wording.value!==saved;accept.querySelector('button[type=submit]').disabled=dirty;accept.querySelector('[data-assistant-unsaved]').hidden=!dirty;};
    edit.elements.wording.addEventListener('input',update);
    panel.querySelector('[data-discard-assistant-edit]').onclick=async()=>{if(edit.elements.wording.value===saved)return;if(!await api.confirm({title:'Discard unsaved proposal wording?',message:'Restore the saved proposal wording. The RAM section is unchanged.',confirmLabel:'Discard wording'}))return;api.discardForm(edit);update();};
    queueMicrotask(update);
  }
  const key=[state.route.query.assessment,state.route.query.section,state.route.query.assistantRun,state.route.query.assistantProposal].join('|');
  if(state.assistantViewKey!==key){state.assistantViewKey=key;requestAnimationFrame(()=>{const main=document.getElementById('main');if(main)main.scrollTop+=panel.getBoundingClientRect().top-main.getBoundingClientRect().top-16;window.scrollTo(0,0);panel.querySelector('#ram-assistant-title')?.focus({preventScroll:true});});}
}
