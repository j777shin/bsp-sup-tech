'use strict';

const params = new URLSearchParams(location.search);
const caseId = params.get('case') || '';
const userId = localStorage.getItem('demoUser') || 'U-TERESA';
const content = document.getElementById('report-content');
const printButton = document.getElementById('print-report');
const backLink = document.getElementById('back-link');

function node(tag, ...children) {
  const out = document.createElement(tag);
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined) continue;
    out.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return out;
}

function table(headers, rows) {
  const out = node('div');
  out.className = 'report-table-wrap';
  const tbl = node('table',
    node('thead', node('tr', headers.map(text => node('th', text)))),
    node('tbody', rows.map(row => node('tr', row.map(value => node('td', value))))));
  out.append(tbl);
  return out;
}

function section(title, ...children) {
  const out = node('section', node('h2', title), children);
  out.className = 'report-section long';
  return out;
}

function detailTable(pairs) {
  return table(['Field', 'Details'], pairs.map(([key, value]) => [node('strong', key), value ?? 'Not recorded']));
}

function displayTime(value) {
  if (!value) return 'Not recorded';
  const [date, time] = value.split('T');
  const [year, month, day] = date.split('-').map(Number);
  const dateText = new Date(Date.UTC(year, month - 1, day)).toLocaleDateString('en-GB', {
    day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
  });
  return `${dateText}${time ? `, ${time.slice(0, 5)}` : ''}`;
}

function label(map, value) {
  return map?.[value] ?? value ?? 'Not recorded';
}

function statusLabel(value) {
  return String(value ?? 'Not recorded').replace(/_/g, ' ');
}

function percentage(value) {
  return value === null || value === undefined ? 'n/a' : `${(value * 100).toFixed(2)}%`;
}

function reportFor(cv, assessment, rounds, users) {
  const c = cv.concern;
  const title = node('header',
    node('p', 'Synthetic data · BSP supervisory case report'),
    node('h1', c.title),
    node('p', `${c.id} · ${cv.institution.name} · ${cv.institution.peer_group_label || cv.institution.peer_group}`),
    node('p', `Record time ${displayTime(cv.clock)} · Opened ${displayTime(c.opened_at)} · ${statusLabel(c.status)}`));
  title.className = 'report-header';
  title.children[0].className = 'report-kicker';
  title.children[2].className = 'report-subtitle';
  title.children[3].className = 'report-note';

  const parts = [title, section('Case overview', detailTable([
    ['Concern', c.id], ['Institution', cv.institution.name], ['Peer group', cv.institution.peer_group_label || cv.institution.peer_group],
    ['Owner', c.owner.name], ['Opened by', c.openedBy.name], ['Opened', displayTime(c.opened_at)],
    ['Materiality', c.materiality], ['Current status', statusLabel(c.status)], ['Current stage', c.stage],
  ])), section('Stage history', table(['Stage', 'Status', 'Started', 'Last activity'],
    cv.stages.map(s => [s.code, `${s.name} · ${s.state}`, displayTime(s.started), displayTime(s.last)])))];

  const submission = cv.signal?.submission;
  const replies = cv.requests.flatMap(req => req.replies.map(reply =>
    `${req.id}: ${reply.id}, received ${displayTime(reply.receivedAt)}`));
  const proofs = (cv.stage05?.obligations || []).filter(o => o.proof).map(o => o.proof.id);
  parts.push(section('External data intake and provenance',
    node('p', 'This prototype uses synthetic fixtures and simulated responses. It has no live external submission connector.'),
    table(['Data', 'Channel and handling', 'Current status'], [
      ['FRP return', submission
        ? `Local CSV fixture loader; ${submission.id} v${submission.version} received ${displayTime(submission.receivedAt)} and locked ${displayTime(submission.lockedAt)}. The service computes indicators from account-line values.`
        : 'No FRP signal submission is linked to this case.',
      'Fixture-backed; no live upload'],
      ['Information-request reply', replies.length
        ? `Preloaded casework document and passage fixtures (${replies.join('; ')}); the case owner links passages to request items.`
        : 'Replies and passages are preloaded casework fixtures; no live reply channel.',
      'Simulated; no live reply channel'],
      ['Remediation proof', proofs.length
        ? `SReP (SIM) response fixtures create proof records at directive issue (${proofs.join(', ')}).`
        : 'Supported SReP (SIM) responses are represented by fixtures, not a live bank submission.',
      'Simulated'],
      ['Secure portal, API or SFTP', 'Candidate channels only; no connector or upload endpoint is configured.',
      'Proposed; not connected'],
    ]),
    table(['Process step', 'What happens here'], [
      ['Receive', 'Live stakeholder delivery is not implemented; local fixtures and simulated responses stand in for submissions.'],
      ['Validate and map', 'The loader maps fixture columns to submission and account-line fields; FRP examples are checked by the fixture generator. Live identity, schema and business-rule checks are not connected.'],
      ['Record and version', 'The loader stores submission metadata, account lines, documents and passages in SQLite; modeled source records are immutable.'],
      ['Compute and use', 'Indicators are calculated from FRP return lines; signals and review evidence retain source links.'],
    ])));

  if (cv.signal) {
    const sig = cv.signal;
    const [main, ...others] = sig.indicators;
    parts.push(section('Signal and prioritisation',
      detailTable([
        ['Signal', `${main.name}, ${sig.period}`], ['Raised', displayTime(sig.raisedAt)],
        ['Rule', `${sig.rule.text} (threshold ${sig.rule.threshold}; ${sig.rule.quarters} quarters)`],
        ['Rule status', sig.rule.status], ['Peer group', sig.peerGroup],
        ['FRP source', `${sig.submission.id}, version ${sig.submission.version}; locked ${displayTime(sig.submission.lockedAt)}`],
      ]),
      table(['Quarter', main.name, `${sig.peerGroup} median`, 'Robust z', ...others.map(o => o.name)],
        sig.rows.map(row => [row.period, percentage(row.values[main.id]), percentage(row.peerMedian),
          row.z ?? 'n/a', ...others.map(o => percentage(row.values[o.id]))]))));
  }

  for (const req of cv.requests) {
    const passages = new Map();
    for (const reply of req.replies) for (const doc of reply.documents) for (const p of doc.passages) {
      passages.set(p.id, { ...p, document: doc.title });
    }
    parts.push(section(`Information request ${req.id}`,
      detailTable([
        ['Sent', `${displayTime(req.sentAt)} by ${req.sentBy}${req.via ? ` through ${req.via}` : ''}`],
        ['Due', displayTime(req.dueDate)],
        ['Reply received', req.replies.map(r => `${r.id} · ${displayTime(r.receivedAt)}`).join('; ') || 'No reply recorded'],
      ]),
      table(['Request item', 'Status', 'Matched passages and notes'],
        req.items.map(item => {
          const match = req.matches[item.item];
          const evidence = match
            ? [...(match.passages || []).map(id => `${id}: ${passages.get(id)?.text || 'Passage not found'}`),
              match.note].filter(Boolean).join('\n')
            : 'No match recorded';
          return [`${item.item}. ${item.text}`, match?.status || 'Open', evidence];
        })),
      ...req.replies.flatMap(reply => reply.documents.map(doc => node('div',
        node('h3', `${doc.title} · ${doc.id}`),
        node('p', `Dated ${displayTime(doc.date)}; received ${displayTime(reply.receivedAt)}.`),
        ...doc.passages.map(p => node('blockquote', `${p.id}: ${p.text}`)))))));
  }

  if (assessment) {
    const current = assessment.rams.current;
    const ratings = Object.entries(assessment.ratings || {}).map(([id, entry]) => {
      const currentRating = entry.after || entry.current || {};
      return [id, entry.activity, entry.riskArea,
        label(assessment.labels.inherentRisk, currentRating.inherentRisk),
        label(assessment.labels.qrm, currentRating.qrm),
        label(assessment.labels.inherentRisk, currentRating.netRisk),
        currentRating.rating === undefined ? '' : label(assessment.labels.qrm, currentRating.rating)];
    });
    const versionRows = assessment.assessment.versions.map(v => [
      v.version_id, `v${v.version}`, statusLabel(v.status), displayTime(v.submitted_at),
      users.get(v.decided_by) || v.decided_by || 'Pending', displayTime(v.decided_at),
      v.reason || Object.entries(v.reasons || {}).map(([key, reason]) => `${key}: ${reason}`).join('\n'),
    ]);
    const citations = Object.values(assessment.citations || {}).map(cit => [
      cit.id, cit.kind, cit.document || cit.name || cit.peerGroup || '',
      cit.text || (cit.value === undefined ? '' : `${cit.name || cit.indicator}: ${percentage(cit.value)}`),
      cit.stale?.changed ? `Superseded by ${cit.stale.submissionId}; now ${percentage(cit.stale.value)}` : '',
    ]);
    parts.push(section('Risk assessment',
      detailTable([
        ['Assessment', assessment.assessment.id], ['Period', assessment.assessment.period],
        ['Status', statusLabel(assessment.assessment.status)], ['Preparer', assessment.assessment.preparer.name],
        ['Approver', assessment.assessment.approver.name],
        ['Composite rating', current.compositeRating], ['Overall net risk', current.overallNetRisk],
        ['Overall support', current.overallSupport],
        ['Support override', current.supportOverridden ? `${current.overallSupport}; calculated ${current.calculatedSupport}` : 'None'],
        ['FRP basis', (current.basis || []).join(', ')],
      ]),
      node('h3', 'Assessment versions'),
      table(['Version ID', 'Version', 'Status', 'Submitted', 'Decision by', 'Decision time', 'Reason'], versionRows),
      node('h3', 'Risk and support ratings'),
      table(['Entry', 'Activity', 'Risk area', 'Inherent risk', 'Risk management', 'Net risk', 'Support'], ratings),
      node('h3', 'Citation register'),
      citations.length ? table(['Citation ID', 'Type', 'Source', 'Value or passage', 'Status'], citations)
        : node('p', 'No citations returned.')));
  }

  const actionBasis = cv.stage04?.action?.basis;
  const basis = cv.stage04?.basis || {};
  const basisFindings = basis.findings?.length ? basis.findings : actionBasis?.findings || [];
  const basisRam = basis.ramVersionId || actionBasis?.ramVersionId;
  if (basisRam || basisFindings.length) {
    parts.push(section('Approved RAM basis and findings',
      detailTable([['RAM version', basisRam || 'Not recorded']]),
      table(['Finding', 'Title', 'Details', 'Proposed action', 'Target date'],
        basisFindings.map(f => [f.id, f.title, f.details || '', f.proposedAction || '', displayTime(f.targetDate)]))));
  }

  for (const round of rounds) {
    const comments = round.comments.map(c => [
      c.label || c.comment_id, c.target, c.text, c.response || 'No response recorded',
      c.decision ? `${c.decision.decision} by ${users.get(c.decision.by) || c.decision.by} ${displayTime(c.decision.at)}` : 'Undecided',
      c.decision?.reason || '',
      c.agent ? [
        `${c.agent.status}: ${c.agent.reason}`,
        ...(c.agent.asks || []).map(ask => ask.text || ''),
        ...(c.agent.evidence || []).map(evidence => `Evidence: ${evidence}`),
        ...(c.agent.warnings || []).map(warning => `Warning: ${warning}`),
      ].filter(Boolean).join('\n') : 'Not checked',
    ]);
    parts.push(section(`RAM review · round ${round.round.number}`,
      detailTable([
        ['Review status', round.round.status], ['Reviewer', round.round.reviewer.name],
        ['Preparer', round.round.preparer.name], ['Returned', displayTime(round.round.returnedAt)],
        ['Due date', displayTime(round.round.dueDate)], ['Resubmitted', displayTime(round.round.resubmittedAt)],
        ['Comment check', round.run ? `${round.run.outcome} · ${displayTime(round.run.run_at)}` : 'Not run'],
      ]),
      table(['Comment', 'RAM anchor', 'Comment text', 'Preparer response', 'Decision', 'Reason', 'Agent result', 'Agent note'], comments)));
  }

  const action = cv.stage04?.action;
  if (action) {
    parts.push(section('Directive and authorisation',
      detailTable([
        ['Directive', action.id], ['Status', statusLabel(action.status)], ['Title', action.terms?.title],
        ['Summary', action.terms?.summary], ['RAM basis', action.basis?.ramVersionId],
        ['Drafted by', action.draftedBy?.name], ['Drafted', displayTime(action.drafted_at)],
        ['Authorised by', action.approvedBy?.name], ['Authorised', displayTime(action.approved_at)],
        ['Issued', displayTime(action.issued_at)],
      ]),
      node('h3', 'Directive terms'),
      table(['Requirement', 'Type', 'Finding', 'Requirement text'],
        (action.terms?.requirements || []).map(r => [r.id, statusLabel(r.type), r.findingId || 'Not linked', r.text])),
      node('h3', 'Term versions'),
      table(['Version', 'Status', 'Submitted', 'Decision', 'Reason', 'Hash'],
        (action.versions || []).map(v => [`v${v.version}`, statusLabel(v.status), displayTime(v.submitted_at),
          v.decided_by || 'Pending', v.reason || '', v.hash || '']))));
  }

  if (cv.stage05) {
    const v = cv.stage05;
    parts.push(section('Proofs and verification',
      table(['Obligation', 'Requirement', 'Due', 'Status', 'Proof', 'Proof documents', 'Matcher result', 'Verifier decision'],
        v.obligations.map(o => [
          o.id, `${statusLabel(o.type)}: ${o.text}`, `${displayTime(o.due)}\n${o.dueRule}`, statusLabel(o.status),
          o.proof ? `${o.proof.id} · ${displayTime(o.proof.at)} · ${o.proof.onTime ? 'on time' : 'late'}${
            o.proofHistory?.length ? `\nEarlier proofs: ${o.proofHistory.map(p => `${p.id} (${displayTime(p.at)})`).join(', ')}` : ''}` : 'No proof recorded',
          (o.proof?.documents || []).map(d => `${d.title} (${d.id})\n${d.passages.map(p => `${p.id}: ${p.text}`).join('\n')}`).join('\n\n') || 'None',
          o.agent ? [
            `${statusLabel(o.agent.status)}: ${o.agent.reason}`,
            ...(o.agent.checks || []).map(check => `${check.met ? 'Met' : 'Not met'}: ${check.need} — ${check.why}`),
            ...(o.agent.evidence || []).map(id => `Cited passage: ${id}`),
            ...(o.agent.warnings || []).map(warning => `Warning: ${warning}`),
          ].join('\n') : 'Not checked',
          o.decision ? `${o.decision.decision} by ${users.get(o.decision.by) || o.decision.by} · ${displayTime(o.decision.at)}${
            o.decision.overrulesAgent ? ' · differs from matcher' : ''}${o.decision.reason ? ` · ${o.decision.reason}` : ''}` : 'No decision',
        ])),
      v.run ? detailTable([
        ['Proof check', `${v.run.id} · ${v.run.outcome}`], ['Run time', displayTime(v.run.run_at)],
        ['Agent version', v.run.agent_version],
      ]) : node('p', 'No proof check recorded.'),
      node('h3', 'Extension requests'),
      v.extensions.length ? table(['Request', 'Obligation', 'Requested', 'Current due date', 'Requested due date',
        'Reason', 'Status', 'Decision'], v.extensions.map(e => [
        e.id, e.obligation_id, displayTime(e.requested_at), displayTime(e.current_due_date),
        displayTime(e.requested_due_date), e.reason, statusLabel(e.status),
        e.decision ? `${e.status} by ${users.get(e.decision.by) || e.decision.by} ${displayTime(e.decision.at)}: ${e.decision.reason}` : 'Pending',
      ])) : node('p', 'No extension requests recorded.')));
  }

  if (cv.stage06) {
    const close = cv.stage06;
    const versions = close.closure?.versions || [];
    parts.push(section('Closure and continuing record',
      versions.length ? table(['Recommendation', 'Status', 'Submitted', 'Outcome', 'Next review', 'Triggers', 'Decision'],
        versions.map(v => [`v${v.version}`, statusLabel(v.status), displayTime(v.submitted_at), v.outcome,
          `${displayTime(v.nextReview?.date)} ${v.nextReview?.period || ''}`,
          (v.triggers || []).map(t => t.text).join('\n') || 'None',
          v.decided_at ? `${v.decision || v.status} by ${users.get(v.decided_by) || v.decided_by} · ${displayTime(v.decided_at)} · ${v.reason || ''}` : 'Pending']))
        : node('p', close.blockers?.length ? `Not ready to close: ${close.blockers.join(' ')}` : 'No closure recommendation recorded.'),
      close.record ? node('div',
        node('h3', `Continuing record ${close.record.id}`),
        table(['Concern', 'Closed', 'Outcome', 'Action', 'Obligations', 'RAM basis', 'Next review', 'Triggers'],
          close.record.entries.map(e => [e.concern, displayTime(e.closed_at), e.outcome, e.action,
            (e.obligations || []).join(', '), e.ramVersion, `${displayTime(e.nextReview?.date)} ${e.nextReview?.period || ''}`,
            (e.triggers || []).map(t => t.text).join('\n')])) ) : null,
      close.package ? node('div',
        node('h3', `Records package ${close.package.id}`),
        detailTable([
          ['Status', close.package.status], ['Built', displayTime(close.package.built_at)],
          ['Package hash', close.package.hash], ['Classification', close.package.classification],
          ['Audit count and hash', `${close.package.audit.entries} · ${close.package.audit.hash}`],
          ['Custody', close.package.custody ? `${users.get(close.package.custody.by) || close.package.custody.by} · ${displayTime(close.package.custody.at)}; retain until ${displayTime(close.package.custody.retainUntil)}` : 'Not yet accepted'],
        ]),
        table(['Record type', 'Record ID', 'Hash', 'Immutable', 'Revision'],
          close.package.items.map(i => [i.kind, i.id, i.hash, i.immutable ? 'Yes' : 'No', i.revision]))) : null));
  }

  parts.push(section('Append-only case record',
    table(['When', 'Stage', 'Who', 'Event', 'Subject', 'Reason', 'Event details'],
      cv.record.map(a => [displayTime(a.at), stageOf(a), a.actor_id === 'U-SYSTEM' ? 'System'
        : a.actor_id === `U-${cv.institution.id}-CO` ? `${cv.institution.name} compliance officer`
          : users.get(a.actor_id) || a.actor_id,
      a.action.replace(/[._]/g, ' '), a.subject, a.reason || '', a.details ? JSON.stringify(a.details) : '']))));

  const footer = node('footer', `End of report · ${c.id} · Record time ${displayTime(cv.clock)}`);
  footer.className = 'report-footer';
  parts.push(footer);
  const out = node('article', parts);
  out.className = 'report';
  return out;
}

function stageOf(entry) {
  const action = entry.action || '';
  const stageMap = {
    'signal.raised': '01', 'frp.locked': '01', 'concern.opened': '01',
    'request.sent': '02', 'reply.received': '02', 'reply.item_matched': '02',
    'agent.draft_produced': '03', 'ram.submitted': '03', 'ram.returned': '03',
    'agent.run': '03', 'review.reopened': '03', 'review.comment_decided': '03',
    'ram.draft_edited': '03', 'ram.approved': '03',
    'action.drafted': '04', 'action.submitted': '04', 'action.returned': '04',
    'action.approved': '04', 'action.issued': '04',
    'proof.submitted': '05', 'proof.checked': '05', 'extension.requested': '05',
    'extension.approved': '05', 'extension.denied': '05', 'obligation.verified': '05',
    'obligation.correction_requested': '05', 'closure.recommended': '06',
    'closure.returned': '06', 'concern.closed': '06', 'record.updated': '06',
    'records.package_built': '06', 'records.accepted': '06',
  };
  if (stageMap[action]) return stageMap[action];
  if (/^(signal|frp)\./.test(action)) return '01';
  if (/^(request|reply)\./.test(action)) return '02';
  if (/^(agent|ram|review)\./.test(action)) return '03';
  if (/^action\./.test(action) || /^(ACT|OBL)-/.test(entry.subject)) return '04';
  if (/^(proof|obligation|extension)\./.test(action) || /^(PRF|EXT)-/.test(entry.subject)) return '05';
  if (/^(closure|concern|record|records)\./.test(action) || /^(CLS|PKG)-/.test(entry.subject)) return '06';
  return '—';
}

async function get(path) {
  const response = await fetch(path, { headers: { 'X-Demo-User': userId } });
  const data = await response.json().catch(() => ({}));
  if (data.error?.code === 'SESSION_EXPIRED') location.reload();
  if (!response.ok) throw new Error(data.error?.message || `Request failed (${response.status}).`);
  return data;
}

async function loadReport() {
  if (!/^CON-[A-Za-z0-9-]+$/.test(caseId)) throw new Error('The case identifier is missing or invalid.');
  backLink.href = `/#/case/${encodeURIComponent(caseId)}/record`;
  const session = await get('/api/session');
  const cv = await get(`/api/cases/${encodeURIComponent(caseId)}`);
  const assessmentId = cv.assessment?.id || cv.stage04?.action?.basis?.assessmentId;
  const [assessment, ...rounds] = await Promise.all([
    assessmentId ? get(`/api/assessments/${encodeURIComponent(assessmentId)}`) : Promise.resolve(null),
    ...cv.rounds.map(round => get(`/api/review-rounds/${encodeURIComponent(round.id)}`)),
  ]);
  const users = new Map(session.users.map(user => [user.id, user.name]));
  content.replaceChildren(reportFor(cv, assessment, rounds, users));
  document.title = `${cv.concern.id} case report`;
  printButton.disabled = false;
}

printButton.addEventListener('click', () => window.print());
loadReport().catch(error => {
  const message = node('p', `The report could not be prepared: ${error.message}`);
  message.className = 'report-error';
  content.replaceChildren(message);
});
