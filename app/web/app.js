'use strict';
/* RAM review screen (stage 03), laid out like the main prototype's supervisory workspace:
   context bar, breadcrumbs, page heading, record tabs, summary strip, panels and tables.
   Plain DOM, no framework. Every string from the record is inserted as text, never as HTML. */

const ROUND = 'RND-INS-0007-2026Q3-1';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DIGITS = { roa: 2, nim: 2, npl_coverage: 0, liquid_assets_to_deposits: 0, loans_to_deposits: 0, cost_to_income: 0 };
const STATUS = {
  resolved: ['Resolved', 'status-positive'], partly_resolved: ['Partly resolved', 'status-warning'],
  unresolved: ['Unresolved', 'status-danger'], cannot_judge: ['Cannot judge', 'status-quality'],
  unchecked: ['Not checked', 'status-neutral'],
};
const OUTCOME = { BLOCKED: 'Blocked', OPEN_ITEMS: 'Open items', ALL_RESOLVED: 'All resolved', FAILED: 'Check failed' };
const FIELDS = {
  inherentRisk: 'Inherent risk', qrm: 'Quality of risk management', netRisk: 'Net risk', writeUp: 'Write-up',
  'notebooks/inherentRisk': 'Inherent-risk narrative', 'notebooks/qrm': 'QRM narrative',
  ilsWriteUps: 'Support write-up', 'x_prototype/ilsCitations': 'Support citations', overallIlsOverride: 'Support override',
  institutionalSupport: 'Support rating', assessmentRecords: 'Findings',
};
const AREAS = { credit: 'Credit', operational: 'Operational', 'market-conduct': 'Market conduct', market: 'Market',
  liquidity: 'Liquidity', irrbb: 'IRRBB', 'bank-wide': 'Bank-wide (MLTFPF)' };
const TABS = [['comments', 'Comments'], ['context', 'Ratings and context'], ['agent', 'Agent run'], ['record', 'Record']];
const SPRITE = '/assets/icons/sprite.svg';

const state = {
  user: localStorage.getItem('demoUser') || 'U-TERESA',
  session: null, view: null, audit: [], notices: [], selected: null,
  openCits: new Set(), draft: {}, busy: false, error: null,
};

/* ---------- helpers ---------- */
function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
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

function quarter(p) {
  return p ? `Q${p.slice(-1)} ${p.slice(0, 4)}` : '';
}

function pct(ind, v) {
  if (v === null || v === undefined) return 'n/a';
  return `${(v * 100).toFixed(DIGITS[ind] ?? 1)}%`;
}

function key() {
  return (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));
}

async function api(method, path, body, headers) {
  const res = await fetch(path, {
    method,
    headers: { 'X-Demo-User': state.user, ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(method === 'POST' ? { 'Idempotency-Key': key() } : {}), ...(headers || {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(data.error?.message || 'The server refused the request.'), data.error || {});
  return data;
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
  const [tab, comment] = location.hash.replace(/^#\/?/, '').split('/');
  return { tab: TABS.some(([t]) => t === tab) ? tab : 'comments', comment: comment || null };
}

function changedFigure(c) {
  return c.stale && Math.abs(c.stale.value - c.value) > 5e-7;
}

function restsOnChanged(c) {  // narrow rule: the finding's evidence includes a figure that changed
  return c.agent?.warnings.some(w => w.includes('that changed in'));
}

function citesReplaced(c) {  // broad rule: anything near the anchor cites the replaced return
  return c.agent?.warnings.some(w => w.includes('since replaced'));
}

/* ---------- field labels and values ---------- */
function fieldOf(path) {
  const parts = path.split('/').filter(Boolean);
  if (parts[0] === 'entries') return FIELDS[parts.slice(2).join('/')] || parts.slice(2).join(' ');
  if (parts[0] === 'institutionalSupport' || parts[0] === 'ilsWriteUps') return `${FIELDS[parts[0]]}: ${parts[1]}`;
  if (parts[0] === 'x_prototype') return `${FIELDS['x_prototype/ilsCitations']}: ${parts[2] || ''}`;
  return FIELDS[parts[0]] || path;
}

function anchorOf(c, view) {
  const parts = c.target.split('/').filter(Boolean);
  if (!parts.length) return ['The RAM as a whole', ''];
  if (parts[0] === 'entries') {
    const r = view.ratings[parts[1]] || {};
    const area = AREAS[r.riskArea] || r.riskArea || '';
    return [r.activity && r.activity !== area ? `${r.activity} · ${area}` : area || 'Entry', fieldOf(c.target)];
  }
  if (parts[0] === 'institutionalSupport') return ['Institutional support', parts[1]];
  return [fieldOf(c.target), ''];
}

function ratingLabel(path, v) {
  const labels = state.view.labels;
  if (/\/(inherentRisk|netRisk)$/.test(path)) return labels.inherentRisk[v];
  if (/\/qrm$/.test(path) || path.startsWith('/institutionalSupport/')) return labels.qrm[v];
  return String(v);
}

function sources(cits, scope) {
  if (!cits || !cits.length) return el('p', { class: 'muted small flat' }, 'No sources cited');
  const box = el('div', { class: 'sources' });
  for (const c of cits) {
    const info = state.view.citations[c.id] || c;
    const id = `${scope}|${c.id}`;
    const open = state.openCits.has(id);
    let label;
    if (info.kind === 'frp_indicator') label = `${info.name}, ${quarter(info.period)} return v${info.version}`;
    else if (info.kind === 'peer_statistic') label = `${info.peerGroup} median, ${info.name}`;
    else label = info.document ? info.document.replace(/ \(extract\)$/, '') : c.passageId;
    box.append(el('button', {
      class: `source${info.stale ? ' source-stale' : ''}`, 'aria-expanded': open ? 'true' : 'false', type: 'button',
      title: info.stale ? 'Cites a return that has since been replaced' : 'Show the source',
      onclick: () => { open ? state.openCits.delete(id) : state.openCits.add(id); render(); },
    }, icon('file', 16), label, info.stale ? el('span', { class: 'status status-danger' }, 'Replaced') : null));
    if (open) {
      let body;
      if (info.kind === 'passage') {
        body = [el('blockquote', {}, info.text || 'Passage not found.'),
          el('p', { class: 'field-help flat' }, `${info.passageId} · ${info.documentDate ? when(info.documentDate) : ''} · `,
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

function valueNode(path, v, scope) {
  if (v === null || v === undefined) return el('span', { class: 'muted' }, 'Not present');
  if (typeof v === 'number') return el('strong', {}, ratingLabel(path, v), el('span', { class: 'muted' }, ` (${v})`));
  if (typeof v === 'string') return el('p', { class: 'flat' }, v || '(empty)');
  if (Array.isArray(v)) {
    if (!v.length) return el('span', { class: 'muted' }, 'None');
    if (v[0].kind) return sources(v, scope);
    return v.map((r, i) => el('div', { class: 'evidence-card' },
      el('strong', {}, r.title),
      el('p', { class: 'flat' }, r.details),
      r.x_proposedAction ? el('p', { class: 'flat' }, el('span', { class: 'muted' }, 'Proposed action: '), r.x_proposedAction.text, ' ',
        r.x_proposedAction.targetDate ? `Target ${when(r.x_proposedAction.targetDate)}.` : el('span', { class: 'status status-warning' }, 'No target date')) : null,
      sources(r.x_citations, `${scope}/${i}`)));
  }
  if ('cards' in v) {
    return [v.overallAssessment ? el('p', { class: 'flat lead-line' }, v.overallAssessment) : null,
      v.cards.length ? v.cards.map((c, i) => el('div', { class: 'evidence-card' }, el('strong', {}, c.title), el('p', { class: 'flat' }, c.text),
        sources(c.citations, `${scope}/${i}`))) : el('span', { class: 'muted' }, 'No evidence cards')];
  }
  if ('rating' in v && 'reason' in v) return el('span', {}, `Overridden to ${state.view.labels.qrm[v.rating]}: ${v.reason}`);
  return el('code', {}, JSON.stringify(v));
}

/* ---------- shell ---------- */
function shell(v) {
  const s = state.session;
  const me = s.users.find(u => u.id === state.user);
  document.getElementById('identity-name').textContent = me ? me.name : '';
  const sel = document.getElementById('user');
  sel.replaceChildren(...s.users.map(u => el('option', { value: u.id, selected: u.id === state.user }, `${u.name} · ${u.title}`)));
  sel.onchange = () => { state.user = sel.value; localStorage.setItem('demoUser', sel.value); state.draft = {}; load(); };
  document.getElementById('clock').value = when(s.clock);

  const count = document.getElementById('bell-count');
  count.textContent = state.notices.length ? String(state.notices.length) : '';
  count.hidden = !state.notices.length;
  document.getElementById('notices-for').textContent = me ? `For ${me.name}` : '';
  document.getElementById('notice-list').replaceChildren(...(state.notices.length
    ? [el('table', {}, el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'When'), el('th', { scope: 'col' }, 'Notice'))),
      el('tbody', {}, state.notices.map(n => el('tr', {}, el('td', { class: 'nowrap' }, when(n.at)), el('td', {}, n.text)))))]
    : [el('p', { class: 'muted' }, 'No notices for you.')]));

  const inst = v.institution;
  const ctx = document.getElementById('contextbar');
  ctx.replaceChildren(
    el('label', { class: 'institution-control' }, 'Institution',
      el('select', { disabled: true }, el('option', {}, `${inst.name} · ${inst.id.replace('INS-', '')}`))),
    el('label', {}, 'Reporting period', el('select', { disabled: true }, el('option', {}, quarter(v.assessment.period)))),
    el('div', { class: 'clock-context' }, icon('clock'),
      el('span', {}, el('span', { class: 'summary-label' }, 'Demo clock'), el('strong', {}, when(s.clock))),
      s.nextArrival ? el('button', { type: 'button', onclick: async () => {
        try { await api('POST', '/api/demo/clock', { to: s.nextArrival.at }); await load(); } catch (e) { state.error = e.message; render(); }
      } }, `Advance to ${s.nextArrival.at.slice(11, 16)} · amended return due`) : null));

  document.getElementById('crumbs').replaceChildren(
    el('span', {}, 'RAM review'), el('span', { 'aria-hidden': 'true' }, '/'),
    el('span', {}, inst.name), el('span', { 'aria-hidden': 'true' }, '/'),
    el('span', {}, `Review round ${v.round.number || 1}`));
}

/* ---------- page parts ---------- */
function heading(v) {
  const can = v.can.runCheck;
  const run = el('button', { class: 'primary', type: 'button', disabled: !can || state.busy, onclick: async () => {
    state.busy = true; render();
    try { await api('POST', `/api/review-rounds/${ROUND}/agent-runs`, null, { 'If-Match': String(v.revision) }); state.busy = false; await load(); }
    catch (e) { state.error = e.message; } finally { state.busy = false; render(); }
  } }, icon('check', 18), state.busy ? 'Checking…' : v.runCount ? 'Run the check again' : 'Check v2 against the comments');
  return el('header', { class: 'page-heading' },
    el('div', {},
      el('h1', {}, v.concern ? v.concern.title : 'RAM review'),
      el('p', {}, `${v.institution.name} · ${quarter(v.assessment.period)} · ${[v.concern?.id, v.assessment.id].filter(Boolean).join(' · ')}`)),
    el('div', { class: 'heading-action' }, run,
      !can ? el('p', { class: 'field-help flat' }, `Only ${v.round.preparer.name} or ${v.round.reviewer.name} can run the check.`) : null));
}

function tabs(current) {
  return el('nav', { class: 'record-tabs', 'aria-label': 'Review views' },
    TABS.map(([id, name]) => el('a', { href: `#/${id}`, 'aria-current': id === current ? 'page' : null }, name)));
}

function summary(v) {
  const r = v.run;
  const rams = v.rams;
  return el('div', { class: 'assessment-summary' },
    el('div', {}, el('span', { class: 'summary-label' }, 'Review round'),
      el('strong', {}, `Round ${v.round.number || 1} · v2 resubmitted`),
      el('span', {}, `Returned by ${v.round.reviewer.name} ${when(v.round.returnedAt)} · resubmitted by ${v.round.preparer.name} ${when(v.round.resubmittedAt)}`)),
    el('div', {}, el('span', { class: 'summary-label' }, 'Comment check'),
      el('strong', {}, r ? OUTCOME[r.outcome] || r.outcome : 'Not run'),
      el('span', {}, r ? `Run ${v.runCount} · ${when(r.run_at)} · AI-assisted, decides nothing` : 'Compares v2 with each comment; a person decides.')),
    el('div', {}, el('span', { class: 'summary-label' }, 'Composite rating'),
      el('strong', {}, `${rams.after?.compositeRating || 'n/a'} (v2)`),
      el('span', {}, `Approved ${quarter(v.context.priorPeriod)}: ${rams.prior?.compositeRating || 'n/a'} · v1: ${rams.before?.compositeRating || 'n/a'}`)));
}

function stages(v) {
  const short = ts => when(ts).replace(/ 2026|, \d\d:\d\d/g, '');
  return el('ol', { class: 'stage-track', 'aria-label': 'Supervisory stages' }, v.stages.map(s => el('li', { class: `stage-${s.state}` },
    el('span', { class: 'eyebrow' }, s.code),
    el('strong', {}, s.name),
    el('span', { class: 'small muted' }, s.started ? (s.last && s.last !== s.started ? `${short(s.started)} to ${short(s.last)}` : short(s.started))
      : 'Not started'),
    s.state === 'current' ? el('span', { class: 'visually-hidden' }, ' (current stage)') : null)));
}

function banner(v) {
  const r = v.run;
  const label = id => id.slice(-2);
  if (v.round.reopened) {
    const stale = Object.values(v.citations).filter(changedFigure);
    const resting = v.comments.filter(restsOnChanged).map(c => c.label);
    const citing = v.comments.filter(citesReplaced).map(c => c.label);
    return el('div', { class: 'notice notice-error', role: 'status' }, el('strong', {}, 'Review reopened.'),
      el('span', {}, `${v.round.reopened.submission} arrived ${when(v.round.reopened.at)} and replaced the return this RAM cites. `,
        `${stale.length} cited figure${stale.length === 1 ? '' : 's'} changed; sources from the replaced return are marked "Replaced". `,
        r && r.run_at >= v.round.reopened.at
          ? `Checked again ${when(r.run_at)}: ` + (resting.length ? `${resting.join(', ')} rest on a changed figure.`
            : citing.length ? `${citing.join(', ')} cite the replaced return.` : 'no comment rests on it.')
          : 'Run the check again to see which findings rest on them.'));
  }
  if (!r) return el('div', { class: 'notice notice-neutral', role: 'status' },
    'Not checked yet. The agent compares v2 with each comment and reports what it finds. It never changes the RAM and never decides.');
  if (r.outcome === 'BLOCKED') {
    return el('div', { class: 'notice notice-warning', role: 'status' }, el('strong', {}, `Blocked on ${r.blocked_on.map(label).join(', ')}.`),
      el('span', {}, 'It cannot be judged from the record. ', r.open_items.length ? `Open: ${r.open_items.map(label).join(', ')}. ` : '',
        `${v.round.preparer.name} has been notified.`));
  }
  if (r.outcome === 'OPEN_ITEMS') return el('div', { class: 'notice notice-warning', role: 'status' }, el('strong', {}, 'Open items.'), `${r.open_items.map(label).join(', ')} need attention.`);
  if (r.outcome === 'ALL_RESOLVED') return el('div', { class: 'notice', role: 'status' }, el('strong', {}, 'Every comment resolved.'), 'You still decide each one.');
  return el('div', { class: 'notice notice-error', role: 'status' }, el('strong', {}, 'Check failed.'), 'The versions do not form a returned and resubmitted pair.');
}

/* ---------- comments tab ---------- */
function commentList(v) {
  return el('section', { class: 'panel comment-list', 'aria-labelledby': 'comments-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'comments-title' }, 'Review comments'),
      el('span', { class: 'small muted' }, `${v.comments.length} on v1 · ${v.comments.filter(c => c.decision?.decision === 'close').length} closed`)),
    el('div', { class: 'table-scroll' }, el('table', { class: 'queue-table' },
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Comment'), el('th', { scope: 'col' }, 'Agent finding'), el('th', { scope: 'col' }, 'Decision'))),
      el('tbody', {}, v.comments.map(c => {
        const [where] = anchorOf(c, v);
        const current = c.comment_id === state.selected;
        return el('tr', { class: current ? 'selected' : null },
          el('td', {}, el('a', { href: `#/comments/${c.label}`, 'aria-current': current ? 'true' : null },
            el('strong', {}, c.label), ` · ${where}`), el('span', { class: 'cell-note clamp' }, c.text)),
          el('td', {}, pill(c.agent?.status)),
          el('td', { class: 'nowrap' }, decisionPill(c.decision)));
      })))));
}

function finding(c) {
  const a = c.agent;
  if (!a) return el('div', { class: 'agent-block' }, el('p', { class: 'eyebrow' }, 'Agent finding · AI-assisted'),
    el('p', { class: 'muted flat' }, 'The agent has not checked this comment yet.'));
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
      w.replace(/ at (\/\S+)$/, (m, path) => ` in the ${fieldOf(path.replace(/\/(cards|citations)\/.*$/, ''))}.`))));
}

function diff(c, v) {
  if (c.target === '/') return el('p', { class: 'muted' }, 'This comment is about the RAM as a whole, so there is no single field to compare.');
  const blank = x => x === null || x === undefined || x === '';
  const rows = c.paths.filter(p => !(blank(p.before) && blank(p.after)));
  return el('div', { class: 'table-scroll' }, el('table', { class: 'diff-table' },
    el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Field'),
      el('th', { scope: 'col' }, `v1 · returned ${when(v.rams.before.date)}`),
      el('th', { scope: 'col' }, `v2 · resubmitted ${when(v.rams.after.date)}`))),
    el('tbody', {}, rows.map(p => {
      const changed = JSON.stringify(p.before) !== JSON.stringify(p.after);
      return el('tr', {},
        el('th', { scope: 'row' }, fieldOf(p.path)),
        el('td', {}, valueNode(p.path, p.before, `b${p.path}`)),
        el('td', { class: changed ? 'changed-cell' : null },
          changed ? el('span', { class: 'status status-neutral' }, 'Changed') : null, valueNode(p.path, p.after, `a${p.path}`)));
    }))));
}

function entryRatings(c, v) {
  const parts = c.target.split('/').filter(Boolean);
  const entry = parts[0] === 'entries' ? v.ratings[parts[1]] : parts[0] === 'institutionalSupport' ? v.ratings[`support:${parts[1]}`] : null;
  if (!entry) return null;
  const lab = v.labels;
  const rate = (x, k) => x ? (k === 'qrm' || 'rating' in x ? lab.qrm[x[k] ?? x.rating] : lab.inherentRisk[x[k]]) : 'n/a';
  const rows = 'rating' in (entry.before || {}) ? [['Rating', 'rating']] : [['Inherent risk', 'inherentRisk'], ['QRM', 'qrm'], ['Net risk', 'netRisk']];
  return [el('h3', {}, `Ratings · ${[entry.activity, AREAS[entry.riskArea] || entry.riskArea].filter((x, i, a) => x && a.indexOf(x) === i).join(', ')}`),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, ''), el('th', { scope: 'col' }, `Approved ${quarter(v.context.priorPeriod)}`),
        el('th', { scope: 'col' }, 'v1'), el('th', { scope: 'col' }, 'v2'))),
      el('tbody', {}, rows.map(([n, k]) => el('tr', {}, el('th', { scope: 'row' }, n), el('td', {}, rate(entry.prior, k)), el('td', {}, rate(entry.before, k)),
        el('td', {}, rate(entry.after, k), entry.after && entry.before && entry.after[k] !== entry.before[k] ? el('span', { class: 'status status-neutral moved' }, 'Changed') : null))))))];
}

function decide(c, v) {
  if (!v.can.decide) {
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
      el('div', { class: 'actions' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: async () => {
        state.busy = true;
        try {
          await api('POST', `/api/review-rounds/${ROUND}/decisions`, { commentId: c.comment_id, decision: draft.decision, reason: draft.reason },
            { 'If-Match': String(v.revision) });
          delete state.draft[c.comment_id];
          state.busy = false;
          await load();
        } catch (e) { draft.error = e.message; state.draft[c.comment_id] = draft; } finally { state.busy = false; render(); }
      } }, 'Record decision'))] : null);
}

function detail(v) {
  const c = v.comments.find(x => x.comment_id === state.selected) || v.comments[0];
  const [where, field] = anchorOf(c, v);
  return el('section', { class: 'panel comment-detail', 'aria-labelledby': 'detail-title' },
    el('div', { class: 'section-heading' }, el('h2', { id: 'detail-title' }, `${c.label} · ${where}`), decisionPill(c.decision)),
    el('dl', { class: 'metadata' },
      field ? [el('dt', {}, 'Field'), el('dd', {}, field)] : null,
      el('dt', {}, 'Comment by'), el('dd', {}, `${c.authorName}, ${when(c.created_at)}`)),
    el('blockquote', { class: 'comment-text' }, c.text),
    finding(c),
    c.response ? el('div', { class: 'response' },
      el('p', { class: 'eyebrow' }, `${v.round.preparer.name}'s response`),
      el('p', { class: 'flat' }, `“${c.response}”`, ' ', c.agent?.response_not_supported ? el('span', { class: 'status status-danger' }, 'Not borne out by v2') : null),
      el('p', { class: 'field-help flat' }, 'Recorded, not used as evidence.')) : null,
    el('h3', {}, 'What changed'), diff(c, v),
    entryRatings(c, v),
    decide(c, v));
}

/* ---------- other tabs ---------- */
function contextTab(v) {
  const ctx = v.context;
  const rams = v.rams;
  const comp = (k, name) => el('div', {}, el('span', { class: 'summary-label' }, name), el('strong', {}, rams[k]?.compositeRating || 'n/a'),
    el('span', {}, rams[k] ? `Net risk ${rams[k].overallNetRisk.toLowerCase()} · support ${rams[k].overallSupport.toLowerCase()}` : ''));
  return [
    el('section', { class: 'panel' },
      el('div', { class: 'section-heading' }, el('h2', {}, 'Calculated RAM ratings'),
        el('span', { class: 'status status-warning' }, 'Interim BSP methodology · not validated')),
      el('div', { class: 'ram-calculated-grid' }, comp('prior', `Approved ${quarter(ctx.priorPeriod)}`), comp('before', 'v1 · returned'), comp('after', 'v2 · resubmitted'))),
    el('section', { class: 'panel' },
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
        }))))),
  ];
}

function agentTab(v) {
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
      el('div', { class: 'section-heading' }, el('h2', {}, 'Run trace'), r ? el('span', { class: 'small muted mono' }, r.id) : null),
      r ? el('div', { class: 'table-scroll' }, el('table', {},
        el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'Step'), el('th', { scope: 'col' }, 'Action'), el('th', { scope: 'col' }, 'Detail'))),
        el('tbody', {}, r.trace.map(s => el('tr', {},
          el('td', { class: 'numeric' }, s.step), el('td', {}, s.action.replace(/_/g, ' ')),
          el('td', {}, [s.comment ? s.comment.slice(-2) : '', s.status ? STATUS[s.status]?.[0] : '', s.reason || '', s.to || '']
            .filter(Boolean).join(' · ')))))))
        : el('p', { class: 'muted' }, 'No run yet.')),
  ];
}

function recordTab() {
  return el('section', { class: 'panel' },
    el('div', { class: 'section-heading' }, el('h2', {}, 'Record of this round'), el('span', { class: 'small muted' }, 'Append-only audit log')),
    el('div', { class: 'table-scroll' }, el('table', {},
      el('thead', {}, el('tr', {}, el('th', { scope: 'col' }, 'When'), el('th', { scope: 'col' }, 'Who'), el('th', { scope: 'col' }, 'What'), el('th', { scope: 'col' }, 'Reason'))),
      el('tbody', {}, state.audit.slice().reverse().map(a => el('tr', {},
        el('td', { class: 'nowrap' }, when(a.at)), el('td', {}, a.actor_id.replace('U-', '')),
        el('td', {}, a.action.replace(/[._]/g, ' ')), el('td', {}, a.reason || '')))))));
}

/* ---------- render ---------- */
function render() {
  const screen = document.getElementById('screen');
  if (state.error && !state.view) {
    screen.replaceChildren(el('section', { class: 'panel' }, el('h1', {}, 'Workspace unavailable'), el('p', {}, state.error)));
    return;
  }
  if (!state.view) return;
  const v = state.view;
  shell(v);
  const { tab, comment } = route();
  const byLabel = comment && v.comments.find(c => c.label === comment);
  state.selected = byLabel ? byLabel.comment_id : state.selected || v.comments[0].comment_id;
  let body;
  if (tab === 'comments') body = el('div', { class: 'review-grid' }, commentList(v), detail(v));
  else if (tab === 'context') body = contextTab(v);
  else if (tab === 'agent') body = agentTab(v);
  else body = recordTab();
  screen.replaceChildren(...[
    heading(v), tabs(tab), summary(v), stages(v), banner(v),
    state.error ? el('p', { class: 'notice notice-error', role: 'alert' }, state.error) : null,
    body].flat().filter(Boolean));
}

async function load() {
  try {
    state.error = null;
    state.session = await api('GET', '/api/session');
    if (!state.session.users.some(u => u.id === state.user)) state.user = 'U-TERESA';
    const [view, audit, notices] = await Promise.all([
      api('GET', `/api/review-rounds/${ROUND}`), api('GET', `/api/review-rounds/${ROUND}/audit`), api('GET', '/api/notifications')]);
    Object.assign(state, { view, audit, notices });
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

window.addEventListener('hashchange', render);
dialogs();
load();
