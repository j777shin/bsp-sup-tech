import { load, DB } from './data.js';
import { esc } from './ui.js';
import { renderWorkspace, bindWorkspace } from './workspace.js';
import * as overview from './screens/home.js';
import * as flow from './screens/flow.js';
import * as coverage from './screens/coverage.js';
import * as scenarios from './screens/scenarios.js';

const ABOUT = { overview, flow, coverage, scenarios };
const NAV = [
  ['home', 'My work', '◎'], ['w1', 'Institutions', '▤'], ['w3', 'Concerns', '◉'],
  ['w2', 'Assessments & reviews', '▦'], ['w6', 'Actions & follow-up', '▣'], ['m1', 'Management', '◫'],
];
export const state = { data: null, session: null, route: null, busy: false, pending: null, localEdits: new Map(), dirty: false, lastHash: '', sequence: 0 };
let controller;
const app = document.getElementById('app');
export function href(screen, extra = {}) {
  const q = { institution: state.route?.query.institution || 'INS-0007', period: state.route?.query.period || '2026Q3', group: state.route?.query.group || '', ...extra };
  for (const k of ['concern', 'assessment']) if (!(k in extra) && state.route?.query[k]) q[k] = state.route.query[k];
  return `#/${screen}?${new URLSearchParams(Object.entries(q).filter(([,v]) => v))}`;
}
function route() {
  const [path, query] = location.hash.replace(/^#\/?/, '').split('?');
  const [screen = 'home', ...params] = (path || 'home').split('/');
  const institution = params.find(value=>/^INS-\d+$/.test(value));
  const q = Object.fromEntries(new URLSearchParams(query || ''));
  return { screen, params, query: { institution: institution || q.institution || state.route?.query.institution || 'INS-0007', period: q.period || state.route?.query.period || '2026Q3', ...q } };
}
export async function request(url, options = {}) {
  const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...options });
  const content = response.headers.get('content-type') || '';
  const data = content.includes('json') ? await response.json() : await response.text();
  if (!response.ok) { const e = new Error(data.message || data.error?.message || data.error || `Request failed (${response.status})`); e.code = data.code || data.error?.code; e.status = response.status; throw e; }
  return data;
}
export function announce(message, error = false) {
  const el = document.getElementById('notice');
  if (el) { el.className = `notice ${error ? 'notice-error' : 'notice-success'}`; el.innerHTML = `${esc(message)}${error ? ' <button type="button" id="refresh-conflict">Load latest alongside my edits</button>' : ''}`; el.hidden = false; }
  const refresh = document.getElementById('refresh-conflict');
  if (refresh) refresh.onclick = async () => {
    try { const latest = await request(`/api/workspace?${new URLSearchParams(state.route.query)}`); document.getElementById('latest-comparison').innerHTML = `<details open class="panel"><summary>Latest server record — your text is preserved above</summary><pre>${esc(JSON.stringify(latest.resources, null, 2))}</pre><p>Copy any text you need before reloading.</p><button id="discard-and-refresh">Discard local edits and reload</button></details>`; document.getElementById('discard-and-refresh').onclick = () => { state.dirty = false; state.localEdits.clear(); refreshPage(); }; } catch (e) { announce(e.message, true); }
  };
}
function setBusy(value) {
  state.busy=value;
  document.getElementById('main')?.setAttribute('aria-busy',String(value));
  document.querySelectorAll('#identity,#institution,#group,#period,#screen form button[type=submit],#screen form button:not([type]),#commit-import').forEach(control=>control.disabled=value);
}
export async function command(commandName, resource, payload = {}, form = null, createId = null) {
  if (state.busy) return null;
  setBusy(true);
  const notice = document.getElementById('notice'); if(notice)notice.hidden=true;
  document.getElementById('main')?.setAttribute('aria-busy','true');
  const logical = JSON.stringify({ command: commandName, institutionId: state.route.query.institution, resourceId:resource?.id||null,payload });
  const pendingKey = `bsp:pending:${state.data.actor.id}:${state.route.query.institution}`;
  let recovered; try { recovered = JSON.parse(sessionStorage.getItem(pendingKey)); } catch {}
  const previous = state.pending || recovered;
  if (previous && previous.logical !== logical) { setBusy(false); announce('A previous save has an uncertain outcome. Recover that command before starting a different save.',true); showPendingRecovery(previous); return null; }
  const id = resource?.id || (previous?.logical === logical ? previous.resourceId : null) || createId || `CMD-${crypto.randomUUID()}`;
  const body = { command: commandName, resourceId: id, institutionId: state.route.query.institution, payload };
  const serialized = JSON.stringify(body);
  const existing = previous;
  const pending = existing?.body === serialized ? existing : { body: serialized, logical, resourceId: id, key: crypto.randomUUID(), revision: state.localEdits.get(form?.dataset.editKey)?.revision ?? resource?.revision ?? 0, editKey: form?.dataset.editKey };
  sessionStorage.setItem(pendingKey, JSON.stringify(pending));
  state.pending = pending;
  const buttons = [...document.querySelectorAll('#screen form button[type=submit], #screen form button:not([type]), #commit-import')];
  buttons.forEach(b => b.disabled = true);
  try {
    const result = await request('/api/command', { method: 'POST', headers: { 'Content-Type': 'application/json', 'If-Match': `"${pending.revision}"`, 'Idempotency-Key': pending.key }, body: serialized });
    state.pending = null; sessionStorage.removeItem(pendingKey);
    if (form?.dataset.editKey) state.localEdits.delete(form.dataset.editKey);
    const saved = result.result || result;
    for (const edit of state.localEdits.values()) if (resource && edit.resourceId === resource.id && saved.id === resource.id) edit.revision = saved.revision;
    state.dirty = state.localEdits.size > 0;
    await refreshPage(); announce('Saved. The supervisory record has been updated.');
    return result;
  } catch (e) {
    if (e.status) { state.pending = null; sessionStorage.removeItem(pendingKey); }
    announce(e.status === 412 ? 'Another session changed this record. Your edits are preserved. Load the latest record to compare before saving again.' : e.status ? e.message : 'The save outcome is uncertain. Your text is preserved. Retry the same action to recover its original result safely.', true);
    if (!e.status) showPendingRecovery(pending);
    return null;
  } finally { setBusy(false); }
}
function showPendingRecovery(pending) {
  const notice = document.getElementById('notice'); if (!notice) return;
  const button = document.createElement('button'); button.type='button';button.textContent='Recover original save';notice.append(button);
  button.onclick = async () => {
    if(state.busy)return;
    setBusy(true);button.disabled = true;
    try {
      await request('/api/command',{method:'POST',headers:{'Content-Type':'application/json','If-Match':`"${pending.revision}"`,'Idempotency-Key':pending.key},body:pending.body});
      sessionStorage.removeItem(`bsp:pending:${state.data.actor.id}:${state.route.query.institution}`);state.pending=null;
      if(pending.editKey)state.localEdits.delete(pending.editKey);state.dirty=state.localEdits.size>0;
      await refreshPage();announce('The original save was recovered. Its server-confirmed result is shown.');
    } catch(error) {
      if(error.status) {sessionStorage.removeItem(`bsp:pending:${state.data.actor.id}:${state.route.query.institution}`);state.pending=null;}
      announce(error.message,true);if(!error.status)showPendingRecovery(pending);
    } finally {setBusy(false);button.disabled=false;}
  };
}
function activeScreen(screen) { return ({ w4: 'w1', w7: 'w1', w5: 'w2', w8: 'w2', c1: 'm1' })[screen] || screen; }
function shell() {
  const { data, session } = state;
  const actor = data.actor || session.actor;
  const identities = session.identities || [];
  const active = activeScreen(state.route.screen);
  app.innerHTML = `<a class="skip-link" href="#main">Skip to main content</a>
    <header class="topbar"><button type="button" id="nav-toggle" aria-label="Toggle navigation" aria-expanded="false">☰</button><a class="brand" href="${href('home')}"><span class="brand-mark" aria-hidden="true">BSP</span><span>Supervisory workspace<small>Continuous supervision</small></span></a><div class="top-meta"><span class="demo-tag">Synthetic data</span><label class="identity-control">Local demo identity<select id="identity">${identities.map(i => `<option value="${esc(i.id)}" ${actor.id === i.id ? 'selected' : ''}>${esc(i.name || i.id)} · ${esc(i.role)}</option>`).join('')}</select></label></div></header>
    <nav class="sidenav" aria-label="Primary navigation"><div class="nav-label">WORKSPACE</div>${NAV.map(([id, label, icon]) => `<a href="${href(id)}" class="${active === id ? 'active' : ''}" ${active === id ? 'aria-current="page"' : ''}><span class="nav-icon" aria-hidden="true">${icon}</span><span>${label}</span></a>`).join('')}<div class="nav-label about-label">ABOUT</div>${[['overview','Platform overview'],['flow','Data & architecture'],['coverage','Capability coverage'],['scenarios','Demo scenarios']].map(([id,label]) => `<a href="${href(id)}" class="${state.route.screen === id ? 'active' : ''}">${label}</a>`).join('')}<div class="nav-footer"><b>Local demonstration</b><p>Fictional institutions. Configurable policies await BSP validation.</p><span class="small">Scenario date · 14 Dec 2026</span></div></nav>
    <main id="main" tabindex="-1"><div class="contextbar">${data.groups?.length?`<label class="group-context">Group<select id="group"><option value="">All permitted institutions</option>${data.groups.map(g=>`<option value="${esc(g.group_id)}" ${state.route.query.group===g.group_id?'selected':''}>${esc(g.name)}</option>`).join('')}</select></label>`:''}<label>Institution<select id="institution">${data.institutions.map(i => `<option value="${esc(i.institution_id)}" ${i.institution_id === state.route.query.institution ? 'selected' : ''}>${esc(i.name)}</option>`).join('')}</select></label><label>Reporting period<select id="period">${['2026Q3','2026Q2'].map(p => `<option ${p === state.route.query.period ? 'selected' : ''}>${p}</option>`).join('')}</select></label><span class="context-type">${esc((data.institution.institution_type || '').replaceAll('_',' '))}<br><span class="small muted">${esc(data.institution.institution_id)} · Subsector ${esc(data.institution.sub_sector)}</span></span></div>${data.group?`<p class="group-coverage small muted">Group context · ${esc(data.group.name)} · ${esc(data.groupCoverage?.authorizedMembers)} permitted member(s). Judgments remain institution-specific.</p>`:''}<div id="notice" role="status" aria-live="polite" hidden></div><div id="screen"></div><div id="latest-comparison"></div><footer class="workspace-footer">Persistent local record · Synthetic data · Demo authority rules awaiting validation</footer></main><div id="evidence-host"></div>`;
  document.querySelector('.skip-link').onclick = event => {event.preventDefault();document.getElementById('main').focus();};
  document.getElementById('nav-toggle').onclick = e => { const open = document.querySelector('.sidenav').classList.toggle('nav-open'); e.currentTarget.setAttribute('aria-expanded', String(open)); };
  const groupControl=document.getElementById('group');if(groupControl)groupControl.onchange=async event=>{const groupId=event.target.value;const member=(data.allPermittedInstitutions||data.institutions).find(i=>i.group_id===groupId);const target=href(state.route.screen,{group:groupId,institution:groupId?(member?.institution_id||state.route.query.institution):state.route.query.institution,concern:'',assessment:''});if(!(await navigate(target)))event.target.value=state.route.query.group||'';};
  document.getElementById('institution').onchange = async e => {const control=e.target;if(!(await navigate(href(state.route.screen,{institution:control.value,concern:'',assessment:''}))))control.value=state.route.query.institution;};
  document.getElementById('period').onchange = async e => {const control=e.target;if(!(await navigate(href(state.route.screen,{period:control.value,concern:'',assessment:''}))))control.value=state.route.query.period;};
  document.getElementById('identity').onchange = async e => {
    if (!(await canLeave())) { e.target.value = actor.id; return; }
    e.target.disabled = true;
    try { const session=await request('/api/session', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ identity: e.target.value }) }); state.localEdits.clear(); state.data=null;state.session=session.actor?session:await request('/api/session');if(!state.session.actor.institutions.includes(state.route.query.institution)){state.route.query={institution:state.session.actor.institutions[0],period:state.route.query.period};history.replaceState(null,'',href(state.route.screen));} await refreshPage(); } catch (err) { announce(err.message, true); if(e.target.isConnected)e.target.disabled=false; }
  };
  document.querySelectorAll('a[href^="#/"]').forEach(a => a.onclick = async e => { if (state.busy||state.dirty) { e.preventDefault(); await navigate(a.getAttribute('href')); } });
}
export async function canLeave() {
  if(state.busy){announce('A save is in progress. Wait for its confirmed outcome before leaving.');return false;}
  if (!state.dirty) return true;
  const previousFocus=document.activeElement;
  const d = document.createElement('dialog'); d.className = 'confirm-dialog';
  d.innerHTML = '<form method="dialog"><h2>Unsaved changes</h2><p>Your current text has not been saved. Stay to finish your work, or discard it before leaving.</p><div class="actions"><button value="stay" autofocus>Keep editing</button><button value="leave">Discard and leave</button></div></form>';
  d.addEventListener('keydown',event=>{
    if(event.key!=='Tab')return;
    const controls=[...d.querySelectorAll('button,input,select,textarea,a[href],[tabindex]')].filter(el=>!el.disabled&&el.tabIndex>=0);
    const first=controls[0],last=controls.at(-1);
    if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}
    else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}
  });
  document.body.append(d); d.showModal();
  const answer = await new Promise(resolve => d.addEventListener('close', () => resolve(d.returnValue === 'leave'), { once: true }));
  d.remove();if(previousFocus?.isConnected)previousFocus.focus(); if (answer) { state.dirty = false; state.localEdits.clear(); } return answer;
}
export async function navigate(hash) { if (await canLeave()) { location.hash = hash; return true; } return false; }
export async function refreshPage(reloadSession = false) {
  const seq = ++state.sequence;
  controller?.abort(); controller = new AbortController();
  if (!state.route) state.route = route();
  if (!state.data) app.innerHTML = '<div class="loading" role="status"><span class="loading-mark"></span>Loading your supervisory workspace…</div>';
  try {
    if (!state.session || reloadSession) state.session = await request('/api/session', { signal: controller.signal });
    const data = await request(`/api/workspace?${new URLSearchParams(state.route.query)}`, { signal: controller.signal });
    if (seq !== state.sequence) return;
    state.data = data; state.lastHash = location.hash; shell();
    let pending;try{pending=JSON.parse(sessionStorage.getItem(`bsp:pending:${data.actor.id}:${state.route.query.institution}`));}catch{}
    state.pending=pending||null;
    if(pending){state.pending=pending;announce('A previous save has an uncertain outcome. Recover the original command before continuing.',true);showPendingRecovery(pending);}
    const screen = document.getElementById('screen');
    if (ABOUT[state.route.screen]) {
      await load('/api/bootstrap');
      if (seq !== state.sequence) return;
      screen.innerHTML = '<div class="notice">About this demonstration · Source-system connections described here are planned or simulated.</div>';
      const out = state.route.screen==='scenarios' && !DB.model.scenario_seeds?.length ? {html:'<section class="panel"><h1>Demo scenarios</h1><p>No demonstration scenarios are available to this identity.</p></section>'} : ABOUT[state.route.screen].view(state.route.params || [], state.route.query); screen.insertAdjacentHTML('beforeend', out.html); out.after?.(screen);
      screen.querySelectorAll('a[href^="#/"]').forEach(a=>{const [path,qs]=a.getAttribute('href').slice(2).split('?');const query=Object.fromEntries(new URLSearchParams(qs||''));const pathInstitution=path.split('/').find(value=>/^INS-\d+$/.test(value));a.href=href(path,{...query,institution:pathInstitution||state.route.query.institution});});
      if(state.route.screen==='scenarios'){const select=screen.querySelector('select[name=scen]');if(select)select.onchange=event=>{const seed=DB.model.scenario_seeds.find(s=>s.id===event.target.value);navigate(href('scenarios/'+event.target.value,{institution:seed?.institution_id||state.route.query.institution}));};}
    } else {
      screen.innerHTML = renderWorkspace(state.data, state.route, href);
      bindWorkspace(screen, { state, command, request, href, announce, refreshPage });
      screen.querySelectorAll('a[href^="#"]:not([href^="#/"])').forEach(a=>a.onclick=event=>{const target=document.getElementById(a.getAttribute('href').slice(1));if(target){event.preventDefault();target.scrollIntoView({block:'start'});}});
      if (state.route.screen === 'w8' && (data.resources.GenerationRun || []).some(r => ['queued','running'].includes(r.status))) { const currentSequence = state.sequence; setTimeout(() => { if (!state.dirty && !state.busy && state.sequence === currentSequence && state.route.screen === 'w8') refreshPage(); }, 1500); }
      screen.querySelectorAll('form[data-form]').forEach(form => {
        const type = form.dataset.form;
        const assessment = (data.resources.Assessment || [])[0];
        const resourceId = ['section','review-carried','assessment-submit','assessment-start','assessment-review','assessment-withdraw','ai-adopt'].includes(type) ? assessment?.id : form.dataset.id;
        const resource = Object.values(data.resources).flat().find(r => r.id === resourceId);
        const key = JSON.stringify([data.actor.id,state.route.query.institution,state.route.query.period,state.route.screen,type,form.dataset.id,form.dataset.response,form.dataset.commitment,form.dataset.review]);
        form.dataset.editKey = key;
        const edit = state.localEdits.get(key);
        if (edit) {
          for (const control of form.elements) {
            if (!control.name) continue;
            const values = edit.entries.filter(([k]) => k === control.name).map(([,v]) => v);
            if (control.type === 'checkbox' || control.type === 'radio') control.checked = values.includes(control.value);
            else control.value = values[0] ?? '';
          }
          const details = form.closest('details'); if(details)details.open=true;
          const note = document.createElement('p'); note.className = 'unsaved-note'; note.textContent = 'Your unsaved text has been preserved.'; form.prepend(note);
        }
        const capture = () => { state.localEdits.set(key,{ entries:[...new FormData(form).entries()], resourceId, revision:edit?.revision ?? resource?.revision ?? 0 }); state.dirty = true; };
        form.addEventListener('input', capture); form.addEventListener('change', capture);
      });
      if(state.busy)setBusy(true);
    }
  } catch (e) {
    if (e.name === 'AbortError' || seq !== state.sequence) return;
    app.innerHTML = `<main class="standalone-error"><div class="panel"><span class="eyebrow">${e.status === 403 ? 'Access restricted' : 'Workspace unavailable'}</span><h1>${e.status === 403 ? 'This identity cannot open this institution' : 'We couldn’t load your workspace'}</h1><p>${esc(e.message)}</p><button id="retry">Try again</button><a class="btn" href="#/home?institution=INS-0007&period=2026Q3">Open the review fixture</a><button id="switch-officer">Use officer demo identity</button></div></main>`;
    document.getElementById('retry').onclick = () => refreshPage(true);
    document.getElementById('switch-officer').onclick = async () => { await request('/api/session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({identity:'officer'})}); state.route=route(); await refreshPage(true); };
  }
}
window.addEventListener('hashchange', async () => {
  if ((state.busy||state.dirty) && !(await canLeave())) { history.replaceState(null, '', state.lastHash); return; }
  state.route = route(); state.data = null; state.pending = null; await refreshPage();
});
window.addEventListener('beforeunload', e => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });
state.route = route(); refreshPage();
