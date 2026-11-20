import { DB, rows, get, fmtDate, fmtDT, label, userName, ageDays, daysLeft, latest, tierApplies, AS_OF } from "../data.js";
import { esc, badge, table, link, kpi, pct, code, sourceStrip } from "../ui.js";

// M1 Management view. Reads aggregates across signals, decisions, CAPs, RAMs, overrides, submissions and the audit log. Writes nothing.
export function view(params, query) {
  const dept = query.dept || "";
  const banks = rows("Institution", (b) => !dept || b.department_id === dept);
  const ids = new Set(banks.map((b) => b.institution_id));
  const inSet = (r) => ids.has(r.institution_id);
  const sigs = rows("Signal", inSet);
  const open = sigs.filter((s) => s.status === "new" || s.status === "in_review");
  const late = open.filter((s) => s.decide_by && daysLeft(s.decide_by) < 0);
  const caps = rows("CorrectiveAction", inSet);
  const rams = rows("RiskAssessment", inSet);
  const pendingReviews = rows("ReviewTask", (t) => t.status === "pending");
  const subs = rows("Submission", (s) => inSet(s) && s.reference_period >= "2026-09-01");
  const lateSubs = subs.filter((s) => s.submitted_at > s.due_at);
  const audit = rows("AuditEvent").slice(-40).reverse();
  const depts = rows("Department", (d) => d.sub_sector);

  const byStatus = (arr, key, vals) => vals.map((v) => `<span class="badge b-outline">${esc(label(v))} <b>${arr.filter((x) => x[key] === v).length}</b></span>`).join(" ");
  const core = rows("IndicatorDefinition", (d) => d.is_core && d.status === "approved");

  const html = `
    <div class="toolbar">
      <label>Department <select name="dept"><option value="">All FSDs</option>${depts.map((d) => `<option value="${d.department_id}" ${d.department_id === dept ? "selected" : ""}>${esc(d.code)} · Sub Sector ${esc(d.sub_sector)}${d.is_srep_live ? " · on SReP" : ""}</option>`).join("")}</select></label>
      <span class="muted small">${banks.length} banks</span>
    </div>
    <h1><code>M1</code>Management view</h1>
    <p class="sub">Sector-wide risk, early warning signals, examination pipeline, corrective-action discipline and operational KPIs, read across every group of the data model. <span class="src">RM para 67; CS 58-66 (director persona)</span></p>

    ${sourceStrip("M1")}
    <div class="kpis">
      ${kpi(open.length, "Open signals", `${sigs.filter((s) => s.status === "new").length} new · ${sigs.filter((s) => s.status === "in_review").length} in review`, open.length ? "watch" : "")}
      ${kpi(late.length, "Past decide-by date", "recorded decision overdue", late.length ? "breach" : "")}
      ${kpi(pct(sigs.filter((s) => s.status === "decided" || s.status === "escalated").length, sigs.length), "Signals with a recorded decision", `${sigs.filter((s) => s.status === "escalated").length} escalated to RMOD`)}
      ${kpi(caps.filter((c) => c.status === "overdue").length, "CAP items overdue", pct(caps.filter((c) => c.status === "overdue").length, caps.length) + " of " + caps.length, caps.some((c) => c.status === "overdue") ? "breach" : "")}
      ${kpi(caps.filter((c) => c.status === "claimed_closed").length, "Closures awaiting validation", "", "watch")}
      ${kpi(pendingReviews.length, "Review tasks pending", pendingReviews.filter((t) => t.due_at && t.due_at < AS_OF).length + " past due")}
      ${kpi(lateSubs.length, "Late prudential reports", `since Sep 2026 · ${pct(lateSubs.length, subs.length)} of ${subs.length}`, lateSubs.length ? "watch" : "")}
      ${kpi(rows("IndicatorValue", (v) => inSet(v) && v.threshold_status === "breach" && v.reference_period >= "2026-09-01").length, "Breaches in latest quarter", "indicator values at breach")}
    </div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Sector heatmap · core indicators, latest status</h2>
        <table><thead><tr><th>Bank</th><th>Tier</th>${core.map((d) => `<th class="num">${esc(d.code.replace("_", " "))}</th>`).join("")}<th class="num">Open</th><th>Composite</th><th>Impact</th></tr></thead>
        <tbody>${banks.map((b) => {
          const ram = rows("RiskAssessment", (r) => r.institution_id === b.institution_id)[0];
          const imp = rows("ImpactRating", (r) => r.institution_id === b.institution_id).sort((x, y) => y.effective_from.localeCompare(x.effective_from))[0];
          return `<tr><td>${link(`/w1/${b.institution_id}`, esc(b.short_name), "mono")} <span class="muted small">${esc(get("Department", b.department_id).code)}</span></td><td>${badge(b.proportionality_tier)}</td>${core.map((d) => {
            if (!tierApplies(d, b)) return `<td class="num muted">·</td>`;
            const v = latest(b.institution_id, d.code);
            return `<td class="num">${v ? badge(v.threshold_status) : "—"}</td>`;
          }).join("")}<td class="num">${open.filter((s) => s.institution_id === b.institution_id).length || '<span class="muted">0</span>'}</td><td>${badge(ram?.composite_final)}</td><td>${badge(imp?.rating)}</td></tr>`;
        }).join("")}</tbody></table></div>
    </div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Signals</h2>
        <h3>By status</h3><div class="pill-row">${byStatus(sigs, "status", ["new", "in_review", "decided", "escalated"])}</div>
        <h3>By source</h3><div class="pill-row">${byStatus(sigs, "source", ["threshold", "idea", "sfi_pulse", "compliance_monitoring", "supervisor_manual"])}</div>
        <h3>Open signals by age</h3><div class="pill-row">${[["≤ 7 d", (a) => a <= 7], ["8-30 d", (a) => a > 7 && a <= 30], ["> 30 d", (a) => a > 30]].map(([l, f]) => `<span class="badge b-outline">${l} <b>${open.filter((s) => f(ageDays(s.detected_at))).length}</b></span>`).join(" ")}</div>
        <h3>Decisions recorded</h3><div class="pill-row">${byStatus(rows("SignalDecision", (d) => ids.has(get("Signal", d.signal_id).institution_id)), "decision_type", ["dismiss", "log_event", "enhanced_monitoring", "request_to_bank", "deep_dive", "propose_examination", "escalate_to_rmod"])}</div></div>
      <div class="panel"><h2>Risk assessments and overrides</h2>
        <h3>RAM status (2026 cycle)</h3><div class="pill-row">${byStatus(rams, "status", ["draft", "in_review", "returned", "approved", "final"])}</div>
        <h3>Composite ratings</h3><div class="pill-row">${byStatus(rams, "composite_final", ["strong", "adequate", "needs_improvement", "weak", "critical"])}</div>
        <h3>Overrides</h3><div class="pill-row">${byStatus(rows("Override", (o) => ids.has(get("RiskAssessment", o.ram_id).institution_id)), "approval_status", ["pending", "approved", "rejected"])}</div>
        <h3>Pending review tasks by reviewer</h3>${table([{ h: "Reviewer", f: ([u]) => esc(userName(u)) }, { h: "Pending", f: ([, n]) => n, num: true }],
          Object.entries(pendingReviews.reduce((m, t) => ((m[t.reviewer_user_id] = (m[t.reviewer_user_id] || 0) + 1), m), {})))}</div>
    </div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Examination pipeline</h2>${table([
        { h: "Bank", f: (a) => link(`/w1/${a.institution_id}`, esc(get("Institution", a.institution_id).short_name), "mono") },
        { h: "Activity", f: (a) => esc(a.title) }, { h: "Quarter", f: (a) => esc(a.planned_quarter) }, { h: "Status", f: (a) => badge(a.status) }, { h: "Lead", f: (a) => esc(userName(a.lead_user_id)) },
      ], rows("SupervisoryActivity", (a) => inSet(a) && ["planned", "in_progress", "in_review"].includes(a.status) && a.activity_type !== "offsite_review").sort((x, y) => x.planned_quarter.localeCompare(y.planned_quarter)))}</div>
      <div class="panel"><h2>Late prudential reports (since Sep 2026)</h2>${table([
        { h: "Bank", f: (s) => link(`/w7/${s.institution_id}/compliance`, esc(get("Institution", s.institution_id).short_name), "mono") },
        { h: "Report", f: (s) => `${esc(s.report_type)} ${fmtDate(s.reference_period)}` }, { h: "Due", f: (s) => fmtDate(s.due_at) }, { h: "Submitted", f: (s) => fmtDate(s.submitted_at) },
        { h: "Days late", f: (s) => Math.round((new Date(s.submitted_at) - new Date(s.due_at)) / 86400000 + 0.5), num: true }, { h: "Status", f: (s) => badge(s.status) },
      ], lateSubs.sort((a, b) => b.submitted_at.localeCompare(a.submitted_at)), { empty: "No late reports." })}</div>
    </div>

    <div class="panel" style="margin-top:16px"><h2>Audit trail · latest ${audit.length} of ${rows("AuditEvent").length} events</h2>
      ${table([
        { h: "When", f: (a) => fmtDT(a.occurred_at), cls: "nowrap mono" },
        { h: "Actor", f: (a) => `${badge(a.actor_type)} ${a.actor_user_id ? esc(userName(a.actor_user_id)) : ""}` },
        { h: "Action", f: (a) => esc(label(a.action)) },
        { h: "Object", f: (a) => `${esc(a.object_type)} ${code(a.object_id)}${a.object_version ? ` v${a.object_version}` : ""}` },
        { h: "Change", f: (a) => `<span class="mono small">${a.before ? esc(JSON.stringify(a.before)) + " → " : ""}${a.after ? esc(JSON.stringify(a.after)) : ""}</span>${a.reason ? `<div class="muted small">${esc(a.reason)}</div>` : ""}` },
      ], audit)}
      <p class="note">Every write by a user, the system or AI across W1-W8 and C1 lands here (RM para 44, 59). Actions taken in this session appear at the top with today's date.</p></div>`;

  const after = (root) => { root.querySelector("select[name=dept]").onchange = (e) => { location.hash = `/m1${e.target.value ? "?dept=" + e.target.value : ""}`; }; };
  return { html, after };
}
