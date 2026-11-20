import { rows, get, series, latest, fmtValue, fmtDate, fmtDT, label, tierApplies, peerStat, indCode } from "../data.js";
import { esc, badge, table, select, sparkline, link, code, sourceStrip } from "../ui.js";

// W7 Risk-area dashboard. Reads IndicatorValue, ThresholdRule, PeerStatistic, Submission, ValidationIssue. Writes nothing.
const AREAS = ["credit", "liquidity", "capital", "earnings", "compliance"];

export function view(params) {
  const banks = rows("Institution");
  const inst = get("Institution", params[0]) || get("Institution", "INS-0007");
  const iid = inst.institution_id;
  const area = AREAS.includes(params[1]) ? params[1] : "credit";
  const defs = rows("IndicatorDefinition", (d) => d.status === "approved" && d.risk_area === area);
  const applicable = defs.filter((d) => tierApplies(d, inst));
  const off = defs.filter((d) => !tierApplies(d, inst));
  const subs = rows("Submission", (s) => s.institution_id === iid).sort((a, b) => b.reference_period.localeCompare(a.reference_period) || b.submitted_at.localeCompare(a.submitted_at)).slice(0, 10);
  const areaCounts = Object.fromEntries(AREAS.map((a) => [a, rows("IndicatorDefinition", (d) => d.status === "approved" && d.risk_area === a && tierApplies(d, inst)).filter((d) => (latest(iid, d.code) || {}).threshold_status === "breach").length]));

  const html = `
    <div class="toolbar">
      <label>Bank ${select("bank", banks.map((b) => [b.institution_id, `${b.name} (${b.institution_id})`]), iid)}</label>
      <span class="muted small">peer group: ${esc(get("PeerGroup", inst.peer_group_id).name)} · tier ${badge(inst.proportionality_tier)}</span>
      ${link(`/w1/${iid}`, "← W1 bank view")}
    </div>
    <h1><code>W7</code>Risk-area dashboard · ${esc(inst.name)}</h1>
    <p class="sub">Each indicator with its history, the threshold rule of the day and the peer distribution computed by DSA. Ranges and thresholds are illustrative placeholders, not BSP thresholds. <span class="src">DD 66-69, 98, 117</span></p>
    ${sourceStrip("W7", { systems: [...new Set(applicable.map((d) => d.source_system))] })}
    <div class="tabs">${AREAS.map((a) => `<a href="#/w7/${iid}/${a}" class="${a === area ? "active" : ""}">${esc(label(a))}${areaCounts[a] ? `<span class="badge b-red" style="margin-left:6px">${areaCounts[a]}</span>` : ""}</a>`).join("")}</div>
    <div class="row tight">${applicable.map((d) => card(inst, d)).join("")}</div>
    ${off.length ? `<p class="note">Switched off by proportionality for a ${esc(inst.proportionality_tier)}-tier bank: ${off.map((d) => esc(d.name)).join(", ")}. <span class="muted">(DD 102; Phase 0 proportionality logic to confirm)</span></p>` : ""}

    <h2>Latest submissions and validation issues (DSA lane)</h2>
    <div class="panel">${table([
      { h: "Report", f: (s) => `${esc(s.report_type)} <span class="mono muted">${esc(s.submission_id)}</span>` },
      { h: "Period", f: (s) => fmtDate(s.reference_period), cls: "nowrap" },
      { h: "Channel", f: (s) => esc(label(s.channel)) },
      { h: "Due", f: (s) => fmtDT(s.due_at), cls: "nowrap" },
      { h: "Submitted", f: (s) => `${fmtDT(s.submitted_at)}${s.submitted_at > s.due_at ? ' <span class="badge b-red">late</span>' : ""}`, cls: "nowrap" },
      { h: "Published", f: (s) => fmtDT(s.published_at), cls: "nowrap" },
      { h: "Status", f: (s) => badge(s.status === "received" ? "received_sub" : s.status) },
      { h: "v", f: (s) => s.version, num: true },
      { h: "Validation issues", f: (s) => rows("ValidationIssue", (v) => v.submission_id === s.submission_id).map((v) => `${badge(v.severity)} <span class="small">${esc(v.rule_code)} ${esc(v.field_ref || "")}: ${esc(v.message)}${v.resolved_at ? " <span class='muted'>(resolved)</span>" : ""}</span>`).join("<br>") || '<span class="muted">none</span>' },
    ], subs)}
    <p class="muted small">Target: values visible to supervisors within one day of submission (CS 13; an ambition, not a verified SLA). Weekly deposit reports (WDR) only for full-tier banks.</p></div>`;

  const after = (root) => {
    root.querySelector('select[name=bank]').onchange = (e) => { location.hash = `/w7/${e.target.value}/${area}`; };
  };
  return { html, after };
}

function card(inst, d) {
  const s = series(inst.institution_id, d.code);
  const iv = s[s.length - 1];
  if (!iv) return `<div class="ind"><div class="name">${esc(d.name)}</div><div class="val muted">—</div><div class="meta">no value published</div></div>`;
  const rule = iv.threshold_id ? get("ThresholdRule", iv.threshold_id) : null;
  const ps = peerStat(inst.peer_group_id, d.code, iv.reference_period);
  const prev = s.length > 1 ? s[s.length - 2] : null;
  const delta = prev ? iv.value - prev.value : null;
  const unitDelta = (v) => d.unit === "%" || d.unit === "pp" ? `${(v * 100).toFixed(1)} pp` : fmtValue(v, d.unit);
  const posBad = d.direction !== "lower_is_worse";
  const deltaCls = delta == null || Math.abs(delta) < 1e-9 ? "muted" : (delta > 0) === posBad ? "b-red" : "b-green";
  return `<div class="ind ${iv.threshold_status}" style="flex:1 1 300px">
    <div class="name"><span>${esc(d.name)} <span class="mono muted">${esc(d.code)}</span></span>${badge(iv.threshold_status)}</div>
    <div class="val">${fmtValue(iv.value, d.unit)} <span class="badge ${deltaCls}" style="font-weight:400">${delta == null ? "" : (delta > 0 ? "+" : "") + unitDelta(delta) + " vs prior"}</span></div>
    <div class="meta">${esc(iv.source_system)} · ${fmtDate(iv.reference_period)} · ${esc(d.frequency)} · ${esc(d.nature.replace("_", " "))}${d.is_core ? " · core" : ""}</div>
    ${sparkline(s.slice(-24), d, rule)}
    <div class="meta" style="margin-top:4px">${rule ? `rule ${esc(rule.threshold_id)} (${esc(rule.scope)}${rule.scope_value ? " " + esc(rule.scope_value) : ""}): watch ${fmtValue(rule.watch_value, d.unit)} · breach ${fmtValue(rule.breach_value, d.unit)} · ${esc(label(rule.action_on_breach))}` : "no threshold rule in force"}</div>
    <div class="meta">${ps ? `peers (n=${ps.n_institutions}): p25 ${fmtValue(ps.p25, d.unit)} · median ${fmtValue(ps.median, d.unit)} · p75 ${fmtValue(ps.p75, d.unit)}` : "no peer statistic for this period"}</div>
    <div class="meta">lineage: ${code(iv.submission_id)} · availability ${esc(d.availability)}</div>
  </div>`;
}
