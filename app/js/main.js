import { load, DB } from './data.js';
import { renderWorkspace, bindWorkspace } from './workspace.js';
import {navigation as institutionNavigation} from './workspace/institution-hub.js';
import { esc, text, label, icon, date, periodLabel, person, list, find, selectedAssessment, selectedConcern, trapDialog, confirmDialog, bindSortable } from './components.js';
import { bindEvidence, restoreEvidence } from './evidence.js';
import * as overview from './screens/home.js';
import * as flow from './screens/flow.js';
import * as coverage from './screens/coverage.js';
import * as scenarios from './screens/scenarios.js';

const BSP_LOGO=new URL('../assets/brand/bsp-seal-2020.png',import.meta.url).href;
const ABOUT={overview,flow,coverage,scenarios};
const NAV=[['institutions','Institutions','building'],['analytics','Portfolio analytics','chart'],['start','Start','home'],['home','My work','home'],['w1','One view of a bank','building'],['w7','Risk-area dashboard','chart'],['w3','Signals queue','concern'],['w2','RAM working paper','reviews'],['w8','AI signal summary','book'],['w4','Requests and evidence','actions'],['w5','Findings and review','reviews'],['w6','Decisions and CAPs','actions'],['c1','Indicator and threshold library','book'],['m1','Management view','chart']];
const MORE=[['capabilities','Analytical capabilities','chart'],['operations','Internal operations','book'],['concerns','Concerns','concern'],['evidence','Evidence library','book'],['drafting','Assessment drafting','reviews']];
const REFERENCE=[['overview','One place for supervisory work'],['flow','Data flow, end to end'],['coverage','Architecture coverage'],['scenarios','Demo scenarios']];
const EDIT_STORAGE='bsp:ui:edits:v2';
const readStorage=(key,fallback=null)=>{try{return JSON.parse(sessionStorage.getItem(key))??fallback;}catch{return fallback;}};
const writeStorage=(key,value)=>{try{value==null?sessionStorage.removeItem(key):sessionStorage.setItem(key,JSON.stringify(value));}catch{/* The in-memory buffer still protects this tab. */}};
export const state={data:null,session:null,route:null,busy:false,pending:null,localEdits:new Map(readStorage(EDIT_STORAGE,[])),dirty:false,lastHash:'',sequence:0,evidence:null,demo:readStorage('bsp:demo-settings',{simulateFailure:false}),returnTo:readStorage('bsp:return-to','')};
state.demoSettings=state.demo;
let controller,noticeTimer;
const app=document.getElementById('app');
const canonical=value=>JSON.stringify(value,(_,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort(([a],[b])=>a.localeCompare(b))):v);
const persistEdits=()=>writeStorage(EDIT_STORAGE,[...state.localEdits]);
const activeScreen=screen=>screen;
const isPortfolio=()=>Boolean(ABOUT[state.route.screen])||state.route.screen==='operations'||state.route.screen==='analytics'||state.route.screen==='start'||state.route.screen==='home'||state.route.screen==='m1'||(state.route.screen==='w1'&&!state.route.query.view&&!state.route.params?.some(p=>/^INS-/.test(p)))||state.route.screen==='institutions'||(state.route.screen==='concerns'&&!state.route.query.concern)||(state.route.screen==='w3'&&!state.route.query.signal&&!state.route.query.sig)||(state.route.screen==='w5'&&!state.route.query.review&&!state.route.query.assessment);

export function href(screen,extra={}){
  const current=state.route?.query||{};
  const remembered=screen===state.route?.screen?Object.fromEntries(Object.entries(current).filter(([k])=>!['concern','assessment','review','action','view','section','document'].includes(k))):{};
  const q={...remembered,institution:current.institution||state.session?.actor.institutions[0]||'INS-0007',period:current.period||'2026Q3',group:extra.institution&&extra.institution!==current.institution&&!Object.hasOwn(extra,'group')?'':current.group||'',...extra};
  const contextual=['w2','w5','w6','w7','drafting','evidence'];
  const bankScreens=['institution','institution-analytics','insights','reply-review','w1','w2','w4','w5','w6','w7','drafting','evidence','capabilities'];
  if(current.bankWorkspace==='1'&&bankScreens.includes(screen)&&!Object.hasOwn(extra,'bankWorkspace'))q.bankWorkspace='1';
  if(current.directoryReturn&&!Object.hasOwn(extra,'directoryReturn')&&(!extra.institution||extra.institution===current.institution))q.directoryReturn=current.directoryReturn;
  if(contextual.includes(screen))for(const key of ['concern','assessment'])if(!(key in extra)&&current[key])q[key]=current[key];
  if(current.returnTo&&!('returnTo'in q))q.returnTo=current.returnTo;
  return `#/${screen}?${new URLSearchParams(Object.entries(q).filter(([,v])=>v!==''&&v!=null))}`;
}
function route(hash=location.hash){
  const [path,qs]=hash.replace(/^#\/?/,'').split('?');let [screen='institutions',...params]=(path||'institutions').split('/');
  const q=Object.fromEntries(new URLSearchParams(qs||''));
  const institution=params.find(p=>/^INS-\d+$/.test(p));
  const query={institution:institution||q.institution||state.route?.query.institution||state.session?.actor.institutions[0]||'INS-0007',period:q.period||state.route?.query.period||'2026Q3',...q};
  if(screen==='institutions'&&(institution||query.view==='detail'||query.institutionView==='detail')){screen='w1';query.view='detail';}
  if(screen==='w1'&&institution)query.view='detail';
  if(screen==='w7'&&params[1]&&!query.area)query.area=params[1];
  // Keep earlier upgraded deep links working while restoring the original named views.
  if(screen==='w3'&&(query.concern||query.concernsFilter||query.concernInstitution||query.concernSearch))screen='concerns';
  if(screen==='w4'&&query.document)screen='evidence';
  if(screen==='w8'&&query.assessment&&!query.summary&&!query.s)screen='drafting';
  if(screen==='w3'&&params[0]&&!institution&&!query.signalStatus)query.signalStatus=params[0];
  if(screen==='c1'&&params[0]&&!query.tab)query.tab=params[0];
  if(!institution&&!q.institution&&((screen==='w3'&&(q.signal||q.sig))||(screen==='w8'&&(q.summary||q.s))))query.resolvePrototypeContext='1';
  if(query.cell&&!query.section)query.section=query.cell;
  if(screen==='w5'&&query.f&&!query.finding){query.finding=query.f;query.tab='issues';}
  if(screen==='w5'&&query.sev&&!query.issueSeverity)query.issueSeverity=query.sev;
  if(screen==='w5'&&query.bank&&!query.issueInstitution)query.issueInstitution=query.bank;
  return {screen,params,query};
}
export async function request(url,options={}){
  const response=await fetch(url,{credentials:'same-origin',cache:'no-store',...options});
  const value=(response.headers.get('content-type')||'').includes('json')?await response.json():await response.text();
  if(!response.ok){const error=new Error(value.error?.message||value.message||`The request could not be completed (${response.status}).`);error.status=response.status;error.code=value.error?.code||value.code;throw error;}
  return value;
}
export function announce(message,error=false){
  const notice=document.getElementById('notice');if(!notice)return;
  clearTimeout(noticeTimer);notice.className='notice '+(error?'notice-error':'notice-success');notice.replaceChildren();notice.textContent=message;notice.hidden=false;
}
const busyControls=new WeakMap();
function setBusy(value){
  state.busy=value;document.getElementById('main')?.setAttribute('aria-busy',String(value));
  document.querySelectorAll('#identity,#institution,#group,#period,#open-demo-settings,#nav-demo-settings,#screen form button[type=submit],#screen form button:not([type]),#commit-import').forEach(control=>{if(value){if(!busyControls.has(control))busyControls.set(control,control.disabled);control.disabled=true;}else if(busyControls.has(control)){control.disabled=busyControls.get(control);busyControls.delete(control);}});
}
function snapshotView(){
  const main=document.getElementById('main'),focus=document.activeElement,form=focus?.closest('form[data-form]');
  return {scroll:main?.scrollTop||0,focus:focus?{id:focus.id,editKey:form?.dataset.editKey,name:focus.name,value:focus.value,type:focus.type,text:focus.tagName==='BUTTON'?focus.textContent:null}:null,details:[...document.querySelectorAll('#screen details[open]')].map(d=>d.id||d.querySelector('summary')?.textContent),evidence:state.evidence?{...state.evidence}:null};
}
function restoreView(view,formKey=null,message=null){
  if(!view)return;
  document.querySelectorAll('#screen details').forEach(d=>{if(view.details.includes(d.id||d.querySelector('summary')?.textContent))d.open=true;});
  let target=view.focus?.id?document.getElementById(view.focus.id):null;
  const form=[...document.querySelectorAll('form[data-form]')].find(f=>f.dataset.editKey===(formKey||view.focus?.editKey));
  if(!target&&form){const fields=[...form.elements];target=fields.find(el=>view.focus?.name&&el.name===view.focus.name&&(el.type!=='checkbox'||el.value===view.focus.value))||fields.find(el=>el.tagName==='BUTTON'&&el.textContent===view.focus?.text);}
  if(message&&form){let feedback=form.querySelector('.save-feedback');if(!feedback){feedback=document.createElement('p');feedback.className='save-feedback';feedback.setAttribute('role','status');form.append(feedback);}feedback.textContent=message;}
  if(target?.isConnected&&!target.disabled)target.focus({preventScroll:true});
  const main=document.getElementById('main');if(main)main.scrollTop=view.scroll;
  requestAnimationFrame(()=>{if(main?.isConnected)main.scrollTop=view.scroll;});
}
function pendingKey(actor=state.data?.actor.id,institution=state.route.query.institution){return `bsp:pending:${actor}:${institution}`;}
function contextForForm(form){
  const assessment=selectedAssessment(state.data,state.route),resourceId=form.dataset.resourceId||form.dataset.id||'';
  const resource=Object.values(state.data.resources||{}).flat().find(r=>r.id===resourceId);
  const assessmentCommand=/^(assessment-|drafting-|overlay-|ram-assistant-)/.test(form.dataset.form);
  const linkedAssessmentId=form.dataset.assessmentId||(assessmentCommand?assessment?.id:'')||'';
  const draft=assessmentCommand&&assessment&&find(state.data,'AssessmentDraft',assessment.currentDraftId);
  return {actorId:state.data.actor.id,institutionId:resource?.institutionId||state.route.query.institution,period:state.route.query.period,assessmentId:linkedAssessmentId,concernId:!resourceId?state.route.query.concern||'':'',draftId:assessmentCommand?(form.dataset.draftId||draft?.id||''):'',draftRevision:draft?.revision,resourceId,revision:resource?.revision??0};
}
function formKey(form,context){return canonical([context.actorId,context.institutionId,context.period,context.assessmentId,context.draftId,context.concernId,form.dataset.form,form.dataset.id,form.dataset.sectionId,form.dataset.response,form.dataset.commitment,form.dataset.reviewId,resourceIdOf(form)]);}
function resourceIdOf(form){return form.dataset.resourceId||form.dataset.id||'';}
function activeDirtyForms(){return [...document.querySelectorAll('#screen form[data-form]')].filter(form=>state.localEdits.has(form.dataset.editKey));}
function markDirty(){state.dirty=activeDirtyForms().length>0;persistEdits();}
function restoreFormEntries(form, entries){
  const valuesByName=new Map();
  for(const [name,value] of entries){if(!valuesByName.has(name))valuesByName.set(name,[]);valuesByName.get(name).push(value);}
  for(const control of form.elements){
    if(!control.name||control.dataset.uiOnly==='true'||['file','submit','button','reset'].includes(control.type)||control.tagName==='BUTTON')continue;
    const values=valuesByName.get(control.name)||[];
    if(['checkbox','radio'].includes(control.type))control.checked=values.includes(control.value);
    else if(valuesByName.has(control.name))control.value=values[0]??'';
  }
}
function installEditTracking(root){
  root.querySelectorAll('form[data-form]').forEach(form=>{
    const context=contextForForm(form),key=formKey(form,context);form.dataset.editKey=key;
    const edit=state.localEdits.get(key);
    if(edit){
      restoreFormEntries(form,edit.entries);
      if(form.dataset.form==='overlay-propose'){
        form.elements.sectionId?.dispatchEvent(new Event('change'));
        restoreFormEntries(form,edit.entries);
      }
      // Restored evidence can introduce locator controls absent from saved server
      // content. Build those controls, then restore their precise local passages.
      form.querySelector('input[name=evidenceVersionIds]')?.dispatchEvent(new Event('change',{bubbles:true}));
      restoreFormEntries(form,edit.entries);
      const details=form.closest('details');if(details)details.open=true;
      if(edit.revision!==context.revision){form.dataset.stale='true';}
      form.querySelectorAll('input[name=receivedItems]').forEach(control=>control.dispatchEvent(new Event('change',{bubbles:false})));
      const editor=form.closest('.focused-editor');if(editor)editor.hidden=false;
    }
    const capture=event=>{
      if(event.target.dataset.uiOnly==='true'||!event.target.name||event.target.type==='file')return;
      const old=state.localEdits.get(key);
      state.localEdits.set(key,{...(old||context),key,screen:state.route.screen,formType:form.dataset.form,sectionId:form.dataset.sectionId,entries:[...new FormData(form)].filter(([,value])=>typeof value==='string'),revision:old?.revision??context.revision,draftRevision:old?.draftRevision??context.draftRevision});markDirty();
    };
    form.addEventListener('input',capture);form.addEventListener('change',capture);
  });markDirty();
}
function showEarlierDraftEdits(data){
  document.getElementById('earlier-draft-edits')?.remove();
  const assessment=selectedAssessment(data,state.route);if(!assessment)return;
  const entries=[...state.localEdits].filter(([,edit])=>edit.actorId===data.actor.id&&edit.institutionId===data.institution.institution_id&&edit.resourceId===assessment.id&&edit.draftId&&edit.draftId!==assessment.currentDraftId);
  if(!entries.length)return;
  const panel=document.createElement('section');panel.id='earlier-draft-edits';panel.className='panel recovered-edits';
  panel.innerHTML=`<h2>Unsaved text from an earlier draft</h2><p>The assessment moved to another workflow step. Your local wording is kept here for review and copying; it has not been inserted into another draft.</p>${entries.map(([,edit])=>{const oldDraft=find(data,'AssessmentDraft',edit.draftId),section=oldDraft?.sections.find(s=>s.id===edit.sectionId),fields=edit.entries.filter(([name,value])=>value&&['rationale','wording','reason','terms'].includes(name));return `<details><summary>${text(section?.label||'Earlier assessment work')}</summary>${fields.map(([name,value])=>`<label class="recovered-field">${label(name)}<textarea readonly>${text(value)}</textarea></label>`).join('')||'<p class="small muted">The earlier selection remains in the local edit buffer.</p>'}</details>`;}).join('')}<button type="button" id="discard-earlier-edits">Discard this recovered text</button>`;
  const screen=document.getElementById('screen');const heading=screen.querySelector('.page-heading');if(heading)heading.after(panel);else screen.prepend(panel);
  panel.querySelector('button').onclick=async()=>{if(!await confirmDialog({title:'Discard recovered text?',message:'This removes only the earlier unsaved local wording shown here. Saved assessments are unchanged.',confirmLabel:'Discard recovered text',danger:true}))return;for(const [key]of entries)state.localEdits.delete(key);persistEdits();panel.remove();};
}
function clearFormError(form){form?.querySelectorAll('.form-error').forEach(el=>el.remove());form?.querySelectorAll('[aria-invalid]').forEach(el=>el.removeAttribute('aria-invalid'));}
function showFormError(form,error){
  clearFormError(form);if(!form)return;
  const el=document.createElement('p');el.className='form-error';el.setAttribute('role','alert');el.textContent=error.message;form.prepend(el);
  const evidenceRequired=/evidence|citation/i.test(error.message),rationaleRequired=/rationale|reason/i.test(error.message);
  const control=evidenceRequired?form.querySelector('[data-evidence-search],.evidence-choice-search input'):rationaleRequired?form.querySelector('textarea[name=reason],textarea[name=rationale]'):null;
  if(control){control.setAttribute('aria-invalid','true');control.focus();}
}
export async function command(name,resource,payload={},form=null,createId=null){
  if(state.busy)return null;
  const actor=state.data.actor.id,institution=resource?.institutionId||form?.dataset.institutionId||state.route.query.institution;
  const keyName=pendingKey(actor,institution),logical=canonical({command:name,resourceId:resource?.id||null,institutionId:institution,payload});
  const previous=readStorage(keyName);
  if(previous&&previous.logical!==logical){announce('Recover the previous save before starting another change.',true);showPendingRecovery(previous,keyName);return null;}
  const id=resource?.id||previous?.resourceId||createId||`CMD-${crypto.randomUUID()}`;
  const body={command:name,resourceId:id,institutionId:institution,payload};
  const edit=form&&state.localEdits.get(form.dataset.editKey);
  const pending=previous||{body:canonical(body),logical,resourceId:id,key:crypto.randomUUID(),revision:resource?(edit?.revision??resource.revision):0,editKey:form?.dataset.editKey,actorId:actor,institutionId:institution};
  const view=snapshotView();clearFormError(form);writeStorage(keyName,pending);state.pending=pending;setBusy(true);
  const notice=document.getElementById('notice');if(notice)notice.hidden=true;
  try{
    const result=await request('/api/command',{method:'POST',headers:{'Content-Type':'application/json','If-Match':`"${pending.revision}"`,'Idempotency-Key':pending.key},body:pending.body});
    writeStorage(keyName,null);state.pending=null;if(pending.editKey)state.localEdits.delete(pending.editKey);
    const saved=result.result||result;
    for(const value of state.localEdits.values())if(value.actorId===actor&&value.resourceId===resource?.id&&saved.id===resource?.id)value.revision=saved.revision;
    persistEdits();const loaded=await refreshPage(false,{view,formKey:form?.dataset.editKey,savedMessage:'Saved'});announce(loaded?'Saved.':'Saved, but the updated view could not be loaded. Reload to continue.',!loaded);return result;
  }catch(error){
    if(error.status){writeStorage(keyName,null);state.pending=null;}
    if(error.status===412||error.code==='EXACT_VERSION_MISMATCH'){
      announce('This record changed in another session. Your edits are kept.',true);
      const button=document.createElement('button');button.type='button';button.textContent='Compare changes';document.getElementById('notice')?.append(' ',button);button.onclick=()=>compareConflict(pending,form);
    }else if(error.status===403||error.status===401){announce('This identity is not permitted to make this change. Your text is kept.',true);showFormError(form,error);}
    else if(error.status){announce(error.message,true);showFormError(form,error);}
    else{announce('The save outcome is uncertain. Recover the original save to check its result.',true);showPendingRecovery(pending,keyName);}
    return null;
  }finally{setBusy(false);markDirty();}
}
function showPendingRecovery(pending,keyName=pendingKey()){
  const notice=document.getElementById('notice');if(!notice)return;
  const button=document.createElement('button');button.type='button';button.textContent='Recover original save';notice.append(' ',button);
  button.onclick=async()=>{
    if(state.busy)return;const view=snapshotView();setBusy(true);
    try{await request('/api/command',{method:'POST',headers:{'Content-Type':'application/json','If-Match':`"${pending.revision}"`,'Idempotency-Key':pending.key},body:pending.body});writeStorage(keyName,null);state.pending=null;if(pending.editKey)state.localEdits.delete(pending.editKey);persistEdits();const refreshed=await refreshPage(false,{view});announce(refreshed?'Original save recovered. The confirmed result is shown.':'Original save recovered, but the updated view could not be loaded. Reload to continue.');}
    catch(error){if(error.status){writeStorage(keyName,null);state.pending=null;}announce(error.message||'The result is still uncertain.',true);if(!error.status)showPendingRecovery(pending,keyName);}
    finally{setBusy(false);markDirty();}
  };
}
function valueText(value){if(value==null)return 'Unset';if(Array.isArray(value))return value.map(v=>typeof v==='object'?Object.entries(v).map(([k,x])=>`${k}: ${typeof x==='object'?JSON.stringify(x):x}`).join(', '):v).join('; ');return typeof value==='object'?JSON.stringify(value):String(value);}
function comparisonValues(data,body,resource){
  // Versioned aggregates point to the editable content; their own fields are
  // identities and workflow metadata, not the saved wording or rule values.
  if(body.command==='ramAssistant.edit'){const proposal=find(data,'AssistantProposalVersion',resource?.currentProposalVersionId);return {...proposal,wording:proposal?.proposedWording,proposalVersionId:proposal?.id};}
  if(body.command==='finding.save')return find(data,'FindingVersion',resource?.currentVersionId)||{};
  if(body.command==='rule.publish')return find(data,'RuleVersion',resource?.currentVersionId)||{};
  if(body.command==='evidence.correct')return find(data,'EvidenceVersion',resource?.currentVersionId)||{};
  if(body.command==='concern.link')return {signalIds:resource?.signalIds||[],rationale:resource?.linkRationale||''};
  return resource||{};
}
async function compareConflict(pending,form){
  try{
    const latest=await request(`/api/workspace?${new URLSearchParams(state.route.query)}`),body=JSON.parse(pending.body);
    const assessment=selectedAssessment(latest,state.route),draft=assessment&&find(latest,'AssessmentDraft',assessment.currentDraftId);
    const resource=Object.values(latest.resources).flat().find(r=>r.id===body.resourceId),comparisons=[];
    if(body.command==='assessment.save'&&draft){
      const sectionId=form?.dataset.sectionId||form?.dataset.id;
      for(const section of body.payload.sections||[]){if(sectionId&&section.id!==sectionId)continue;const current=draft.sections.find(s=>s.id===section.id);for(const name of ['state','rationale','inherentRisk','riskManagement','netRisk','rating','evidenceVersionIds','evidenceCitations'])if(canonical(section[name])!==canonical(current?.[name]))comparisons.push({name,title:(section.label||'Section')+' · '+(name==='rationale'?'Rationale':name==='state'?'Section state':name.replace(/([A-Z])/g,' $1')),local:section[name],server:current?.[name],sectionId:section.id});}
    }else {
      const current=comparisonValues(latest,body,resource);
      for(const [name,value]of Object.entries(body.payload))comparisons.push({name,title:name.replace(/([A-Z])/g,' $1'),local:value,server:current[name],canUseCurrent:Object.hasOwn(current,name)});
    }
    const target=document.getElementById('latest-comparison');
    target.innerHTML=`<section class="panel conflict-panel" aria-labelledby="conflict-title"><h2 id="conflict-title">Compare your changes</h2><p>Your text is kept. Choose which values to continue editing, then save deliberately. New entries keep your edit.</p>${!draft&&body.command==='assessment.save'?'<p class="form-error">This assessment no longer has an editable draft. Your local text remains available below.</p>':''}<div class="table-scroll"><table><thead><tr><th scope="col">Field</th><th scope="col">Your edit</th><th scope="col">Current record</th><th scope="col">Keep</th></tr></thead><tbody>${comparisons.map((item,index)=>`<tr><th scope="row">${text(item.title)}</th><td class="compare-text">${text(valueText(item.local))}</td><td class="compare-text">${item.canUseCurrent===false?'New entry':text(valueText(item.server))}</td><td><label><input type="radio" name="compare-${index}" value="local" checked> My edit</label>${item.canUseCurrent===false?'':`<label><input type="radio" name="compare-${index}" value="server"> Current</label>`}</td></tr>`).join('')}</tbody></table></div>${resource&&(draft||body.command!=='assessment.save')?'<button type="button" class="primary" id="apply-comparison">Continue with selected values</button>':''}<button type="button" id="close-comparison">Keep editing without changes</button></section>`;
    target.scrollIntoView({block:'start'});target.querySelector('#close-comparison').onclick=()=>{target.innerHTML='';form?.querySelector('textarea')?.focus();};
    const apply=target.querySelector('#apply-comparison');if(apply)apply.onclick=async()=>{
      const edit=state.localEdits.get(pending.editKey);
      if(edit){for(const [index,item]of comparisons.entries())if(target.querySelector(`input[name="compare-${index}"]:checked`)?.value==='server'){
        const names=item.name==='evidenceCitations'?[]:[item.name];
        for(const name of names){edit.entries=edit.entries.filter(([key])=>key!==name);for(const value of Array.isArray(item.server)?item.server:[item.server??''])edit.entries.push([name,String(value)]);}
        if(item.name==='evidenceCitations'&&item.server?.length){for(const citation of item.server){const locator=citation.locator;for(const [name,value]of [[`citationSection:${citation.versionId}`,locator.section],[`citationStart:${citation.versionId}`,locator.startLine],[`citationEnd:${citation.versionId}`,locator.endLine]]){edit.entries=edit.entries.filter(([key])=>key!==name);edit.entries.push([name,String(value)]);}}}
      }edit.revision=resource.revision;edit.draftRevision=draft?.revision;}
      persistEdits();await renderData({...latest,identities:state.session.identities},{view:snapshotView()});announce('Selected values are ready. Review and save to confirm your changes.');
    };
  }catch(error){announce(error.message,true);}
}

async function resolveDirty(actionText='switch'){
  if(state.busy){announce('Wait for the current save to finish.');return false;}
  const forms=activeDirtyForms();if(!forms.length)return true;
  const previous=document.activeElement,dialog=document.createElement('dialog');dialog.className='confirm-dialog';
  const canSave=forms.every(form=>typeof form.save==='function');
  dialog.innerHTML=`<form method="dialog"><h2>Unsaved changes</h2><p>Save your edits before you ${esc(actionText)}, or discard them deliberately.</p><div class="actions"><button value="cancel" autofocus>Cancel</button><button value="discard">Discard and switch</button>${canSave?'<button value="save" class="primary">Save and switch</button>':''}</div></form>`;
  trapDialog(dialog);document.body.append(dialog);dialog.showModal();const choice=await new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue),{once:true}));dialog.remove();if(previous?.isConnected)previous.focus();
  if(choice==='discard'){for(const form of forms)state.localEdits.delete(form.dataset.editKey);persistEdits();markDirty();return true;}
  if(choice!=='save')return false;
  const keys=forms.map(form=>form.dataset.editKey);
  for(const key of keys){const current=[...document.querySelectorAll('form[data-form]')].find(form=>form.dataset.editKey===key);if(!current)continue;if(!current.reportValidity())return false;const result=await current.save();if(!result)return false;}
  return activeDirtyForms().length===0;
}
export const canLeave=()=>resolveDirty('leave this work');
export async function navigate(hash){
  if(hash===location.hash)return true;
  if(!(await resolveDirty('switch views')))return false;
  const next=route(hash);
  if(isPortfolio()&&(next.query.assessment||next.query.concern||next.query.action||next.query.view==='detail')){state.returnTo=location.hash;writeStorage('bsp:return-to',state.returnTo);}
  location.hash=hash;return true;
}
function navHref(screen){return href(screen,{concern:'',assessment:'',review:'',action:'',view:screen==='w1'?'detail':'',returnTo:'',section:'',signal:'',sig:'',summary:'',s:'',summaryVersion:'',document:'',request:'',activity:'',tab:'',assistant:'',assistantRun:'',assistantProposal:'',assistantEvidence:'',actionAssistantRun:'',actionAssistantDecision:'',bankWorkspace:'',directoryReturn:'',actionEvidence:'',response:'',replyReview:'',replyDraft:'',supervisoryNote:'',analyticalNote:''});}
function contextHTML(data){
  if(ABOUT[state.route.screen])return `<div class="portfolio-context">${icon('book')}<span>Historical reference</span><span class="scope-note">Authorized synthetic snapshot</span></div>`;
  if(isPortfolio())return `<div class="portfolio-context">${icon('building')}<span>Permitted portfolio</span><span class="scope-note">All originating periods</span></div>`;
  return `<label>Group<select id="group"><option value="">All permitted groups</option>${(data.groups||[]).map(g=>`<option value="${esc(g.group_id)}" ${state.route.query.group===g.group_id?'selected':''}>${text(g.name)}</option>`).join('')}</select></label><label class="institution-control">Institution<select id="institution">${data.institutions.map(i=>`<option value="${esc(i.institution_id)}" ${i.institution_id===state.route.query.institution?'selected':''}>${text(i.name)} · ${text(i.institution_id.replace('INS-',''))}</option>`).join('')}</select></label><label>Reporting period<select id="period">${(data.periods?.map(p=>p.id)||['2026Q3','2026Q2']).map(period=>`<option value="${period}" ${period===state.route.query.period?'selected':''}>${periodLabel(period)}</option>`).join('')}</select></label>`;
}
function ensureShell(data){
  if(!document.getElementById('screen')){
    app.innerHTML=`<a class="skip-link" href="#main">Skip to main content</a><header class="topbar"><button type="button" id="nav-toggle" class="icon-button" aria-label="Toggle navigation" aria-expanded="false">${icon('menu')}</button><a class="brand" href="#/institutions" aria-label="Bangko Sentral ng Pilipinas — Supervisory workspace home"><img src="${esc(BSP_LOGO)}" alt="" width="48" height="48"><span>Supervisory workspace<small>Bangko Sentral ng Pilipinas</small></span></a><div class="top-meta"><span class="demo-tag">Demo · Synthetic data</span><button type="button" id="open-demo-settings" class="identity-menu" aria-haspopup="dialog" aria-label="Demo settings and identity">${icon('user')}<span id="identity-name"></span>${icon('chevron',16)}</button></div></header><nav class="sidenav" aria-label="Primary navigation"><div class="nav-label">Supervision</div>${NAV.map(([id,title,name])=>`<a data-nav="${id}" href="#/${id}">${icon(name)}<span>${title}</span></a>`).join('')}<details class="more-nav"><summary>More workspaces</summary>${MORE.map(([id,title,name])=>`<a data-nav="${id}" href="#/${id}">${icon(name)}<span>${title}</span></a>`).join('')}</details><details class="about-nav" open><summary>Platform and demo</summary>${REFERENCE.map(([id,title])=>`<a data-nav="${id}" href="#/${id}">${title}</a>`).join('')}</details><div class="nav-footer"><button type="button" class="link-button" id="nav-demo-settings">Demo settings</button></div></nav><main id="main" tabindex="-1"><div class="contextbar"></div><nav class="breadcrumbs" aria-label="Breadcrumb"></nav><div id="notice" role="status" aria-live="polite" tabindex="-1" hidden></div><div id="workspace-loading" class="workspace-loading" role="status" aria-live="polite" hidden>Loading workspace…</div><div id="screen"></div><div id="latest-comparison"></div></main><div id="evidence-host"></div>`;
    document.querySelector('.skip-link').onclick=event=>{event.preventDefault();document.getElementById('main').focus();};
    document.getElementById('nav-toggle').onclick=event=>{const open=document.querySelector('.sidenav').classList.toggle('nav-open');event.currentTarget.setAttribute('aria-expanded',String(open));};
    document.getElementById('open-demo-settings').onclick=openDemoSettings;document.getElementById('nav-demo-settings').onclick=openDemoSettings;
  }
  document.getElementById('identity-name').textContent=(data.actor.name||data.actor.id).replace(/ \(demo\)$/,'');
  document.getElementById('open-demo-settings').title=`${data.actor.role} · ${data.allPermittedInstitutions.length} authorized institution(s). Open Demo settings to inspect scope or choose the read-only portfolio.`;
  document.querySelector('.contextbar').innerHTML=contextHTML(data);
  document.querySelectorAll('.sidenav a[data-nav]').forEach(a=>{const screen=a.dataset.nav;a.href=navHref(screen);const active=screen===activeScreen(state.route.screen);a.classList.toggle('active',active);active?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current');});
  const about=document.querySelector('.about-nav');if(ABOUT[state.route.screen])about.open=true;if(MORE.some(([id])=>id===state.route.screen))document.querySelector('.more-nav').open=true;
  const back=state.route.query.returnTo||state.returnTo;
  const safeBack=!isPortfolio()&&typeof back==='string'&&back.startsWith('#/')&&back.length<2500&&back!==location.hash?back:null;
  const sectionTitle=[...NAV,...MORE,...REFERENCE].find(([id])=>id===activeScreen(state.route.screen))?.[1]||'Workspace';
  document.querySelector('.breadcrumbs').hidden=isPortfolio();
  document.querySelector('.breadcrumbs').innerHTML=`${safeBack?`<a href="${esc(safeBack)}">${icon('back',16)} Return to work queue</a><span aria-hidden="true">/</span>`:''}<span>${text(sectionTitle)}</span>${!isPortfolio()?`<span aria-hidden="true">/</span><a href="${href('w1',{view:'detail',assessment:'',concern:''})}">${text(data.institution.name)}</a>`:''}`;
  const institution=document.getElementById('institution'),group=document.getElementById('group'),period=document.getElementById('period');
  const resetTaskContext=(iid=state.route.query.institution)=>({actionEvidence:'',response:'',replyReview:'',replyDraft:'',supervisoryNote:'',analyticalNote:'',capabilityRun:'',analyticsInstitution:'',analyticsReturn:'',directoryReturn:'',...(state.route.query.bankWorkspace==='1'?{issueInstitution:iid,actionInstitution:iid,sourceInstitution:iid,workInstitution:iid}:{})});
  if(institution)institution.onchange=async event=>{const value=event.target.value;if(!(await navigate(href(state.route.screen,{...resetTaskContext(value),institution:value,concern:'',assessment:'',review:'',action:'',section:'',signal:'',sig:'',request:'',summary:'',s:'',summaryVersion:'',document:'',signalOrigin:'',assistantRun:'',assistantProposal:'',assistantEvidence:'',compose:'',actionAssistantRun:'',actionAssistantDecision:''}))))event.target.value=state.route.query.institution;};
  if(group)group.onchange=async event=>{const groupId=event.target.value,member=(data.allPermittedInstitutions||data.institutions).find(i=>!groupId||i.group_id===groupId);if(!(await navigate(href(state.route.screen,{...resetTaskContext(member?.institution_id),group:groupId,institution:member?.institution_id||state.route.query.institution,concern:'',assessment:'',review:'',action:'',section:'',signal:'',sig:'',request:'',summary:'',s:'',summaryVersion:'',document:'',signalOrigin:'',assistantRun:'',assistantProposal:'',assistantEvidence:'',compose:'',actionAssistantRun:'',actionAssistantDecision:''}))))event.target.value=state.route.query.group||'';};
  if(period)period.onchange=async event=>{if(!(await navigate(href(state.route.screen,{...resetTaskContext(),period:event.target.value,assessment:'',concern:'',review:'',section:'',signal:'',sig:'',request:'',summary:'',s:'',summaryVersion:'',document:'',signalOrigin:'',assistantRun:'',assistantProposal:'',assistantEvidence:'',action:'',compose:'',actionAssistantRun:'',actionAssistantDecision:''}))))event.target.value=state.route.query.period;};
}
function openDemoSettings(){
  const previous=document.activeElement,dialog=document.createElement('dialog');dialog.className='demo-settings-dialog';
  const data=state.data;
  dialog.innerHTML=`<header class="dialog-heading"><div><h2>Demo settings</h2><p>Local identities and synthetic data</p></div><button type="button" data-close aria-label="Close demo settings">${icon('close')}</button></header><label>Demo identity<select id="identity">${state.session.identities.map(identity=>`<option value="${esc(identity.id)}" ${identity.id===data.actor.id?'selected':''}>${text(identity.name.replace(/ \(demo\)$/,''))} · ${label(identity.role)}</option>`).join('')}</select></label><p class="help-text">Current role: ${label(data.actor.role)} · ${data.allPermittedInstitutions.length} authorized institution(s): ${data.allPermittedInstitutions.map(i=>text(i.institution_id)).join(", ")}. Choose “Portfolio analyst · read only” above for the wider synthetic portfolio. Choose “NBFI case officer” for its working case. Server authorization remains enforced; enterprise authentication is unconfigured.</p><label>Scenario date<input readonly value="${date(data.clock.businessDate)}"></label><p class="help-text">Fixed for repeatable deadline evaluation · ${text(data.clock.businessTimezone)}. Recorded events retain actual UTC time.</p><details><summary>Capability details</summary><dl class="metadata">${Object.entries(data.capabilities||{}).map(([name,value])=>`<dt>${text(name)}</dt><dd>${text(value)}</dd>`).join('')}</dl><p>Policies and thresholds await BSP validation. External dispatch is simulated or recorded. Evidence-to-RAM requests use the provider mode shown in that workspace; connection settings do not establish successful live inference.</p></details><label class="check"><input id="simulate-failure" type="checkbox" ${state.demo.simulateFailure?'checked':''}> Demonstrate a drafting-provider failure</label><div class="actions"><button type="button" class="primary" data-close>Done</button></div>`;
  trapDialog(dialog);document.body.append(dialog);dialog.showModal();
  const close=()=>dialog.close();dialog.querySelectorAll('[data-close]').forEach(button=>button.onclick=close);
  dialog.querySelector('#simulate-failure').onchange=event=>{state.demo.simulateFailure=event.target.checked;writeStorage('bsp:demo-settings',state.demo);};
  dialog.querySelector('#identity').onchange=async event=>{
    const target=event.target.value;dialog.close();
    if(!(await resolveDirty('switch identity')))return;
    setBusy(true);
    try{state.session=await request('/api/session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({identity:target})});state.evidence=null;state.pending=null;
      // Remove the previous identity's data and report token immediately, even
      // when loading the newly authorized workspace subsequently fails.
      state.workspaceCleanup?.();state.workspaceCleanup=null;state.data=null;app.replaceChildren();
      if(!state.session.actor.institutions.includes(state.route.query.institution))state.route.query={institution:state.session.actor.institutions[0],period:state.route.query.period};
      delete state.route.query.analyticsType;delete state.route.query.analyticsInstitution;delete state.route.query.analyticsReturn;delete state.route.query.analyticsTab;delete state.route.query.directoryReturn;
      history.replaceState(null,'',href(state.route.screen,state.route.query));await refreshPage(false,{forceShell:true});
    }catch(error){announce(error.message,true);}finally{setBusy(false);}
  };
  dialog.addEventListener('close',()=>{dialog.remove();if(previous?.isConnected)previous.focus();},{once:true});
}
export function discardForm(form){state.localEdits.delete(form.dataset.editKey);persistEdits();form.reset();markDirty();}
const api=()=>({state,command,request,href,announce,refreshPage,navigate,discardForm,confirm:confirmDialog,selectedAssessment,selectedConcern});
async function renderData(data,options={}){
  state.workspaceCleanup?.();state.workspaceCleanup=null;
  state.data=data;ensureShell(data);
  const renderSequence=state.sequence;
  const screen=document.getElementById('screen');screen.className=ABOUT[state.route.screen]?'about-content':'operational-content';
  if(ABOUT[state.route.screen]){
    const actorId=data.actor.id;await load('/api/bootstrap',{signal:controller.signal,commitIf:()=>renderSequence===state.sequence&&state.data.actor.id===actorId});if(renderSequence!==state.sequence)return;
    const out=state.route.screen==='scenarios'&&!DB.model.scenario_seeds?.length?{html:'<section class="panel"><h1>Scenarios</h1><p>No scenarios are available to this identity.</p></section>'}:ABOUT[state.route.screen].view(state.route.params||[],state.route.query);
    screen.innerHTML='<p class="about-context">Historical design context · Source-system connections described here remain planned or simulated.</p>'+out.html;out.after?.(screen);
    screen.querySelectorAll('a[href^="#/"]').forEach(a=>{
      const [path,qs]=a.getAttribute('href').slice(2).split('?'),query=Object.fromEntries(new URLSearchParams(qs||''));
      const reference=query.signal||query.sig?DB.by.Signal?.get(query.signal||query.sig):query.summary||query.s?DB.by.AISummary?.get(query.summary||query.s):query.finding||query.f?DB.by.Finding?.get(query.finding||query.f):null;
      const iid=path.split('/').find(value=>/^INS-\d+$/.test(value))||reference?.institution_id||query.institution||state.route.query.institution;
      a.href=href(path,{...query,institution:iid,group:iid!==state.route.query.institution?'':state.route.query.group||''});
    });
    if(state.route.screen==='scenarios'){const select=screen.querySelector('select[name=scen]');if(select)select.onchange=event=>{const seed=DB.model.scenario_seeds.find(s=>s.id===event.target.value);navigate(href('scenarios/'+event.target.value,{institution:seed?.institution_id||state.route.query.institution}));};}
  }else{
    screen.innerHTML=renderWorkspace(data,state.route,href);if(state.route.screen==='institution'||state.route.screen==='insights'||state.route.screen==='reply-review'||state.route.screen==='institution-analytics'||state.route.query.bankWorkspace==='1'&&!['institutions','operations','analytics','start','home','m1','capabilities'].includes(state.route.screen))screen.insertAdjacentHTML('afterbegin',institutionNavigation(data,state.route,href));if(/^#\/(analytics|institution-analytics)\?/.test(state.route.query.analyticsReturn||'')){const back=document.createElement('a');back.href=state.route.query.analyticsReturn;back.textContent='← Return to analytical investigation';back.className='analytics-return';screen.prepend(back);}state.workspaceCleanup=bindWorkspace(screen,api());bindSortable(screen);installEditTracking(screen);bindEvidence(screen,api());screen.querySelectorAll('.table-scroll').forEach(region=>{region.tabIndex=0;region.setAttribute('role','region');if(!region.hasAttribute('aria-label'))region.setAttribute('aria-label',region.closest('section')?.querySelector('h2')?.textContent||'Data table');});
  }
  document.getElementById('latest-comparison').innerHTML='';
  showEarlierDraftEdits(data);screen.dataset.screen=state.route.screen;screen.dataset.institution=state.route.query.institution;screen.dataset.assessment=selectedAssessment(data,state.route)?.id||'';
  await restoreEvidence(api());restoreView(options.view,options.formKey,options.savedMessage);if(state.busy)setBusy(true);
}
export async function refreshPage(reloadSession=false,options={}){
  const seq=++state.sequence;controller?.abort();controller=new AbortController();
  const view=Object.hasOwn(options,'view')?options.view:(state.data?snapshotView():null);
  const navigating=Boolean(state.data&&options.view===null),pendingScreen=document.getElementById('screen');
  let navigationFailed=false;
  if(navigating&&pendingScreen){pendingScreen.inert=true;pendingScreen.classList.add('workspace-pending');document.getElementById('workspace-loading')?.removeAttribute('hidden');document.getElementById('main')?.setAttribute('aria-busy','true');}
  if(!document.getElementById('screen'))app.innerHTML='<div class="loading" role="status">Loading supervisory workspace…</div>';
  try{
    if(!state.session||reloadSession)state.session=await request('/api/session',{signal:controller.signal});
    const query={...state.route.query,...(['analytics','institution-analytics'].includes(state.route.screen)?{analytics:'1'}:{}),...(['institutions','institution','insights','operations','reply-review'].includes(state.route.screen)?{hub:'1'}:{})};
    const data=await request(`/api/workspace?${new URLSearchParams(query)}`,{signal:controller.signal});if(seq!==state.sequence)return;
    if(state.route.query.resolvePrototypeContext==='1'){
      state.route.query.institution=data.institution.institution_id;delete state.route.query.resolvePrototypeContext;
      const path=[state.route.screen,...state.route.params].join('/');history.replaceState(null,'',`#/${path}?${new URLSearchParams(state.route.query)}`);
    }
    if(options.forceShell)app.replaceChildren();
    if(navigating)document.getElementById('notice')?.setAttribute('hidden','');
    if(navigating)document.getElementById('main')?.scrollTo(0,0);
    await renderData({...data,identities:state.session.identities},{...options,view});if(seq!==state.sequence)return;
    if(canonical(route(location.hash))===canonical(state.route))state.lastHash=location.hash;const pending=readStorage(pendingKey());state.pending=pending;
    if(pending){announce('A previous save has an uncertain outcome. Recover its original result before continuing.',true);showPendingRecovery(pending);}
    const activeRuns=[...list(data,'GenerationRun'),...list(data,'AssistantRun')].some(run=>['queued','running'].includes(run.status));
    if(activeRuns&&['w2','drafting','w6'].includes(state.route.screen))setTimeout(()=>{if(!state.dirty&&!state.busy&&seq===state.sequence)refreshPage();},1400);
    return true;
  }catch(error){
    if(error.name==='AbortError'||seq!==state.sequence)return false;
    if(document.getElementById('screen')){
      announce(error.message,true);
      if(navigating){
        navigationFailed=true;const notice=document.getElementById('notice'),note=document.createElement('p'),retry=document.createElement('button'),back=document.createElement('a');
        note.textContent='The requested workspace did not load. The previous snapshot is read only until you retry or return.';
        retry.type='button';retry.textContent='Retry requested workspace';retry.onclick=()=>refreshPage(false,{view:null});
        back.href=state.lastHash||'#/home';back.textContent='Return to previous workspace';back.className='text-action';notice.append(note,retry,back);
      }
      return false;
    }
    app.innerHTML=`<main class="standalone-error"><section class="panel"><h1>${error.status===403?'Access restricted':'Workspace unavailable'}</h1><p>${text(error.message)}</p><button type="button" id="retry">Try again</button><a href="#/home?institution=${state.session?.actor.institutions[0]||'INS-0007'}&period=2026Q3">Open permitted work</a></section></main>`;document.getElementById('retry').onclick=()=>refreshPage(true);return false;
  }finally{
    if(seq===state.sequence){const screen=document.getElementById('screen');if(screen){screen.inert=navigationFailed;screen.classList.toggle('workspace-pending',navigationFailed);}document.getElementById('workspace-loading')?.setAttribute('hidden','');document.getElementById('main')?.setAttribute('aria-busy',String(state.busy));}
  }
}
app.addEventListener('click',async event=>{if(event.defaultPrevented)return;const link=event.target.closest('a[href^="#/"]');if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;event.preventDefault();await navigate(link.getAttribute('href'));});
window.addEventListener('hashchange',async()=>{
  if(!(await resolveDirty('switch views'))){history.replaceState(null,'',state.lastHash);return;}
  state.route=route();await refreshPage(false,{view:null});document.querySelector('.sidenav')?.classList.remove('nav-open');
});
window.addEventListener('workspace:sort',event=>{Object.assign(state.route.query,event.detail);const hash=href(state.route.screen,state.route.query);history.replaceState(null,'',hash);state.lastHash=hash;});
window.addEventListener('beforeunload',event=>{if(state.dirty||state.busy){event.preventDefault();event.returnValue='';}});
state.route=route();refreshPage();
