/** Shared operational display components. Internal domain values stay unchanged. */
export { esc } from './ui.js';
import { esc } from './ui.js';
export const text = value => esc(value == null || value === '' ? '—' : value);
export const list = (data, kind) => data.resources?.[kind] || [];
export const find = (data, kind, id) => list(data, kind).find(row => row.id === id);
export function selectedAssessment(data, route) {
  const id = route?.query?.assessment || data.selectedAssessmentId;
  if (id) return find(data, 'Assessment', id) || null;
  const candidates = list(data, 'Assessment').filter(a => !route?.query?.concern || a.concernId === route.query.concern);
  return candidates.length === 1 ? candidates[0] : null;
}
export function selectedConcern(data, route) {
  const id = route?.query?.concern || data.selectedConcernId;
  if (id) return find(data, 'Concern', id) || null;
  const assessment = selectedAssessment(data, route);
  return assessment ? find(data, 'Concern', assessment.concernId) : null;
}
export const LABELS = {
  carried_forward_pending:'Carried forward · review needed', not_assessed:'Not assessed', evidence_missing:'Evidence missing', carried_forward_reviewed:'Carried forward · reviewed', updated:'Updated', not_applicable:'Not applicable',
  investigating:'Open', monitoring:'Monitoring', dismissed:'Dismissed', closed:'Closed', reopened:'Reopened', open:'Open', editable:'Draft', draft:'Draft', submitted:'Submitted', in_review:'Awaiting review', pending:'Awaiting review', approved:'Approved', returned:'Returned for revision', withdrawn:'Withdrawn',
  proposed:'Proposed', authorized:'Authorized', awaiting_response:'Awaiting response', awaiting_assessment:'Awaiting assessment', awaiting_closure:'Awaiting closure', under_follow_up:'Follow-up', escalated:'Escalated', institution_reported_complete:'Reported complete', under_verification:'Under verification', verified_complete:'Verified complete', awaiting_acceptance:'Awaiting acceptance', accepted:'Accepted', no_longer_overdue:'No longer overdue',
  verified:'Verified', unverified:'Unverified', incomplete:'Incomplete', published:'Published', missing:'Missing', invalid:'Invalid', derived:'Calculated', superseded:'Superseded',
  low:'Low', moderate:'Moderate', above_average:'Above average', high:'High', medium:'Medium', strong:'Strong', acceptable:'Acceptable', needs_improvement:'Needs improvement', weak:'Weak', adequate:'Adequate', critical:'Critical',
  DATA_UNAVAILABLE:'Data unavailable', AMBIGUOUS_RULE:'Rule needs clarification', NO_RULE:'No applicable rule', within_range:'Within range', watch:'Watch', breach:'Threshold breached',
  queued:'Queued', running:'Preparing draft', succeeded:'Ready for review', failed:'Failed', cancelled:'Cancelled',
  officer:'Officer', reviewer:'Reviewer', simulated:'Simulated', recorded:'Recorded dispatch', Working:'Working', Simulated:'Simulated', Planned:'Planned', Disabled:'Unavailable',
  ram:'Risk assessment', support:'Institutional support', overlay:'Supervisory overlay', continuing_offsite:'Continuing offsite supervision',
  credit:'Credit', market:'Market', operational:'Operational', conduct:'Conduct', money_laundering:'Money laundering',
  thrift_bank:'Thrift bank', rural_bank:'Rural bank', universal_commercial_bank:'Universal / commercial bank', cooperative_bank:'Cooperative bank', digital_bank:'Digital bank',
  individual:'Individual', consolidated:'Consolidated', all:'All institutions', sub_sector:'Subsector', group:'Financial group', peer_group:'Peer group', institution:'Institution',
  threshold:'Threshold signal', sfi_pulse:'SFI Pulse', idea:'IDEA',
};
export const label = value => text(LABELS[value] || (value == null ? 'Unset' : String(value).replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())));
export function status(value, domain = 'workflow') {
  const tone = ['high','critical','breach','failed','invalid'].includes(value) ? 'danger' : ['watch','medium','evidence_missing','incomplete','returned','institution_reported_complete'].includes(value) ? 'warning' : ['approved','verified','verified_complete','accepted','succeeded','closed'].includes(value) ? 'positive' : 'neutral';
  return `<span class="status status-${tone} status-${esc(domain)}">${label(value)}</span>`;
}
export function date(value) {
  if (!value) return 'Unset';
  const sourceDate=/^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?$/.test(value);
  const parsed = new Date(sourceDate ? value.slice(0,10)+'T12:00:00Z' : value);
  return Number.isNaN(parsed.getTime()) ? 'Unset' : new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',timeZone:'Asia/Manila'}).format(parsed);
}
export function dateTime(value) {
  if (!value) return 'Unset';
  if(/^\d{4}-\d{2}-\d{2}$/.test(value))return date(value)+' · source date';
  const sourceTime=/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(value);
  const parsed=new Date(sourceTime?value+'Z':value);
  return Number.isNaN(parsed.getTime())?'Unset':new Intl.DateTimeFormat('en-GB',{day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'UTC'}).format(parsed)+(sourceTime?' · source time (zone not recorded)':' UTC');
}
export const periodLabel = value => { const match=/^(\d{4})Q([1-4])$/.exec(value||'');return match?`Q${match[2]} ${match[1]}`:value||'All periods'; };
export function person(data,id) {
  const item=(data.identities||data.directory||[]).find(p=>p.id===id);
  const known={officer:'Lara Santos',reviewer:'Teresa Villanueva',restricted:'Restricted officer','synthetic-fixture':'Scenario history','synthetic-seed':'Scenario setup','overdue-worker':'Follow-up evaluation','generation-worker':'Drafting service'};
  return text((item?.name||known[id]||'Unassigned').replace(/ \(demo\)$/,''));
}
export function icon(name, size=20) {return `<svg class="icon" width="${size}" height="${size}" aria-hidden="true" focusable="false"><use href="/app/assets/icons/sprite.svg#${esc(name)}"></use></svg>`;}
export const options = (values, selected='') => values.map(v=>{const [value,title]=Array.isArray(v)?v:[v,LABELS[v]||v];return `<option value="${esc(value)}" ${String(value)===String(selected)?'selected':''}>${text(title)}</option>`;}).join('');
export const field = (name,title,value='',type='text',required=true) => `<label>${text(title)}<input name="${esc(name)}" type="${esc(type)}" value="${esc(value??'')}" ${required?'required':''}></label>`;
export const area = (name,title,value='',required=true) => `<label>${text(title)}<textarea name="${esc(name)}" ${required?'required':''}>${esc(value??'')}</textarea></label>`;
export const reason = (title='Rationale') => area('reason',title);
export const submit = title => `<button type="submit" class="primary">${text(title)}</button>`;
export const empty = (message,action='') => `<div class="empty-state">${icon('inbox',28)}<p>${text(message)}</p>${action}</div>`;
export const section = (title,body,subtitle='') => `<section class="panel"><div class="section-heading"><h2>${title}</h2>${subtitle?`<span class="muted small">${subtitle}</span>`:''}</div>${body}</section>`;
export function head(data,title,description='',action='') {return `<header class="page-heading"><div><h1>${text(title)}</h1>${description?`<p>${text(description)}</p>`:''}</div>${action}</header>`;}
export const table = (headers,rows,{empty:emptyText='No records match these filters.',className='',caption=''}={}) => rows.length?`<div class="table-scroll" tabindex="0" role="region" aria-label="${esc(caption||'Data table')}"><table class="${esc(className)}">${caption?`<caption class="visually-hidden">${text(caption)}</caption>`:''}<thead><tr>${headers.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:empty(emptyText);
export function asOf(data) {return `<span class="as-of">As of ${date(data.clock?.businessDate)} · Scenario date</span>`;}
export function versionDetails(value, title='Version details') {return `<details class="technical-details"><summary>${text(title)}</summary><dl class="metadata">${Object.entries(value||{}).map(([key,val])=>`<dt>${text(key)}</dt><dd class="break mono">${text(typeof val==='object'?JSON.stringify(val):val)}</dd>`).join('')}</dl></details>`;}
export function resourceForm(form,resource,save) {form.dataset.resourceId=resource?.id||form.dataset.resourceId||'';form.save=save;form.onsubmit=async event=>{event.preventDefault();return save(event.submitter);};}
export function bindForms(root,handler) {root.querySelectorAll('form[data-form]').forEach(form=>resourceForm(form,null,()=>handler(form,new FormData(form))));}
export function trapDialog(dialog) {
  dialog.addEventListener('keydown',event=>{
    if(event.key!=='Tab')return;
    const controls=[...dialog.querySelectorAll('button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),a[href],[tabindex="0"]')].filter(el=>el.getClientRects().length);
    const first=controls[0],last=controls.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}
  });
}
export async function confirmDialog({title='Confirm',message='',confirmLabel='Confirm',danger=false}={}) {
  const previous=document.activeElement,dialog=document.createElement('dialog');dialog.className='confirm-dialog';
  dialog.innerHTML=`<form method="dialog"><h2>${text(title)}</h2><p>${text(message)}</p><div class="actions"><button value="cancel" autofocus>Cancel</button><button value="confirm" class="${danger?'danger':'primary'}">${text(confirmLabel)}</button></div></form>`;
  trapDialog(dialog);document.body.append(dialog);dialog.showModal();
  const result=await new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue==='confirm'),{once:true}));dialog.remove();if(previous?.isConnected)previous.focus();return result;
}
/** Filtering never mutates records; all table sort controls have actual behavior. */
export function bindSortable(root) {
  root.querySelectorAll('table[data-sortable]').forEach(table=>{
    const parsed=new URLSearchParams(location.hash.split('?')[1]||'');
    function sort(index,ascending){
      const body=table.tBodies[0];
      if(!body)return;
      table.querySelectorAll('thead th').forEach((th,i)=>i===index?th.setAttribute('aria-sort',ascending?'ascending':'descending'):th.removeAttribute('aria-sort'));
      const value=cell=>cell.querySelector('[data-date]')?.dataset.date||cell.textContent;
      [...body.rows].sort((a,b)=>value(a.cells[index]).localeCompare(value(b.cells[index]),undefined,{numeric:true})*(ascending?1:-1)).forEach(row=>body.append(row));
    }
    table.querySelectorAll('thead th[data-sort]').forEach((heading,index)=>{
      if(heading.dataset.sortBound)return;heading.dataset.sortBound='true';
      const button=document.createElement('button');button.type='button';button.className='sort-button';button.innerHTML=heading.innerHTML+icon('chevron',14);heading.replaceChildren(button);
      button.onclick=()=>{const ascending=heading.getAttribute('aria-sort')!=='ascending';sort(index,ascending);window.dispatchEvent(new CustomEvent('workspace:sort',{detail:{sortColumn:index,sortDirection:ascending?'ascending':'descending'}}));};
    });
    const index=Number(parsed.get('sortColumn'));
    if(parsed.has('sortColumn')&&Number.isInteger(index)&&index>=0&&index<table.tHead.rows[0].cells.length)sort(index,parsed.get('sortDirection')!=='descending');
  });
}
