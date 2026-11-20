import { rows, get, fmtDate, fmtDT, label, userName, daysLeft } from "../data.js";
import { esc, badge, table, select, link, code, sourceStrip } from "../ui.js";
import { evidenceLocation, site } from "../m365.js";

// W4 Requests and evidence. Static in this sprint: shows the internal RFI
// lifecycle and the evidence index linked to activities and findings.
export function view(params, query) {
  const banks = rows("Institution");
  const inst = get("Institution", params[0]) || get("Institution", "INS-0007");
  const iid = inst.institution_id;
  const acts = rows("SupervisoryActivity", (a) => a.institution_id === iid).sort((a, b) => (b.start_date || b.planned_quarter).localeCompare(a.start_date || a.planned_quarter));
  const rfis = rows("InformationRequest", (r) => r.institution_id === iid).sort((a, b) => b.due_at.localeCompare(a.due_at));
  const evidence = rows("EvidenceItem", (e) => e.institution_id === iid).sort((a, b) => b.received_at.localeCompare(a.received_at));
  const findingsFor = (eid) => rows("Finding", (f) => f.evidence_ids.includes(eid));

  const html = `
    <div class="toolbar">
      <label>Bank ${select("bank", banks.map((b) => [b.institution_id, `${b.name} (${b.institution_id})`]), iid)}</label>
      ${link(`/w1/${iid}`, "← Bank view")}
    </div>
    <h1>Requests and evidence: ${esc(inst.name)}</h1>
    <p class="sub">The request lifecycle tracked inside the platform while the exchange with the bank stays on existing channels; evidence indexed once and linked to the finding it supports. <span class="src">WB 3.7, 4.2, 4.3; RM para 53</span></p>
    ${sourceStrip("W4")}
    <p class="ro-note">Static in this sprint: the record is shown as the generator produced it. The live screens (bank view, risk areas, signals, RAM, AI summary) are where the demo writes.</p>

    <h2>Supervisory activities <span class="muted small" style="font-weight:400">today: ROAM</span></h2>
    <div class="panel">${table([
      { h: "Activity", f: (a) => `${esc(a.title)}<div class="mono muted small">${esc(a.activity_id)}${a.origin_decision_id ? ` · from signal decision ${esc(a.origin_decision_id)}` : ""}</div>` },
      { h: "Type", f: (a) => esc(label(a.activity_type)) },
      { h: "Quarter", f: (a) => esc(a.planned_quarter) },
      { h: "Dates", f: (a) => a.start_date ? `${fmtDate(a.start_date)} – ${fmtDate(a.end_date)}` : "—", cls: "nowrap" },
      { h: "Status", f: (a) => badge(a.status) },
      { h: "Lead / team", f: (a) => `${esc(userName(a.lead_user_id))}<div class="muted small">${a.team_user_ids.map(userName).map(esc).join(", ")}</div>` },
      { h: "RFIs", f: (a) => rows("InformationRequest", (r) => r.activity_id === a.activity_id).length, num: true },
      { h: "Findings", f: (a) => rows("Finding", (f) => f.activity_id === a.activity_id).length, num: true },
    ], acts)}</div>

    <div class="row" style="margin-top:16px">
      <div class="panel" style="flex:3 1 520px"><h2>Information requests <span class="muted small" style="font-weight:400">today: email and Excel trackers</span></h2>
        ${table([
          { h: "Item", f: (r) => `${esc(r.item)}<div class="mono muted small">${esc(r.rfi_id)}${r.activity_id ? ` · ${esc(r.activity_id)}` : " · offsite"}</div>` },
          { h: "Channel", f: (r) => esc(label(r.channel)) },
          { h: "Sent", f: (r) => fmtDT(r.sent_at), cls: "nowrap" },
          { h: "Due", f: (r) => `${fmtDate(r.due_at)}${["sent", "partially_received", "overdue"].includes(r.status) && daysLeft(r.due_at) < 0 ? ' <span class="badge b-red">late</span>' : ""}`, cls: "nowrap" },
          { h: "Received", f: (r) => fmtDT(r.received_at), cls: "nowrap" },
          { h: "Status", f: (r) => badge(r.status) },
          { h: "Evidence", f: (r) => rows("EvidenceItem", (e) => e.rfi_id === r.rfi_id).map((e) => code(e.evidence_id)).join(", ") || '<span class="muted">—</span>' },
        ], rfis, { empty: "No requests for this bank." })}</div>
      <div class="panel" style="flex:2 1 380px"><h2>Evidence index <span class="muted small" style="font-weight:400">indexed here, files stay on the bank's SReP team site</span></h2>
        ${table([
          { h: "Evidence", f: (e) => { const l = evidenceLocation(e); return `${esc(e.title)}<div class="path ${l.onSrep ? "" : "off"}">${esc(e.evidence_id)} · ${esc(l.path)}</div>`; } },
          { h: "Type", f: (e) => badge(e.evidence_type, "gray") },
          { h: "Received", f: (e) => fmtDate(e.received_at), cls: "nowrap" },
          { h: "Supports", f: (e) => findingsFor(e.evidence_id).map((f) => link(`/w5?f=${f.finding_id}`, esc(f.finding_id), "mono")).join(", ") || '<span class="muted">—</span>' },
        ], evidence.slice(0, 15))}
        ${evidence.length > 15 ? `<p class="muted small">${evidence.length - 15} older items not shown.</p>` : ""}
        <p class="muted small">Paths follow the team-site layout (onsite and offsite folders). Where files sit during fieldwork is still to confirm with BSP (CS 31). No real files.</p></div>
    </div>`;

  const after = (root) => { root.querySelector('select[name=bank]').onchange = (e) => { location.hash = `/w4/${e.target.value}`; }; };
  return { html, after };
}
