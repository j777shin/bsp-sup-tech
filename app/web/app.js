'use strict';
/* Review-loop screen (stage 03). Plain DOM, no framework, no network beyond this server.
   Every string from the record is inserted as text, never as HTML. */

const ROUND = 'RND-INS-0007-2026Q3-1';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DIGITS = { roa: 2, nim: 2, npl_coverage: 0, liquid_assets_to_deposits: 0, loans_to_deposits: 0, cost_to_income: 0 };
const STATUS = {
  resolved: 'Resolved', partly_resolved: 'Partly resolved', unresolved: 'Unresolved', cannot_judge: 'Cannot judge',
  unchecked: 'Not checked',
};
const FIELDS = {
  inherentRisk: 'Inherent risk', qrm: 'Quality of risk management', netRisk: 'Net risk', writeUp: 'Write-up',
  'notebooks/inherentRisk': 'Inherent-risk narrative', 'notebooks/qrm': 'QRM narrative',
  ilsWriteUps: 'Support write-up', 'x_prototype/ilsCitations': 'Support citations', overallIlsOverride: 'Support override',
  institutionalSupport: 'Support rating', assessmentRecords: 'Findings',
};
const AREAS = { credit: 'Credit', operational: 'Operational', 'market-conduct': 'Market conduct', market: 'Market',
  liquidity: 'Liquidity', irrbb: 'IRRBB', 'bank-wide': 'Bank-wide (MLTFPF)' };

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

function when(ts) {
  if (!ts) return '';
  const [d, t] = ts.split('T');
  const [y, m, day] = d.split('-');
  return `${Number(day)} ${MONTHS[Number(m) - 1]} ${y}` + (t ? `, ${t.slice(0, 5)}` : '');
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

function statusTag(status) {
  const s = status || 'unchecked';
  const shapes = {
    resolved: el('svg', { viewBox: '0 0 10 10', 'aria-hidden': 'true' }),
    partly_resolved: el('svg', { viewBox: '0 0 10 10', 'aria-hidden': 'true' }),
    unresolved: el('svg', { viewBox: '0 0 10 10', 'aria-hidden': 'true' }),
    cannot_judge: el('svg', { viewBox: '0 0 10 10', 'aria-hidden': 'true' }),
    unchecked: null,
  };
  const svg = shapes[s];
  if (svg) {
    const ns = 'http://www.w3.org/2000/svg';
    const add = (name, attrs) => { const n = document.createElementNS(ns, name); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); svg.append(n); };
    if (s === 'resolved') add('rect', { x: 1, y: 1, width: 8, height: 8, fill: 'currentColor' });
    if (s === 'partly_resolved') { add('rect', { x: 1, y: 1, width: 8, height: 8, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.5 }); add('rect', { x: 1, y: 1, width: 4, height: 8, fill: 'currentColor' }); }
    if (s === 'unresolved') add('rect', { x: 1, y: 1, width: 8, height: 8, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.5 });
    if (s === 'cannot_judge') { add('rect', { x: 1, y: 1, width: 8, height: 8, fill: 'none', stroke: 'currentColor', 'stroke-width': 1.5 }); add('path', { d: 'M1 9 L9 1', stroke: 'currentColor', 'stroke-width': 1.5 }); }
  }
  return el('span', { class: `status ${s}` }, svg, STATUS[s]);
}

function short(c) {
  return c.label;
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
    return [`${r.activity || 'Entry'} · ${AREAS[r.riskArea] || r.riskArea || ''}`, fieldOf(c.target)];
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

function citationChips(cits, scope) {
  if (!cits || !cits.length) return el('div', { class: 'absent' }, 'No sources cited');
  const box = el('div', { class: 'cits' });
  for (const c of cits) {
    const info = state.view.citations[c.id] || c;
    const id = `${scope}|${c.id}`;
    const open = state.openCits.has(id);
    const changed = info.stale && Math.abs(info.stale.value - info.value) > 5e-7;
    let label;
    if (info.kind === 'frp_indicator') label = `${info.name}, ${info.period} return v${info.version}`;
    else if (info.kind === 'peer_statistic') label = `${info.peerGroup} median, ${info.name}`;
    else label = info.document ? info.document.replace(/ \(extract\)$/, '') : c.passageId;
    box.append(el('button', {
      class: `cit${info.stale ? ' stale' : ''}`, 'aria-expanded': open ? 'true' : 'false', type: 'button',
      title: info.stale ? 'Cites a return that has since been replaced' : 'Show the source',
      onclick: () => { open ? state.openCits.delete(id) : state.openCits.add(id); render(); },
    }, label));
    if (open) {
      let body;
      if (info.kind === 'passage') {
        body = [el('blockquote', {}, info.text || 'Passage not found.'),
          el('small', {}, `${info.passageId} · ${info.documentDate ? when(info.documentDate) : ''} · `,
            info.assertsCitedFact ? 'states the cited fact' : 'does not state the cited fact')];
      } else if (info.kind === 'frp_indicator') {
        body = [el('div', {}, `${info.name}: ${pct(info.indicator, info.value)} from ${info.submissionId}`),
          el('small', {}, `Computed from ${info.lines.length} FRP lines: ${info.lines.join(', ')}`),
          info.stale ? el('div', { class: 'warn' }, `${info.stale.submissionId} arrived ${when(info.stale.receivedAt)}. `,
            changed ? `The figure is now ${pct(info.indicator, info.stale.value)}.` : 'The figure is unchanged, but the source is replaced.') : null];
      } else {
        body = [el('div', {}, `${info.peerGroup} peer median ${info.name}, ${info.period}: ${pct(info.indicator, info.value)}`),
          el('small', {}, 'Computed from locked returns of every bank in the peer group.')];
      }
      box.append(el('div', { class: 'cit-body' }, body));
    }
  }
  return box;
}

function valueNode(path, v, scope) {
  if (v === null || v === undefined) return el('span', { class: 'absent' }, 'Not present');
  if (typeof v === 'number') return el('span', { class: 'rating' }, ratingLabel(path, v), ` (${v})`);
  if (typeof v === 'string') return el('p', { class: 'flat' }, v || '(empty)');
  if (Array.isArray(v)) {
    if (!v.length) return el('span', { class: 'absent' }, 'None');
    if (v[0].kind) return citationChips(v, scope);
    return v.map((r, i) => el('div', { class: 'cardx' },
      el('div', { class: 't' }, r.title),
      el('div', {}, r.details),
      r.x_proposedAction ? el('div', {}, el('b', {}, 'Proposed action: '), r.x_proposedAction.text, ' ',
        r.x_proposedAction.targetDate ? `Target ${when(r.x_proposedAction.targetDate)}.` : el('span', { class: 'absent' }, 'No target date.')) : null,
      citationChips(r.x_citations, `${scope}/${i}`)));
  }
  if ('cards' in v) {
    return [v.overallAssessment ? el('p', { class: 'flat lead' }, v.overallAssessment) : null,
      v.cards.length ? v.cards.map((c, i) => el('div', { class: 'cardx' }, el('div', { class: 't' }, c.title), el('div', {}, c.text),
        citationChips(c.citations, `${scope}/${i}`))) : el('span', { class: 'absent' }, 'No evidence cards')];
  }
  if ('rating' in v && 'reason' in v) return el('span', {}, `Overridden to ${state.view.labels.qrm[v.rating]}: ${v.reason}`);
  return el('code', {}, JSON.stringify(v));
}

/* ---------- views ---------- */
function header() {
  const s = state.session;
  document.getElementById('clock').textContent = `Demo clock ${when(s.clock)}`;
  const adv = document.getElementById('advance');
  if (s.nextArrival) {
    adv.hidden = false;
    adv.textContent = `Advance to ${s.nextArrival.at.slice(11, 16)}: amended return due`;
    adv.onclick = async () => {
      try { await api('POST', '/api/demo/clock', { to: s.nextArrival.at }); await load(); } catch (e) { state.error = e.message; render(); }
    };
  } else adv.hidden = true;
  const sel = document.getElementById('user');
  sel.replaceChildren(...s.users.map(u => el('option', { value: u.id, selected: u.id === state.user }, `${u.name}, ${u.title.toLowerCase()}`)));
  sel.onchange = () => { state.user = sel.value; localStorage.setItem('demoUser', sel.value); state.draft = {}; load(); };
  const count = document.getElementById('bell-count');
  count.textContent = state.notices.length ? String(state.notices.length) : '';
  const panel = document.getElementById('notices');
  panel.replaceChildren(...(state.notices.length ? state.notices.map(n => el('p', {}, el('time', {}, when(n.at)), n.text))
    : [el('p', {}, 'No notices for you.')]));
  const bell = document.getElementById('bell');
  bell.onclick = () => { panel.hidden = !panel.hidden; bell.setAttribute('aria-expanded', String(!panel.hidden)); };
}

function banner(v) {
  const r = v.run;
  if (v.round.reopened) {
    const stale = Object.values(v.citations).filter(c => c.stale && Math.abs(c.stale.value - c.value) > 5e-7);
    return el('div', { class: 'banner stale' }, el('b', {}, 'Review reopened. '),
      `${v.round.reopened.submission} arrived ${when(v.round.reopened.at)} and replaced the return this RAM cites. `,
      `${stale.length} cited figure${stale.length === 1 ? '' : 's'} changed; sources from the replaced return are marked in red. `,
      r && r.run_at >= v.round.reopened.at
        ? `Checked again ${when(r.run_at)}: ${v.comments.filter(c => c.agent?.warnings.some(w => w.includes('since replaced'))).map(c => c.label).join(', ') || 'no'} findings rest on the replaced return.`
        : 'Run the check again to see which findings rest on it.');
  }
  if (!r) return el('div', { class: 'banner none' }, 'Not checked yet. The agent compares v2 with each comment and reports what it finds. It never changes the RAM and never decides.');
  const label = id => id.slice(-2);
  if (r.outcome === 'BLOCKED') {
    return el('div', { class: 'banner blocked' }, el('b', {}, `Blocked on ${r.blocked_on.map(label).join(', ')}. `),
      'It cannot be judged from the record. ', r.open_items.length ? `Open: ${r.open_items.map(label).join(', ')}. ` : '',
      `${v.round.preparer.name} has been notified.`);
  }
  if (r.outcome === 'OPEN_ITEMS') return el('div', { class: 'banner open' }, el('b', {}, 'Open items. '), `${r.open_items.map(label).join(', ')} need attention.`);
  if (r.outcome === 'ALL_RESOLVED') return el('div', { class: 'banner done' }, el('b', {}, 'Every comment resolved. '), 'You still decide each one.');
  return el('div', { class: 'banner blocked' }, el('b', {}, 'Check failed. '), 'The versions do not form a returned and resubmitted pair.');
}

function ledger(v) {
  return el('nav', { class: 'ledger', 'aria-label': 'Comments' },
    el('h2', {}, `${v.comments.length} comments`),
    el('ol', {}, v.comments.map(c => el('li', {},
      el('button', { type: 'button', 'aria-current': c.comment_id === state.selected ? 'true' : 'false',
        onclick: () => { state.selected = c.comment_id; render(); } },
      el('span', { class: 'no' }, short(c)),
      el('span', { class: 'gist' }, c.text),
      el('span', { class: 'tags' }, statusTag(c.agent?.status),
        c.decision ? el('span', { class: `decided${c.decision.overrulesAgent ? ' over' : ''}` },
          c.decision.decision === 'close' ? 'Closed' : 'Kept open', c.decision.overrulesAgent ? ', overruled' : '') : null))))));
}

function finding(c) {
  const a = c.agent;
  if (!a) return el('div', { class: 'empty-finding' }, 'The agent has not checked this comment yet.');
  return el('div', { class: 'finding' },
    el('div', { class: 'who' }, el('span', {}, 'Agent finding, AI-assisted'), el('span', {}, statusTag(a.status))),
    el('ul', {}, (a.asks.length ? a.asks : [{ ask: a.reason, met: null, checks: [] }]).map(k => el('li', {},
      el('span', { class: `met ${k.met === true ? 'yes' : k.met === false ? 'no' : 'cant'}` },
        k.met === true ? 'Met' : k.met === false ? 'Not met' : 'Can\'t tell'),
      el('span', { class: 'ask' }, k.ask, k.checks.length ? el('span', { class: 'why' }, k.checks.map(x => x.why).join(' / ')) : null)))),
    a.warnings.map(w => el('p', { class: 'warn' }, w.replace(/ at (\/\S+)$/, (m, path) => ` in the ${fieldOf(path.replace(/\/(cards|citations)\/.*$/, ''))}.`))));
}

function response(c) {
  if (!c.response) return null;
  return el('div', { class: 'response' },
    el('q', {}, c.response),
    c.agent?.response_not_supported ? el('span', { class: 'unsupported' }, 'Not borne out by v2') : el('span'),
    el('small', {}, `${state.view.round.preparer.name}'s response. Recorded, not used as evidence.`));
}

function diff(c) {
  if (c.target === '/') return el('p', { class: 'absent' }, 'This comment is about the RAM as a whole, so there is no single field to compare.');
  const blank = x => x === null || x === undefined || x === '';
  const rows = c.paths.filter(p => !(blank(p.before) && blank(p.after)));
  return el('div', { class: 'diff' },
    el('div', { class: 'head' }, `v1, returned ${when(state.view.rams.before.date)}`),
    el('div', { class: 'head' }, `v2, resubmitted ${when(state.view.rams.after.date)}`),
    rows.map(p => {
      const changed = JSON.stringify(p.before) !== JSON.stringify(p.after);
      return [el('div', { class: 'field' }, fieldOf(p.path)),
        el('div', { class: 'cell' }, valueNode(p.path, p.before, `b${p.path}`)),
        el('div', { class: `cell${changed ? ' changed' : ''}` }, changed ? el('span', { class: 'chg' }, 'Changed') : null,
          valueNode(p.path, p.after, `a${p.path}`))];
    }));
}

function decide(c, v) {
  if (!v.can.decide) {
    return el('div', { class: 'decide' }, el('p', { class: 'hint' },
      `${v.round.reviewer.name} decides each comment. `, v.can.runCheck ? 'You can run the check.' : 'You can read this round.'));
  }
  const d = c.decision;
  const draft = state.draft[c.comment_id] || { decision: null, reason: '' };
  const agent = c.agent?.status;
  const overrules = agent && draft.decision && ((draft.decision === 'close' && agent !== 'resolved') || (draft.decision === 'keep_open' && agent === 'resolved'));
  const choose = val => () => { state.draft[c.comment_id] = { ...draft, decision: val, error: null }; render(); };
  return el('div', { class: 'decide' },
    el('h3', {}, 'Your decision'),
    d ? el('p', { class: 'done' }, `${d.decision === 'close' ? 'Closed' : 'Kept open'} on ${when(d.at)}`,
      d.overrulesAgent ? `, overruling the agent's "${STATUS[d.agentStatus]}"` : '', d.reason ? `: ${d.reason}` : '.') : null,
    el('div', { class: 'row' },
      el('button', { type: 'button', class: draft.decision === 'close' ? 'primary' : '', onclick: choose('close') }, 'Close comment'),
      el('button', { type: 'button', class: draft.decision === 'keep_open' ? 'primary' : '', onclick: choose('keep_open') }, 'Keep open'),
      !agent ? el('span', { class: 'hint' }, 'Tip: run the check first, so the record shows what the agent found.') : null),
    draft.decision ? [
      el('textarea', { 'aria-label': 'Reason', placeholder: overrules ? 'Why you disagree with the agent (required)' : 'Reason (optional)',
        oninput: e => { draft.reason = e.target.value; state.draft[c.comment_id] = draft; } }, draft.reason),
      overrules ? el('p', { class: 'hint' }, `The agent found this ${STATUS[agent].toLowerCase()}. Overruling it needs a reason, for the record (R06).`) : null,
      draft.error ? el('p', { class: 'error' }, draft.error) : null,
      el('div', { class: 'row' }, el('button', { type: 'button', class: 'primary', disabled: state.busy, onclick: async () => {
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
  return el('section', { class: 'detail', 'aria-label': `Comment ${c.label}` },
    el('div', { class: 'anchor' }, el('b', {}, `${c.label} · ${where}`), field ? ` · ${field}` : ''),
    el('p', { class: 'comment' }, c.text),
    el('div', { class: 'byline' }, `${c.authorName}, ${when(c.created_at)}`),
    finding(c), response(c),
    el('h3', {}, 'What changed'), diff(c),
    decide(c, v));
}

function side(v) {
  const c = v.comments.find(x => x.comment_id === state.selected) || v.comments[0];
  const parts = c.target.split('/').filter(Boolean);
  const entry = parts[0] === 'entries' ? v.ratings[parts[1]] : parts[0] === 'institutionalSupport' ? v.ratings[`support:${parts[1]}`] : null;
  const ctx = v.context;
  const lab = v.labels;
  const rate = (x, k) => x ? (k === 'qrm' || 'rating' in x ? lab.qrm[x[k] ?? x.rating] : lab.inherentRisk[x[k]]) : 'n/a';
  return el('aside', { class: 'side' },
    el('section', {},
      el('h2', {}, `Prior period and peers (R21)`),
      el('table', { class: 'ctx' },
        el('thead', {}, el('tr', {}, el('th', {}, ''), el('th', {}, ctx.priorPeriod), el('th', {}, ctx.period), el('th', {}, `${ctx.peerGroup} median`))),
        el('tbody', {}, ctx.rows.map(r => {
          const worse = r.peerMedian !== null && r.current !== null && (r.worse === 'higher' ? r.current > r.peerMedian * 1.5 : r.current < r.peerMedian / 1.5);
          return el('tr', { class: r.indicator === 'restructured_share' ? 'hl' : '' },
            el('td', {}, r.name), el('td', {}, pct(r.indicator, r.prior)),
            el('td', { class: worse ? 'worse' : '' }, pct(r.indicator, r.current),
              r.latest !== r.current ? el('span', { class: 'amended' }, `amended ${pct(r.indicator, r.latest)}`) : null),
            el('td', {}, pct(r.indicator, r.peerMedian)));
        })))),
    entry ? el('section', {},
      el('h2', {}, `Ratings: ${[entry.activity, AREAS[entry.riskArea] || entry.riskArea].filter((x, i, a) => x && a.indexOf(x) === i).join(', ')}`),
      el('table', { class: 'ctx' },
        el('thead', {}, el('tr', {}, el('th', {}, ''), el('th', {}, `Approved ${ctx.priorPeriod}`), el('th', {}, 'v1'), el('th', {}, 'v2'))),
        el('tbody', {}, ('rating' in (entry.before || {}) ? [['Rating', 'rating']] : [['Inherent risk', 'inherentRisk'], ['QRM', 'qrm'], ['Net risk', 'netRisk']])
          .map(([n, k]) => el('tr', {}, el('td', {}, n), el('td', {}, rate(entry.prior, k)), el('td', {}, rate(entry.before, k)),
            el('td', { class: entry.after && entry.before && entry.after[k] !== entry.before[k] ? 'worse' : '' }, rate(entry.after, k))))))) : null,
    el('section', {},
      el('h2', {}, 'Composite rating'),
      el('div', { class: 'composites' }, [['prior', `Approved ${ctx.priorPeriod}`], ['before', 'v1'], ['after', 'v2']].map(([k, n]) =>
        el('div', {}, el('small', {}, n), el('b', {}, v.rams[k]?.compositeRating || 'n/a'),
          el('small', {}, v.rams[k] ? `Net risk ${v.rams[k].overallNetRisk.toLowerCase()}, support ${v.rams[k].overallSupport.toLowerCase()}` : ''))))),
    el('section', {},
      el('h2', {}, 'The agent will not'),
      el('ul', { class: 'limits' }, v.card.must_not.map(m => el('li', {}, m))),
      v.run ? el('details', { class: 'trace' },
        el('summary', {}, `Run trace: ${v.run.trace.length} steps, ${v.run.id}`),
        el('ol', {}, v.run.trace.map(s => el('li', {}, s.action.replace(/_/g, ' '), s.comment ? ` ${s.comment.slice(-2)}` : '',
          s.status ? `: ${STATUS[s.status]}` : '', s.reason ? `: ${s.reason}` : '', s.to ? ` ${s.to}` : '')))) : null),
    el('section', {},
      el('h2', {}, 'Record'),
      el('ul', { class: 'audit' }, state.audit.slice(-8).reverse().map(a => el('li', {}, el('time', {}, when(a.at)),
        `${a.actor_id.replace('U-', '').toLowerCase()}: ${a.action.replace(/[._]/g, ' ')}`, a.reason ? ` (${a.reason})` : '')))));
}

function render() {
  const app = document.getElementById('app');
  if (state.error && !state.view) { app.replaceChildren(el('p', { class: 'failure' }, state.error)); return; }
  if (!state.view) return;
  header();
  const v = state.view;
  if (!state.selected) state.selected = v.comments[0].comment_id;
  const inst = v.institution;
  const can = v.can.runCheck;
  const run = el('button', { class: 'run-btn', type: 'button', disabled: !can || state.busy, onclick: async () => {
    state.busy = true; render();
    try { await api('POST', `/api/review-rounds/${ROUND}/agent-runs`, null, { 'If-Match': String(v.revision) }); state.busy = false; await load(); }
    catch (e) { state.error = e.message; } finally { state.busy = false; render(); }
  } }, state.busy ? 'Checking…' : v.runCount ? 'Run the check again' : 'Check v2 against the comments');
  app.replaceChildren(...[
    el('div', { class: 'case' },
      el('h1', {}, v.concern ? v.concern.title : 'Review round'),
      el('div', { class: 'ids' }, `${v.concern?.id || ''} · ${v.assessment.id}`),
      el('div', { class: 'sub' }, `${inst.name} (${inst.id}), ${inst.peer_group_label.toLowerCase()}. RAM for ${v.assessment.period}, prepared by ${v.round.preparer.name}, reviewed by ${v.round.reviewer.name}.`)),
    el('ol', { class: 'stages', 'aria-label': 'Stages' }, v.stages.map(s => el('li', { class: s.state },
      el('b', {}, `${s.code} ${s.name}`), s.started ? el('time', {}, when(s.started).replace(/ 2026|, \d\d:\d\d/g, ''), s.last && s.last !== s.started ? ` to ${when(s.last).replace(/ 2026|, \d\d:\d\d/g, '')}` : '') : 'Not started'))),
    el('div', { class: 'round' },
      el('span', { class: 'what' }, 'Review round 1'),
      el('span', { class: 'flow' }, `Returned by ${v.round.reviewer.name} ${when(v.round.returnedAt)}; v2 resubmitted ${when(v.round.resubmittedAt)}.`),
      el('span', { class: 'spacer' }),
      !can ? el('span', { class: 'why-not' }, `Only ${v.round.preparer.name} or ${v.round.reviewer.name} can run the check.`) : null,
      run),
    banner(v),
    state.error ? el('div', { class: 'banner stale' }, state.error) : null,
    el('div', { class: 'work' }, ledger(v), detail(v), side(v))].filter(Boolean));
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

load();
