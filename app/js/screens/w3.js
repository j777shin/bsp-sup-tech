import { DB, rows, get, fmtValue, fmtDate, fmtDT, ageDays, daysLeft, userName, indCode, insert, audit, newId, nowStr, update, notify, AS_OF, label, instName } from "../data.js";
import { esc, badge, table, select, link, code, dl, toast, sourceStrip } from "../ui.js";

// W3 Signals queue. Reads Signal, IndicatorValue, NewsItem, ThresholdRule.
// Writes Signal status, SignalDecision, SupervisoryActivity (propose examination), TicklerEntry (log event).
const TABS = ["new", "in_review", "decided", "escalated"];
const DECISIONS = ["dismiss", "log_event", "enhanced_monitoring", "request_to_bank", "deep_dive", "propose_examination", "escalate_to_rmod"];

export function view(params, query) {
  const tab = TABS.includes(params[0]) ? params[0] : "new";
  const mine = query.mine === "1";
  const selId = query.sig;
  const all = rows("Signal", (s) => !mine || s.assigned_to_user_id === DB.currentUser.user_id);
  const list = all.filter((s) => s.status === tab).sort((a, b) => sevRank(b) - sevRank(a) || a.detected_at.localeCompare(b.detected_at));
  const sel = selId ? get("Signal", selId) : list[0];
  const counts = Object.fromEntries(TABS.map((t) => [t, all.filter((s) => s.status === t).length]));

  const html = `
    <h1>Signals queue</h1>
    <p class="sub">Anything that asks for supervisory attention, from thresholds, IDEA, SFI Pulse, compliance monitoring or a supervisor. Every signal must end in a recorded decision, dismissals included. <span class="src">DD 114, 116; WB 3.5</span></p>
    ${sourceStrip("W3", { systems: ["SAFr QIT", "VisTA FIS", "Credit Tech", "Compliance monitoring", "IDEA", "SFI Pulse"] })}
    <div class="toolbar">
      <div class="tabs" style="margin:0;border:none">${TABS.map((t) => `<a href="#/w3/${t}${mine ? "?mine=1" : ""}" class="${t === tab ? "active" : ""}">${esc(label(t))}<span class="n">${counts[t]}</span></a>`).join("")}</div>
      <span class="spacer" style="flex:1"></span>
      <label><input type="checkbox" id="mine" ${mine ? "checked" : ""}> Only mine (${esc(DB.currentUser.display_name)})</label>
    </div>
    <div class="row">
      <div style="flex:3 1 520px">${table([
        { h: "Bank", f: (s) => link(`/w1/${s.institution_id}`, esc(get("Institution", s.institution_id).short_name), "mono") },
        { h: "Source", f: (s) => badge(s.source) },
        { h: "Signal", f: (s) => `${esc(s.title)}<div class="muted small">${esc(s.detail || "")}</div>` },
        { h: "Severity", f: (s) => badge(s.severity) },
        { h: "Age", f: (s) => `${ageDays(s.detected_at)} d`, num: true },
        { h: "Decide by", f: (s) => s.decide_by ? `${fmtDate(s.decide_by)}${daysLeft(s.decide_by) < 0 && (tab === "new" || tab === "in_review") ? ' <span class="badge b-red">late</span>' : ""}` : "—", cls: "nowrap" },
        { h: "Assigned", f: (s) => esc(userName(s.assigned_to_user_id)) },
      ], list, { rowAttrs: (s) => `class="click ${sel && s.signal_id === sel.signal_id ? "sel" : ""}" data-sig="${s.signal_id}"`, empty: `No ${label(tab)} signals.` })}</div>
      <div style="flex:2 1 360px">${sel ? detail(sel) : '<p class="empty">Select a signal.</p>'}</div>
    </div>`;

  const after = (root) => {
    root.querySelector("#mine").onchange = (e) => { location.hash = `/w3/${tab}${e.target.checked ? "?mine=1" : ""}`; };
    root.querySelectorAll("tr[data-sig]").forEach((tr) => { tr.onclick = () => { location.hash = `/w3/${tab}?${mine ? "mine=1&" : ""}sig=${tr.dataset.sig}`; }; });
    const startBtn = root.querySelector("#start-review");
    if (startBtn) startBtn.onclick = () => { update("Signal", sel.signal_id, { status: "in_review" }); toast("Signal moved to in review"); };
    const form = root.querySelector("#decide");
    if (form) form.onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(form);
      const reason = (f.get("reason") || "").trim();
      const type = f.get("decision_type");
      if (!reason) { root.querySelector("#decide-err").textContent = "A reason is mandatory, including for dismissals."; return; }
      decide(sel, type, reason, f.get("follow_up_due") || null);
      toast(`Decision recorded: ${label(type)}`);
      location.hash = `/w3/${type === "escalate_to_rmod" ? "escalated" : "decided"}?sig=${sel.signal_id}`;
    };
  };
  return { html, after };
}

const sevRank = (s) => ({ critical: 4, high: 3, medium: 2, low: 1 }[s.severity] || 0);

function detail(s) {
  const inst = get("Institution", s.institution_id);
  const iv = s.indicator_value_id ? get("IndicatorValue", s.indicator_value_id) : null;
  const def = iv ? get("IndicatorDefinition", iv.indicator_id) : null;
  const rule = s.threshold_id ? get("ThresholdRule", s.threshold_id) : null;
  const sub = s.submission_id ? get("Submission", s.submission_id) : null;
  const news = (s.news_ids || []).map((n) => get("NewsItem", n)).filter(Boolean);
  const decs = rows("SignalDecision", (d) => d.signal_id === s.signal_id);
  const open = s.status === "new" || s.status === "in_review";
  let evidence = "";
  if (iv) evidence += `<h3>Indicator value (DSA)</h3>${dl([
    ["Indicator", `${esc(def.name)} <span class="mono muted">${esc(def.code)} v${def.version}</span>`],
    ["Value", `<b>${fmtValue(iv.value, def.unit)}</b> ${badge(iv.threshold_status)} for ${fmtDate(iv.reference_period)}`],
    ["Source", `${esc(iv.source_system)} · computed ${fmtDT(iv.computed_at)} · from ${code(iv.submission_id)}`],
    ["Rule applied", rule ? `${code(rule.threshold_id)}: watch ${fmtValue(rule.watch_value, def.unit)}, breach ${fmtValue(rule.breach_value, def.unit)} → ${esc(label(rule.action_on_breach))}; decide within ${rule.decide_within_days ?? 5} days` : "—"],
    ["Peer context", link(`/w7/${s.institution_id}/${def.risk_area}`, `Open the ${def.risk_area} dashboard →`)],
  ])}`;
  if (sub && !iv) evidence += `<h3>Submission (DSA)</h3>${dl([["Report", `${esc(sub.report_type)} for ${fmtDate(sub.reference_period)} ${badge(sub.status)}`], ["Due / submitted", `${fmtDT(sub.due_at)} / ${fmtDT(sub.submitted_at)}`], ["Published", fmtDT(sub.published_at)]])}`;
  if (s.source_payload) evidence += `<h3>Source output (${esc(label(s.source))})</h3><pre class="mono small" style="background:#f7f8fa;padding:8px;border-radius:6px;margin:0">${esc(JSON.stringify(s.source_payload, null, 1))}</pre>`;
  if (news.length) evidence += `<h3>SFI Pulse items (${news.length})</h3>${table([
    { h: "When", f: (n) => fmtDT(n.published_at), cls: "nowrap" }, { h: "Channel", f: (n) => esc(label(n.channel)) },
    { h: "Headline", f: (n) => esc(n.headline) }, { h: "Sentiment", f: (n) => n.sentiment_score.toFixed(2), num: true }], news)}`;

  const history = decs.length ? `<h3>Recorded decision</h3>${decs.map((d) => dl([
    ["Decision", badge(d.decision_type, "navy")], ["Reason", esc(d.reason)], ["By", `${esc(userName(d.decided_by_user_id))} · ${fmtDT(d.decided_at)}`],
    ["Follow-up", d.follow_up_due ? fmtDate(d.follow_up_due) : "—"],
    ["Creates", [d.activity_id ? `${code(d.activity_id)} ${esc(get("SupervisoryActivity", d.activity_id)?.title || "")}` : "", d.tickler_entry_id ? `tickler ${code(d.tickler_entry_id)}` : ""].filter(Boolean).join("<br>") || "—"],
  ])).join("")}` : "";

  const form = open ? `<h3>Record a decision</h3>
    <form class="form" id="decide">
      <label>Decision ${select("decision_type", DECISIONS, rule ? ({ log_event: "log_event", enhanced_monitoring: "enhanced_monitoring", request_to_bank: "request_to_bank", deep_dive: "deep_dive", examination: "propose_examination" }[rule.action_on_breach] || "log_event") : "log_event")}</label>
      <label>Reason (mandatory) <textarea name="reason" placeholder="Why this decision, in the bank's context"></textarea></label>
      <label>Follow-up due <input type="date" name="follow_up_due" min="${AS_OF}"></label>
      <div class="actions"><span class="err" id="decide-err"></span>${s.status === "new" ? '<button type="button" id="start-review">Start review</button>' : ""}<button class="primary">Record decision</button></div>
    </form>
    <p class="note">Offsite supervision can act here directly, without waiting for the next cycle: “request to bank”, “deep dive” and “enhanced monitoring” start follow-up from this signal, and “propose examination” puts a targeted examination into the supervisory plan straight away. Every decision writes a SignalDecision and an AuditEvent; “log event” writes a tickler entry. Escalation options and the RMOD role are a gap to confirm with BSP (CS 32 Q1).</p>` : "";

  return `<div class="panel">
    <h2>${esc(s.title)} ${badge(s.severity)} ${badge(s.status)}</h2>
    ${dl([
      ["Bank", `${link(`/w1/${s.institution_id}`, esc(inst.name))} · ${esc(label(inst.institution_type))}, Sub Sector ${esc(inst.sub_sector)}`],
      ["Signal", `${code(s.signal_id)} · ${badge(s.source)} ${esc(label(s.signal_type))}`],
      ["Detail", esc(s.detail || "—")],
      ["Detected", `${fmtDT(s.detected_at)} (${ageDays(s.detected_at)} days ago)`],
      ["Decide by", s.decide_by ? `${fmtDate(s.decide_by)} (${daysLeft(s.decide_by)} days left)` : "—"],
      ["Assigned to", esc(userName(s.assigned_to_user_id))],
    ])}
    ${evidence}${history}${form}
  </div>`;
}

function decide(s, type, reason, followUp) {
  const inst = get("Institution", s.institution_id);
  const did = newId("DEC");
  let activity_id = null, tickler_entry_id = null;
  if (type === "propose_examination") {
    activity_id = `ACT-${s.institution_id.slice(4)}-2027-EX-${did.slice(4)}`;
    const def = s.indicator_value_id ? get("IndicatorDefinition", get("IndicatorValue", s.indicator_value_id).indicator_id) : null;
    const examiners = rows("User", (u) => u.department_id === inst.department_id && (u.role === "examiner" || u.role === "examiner_in_charge")).map((u) => u.user_id);
    insert("SupervisoryActivity", { activity_id, institution_id: s.institution_id, activity_type: "onsite_examination_targeted",
      title: `Targeted examination: ${def ? def.risk_area + " risk" : s.title.toLowerCase()}`, planned_quarter: "2027Q2", start_date: null, end_date: null,
      status: "planned", lead_user_id: examiners[0] || DB.currentUser.user_id, team_user_ids: examiners, origin_decision_id: did });
    audit("create", "SupervisoryActivity", activity_id, { after: { status: "planned", origin_decision_id: did } });
  }
  if (type === "log_event") {
    tickler_entry_id = newId("TIC");
    insert("TicklerEntry", { entry_id: tickler_entry_id, institution_id: s.institution_id, entry_date: AS_OF, category: s.source === "sfi_pulse" ? "news" : "other",
      text: `Logged from signal: ${s.title}`, author_user_id: DB.currentUser.user_id, source_ref: s.signal_id });
    audit("create", "TicklerEntry", tickler_entry_id, { after: { source_ref: s.signal_id } });
  }
  insert("SignalDecision", { decision_id: did, signal_id: s.signal_id, decision_type: type, reason, decided_by_user_id: DB.currentUser.user_id,
    decided_at: nowStr(), follow_up_due: followUp, activity_id, tickler_entry_id });
  const status = type === "escalate_to_rmod" ? "escalated" : "decided";
  const before = { status: s.status };
  s.status = status;
  audit("decide", "Signal", s.signal_id, { before, after: { status, decision: type }, reason, version: 1 });
  notify();
}
