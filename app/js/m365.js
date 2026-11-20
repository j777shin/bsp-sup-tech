// BSP's interim platform on Microsoft 365, as the Current State deck describes
// it (slides 5, 6, 15): SReP on SharePoint (a team site per bank with a
// surveillance notebook and onsite/offsite folders), a Teams channel per bank,
// OneNote working papers, and Active Directory for access. The DSP sits on top
// of it (RM para 69: document repositories, notification services, identity).
//
// Nothing here calls Microsoft 365. Site paths are display paths, not URLs,
// and Teams notices are derived from records already in the dataset (and from
// the ones the demo writes), so the channel always matches the record.
import { DB, rows, get, userName, label } from "./data.js";

export const site = (inst) => {
  const dept = get("Department", inst.department_id);
  return {
    exists: !!inst.srep_site_exists,
    deptLive: !!dept.is_srep_live,
    path: `SReP › ${dept.code} › ${inst.short_name}`,
    channel: `${inst.short_name} supervision`,
    team: `${dept.code} supervision`,
  };
};

// Where an evidence file would sit. The data model leaves this open
// ("where evidence files sit during fieldwork", CS 31), so the answer is
// shown with that caveat.
export function evidenceLocation(e) {
  const inst = get("Institution", e.institution_id);
  const s = site(inst);
  const file = String(e.file_ref || "").replace(/^placeholder:\/\//, "") || `${e.evidence_id.toLowerCase()}.pdf`;
  const rfi = e.rfi_id ? get("InformationRequest", e.rfi_id) : null;
  const folder = rfi?.activity_id ? `Onsite › ${rfi.activity_id}` : "Offsite";
  return s.exists ? { onSrep: true, path: `${s.path} › ${folder} › ${file}` } : { onSrep: false, path: `shared drive (no team site yet) › ${file}` };
}

const SRC = { threshold: "threshold", idea: "IDEA", sfi_pulse: "SFI Pulse", compliance_monitoring: "compliance monitoring", supervisor_manual: "supervisor" };

const instOfReview = (t) => {
  const id = t.object_id;
  switch (t.object_type) {
    case "risk_assessment": return get("RiskAssessment", id)?.institution_id;
    case "override": return get("RiskAssessment", get("Override", id)?.ram_id)?.institution_id;
    case "finding": return get("Finding", id)?.institution_id;
    case "report_of_examination": return get("SupervisoryActivity", id)?.institution_id;
    case "supervisory_decision": return get("SupervisoryDecision", id)?.institution_id;
  }
  return null;
};

// The notices a bank's Teams channel would carry, newest first. Each comes
// from a record: a signal assigned, a decision recorded, a review routed or
// completed, an AI draft ready, an impact rating published by DSA (today
// sent by email).
export function teamsPosts(iid, limit = 8) {
  const inst = get("Institution", iid);
  if (!inst.srep_site_exists) return [];
  const out = [];
  for (const s of rows("Signal", (x) => x.institution_id === iid)) {
    out.push({ at: s.detected_at, kind: "signal", to: s.assigned_to_user_id, text: `New ${SRC[s.source] || label(s.source)} signal: ${s.title.replace(/^SFI Pulse: /, "")}. Decide by ${s.decide_by?.slice(0, 10) || "n/a"}.`, href: `/w3/${s.status}?sig=${s.signal_id}` });
    for (const d of rows("SignalDecision", (x) => x.signal_id === s.signal_id))
      out.push({ at: d.decided_at, kind: "decision", by: d.decided_by_user_id, text: `Decision recorded on "${s.title}": ${label(d.decision_type)}.`, href: `/w3/${s.status}?sig=${s.signal_id}` });
  }
  for (const t of rows("ReviewTask", (x) => instOfReview(x) === iid)) {
    out.push({ at: t.assigned_at, kind: "review", to: t.reviewer_user_id, text: `${label(t.object_type)} ${t.object_id} v${t.object_version} is waiting for your review (${label(t.step)}).`, href: "/w5" });
    if (t.completed_at) out.push({ at: t.completed_at, kind: "review", by: t.reviewer_user_id, text: `${label(t.object_type)} ${t.object_id} ${t.status === "approved" ? "approved" : "returned"}${t.comment ? `: "${t.comment}"` : ""}.`, href: "/w5" });
  }
  for (const a of rows("AISummary", (x) => x.institution_id === iid)) {
    out.push({ at: a.generated_at, kind: "ai", to: inst.account_officer_user_id, text: `Weekly AI signal summary drafted; not saved until reviewed.`, href: `/w8?s=${a.summary_id}` });
    if (a.reviewed_at) out.push({ at: a.reviewed_at, kind: "ai", by: a.reviewed_by_user_id, text: `AI summary ${label(a.status)}.`, href: `/w8?s=${a.summary_id}` });
  }
  for (const r of rows("ImpactRating", (x) => x.institution_id === iid && x.published_at))
    out.push({ at: r.published_at, kind: "dsa", text: `Impact rating published: ${label(r.rating)}. Today this arrives by email.`, href: `/w1/${iid}` });
  return out.filter((p) => p.at).sort((a, b) => b.at.localeCompare(a.at)).slice(0, limit);
}

export const teamsPostCount = () => rows("Institution", (i) => i.srep_site_exists).reduce((n, i) => n + teamsPosts(i.institution_id, Infinity).length, 0);

export const who = (p) => (p.to ? `@${userName(p.to)}` : p.by ? userName(p.by) : "DSP");

export const identity = (u = DB.currentUser) => {
  const dept = get("Department", u.department_id);
  return { name: u.display_name, role: label(u.role), dept: dept?.code || "", canApprove: !!u.can_approve_overrides };
};
