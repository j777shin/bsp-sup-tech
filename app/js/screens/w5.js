import { DB, rows, get, fmtDate, fmtDT, label, userName, update, nowStr, myReviews, rollUp, notify } from "../data.js";
import { esc, badge, table, select, link, code, dl, toast, sourceStrip } from "../ui.js";

// W5 Findings and report review. The review queue is live (it closes the S8
// loop: Teresa approves Lara's override); the issue register is shown static.
const SEVERITIES = ["low", "medium", "high", "critical"];

export function view(params, query) {
  const sel = get("Finding", query.f);
  const sev = query.sev || "", status = query.status || "", bank = query.bank || "";
  const findings = rows("Finding", (f) => (!sev || f.severity === sev) && (!status || f.status === status) && (!bank || f.institution_id === bank))
    .sort((a, b) => b.identified_at.localeCompare(a.identified_at));
  const mine = myReviews();
  const allPending = rows("ReviewTask", (t) => t.status === "pending");
  const nextReviewer = allPending.some((t) => t.reviewer_user_id === "USR-TVILLANUEVA") ? "USR-TVILLANUEVA" : allPending[0]?.reviewer_user_id;

  const html = `
    <h1>Findings and report review</h1>
    <p class="sub">One review queue for every work product (RAM, override, finding, report, decision, threshold), routed by role instead of by email, and one issue register with severity, evidence and owner across banks. <span class="src">RM para 54; CS 22 handoffs 6, 10; CS 61</span></p>
    ${sourceStrip("W5")}

    <div class="panel"><h2>Review queue for ${esc(DB.currentUser.display_name)} <span class="muted small" style="font-weight:400">${mine.length} pending for you, ${allPending.length} in total; today approvals go by email</span></h2>
      <p class="small muted" style="margin:-4px 0 8px">Each review goes only to its assigned reviewer, who is never the preparer: overrides go to the preparer's division chief, decisions to the director (approval matrix, to confirm with BSP). Approving and returning are both recorded with the reviewer's name.</p>
      ${table([
        { h: "Object", f: (t) => `${badge(t.object_type, "gray")} ${objectLink(t)}` },
        { h: "What", f: (t) => describe(t) },
        { h: "Step", f: (t) => esc(label(t.step)) },
        { h: "v", f: (t) => t.object_version, num: true },
        { h: "Assigned", f: (t) => fmtDT(t.assigned_at), cls: "nowrap" },
        { h: "Due", f: (t) => `${fmtDT(t.due_at)}${t.due_at && t.due_at < "2026-12-14" ? ' <span class="badge b-red">late</span>' : ""}`, cls: "nowrap" },
        { h: "", f: (t) => `<div class="pill-row"><button class="small" data-rev="${t.review_id}" data-v="rejected">Return</button><button class="small primary" data-rev="${t.review_id}" data-v="approved">Approve</button></div>` },
      ], mine, { empty: `Nothing waits for ${DB.currentUser.display_name}.` })}
      ${!mine.length && nextReviewer ? `<p class="small"><button class="small primary" id="as-reviewer">Sign in as ${esc(userName(nextReviewer))}</button> <span class="muted">to see what waits for ${esc(label(get("User", nextReviewer).role))} review${nextReviewer === "USR-TVILLANUEVA" ? ", including the override and Lara's RAM" : ""}. In BSP this would be a separate Active Directory sign-in.</span></p>` : ""}
      ${allPending.length ? `<p class="muted small">All pending: ${Object.entries(allPending.reduce((m, t) => ((m[t.reviewer_user_id] = (m[t.reviewer_user_id] || 0) + 1), m), {})).map(([u, n]) => `${esc(userName(u))} ${n}`).join(" · ")}.</p>` : ""}</div>

    <h2>Issue register <span class="muted small" style="font-weight:400">static in this sprint</span></h2>
    <div class="toolbar">
      <label>Severity ${select("sev", SEVERITIES, sev, { blank: "All" })}</label>
      <label>Status ${select("status", ["draft", "under_review", "final", "communicated", "closed"], status, { blank: "All" })}</label>
      <label>Bank ${select("bank", rows("Institution").map((b) => [b.institution_id, b.short_name]), bank, { blank: "All" })}</label>
      <span class="muted small">${findings.length} findings</span>
    </div>
    <div class="row">
      <div style="flex:3 1 560px">${table([
        { h: "Bank", f: (f) => link(`/w1/${f.institution_id}`, esc(get("Institution", f.institution_id).short_name), "mono") },
        { h: "Finding", f: (f) => `${esc(f.title)}<div class="mono muted small">${esc(f.finding_id)} v${f.version} · ${f.activity_id ? esc(f.activity_id) : "offsite"}</div>` },
        { h: "Risk", f: (f) => esc(label(f.risk_type)) },
        { h: "Severity", f: (f) => badge(f.severity) },
        { h: "Status", f: (f) => badge(f.status) },
        { h: "Identified", f: (f) => fmtDate(f.identified_at), cls: "nowrap" },
        { h: "Evidence", f: (f) => f.evidence_ids.length, num: true },
      ], findings, { rowAttrs: (f) => `class="click ${sel && sel.finding_id === f.finding_id ? "sel" : ""}" data-f="${f.finding_id}"` })}</div>
      <div style="flex:2 1 360px">${sel ? findingPanel(sel) : '<p class="empty">Select a finding to see its evidence, the RAM cells it feeds, and the decisions and corrective actions that follow from it.</p>'}</div>
    </div>`;

  const after = (root) => {
    const q = () => { const p = new URLSearchParams(); for (const k of ["sev", "status", "bank"]) { const v = root.querySelector(`select[name=${k}]`).value; if (v) p.set(k, v); } return p.toString(); };
    for (const k of ["sev", "status", "bank"]) root.querySelector(`select[name=${k}]`).onchange = () => { location.hash = `/w5?${q()}`; };
    root.querySelectorAll("tr[data-f]").forEach((tr) => { tr.onclick = () => { location.hash = `/w5?${q()}&f=${tr.dataset.f}`; }; });
    const asr = root.querySelector("#as-reviewer");
    if (asr) asr.onclick = () => { DB.currentUser = get("User", nextReviewer); notify(); };
    root.querySelectorAll("button[data-rev]").forEach((b) => { b.onclick = () => {
      const comment = b.dataset.v === "rejected" ? prompt("Comment for the preparer (required):") : prompt("Comment (optional):");
      if (b.dataset.v === "rejected" && !comment) return;
      decideReview(get("ReviewTask", b.dataset.rev), b.dataset.v, comment || null);
      toast(b.dataset.v === "approved" ? "Approved and audited" : "Returned to preparer");
    }; });
  };
  return { html, after };
}

export function objectLink(t) {
  const id = t.object_id;
  const map = { risk_assessment: () => `/w2/${get("RiskAssessment", id).institution_id}`, override: () => `/w2/${get("RiskAssessment", get("Override", id).ram_id).institution_id}?cell=${get("Override", id).target_id}`,
    finding: () => `/w5?f=${id}`, report_of_examination: () => `/w4/${get("SupervisoryActivity", id).institution_id}`, supervisory_decision: () => `/w6/${get("SupervisoryDecision", id).institution_id}`,
    threshold_rule: () => `/c1/thresholds`, indicator_definition: () => `/c1/indicators` };
  return link(map[t.object_type] ? map[t.object_type]() : "/", esc(id), "mono");
}

export function describe(t) {
  const id = t.object_id;
  switch (t.object_type) {
    case "risk_assessment": { const r = get("RiskAssessment", id); return `${esc(get("Institution", r.institution_id).name)} · composite ${badge(r.composite_calculated)}`; }
    case "override": { const o = get("Override", id); return `${esc(label(o.target_type))} ${code(o.target_id)}: ${badge(o.baseline_rating)} → ${badge(o.proposed_rating)}<div class="muted small">${esc(o.reason)}</div>`; }
    case "finding": { const f = get("Finding", id); return `${esc(f.title)} ${badge(f.severity)}`; }
    case "report_of_examination": { const a = get("SupervisoryActivity", id); return `${esc(a.title)} · ${esc(get("Institution", a.institution_id).short_name)}`; }
    case "supervisory_decision": { const d = get("SupervisoryDecision", id); return `${esc(d.title)} ${badge(d.decision_type, "navy")}`; }
    case "threshold_rule": { const r = get("ThresholdRule", id); return `${esc(r.indicator_id)} v${r.version}: watch ${r.watch_value}, breach ${r.breach_value}`; }
    case "indicator_definition": { const d = get("IndicatorDefinition", id); return `${esc(d.name)} v${d.version}: ${esc(d.definition)}`; }
  }
  return "";
}

export function decideReview(t, verdict, comment) {
  update("ReviewTask", t.review_id, { status: verdict, completed_at: nowStr(), comment }, verdict === "approved" ? "approve" : "return", comment);
  const id = t.object_id;
  switch (t.object_type) {
    case "override": {
      const o = get("Override", id);
      update("Override", id, { approval_status: verdict, decided_at: nowStr(), approver_comment: comment }, verdict === "approved" ? "approve" : "reject", comment);
      if (verdict === "approved") {
        if (o.target_type === "ram_cell") update("RAMCell", o.target_id, { net_risk: o.proposed_rating }, "override", `Override ${o.override_id} approved`);
        if (o.target_type === "support_component") update("SupportAssessment", o.target_id, { rating: o.proposed_rating }, "override", `Override ${o.override_id} approved`);
        const ram = get("RiskAssessment", o.ram_id);
        const r = rollUp(ram.ram_id);
        update("RiskAssessment", ram.ram_id, { overall_net_risk: r.overall, institutional_support: r.support, composite_calculated: r.composite,
          composite_final: o.target_type === "composite" ? o.proposed_rating : r.composite });
      }
      break;
    }
    case "risk_assessment": update("RiskAssessment", id, verdict === "approved" ? { status: "approved", approved_at: nowStr() } : { status: "returned" }, verdict === "approved" ? "approve" : "return", comment); break;
    case "finding": update("Finding", id, { status: verdict === "approved" ? "final" : "draft" }, verdict === "approved" ? "approve" : "return", comment); break;
    case "supervisory_decision": update("SupervisoryDecision", id, verdict === "approved" ? { status: "approved", approved_by_user_id: DB.currentUser.user_id, approved_at: nowStr() } : { status: "draft" }, verdict === "approved" ? "approve" : "return", comment); break;
    case "threshold_rule": update("ThresholdRule", id, verdict === "approved" ? { status: "approved", approved_by_user_id: DB.currentUser.user_id } : { status: "draft" }, verdict === "approved" ? "approve" : "return", comment); break;
    case "indicator_definition": update("IndicatorDefinition", id, verdict === "approved" ? { status: "approved", approved_by_user_id: DB.currentUser.user_id } : { status: "draft" }, verdict === "approved" ? "approve" : "return", comment); break;
  }
}

function findingPanel(f) {
  const inst = get("Institution", f.institution_id);
  const ev = f.evidence_ids.map((e) => get("EvidenceItem", e)).filter(Boolean);
  const cells = rows("RAMCell", (c) => c.linked_finding_ids.includes(f.finding_id));
  const decs = rows("SupervisoryDecision", (d) => d.finding_ids.includes(f.finding_id));
  const caps = rows("CorrectiveAction", (c) => c.finding_id === f.finding_id);
  const tasks = rows("ReviewTask", (t) => t.object_id === f.finding_id);
  return `<div class="panel"><h2>${esc(f.title)} ${badge(f.severity)} ${badge(f.status)}</h2>
    ${dl([["Bank", link(`/w1/${inst.institution_id}`, esc(inst.name))], ["Finding", `${code(f.finding_id)} v${f.version} · ${esc(label(f.risk_type))}${f.sig_activity_id ? " · " + esc(get("SignificantActivity", f.sig_activity_id)?.name || "") : ""}`],
      ["Activity", f.activity_id ? `${code(f.activity_id)} ${esc(get("SupervisoryActivity", f.activity_id)?.title || "")}` : "offsite"],
      ["Description", esc(f.description)], ["Identified", `${fmtDate(f.identified_at)} by ${esc(userName(f.identified_by_user_id))}`]])}
    <h3>Evidence (${ev.length})</h3>
    ${ev.length ? ev.map((e) => `<div class="small">${code(e.evidence_id)} ${esc(e.title)} ${badge(e.evidence_type, "gray")} · ${fmtDate(e.received_at)}</div>`).join("") : '<p class="muted small">None linked.</p>'}
    <h3>Where it flows</h3>
    <div class="small">${cells.length ? cells.map((c) => `RAM cell ${link(`/w2/${inst.institution_id}?cell=${c.cell_id}`, esc(c.cell_id), "mono")} ${badge(c.net_risk)}`).join("<br>") : '<span class="muted">no RAM cell yet</span>'}</div>
    <div class="small">${decs.length ? decs.map((d) => `Decision ${link(`/w6/${inst.institution_id}`, esc(d.sup_decision_id), "mono")} ${esc(d.title)} ${badge(d.status)}`).join("<br>") : '<span class="muted">no supervisory decision yet</span>'}</div>
    <div class="small">${caps.map((c) => `CAP ${code(c.cap_item_id)} ${badge(c.status)} · due ${fmtDate(c.target_date)}`).join("<br>")}</div>
    ${tasks.length ? `<h3>Review history</h3>${tasks.map((t) => `<div class="small">${badge(t.status)} ${esc(label(t.step))} · ${esc(userName(t.reviewer_user_id))}${t.comment ? ` · “${esc(t.comment)}”` : ""}</div>`).join("")}` : ""}
  </div>`;
}
