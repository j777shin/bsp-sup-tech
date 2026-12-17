'use strict';
/* Case workspace: one concern followed from signal to approved RAM, laid out like the main
   prototype (context bar, breadcrumbs, page heading, stage tracker, record tabs, panels).
   Plain DOM, no framework. Every string from the record is inserted as text, never as HTML. */

const DEFAULT = '#/home';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DIGITS = { roa: 2, nim: 2, npl_coverage: 0, liquid_assets_to_deposits: 0, loans_to_deposits: 0, cost_to_income: 0 };
const STATUS = {
  resolved: ['Resolved', 'status-positive'], partly_resolved: ['Partly resolved', 'status-warning'],
  unresolved: ['Unresolved', 'status-danger'], cannot_judge: ['Cannot judge', 'status-quality'],
  unchecked: ['Not checked', 'status-neutral'],
};
const OUTCOME = { BLOCKED: 'Blocked', OPEN_ITEMS: 'Open items', ALL_RESOLVED: 'All resolved', FAILED: 'Check failed' };
const ROUND_STATUS = {
  awaiting_check: 'awaiting the check', blocked: 'blocked', open_items: 'open items', all_resolved: 'all resolved',
  reopened: 'reopened', check_failed: 'check failed', with_preparer: 'with the preparer', returned: 'returned',
  approved: 'approved',
};
const MATCH = {
  answered: ['Answered', 'status-positive'], partly: ['Partly answered', 'status-warning'],
  deferred: ['Deferred', 'status-warning'], missing: ['Missing', 'status-danger'],
};
const FIELDS = {
  inherentRisk: 'Inherent risk', qrm: 'Quality of risk management', netRisk: 'Net risk', writeUp: 'Write-up',
  'notebooks/inherentRisk': 'Inherent-risk narrative', 'notebooks/qrm': 'QRM narrative',
  ilsWriteUps: 'Support write-up', 'x_prototype/ilsCitations': 'Support citations', overallIlsOverride: 'Support override',
  institutionalSupport: 'Support rating', assessmentRecords: 'Findings',
};
const AREAS = { credit: 'Credit', operational: 'Operational', 'market-conduct': 'Market conduct', market: 'Market',
  liquidity: 'Liquidity', irrbb: 'IRRBB', 'bank-wide': 'Bank-wide (MLTFPF)' };
const CASE_TABS = [['signal', 'Signal'], ['request', 'Request and reply'], ['review', 'RAM review'],
  ['approval', 'Approval'], ['action', 'Action'], ['verify', 'Verify'], ['close', 'Close'], ['record', 'Case record']];
const ACTION_STATUS = {
  draft: ['Draft', 'status-neutral'], submitted: ['Awaiting authorisation', 'status-warning'],
  returned: ['Returned to the drafter', 'status-quality'], issued: ['Issued', 'status-positive'],
};
const OBLIGATION_STATUS = {
  open: ['Awaiting proof', 'status-neutral'], proof_received: ['Proof received', 'status-warning'],
  satisfied: ['Satisfied', 'status-positive'], correction_requested: ['Correction requested', 'status-quality'],
};
const AGENT_STATUS = {
  adequate: ['Adequate', 'status-positive'], inadequate: ['Inadequate', 'status-danger'], overdue: ['Overdue', 'status-danger'],
  awaiting: ['Awaiting proof', 'status-neutral'], cannot_judge: ['Cannot judge', 'status-warning'],
};
const PM_OUTCOME = { ALL_ADEQUATE: 'All adequate', GAPS: 'Gaps found', AWAITING: 'Some proof outstanding',
  BLOCKED: 'Some proof could not be read', FAILED: 'Check failed' };
const SUPPORT = ['Earnings', 'Capital', 'Liquidity', 'Governance'];
const SPRITE = '/assets/icons/sprite.svg';

const state = {
  user: localStorage.getItem('demoUser') || 'U-TERESA',
  session: null, notices: [], work: [], caseView: null, roundView: null, asmView: null,
  selected: null, reviewView: 'comments', openCits: new Set(), draft: {}, matchForm: null,
  returnForm: null, approveForm: {}, busy: false, error: null,
};

/* ---------- helpers ---------- */
function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'value') node.value = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return node;
}

function icon(name, size = 20) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  for (const [k, v] of Object.entries({ class: 'icon', width: size, height: size, 'aria-hidden': 'true', focusable: 'false' })) svg.setAttribute(k, v);
  const use = document.createElementNS(ns, 'use');
  use.setAttribute('href', `${SPRITE}#${name}`);
  svg.append(use);
  return svg;
}

function when(ts) {
  if (!ts) return '';
  const [d, t] = ts.split('T');
  const [y, m, day] = d.split('-');
  return `${Number(day)} ${MONTHS[Number(m) - 1]} ${y}` + (t ? `, ${t.slice(0, 5)}` : '');
}
const day = ts => when(ts).replace(/, \d\d:\d\d$/, '');
const quarter = p => (p ? `Q${p.slice(-1)} ${p.slice(0, 4)}` : '');
const vname = id => (id ? id.split('-').pop() : '');
const pct = (ind, v) => (v === null || v === undefined ? 'n/a' : `${(v * 100).toFixed(DIGITS[ind] ?? 1)}%`);
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
/* " (Lara)" after a role label, or nothing when the holders are named by that role. */
const holders = ({ label, names }) => {
  const shown = names.filter(n => n.toLowerCase() !== label.toLowerCase());
  return shown.length ? ` (${shown.join(', ')})` : '';
};
const nameOf = id => state.session?.users.find(u => u.id === id)?.name || (id || '').replace(/^U-/, '');
const key = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);

async function api(method, path, body, headers) {
  const res = await fetch(path, {
    method,
    headers: { 'X-Demo-User': state.user, ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(method === 'POST' ? { 'Idempotency-Key': key() } : {}), ...(headers || {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (data.error?.code === 'SESSION_EXPIRED') location.reload();
  if (!res.ok) throw Object.assign(new Error(data.error?.message || 'The server refused the request.'), data.error || {});
  return data;
}

/* Run a command, then reload. A refusal shows where the user acted (onError), else above the page. */
async function command(fn, onError) {
  if (state.busy) return;
  state.busy = true;
  state.error = null;
  render();
  try {
    await fn();
    state.busy = false;
    await load();
  } catch (e) {
    state.busy = false;
    if (onError) onError(e.message); else state.error = e.message;
    render();
  }
}

function pill(status) {
  const [text, cls] = STATUS[status || 'unchecked'];
  return el('span', { class: `status ${cls}` }, text);
}

function decisionPill(d) {
  if (!d) return el('span', { class: 'muted small' }, 'Not decided');
  return el('span', { class: `status ${d.decision === 'close' ? 'status-neutral' : 'status-quality'}` },
    d.decision === 'close' ? 'Closed' : 'Kept open', d.overrulesAgent ? ' · overruled' : '');
}

function route() {
  const parts = location.hash.replace(/^#\/?/, '').split('/').map(decodeURIComponent);
  if (parts[0] === 'home') return { kind: 'home' };
  if (parts[0] === 'intake') return { kind: 'intake' };
  if (parts[0] === 'approval' && parts[1]) return { kind: 'approval', id: parts[1] };
  if (parts[0] === 'case' && parts[1]) {
    const tab = CASE_TABS.some(([t]) => t === parts[2]) ? parts[2] : 'review';
    return { kind: 'case', id: parts[1], tab, round: parts[3] ? Number(parts[3]) : null, comment: parts[4] || null };
  }
  return null;
}
const routeKey = r => (r ? [r.kind, r.id, r.tab, r.round].join('/') : '');

const changedFigure = c => c.stale && c.stale.changed;
const restsOnChanged = c => c.agent?.warnings.some(w => w.includes('that changed in'));
const citesReplaced = c => c.agent?.warnings.some(w => w.includes('since replaced'));

/* ---------- field labels and values ---------- */
function fieldOf(path) {
  const parts = path.split('/').filter(Boolean);
  if (parts[0] === 'entries') return FIELDS[parts.slice(2).join('/')] || parts.slice(2).join(' ');
  if (parts[0] === 'institutionalSupport' || parts[0] === 'ilsWriteUps') return `${FIELDS[parts[0]]}: ${parts[1]}`;
  if (parts[0] === 'x_prototype') return `${FIELDS['x_prototype/ilsCitations']}: ${parts[2] || ''}`;
  return FIELDS[parts[0]] || path;
}

function entryName(r) {
  const area = AREAS[r.riskArea] || r.riskArea || '';
  return r.activity && r.activity !== area ? `${r.activity} · ${area}` : area || 'Entry';
}

function anchorOf(c, v) {
  const parts = c.target.split('/').filter(Boolean);
  if (!parts.length) return ['The RAM as a whole', ''];
  if (parts[0] === 'entries') return [entryName(v.ratings[parts[1]] || {}), fieldOf(c.target)];
  if (parts[0] === 'institutionalSupport') return ['Institutional support', parts[1]];
  return [fieldOf(c.target), ''];
}

function scaleOf(path) {
  return /\/(inherentRisk|netRisk)$/.test(path) && !path.startsWith('/institutionalSupport') ? 'inherentRisk' : 'qrm';
}

function sourceLabel(info, c) {
  if (info.kind === 'frp_indicator') return `${info.name}, ${quarter(info.period)} return v${info.version}`;
  if (info.kind === 'peer_statistic') return `${info.peerGroup} median, ${info.name}`;
  return info.document ? info.document.replace(/ \(extract\)$/, '') : (c || info).passageId;
}

function sources(cits, scope, v) {
  if (!cits || !cits.length) return el('p', { class: 'muted small flat' }, 'No sources cited');
  const box = el('div', { class: 'sources' });
  for (const c of cits) {
    const info = v.citations[c.id] || c;
    const id = `${scope}|${c.id}`;
    const open = state.openCits.has(id);
    box.append(el('button', {
      class: `source${info.stale ? ' source-stale' : ''}`, 'aria-expanded': open ? 'true' : 'false', type: 'button',
      title: info.stale ? 'Cites a return that has since been replaced' : 'Show the source',
      onclick: () => { open ? state.openCits.delete(id) : state.openCits.add(id); render(); },
    }, icon('file', 16), sourceLabel(info, c), info.stale ? el('span', { class: 'status status-danger' }, 'Replaced') : null));
    if (open) {
      let body;
      if (info.kind === 'passage') {
        body = [el('blockquote', {}, info.text || 'Passage not found.'),
          el('p', { class: 'field-help flat' }, `${info.passageId} · ${day(info.documentDate)} · `,
            info.assertsCitedFact ? 'states the cited fact' : 'does not state the cited fact')];
      } else if (info.kind === 'frp_indicator') {
        body = [el('p', { class: 'flat' }, `${info.name}: ${pct(info.indicator, info.value)} from ${info.submissionId}`),
          el('p', { class: 'field-help flat' }, `Computed from ${info.lines.length} FRP lines: ${info.lines.join(', ')}`),
          info.stale ? el('p', { class: 'notice notice-error flat' }, `${info.stale.submissionId} arrived ${when(info.stale.receivedAt)}. `,
            changedFigure(info) ? `The figure is now ${pct(info.indicator, info.stale.value)}.` : 'The figure is unchanged, but the source is replaced.') : null];
      } else {
        body = [el('p', { class: 'flat' }, `${info.peerGroup} peer median ${info.name}, ${quarter(info.period)}: ${pct(info.indicator, info.value)}`),
          el('p', { class: 'field-help flat' }, 'Computed from locked returns of every bank in the peer group.')];
      }
      box.append(el('div', { class: 'source-body' }, body));
    }
  }
  return box;
}

function valueNode(path, val, scope, v) {
  if (val === null || val === undefined) return el('span', { class: 'muted' }, 'Not present');
  if (typeof val === 'number') return el('strong', {}, v.labels[scaleOf(path)][val], el('span', { class: 'muted' }, ` (${val})`));
  if (typeof val === 'string') return el('p', { class: 'flat' }, val || '(empty)');
  if (Array.isArray(val)) {
    if (!val.length) return el('span', { class: 'muted' }, 'None');
    if (val[0].kind) return sources(val, scope, v);
    return val.map((r, i) => el('div', { class: 'evidence-card' },
      el('strong', {}, r.title),
      el('p', { class: 'flat' }, r.details),
      r.x_proposedAction ? el('p', { class: 'flat' }, el('span', { class: 'muted' }, 'Proposed action: '), r.x_proposedAction.text, ' ',
        r.x_proposedAction.targetDate ? `Target ${day(r.x_proposedAction.targetDate)}.` : el('span', { class: 'status status-warning' }, 'No target date')) : null,
      sources(r.x_citations, `${scope}/${i}`, v)));
  }
  if ('cards' in val) {
    return [val.overallAssessment ? el('p', { class: 'flat lead-line' }, val.overallAssessment) : null,
      val.cards.length ? val.cards.map((c, i) => el('div', { class: 'evidence-card' }, el('strong', {}, c.title), el('p', { class: 'flat' }, c.text),
        sources(c.citations, `${scope}/${i}`, v))) : el('span', { class: 'muted' }, 'No evidence cards')];
  }
  if ('rating' in val && 'reason' in val) return el('span', {}, `Overridden to ${v.labels.qrm[val.rating]}: ${val.reason}`);
  return el('code', {}, JSON.stringify(val));
}

/* ---------- shell: top bar, sidebar, context bar, breadcrumbs ---------- */
/* The sidebar line under each case: whose step it is now, yours first. */
function nextStep(w) {
  const steps = w.next || [];
  const step = steps.find(n => n.yours) || steps[0];
  if (!step) return el('small', { class: 'nav-next' }, 'Closed');
  if (step.yours) return el('small', { class: 'nav-next nav-next-yours' }, `Your turn: ${step.what}`);
  return el('small', { class: 'nav-next' }, step.who.length ? `With ${step.who.join(' or ')}: ${step.what}` : step.what[0].toUpperCase() + step.what.slice(1));
}

function shell(inst, period, crumbs) {
  const s = state.session;
  const me = s.users.find(u => u.id === state.user);
  document.getElementById('identity-name').textContent = me ? me.name : '';
  const sel = document.getElementById('user');
  const menu = s.users.filter(u => u.menuOrder).sort((a, b) => a.menuOrder - b.menuOrder);
  sel.replaceChildren(...menu.map(u => el('option', { value: u.id, selected: u.id === state.user }, `${u.name} · ${u.unit}`)));
  sel.onchange = () => {
    state.user = sel.value;
    localStorage.setItem('demoUser', sel.value);
    Object.assign(state, { draft: {}, returnForm: null, matchForm: null, approveForm: {}, error: null });
    load();
  };

  const count = document.getElementById('bell-count');
  count.textContent = state.notices.length ? String(state.notices.length) : '';
  count.hidden = !state.notices.length;
  document.getElementById('notices-for').textContent = me ? `For ${me.name}` : '';
  document.getElementById('notice-list').replaceChildren(...(state.notices.length
    ? [el('table', {}, el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'When'), el('th', { scope: 'col' }, 'Notice'))),
      el('tbody', {}, state.notices.map(n => el('tr', {}, el('td', { class: 'nowrap' }, when(n.at)), el('td', {}, n.text)))))]
    : [el('p', { class: 'muted' }, 'No notices for you.')]));

  const r = route() || {};
  const homeButton = document.getElementById('home-button');
  if (r.kind === 'home') homeButton.setAttribute('aria-current', 'page');
  else homeButton.removeAttribute('aria-current');
  const cases = state.work.filter(w => w.concernId);
  const approvals = state.work.filter(w => !w.concernId);
  document.getElementById('nav-items').replaceChildren(
    el('div', { class: 'nav-label' }, 'Cases'),
    ...cases.map(w => {
      const here = r.kind === 'case' && r.id === w.concernId;
      return el('div', { class: 'nav-group' },
        el('a', { href: `#/case/${w.concernId}/${w.tab || 'review'}`, class: here ? 'active' : null },
          icon('concern'), el('span', { class: 'nav-text' }, el('span', {}, w.institution),
            el('small', {}, `${w.concernId} · ${quarter(w.period)}`), nextStep(w))),
        here ? el('div', { class: 'case-nav' }, CASE_TABS.map(([t, name]) =>
          el('a', { href: `#/case/${w.concernId}/${t}`, 'aria-current': r.tab === t ? 'page' : null }, name))) : null);
    }),
    el('div', { class: 'nav-label nav-label-gap' }, 'Approvals'),
    ...approvals.map(w => {
      const here = r.kind === 'approval' && r.id === w.assessmentId;
      return el('div', { class: 'nav-group' }, el('a', { href: `#/approval/${w.assessmentId}`, class: here ? 'active' : null,
        'aria-current': here ? 'page' : null },
      icon('reviews'), el('span', { class: 'nav-text' }, el('span', {}, w.institution),
        el('small', {}, `RAM ${quarter(w.period)}${w.status === 'approved' ? ' · approved' : ''}`), nextStep(w))));
    }),
    el('div', { class: 'nav-label nav-label-gap' }, 'Platform'),
    el('div', { class: 'nav-group' }, el('a', { href: '#/intake', class: r.kind === 'intake' ? 'active' : null,
      'aria-current': r.kind === 'intake' ? 'page' : null },
    icon('upload'), el('span', { class: 'nav-text' }, el('span', {}, 'Data intake'),
      el('small', {}, 'Channels and provenance')))));

  const contextbar = document.getElementById('contextbar');
  contextbar.hidden = !inst;
  contextbar.replaceChildren(...(inst ? [
    el('label', { class: 'institution-control' }, 'Institution',
      el('select', { disabled: true }, el('option', {}, `${inst.name} · ${inst.id.replace('INS-', '')}`))),
    el('label', {}, 'Reporting period', el('select', { disabled: true }, el('option', {}, quarter(period)))),
  ] : []));

  document.getElementById('crumbs').replaceChildren(...crumbs.flatMap((c, i) =>
    (i ? [el('span', { 'aria-hidden': 'true' }, '/'), el('span', {}, c)] : [el('span', {}, c)])));
}

function overviewCard(w, isApproval) {
  const target = isApproval ? `#/approval/${w.assessmentId}` : `#/case/${w.concernId}/${w.tab || 'review'}`;
  const step = (w.next || []).find(n => n.yours) || (w.next || [])[0];
  const next = !step ? 'No pending step' : step.yours ? `Your turn: ${step.what}`
    : step.who.length ? `With ${step.who.join(' or ')}: ${step.what}` : step.what;
  const status = w.yourTurn ? ['Your turn', 'status-warning'] :
    ['' + (w.status || 'active').replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()), 'status-neutral'];
  return el('a', { class: 'overview-card', href: target },
    el('div', { class: 'overview-card-top' },
      el('span', { class: 'overview-kind' }, icon(isApproval ? 'reviews' : 'concern', 18), isApproval ? 'RAM approval' : 'Supervisory case'),
      el('span', { class: `status ${status[1]}` }, status[0])),
    el('h3', {}, w.title),
    el('p', { class: 'overview-card-meta' }, isApproval
      ? `${w.institution} · ${quarter(w.period)}`
      : `${w.concernId} · ${w.institution} · ${quarter(w.period)}`),
    el('div', { class: 'overview-next' }, el('span', { class: 'summary-label' }, 'Next step'), el('span', {}, next)),
    el('span', { class: 'overview-open' }, isApproval ? 'Review approval' : 'Investigate case', icon('back', 16)));
}

function homeScreen() {
  shell(null, null, ['Home']);
  const cases = state.work.filter(w => w.concernId);
  const approvals = state.work.filter(w => !w.concernId);
  const section = (title, items, isApproval) => el('section', { class: 'overview-section', 'aria-label': title },
    el('div', { class: 'section-heading' }, el('h2', {}, title),
      el('span', { class: 'small muted' }, String(items.length))),
    items.length
      ? el('div', { class: 'overview-grid' }, items.map(w => overviewCard(w, isApproval)))
      : el('p', { class: 'panel muted flat' }, `No ${title.toLowerCase()} to show.`));
  return [
    el('header', { class: 'page-heading overview-heading' },
      el('div', {}, el('h1', {}, 'Casework overview'),
        el('p', {}, `Browse ${plural(cases.length, 'case')} and ${plural(approvals.length, 'RAM approval')}. Select a card to investigate the record.`))),
    errorNote(),
    el('div', { class: 'overview-sections' }, section('Cases', cases, false), section('RAM approvals', approvals, true)),
  ];
}

function intakeScreen() {
  shell(null, null, ['Data intake']);
  const channels = [
    ['Periodic FRP returns', 'Local CSV fixtures: submissions.csv and return_values.csv',
      'Fixture checks run during generation; the loader stores submissions and line values in SQLite. Indicators are computed from those lines.',
      'Fixture-backed; no live upload'],
    ['Information-request replies', 'Preloaded document and passage fixtures',
      'The request, reply, documents and passages are seeded into the case record. The case owner matches passages to request items.',
      'Simulated; no live reply channel'],
    ['Remediation proofs', 'SReP (SIM) response fixture',
      'When a directive is issued, supported response fixtures become proof records. Nothing is sent to or received from a real bank.',
      'Simulated'],
    ['Future external submissions', 'Secure portal, authenticated API or SFTP',
      'These are candidate channels only. The prototype has no external connector or upload endpoint.',
      'Proposed; not connected'],
  ];
  const steps = [
    ['Receive', 'In this demo, local fixture files and simulated responses stand in for stakeholder submissions.'],
    ['Validate and map', 'The loader maps fixture columns to submission and account-line fields; FRP examples are checked by the generator. Live identity, schema and business-rule validation is not connected.'],
    ['Record and version', 'The loader writes submission metadata, account lines, documents and passages to SQLite; modeled source records are immutable.'],
    ['Compute and use', 'The service computes indicators from return lines. Signals and review evidence retain links to their source submission or passage.'],
  ];
  return [
    el('header', { class: 'page-heading' },
      el('div', {}, el('h1', {}, 'Data intake and provenance'),
        el('p', {}, 'Where stakeholder data enters this prototype, what happens to it, and what is still illustrative.'))),
    errorNote(),
    el('p', { class: 'notice notice-neutral intake-disclaimer' },
      'All examples are synthetic. This screen describes fixture-backed and simulated paths; it does not accept or transmit external data.'),
    el('section', { class: 'panel intake-panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'Submission channels represented')),
      el('div', { class: 'table-scroll' }, el('table', { class: 'intake-table' },
        el('thead', {}, el('tr', {},
          el('th', { scope: 'col' }, 'Data'), el('th', { scope: 'col' }, 'Channel'),
          el('th', { scope: 'col' }, 'Ingestion in the prototype'), el('th', { scope: 'col' }, 'Status'))),
        el('tbody', {}, channels.map(row => el('tr', {}, row.map((value, i) =>
          i === 3 ? el('td', {}, el('span', { class: `intake-state ${value.startsWith('Proposed') ? 'intake-state-proposed' : ''}` }, value))
            : el('td', {}, value)))))))),
    el('section', { class: 'panel intake-panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'From receipt to supervisory use')),
      el('p', { class: 'field-help' }, 'The first three steps describe the intended live ingestion path; only fixture loading and downstream use run in this prototype.'),
      el('ol', { class: 'intake-flow' }, steps.map(([title, detail], i) =>
        el('li', { class: 'intake-step' },
          el('span', { class: 'intake-step-number' }, `0${i + 1}`),
          el('h3', {}, title), el('p', {}, detail))))),
    el('section', { class: 'panel intake-panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'Examples in the synthetic data')),
      el('div', { class: 'intake-examples' },
        el('div', {}, el('strong', {}, 'S2 · Amendment after lock'),
          el('p', {}, 'INS-0007 submits a Q3 2026 amendment after the original return is locked. The latest view changes; citations to changed locked figures are flagged as stale.'),
          el('a', { href: '#/case/CON-0001/signal' }, 'See the case signal and its locked source')),
        el('div', {}, el('strong', {}, 'S6 · Rejected return and correction'),
          el('p', {}, 'INS-0015’s first Q2 2026 return fails a balance-sheet tie; a corrected version is accepted two working days later. This example is in the FRP fixtures, not a live upload.')))),
  ];
}

function stageTrack(stages) {
  const short = ts => day(ts).replace(/ \d{4}$/, '');
  return el('ol', { class: 'stage-track', 'aria-label': 'Supervisory stages' }, stages.map(s => el('li', { class: `stage-${s.state}` },
    el('span', { class: 'eyebrow' }, s.code), el('strong', {}, s.name),
    el('span', { class: 'small muted' }, s.started ? (short(s.last) !== short(s.started) ? `${short(s.started)} to ${short(s.last)}` : short(s.started))
      : s.state === 'current' ? 'Next' : 'Not started'),
    s.state === 'current' ? el('span', { class: 'visually-hidden' }, ' (current stage)') : null)));
}

function errorNote() {
  return state.error ? el('p', { class: 'notice notice-error', role: 'alert' }, state.error) : null;
}

/* =================================================================== the case */
function caseScreen() {
  const cv = state.caseView;
  const r = route();
  const tabName = CASE_TABS.find(([t]) => t === r.tab)[1];
  shell(cv.institution, cv.assessment?.period || state.work.find(w => w.concernId === cv.concern.id)?.period,
    ['Cases', cv.institution.name, cv.concern.id, tabName]);
  const c = cv.concern;
  let body;
  let action = null;
  if (r.tab === 'signal') body = signalTab(cv);
  else if (r.tab === 'request') body = requestTab(cv);
  else if (r.tab === 'approval') body = approvalTab(cv);
  else if (r.tab === 'action') [body, action] = actionTab(cv);
  else if (r.tab === 'verify') [body, action] = verifyTab(cv);
  else if (r.tab === 'close') body = closeTab(cv);
  else if (r.tab === 'record') body = recordTab(cv);
  else [body, action] = reviewTab(cv);
  return [
    el('header', { class: 'page-heading' },
      el('div', {}, el('h1', {}, c.title),
        el('p', {}, `${c.id} · ${cv.institution.name}, ${cv.institution.peer_group_label || cv.institution.peer_group} · `,
          `owner ${c.owner.name} · materiality ${c.materiality} · opened ${day(c.opened_at)}`)),
      action),
    stageTrack(cv.stages),
    el('nav', { class: 'record-tabs', 'aria-label': 'Case views' },
      CASE_TABS.map(([t, name]) => el('a', { href: `#/case/${c.id}/${t}`, 'aria-current': t === r.tab ? 'page' : null }, name))),
    errorNote(),
    body,
  ];
}

/* ---------- 01 the signal ---------- */
function signalTab(cv) {
  const s = cv.signal;
  if (!s) return [el('p', { class: 'muted' }, 'This case did not start from a signal.'), intakeProvenance(cv)];
  const last = s.rows[s.rows.length - 1];
  const [main, ...others] = s.indicators;
  return [el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, `${main.name}, ${quarter(s.period)}`),
      el('span', { class: 'status status-danger' }, `Signal raised ${when(s.raisedAt)}`)),
    el('div', { class: 'assessment-summary' },
      el('div', {}, el('span', { class: 'summary-label' }, 'Rule'), el('strong', {}, 'Persistent peer outlier'),
        el('span', {}, `Robust z of ${s.rule.threshold} or more against ${s.peerGroup} peers, ${s.rule.quarters} quarters running`)),
      el('div', {}, el('span', { class: 'summary-label' }, 'Latest value'), el('strong', {}, pct(main.id, last.values[main.id])),
        el('span', {}, `${quarter(last.period)} · ${s.peerGroup} median ${pct(main.id, last.peerMedian)} · z ${last.z}`)),
      el('div', {}, el('span', { class: 'summary-label' }, 'Source'), el('strong', {}, s.submission.id),
        el('span', {}, `Locked return, ${when(s.submission.lockedAt)}`))),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Quarter'), el('th', { scope: 'col', class: 'numeric' }, main.name),
        el('th', { scope: 'col', class: 'numeric' }, `${s.peerGroup} median`), el('th', { scope: 'col', class: 'numeric' }, 'Robust z'),
        others.map(o => el('th', { scope: 'col', class: 'numeric' }, o.name)))),
      el('tbody', {}, s.rows.map(row => el('tr', { class: row.flag ? 'row-flag' : null },
        el('th', { scope: 'row' }, quarter(row.period), row.flag ? el('span', { class: 'visually-hidden' }, ' (over the threshold)') : null),
        el('td', { class: 'numeric' }, row.flag ? el('strong', {}, pct(main.id, row.values[main.id])) : pct(main.id, row.values[main.id])),
        el('td', { class: 'numeric' }, pct(main.id, row.peerMedian)),
        el('td', { class: 'numeric' }, row.flag ? el('span', { class: 'status status-danger' }, row.z) : row.z ?? 'n/a'),
        others.map(o => el('td', { class: 'numeric' }, pct(o.id, row.values[o.id])))))))),
    el('p', { class: 'field-help' }, s.rule.text),
    el('p', { class: 'notice notice-warning flat' }, `Rule settings: ${s.rule.status}.`)),
  el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, 'Concern opened')),
    el('dl', { class: 'metadata' },
      el('dt', {}, 'Opened'), el('dd', {}, `${when(cv.concern.opened_at)} by ${cv.concern.openedBy.name}`),
      el('dt', {}, 'Owner'), el('dd', {}, cv.concern.owner.name),
      el('dt', {}, 'Materiality'), el('dd', {}, cv.concern.materiality),
      el('dt', {}, 'Next'), el('dd', {}, el('a', { href: `#/case/${cv.concern.id}/request` }, 'Information request to the bank')))),
  intakeProvenance(cv)];
}

function intakeProvenance(cv) {
  const submission = cv.signal?.submission;
  return el('section', { class: 'panel intake-provenance' },
    el('div', { class: 'section-heading' }, el('h2', {}, 'Source and processing'),
      el('span', { class: 'status status-neutral' }, 'Synthetic fixture')),
    submission ? el('dl', { class: 'metadata' },
      el('dt', {}, 'Channel'), el('dd', {}, 'Local CSV fixture loader; no live bank connection'),
      el('dt', {}, 'Submission'), el('dd', {}, `${submission.id}, version ${submission.version}`),
      el('dt', {}, 'Received'), el('dd', {}, when(submission.receivedAt)),
      el('dt', {}, 'Locked'), el('dd', {}, when(submission.lockedAt)),
      el('dt', {}, 'Processing'), el('dd', {}, 'The loader stores account-line values; the service computes indicators from the locked return.'))
      : el('p', { class: 'flat' }, 'No FRP signal submission is attached to this case. Other fixture-backed and simulated channels are described on the ',
        el('a', { href: '#/intake' }, 'Data intake overview'), '.'),
    submission ? el('p', { class: 'field-help' }, 'This signal uses the locked return version. Fixture checks run before the synthetic files are generated; live ingestion checks are not part of this prototype. ',
      el('a', { href: '#/intake' }, 'View all channels and processing steps')) : null);
}

/* ---------- 02 the request and the reply ---------- */
function requestTab(cv) {
  if (!cv.requests.length) return el('p', { class: 'muted' }, 'No information request in this case.');
  return cv.requests.map(req => {
    const passages = {};
    for (const rp of req.replies) for (const d of rp.documents) for (const p of d.passages) passages[p.id] = { ...p, document: d.title };
    const reply = req.replies[0];
    const matched = req.items.filter(i => req.matches[i.item]).length;
    return [
      el('section', { class: 'panel' },
        el('div', { class: 'section-heading' }, el('h2', {}, `${req.id} · ${plural(req.items.length, 'item')}`),
          el('span', { class: `status ${matched === req.items.length ? 'status-positive' : 'status-neutral'}` },
            `${matched} of ${req.items.length} matched to the reply`)),
        el('div', { class: 'assessment-summary' },
          el('div', {}, el('span', { class: 'summary-label' }, 'Sent'), el('strong', {}, when(req.sentAt)),
            el('span', {}, `By ${req.sentBy}${req.via ? `, through ${req.via}` : ''}`)),
          el('div', {}, el('span', { class: 'summary-label' }, 'Due'), el('strong', {}, day(req.dueDate)), el('span', {}, 'Working-day rule assumed')),
          el('div', {}, el('span', { class: 'summary-label' }, 'Reply'), el('strong', {}, reply ? when(reply.receivedAt) : 'None yet'),
            el('span', {}, reply ? `${reply.id} · ${plural(reply.documents.length, 'document')}` : ''))),
        el('div', { class: 'table-scroll' }, el('table', { class: 'match-table' },
          el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Item asked'), el('th', { scope: 'col' }, 'Answered by'),
            el('th', { scope: 'col' }, 'Status'), cv.can.matchItems ? el('th', { scope: 'col' }, el('span', { class: 'visually-hidden' }, 'Action')) : null)),
          el('tbody', {}, req.items.map(item => {
            const m = req.matches[item.item];
            const open = state.matchForm && state.matchForm.req === req.id && state.matchForm.item === item.item;
            return [el('tr', {},
              el('td', {}, `${item.item}. ${item.text}`),
              el('td', {}, m ? [m.passages.map(pid => el('blockquote', { class: 'passage' }, passages[pid]?.text,
                el('span', { class: 'cell-note' }, `${passages[pid]?.document} · ${pid.split('-').slice(-2).join('-')}`))),
              m.note ? el('p', { class: 'field-help flat' }, m.note) : null] : el('span', { class: 'muted' }, 'Not matched yet')),
              el('td', { class: 'nowrap' }, m ? el('span', { class: `status ${MATCH[m.status][1]}` }, MATCH[m.status][0]) : el('span', { class: 'muted small' }, 'Open')),
              cv.can.matchItems ? el('td', {}, el('button', { type: 'button', onclick: () => {
                state.matchForm = open ? null : { req: req.id, item: item.item, status: m?.status || 'answered',
                  passages: new Set(m?.passages || []), note: m?.note || '' };
                render();
              } }, open ? 'Cancel' : m ? 'Change' : 'Match')) : null),
            open ? el('tr', { class: 'form-row' }, el('td', { colspan: 4 }, matchForm(req, item, passages))) : null];
          })))),
        cv.can.matchItems ? null : el('p', { class: 'field-help' }, `${cv.concern.owner.name}, the case owner, records which passage answers each item.`)),
      reply ? el('section', { class: 'panel' },
        el('div', { class: 'section-heading' }, el('h2', {}, `Reply ${reply.id}`), el('span', { class: 'small muted' }, `Received ${when(reply.receivedAt)}`)),
        reply.documents.map(d => el('div', { class: 'reply-doc' },
          el('h3', {}, d.title), el('p', { class: 'field-help flat' }, `${d.id} · dated ${day(d.date)}`),
          d.passages.map(p => el('blockquote', { class: 'passage' }, p.text, el('span', { class: 'cell-note' }, p.id)))))) : null,
    ];
  });
}

function matchForm(req, item, passages) {
  const f = state.matchForm;
  return el('form', { class: 'decision-form match-form', onsubmit: e => e.preventDefault() },
    el('fieldset', {}, el('legend', {}, `How the reply answers item ${item.item}`),
      el('div', { class: 'choice-row' }, Object.entries(MATCH).map(([k, [name]]) => el('label', { class: 'check' },
        el('input', { type: 'radio', name: `match-${item.item}`, checked: f.status === k, onchange: () => { f.status = k; } }), name)))),
    el('fieldset', {}, el('legend', {}, 'Passages that answer or defer it'),
      Object.values(passages).map(p => el('label', { class: 'check passage-choice' },
        el('input', { type: 'checkbox', checked: f.passages.has(p.id), onchange: e => { e.target.checked ? f.passages.add(p.id) : f.passages.delete(p.id); } }),
        el('span', {}, el('span', { class: 'cell-note' }, p.document), p.text)))),
    el('label', {}, 'Note (optional)', el('textarea', { rows: 2, oninput: e => { f.note = e.target.value; } }, f.note)),
    f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
    el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(async () => {
      await api('POST', `/api/requests/${req.id}/matches`, { item: item.item, status: f.status, passageIds: [...f.passages], note: f.note },
        { 'If-Match': String(req.revision) });
      state.matchForm = null;
    }, msg => { f.error = msg; }) }, 'Record')));
}

/* ---------- 03 the RAM review ---------- */
function reviewTab(cv) {
  const v = state.roundView;
  if (!v) return [el('p', { class: 'muted' }, 'No review round yet.'), null];
  const open = !['returned', 'approved', 'with_preparer'].includes(v.round.status);
  const action = open && !v.can.edit ? el('div', { class: 'heading-action' },
    el('button', { class: 'primary', type: 'button', disabled: !v.can.runCheck || state.busy, onclick: () => command(() =>
      api('POST', `/api/review-rounds/${v.round.id}/agent-runs`, null, { 'If-Match': String(v.revision) })) },
    icon('check', 18), state.busy ? 'Working…' : v.runCount ? 'Run the check again' : `Check ${vname(v.rams.after?.id)} against the comments`),
    !v.can.runCheck ? el('p', { class: 'field-help flat' }, `Only ${v.round.preparer.name} or ${v.round.reviewer.name} can run the check.`) : null) : null;
  return [[
    cv.rounds.length > 1 ? el('nav', { class: 'filter-tabs round-tabs', 'aria-label': 'Review rounds' }, cv.rounds.map(r =>
      el('a', { href: `#/case/${cv.concern.id}/review/${r.number}`, 'aria-current': r.id === v.round.id ? 'page' : null },
        `Round ${r.number}`, el('span', { class: 'small muted' }, ` · ${ROUND_STATUS[r.status] || r.status}`)))) : null,
    roundSummary(v), roundBanner(v, cv),
    v.can.edit ? draftBar(v) : null,
    v.can.returnRound ? finishPanel(v) : null,
    el('div', { class: 'view-switch', role: 'group', 'aria-label': 'Round views' },
      [['comments', 'Comments'], ['context', 'Ratings and context'], ['agent', 'Agent run']].map(([k, n]) =>
        el('button', { type: 'button', class: state.reviewView === k ? 'chosen' : '', 'aria-pressed': String(state.reviewView === k),
          onclick: () => { state.reviewView = k; render(); } }, n))),
    state.reviewView === 'context' ? contextView(v) : state.reviewView === 'agent' ? agentView(v)
      : el('div', { class: 'review-grid' }, commentList(v), v.can.edit ? editor(v) : detail(v)),
  ], action];
}

function roundSummary(v) {
  const r = v.run;
  const { before, after, prior } = v.rams;
  const draft = after && after.status === 'draft';
  return el('div', { class: 'assessment-summary' },
    el('div', {}, el('span', { class: 'summary-label' }, `Review round ${v.round.number}`),
      el('strong', {}, after ? `${vname(after.id)} ${draft ? 'in draft' : 'resubmitted'}` : `${vname(before.id)} returned, ${vname(v.round.plannedVersion)} not yet submitted`),
      el('span', {}, `Returned by ${v.round.reviewer.name} ${when(v.round.returnedAt)} · due ${day(v.round.dueDate)}`,
        v.round.resubmittedAt ? ` · resubmitted ${when(v.round.resubmittedAt)}` : '')),
    el('div', {}, el('span', { class: 'summary-label' }, 'Comment check'),
      el('strong', {}, r ? OUTCOME[r.outcome] || r.outcome : 'Not run'),
      el('span', {}, r ? `Run ${v.runCount} · ${when(r.run_at)} · AI-assisted, decides nothing` : 'Compares the resubmission with each comment. A person decides.')),
    el('div', {}, el('span', { class: 'summary-label' }, 'Composite rating'),
      el('strong', {}, after ? `${after.compositeRating} (${vname(after.id)}${draft ? ', draft' : ''})` : `${before.compositeRating} (${vname(before.id)})`),
      el('span', {}, `Approved ${quarter(v.context.priorPeriod)}: ${prior?.compositeRating || 'n/a'} · ${vname(before.id)}: ${before.compositeRating}`)));
}

function roundBanner(v, cv) {
  const r = v.run;
  const label = id => v.comments.find(c => c.comment_id === id)?.label || id;
  const st = v.round.status;
  if (st === 'returned') {
    const next = cv.rounds.find(x => x.id === v.round.next);
    return el('div', { class: 'notice notice-neutral' }, el('strong', {}, `${vname(v.rams.after?.id)} returned.`),
      el('span', {}, 'This round is closed; its decisions stay on the record. ',
        next ? el('a', { href: `#/case/${cv.concern.id}/review/${next.number}` }, `Continue in round ${next.number}`) : null));
  }
  if (st === 'approved') {
    return el('div', { class: 'notice' }, el('strong', {}, `${vname(v.rams.after.id)} approved.`),
      el('span', {}, el('a', { href: `#/case/${cv.concern.id}/approval` }, 'See the approval and its reasons')));
  }
  if (st === 'with_preparer') {
    return el('div', { class: 'notice notice-neutral' }, el('strong', {}, `With ${v.round.preparer.name}.`),
      el('span', {}, `${plural(v.comments.length, 'comment')} to address in ${vname(v.round.plannedVersion)}, due ${day(v.round.dueDate)}. `,
        v.can.edit ? 'Each edit recalculates the ratings and goes into the version\'s audit trail.'
          : `${v.round.preparer.name} works on the draft until she submits it; you see it then.`));
  }
  if (v.round.reopened && (!r || r.run_at < v.round.reopened.at || st === 'reopened')) {
    const stale = Object.values(v.citations).filter(changedFigure);
    return el('div', { class: 'notice notice-error', role: 'status' }, el('strong', {}, 'Review reopened.'),
      el('span', {}, `${v.round.reopened.submission} arrived ${when(v.round.reopened.at)} and replaced the return this RAM cites. `,
        `${plural(stale.length, 'cited figure')} changed; sources from the replaced return are marked "Replaced". `,
        'Run the check again to see which findings rest on them.'));
  }
  if (!r) {
    return el('div', { class: 'notice notice-neutral', role: 'status' },
      `Not checked yet. The agent compares ${vname(v.rams.after?.id)} with each comment and reports what it finds. It never changes the RAM and never decides.`);
  }
  const resting = v.comments.filter(restsOnChanged).map(c => c.label);
  const citing = v.comments.filter(citesReplaced).map(c => c.label);
  const staleNote = resting.length ? ` ${resting.join(', ')} rest on a figure the amended return changed.`
    : citing.length ? ` ${citing.join(', ')} cite the replaced return.` : '';
  if (r.outcome === 'BLOCKED') {
    return el('div', { class: 'notice notice-warning', role: 'status' }, el('strong', {}, `Blocked on ${r.blocked_on.map(label).join(', ')}.`),
      el('span', {}, 'It cannot be judged from the record. ', r.open_items.length ? `Open: ${r.open_items.map(label).join(', ')}. ` : '',
        `${v.round.preparer.name} has been notified.`, staleNote));
  }
  if (r.outcome === 'OPEN_ITEMS') {
    return el('div', { class: 'notice notice-warning', role: 'status' }, el('strong', {}, 'Open items.'),
      el('span', {}, `${r.open_items.map(label).join(', ')} need attention.${staleNote}`));
  }
  if (r.outcome === 'ALL_RESOLVED') {
    return el('div', { class: 'notice', role: 'status' }, el('strong', {}, 'Every comment resolved.'),
      el('span', {}, `You still decide each one.${staleNote}`));
  }
  return el('div', { class: 'notice notice-error', role: 'status' }, el('strong', {}, 'Check failed.'),
    el('span', {}, 'The versions do not form a returned and resubmitted pair.'));
}

function commentList(v) {
  const resolved = v.comments.filter(c => c.agent?.status === 'resolved' && !c.decision);
  const cv = state.caseView;
  return el('section', { class: 'panel comment-list', 'aria-labelledby': 'comments-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'comments-title' }, 'Review comments'),
      el('span', { class: 'small muted' }, `${v.comments.length} · ${v.comments.filter(c => c.decision?.decision === 'close').length} closed`)),
    v.can.decide && resolved.length ? el('div', { class: 'bulk' },
      el('button', { type: 'button', disabled: state.busy, onclick: () => command(() => api('POST', `/api/review-rounds/${v.round.id}/decisions`,
        { commentIds: resolved.map(c => c.comment_id), decision: 'close' }, { 'If-Match': String(v.revision) })) },
      `Close the ${resolved.length} the agent found resolved`),
      el('p', { class: 'field-help flat' }, 'Each is recorded as your decision, agreeing with the agent.')) : null,
    el('div', { class: 'table-scroll' }, el('table', { class: 'queue-table' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Comment'),
        el('th', { scope: 'col' }, v.can.edit ? 'Your reply' : 'Agent'), el('th', { scope: 'col' }, 'Decision'))),
      el('tbody', {}, v.comments.map(c => {
        const [where] = anchorOf(c, v);
        const current = c.comment_id === state.selected;
        return el('tr', { class: current ? 'selected' : null },
          el('td', {}, el('a', { href: `#/case/${cv.concern.id}/review/${v.round.number}/${c.label}`, 'aria-current': current ? 'true' : null },
            el('strong', {}, c.label), ` · ${where}`), c.carried_from ? el('span', { class: 'carried' }, ' · carried') : null,
          el('span', { class: 'cell-note clamp' }, c.text)),
          el('td', {}, v.can.edit ? (c.response ? el('span', { class: 'status status-positive' }, 'Written') : el('span', { class: 'status status-warning' }, 'Needed'))
            : pill(c.agent?.status)),
          el('td', { class: 'nowrap' }, decisionPill(c.decision)));
      })))));
}

function previously(c) {
  const p = c.previously;
  if (!p) return null;
  const d = p.decision;
  return el('p', { class: 'notice notice-neutral flat previously' }, el('strong', {}, 'Carried over.'),
    el('span', {}, `In round ${p.round.split('-').pop()} the agent found it ${STATUS[p.agentStatus || 'unchecked'][0].toLowerCase()}`,
      d ? ` and it was ${d.decision === 'close' ? 'closed' : 'kept open'}${d.reason ? `: ${d.reason}` : '.'}` : ', and it was not closed.',
      ` It is judged against ${vname(c.baseline)}, the version it was written on.`));
}

function finding(c) {
  const a = c.agent;
  if (!a) {
    return el('div', { class: 'agent-block' }, el('p', { class: 'eyebrow' }, 'Agent finding · AI-assisted'),
      el('p', { class: 'muted flat' }, 'The agent has not checked this comment yet.'));
  }
  const asks = a.asks.length ? a.asks : [{ ask: a.reason, met: null, checks: [] }];
  return el('div', { class: 'agent-block' },
    el('div', { class: 'section-heading' }, el('p', { class: 'eyebrow' }, 'Agent finding · AI-assisted'), pill(a.status)),
    el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'What the comment asks'), el('th', { scope: 'col' }, 'Result'), el('th', { scope: 'col' }, 'Why'))),
      el('tbody', {}, asks.map(k => el('tr', {},
        el('td', {}, k.ask),
        el('td', {}, el('span', { class: `status ${k.met === true ? 'status-positive' : k.met === false ? 'status-danger' : 'status-quality'}` },
          k.met === true ? 'Met' : k.met === false ? 'Not met' : 'Can\'t tell')),
        el('td', { class: 'small' }, k.checks.map(x => x.why).join(' / ')))))),
    a.warnings.map(w => el('p', { class: 'notice notice-warning flat' },
      w.replace(/ at (\/\S+)$/, (m, path) => ` in the ${fieldOf(path.replace(/\/(cards|citations)\/.*$/, '')).toLowerCase()}.`))));
}

function diff(c, v) {
  if (c.target === '/') return el('p', { class: 'muted' }, 'This comment is about the RAM as a whole, so there is no single field to compare.');
  const blank = x => x === null || x === undefined || x === '';
  const rows = c.paths.filter(p => !(blank(p.before) && blank(p.after)));
  const after = v.rams.after;
  return el('div', { class: 'table-scroll' }, el('table', { class: 'diff-table' },
    el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Field'),
      el('th', { scope: 'col' }, `${vname(c.baseline)} · commented on`),
      el('th', { scope: 'col' }, after ? `${vname(after.id)} · ${after.status === 'draft' ? 'draft' : `resubmitted ${day(after.date)}`}` : 'Not resubmitted'))),
    el('tbody', {}, rows.map(p => {
      const changed = after && JSON.stringify(p.before) !== JSON.stringify(p.after);
      return el('tr', {},
        el('th', { scope: 'row' }, fieldOf(p.path)),
        el('td', {}, valueNode(p.path, p.before, `b${p.path}`, v)),
        el('td', { class: changed ? 'changed-cell' : null },
          changed ? el('span', { class: 'status status-neutral' }, 'Changed') : null,
          after ? valueNode(p.path, p.after, `a${p.path}`, v) : el('span', { class: 'muted' }, 'n/a')));
    }))));
}

function entryRatings(c, v) {
  const parts = c.target.split('/').filter(Boolean);
  const entry = parts[0] === 'entries' ? v.ratings[parts[1]] : parts[0] === 'institutionalSupport' ? v.ratings[`support:${parts[1]}`] : null;
  if (!entry) return null;
  const lab = v.labels;
  const rate = (x, k) => (x ? (k === 'qrm' || k === 'rating' ? lab.qrm[x[k]] : lab.inherentRisk[x[k]]) : 'n/a');
  const rows = 'rating' in (entry.before || {}) ? [['Rating', 'rating']] : [['Inherent risk', 'inherentRisk'], ['QRM', 'qrm'], ['Net risk', 'netRisk']];
  return [el('h3', {}, `Ratings · ${entryName(entry)}`),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, el('span', { class: 'visually-hidden' }, 'Rating')),
        el('th', { scope: 'col' }, `Approved ${quarter(v.context.priorPeriod)}`),
        el('th', { scope: 'col' }, vname(v.rams.before.id)), el('th', { scope: 'col' }, v.rams.after ? vname(v.rams.after.id) : ''))),
      el('tbody', {}, rows.map(([n, k]) => el('tr', {}, el('th', { scope: 'row' }, n), el('td', {}, rate(entry.prior, k)), el('td', {}, rate(entry.before, k)),
        el('td', {}, entry.after ? rate(entry.after, k) : '',
          entry.after && entry.before && entry.after[k] !== entry.before[k] ? el('span', { class: 'status status-neutral moved' }, 'Changed') : null))))))];
}

function decide(c, v) {
  if (!v.can.decide) {
    if (['with_preparer', 'returned', 'approved'].includes(v.round.status)) return null;
    return el('p', { class: 'field-help' }, `${v.round.reviewer.name} decides each comment. `, v.can.runCheck ? 'You can run the check.' : 'You can read this round.');
  }
  const d = c.decision;
  const draft = state.draft[c.comment_id] || { decision: null, reason: '' };
  const agent = c.agent?.status;
  const overrules = agent && draft.decision && ((draft.decision === 'close' && agent !== 'resolved') || (draft.decision === 'keep_open' && agent === 'resolved'));
  const choose = val => () => { state.draft[c.comment_id] = { ...draft, decision: val, error: null }; render(); };
  return el('form', { class: 'decision-form', onsubmit: e => e.preventDefault() },
    el('h3', {}, 'Your decision'),
    d ? el('p', { class: 'notice notice-neutral flat' }, `${d.decision === 'close' ? 'Closed' : 'Kept open'} on ${when(d.at)}`,
      d.overrulesAgent ? `, overruling the agent's "${STATUS[d.agentStatus][0]}"` : '', d.reason ? `: ${d.reason}` : '.') : null,
    el('div', { class: 'actions', role: 'group', 'aria-label': 'Decision' },
      el('button', { type: 'button', class: draft.decision === 'close' ? 'chosen' : '', 'aria-pressed': String(draft.decision === 'close'), onclick: choose('close') }, 'Close comment'),
      el('button', { type: 'button', class: draft.decision === 'keep_open' ? 'chosen' : '', 'aria-pressed': String(draft.decision === 'keep_open'), onclick: choose('keep_open') }, 'Keep open')),
    !agent ? el('p', { class: 'field-help' }, 'Run the check first, so the record shows what the agent found.') : null,
    draft.decision ? [
      el('label', {}, overrules ? 'Why you disagree with the agent (required)' : 'Reason (optional)',
        el('textarea', { rows: 3, oninput: e => { draft.reason = e.target.value; state.draft[c.comment_id] = draft; } }, draft.reason)),
      overrules ? el('p', { class: 'field-help' }, `The agent found this ${STATUS[agent][0].toLowerCase()}. Overruling it needs a reason, for the record (R06).`) : null,
      draft.error ? el('p', { class: 'form-error', role: 'alert' }, draft.error) : null,
      el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(async () => {
        await api('POST', `/api/review-rounds/${v.round.id}/decisions`, { commentId: c.comment_id, decision: draft.decision, reason: draft.reason },
          { 'If-Match': String(v.revision) });
        delete state.draft[c.comment_id];
      }, msg => { draft.error = msg; state.draft[c.comment_id] = draft; }) }, 'Record decision'))] : null);
}

function selectedComment(v) {
  return v.comments.find(x => x.comment_id === state.selected) || v.comments[0];
}

function detail(v) {
  const c = selectedComment(v);
  const [where, field] = anchorOf(c, v);
  return el('section', { class: 'panel comment-detail', 'aria-labelledby': 'detail-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'detail-title' }, `${c.label} · ${where}`), decisionPill(c.decision)),
    el('dl', { class: 'metadata' },
      field ? [el('dt', {}, 'Field'), el('dd', {}, field)] : null,
      el('dt', {}, 'Comment by'), el('dd', {}, `${c.authorName}, ${when(c.created_at)}`)),
    el('blockquote', { class: 'comment-text' }, c.text),
    previously(c),
    v.rams.after ? finding(c) : null,
    c.response ? el('div', { class: 'response' },
      el('p', { class: 'eyebrow' }, `${v.round.preparer.name}'s reply`),
      el('p', { class: 'flat' }, `“${c.response}”`, ' ',
        c.agent?.response_not_supported ? el('span', { class: 'status status-danger' }, `Not borne out by ${vname(v.rams.after?.id)}`) : null),
      el('p', { class: 'field-help flat' }, 'Recorded, not used as evidence.')) : null,
    el('h3', {}, 'What changed'), diff(c, v),
    entryRatings(c, v),
    decide(c, v));
}

/* ---------- reviewer: finish the round (return, or go to approval) ---------- */
function anchorOptions(v) {
  const groups = [['The RAM', [['/', 'The RAM as a whole'], ['/assessmentRecords', 'Findings']]]];
  for (const [id, r] of Object.entries(v.ratings)) {
    if (id.startsWith('support:') || !r.after) continue;
    groups.push([entryName(r), [[`/entries/${id}/inherentRisk`, 'Inherent risk rating'], [`/entries/${id}/qrm`, 'QRM rating'],
      [`/entries/${id}/notebooks/inherentRisk`, 'Inherent-risk narrative'], [`/entries/${id}/notebooks/qrm`, 'QRM narrative']]]);
  }
  groups.push(['Institutional support', SUPPORT.flatMap(k => [[`/institutionalSupport/${k}`, `${k} rating`], [`/ilsWriteUps/${k}`, `${k} write-up`]])]);
  return groups;
}

function labelOfAnchor(v, path) {
  for (const [g, opts] of anchorOptions(v)) for (const [p, n] of opts) if (p === path) return g === 'The RAM' ? n : `${g} · ${n}`;
  return path;
}

function finishPanel(v) {
  const f = state.returnForm;
  const carried = v.comments.filter(c => c.decision?.decision !== 'close');
  const cid = state.caseView.concern.id;
  if (!f) {
    return el('section', { class: 'panel next-step' },
      el('div', {}, el('strong', {}, 'Finish this round'),
        el('span', { class: 'field-help' }, carried.length
          ? `${plural(carried.length, 'comment')} not closed. Return ${vname(v.rams.after.id)} to ${v.round.preparer.name} with them, or close them and approve.`
          : `Every comment is closed. Approve ${vname(v.rams.after.id)}, or return it with new comments.`)),
      el('div', { class: 'actions flat' },
        el('button', { type: 'button', class: carried.length ? 'primary' : null,
          onclick: () => { state.returnForm = { comments: [], target: '/', text: '' }; render(); } }, `Return to ${v.round.preparer.name}…`),
        el('a', { class: `btn${carried.length ? '' : ' primary'}`, href: `#/case/${cid}/approval` }, 'Go to approval')));
  }
  const total = carried.length + f.comments.length;
  return el('section', { class: 'panel return-form', 'aria-labelledby': 'return-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'return-title' }, `Return ${vname(v.rams.after.id)} to ${v.round.preparer.name}`),
      el('span', { class: 'small muted' }, `She revises it as ${vname(v.rams.after.id).replace(/\d+/, n => Number(n) + 1)}, due in 2 working days (assumed rule)`)),
    el('div', { class: 'table-scroll' }, el('table', { class: 'compact' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Goes back'), el('th', { scope: 'col' }, 'Agent found'), el('th', { scope: 'col' }, 'Your decision'))),
      el('tbody', {},
        carried.map(c => el('tr', {}, el('td', {}, el('strong', {}, c.label), ` · ${anchorOf(c, v)[0]}`), el('td', {}, pill(c.agent?.status)), el('td', {}, decisionPill(c.decision)))),
        f.comments.map((c, i) => el('tr', {}, el('td', {}, el('strong', {}, 'New'), ` · ${labelOfAnchor(v, c.target)}`, el('span', { class: 'cell-note' }, c.text)),
          el('td', {}, el('span', { class: 'muted' }, 'n/a')),
          el('td', {}, el('button', { type: 'button', class: 'link-button', onclick: () => { f.comments.splice(i, 1); render(); } }, 'Remove'))))))),
    el('div', { class: 'new-comment' },
      el('label', {}, 'New comment on',
        el('select', { onchange: e => { f.target = e.target.value; } }, anchorOptions(v).map(([g, opts]) =>
          el('optgroup', { label: g }, opts.map(([p, n]) => el('option', { value: p, selected: f.target === p }, n)))))),
      el('label', {}, 'Comment', el('textarea', { rows: 2, oninput: e => { f.text = e.target.value; } }, f.text)),
      el('div', { class: 'actions flat' }, el('button', { type: 'button', onclick: () => {
        if (!f.text.trim()) { f.error = 'Write the comment first.'; render(); return; }
        f.comments.push({ target: f.target, text: f.text.trim() });
        f.text = '';
        f.error = null;
        render();
      } }, 'Add comment'))),
    f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
    el('p', { class: 'field-help' }, 'Closed comments stay closed. Carried comments are checked against the version they were written on.'),
    el('div', { class: 'actions' },
      el('button', { type: 'button', class: 'primary', disabled: state.busy || !total, onclick: () => command(async () => {
        const out = await api('POST', `/api/review-rounds/${v.round.id}/return`, { newComments: f.comments }, { 'If-Match': String(v.revision) });
        state.returnForm = null;
        state.selected = null;
        history.replaceState(null, '', `#/case/${cid}/review/${out.round.split('-').pop()}`);
        lastRoute = routeKey(route());
      }, msg => { f.error = msg; }) }, `Return with ${plural(total, 'comment')}`),
      el('button', { type: 'button', onclick: () => { state.returnForm = null; render(); } }, 'Cancel')));
}

/* ---------- preparer: edit the draft ---------- */
function editDraft(v, op) {
  return command(() => api('POST', `/api/review-rounds/${v.round.id}/draft-edits`, op, { 'If-Match': String(v.draft.revision) }));
}

function draftBar(v) {
  const missing = v.comments.filter(c => !c.response).map(c => c.label);
  const after = v.rams.after;
  const changed = v.draft.changed || [];
  return el('section', { class: 'panel next-step draft-bar' },
    el('div', {},
      el('strong', {}, `Draft ${vname(v.draft.versionId)}: composite ${after.compositeRating}`),
      el('span', { class: 'field-help' }, `Net risk ${after.overallNetRisk.toLowerCase()}, support ${after.overallSupport.toLowerCase()}, recalculated on each edit · `,
        `${plural(v.draft.trail, 'edit')} in its audit trail`),
      v.draft.issues.length ? el('span', { class: 'form-error' }, `To fix before it calculates cleanly: ${v.draft.issues.map(i => i.message || i.code).join('; ')}`) : null,
      changed.length ? el('div', { class: 'changed-list' },
        el('span', { class: 'field-help' }, `${plural(changed.length, 'cited figure')} changed in the amended return:`),
        changed.map(c => el('span', { class: 'changed-item' }, `${c.name} ${pct(c.indicator, c.value)} → ${pct(c.indicator, c.stale.value)}`,
          el('button', { type: 'button', class: 'link-button', disabled: state.busy,
            onclick: () => editDraft(v, { op: 'refresh_citation', citationId: c.id }) }, 'Use the amended figure')))) : null),
    el('div', { class: 'heading-action' },
      el('button', { type: 'button', class: 'primary', disabled: state.busy || missing.length > 0, onclick: () => command(() =>
        api('POST', `/api/review-rounds/${v.round.id}/submit`, null, { 'If-Match': String(v.draft.revision) })) },
      `Submit ${vname(v.draft.versionId)} to ${v.round.reviewer.name}`),
      missing.length ? el('p', { class: 'field-help flat' }, `Reply still needed on ${missing.join(', ')}`) : null));
}

function sourcesEditor(v, path, cits) {
  const choice = state.draft[`src|${path}`] || '';
  const groups = {};
  for (const o of v.draft.options) (groups[o.group] = groups[o.group] || []).push(o);
  return el('div', { class: 'sources-editor' },
    el('span', { class: 'summary-label' }, 'Sources'),
    el('div', { class: 'sources' }, (cits || []).map(c => {
      const info = v.citations[c.id] || c;
      return el('span', { class: `source source-edit${info.stale ? ' source-stale' : ''}` }, icon('file', 16), sourceLabel(info, c),
        info.stale ? el('span', { class: 'status status-danger' }, 'Replaced') : null,
        el('button', { type: 'button', class: 'link-button', 'aria-label': `Remove ${sourceLabel(info, c)}`, disabled: state.busy,
          onclick: () => editDraft(v, { op: 'remove_citation', path, citationId: c.id }) }, 'Remove'));
    }), !(cits || []).length ? el('span', { class: 'muted small' }, 'None yet') : null),
    el('div', { class: 'add-source' },
      el('select', { 'aria-label': 'Source to add', onchange: e => { state.draft[`src|${path}`] = e.target.value; } },
        el('option', { value: '' }, 'Add a source…'),
        Object.entries(groups).map(([g, opts]) => el('optgroup', { label: g }, opts.map(o =>
          el('option', { value: o.id, selected: choice === o.id },
            o.value !== undefined ? `${o.label}: ${pct(o.citation.indicator, o.value)}` : o.label.slice(0, 110)))))),
      el('button', { type: 'button', disabled: state.busy, onclick: () => {
        const id = state.draft[`src|${path}`];
        if (!id) return;
        delete state.draft[`src|${path}`];
        editDraft(v, { op: 'add_citation', path, optionId: id });
      } }, 'Add')));
}

function textField(v, label, path, value, rows = 3) {
  return el('label', { class: 'edit-field' }, label,
    el('textarea', { rows, onchange: e => editDraft(v, { op: 'set_text', path, value: e.target.value }) }, value || ''));
}

function notebookEditor(v, path, nb) {
  const add = state.draft[`card|${path}`] || { title: '', text: '' };
  const keep = () => { state.draft[`card|${path}`] = add; };
  return el('div', { class: 'edit-group' },
    el('h4', {}, fieldOf(path)),
    textField(v, 'Overall assessment', `${path}/overallAssessment`, nb?.overallAssessment, 2),
    (nb?.cards || []).map(card => el('div', { class: 'edit-card' },
      el('p', { class: 'eyebrow' }, card.title),
      textField(v, 'Card text', `${path}/cards/${card.id}/text`, card.text, 4),
      sourcesEditor(v, `${path}/cards/${card.id}`, card.citations))),
    el('details', { class: 'add-card' }, el('summary', {}, 'Add an evidence card'),
      el('label', {}, 'Title', el('input', { value: add.title, oninput: e => { add.title = e.target.value; keep(); } })),
      el('label', {}, 'Text', el('textarea', { rows: 3, oninput: e => { add.text = e.target.value; keep(); } }, add.text)),
      el('div', { class: 'actions' }, el('button', { type: 'button', disabled: state.busy, onclick: () => {
        delete state.draft[`card|${path}`];
        editDraft(v, { op: 'add_card', path, title: add.title, text: add.text });
      } }, 'Add card'))));
}

function ratingField(v, path, value) {
  if (/\/netRisk$/.test(path)) {
    return el('div', { class: 'edit-field readonly' }, el('span', {}, 'Net risk'),
      el('strong', {}, v.labels.inherentRisk[value] ?? 'n/a'), el('span', { class: 'field-help' }, 'Calculated from the heat map'));
  }
  return el('label', { class: 'edit-field' }, fieldOf(path),
    el('select', { onchange: e => editDraft(v, { op: 'set_rating', path, value: Number(e.target.value) }) },
      Object.entries(v.labels[scaleOf(path)]).map(([n, name]) => el('option', { value: n, selected: Number(n) === value }, `${name} (${n})`))));
}


function editor(v) {
  const c = selectedComment(v);
  const [where] = anchorOf(c, v);
  const fields = [];
  for (const { path, after: val } of c.paths) {
    if (path === '/' || path.startsWith('/x_prototype/') || /\/writeUp$/.test(path)) continue;
    if (/^\/entries\/[^/]+\/(inherentRisk|qrm|netRisk)$/.test(path) || /^\/institutionalSupport\//.test(path)) fields.push(ratingField(v, path, val));
    else if (/\/notebooks\/(inherentRisk|qrm)$/.test(path)) fields.push(notebookEditor(v, path, val));
    else if (/^\/ilsWriteUps\//.test(path)) {
      const k = path.split('/')[2];
      const rated = c.paths.some(p => p.path === `/institutionalSupport/${k}`);
      fields.push(el('div', { class: 'edit-group' }, el('h4', {}, `${k} write-up`),
        rated ? null : ratingField(v, `/institutionalSupport/${k}`, v.draft.support[k]),
        textField(v, 'Write-up', path, val, 4),
        sourcesEditor(v, path, v.draft.supportCitations[k])));
    } else if (path === '/assessmentRecords') {
      for (const r of val || []) {
        const base = `/assessmentRecords/${r.id}`;
        fields.push(el('div', { class: 'edit-group' }, el('h4', {}, 'Finding'),
          el('label', { class: 'edit-field' }, 'Title', el('input', { value: r.title,
            onchange: e => editDraft(v, { op: 'set_text', path: `${base}/title`, value: e.target.value }) })),
          textField(v, 'Details', `${base}/details`, r.details, 3),
          textField(v, 'Proposed action', `${base}/x_proposedAction/text`, r.x_proposedAction?.text, 2),
          el('label', { class: 'edit-field narrow' }, 'Target date', el('input', { type: 'date', value: r.x_proposedAction?.targetDate || '',
            onchange: e => editDraft(v, { op: 'set_text', path: `${base}/x_proposedAction/targetDate`, value: e.target.value }) })),
          sourcesEditor(v, base, r.x_citations)));
      }
    } else if (path === '/overallIlsOverride' && val) {
      fields.push(el('div', { class: 'edit-field readonly' }, el('span', {}, 'Support override'),
        el('strong', {}, `${v.labels.qrm[val.rating]}: ${val.reason}`)));
    }
  }
  const replyKey = `reply|${c.comment_id}`;
  const reply = state.draft[replyKey] ?? c.response ?? '';
  return el('section', { class: 'panel comment-detail', 'aria-labelledby': 'detail-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'detail-title' }, `${c.label} · ${where}`),
      el('span', { class: 'status status-neutral' }, `Editing ${vname(v.draft.versionId)}`)),
    el('blockquote', { class: 'comment-text' }, c.text),
    el('p', { class: 'field-help' }, `${c.authorName}, ${when(c.created_at)}`),
    previously(c),
    fields.length ? el('div', { class: 'editor' }, fields)
      : el('p', { class: 'muted' }, 'This comment has no single field to change. Say in your reply what you did.'),
    el('div', { class: 'reply-box' },
      el('label', { class: 'edit-field' }, `Reply to ${v.round.reviewer.name}`,
        el('textarea', { rows: 2, oninput: e => { state.draft[replyKey] = e.target.value; },
          onchange: e => { delete state.draft[replyKey]; editDraft(v, { op: 'set_response', commentId: c.comment_id, text: e.target.value }); } }, reply)),
      el('p', { class: 'field-help flat' }, 'Saved when you leave the field. The agent records it but never treats it as evidence.')),
    el('h3', {}, 'What changed so far'), diff(c, v));
}

/* ---------- round views: ratings and context, agent run ---------- */
function contextView(v) {
  const ctx = v.context;
  const rams = v.rams;
  const comp = (k, name) => el('div', {}, el('span', { class: 'summary-label' }, name), el('strong', {}, rams[k]?.compositeRating || 'n/a'),
    el('span', {}, rams[k] ? `Net risk ${rams[k].overallNetRisk.toLowerCase()} · support ${rams[k].overallSupport.toLowerCase()}` : ''));
  return [
    el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'Calculated RAM ratings'),
        el('span', { class: 'status status-warning' }, 'Interim BSP methodology · not validated')),
      el('div', { class: 'ram-calculated-grid' }, comp('prior', `Approved ${quarter(ctx.priorPeriod)}`),
        comp('before', `${vname(rams.before.id)} · returned`),
        rams.after ? comp('after', `${vname(rams.after.id)} · ${rams.after.status === 'draft' ? 'draft' : 'resubmitted'}`) : el('div', {}))),
    contextTable(ctx)];
}

function contextTable(ctx) {
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, 'Prior period and peers (R21)'),
      el('span', { class: 'small muted' }, 'Computed from FRP account values in the record')),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Indicator'), el('th', { scope: 'col', class: 'numeric' }, quarter(ctx.priorPeriod)),
        el('th', { scope: 'col', class: 'numeric' }, quarter(ctx.period)), el('th', { scope: 'col', class: 'numeric' }, `${ctx.peerGroup} median`))),
      el('tbody', {}, ctx.rows.map(r => {
        const worse = r.peerMedian !== null && r.current !== null && (r.worse === 'higher' ? r.current > r.peerMedian * 1.5 : r.current < r.peerMedian / 1.5);
        return el('tr', {},
          el('th', { scope: 'row' }, r.name),
          el('td', { class: 'numeric' }, pct(r.indicator, r.prior)),
          el('td', { class: 'numeric' }, worse ? el('span', { class: 'status status-danger' }, pct(r.indicator, r.current)) : pct(r.indicator, r.current),
            r.latest !== r.current ? el('span', { class: 'cell-note' }, `Amended return: ${pct(r.indicator, r.latest)}`) : null),
          el('td', { class: 'numeric' }, pct(r.indicator, r.peerMedian)));
      })))));
}

function agentView(v) {
  const r = v.run;
  return [
    el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, v.card.name), el('span', { class: 'status status-neutral' }, v.card.autonomy)),
      el('p', {}, v.card.job),
      el('h3', {}, 'The agent will not'),
      el('ul', { class: 'plain-list' }, v.card.must_not.map(m => el('li', {}, m))),
      el('h3', {}, 'If it cannot judge'),
      el('p', { class: 'flat' }, v.card.fallback)),
    el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'Run trace'), r ? el('span', { class: 'small muted' }, r.id) : null),
      r ? el('div', { class: 'table-scroll' }, el('table', {},
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Step'), el('th', { scope: 'col' }, 'Action'), el('th', { scope: 'col' }, 'Detail'))),
        el('tbody', {}, r.trace.map(s => el('tr', {},
          el('td', { class: 'numeric' }, s.step), el('td', {}, s.action.replace(/_/g, ' ')),
          el('td', {}, [s.comment ? s.comment.split('-').pop() : '', s.baseline ? `against ${vname(s.baseline)}` : '',
            s.status ? STATUS[s.status]?.[0] : '', s.reason || '', s.to || ''].filter(Boolean).join(' · ')))))))
        : el('p', { class: 'muted' }, 'No run in this round yet.'))];
}

/* ---------- approval: the gates, shared by the case tab and the INS-0003 page ---------- */
const REASON_FIELD = { peer: 'peerReason', stale: 'staleReason' };

function approvalReady(a) {
  const f = state.approveForm;
  return a.canApprove && a.needsReason.every(g => (f[REASON_FIELD[g]] || '').trim());
}

function approvalPanel(a, idle) {
  if (!a) return el('section', { class: 'panel' }, el('p', { class: 'muted flat' }, idle || 'Nothing is waiting for approval.'));
  const f = state.approveForm;
  if (a.approved) {
    const reasons = Object.entries(a.approved.reasons || {}).filter(([, r]) => r);
    return el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, `${a.versionId} approved`), el('span', { class: 'status status-positive' }, 'Approved')),
      el('p', { class: 'notice flat' }, `Approved by ${nameOf(a.approved.by)} on ${when(a.approved.at)}.`),
      reasons.length ? el('dl', { class: 'metadata' }, reasons.map(([k, r]) =>
        [el('dt', {}, /peer/i.test(k) ? 'Why, given similar peers' : 'Why, given changed figures'), el('dd', {}, r)])) : null);
  }
  const fails = a.gates.filter(g => g.state === 'fail').length;
  const needs = a.needsReason.length;
  return el('section', { class: 'panel', 'aria-labelledby': 'approve-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'approve-title' }, `Approve ${a.versionId}`),
      el('span', { class: `status ${fails ? 'status-danger' : needs ? 'status-warning' : 'status-positive'}` },
        fails ? `${plural(fails, 'check')} not met` : needs ? `${plural(needs, 'reason')} needed` : 'Ready to approve')),
    el('ul', { class: 'gate-list', 'aria-label': 'Approval checks' }, a.gates.map(g => el('li', { class: g.state === 'reason' ? 'gate-reason' : null },
      el('span', { class: `status ${g.state === 'pass' ? 'status-positive' : g.state === 'fail' ? 'status-danger' : 'status-warning'}` },
        g.state === 'pass' ? 'Pass' : g.state === 'fail' ? 'Not met' : 'Reason'),
      el('div', {}, el('strong', {}, g.label), el('span', {}, g.detail),
        g.state === 'reason' && a.canApprove ? el('label', { class: 'edit-field' }, 'Why approve anyway (recorded with the approval)',
          el('textarea', { rows: 2, oninput: e => { f[REASON_FIELD[g.id]] = e.target.value; syncApprove(a); } }, f[REASON_FIELD[g.id]] || '')) : null)))),
    a.peer.flagged.length ? peerTable(a.peer) : null,
    f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
    el('div', { class: 'actions' },
      el('button', { type: 'button', class: 'primary', id: 'approve', disabled: state.busy || !approvalReady(a), onclick: () => command(async () => {
        await api('POST', `/api/assessments/${a.assessmentId}/approval`,
          { versionId: a.versionId, peerReason: f.peerReason || '', staleReason: f.staleReason || '' }, { 'If-Match': String(a.revision) });
        state.approveForm = {};
      }, msg => { f.error = msg; }) }, `Approve ${vname(a.versionId)}`),
      el('span', { class: 'field-help' }, a.canApprove ? 'The approval names this exact version and records each check.'
        : 'A check that is not met blocks approval. The server checks again when you approve.')));
}

function syncApprove(a) {  // enable the button as reasons are typed, without re-rendering the textarea
  const btn = document.getElementById('approve');
  if (btn) btn.disabled = state.busy || !approvalReady(a);
}

function peerTable(peer) {
  return el('div', { class: 'peer-check' },
    el('h3', {}, `Banks like this one in ${peer.peerGroup}, ${quarter(peer.period)}`),
    el('p', { class: 'field-help' }, peer.method),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Bank'), el('th', { scope: 'col', class: 'numeric' }, 'Distance'),
        el('th', { scope: 'col' }, 'Its RAM'), el('th', { scope: 'col' }, 'Composite'))),
      el('tbody', {}, peer.peers.map(p => el('tr', { class: p.flagged ? 'row-flag' : null },
        el('th', { scope: 'row' }, p.name, el('span', { class: 'cell-note' }, p.institution)),
        el('td', { class: 'numeric' }, p.distance, p.similar ? el('span', { class: 'cell-note' }, 'similar') : null),
        el('td', {}, p.ram ? `${quarter(p.ram.period)}, approved ${day(p.ram.approvedAt)}` : 'No approved RAM'),
        el('td', {}, p.ram ? (p.flagged ? el('span', { class: 'status status-danger' }, p.ram.compositeRating) : p.ram.compositeRating) : 'n/a',
          p.ram?.supportOverridden && p.ram.override ? el('span', { class: 'cell-note' }, `Support overridden: ${p.ram.override.reason}`) : null)))))),
    peer.peers.filter(p => p.flagged).map(p => el('div', { class: 'table-scroll' }, el('table', { class: 'compact' },
      el('caption', {}, `${p.name} beside this bank`),
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Indicator'), el('th', { scope: 'col', class: 'numeric' }, 'This bank'),
        el('th', { scope: 'col', class: 'numeric' }, p.name))),
      el('tbody', {}, p.rows.map(r => el('tr', {}, el('th', { scope: 'row' }, r.name), el('td', { class: 'numeric' }, pct(r.indicator, r.self)),
        el('td', { class: 'numeric' }, pct(r.indicator, r.peer)))))))));
}

function versionsPanel(asm) {
  return el('section', { class: 'panel' }, el('div', { class: 'section-heading' }, el('h2', {}, 'Versions')),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Version'), el('th', { scope: 'col' }, 'Submitted'),
        el('th', { scope: 'col' }, 'Status'), el('th', { scope: 'col' }, 'Decided'))),
      el('tbody', {}, asm.versions.map(x => el('tr', {}, el('th', { scope: 'row' }, x.version_id), el('td', {}, when(x.submitted_at)),
        el('td', {}, el('span', { class: `status ${x.status === 'approved' ? 'status-positive' : x.status === 'returned' ? 'status-quality' : 'status-neutral'}` }, x.status)),
        el('td', {}, x.decided_at ? `${when(x.decided_at)} · ${nameOf(x.decided_by)}` : el('span', { class: 'muted' }, 'Not yet'))))))));
}

function approvalTab(cv) {
  const asm = cv.assessment;
  if (!asm) return el('p', { class: 'muted' }, 'No RAM in this case yet.');
  const latest = asm.versions[asm.versions.length - 1];
  const idle = latest.status === 'returned'
    ? `${vname(latest.version_id)} was returned; the next version is with ${asm.preparer.name}. Nothing to approve yet.`
    : `${vname(latest.version_id)} is ${latest.status}. Nothing to approve yet.`;
  const next = cv.approval?.approved ? el('div', { class: 'notice' }, el('strong', {}, 'Next: the action.'),
    el('span', {}, 'The action is drafted from the approved findings. ',
      el('a', { href: `#/case/${cv.concern.id}/action` }, 'Go to the action'))) : null;
  return [next, approvalPanel(cv.approval, idle), versionsPanel(asm)];
}

/* ---------- 04 the action: draft, authorise, issue ---------- */
const typeLabel = (s4, id) => s4.requirementTypes.find(t => t.id === id)?.label || 'No type yet';
const findingTitle = (s4, id) => s4.action?.basis.findings.find(f => f.id === id)?.title
  || s4.basis.findings.find(f => f.id === id)?.title || 'Not linked';

function actionTab(cv) {
  const s4 = cv.stage04;
  const a = s4.action;
  const cid = cv.concern.id;
  if (!a) {
    if (!s4.basis.ramVersionId) {
      return [el('section', { class: 'panel' }, el('p', { class: 'muted flat' },
        'The action is drafted from the approved RAM\'s findings. The RAM is not approved yet. ',
        el('a', { href: `#/case/${cid}/approval` }, 'See the approval'))), null];
    }
    return [el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, `Findings in the approved ${vname(s4.basis.ramVersionId)}`),
        el('span', { class: 'small muted' }, `Authorised by the ${s4.authoriser.label}${holders(s4.authoriser)}`)),
      s4.basis.findings.map(f => el('div', { class: 'evidence-card' }, el('strong', {}, f.title), el('p', { class: 'flat' }, f.details),
        f.proposedAction ? el('p', { class: 'flat' }, el('span', { class: 'muted' }, 'Proposed action: '), f.proposedAction,
          f.targetDate ? ` Target ${day(f.targetDate)}.` : '') : null)),
      state.error ? null : el('p', { class: 'field-help' }, 'Drafting starts a directive with one requirement per finding, from its proposed action. You set each requirement\'s type; the system sets its due date at issue.'),
      el('div', { class: 'actions' }, s4.can.draft
        ? el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(() =>
          api('POST', `/api/cases/${cid}/actions`, null, { 'If-Match': String(cv.revision) })) }, 'Draft the action')
        : el('span', { class: 'field-help' }, `${cv.concern.owner.name}, the case owner, drafts the action.`))), null];
  }
  const [label, cls] = ACTION_STATUS[a.status] || [a.status, 'status-neutral'];
  const latest = a.versions[a.versions.length - 1];
  const summary = el('div', { class: 'assessment-summary' },
    el('div', {}, el('span', { class: 'summary-label' }, a.id), el('strong', {}, el('span', { class: `status ${cls}` }, label)),
      el('span', {}, `Drafted by ${a.draftedBy.name} ${when(a.drafted_at)}`)),
    el('div', {}, el('span', { class: 'summary-label' }, 'Rests on'), el('strong', {}, a.basis.ramVersionId),
      el('span', {}, a.basis.findings.map(f => f.title).join('; '))),
    el('div', {}, el('span', { class: 'summary-label' }, 'Authorised by'),
      el('strong', {}, a.approvedBy ? `${a.approvedBy.name}, ${when(a.approved_at)}` : s4.authoriser.names.join(', ')),
      el('span', {}, a.approvedBy ? `Terms v${latest.version}, hash ${latest.hash}` : `${s4.authoriser.label}, by the assumed authority table`)));
  const body = [summary];
  if (a.status === 'returned') {
    body.push(el('div', { class: 'notice notice-warning' }, el('strong', {}, `v${latest.version} returned by ${nameOf(latest.decided_by)}.`),
      el('span', {}, latest.reason)));
  }
  if (a.status === 'issued') body.push(issuedPanel(a, cv));
  body.push(s4.can.edit ? termsEditor(s4, a) : termsView(s4, a));
  if (a.status === 'submitted') body.push(authorisePanel(s4, a));
  if (a.versions.length) body.push(actionVersions(a));
  const head = s4.can.edit ? el('div', { class: 'heading-action' },
    el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(() =>
      api('POST', `/api/actions/${a.id}/submit`, null, { 'If-Match': String(a.revision) })) },
    `Submit terms v${a.versions.length + 1} for authorisation`),
    el('p', { class: 'field-help flat' }, `${s4.authoriser.names.join(', ')} authorises the exact version you submit.`)) : null;
  return [body, head];
}

function editAction(a, op) {
  return command(() => api('POST', `/api/actions/${a.id}/edits`, op, { 'If-Match': String(a.revision) }));
}

function termsEditor(s4, a) {
  const t = a.terms;
  return el('section', { class: 'panel', 'aria-labelledby': 'terms-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'terms-title' }, `Terms v${a.versions.length + 1} · draft`),
      el('span', { class: 'small muted' }, 'Saved when you leave a field')),
    el('div', { class: 'editor' },
      el('label', { class: 'edit-field' }, 'Title', el('input', { value: t.title,
        onchange: e => editAction(a, { op: 'set_title', value: e.target.value }) })),
      el('label', { class: 'edit-field' }, 'Grounds, as the bank will read them', el('textarea', { rows: 3,
        onchange: e => editAction(a, { op: 'set_summary', value: e.target.value }) }, t.summary)),
      t.requirements.map(r => el('div', { class: 'edit-group requirement' },
        el('div', { class: 'section-heading' }, el('h4', {}, `Requirement ${r.id}`),
          el('button', { type: 'button', class: 'link-button', disabled: state.busy,
            onclick: () => editAction(a, { op: 'remove_requirement', requirementId: r.id }) }, 'Remove')),
        el('div', { class: 'requirement-grid' },
          el('label', { class: 'edit-field' }, 'Type', el('select', {
            onchange: e => editAction(a, { op: 'set_requirement', requirementId: r.id, type: e.target.value }) },
          el('option', { value: '', selected: !r.type, disabled: true }, 'Choose a type'),
          s4.requirementTypes.map(x => el('option', { value: x.id, selected: r.type === x.id }, `${x.label} · ${x.workingDays} working days`)))),
          el('label', { class: 'edit-field' }, 'Rests on finding', el('select', {
            onchange: e => editAction(a, { op: 'set_requirement', requirementId: r.id, findingId: e.target.value }) },
          a.basis.findings.map(f => el('option', { value: f.id, selected: r.findingId === f.id }, f.title))))),
        el('label', { class: 'edit-field' }, 'What the bank must submit', el('textarea', { rows: 2,
          onchange: e => editAction(a, { op: 'set_requirement', requirementId: r.id, text: e.target.value }) }, r.text)),
        el('p', { class: 'field-help flat' }, a.due[r.id] ? `Due ${a.due[r.id].workingDays} working days after issue: ${day(a.due[r.id].ifIssuedToday)} if issued today.`
          : 'Choose a type to see the due date.')))),
    el('div', { class: 'actions' }, el('button', { type: 'button', disabled: state.busy,
      onclick: () => editAction(a, { op: 'add_requirement' }) }, 'Add a requirement')));
}

function termsView(s4, a) {
  const t = a.terms;
  const v = a.status === 'draft' || a.status === 'returned' ? null : a.versions[a.versions.length - 1];
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, v ? `Terms v${v.version}` : 'Terms in draft'),
      v ? el('span', { class: 'small muted' }, `Submitted ${when(v.submitted_at)} by ${nameOf(v.submitted_by)} · hash ${v.hash}`)
        : el('span', { class: 'small muted' }, `${a.draftedBy.name} is drafting`)),
    el('p', { class: 'lead-line' }, t.title),
    el('p', {}, t.summary),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, ''), el('th', { scope: 'col' }, 'Requirement'), el('th', { scope: 'col' }, 'Type'),
        el('th', { scope: 'col' }, 'Rests on'), el('th', { scope: 'col' }, a.status === 'issued' ? 'Due' : 'Due if issued today'))),
      el('tbody', {}, t.requirements.map(r => {
        const ob = a.obligations.find(o => o.requirement_type === r.type && o.text === r.text);
        return el('tr', {}, el('th', { scope: 'row' }, r.id), el('td', {}, r.text), el('td', {}, typeLabel(s4, r.type)),
          el('td', {}, findingTitle(s4, r.findingId)),
          el('td', { class: 'nowrap' }, ob ? day(ob.due_date) : a.due[r.id] ? day(a.due[r.id].ifIssuedToday) : 'n/a'));
      })))));
}

function authorisePanel(s4, a) {
  const latest = a.versions[a.versions.length - 1];
  const f = state.draft.action || (state.draft.action = { reason: '' });
  const fails = a.gates.filter(g => g.state === 'fail').length;
  return el('section', { class: 'panel', 'aria-labelledby': 'authorise-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'authorise-title' }, `Authorise ${a.id} v${latest.version}`),
      el('span', { class: `status ${fails ? 'status-danger' : 'status-positive'}` }, fails ? `${plural(fails, 'check')} not met` : 'Ready to authorise')),
    el('ul', { class: 'gate-list', 'aria-label': 'Authorisation checks' }, a.gates.map(g => el('li', {},
      el('span', { class: `status ${g.state === 'pass' ? 'status-positive' : 'status-danger'}` }, g.state === 'pass' ? 'Pass' : 'Not met'),
      el('div', {}, el('strong', {}, g.label), el('span', {}, g.detail))))),
    s4.can.decide ? [
      el('label', { class: 'edit-field' }, 'Reason (needed to return the terms)',
        el('textarea', { rows: 2, oninput: e => { f.reason = e.target.value; } }, f.reason)),
      f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
      el('div', { class: 'actions' },
        el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(async () => {
          await api('POST', `/api/actions/${a.id}/decision`, { decision: 'authorise', version: latest.version }, { 'If-Match': String(a.revision) });
          delete state.draft.action;
        }, msg => { f.error = msg; }) }, `Authorise and issue v${latest.version}`),
        el('button', { type: 'button', disabled: state.busy, onclick: () => command(async () => {
          await api('POST', `/api/actions/${a.id}/decision`, { decision: 'return', version: latest.version, reason: f.reason },
            { 'If-Match': String(a.revision) });
          delete state.draft.action;
        }, msg => { f.error = msg; }) }, `Return to ${a.draftedBy.name}`)),
      el('p', { class: 'field-help' }, 'Authorising issues the action at once: the system registers each obligation with its due date and records delivery. Nothing is sent to the bank.')]
      : el('p', { class: 'field-help' }, `Waiting for ${s4.authoriser.names.join(', ')}. The server checks each condition again at authorisation.`));
}

function issuedPanel(a, cv) {
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, `Issued ${when(a.issued_at)}`),
      el('span', { class: 'status status-positive' }, plural(a.obligations.length, 'obligation'))),
    el('dl', { class: 'metadata' },
      el('dt', {}, 'Addressed to'), el('dd', {}, a.recipient ? a.recipient.name : a.delivery.to),
      el('dt', {}, 'Delivery'), el('dd', {}, `${a.delivery.channel}, ${a.delivery.status}`),
      el('dt', {}, 'Receipt'), el('dd', {}, a.delivery.receipt)),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Obligation'), el('th', { scope: 'col' }, 'Requirement'),
        el('th', { scope: 'col' }, 'Type'), el('th', { scope: 'col' }, 'Due'), el('th', { scope: 'col' }, 'Status'))),
      el('tbody', {}, a.obligations.map(o => el('tr', {}, el('th', { scope: 'row', class: 'nowrap' }, o.id), el('td', {}, o.text),
        el('td', {}, typeLabel(cv.stage04, o.requirement_type)),
        el('td', { class: 'nowrap' }, day(o.due_date), el('span', { class: 'cell-note' }, o.due_rule)),
        el('td', {}, obligationPill(o.status))))))),
    el('p', { class: 'field-help' }, 'The bank answers through the portal; ',
      el('a', { href: `#/case/${cv.concern.id}/verify` }, 'verify its proof'), ' against each obligation.'));
}

function actionVersions(a) {
  return el('section', { class: 'panel' }, el('div', { class: 'section-heading' }, el('h2', {}, 'Terms versions')),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Version'), el('th', { scope: 'col' }, 'Submitted'), el('th', { scope: 'col' }, 'Hash'),
        el('th', { scope: 'col' }, 'Decision'))),
      el('tbody', {}, a.versions.map(v => el('tr', {}, el('th', { scope: 'row' }, `v${v.version}`), el('td', {}, when(v.submitted_at)),
        el('td', { class: 'small' }, v.hash),
        el('td', {}, v.decided_at ? [el('span', { class: `status ${v.status === 'authorised' ? 'status-positive' : 'status-quality'}` }, v.status),
          ` ${nameOf(v.decided_by)}, ${when(v.decided_at)}`, v.reason ? el('span', { class: 'cell-note' }, v.reason) : null]
          : el('span', { class: 'muted' }, 'Waiting'))))))));
}

const obligationPill = st => {
  const [text, cls] = OBLIGATION_STATUS[st] || [st, 'status-neutral'];
  return el('span', { class: `status ${cls}` }, text);
};

/* ---------- 05 verify and resolve ---------- */
function verifyTab(cv) {
  const v = cv.stage05;
  if (!v) {
    return [el('section', { class: 'panel' }, el('p', { class: 'muted flat' }, 'Proof is verified against an issued action. ',
      el('a', { href: `#/case/${cv.concern.id}/action` }, 'See the action'))), null];
  }
  const proofs = v.obligations.filter(o => o.proof).length;
  const stale = v.obligations.filter(o => o.proof && !o.checkedSinceProof).length;
  const action = v.can.runCheck ? el('div', { class: 'heading-action' },
    el('button', { type: 'button', class: v.run && !stale ? null : 'primary', disabled: state.busy, onclick: () => command(() =>
      api('POST', `/api/actions/${v.actionId}/proof-checks`, null, { 'If-Match': String(v.revision) })) },
    icon('check', 18), state.busy ? 'Working…' : v.run ? 'Run the proof check again' : 'Check the proof against each obligation')) : null;
  return [[
    el('div', { class: 'assessment-summary' },
      el('div', {}, el('span', { class: 'summary-label' }, v.actionId), el('strong', {}, `${v.satisfied} of ${plural(v.obligations.length, 'obligation')} satisfied`),
        el('span', {}, `${plural(proofs, 'obligation')} with proof · verifier ${v.verifier.name}`)),
      el('div', {}, el('span', { class: 'summary-label' }, 'Proof check'),
        el('strong', {}, v.run ? PM_OUTCOME[v.run.outcome] || v.run.outcome : 'Not run'),
        el('span', {}, v.run ? `${when(v.run.run_at)} · ${v.run.agent_version}${stale ? ` · ${plural(stale, 'proof')} arrived since` : ''}`
          : 'The agent reads each proof against its requirement')),
      el('div', {}, el('span', { class: 'summary-label' }, 'The agent'), el('strong', {}, v.card.name),
        el('span', {}, 'Reports only; the verifier decides each obligation'))),
    v.satisfied === v.obligations.length ? el('p', { class: 'notice notice-neutral' }, 'Every obligation is satisfied. ',
      el('a', { href: `#/case/${cv.concern.id}/close` }, 'Recommend closure')) : null,
    v.extensions.map(e => extensionPanel(e, v)),
    v.obligations.map(o => obligationPanel(o, v, cv)),
  ], action];
}

function extensionPanel(e, v) {
  const f = state.draft[e.id] || (state.draft[e.id] = { reason: '' });
  const decided = e.status !== 'pending';
  const late = e.requested_at.slice(0, 10) > e.current_due_date;
  return el('section', { class: 'panel', 'aria-labelledby': `${e.id}-title` },
    el('div', { class: 'section-heading' }, el('h2', { id: `${e.id}-title` }, `${e.id} · extension for ${e.obligation_id}`),
      el('span', { class: `status ${decided ? (e.status === 'approved' ? 'status-positive' : 'status-quality') : 'status-warning'}` },
        decided ? `${e.status[0].toUpperCase()}${e.status.slice(1)}` : `For ${e.routesTo?.name || 'the authority'}`)),
    el('dl', { class: 'metadata' },
      el('dt', {}, 'Asks'), el('dd', {}, `Move the due date from ${day(e.current_due_date)} to ${day(e.requested_due_date)}`),
      el('dt', {}, 'Requested'), el('dd', {}, `${when(e.requested_at)} by ${e.requestedBy?.name || 'the bank'}`,
        late ? el('span', { class: 'cell-note' }, 'After the due date had passed') : null),
      el('dt', {}, 'Bank\'s reason'), el('dd', {}, e.reason),
      el('dt', {}, 'Decided by'), el('dd', {}, decided
        ? [`${nameOf(e.decision.by)}, ${when(e.decision.at)}`, el('span', { class: 'cell-note' }, e.decision.reason)]
        : `${e.routesTo?.name}, who holds the directive authority for this bank's peer group`)),
    !decided && e.can ? [
      el('label', { class: 'edit-field' }, 'Reason (the bank receives it with the decision)',
        el('textarea', { rows: 2, oninput: ev => { f.reason = ev.target.value; } }, f.reason)),
      f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
      el('div', { class: 'actions' }, ['approve', 'deny'].map(d => el('button', { type: 'button', class: d === 'approve' ? 'primary' : null,
        disabled: state.busy, onclick: () => command(async () => {
          await api('POST', `/api/extensions/${e.id}/decision`, { decision: d, reason: f.reason }, { 'If-Match': String(e.revision) });
          delete state.draft[e.id];
        }, msg => { f.error = msg; }) }, d === 'approve' ? `Approve to ${day(e.requested_due_date)}` : 'Deny')))]
      : !decided ? el('p', { class: 'field-help' }, `Waiting for ${e.routesTo?.name}. ${v.verifier.name} sees it here; the decision is not theirs.`) : null);
}

function obligationPanel(o, v, cv) {
  const ag = o.agent;
  const evidence = new Set(o.checkedSinceProof ? ag?.evidence || [] : []);
  const against = ag?.status !== 'adequate';
  const f = state.draft[o.id] || (state.draft[o.id] = { reason: '' });
  const [agText, agCls] = ag ? AGENT_STATUS[ag.status] || [ag.status, 'status-neutral'] : [];
  const d = o.decision;
  const current = d && (!o.proof || d.proof === o.proof.id);
  return el('section', { class: 'panel', 'aria-labelledby': `${o.id}-title` },
    el('div', { class: 'section-heading' },
      el('h2', { id: `${o.id}-title` }, `${o.id} · ${typeLabel(cv.stage04, o.type)}`), obligationPill(o.status)),
    el('p', { class: 'requirement-text' }, o.text),
    el('dl', { class: 'metadata' },
      el('dt', {}, 'Due'), el('dd', {}, day(o.due), el('span', { class: 'cell-note' }, o.dueRule)),
      el('dt', {}, 'Proof'), el('dd', {}, o.proof
        ? [`${o.proof.id}, ${when(o.proof.at)}`, el('span', { class: `cell-note${o.proof.onTime ? '' : ' text-danger'}` },
          o.proof.onTime ? 'On time' : 'After the due date'),
        o.proofHistory.length ? el('span', { class: 'cell-note' }, `Replaces ${o.proofHistory.map(p => p.id).join(', ')}`) : null]
        : 'None yet')),
    o.proof ? el('div', { class: 'verify-grid' },
      el('div', {}, o.proof.documents.map(doc => el('div', { class: 'evidence-card' },
        el('strong', {}, doc.title), el('span', { class: 'small muted' }, `${doc.id} · ${day(doc.date)}`),
        doc.passages.map(p => el('blockquote', { class: `passage${evidence.has(p.id) ? (against ? ' passage-against' : ' passage-cited') : ''}` }, p.text,
          el('span', { class: 'cell-note' }, `${p.id.split('-').slice(-2).join('-')}${evidence.has(p.id)
            ? (against ? ' · the agent cites this against the requirement' : ' · the agent cites this as meeting it') : ''}`)))))),
      agentFinding(o, ag, agText, agCls)) : agentFinding(o, ag, agText, agCls),
    d ? el('div', { class: `decision-note${d.decision === 'correction' ? ' decision-correction' : ''}${current ? '' : ' decision-old'}` },
      el('strong', {}, d.decision === 'satisfied' ? 'Satisfied' : 'Correction requested',
        `, ${nameOf(d.by)}, ${when(d.at)}`, d.overrulesAgent ? ' · overrules the agent' : ''),
      d.reason ? el('p', { class: 'flat' }, d.reason) : null,
      current ? null : el('span', { class: 'cell-note' }, `Decided on ${d.proof || 'no proof'}; a newer proof has arrived.`)) : null,
    v.can.decide && o.status !== 'satisfied' ? decisionForm(o, v, f, current) : null);
}

function agentFinding(o, ag, agText, agCls) {
  if (!o.checkedSinceProof || !ag) {
    return el('div', { class: 'agent-finding' }, el('span', { class: 'summary-label' }, 'Proof matcher'),
      el('p', { class: 'muted flat' }, o.proof ? 'Not checked since this proof arrived.' : 'No proof to check.'));
  }
  return el('div', { class: 'agent-finding' },
    el('div', { class: 'section-heading' }, el('span', { class: 'summary-label' }, 'Proof matcher'), el('span', { class: `status ${agCls}` }, agText)),
    el('p', { class: 'flat' }, ag.reason),
    ag.checks.length ? el('ul', { class: 'check-list' }, ag.checks.map(c => el('li', {},
      el('span', { class: `status ${c.met ? 'status-positive' : c.formal ? 'status-danger' : 'status-warning'}` }, c.met ? 'Met' : 'Not met'),
      el('div', {}, el('strong', {}, c.need), el('span', {}, c.why))))) : null,
    ag.warnings.map(w => el('p', { class: 'notice notice-warning' }, w)));
}

function decisionForm(o, v, f, current) {
  const ready = o.checkedSinceProof && o.agent;
  if (!ready) return el('p', { class: 'field-help' }, 'Run the proof check first; decisions wait until it has seen the latest proof.');
  if (current && o.decision.decision === 'correction' && !o.proof) return null;
  const ag = o.agent.status;
  const send = decision => command(async () => {
    await api('POST', `/api/actions/${v.actionId}/verifications`, { obligationId: o.id, decision, reason: f.reason },
      { 'If-Match': String(v.revision) });
    delete state.draft[o.id];
  }, msg => { f.error = msg; });
  return el('div', { class: 'verify-form' },
    el('label', { class: 'edit-field' }, ag === 'adequate' ? 'Reason (needed to request a correction)'
      : 'Reason (needed either way: the agent did not find it adequate)',
    el('textarea', { rows: 2, oninput: e => { f.reason = e.target.value; } }, f.reason)),
    f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
    el('div', { class: 'actions' },
      o.proof ? el('button', { type: 'button', class: ag === 'adequate' ? 'primary' : null, disabled: state.busy,
        onclick: () => send('satisfied') }, 'Mark satisfied') : null,
      el('button', { type: 'button', class: ag === 'adequate' ? null : 'primary', disabled: state.busy,
        onclick: () => send('correction') }, 'Request a correction')));
}

/* ---------- 06 close and learn ---------- */
const KIND_LABEL = { RamVersion: 'RAM version', RamDraft: 'RAM draft', ReviewRound: 'Review round', AgentRun: 'Agent run',
  ExtensionRequest: 'Extension request', RecordsPackage: 'Records package' };
const CLOSURE_STATUS = { submitted: ['With the approver', 'status-warning'], returned: ['Returned to the verifier', 'status-quality'],
  approved: ['Closed', 'status-positive'] };

function closeTab(cv) {
  const s = cv.stage06;
  const cid = cv.concern.id;
  if (!s) {
    return el('section', { class: 'panel' }, el('p', { class: 'muted flat' }, 'A case closes once its action is issued and verified. ',
      el('a', { href: `#/case/${cid}/action` }, 'See the action')));
  }
  const clo = s.closure;
  const latest = clo?.versions[clo.versions.length - 1];
  const [label, cls] = clo ? CLOSURE_STATUS[clo.status] : s.blockers.length ? ['Not ready', 'status-neutral'] : ['Ready to recommend', 'status-neutral'];
  const nxt = latest?.nextReview || s.proposal?.nextReview;
  const out = [el('div', { class: 'assessment-summary' },
    el('div', {}, el('span', { class: 'summary-label' }, clo ? clo.id : 'Closure'), el('strong', {}, el('span', { class: `status ${cls}` }, label)),
      el('span', {}, clo?.approved_at ? `Approved by ${nameOf(clo.approved_by)}, ${when(clo.approved_at)}`
        : `Approved by the ${s.approver.label}${holders(s.approver)}`)),
    el('div', {}, el('span', { class: 'summary-label' }, 'Next review'), el('strong', {}, nxt ? day(nxt.date) : 'Set at closure'),
      el('span', {}, nxt ? `The ${quarter(nxt.period)} FRP release` : 'The first FRP release after closure')),
    el('div', {}, el('span', { class: 'summary-label' }, 'Records'),
      el('strong', {}, s.package ? (s.package.status === 'accepted' ? 'In custody' : 'Offered to the custodian') : 'Packaged at closure'),
      el('span', {}, s.package?.custody ? `Kept until ${day(s.package.custody.retainUntil)}` : `Custodian: ${s.custodian.join(', ')}`)))];
  if (s.blockers.length && !clo) {
    out.push(el('section', { class: 'panel' }, el('div', { class: 'section-heading' }, el('h2', {}, 'Not ready to close')),
      el('ul', { class: 'plain-list' }, s.blockers.map(b => el('li', {}, b))),
      el('p', { class: 'field-help' }, 'Closure is recommended once every obligation is verified. ',
        el('a', { href: `#/case/${cid}/verify` }, 'Go to Verify'))));
  }
  if (clo?.status === 'returned') {
    out.push(el('div', { class: 'notice notice-warning' }, el('strong', {}, `v${latest.version} returned by ${nameOf(latest.decided_by)}.`),
      ` ${latest.reason}`));
  }
  if (s.can.recommend) out.push(recommendForm(cv, s));
  if (clo && (clo.status !== 'returned' || !s.can.recommend)) out.push(closurePanel(s, clo, latest));
  if (s.record) out.push(continuingRecord(s.record, cv));
  if (s.package) out.push(packagePanel(s.package, s));
  if (clo && clo.versions.length > 1) out.push(closureVersions(clo));
  return out;
}

function recommendForm(cv, s) {
  const p = s.proposal;
  const f = state.draft.closure || (state.draft.closure = { outcome: p.outcome, triggers: new Set(p.triggers.map(t => t.id)), extra: '' });
  return el('section', { class: 'panel', 'aria-labelledby': 'recommend-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'recommend-title' }, 'Recommend closure'),
      el('span', { class: 'small muted' }, `To the ${s.approver.label}${holders(s.approver)}`)),
    el('label', { class: 'edit-field' }, 'Outcome (kept in the continuing record)',
      el('textarea', { rows: 4, oninput: e => { f.outcome = e.target.value; } }, f.outcome)),
    el('dl', { class: 'metadata' }, el('dt', {}, 'Next review'),
      el('dd', {}, `${day(p.nextReview.date)}, the ${quarter(p.nextReview.period)} release`, el('span', { class: 'cell-note' }, p.nextReview.rule))),
    el('fieldset', { class: 'trigger-set' }, el('legend', {}, 'Carry into the next cycle'),
      p.triggers.map(t => el('label', { class: 'passage-choice' },
        el('input', { type: 'checkbox', checked: f.triggers.has(t.id), onchange: e => { e.target.checked ? f.triggers.add(t.id) : f.triggers.delete(t.id); } }),
        el('span', {}, t.text))),
      el('label', { class: 'edit-field' }, 'Another trigger (optional)',
        el('input', { type: 'text', value: f.extra, oninput: e => { f.extra = e.target.value; } }))),
    f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
    el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(async () => {
      await api('POST', `/api/cases/${cv.concern.id}/closure`, { outcome: f.outcome, triggerIds: p.triggers.filter(t => f.triggers.has(t.id)).map(t => t.id),
        extraTrigger: f.extra }, { 'If-Match': String(cv.revision) });
      delete state.draft.closure;
    }, msg => { f.error = msg; }) }, 'Recommend closure')),
    el('p', { class: 'field-help' }, 'Approving it closes the concern, adds this outcome to the bank\'s continuing record and packages the case\'s records for the custodian.'));
}

function closurePanel(s, clo, v) {
  const f = state.draft[clo.id] || (state.draft[clo.id] = { reason: '' });
  const approved = clo.status === 'approved';
  return el('section', { class: 'panel', 'aria-labelledby': 'closure-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'closure-title' },
      approved ? `Closed ${when(clo.approved_at)}` : `Closure recommendation v${v.version}`),
    el('span', { class: 'small muted' }, `By ${nameOf(v.submitted_by)}, ${when(v.submitted_at)} · hash ${v.hash}`)),
    el('p', { class: 'requirement-text' }, v.outcome),
    el('dl', { class: 'metadata' }, el('dt', {}, 'Next review'), el('dd', {}, `${day(v.nextReview.date)}, the ${quarter(v.nextReview.period)} release`),
      el('dt', {}, 'Triggers'), el('dd', {}, el('ul', { class: 'plain-list' }, v.triggers.map(t => el('li', {}, t.text))))),
    s.gates ? el('ul', { class: 'gate-list', 'aria-label': 'Closure checks' }, s.gates.map(g => el('li', {},
      el('span', { class: `status ${g.state === 'pass' ? 'status-positive' : 'status-danger'}` }, g.state === 'pass' ? 'Pass' : 'Not met'),
      el('div', {}, el('strong', {}, g.label), el('span', {}, g.detail))))) : null,
    clo.status === 'submitted' ? (s.can.decide ? [
      el('label', { class: 'edit-field' }, 'Reason (needed to return it)',
        el('textarea', { rows: 2, oninput: e => { f.reason = e.target.value; } }, f.reason)),
      f.error ? el('p', { class: 'form-error', role: 'alert' }, f.error) : null,
      el('div', { class: 'actions' }, ['approve', 'return'].map(d => el('button', { type: 'button', class: d === 'approve' ? 'primary' : null,
        disabled: state.busy, onclick: () => command(async () => {
          await api('POST', `/api/closures/${clo.id}/decision`, { decision: d, version: v.version, reason: f.reason }, { 'If-Match': String(clo.revision) });
          delete state.draft[clo.id];
        }, msg => { f.error = msg; }) }, d === 'approve' ? `Approve closure v${v.version}` : `Return to ${nameOf(v.submitted_by)}`)))]
      : el('p', { class: 'field-help' }, `Waiting for ${s.approver.names.join(', ')}. The server checks each condition again at approval.`)) : null);
}

function continuingRecord(rec, cv) {
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, `Continuing record, ${cv.institution.name}`),
      el('span', { class: 'small muted' }, `${rec.id} · ${plural(rec.entries.length, 'closed concern')}`)),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Concern'), el('th', { scope: 'col' }, 'Outcome'),
        el('th', { scope: 'col' }, 'Next review'), el('th', { scope: 'col' }, 'Triggers'))),
      el('tbody', {}, rec.entries.map(e => el('tr', {},
        el('th', { scope: 'row', class: 'nowrap' }, e.concern, el('span', { class: 'cell-note' }, `Closed ${day(e.closed_at)}`)),
        el('td', {}, e.outcome, el('span', { class: 'cell-note' }, `${e.action} · ${e.obligations.join(', ')} · rests on ${e.ramVersion}`)),
        el('td', { class: 'nowrap' }, day(e.nextReview.date), el('span', { class: 'cell-note' }, quarter(e.nextReview.period))),
        el('td', {}, el('ul', { class: 'plain-list' }, e.triggers.map(t => el('li', {}, t.text))))))))));
}

function packagePanel(pkg, s) {
  const groups = {};
  for (const i of pkg.items) (groups[i.kind] = groups[i.kind] || []).push(i);
  const accepted = pkg.status === 'accepted';
  return el('section', { class: 'panel', 'aria-labelledby': 'package-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'package-title' }, `Records package ${pkg.id}`),
      el('span', { class: `status ${accepted ? 'status-positive' : 'status-warning'}` }, accepted ? 'In custody' : `Offered to ${s.custodian.join(', ')}`)),
    el('dl', { class: 'metadata' },
      el('dt', {}, 'Built'), el('dd', {}, when(pkg.built_at)),
      el('dt', {}, 'Package hash'), el('dd', { class: 'small' }, pkg.hash),
      el('dt', {}, 'Audit entries'), el('dd', {}, `${pkg.audit.entries}, hash ${pkg.audit.hash}`),
      el('dt', {}, 'Classification'), el('dd', {}, pkg.classification),
      accepted ? [el('dt', {}, 'Custody'), el('dd', {}, `${nameOf(pkg.custody.by)}, ${when(pkg.custody.at)}`,
        el('span', { class: 'cell-note' }, pkg.custody.verified)),
      el('dt', {}, 'Retention'), el('dd', {}, `Until ${day(pkg.custody.retainUntil)}`, el('span', { class: 'cell-note' }, pkg.custody.rule))] : null),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Record'), el('th', { scope: 'col' }, 'Count'), el('th', { scope: 'col' }, 'Items and hashes'))),
      el('tbody', {}, Object.entries(groups).map(([kind, items]) => el('tr', {},
        el('th', { scope: 'row', class: 'nowrap' }, KIND_LABEL[kind] || kind), el('td', {}, items.length),
        el('td', { class: 'small' }, items.map(i => `${i.id} ${i.hash}${i.immutable ? '' : ` r${i.revision}`}`).join(' · '))))))),
    s.can.accept ? [el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: () => command(() =>
      api('POST', `/api/records-packages/${pkg.id}/acceptance`, null, { 'If-Match': String(pkg.revision) })) }, 'Verify hashes and take custody')),
    el('p', { class: 'field-help' }, 'The platform recomputes every record\'s hash and the audit hash first, and refuses custody if anything changed.')]
      : !accepted ? el('p', { class: 'field-help' }, `The records custodian${holders({ label: 'records custodian', names: s.custodian })} takes custody.`) : null);
}

function closureVersions(clo) {
  return el('section', { class: 'panel' }, el('div', { class: 'section-heading' }, el('h2', {}, 'Recommendation versions')),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Version'), el('th', { scope: 'col' }, 'Submitted'), el('th', { scope: 'col' }, 'Decision'))),
      el('tbody', {}, clo.versions.map(v => el('tr', {}, el('th', { scope: 'row' }, `v${v.version}`), el('td', {}, when(v.submitted_at)),
        el('td', {}, v.decided_at ? [el('span', { class: `status ${v.status === 'approved' ? 'status-positive' : 'status-quality'}` }, v.status),
          ` ${nameOf(v.decided_by)}, ${when(v.decided_at)}`, v.reason ? el('span', { class: 'cell-note' }, v.reason) : null]
          : el('span', { class: 'muted' }, 'Waiting'))))))));
}

/* ---------- the case record ---------- */
function recordTab(cv) {
  const stageOf = a => STAGE_OF[a.action] || (/^(closure|concern|record|records)\./.test(a.action) || /^(CLS|PKG)-/.test(a.subject) ? '06'
    : /^(proof|obligation|extension)\./.test(a.action) || /^(PRF|EXT)-/.test(a.subject) ? '05'
    : /^(ACT|OBL)-/.test(a.subject) ? '04' : '03');
  const STAGE_OF = { 'signal.raised': '01', 'frp.locked': '01', 'concern.opened': '01', 'request.sent': '02', 'reply.received': '02',
    'reply.item_matched': '02' };
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, `Record of ${cv.concern.id}`),
      el('div', { class: 'actions' },
        el('span', { class: 'small muted' }, `${plural(cv.record.length, 'entry')}, append-only · oldest first`.replace('entrys', 'entries')),
        el('a', { class: 'btn', href: `/report.html?case=${encodeURIComponent(cv.concern.id)}`,
          target: '_blank', rel: 'noopener' }, 'Export comprehensive report'))),
    el('div', { class: 'table-scroll' }, el('table', { class: 'record-table' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Stage'), el('th', { scope: 'col' }, 'When'), el('th', { scope: 'col' }, 'Who'),
        el('th', { scope: 'col' }, 'What'), el('th', { scope: 'col' }, 'Subject'), el('th', { scope: 'col' }, 'Reason'))),
      el('tbody', {}, cv.record.map(a => el('tr', {},
        el('td', {}, stageOf(a)), el('td', { class: 'nowrap' }, when(a.at)),
        el('td', {}, a.actor_id === 'U-SYSTEM' ? 'System' : /^U-INS\d+-CO$/.test(a.actor_id) ? `${cv.institution.name}, compliance officer`
          : nameOf(a.actor_id)), el('td', {}, a.action.replace(/[._]/g, ' ')),
        el('td', { class: 'small' }, a.subject), el('td', {}, a.reason || '')))))));
}

/* =================================================================== the INS-0003 approval */
function approvalScreen() {
  const v = state.asmView;
  shell(v.institution, v.assessment.period, ['Approvals', v.institution.name, `RAM ${quarter(v.assessment.period)}`]);
  const cur = v.rams.current;
  const prior = v.rams.prior;
  const lab = v.labels;
  const scale = k => (k === 'qrm' || k === 'rating' ? lab.qrm : lab.inherentRisk);
  const latest = v.assessment.versions[v.assessment.versions.length - 1];
  const overrideRow = (o, period) => [el('dt', {}, `Override, ${quarter(period)}`),
    el('dd', {}, `${lab.qrm[o.rating]}, by ${nameOf(o.by)}${o.at ? ` on ${day(o.at)}` : ''}: “${o.reason}”`)];
  return [
    el('header', { class: 'page-heading' },
      el('div', {}, el('h1', {}, `RAM ${quarter(v.assessment.period)} · ${v.institution.name}`),
        el('p', {}, `${v.assessment.id} · ${v.institution.peer_group_label || v.institution.peer_group} · prepared by ${v.assessment.preparer.name} · `,
          `for approval by ${v.assessment.approver.name}`))),
    errorNote(),
    el('div', { class: 'assessment-summary' },
      el('div', {}, el('span', { class: 'summary-label' }, 'Composite rating'), el('strong', {}, `${cur.compositeRating} (${vname(cur.id)})`),
        el('span', {}, `Approved ${quarter(prior?.period)}: ${prior?.compositeRating || 'n/a'}`)),
      el('div', {}, el('span', { class: 'summary-label' }, 'Institutional support'), el('strong', {}, cur.overallSupport),
        el('span', {}, cur.supportOverridden ? `Calculated ${cur.calculatedSupport}, overridden (R03)` : 'As calculated')),
      el('div', {}, el('span', { class: 'summary-label' }, 'Overall net risk'), el('strong', {}, cur.overallNetRisk),
        el('span', {}, `${vname(latest.version_id)} ${latest.status} ${when(latest.submitted_at)}`))),
    approvalPanel(v.approval),
    el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, `Changes since the approved ${quarter(prior?.period)} RAM (R21)`),
        el('span', { class: 'small muted' }, plural(v.changes.length, 'entry changed').replace('entrys changed', 'entries changed'))),
      v.changes.length ? el('div', { class: 'table-scroll' }, el('table', {},
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Entry'), el('th', { scope: 'col' }, 'Rating'),
          el('th', { scope: 'col' }, quarter(prior?.period)), el('th', { scope: 'col' }, quarter(v.assessment.period)))),
        el('tbody', {}, v.changes.flatMap(ch => ['inherentRisk', 'qrm', 'netRisk', 'rating']
          .filter(k => ch.prior[k] !== undefined && ch.prior[k] !== ch.current[k])
          .map(k => el('tr', {}, el('th', { scope: 'row' }, entryName(ch)), el('td', {}, FIELDS[k] || 'Support rating'),
            el('td', {}, scale(k)[ch.prior[k]]), el('td', {}, scale(k)[ch.current[k]]))))))) : el('p', { class: 'muted flat' }, 'No rating changed.'),
      cur.override || prior?.override ? el('dl', { class: 'metadata override-list' },
        cur.override ? overrideRow(cur.override, v.assessment.period) : null,
        prior?.override ? overrideRow(prior.override, prior.period) : null) : null),
    contextTable(v.context),
    versionsPanel(v.assessment)];
}

/* =================================================================== render and load */
function render() {
  const screen = document.getElementById('screen');
  if (state.error && !state.session) {
    screen.replaceChildren(el('section', { class: 'panel' }, el('h1', {}, 'Workspace unavailable'), el('p', {}, state.error)));
    return;
  }
  const r = route();
  let body = null;
  if (r?.kind === 'home') {
    body = homeScreen();
  } else if (r?.kind === 'intake') {
    body = intakeScreen();
  } else if (r?.kind === 'case' && state.caseView) {
    const v = state.roundView;
    if (v) {
      const byLabel = r.comment && v.comments.find(c => c.label === r.comment);
      if (byLabel) state.selected = byLabel.comment_id;
      if (!v.comments.some(c => c.comment_id === state.selected)) state.selected = v.comments[0]?.comment_id;
    }
    body = caseScreen();
  } else if (r?.kind === 'approval' && state.asmView) {
    body = approvalScreen();
  }
  if (body) screen.replaceChildren(...[body].flat(Infinity).filter(Boolean));
}

async function load() {
  const r = route();
  if (!r) { location.replace(DEFAULT); return; }
  try {
    let session = await api('GET', '/api/session');
    if (!session.users.some(u => u.id === state.user && u.menuOrder)) {  // a user no longer in the identity menu
      state.user = 'U-TERESA';
      localStorage.setItem('demoUser', state.user);
      session = await api('GET', '/api/session');
    }
    const [notices, work] = await Promise.all([api('GET', '/api/notifications'), api('GET', '/api/work')]);
    Object.assign(state, { session, notices, work });
    if (r.kind === 'case') {
      const cv = await api('GET', `/api/cases/${encodeURIComponent(r.id)}`);
      const chosen = r.round ? cv.rounds.find(x => x.number === r.round) : null;
      const rid = chosen ? chosen.id : cv.currentRound;
      state.caseView = cv;
      state.roundView = rid && r.tab === 'review' ? await api('GET', `/api/review-rounds/${rid}`) : null;
    } else if (r.kind === 'approval') {
      state.asmView = await api('GET', `/api/assessments/${encodeURIComponent(r.id)}`);
    }
  } catch (e) {
    state.error = `The record could not be loaded: ${e.message}`;
  }
  render();
}

function dialogs() {
  const open = id => () => { const d = document.getElementById(id); if (!d.open) d.showModal(); };
  document.getElementById('who').onclick = open('settings');
  document.getElementById('nav-settings').onclick = open('settings');
  document.getElementById('bell').onclick = open('notices');
  for (const d of document.querySelectorAll('dialog')) {
    d.addEventListener('click', e => { if (e.target.closest('[data-close]') || e.target === d) d.close(); });
  }
}

let lastRoute = routeKey(route());
window.addEventListener('hashchange', () => {
  const k = routeKey(route());
  if (k === lastRoute) { render(); return; }
  lastRoute = k;
  document.getElementById('main').scrollTop = 0;
  Object.assign(state, { error: null, returnForm: null, matchForm: null });
  load();
});
dialogs();
load();
