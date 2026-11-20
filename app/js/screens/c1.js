import { DB, rows, get, fmtDate, fmtValue, label, userName, indCode, insert, audit, newId, nowStr, update, notify, statusOf, AS_OF, tierApplies, series } from "../data.js";
import { esc, badge, table, select, link, code, toast, sourceStrip } from "../ui.js";

// C1 Indicator and threshold library. The governed configuration the screens
// read. One live control for the sprint tables: change a threshold level and
// watch the statuses on W1, W7, W3 and M1 follow (the workbook's blue inputs).
const TABS = ["indicators", "thresholds", "peers"];

export function view(params, query) {
  const tab = TABS.includes(params[0]) ? params[0] : "indicators";
  const defs = rows("IndicatorDefinition").sort((a, b) => a.risk_area.localeCompare(b.risk_area) || a.code.localeCompare(b.code) || a.version - b.version);
  const rules = rows("ThresholdRule").sort((a, b) => indCode(a.indicator_id).localeCompare(indCode(b.indicator_id)) || a.scope.localeCompare(b.scope) || a.version - b.version);
  const selCode = query.code || "";
  const html = `
    <h1>Indicator and threshold library</h1>
    <p class="sub">Every dashboard and signal reads this governed library instead of formulas in Excel: one definition per indicator with formula, owner, source system and version; threshold rules with scope, watch and breach levels, the action a breach triggers and the approver. Levels here are illustrative placeholders for BSP to set at the tables on Day 1-2. <span class="src">DD 98, 102, 103; RM para 42-44, 60</span></p>
    ${sourceStrip("C1")}
    <div class="tabs">${TABS.map((t) => `<a href="#/c1/${t}" class="${t === tab ? "active" : ""}">${esc(label(t))}</a>`).join("")}</div>
    ${tab === "indicators" ? indicators(defs) : tab === "thresholds" ? thresholds(rules, defs, selCode) : peers()}`;

  const after = (root) => {
    const sel = root.querySelector("select[name=filter]");
    if (sel) sel.onchange = (e) => { location.hash = `/c1/thresholds${e.target.value ? "?code=" + e.target.value : ""}`; };
    const f = root.querySelector("#level");
    if (f) f.onsubmit = (e) => {
      e.preventDefault();
      const d = new FormData(f);
      const rule = get("ThresholdRule", d.get("rule"));
      const def = DB.indByCode.get(indCode(rule.indicator_id));
      const watch = parseFloat(d.get("watch")), breach = parseFloat(d.get("breach"));
      const err = root.querySelector("#level-err");
      if (isNaN(watch) || isNaN(breach)) { err.textContent = "Enter both levels."; return; }
      if (def.direction === "higher_is_worse" && !(watch < breach)) { err.textContent = "Higher is worse: watch must be below breach."; return; }
      if (def.direction === "lower_is_worse" && !(watch > breach)) { err.textContent = "Lower is worse: watch must be above breach."; return; }
      const { n, next } = applyLevel(rule, def, watch, breach, (d.get("rationale") || "").trim() || "Set at the sprint table (demo)");
      toast(`${next.threshold_id} in force from today; ${n} latest values re-evaluated, earlier periods unchanged`);
    };
  };
  return { html, after };
}

// Change the in-force level. The rule in force is closed (effective to
// yesterday) and a new version starts today, so history keeps the version it
// was judged against. Only each bank's latest value moves to the new version
// and is re-evaluated; earlier periods are left as they were assessed.
function applyLevel(rule, def, watch, breach, rationale) {
  const base = rule.threshold_id.replace(/-v\d+$/, "");
  const version = Math.max(...rows("ThresholdRule", (r) => r.threshold_id.replace(/-v\d+$/, "") === base).map((r) => r.version)) + 1;
  const next = { ...rule, threshold_id: `${base}-v${version}`, version, watch_value: watch, breach_value: breach, effective_from: AS_OF, effective_to: null,
    status: "approved", set_by_user_id: DB.currentUser.user_id, approved_by_user_id: null, rationale };
  update("ThresholdRule", rule.threshold_id, { effective_to: dayBefore(AS_OF) }, "configure", `Superseded by ${next.threshold_id}`);
  insert("ThresholdRule", next);
  audit("configure", "ThresholdRule", next.threshold_id, { before: { threshold_id: rule.threshold_id, watch_value: rule.watch_value, breach_value: rule.breach_value }, after: { watch_value: watch, breach_value: breach, effective_from: AS_OF }, reason: rationale, version });
  let n = 0;
  for (const inst of rows("Institution")) {
    const ser = series(inst.institution_id, def.code);
    const v = ser[ser.length - 1];
    if (!v || v.threshold_id !== rule.threshold_id) continue;
    v.threshold_id = next.threshold_id;
    v.threshold_status = statusOf(def, v.value, next);
    n++;
  }
  audit("update", "IndicatorValue", `${n} latest values moved to ${next.threshold_id}`, { after: { re_evaluated: n, earlier_periods: "unchanged" } }, "system");
  notify();
  return { n, next };
}
const dayBefore = (d) => { const x = new Date(d + "T00:00:00Z"); x.setUTCDate(x.getUTCDate() - 1); return x.toISOString().slice(0, 10); };

function indicators(defs) {
  return `<div class="panel">${table([
    { h: "Code", f: (d) => `${code(d.code)} <span class="muted small">v${d.version}</span>` },
    { h: "Name", f: (d) => `${esc(d.name)}<div class="muted small">${esc(d.definition)}</div><div class="mono muted small">${esc(d.formula)}</div>` },
    { h: "Risk area", f: (d) => esc(label(d.risk_area)) },
    { h: "Unit / freq.", f: (d) => `${esc(d.unit)} · ${esc(d.frequency)}` },
    { h: "Direction", f: (d) => esc(label(d.direction)) },
    { h: "Nature", f: (d) => esc(label(d.nature)) },
    { h: "Source system", f: (d) => `<span class="chip src">${esc(d.source_system)}</span><div class="muted small">owner ${esc(d.data_owner)}</div>` },
    { h: "Core", f: (d) => d.is_core ? badge("yes") : '<span class="muted">—</span>' },
    { h: "Min tier", f: (d) => badge(d.min_proportionality_tier) },
    { h: "Available today", f: (d) => badge(d.availability) },
    { h: "Effective", f: (d) => `${fmtDate(d.effective_from)}${d.effective_to ? " – " + fmtDate(d.effective_to) : ""}`, cls: "nowrap" },
    { h: "Status", f: (d) => `${badge(d.status)}${d.approved_by_user_id ? `<div class="muted small">${esc(userName(d.approved_by_user_id))}</div>` : ""}` },
    { h: "Rules", f: (d) => { const n = rows("ThresholdRule", (r) => r.indicator_id === d.indicator_id && r.status === "approved").length; return n ? link(`/c1/thresholds?code=${d.code}`, String(n)) : '<span class="muted">0</span>'; }, num: true },
  ], defs)}
  <p class="note">${defs.length} rows: ${defs.filter((d) => d.status === "approved").length} approved, ${defs.filter((d) => d.status === "draft").length} draft (NPL ratio v2 proposed by DSA for 2027). A definition change creates a new version and every value pins the version it was computed with (RM para 44). The indicator list, exact definitions and the report line items behind each formula are for the SAFr TWG and DSA before the data freeze.</p></div>`;
}

function thresholds(rules, defs, selCode) {
  const codes = [...new Set(defs.map((d) => d.code))].sort();
  const list = selCode ? rules.filter((r) => indCode(r.indicator_id) === selCode) : rules;
  const inForce = list.filter((r) => r.status === "approved" && !r.effective_to);
  const def = selCode ? DB.indByCode.get(selCode) : null;
  const sel = inForce[0];
  return `<div class="toolbar"><label>Indicator ${select("filter", codes, selCode, { blank: "All indicators" })}</label><span class="muted small">${list.length} rules · the most specific approved rule in force applies (institution > peer group > type > sub sector > all)</span></div>
  <div class="row">
    <div class="panel" style="flex:3 1 600px">${table([
      { h: "Rule", f: (r) => `${code(r.threshold_id)}<div class="muted small">${esc(DB.indByCode.get(indCode(r.indicator_id))?.name || "")}</div>` },
      { h: "Scope", f: (r) => `${esc(label(r.scope))}${r.scope_value ? ` <b>${esc(r.scope_value)}</b>` : ""}` },
      { h: "Watch", f: (r) => fmtValue(r.watch_value, DB.indByCode.get(indCode(r.indicator_id))?.unit), num: true },
      { h: "Breach", f: (r) => fmtValue(r.breach_value, DB.indByCode.get(indCode(r.indicator_id))?.unit), num: true },
      { h: "On breach", f: (r) => `${badge(r.action_on_breach, "navy")}<div class="muted small">decide within ${r.decide_within_days ?? "—"} d</div>` },
      { h: "Set by / approver", f: (r) => `${esc(userName(r.set_by_user_id))}<div class="muted small">${r.approved_by_user_id ? esc(userName(r.approved_by_user_id)) : r.effective_from === AS_OF && r.status === "approved" ? "applied at the table (demo); SAFr TWG approval pending" : "not approved"}</div>` },
      { h: "v", f: (r) => r.version, num: true },
      { h: "Effective", f: (r) => `${fmtDate(r.effective_from)}${r.effective_to ? " – " + fmtDate(r.effective_to) : ""}`, cls: "nowrap" },
      { h: "Status", f: (r) => r.effective_to ? badge("superseded", "gray") : badge(r.status) },
      { h: "Rationale", f: (r) => `<span class="small">${esc(r.rationale || "")}</span>` },
    ], list)}</div>
    <div class="panel" style="flex:2 1 320px"><h2>Set a level at the table</h2>
      ${def ? `<p class="small">${esc(def.name)} · ${esc(label(def.direction))} · unit ${esc(def.unit)}. Values are fractions for % (0.065 = 6.5%).</p>
      <form class="form" id="level">
        <label>Rule ${select("rule", inForce.map((r) => [r.threshold_id, `${r.threshold_id} (${label(r.scope)}${r.scope_value ? " " + r.scope_value : ""})`]), sel?.threshold_id)}</label>
        <div class="row tight"><label>Watch <input type="text" name="watch" value="${sel ? sel.watch_value : ""}"></label><label>Breach <input type="text" name="breach" value="${sel ? sel.breach_value : ""}"></label></div>
        <label>Rationale <input type="text" name="rationale" placeholder="Aligned to peer 75th percentile"></label>
        <div class="actions"><span class="err" id="level-err"></span><button class="primary">Apply as new version</button></div>
      </form>
      <p class="note">A new version starts today and the one in force closes yesterday. Each bank's latest value is re-evaluated under the new version, so the bank view, risk-area dashboard, signals queue and management view change at once; earlier periods keep the version they were judged against, so past assessments keep their method. In the platform this would route to the SAFr TWG for approval (DD 103); the demo applies it directly so the tables can see the effect. Banks under this rule: ${rows("Institution", (b) => sel && tierApplies(def, b)).length}.</p>` :
      `<p class="muted small">Pick an indicator to change its level.</p>`}
    </div>
  </div>`;
}

function peers() {
  return `<div class="panel">${table([
    { h: "Peer group", f: (p) => `${code(p.peer_group_id)} ${esc(p.name)}` },
    { h: "Definition", f: (p) => esc(p.definition) },
    { h: "Owner (DSA)", f: (p) => esc(userName(p.owner_user_id)) },
    { h: "v", f: (p) => p.version, num: true },
    { h: "Members", f: (p) => rows("Institution", (b) => b.peer_group_id === p.peer_group_id).map((b) => link(`/w1/${b.institution_id}`, esc(b.short_name), "mono")).join(", ") },
    { h: "Statistics published", f: (p) => rows("PeerStatistic", (s) => s.peer_group_id === p.peer_group_id).length.toLocaleString(), num: true },
  ], rows("PeerGroup"))}
  <p class="note">Peer groups and their statistics are DSA's (RM para 68.v); the DSP reads them for the risk-area dashboard. The definitions DSA uses today are a gap to confirm.</p></div>`;
}
