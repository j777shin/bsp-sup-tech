import { DB, rows, get, latest, fmtValue, fmtDate, fmtDT, label, userName, insert, audit, newId, nowStr, update, notify, INH, QRM, COMPOSITE, netRisk, rollUp, indCode } from "../data.js";
import { esc, badge, table, select, link, code, dl, toast, sourceStrip } from "../ui.js";

// W2 RAM working paper. Reads SignificantActivity, IndicatorValue, ImpactRating, Finding.
// Writes RiskAssessment, RAMCell, SupportAssessment, Override, ReviewTask.
const RISK_TYPES = ["credit", "market", "operational", "conduct", "money_laundering"];
const SUPPORT = ["earnings", "capital", "liquidity", "governance"];

export function view(params, query) {
  const banks = rows("Institution");
  const inst = get("Institution", params[0]) || get("Institution", "INS-0007");
  const iid = inst.institution_id;
  const ram = rows("RiskAssessment", (r) => r.institution_id === iid)[0];
  const acts = rows("SignificantActivity", (a) => a.institution_id === iid).sort((a, b) => b.materiality - a.materiality);
  const cells = rows("RAMCell", (c) => c.ram_id === ram.ram_id);
  const cellAt = (sa, rt) => cells.find((c) => c.sig_activity_id === sa && c.risk_type === rt);
  const sup = rows("SupportAssessment", (s) => s.ram_id === ram.ram_id);
  const overrides = rows("Override", (o) => o.ram_id === ram.ram_id);
  const impact = ram.impact_rating_id ? get("ImpactRating", ram.impact_rating_id) : null;
  const roll = rollUp(ram.ram_id);
  const sel = query.cell ? get("RAMCell", query.cell) : null;
  const editable = ram.status === "draft" || ram.status === "returned";
  const tooBig = acts.length > 12;

  const grid = `<table class="ram"><thead><tr><th>Significant activity<br><span class="muted small" style="font-weight:400">materiality 1-4</span></th>${RISK_TYPES.map((r) => `<th style="text-align:center">${esc(label(r))}</th>`).join("")}<th style="text-align:center">Activity net</th></tr></thead>
    <tbody>${acts.map((a) => {
      const nets = RISK_TYPES.map((rt) => cellAt(a.sig_activity_id, rt)).filter((c) => c && c.net_risk).map((c) => INH.indexOf(c.net_risk));
      return `<tr><td class="act">${esc(a.name)}<small>Imp. ${a.materiality}${a.description ? " · " + esc(a.description) : ""}</small></td>${RISK_TYPES.map((rt) => {
        const c = cellAt(a.sig_activity_id, rt);
        if (!c) return `<td class="cell na">—</td>`;
        if (!c.is_in_scope_this_cycle) return `<td class="cell na" title="${esc(c.rationale)}"><span class="d">out of scope</span></td>`;
        if (!c.net_risk) return `<td class="cell ${sel && sel.cell_id === c.cell_id ? "sel" : ""}" data-cell="${c.cell_id}"><span class="d">not assessed</span></td>`;
        return `<td class="cell ${c.net_risk} ${sel && sel.cell_id === c.cell_id ? "sel" : ""}" data-cell="${c.cell_id}" title="${esc(c.rationale)}"><div class="n">${esc(label(c.net_risk))}</div><div class="d">${esc(label(c.inherent_risk))} / ${esc(label(c.risk_management))}${c.linked_finding_ids.length ? ` · ${c.linked_finding_ids.length} fnd` : ""}</div></td>`;
      }).join("")}<td class="cell na ${nets.length ? INH[Math.max(...nets)] : ""}" style="cursor:default"><div class="n">${nets.length ? esc(label(INH[Math.max(...nets)])) : "—"}</div></td></tr>`;
    }).join("")}</tbody></table>`;

  const html = `
    <div class="toolbar">
      <label>Bank ${select("bank", banks.map((b) => [b.institution_id, `${b.name} (${b.institution_id})`]), iid)}</label>
      ${link(`/w1/${iid}`, "← W1 bank view")}
    </div>
    <h1><code>W2</code>RAM working paper · ${esc(inst.name)} · ${esc(ram.cycle)} cycle</h1>
    <p class="sub">${code(ram.ram_id)} v${ram.version} ${badge(ram.status)} · ${esc(label(ram.assessment_type))} · prepared by ${esc(userName(ram.prepared_by_user_id))}${ram.submitted_for_review_at ? ` · sent for review ${fmtDT(ram.submitted_for_review_at)}` : ""}${ram.approved_at ? ` · approved ${fmtDT(ram.approved_at)}` : ""} <span class="src">DD 7, 115; CS 30</span></p>

    ${sourceStrip("W2", { systems: [...new Set(cells.flatMap((c) => c.linked_value_ids).map((v) => get("IndicatorValue", v)?.source_system).filter(Boolean))] })}
    <div class="kpis">
      <div class="kpi"><div class="v">${badge(roll.overall)}</div><div class="l">Overall net risk</div><div class="m">materiality-weighted roll-up</div></div>
      <div class="kpi"><div class="v">${badge(roll.support)}</div><div class="l">Institutional support</div><div class="m">mean of four components</div></div>
      <div class="kpi"><div class="v">${badge(roll.composite)}</div><div class="l">Composite (calculated)</div><div class="m">net risk × support matrix</div></div>
      <div class="kpi"><div class="v">${badge(ram.composite_final)}</div><div class="l">Composite (final)</div><div class="m">after approved overrides</div></div>
      <div class="kpi"><div class="v">${badge(impact?.rating)}</div><div class="l">Impact (DSA)</div><div class="m">${impact ? "published " + fmtDate(impact.published_at) : "—"}</div></div>
      <div class="kpi"><div class="v">${cells.filter((c) => c.net_risk).length}<span class="muted" style="font-size:14px"> / ${cells.length}</span></div><div class="l">Cells assessed</div><div class="m">${acts.length} activities × 5 risk types</div></div>
    </div>

    <h2>Risk assessment matrix <span class="muted small" style="font-weight:400">click a cell to see or edit its ratings and rationale</span></h2>
    <div class="row">
      <div style="flex:3 1 600px;${tooBig ? "max-height:560px;overflow:auto" : ""}" class="panel">${grid}
        ${tooBig ? `<p class="note">Seeded at pilot size: ${acts.length} significant activities, ${cells.length} cells (CS 30). Kirby's aim is to cut the 100+ assessments; the per-cell “in scope this cycle” flag is the lever (TR26).</p>` : ""}</div>
      <div style="flex:2 1 340px">${sel ? cellPanel(sel, ram, editable) : `<div class="panel"><h2>Institutional support</h2>${table([
        { h: "Component", f: (s) => esc(label(s.component)) }, { h: "Rating", f: (s) => badge(s.rating) },
        { h: "Rationale", f: (s) => `${esc(s.rationale)}${s.linked_value_ids.length ? `<div class="mono muted small">${s.linked_value_ids.map(esc).join(", ")}</div>` : ""}` },
      ], sup)}</div>`}</div>
    </div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Overrides (supervisory overlay)</h2>
        ${table([
          { h: "Target", f: (o) => `${badge(o.target_type, "gray")} <span class="mono">${esc(o.target_id)}</span>` },
          { h: "Baseline → proposed", f: (o) => `${badge(o.baseline_rating)} → ${badge(o.proposed_rating)}<div class="muted small">${esc(o.baseline_source)}</div>` },
          { h: "Reason", f: (o) => `${esc(o.reason)}${o.evidence_refs.length ? `<div class="mono muted small">evidence: ${o.evidence_refs.map(esc).join(", ")}</div>` : ""}` },
          { h: "Approver", f: (o) => `${esc(userName(o.approver_user_id))}<br>${badge(o.approval_status)}${o.approver_comment ? `<div class="muted small">${esc(o.approver_comment)}</div>` : ""}` },
        ], overrides, { empty: "No overrides on this RAM. Select a cell to propose one." })}</div>
      <div class="panel"><h2>Workflow</h2>
        ${dl([["Status", badge(ram.status)], ["Version", ram.version], ["Reviewer", esc(userName(get("User", ram.prepared_by_user_id).supervisor_user_id))],
          ["Review tasks", rows("ReviewTask", (t) => t.object_id === ram.ram_id).map((t) => `${badge(t.status)} ${esc(label(t.step))} · ${esc(userName(t.reviewer_user_id))} · v${t.object_version}`).join("<br>") || "—"]])}
        <div class="actions" style="display:flex;gap:8px;margin-top:10px">
          ${editable ? `<button id="save">Save draft</button><button class="primary" id="send">Send for review</button>` : ""}
          ${ram.status === "in_review" && DB.currentUser.can_approve_overrides ? `<button id="ret">Return to preparer</button><button class="primary" id="appr">Approve RAM</button>` : ""}
        </div>
        <p class="note">Net risk, roll-up and composite matrices are placeholders; exact SAFr scales and the approval matrix are gaps to confirm (CS 32 Q9). A rating cannot be saved without a rationale (DD 115).</p></div>
    </div>`;

  const after = (root) => {
    root.querySelector('select[name=bank]').onchange = (e) => { location.hash = `/w2/${e.target.value}`; };
    root.querySelectorAll("td[data-cell]").forEach((td) => { td.onclick = () => { location.hash = `/w2/${iid}?cell=${td.dataset.cell}`; }; });
    const cf = root.querySelector("#cell-form");
    if (cf) cf.onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(cf);
      const rationale = (f.get("rationale") || "").trim();
      if (!rationale) { root.querySelector("#cell-err").textContent = "A rating cannot be saved without a rationale."; return; }
      const inh = f.get("inherent_risk"), qrm = f.get("risk_management");
      update("RAMCell", sel.cell_id, { inherent_risk: inh, risk_management: qrm, net_risk: netRisk(inh, qrm), rationale, is_in_scope_this_cycle: f.get("in_scope") === "on",
        updated_by_user_id: DB.currentUser.user_id, updated_at: nowStr() });
      recompute(ram);
      toast("Cell saved; overall net risk and composite recalculated");
    };
    const of = root.querySelector("#ovr-form");
    if (of) of.onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(of);
      const reason = (f.get("reason") || "").trim();
      if (!reason) { root.querySelector("#ovr-err").textContent = "Give the reason for the overlay."; return; }
      const approver = get("User", DB.currentUser.user_id).supervisor_user_id || "USR-TVILLANUEVA";
      const oid = newId("OVR");
      const ev = (f.get("evidence") || "").split(/[;,\s]+/).filter(Boolean);
      insert("Override", { override_id: oid, ram_id: ram.ram_id, target_type: "ram_cell", target_id: sel.cell_id, baseline_rating: sel.net_risk,
        baseline_source: `Calculated from cell ratings, ${fmtDate(sel.updated_at)}`, proposed_rating: f.get("proposed_rating"), reason, evidence_refs: ev,
        proposed_by_user_id: DB.currentUser.user_id, proposed_at: nowStr(), approver_user_id: approver, approval_status: "pending", decided_at: null, approver_comment: null });
      audit("override", "Override", oid, { before: { rating: sel.net_risk }, after: { rating: f.get("proposed_rating") }, reason, version: 1 });
      const rid = newId("REV");
      insert("ReviewTask", { review_id: rid, object_type: "override", object_id: oid, object_version: ram.version, step: "division_chief", reviewer_user_id: approver,
        status: "pending", assigned_at: nowStr(), due_at: "2026-12-17T17:00", completed_at: null, comment: null });
      audit("submit_for_review", "Override", oid, { after: { review_task: rid, reviewer: approver } });
      toast(`Override proposed; review task sent to ${userName(approver)}`);
      notify();
    };
    const btn = (id, fn) => { const b = root.querySelector(id); if (b) b.onclick = fn; };
    btn("#save", () => { update("RiskAssessment", ram.ram_id, { version: ram.version + 1 }, "update"); toast(`Draft saved as v${ram.version}`); });
    btn("#send", () => {
      const reviewer = get("User", ram.prepared_by_user_id).supervisor_user_id;
      update("RiskAssessment", ram.ram_id, { status: "in_review", submitted_for_review_at: nowStr() }, "submit_for_review");
      const rid = newId("REV");
      insert("ReviewTask", { review_id: rid, object_type: "risk_assessment", object_id: ram.ram_id, object_version: ram.version, step: "division_chief", reviewer_user_id: reviewer,
        status: "pending", assigned_at: nowStr(), due_at: "2026-12-17T17:00", completed_at: null, comment: null });
      audit("create", "ReviewTask", rid, { after: { object_id: ram.ram_id, reviewer } });
      toast(`Sent for review to ${userName(reviewer)}`); notify();
    });
    btn("#appr", () => { closeReview(ram, "approved"); update("RiskAssessment", ram.ram_id, { status: "approved", approved_at: nowStr() }, "approve"); toast("RAM approved"); });
    btn("#ret", () => { closeReview(ram, "rejected", "Returned for revision"); update("RiskAssessment", ram.ram_id, { status: "returned" }, "return", "Returned for revision"); toast("RAM returned"); });
  };
  return { html, after };
}

function closeReview(ram, status, comment = null) {
  for (const t of rows("ReviewTask", (t) => t.object_id === ram.ram_id && t.status === "pending")) {
    update("ReviewTask", t.review_id, { status, completed_at: nowStr(), comment }, status === "approved" ? "approve" : "return");
  }
}

function recompute(ram) {
  const r = rollUp(ram.ram_id);
  const approvedComposite = rows("Override", (o) => o.ram_id === ram.ram_id && o.target_type === "composite" && o.approval_status === "approved")[0];
  update("RiskAssessment", ram.ram_id, { overall_net_risk: r.overall, institutional_support: r.support, composite_calculated: r.composite, composite_final: approvedComposite ? approvedComposite.proposed_rating : r.composite });
}

function cellPanel(c, ram, editable) {
  const sa = get("SignificantActivity", c.sig_activity_id);
  const vals = c.linked_value_ids.map((v) => get("IndicatorValue", v)).filter(Boolean);
  const fnds = c.linked_finding_ids.map((f) => get("Finding", f)).filter(Boolean);
  const pending = rows("Override", (o) => o.target_id === c.cell_id && o.approval_status === "pending")[0];
  return `<div class="panel"><h2>${esc(sa.name)} × ${esc(label(c.risk_type))}</h2>
    <p class="muted small mono">${esc(c.cell_id)} · updated ${fmtDT(c.updated_at)} by ${esc(userName(c.updated_by_user_id))}</p>
    <form class="form" id="cell-form">
      <div class="row tight">
        <label>Inherent risk ${select("inherent_risk", INH, c.inherent_risk || "moderate")}</label>
        <label>Quality of risk management ${select("risk_management", QRM, c.risk_management || "acceptable")}</label>
      </div>
      <div>Net risk (calculated): ${c.net_risk ? badge(c.net_risk) : '<span class="muted">—</span>'} <span class="muted small">from the inherent × QRM matrix</span></div>
      <label>Rationale (required) <textarea name="rationale" ${editable ? "" : "readonly"}>${esc(c.rationale)}</textarea></label>
      <label style="display:flex;gap:6px;align-items:center"><input type="checkbox" name="in_scope" ${c.is_in_scope_this_cycle ? "checked" : ""} ${editable ? "" : "disabled"}> In scope this cycle</label>
      ${editable ? `<div class="actions"><span class="err" id="cell-err"></span><button class="primary">Save cell</button></div>` : `<p class="note">RAM is ${esc(label(ram.status))}; cells are read-only until it is returned to draft.</p>`}
    </form>
    <h3>Indicators shown in the cell (source and date)</h3>
    ${vals.length ? table([
      { h: "Indicator", f: (v) => esc(get("IndicatorDefinition", v.indicator_id).name) },
      { h: "Value", f: (v) => `<b>${fmtValue(v.value, get("IndicatorDefinition", v.indicator_id).unit)}</b> ${badge(v.threshold_status)}` },
      { h: "Source", f: (v) => `${esc(v.source_system)}, ${fmtDate(v.reference_period)}`, cls: "nowrap" }], vals) : '<p class="muted small">No indicator linked.</p>'}
    <h3>Findings linked (from examinations)</h3>
    ${fnds.length ? fnds.map((f) => `<div class="small">${code(f.finding_id)} ${esc(f.title)} ${badge(f.severity)} ${badge(f.status)}</div>`).join("") : '<p class="muted small">No finding linked.</p>'}
    <h3>Propose an override</h3>
    ${pending ? `<p class="note">Override ${esc(pending.override_id)} to ${esc(label(pending.proposed_rating))} is pending with ${esc(userName(pending.approver_user_id))}.</p>` :
    c.net_risk ? `<form class="form" id="ovr-form">
      <label>Proposed net risk ${select("proposed_rating", INH.filter((r) => r !== c.net_risk), INH[INH.indexOf(c.net_risk) === 3 ? 2 : INH.indexOf(c.net_risk) + 1])}</label>
      <label>Reason <textarea name="reason" placeholder="What the ratios do not capture"></textarea></label>
      <label>Evidence refs (signal, finding or news ids, separated by ;) <input type="text" name="evidence" value="${esc(rows("Signal", (s) => s.institution_id === sa.institution_id && s.status !== "decided").slice(0, 1).map((s) => s.signal_id).join(";"))}"></label>
      <div class="actions"><span class="err" id="ovr-err"></span><button class="primary">Send to approver</button></div>
    </form>` : '<p class="muted small">Assess the cell first.</p>'}
  </div>`;
}
