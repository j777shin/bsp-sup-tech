import { DB, rows, get, ind, latest, series, indCode, fmtValue, fmtDate, fmtDT, label, userName, tierApplies } from "../data.js";
import { esc, badge, link, select, kpi, SCREEN } from "../ui.js";
import { site, teamsPostCount } from "../m365.js";

// Data flow, end to end: where each piece of data starts, which system owns
// it today, how the integration layer publishes and evaluates it, what the
// platform records, and on which screen it ends up. Every count is live from
// the dataset. The second half traces one indicator value through the chain.

const SCREENS = ["W1", "W7", "W3", "W2", "W8", "W4", "W5", "W6", "C1", "M1"];

// Sources → the entities they feed (from the data model's system-of-record
// column) → the screens those entities are used by.
function sources() {
  const n = (en, p) => ["AuditEvent", "ReviewTask", "PeerStatistic"].includes(en) ? "Unavailable" : rows(en, p).length;
  const bySys = {};
  for (const v of rows("IndicatorValue")) bySys[v.source_system] = (bySys[v.source_system] || 0) + 1;
  const byCh = {};
  for (const s of rows("Submission")) byCh[s.channel] = (byCh[s.channel] || 0) + 1;
  const sig = (src) => n("Signal", (s) => s.source === src);
  const ivScreens = Object.keys(DB.model.entities.IndicatorValue.used_by);
  return [
    { key: "intake", name: "Prudential reporting intake", owner: "DSA", via: "DC Stream · BEAMR · MPI-XML", what: Object.entries(byCh).map(([c, k]) => `${label(c)} ${k}`).join(" · "), count: `${n("Submission")} report sets`, ents: ["Submission", "ValidationIssue"] },
    { key: "SAFr QIT", name: "SAFr QIT", owner: "DSA · Hub", what: "credit, liquidity, capital ratios", count: `${bySys["SAFr QIT"].toLocaleString()} values`, ents: ["IndicatorValue"], screens: ivScreens },
    { key: "VisTA FIS", name: "VisTA FIS", owner: "DSA · Hub", what: "earnings and growth", count: `${bySys["VisTA FIS"].toLocaleString()} values`, ents: ["IndicatorValue"], screens: ivScreens },
    { key: "Credit Tech", name: "Credit Tech", owner: "DSA · Hub", what: "stage 2, top-20 borrowers", count: `${bySys["Credit Tech"].toLocaleString()} values`, ents: ["IndicatorValue"], screens: ivScreens },
    { key: "Compliance monitoring", name: "Compliance monitoring", owner: "FSD · Hub", what: "reserve deficiency, late reports", count: `${bySys["Compliance monitoring"].toLocaleString()} values · ${sig("compliance_monitoring")} signals`, ents: ["IndicatorValue"], screens: [...ivScreens, "M1"] },
    { key: "IDEA", name: "IDEA", owner: "DSA", what: "atypical account movements", count: `${sig("idea")} alerts`, ents: ["Signal"] },
    { key: "SFI Pulse", name: "SFI Pulse", owner: "DSA", what: "news by risk type and sentiment", count: `${n("NewsItem")} items → ${sig("sfi_pulse")} clusters`, ents: ["NewsItem"] },
    { key: "peers", name: "Peer statistics", owner: "DSA", what: "median, p25, p75 per peer group", count: `${n("PeerStatistic").toLocaleString()} rows`, ents: ["PeerStatistic"] },
    { key: "impact", name: "Impact rating", owner: "DSA · today by email", what: "SAFr impact, four factors", count: `${n("ImpactRating")} ratings`, ents: ["ImpactRating"] },
    { key: "registry", name: "Institution registry", owner: "FSS", what: "banks, groups, departments, users", count: `${n("Institution")} banks · ${n("FinancialGroup")} groups`, ents: ["Institution", "FinancialGroup", "Department", "User"] },
    { key: "config", name: "Governed library", owner: "DSP Configuration (agreed with DSA)", what: "indicator definitions, threshold rules", count: `${n("IndicatorDefinition", (d) => d.status === "approved")} indicators · ${n("ThresholdRule", (r) => r.status === "approved")} rules`, ents: ["IndicatorDefinition", "ThresholdRule"] },
  ].map((s) => ({ ...s, screens: s.screens || [...new Set(s.ents.flatMap((en) => Object.keys(DB.model.entities[en].used_by)))] }));
}

export function view(params, query) {
  const n = (en, p) => ["AuditEvent", "ReviewTask", "PeerStatistic"].includes(en) ? "Unavailable" : rows(en, p).length;
  const src = sources();
  const st = { within_range: 0, watch: 0, breach: 0 };
  for (const v of rows("IndicatorValue")) if (v.threshold_status) st[v.threshold_status]++;
  const bySrc = {};
  for (const s of rows("Signal")) bySrc[s.source] = (bySrc[s.source] || 0) + 1;
  const subs = rows("Submission", (s) => s.published_at);
  const hrs = (a, b) => (new Date(b) - new Date(a)) / 3600000;
  const lat = { validate: median(subs.map((s) => hrs(s.submitted_at, s.validated_at))), publish: median(subs.map((s) => hrs(s.validated_at, s.published_at))) };
  const ivs = rows("IndicatorValue", (v) => v.computed_at && v.submission_id && get("Submission", v.submission_id)?.published_at);
  lat.compute = median(ivs.map((v) => hrs(get("Submission", v.submission_id).published_at, v.computed_at)));
  const tsig = rows("Signal", (s) => s.source === "threshold" && s.indicator_value_id);
  lat.detect = median(tsig.map((s) => hrs(get("IndicatorValue", s.indicator_value_id).computed_at, s.detected_at)));

  const ctx = { n, st, bySrc, lat };
  const recordRows = Object.entries(DB.model.entities).filter(([, e]) => ["Signals", "Supervisory record", "AI services", "Foundation"].includes(e.layer) && e.system_of_record.startsWith("DSP"));
  const groups = [
    ["Signals and decisions", ["Signal", "SignalDecision"]],
    ["Risk assessment", ["RiskAssessment", "RAMCell", "SupportAssessment", "Override", "SignificantActivity"]],
    ["Supervisory diary and plan", ["TicklerEntry", "SupervisoryActivity"]],
    ["Requests, evidence, findings", ["InformationRequest", "EvidenceItem", "Finding"]],
    ["Decisions and corrective actions", ["SupervisoryDecision", "CorrectiveAction", "ReviewTask"]],
    ["AI drafts, reviewed by a person", ["AISummary", "AISummaryItem"]],
    ["Audit trail", ["AuditEvent"]],
  ];
  const recScreens = (ens) => [...new Set(ens.flatMap((en) => Object.keys(DB.model.entities[en].used_by)))];

  const html = `
    <h1>Data flow, end to end</h1>
    <p class="sub">From a bank's report to a decision on the dashboard. Left to right: where data starts, the system that owns it today, what the integration layer does with it, what the platform records, and the screen it reaches. Hover a source to see which screens it feeds. <span class="src">solution map; RM para 36, 40, 49; CS 13</span></p>

    <div class="flow" id="flow">
      <div class="fcol">
        <div class="fhead">1 · Origin</div>
        <div class="fnode origin"><b>${n("Institution")} supervised banks</b><small>file FRP and supporting reports quarterly through ${src[0].what.split(" · ").length} channels</small></div>
        <div class="fnode origin portal"><b>BSFI Portal <span class="badge b-outline">planned</span></b><small>banks' one login for submissions, requests, responses and deadlines, linked to the request and case records</small><span class="n">${n("InformationRequest", (r) => r.channel === "portal")} of ${n("InformationRequest")} requests already via portal</span></div>
        <div class="fnode origin"><b>Bank account movements</b><small>${n("Signal", (s) => s.source === "idea")} atypical patterns detected</small></div>
        <div class="fnode origin"><b>Market and media</b><small>${n("NewsItem")} news items about supervised banks</small></div>
        <div class="fnode origin"><b>Supervisors</b><small>${n("User")} users across ${n("Department")} departments</small></div>
      </div>
      <div class="farr">→</div>
      <div class="fcol">
        <div class="fhead">2 · Source systems <small>owned as today</small></div>
        ${src.map((s) => `<div class="fnode src" data-screens="${s.screens.join(" ")}"><b>${esc(s.name)}</b><small>${esc(s.what)}${s.via ? ` · ${esc(s.via)}` : ""}</small><span class="n">${esc(s.count)}</span><span class="own">${esc(s.owner)}</span></div>`).join("")}
      </div>
      <div class="farr">→</div>
      <div class="fcol">
        <div class="fhead">3 · Integration layer <small>TDIO with DSA; reads, never edits. Click a step for its rules.</small></div>
        ${INT_STEPS.map((x, k) => `<div class="fnode step click" data-step="${k}" role="button" tabindex="0"><b>${esc(x.title)}</b><small>${x.live(ctx)}</small>${x.lat ? `<span class="n">${x.lat(ctx)}</span>` : ""}</div>`).join("")}
      </div>
      <div class="farr">→</div>
      <div class="fcol">
        <div class="fhead">4 · The platform becomes the record</div>
        ${groups.map(([title, ens]) => `<div class="fnode rec" data-screens="${recScreens(ens).join(" ")}"><b>${esc(title)}</b><small>${ens.map((en) => `${esc(en)} ${n(en).toLocaleString()}`).join(" · ")}</small>${todayNote(ens)}</div>`).join("")}
      </div>
      <div class="farr">→</div>
      <div class="fcol">
        <div class="fhead">5 · One dashboard</div>
        ${SCREENS.map((c) => `<a class="fnode scr" data-screen="${c}" href="#/${c.toLowerCase()}${c === "W1" || c === "W2" ? "/INS-0007" : c === "W7" ? "/INS-0007/credit" : ""}"><b>${esc(SCREEN[c].name)}</b><small>${feeds(src, c)}</small></a>`).join("")}
      </div>
    </div>

    ${cycle()}

    ${intDetail(ctx)}

    ${msLane()}

    <h2>Which source reaches which screen</h2>
    <p class="small muted" style="margin-top:0">Derived from the data model: each source feeds entities, each entity is used by screens.</p>
    <div class="panel" style="overflow-x:auto"><table class="matrix"><thead><tr><th>Source</th><th>Owner today</th>${SCREENS.map((c) => `<th>${esc(SCREEN[c].short)}</th>`).join("")}</tr></thead><tbody>
      ${src.map((s) => `<tr><td><b>${esc(s.name)}</b><div class="muted small">${esc(s.ents.join(", "))}</div></td><td class="small">${esc(s.owner)}</td>${SCREENS.map((c) => `<td class="dot ${s.screens.includes(c) ? "on" : ""}">${s.screens.includes(c) ? "●" : ""}</td>`).join("")}</tr>`).join("")}
      <tr><td colspan="${SCREENS.length + 2}" class="small muted" style="padding-top:12px"><b>Around the record: the BSFI Portal and Microsoft 365</b> (channels, links, notices and sign-in, not read as data)</td></tr>
      ${MS_ROWS.map(([name, role, owner, scr]) => `<tr><td><b>${esc(name)}</b><div class="muted small">${esc(role)}</div></td><td class="small">${esc(owner)}</td>${SCREENS.map((c) => `<td class="dot ${scr.includes(c) ? "on" : ""}">${scr.includes(c) ? "○" : ""}</td>`).join("")}</tr>`).join("")}
    </tbody></table></div>

    ${trace(params, query)}`;

  const after = (root) => {
    const flow = root.querySelector("#flow");
    const nodes = [...flow.querySelectorAll("[data-screens]")];
    const scr = [...flow.querySelectorAll("[data-screen]")];
    const clear = () => { flow.classList.remove("hl"); nodes.concat(scr).forEach((el) => el.classList.remove("on")); };
    nodes.forEach((el) => {
      el.onmouseenter = () => { clear(); flow.classList.add("hl"); el.classList.add("on"); const set = el.dataset.screens.split(" "); scr.forEach((s) => { if (set.includes(s.dataset.screen)) s.classList.add("on"); }); };
      el.onmouseleave = clear;
    });
    scr.forEach((el) => {
      el.onmouseenter = () => { clear(); flow.classList.add("hl"); el.classList.add("on"); nodes.forEach((s) => { if (s.dataset.screens.split(" ").includes(el.dataset.screen)) s.classList.add("on"); }); };
      el.onmouseleave = clear;
    });
    const open = (k) => { root.querySelectorAll(".int-row").forEach((r) => r.classList.toggle("on", r.dataset.step === String(k))); const row = root.querySelector(`.int-row[data-step="${k}"]`); if (row) row.scrollIntoView({ behavior: "smooth", block: "center" }); };
    root.querySelectorAll(".fnode.step[data-step]").forEach((el) => { el.onclick = () => open(el.dataset.step); el.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(el.dataset.step); } }; });
    const b = root.querySelector("select[name=tb]"), i = root.querySelector("select[name=ti]"), p = root.querySelector("select[name=tp]");
    const go = (keep) => () => { location.hash = `/flow/${b.value}/${i.value}${keep ? "/" + p.value : ""}`; };
    if (b) { b.onchange = go(false); i.onchange = go(false); p.onchange = go(true); }
  };
  return { html, after };
}

const todayNote = (ens) => {
  const t = ens.map((en) => /\((?:today: |replaces )([^)]*)\)/.exec(DB.model.entities[en].system_of_record)?.[1]).filter(Boolean);
  return t.length ? `<span class="own">today: ${esc([...new Set(t)].join(", "))}</span>` : "";
};
const feeds = (src, c) => esc(src.filter((s) => s.screens.includes(c)).map((s) => s.name).join(", ")) || "record only";

// Trace one indicator value from the report it came from to the screens it reaches.
function trace(params, query) {
  const banks = rows("Institution");
  let iid = params[0], codeSel = params[1], period = params[2];
  if (!iid) {
    // default: the most recent threshold signal that already has a decision
    const dec = new Set(rows("SignalDecision").map((d) => d.signal_id));
    const linked = new Set([...rows("TicklerEntry").map((t) => t.source_ref), ...rows("AISummaryItem").map((i) => i.signal_id)]);
    const cands = rows("Signal", (x) => x.source === "threshold" && x.indicator_value_id && dec.has(x.signal_id)).sort((a, b) => b.detected_at.localeCompare(a.detected_at));
    const s = cands.find((x) => linked.has(x.signal_id)) || cands[0];
    const v = s && get("IndicatorValue", s.indicator_value_id);
    iid = v ? v.institution_id : "INS-0007"; codeSel = v ? indCode(v.indicator_id) : "CAR"; period = v ? v.reference_period : null;
  }
  const inst = get("Institution", iid) || banks[0];
  const defs = rows("IndicatorDefinition", (d) => d.status === "approved" && tierApplies(d, inst)).sort((a, b) => a.name.localeCompare(b.name));
  const def = ind(codeSel) || defs[0];
  const ser = series(inst.institution_id, def.code);
  const iv = ser.find((v) => v.reference_period === period) || latest(inst.institution_id, def.code);
  const sub = iv?.submission_id ? get("Submission", iv.submission_id) : null;
  const issues = sub ? rows("ValidationIssue", (x) => x.submission_id === sub.submission_id) : [];
  const rule = iv?.threshold_id ? get("ThresholdRule", iv.threshold_id) : null;
  const sig = iv ? rows("Signal", (s) => s.indicator_value_id === iv.value_id)[0] : null;
  const dec = sig ? rows("SignalDecision", (d) => d.signal_id === sig.signal_id)[0] : null;
  const tic = sig ? rows("TicklerEntry", (t) => t.source_ref === sig.signal_id)[0] : null;
  const act = dec?.activity_id ? get("SupervisoryActivity", dec.activity_id) : null;
  const ai = sig ? rows("AISummaryItem", (x) => x.signal_id === sig.signal_id)[0] : null;
  const hrs = (a, b) => a && b ? `${((new Date(b) - new Date(a)) / 3600000).toFixed(0)} h later` : "";

  const steps = [
    step("DSA", "Report filed by the bank", sub ? `${esc(sub.report_type)} for ${fmtDate(sub.reference_period)} via ${esc(label(sub.channel))}` : "no submission linked", sub ? `${fmtDT(sub.submitted_at)} · due ${fmtDate(sub.due_at)}${new Date(sub.submitted_at) > new Date(sub.due_at) ? ' <span class="badge b-red">late</span>' : ""}` : "", sub && badge(sub.status)),
    step("DSA", "Validated and published", sub ? `${issues.length} validation issue${issues.length === 1 ? "" : "s"}${issues.length ? ` (${issues.filter((x) => x.severity === "error").length} errors)` : ""} · ${sub.correction_rounds} correction round${sub.correction_rounds === 1 ? "" : "s"}` : "", sub ? `validated ${fmtDT(sub.validated_at)} · published ${fmtDT(sub.published_at)} · ${hrs(sub.submitted_at, sub.published_at)}` : "", sub && `<span class="badge b-blue">${esc(sub.channel === "api" ? "DC Stream" : sub.channel === "xml_upload" ? "MPI-XML" : "BEAMR")}</span>`),
    step("Integration", `${esc(def.name)} computed`, iv ? `<b class="big">${fmtValue(iv.value, def.unit)}</b> from ${esc(iv.source_system)} · ${esc(def.formula)}` : "no value published for this bank", iv ? `computed ${fmtDT(iv.computed_at)} · ${hrs(sub?.published_at, iv.computed_at)} · version ${def.version}` : "", iv && `<span class="badge b-blue">${esc(iv.source_system)}</span>`),
    step("Integration", "Governed rule applied", rule ? `watch ${fmtValue(rule.watch_value, def.unit)} · breach ${fmtValue(rule.breach_value, def.unit)} · ${esc(label(rule.scope))}${rule.scope_value ? " " + esc(rule.scope_value) : ""} rule v${rule.version}` : "no rule applies", rule ? `set by ${esc(userName(rule.set_by_user_id))}, effective ${fmtDate(rule.effective_from)}${rule.effective_to ? `, superseded after ${fmtDate(rule.effective_to)}: this period keeps the version it was judged against` : ""} · ${link("/c1/thresholds?code=" + def.code, "library")}` : "", iv && badge(iv.threshold_status)),
    step("Integration", "Signal raised", sig ? `${esc(sig.title)}<br><span class="muted">${esc(sig.detail || "")}</span>` : iv?.threshold_status === "within_range" ? "none: the value is within range" : "none recorded for this value", sig ? `detected ${fmtDT(sig.detected_at)} · ${hrs(iv.computed_at, sig.detected_at)} · assigned ${esc(userName(sig.assigned_to_user_id))} · decide by ${fmtDate(sig.decide_by)} · ${link(`/w3/${sig.status}?sig=${sig.signal_id}`, "signals queue")}` : "", sig && `${badge(sig.severity)} ${badge(sig.status)}`),
    step("DSP record", "Decision recorded", dec ? `${esc(label(dec.decision_type))}<br><span class="muted">${esc(dec.reason)}</span>` : sig ? `pending: ${esc(label(sig.status))}` : "—", dec ? `${esc(userName(dec.decided_by_user_id))} · ${fmtDT(dec.decided_at)} · ${hrs(sig.detected_at, dec.decided_at)}${dec.follow_up_due ? ` · follow up ${fmtDate(dec.follow_up_due)}` : ""}` : "", dec && badge("decided")),
    step("DSP record", "Written where the work lives", [tic && `tickler entry ${esc(tic.entry_id)} (today: OneNote)`, act && `activity ${esc(act.title)} (today: ROAM)`, ai && `cited in AI summary ${link(`/w8?s=${ai.summary_id}`, esc(ai.summary_id))}`, sig && site(inst).exists && `notice in Teams channel ${esc(site(inst).channel)} ${link(`/w1/${inst.institution_id}`, "bank view")}`].filter(Boolean).join("<br>") || (dec ? "no linked tickler entry, activity or AI line" : "—"), "", (tic || act || ai) && `<span class="badge b-purple">linked</span>`),
  ];
  const shows = iv ? [
    link(`/w1/${inst.institution_id}`, `bank view tile with source and date`),
    link(`/w7/${inst.institution_id}/${def.risk_area}`, `risk-area history against the rule and peers`),
    sig && link(`/w3/${sig.status}?sig=${sig.signal_id}`, "signals queue"),
    def.is_core && link("/m1", "management heatmap"),
    ai && link(`/w8?s=${ai.summary_id}`, "AI summary"),
  ].filter(Boolean) : [];

  return `
    <h2>Trace one value through the chain</h2>
    <div class="toolbar">
      <label>Bank ${select("tb", banks.map((b) => [b.institution_id, b.name]), inst.institution_id)}</label>
      <label>Indicator ${select("ti", defs.map((d) => [d.code, d.name]), def.code)}</label>
      <label>Period ${select("tp", ser.map((v) => [v.reference_period, `${v.reference_period} · ${label(v.threshold_status)}`]).reverse(), iv?.reference_period)}</label>
      <span class="muted small">${defs.length} indicators apply to the ${esc(inst.proportionality_tier)} tier</span>
    </div>
    <div class="chain">${steps.join('<div class="carr">→</div>')}</div>
    ${shows.length ? `<p class="small" style="margin-top:10px"><b>Where this value shows:</b> ${shows.join(", ")}. Same value, same source and date, on every screen; today it is re-keyed into SReP, OneNote and the RAM separately.</p>` : ""}`;
}

const step = (owner, title, body, meta, tag) => `<div class="cstep ${owner === "DSA" ? "dsa" : owner === "Integration" ? "int" : "rec"}">
  <div class="owner">${esc(owner)}</div><div class="t">${esc(title)} ${tag || ""}</div><div class="b">${body}</div>${meta ? `<div class="m">${meta}</div>` : ""}</div>`;

function median(a) { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }

// Microsoft 365 around the record: BSP's interim platform (CS slides 5, 6, 15)
// and the integration points the roadmap names for it (RM para 69).
const MS_ROWS = [
  ["BSFI Portal (planned)", "banks' channel: submissions, requests, responses", "BSP (owner to confirm)", ["W4", "W6", "W7"]],
  ["SReP team sites", "files: notebook, onsite and offsite folders", "FSS on SharePoint", ["W1", "W4"]],
  ["Teams channels", "notices on signals, reviews, AI drafts, DSA ratings", "FSS on Teams", ["W1", "W3", "W5", "W8"]],
  ["Active Directory", "sign-in and roles", "BSP IT", ["W1", "W7", "W3", "W2", "W8", "W4", "W5", "W6", "C1", "M1"]],
];

function msLane() {
  const n = (en, p) => ["AuditEvent", "ReviewTask", "PeerStatistic"].includes(en) ? "Unavailable" : rows(en, p).length;
  const banks = rows("Institution");
  const withSite = banks.filter((b) => b.srep_site_exists).length;
  const depts = rows("Department");
  const live = depts.filter((d) => d.is_srep_live).map((d) => d.code);
  const ev = rows("EvidenceItem");
  const evOnSite = ev.filter((e) => get("Institution", e.institution_id).srep_site_exists).length;
  const roles = [...new Set(rows("User").map((u) => u.role))].length;
  const node = (cls, title, body, own, n) => `<div class="fnode ms ${cls}"><b>${title}</b><small>${body}</small>${n ? `<span class="n">${n}</span>` : ""}${own ? `<span class="own">${own}</span>` : ""}</div>`;
  return `<div class="mslane">
    <div class="fhead">Around the record: the BSFI Portal and BSP's Microsoft 365 <small>the interim platform stays; the DSP links to it, notifies through it and signs in with it (RM para 69; CS slides 5, 6, 15). Simulated: nothing calls Microsoft 365.</small></div>
    <div class="grid">
      ${node("", "BSFI Portal (planned)", "the banks' side of the exchange: one login, task and status views for requests, submissions and deadlines, secure exchange and a consistent audit trail, integrated with the DSP's workflows. Which interfaces exist today and which are planned is to confirm", "RM, international practice: BSFI portal; data model channel 'portal'", `${n("InformationRequest", (r) => r.channel === "portal")} requests and ${n("SupervisoryDecision", (d) => d.issue_channel === "portal")} decisions via portal · ${n("Submission")} submissions arrive through DSA's intake`)}
      ${node("", "SReP team sites (SharePoint)", "one site per bank: surveillance notebook, onsite and offsite folders. Evidence files stay here; the requests and evidence screen indexes them and the bank view links to the site", `${live.join(", ") || "no department"} live; others implementing (how many by December: to confirm, CS 32 Q5)`, `${withSite} of ${banks.length} banks have a site · ${evOnSite} of ${ev.length} evidence files on a site`)}
      ${node("", "Teams channels", "one per bank. Signals assigned, decisions, review steps, AI drafts and DSA impact ratings appear as notices that link back to the record; discussion stays in Teams", "replaces the email hand-offs (14 of 29 steps use email, CS 16)", `${withSite} channels · ${teamsPostCount()} notices derived from records`)}
      ${node("", "OneNote notebooks", "the working papers move into structured records: tickler, RAM, overrides", "today: matrix pages typed by hand (CS 15)", `${n("TicklerEntry")} tickler entries · ${n("RiskAssessment")} RAMs · ${n("Override")} overrides`)}
      ${node("", "Active Directory", "single sign-on and roles; reviews route by role, and every audit event carries the signed-in user", "today: limited role-based permissions (CS 15)", `${n("User")} users · ${roles} roles`)}
      ${node("", "Analytics Hub (SharePoint)", "already shown above: its dashboards are the source systems in column 2", "DSA, separate SharePoint site", "")}
      ${node("gap", "Power Automate", "workflows in the interim portal. Which ones run today is unknown, so none is drawn here", "gap to confirm with BSP (CS 15)", "")}
    </div></div>`;
}

// The integration layer, step by step. Each step says who owns it, what it
// does today, the rule the platform holds it to, what is still open, and where
// the prototype shows it. Everything is quoted or paraphrased from the refs:
// CS = Current State deck (Nov 9), RM = Strategy and Roadmap v3,
// DM = data model v0.1, map = solution map.
const fmtH = (h) => (h < 1 ? `${Math.round(h * 60)} min` : `${h.toFixed(0)} h`);
const INT_STEPS = [
  {
    title: "Validate",
    live: (c) => `${c.n("ValidationIssue")} issues, ${c.n("ValidationIssue", (v) => v.severity === "error")} errors; ${c.n("Submission", (s) => s.correction_rounds > 0)} report sets corrected`,
    lat: (c) => fmtH(c.lat.validate),
    owner: "DSA: validation scripts and error trackers",
    today: "Automatic and manual checks; errors returned to the bank; correction rounds tracked in Excel. API XML cut validation from about an hour to under a minute.",
    rule: "The DSP consumes validated data only; it does not replace reporting infrastructure.",
    open: "Data quality rules: DSA to share.",
    proto: "Validation issues per submission, shown on the risk-area dashboard.",
    cite: "CS 14, 23; RM para 69",
  },
  {
    title: "Publish with source, date, version",
    live: () => "DSA stays the record for every value; the DSP reads, never edits",
    lat: (c) => `+${fmtH(c.lat.publish)}`,
    owner: "DSA owns the data; TDIO with DSA own the interface",
    today: "Figures are retyped from the Hub into OneNote, Excel or Word; final impact ratings arrive by email.",
    rule: "Well-defined, versioned APIs. Every value arrives with source, date and version. Target: one day from submission to the bank page.",
    open: "Institution and period keys, extract or API mechanism, refresh cadence, ownership and lineage. The one-day refresh is an ambition, not a verified service level.",
    proto: "Each value carries its source system and submission; impact ratings carry their publication date.",
    cite: "CS 13, 20, 40; RM para 60; map",
  },
  {
    title: "Compute indicators",
    live: (c) => `${c.n("IndicatorValue").toLocaleString()} values for ${c.n("IndicatorDefinition", (d) => d.status === "approved")} governed indicators`,
    lat: (c) => `+${fmtH(c.lat.compute)}`,
    owner: "Definitions agreed with DSA, held in the DSP's configuration",
    today: "Indicator lists in Excel, with inconsistent formulas and versions.",
    rule: "One governed definition per indicator: formula, owner, source system, version.",
    open: "Indicator ownership and versions, for the DSA clinic. Which Hub tool produces each ratio is a data-model assumption.",
    proto: "The indicator and threshold library; each value records when it was computed and under which definition.",
    cite: "CS 15, 52; RM para 60; DM IndicatorDefinition",
  },
  {
    title: "Apply the rule of the day",
    live: (c) => `${badge("within_range")} ${c.st.within_range.toLocaleString()} · ${badge("watch")} ${c.st.watch} · ${badge("breach")} ${c.st.breach}`,
    owner: "A risk specialist sets each threshold; the SAFr TWG approves",
    today: "Many views, no standard thresholds or actions.",
    rule: "Thresholds set by their owner, approved, with version history; each breach names the action it triggers.",
    open: "The levels themselves, set at the risk-area tables on Days 1 and 2. Levels in the prototype are placeholders.",
    proto: "Change a level in the library and every screen re-evaluates.",
    cite: "CS 17, 38, 40; DM Gaps for BSP",
  },
  {
    title: "Raise signals",
    live: (c) => Object.entries(c.bySrc).map(([k, v]) => `${label(k)} ${v}`).join(" · "),
    lat: (c) => `+${fmtH(c.lat.detect)}`,
    owner: "The DSP, from thresholds, IDEA, SFI Pulse and compliance monitoring",
    today: "Early warning in DC Stream and BEAMR is not standard and raises no automatic alerts; red flags can go unactioned.",
    rule: "One signals queue; every signal ends in a recorded decision, dismissals included, within the rule's deadline.",
    open: "Escalation options and the RMOD role.",
    proto: "The signals queue; each signal has an assignee and a decide-by date.",
    cite: "CS 12, 17, 40, 55; DM Q1",
  },
  {
    title: "Draft with AI, label it",
    live: (c) => `${c.n("AISummary")} weekly drafts, ${c.n("AISummaryItem")} lines, each citing a signal`,
    owner: "AI-enabled supervisory services, under BSP's AI governance",
    today: "AI tools on the Hub (SFI Pulse, IDEA, the FSS Virtual Assistant) sit apart from the working paper.",
    rule: "AI output labelled with its sources, approved or rejected by a supervisor, and logged. Nothing is saved without approval.",
    open: "The sandbox model to use.",
    proto: "The AI signal summary; an approved draft is written to the bank's tickler.",
    cite: "CS 8, 12, 40, 42; RM para 58-59; map",
  },
  {
    title: "Audit every step",
    live: () => "Historical audit count unavailable here; current events are in Management",
    owner: "DSP foundation layer",
    today: "Approvals by email; limited audit trail at closure.",
    rule: "Who, what, when and why for every write, by a user, the system or AI.",
    open: "Retention rules.",
    proto: "Every write in the demo adds an audit event; the management view shows the trail.",
    cite: "CS 18, 20, 64; RM para 44, 59",
  },
];

function intDetail(ctx) {
  return `<div class="int-detail">
    <h2>The integration layer, step by step</h2>
    <p class="small muted" style="margin-top:0">API-first connectivity to DSA's pipelines and reporting systems, registries, document systems, notification services and identity (RM para 61, 69). The DSP consumes validated data and does not duplicate collection or validation (RM para 60). These interfaces are a working draft for BSP to validate, not confirmed capabilities (CS 20); the Day 3 integration map session sets flows, latency targets and owners (CS 49). Hours are medians from the synthetic data, not measurements of BSP's pipelines.</p>
    <div class="panel" style="overflow-x:auto;padding:4px 12px"><table class="int-table">
      <thead><tr><th>Step</th><th>Who owns it</th><th>Today</th><th>Rule in the platform</th><th>Still open</th><th>Where to see it</th></tr></thead>
      <tbody>${INT_STEPS.map((x, k) => `<tr class="int-row" data-step="${k}">
        <td><b>${esc(x.title)}</b>${x.lat ? `<div class="mono muted">${x.lat(ctx)}</div>` : ""}<div class="src">${esc(x.cite)}</div></td>
        <td>${esc(x.owner)}</td><td>${esc(x.today)}</td><td>${esc(x.rule)}</td><td class="open">${esc(x.open)}</td><td>${esc(x.proto)}</td></tr>`).join("")}
      </tbody></table></div>
    <p class="small muted">Identity, documents and notifications go through the same layer; they are drawn under Microsoft 365 below.</p>
  </div>`;
}

// The supervision cycle the data flow serves (solution map arrows; RM para 68:
// structured hand-offs back into off-site monitoring). Every count comes from
// the links in the records, so the loop is shown, not asserted.
function cycle() {
  const n = (en, p) => ["AuditEvent", "ReviewTask", "PeerStatistic"].includes(en) ? "Unavailable" : rows(en, p).length;
  const cellsFromValues = n("RAMCell", (c) => c.linked_value_ids?.length);
  const cellsFromFindings = n("RAMCell", (c) => c.linked_finding_ids?.length);
  const findingsInRam = new Set(rows("RAMCell").flatMap((c) => c.linked_finding_ids || [])).size;
  const fromActivities = n("Finding", (f) => f.activity_id);
  const offsiteFindings = n("Finding", (f) => !f.activity_id);
  const decisionsOnFindings = n("SupervisoryDecision", (d) => d.finding_ids?.length);
  const capsClosedWithEvidence = n("CorrectiveAction", (c) => c.closure_evidence_ids?.length);
  const sd = rows("SignalDecision");
  const acted = sd.filter((d) => d.decision_type !== "dismiss" && d.decision_type !== "log_event");
  const byType = {};
  for (const d of acted) byType[d.decision_type] = (byType[d.decision_type] || 0) + 1;
  const planned = n("SupervisoryActivity", (a) => a.status === "planned");
  const stage = (title, body, items, href, cls = "") => `<a class="cyc-stage ${cls}" href="#${href}"><b>${title}</b><small>${body}</small><span class="n">${items}</span></a>`;
  return `<div class="cycle-wrap">
    <h2>The supervision cycle this flow serves</h2>
    <p class="small muted" style="margin-top:0">Data and evidence inform analysis and the SAFr assessment; the assessment informs priorities and activities; findings, decisions and follow-up feed back into the next assessment. Offsite supervision runs continuously and can act straight from a signal. Arrows count the links in the records. <span class="src">solution map; RM para 68</span></p>
    <div class="cycle">
      <div class="cyc-short"><span>Offsite, continuous: act straight from a signal, without waiting for the cycle</span><b>${acted.length} signal decisions</b> ${Object.entries(byType).map(([k, v]) => `${label(k)} ${v}`).join(", ")} → ${link("/w3/decided", "signals queue")}</div>
      <div class="cyc-row">
        ${stage("Data and evidence", "values from DSA, signals, evidence from requests", `${n("IndicatorValue").toLocaleString()} values · ${n("Signal")} signals · ${n("EvidenceItem")} evidence items`, "/w7/INS-0007/credit")}
        <div class="cyc-arr"><span>${cellsFromValues} RAM cells prefilled from values</span>→</div>
        ${stage("Analysis and SAFr assessment", "RAM cells, overrides, composite rating", `${n("RiskAssessment")} RAMs · ${n("RAMCell")} cells · ${n("Override")} overrides`, "/w2/INS-0007")}
        <div class="cyc-arr gap"><span>${planned} activities planned; the link from a rating to the work it prioritises is not in the data model yet</span>→</div>
        ${stage("Priorities and activities", "monitoring, reviews, examinations, requests", `${n("SupervisoryActivity")} activities · ${n("InformationRequest")} requests`, "/w4/INS-0007")}
        <div class="cyc-arr"><span>${fromActivities} findings from activities</span>→</div>
        ${stage("Findings, decisions and follow-up", "issue register, decisions, corrective actions", `${n("Finding")} findings (${offsiteFindings} offsite) · ${n("SupervisoryDecision")} decisions · ${n("CorrectiveAction")} CAP items`, "/w6")}
      </div>
      <div class="cyc-back"><span>Feeds the next assessment:</span> <b>${findingsInRam}</b> findings linked into <b>${cellsFromFindings}</b> RAM cells · <b>${decisionsOnFindings}</b> decisions based on findings · <b>${capsClosedWithEvidence}</b> CAP items closed with evidence → ${link("/w2/INS-0007", "RAM working paper")}</div>
      <div class="cyc-ai"><b>AI-enabled supervisory services, shared by every stage</b>
        <span><i>Data:</i> SFI Pulse and IDEA detection (DSA)</span>
        <span><i>Analysis:</i> weekly signal summary, historically interactive in the earlier prototype</span>
        <span><i>Priorities and findings:</i> drafting, summarisation and supervised search, roadmap phase 1, not in the prototype</span>
        <span class="muted">Each use case names its sources, output, checks, traceability and the person who approves it. ${link("/w8", "See the AI summary's card")}</span></div>
    </div>
  </div>`;
}
