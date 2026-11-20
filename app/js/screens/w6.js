import { rows, get, fmtDate, fmtDT, label, userName, daysLeft } from "../data.js";
import { esc, badge, table, select, link, code, kpi, pct, sourceStrip } from "../ui.js";

// W6 Decisions and corrective actions. Static in this sprint: the decision
// register and the CAP tracker as the generator produced them.
export function view(params) {
  const bank = params[0] || "";
  const inst = bank ? get("Institution", bank) : null;
  const decs = rows("SupervisoryDecision", (d) => !bank || d.institution_id === bank).sort((a, b) => (b.issued_at || b.approved_at || "9").localeCompare(a.issued_at || a.approved_at || "9"));
  const caps = rows("CorrectiveAction", (c) => !bank || c.institution_id === bank).sort((a, b) => rank(a) - rank(b) || a.target_date.localeCompare(b.target_date));
  const overdue = caps.filter((c) => c.status === "overdue").length;

  const html = `
    <div class="toolbar">
      <label>Bank ${select("bank", rows("Institution").map((b) => [b.institution_id, `${b.name} (${b.institution_id})`]), bank, { blank: "All banks" })}</label>
      ${inst ? link(`/w1/${bank}`, "← W1 bank view") : ""}
    </div>
    <h1><code>W6</code>Decisions and corrective actions${inst ? ` · ${esc(inst.name)}` : ""}</h1>
    <p class="sub">One decision register with rationale and approver, and one CAP tracker from the bank's commitment to validated closure, instead of letters in Word and follow-up in email. <span class="src">WB 5.1, 5.3; RM para 24, 39, 55</span></p>
    ${sourceStrip("W6")}
    <p class="ro-note">Static in this sprint. Decision types, PCA ownership and closure evidence rules are gaps to confirm with BSP (RM rec 39; CS 32 Q10).</p>
    <div class="kpis">
      ${kpi(decs.filter((d) => d.status === "outstanding").length, "Outstanding directives")}
      ${kpi(decs.filter((d) => ["draft", "in_approval"].includes(d.status)).length, "Decisions awaiting approval")}
      ${kpi(caps.filter((c) => c.status !== "validated_closed").length, "Open CAP items")}
      ${kpi(overdue, "Overdue", pct(overdue, caps.length) + " of CAP items", overdue ? "breach" : "")}
      ${kpi(caps.filter((c) => c.status === "claimed_closed").length, "Claimed closed, awaiting validation", "", "watch")}
      ${kpi(caps.filter((c) => c.status === "validated_closed").length, "Validated closed")}
    </div>

    <h2>Supervisory decision register <span class="muted small" style="font-weight:400">today: letters, Word, email</span></h2>
    <div class="panel">${table([
      { h: "Bank", f: (d) => link(`/w1/${d.institution_id}`, esc(get("Institution", d.institution_id).short_name), "mono") },
      { h: "Decision", f: (d) => `${esc(d.title)}<div class="muted small">${esc(d.rationale)}</div><div class="mono muted small">${esc(d.sup_decision_id)}${d.finding_ids.length ? " · findings " + d.finding_ids.map((f) => link(`/w5?f=${f}`, esc(f))).join(", ") : ""}</div>` },
      { h: "Type", f: (d) => badge(d.decision_type, "navy") },
      { h: "Proposed by", f: (d) => esc(userName(d.proposed_by_user_id)) },
      { h: "Approved", f: (d) => d.approved_by_user_id ? `${esc(userName(d.approved_by_user_id))}<div class="muted small">${fmtDT(d.approved_at)}</div>` : '<span class="muted">—</span>' },
      { h: "Issued", f: (d) => d.issued_at ? `${fmtDate(d.issued_at)}<div class="muted small">${esc(label(d.issue_channel))}</div>` : "—", cls: "nowrap" },
      { h: "Status", f: (d) => badge(d.status) },
    ], decs)}</div>

    <h2>CAP tracker <span class="muted small" style="font-weight:400">today: Excel and email follow-up</span></h2>
    <div class="panel">${table([
      { h: "Bank", f: (c) => link(`/w1/${c.institution_id}`, esc(get("Institution", c.institution_id).short_name), "mono") },
      { h: "Committed action", f: (c) => `${esc(c.action)}<div class="mono muted small">${esc(c.cap_item_id)} · ${c.sup_decision_id ? esc(c.sup_decision_id) : ""} · ${c.finding_id ? link(`/w5?f=${c.finding_id}`, esc(c.finding_id)) : ""}</div>` },
      { h: "Target", f: (c) => `${fmtDate(c.target_date)}${daysLeft(c.target_date) < 0 && !["validated_closed", "claimed_closed"].includes(c.status) ? ` <span class="badge b-red">${-daysLeft(c.target_date)} d over</span>` : ""}`, cls: "nowrap" },
      { h: "Status", f: (c) => badge(c.status) },
      { h: "Last update", f: (c) => fmtDate(c.last_update_at), cls: "nowrap" },
      { h: "Closure evidence", f: (c) => c.closure_evidence_ids.map((e) => code(e)).join(", ") || '<span class="muted">—</span>' },
      { h: "Validated", f: (c) => c.validated_by_user_id ? `${esc(userName(c.validated_by_user_id))}<div class="muted small">${fmtDate(c.validated_at)}</div>` : "—" },
    ], caps)}</div>`;

  const after = (root) => { root.querySelector('select[name=bank]').onchange = (e) => { location.hash = `/w6${e.target.value ? "/" + e.target.value : ""}`; }; };
  return { html, after };
}

const rank = (c) => ({ overdue: 0, claimed_closed: 1, closure_rejected: 2, in_progress: 3, open: 4, validated_closed: 5 }[c.status] ?? 6);
