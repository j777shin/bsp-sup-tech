import { DB, rows, get, latest, ind, fmtValue, fmtDate, fmtDT, ageDays, daysLeft, userName, tierApplies, insert, audit, newId, nowStr, label, notify, AS_OF } from "../data.js";
import { esc, badge, table, select, link, kpi, dl, bankLink, toast, sourceStrip } from "../ui.js";
import { site, teamsPosts, who } from "../m365.js";

// W1 One view of a bank. Reads Institution, IndicatorValue, ImpactRating, Signal,
// open SupervisoryDecision and CorrectiveAction, InformationRequest. Writes TicklerEntry.
const TICKLER_CATS = ["board_and_management", "strategy", "market_event", "news", "regulatory_interaction", "other"];

export function view(params) {
  const banks = rows("Institution");
  const id = params[0] || "INS-0007";
  const inst = get("Institution", id) || banks[0];
  const iid = inst.institution_id;
  const dept = get("Department", inst.department_id);
  const grp = inst.group_id ? get("FinancialGroup", inst.group_id) : null;
  const impact = rows("ImpactRating", (r) => r.institution_id === iid).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0];
  const ram = rows("RiskAssessment", (r) => r.institution_id === iid)[0];
  const core = rows("IndicatorDefinition", (d) => d.is_core && d.status === "approved" && tierApplies(d, inst));
  const openSignals = rows("Signal", (s) => s.institution_id === iid && (s.status === "new" || s.status === "in_review")).sort((a, b) => b.detected_at.localeCompare(a.detected_at));
  const directives = rows("SupervisoryDecision", (d) => d.institution_id === iid && d.status === "outstanding");
  const caps = rows("CorrectiveAction", (c) => c.institution_id === iid && !["validated_closed"].includes(c.status));
  const rfis = rows("InformationRequest", (r) => r.institution_id === iid && ["draft", "sent", "partially_received", "overdue"].includes(r.status));
  const nextExam = rows("SupervisoryActivity", (a) => a.institution_id === iid && a.status === "planned").sort((a, b) => a.planned_quarter.localeCompare(b.planned_quarter))[0];
  const tickler = rows("TicklerEntry", (t) => t.institution_id === iid).sort((a, b) => b.entry_date.localeCompare(a.entry_date) || b.entry_id.localeCompare(a.entry_id));
  const groupBanks = grp ? rows("Institution", (b) => b.group_id === grp.group_id) : [];
  const sp = site(inst);
  const posts = teamsPosts(iid, 6);

  const html = `
    <div class="toolbar">
      <label>Bank ${select("bank", banks.map((b) => [b.institution_id, `${b.name} (${b.institution_id})`]), iid)}</label>
      <span class="muted small">${banks.length} supervised banks</span>
    </div>
    <h1><code>W1</code>${esc(inst.name)} <span class="muted" style="font-weight:400;font-size:14px">${esc(inst.short_name)} · ${esc(label(inst.institution_type))} · Sub Sector ${esc(inst.sub_sector)} · ${esc(dept.code)}</span></h1>
    <p class="sub">Account officer ${esc(userName(inst.account_officer_user_id))} · proportionality tier ${badge(inst.proportionality_tier)} · total assets PHP ${inst.total_assets_php_bn.toLocaleString()} bn (${esc(inst.asset_size_band)}) · reporting via ${esc(label(inst.reporting_channel))} · peer group ${esc(get("PeerGroup", inst.peer_group_id).name)}${grp ? ` · group ${esc(grp.name)}${grp.is_dsib ? " (D-SIB)" : ""}` : ""}</p>

    <p class="m365 small" style="margin:-8px 0 14px">${sp.exists
      ? `<span class="chip ms" title="SharePoint team site: surveillance notebook, onsite and offsite folders">SReP team site <small>${esc(sp.path)}</small></span><span class="chip ms" title="One Teams channel per bank">Teams channel <small>${esc(sp.team)} › ${esc(sp.channel)}</small></span>`
      : `<span class="chip ms off">No SReP team site yet</span><span class="chip ms off">No Teams channel: notices go by email</span>`}
      <span class="muted">${sp.deptLive ? `${esc(dept.code)} runs on SReP` : `${esc(dept.code)} is still implementing SReP`}. Files stay on the team site; the platform links to them.</span></p>
    ${sourceStrip("W1", { systems: [...new Set(core.map((d) => d.source_system))] })}
    <div class="kpis bank">
      ${kpi(badge(impact?.rating), "Impact rating from DSA", impact ? `published ${fmtDate(impact.published_at)}, today sent by email` : "not published", "lead")}
      ${kpi(badge(ram?.composite_final), "Composite rating", ram ? `RAM ${ram.cycle} v${ram.version}, ${label(ram.status)}` : "no RAM", "lead")}
      ${kpi(openSignals.length, "Open signals", openSignals.length ? `oldest ${Math.max(...openSignals.map((s) => ageDays(s.detected_at)))} days` : "", openSignals.length ? "watch" : "")}
      ${kpi(directives.length, "Outstanding directives")}
      ${kpi(caps.filter((c) => c.status === "overdue").length + " / " + caps.length, "CAP items overdue / open", "", caps.some((c) => c.status === "overdue") ? "breach" : "")}
      ${kpi(rfis.length, "Requests pending")}
      ${kpi(esc(nextExam?.planned_quarter || "—"), "Next examination", nextExam ? nextExam.title : "")}
    </div>

    <h2>Core indicators <span class="muted small" style="font-weight:400">latest published value, source and date; ${core.length} of ${rows("IndicatorDefinition", (d) => d.is_core && d.status === "approved").length} core indicators apply to this tier</span></h2>
    <div class="row tight">${core.map((d) => indicatorTile(iid, d)).join("")}</div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Open signals</h2>
        ${table([
          { h: "Age", f: (s) => `${ageDays(s.detected_at)} d`, num: true },
          { h: "Source", f: (s) => badge(s.source) },
          { h: "Signal", f: (s) => `${esc(s.title)}<div class="muted small">${esc(s.detail || "")}</div>` },
          { h: "Severity", f: (s) => badge(s.severity) },
          { h: "Status", f: (s) => badge(s.status) },
          { h: "Decide by", f: (s) => s.decide_by ? `${fmtDate(s.decide_by)}${daysLeft(s.decide_by) < 0 ? ' <span class="badge b-red">late</span>' : ""}` : "—" },
        ], openSignals, { empty: "No open signals: all indicators within range and nothing from IDEA or SFI Pulse." })}
        <p class="small">${link(`/w3/new`, "Open the signals queue (W3) →")}</p></div>
      <div class="panel"><h2>Tickler</h2>
        <form class="form" id="tickler">
          <div class="row tight"><label>Date <input type="date" name="entry_date" value="${AS_OF}" max="${AS_OF}"></label><label>Category ${select("category", TICKLER_CATS, "other")}</label></div>
          <label>Entry <textarea name="text" placeholder="Structured diary entry, for example: Board approved new SME lending targets"></textarea></label>
          <div class="actions"><span class="err" id="tickler-err"></span><button class="primary">Add entry</button></div>
        </form>
        ${table([
          { h: "Date", f: (t) => fmtDate(t.entry_date), cls: "nowrap" },
          { h: "Category", f: (t) => badge(t.category, "gray") },
          { h: "Entry", f: (t) => `${esc(t.text)}${t.source_ref ? ` <span class="mono muted">← ${esc(t.source_ref)}</span>` : ""}` },
          { h: "By", f: (t) => esc(userName(t.author_user_id)) },
        ], tickler.slice(0, 8))}
        ${tickler.length > 8 ? `<p class="muted small">${tickler.length - 8} older entries not shown.</p>` : ""}</div>
    </div>

    <div class="panel" style="margin-top:16px"><h2>Teams channel <span class="muted small" style="font-weight:400">${sp.exists ? `${esc(sp.channel)}: notices the platform would post, each from a record` : "none for this bank"}</span></h2>
      ${sp.exists ? (posts.length ? `<ul class="posts">${posts.map((p) => `<li><span class="at">${esc(p.at.slice(0, 16).replace("T", " "))}</span><span>${p.to ? `<span class="to">${esc(who(p))}</span> ` : p.by ? `<b>${esc(who(p))}</b>: ` : `<b>DSA</b>: `}${esc(p.text)} ${link(p.href, "Open")}</span></li>`).join("")}</ul>` : '<p class="empty">No notices yet.</p>')
        : `<p class="empty">This bank has no SReP team site, so no channel. Notices for its account officer would go by email until the site is set up.</p>`}
      <p class="muted small" style="margin:6px 0 0">Simulated: nothing is sent to Teams. Discussion stays in Teams; the decision it leads to is recorded here.</p></div>

    <div class="row" style="margin-top:16px">
      <div class="panel"><h2>Outstanding directives and corrective actions</h2>
        ${table([
          { h: "Decision", f: (d) => `${esc(d.title)}<div class="muted small mono">${esc(d.sup_decision_id)} · issued ${fmtDate(d.issued_at)}</div>` },
          { h: "Status", f: (d) => badge(d.status) },
          { h: "CAP items", f: (d) => rows("CorrectiveAction", (c) => c.sup_decision_id === d.sup_decision_id).map((c) => `${badge(c.status)} <span class="small">${esc(c.action)} · due ${fmtDate(c.target_date)}</span>`).join("<br>") || "—" },
        ], directives, { empty: "No outstanding directives." })}
        <p class="small">${link(`/w6/${iid}`, "Decisions and CAP tracker (W6) →")}</p></div>
      <div class="panel"><h2>Requests pending</h2>
        ${table([
          { h: "Item", f: (r) => esc(r.item) },
          { h: "Due", f: (r) => `${fmtDate(r.due_at)}${daysLeft(r.due_at) < 0 && r.status !== "received" ? ' <span class="badge b-red">late</span>' : ""}` },
          { h: "Status", f: (r) => badge(r.status) },
        ], rfis, { empty: "No requests pending." })}
        <p class="small">${link(`/w4/${iid}`, "Requests and evidence (W4) →")}</p>
        ${grp ? `<h2>Group view: ${esc(grp.name)}</h2>${table([
          { h: "Bank", f: (b) => `${bankLink(b)} ${esc(b.name)}${b.institution_id === grp.lead_institution_id ? ' <span class="badge b-navy">lead</span>' : ""}` },
          { h: "Type", f: (b) => esc(label(b.institution_type)) },
          { h: "Assets PHP bn", f: (b) => b.total_assets_php_bn.toLocaleString(), num: true },
          { h: "Open signals", f: (b) => rows("Signal", (s) => s.institution_id === b.institution_id && (s.status === "new" || s.status === "in_review")).length, num: true },
          { h: "Composite", f: (b) => badge(rows("RiskAssessment", (r) => r.institution_id === b.institution_id)[0]?.composite_final) },
        ], groupBanks)}` : ""}
      </div>
    </div>
    <p class="muted small" style="margin-top:14px">Today this page is assembled by hand from SReP, the Analytics Hub, the OneNote tickler and DSA's email with the impact rating. Sources: DD 114, 117, 118; CS 6. Impact approver and reassessment frequency are gaps to confirm (CS 32 Q7).</p>`;

  const after = (root) => {
    root.querySelector('select[name=bank]').onchange = (e) => { location.hash = `/w1/${e.target.value}`; };
    root.querySelector("#tickler").onsubmit = (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      const text = (f.get("text") || "").trim();
      if (!text) { root.querySelector("#tickler-err").textContent = "Enter the diary text first."; return; }
      const row = { entry_id: newId("TIC"), institution_id: iid, entry_date: f.get("entry_date"), category: f.get("category"), text, author_user_id: DB.currentUser.user_id, source_ref: null };
      insert("TicklerEntry", row);
      audit("create", "TicklerEntry", row.entry_id, { after: { category: row.category } });
      toast("Tickler entry saved and audited");
      notify();
    };
  };
  return { html, after };
}

export function indicatorTile(iid, d) {
  const iv = latest(iid, d.code);
  if (!iv) return `<div class="ind"><div class="name">${esc(d.name)}</div><div class="val muted">—</div><div class="meta">no value published</div></div>`;
  const rule = iv.threshold_id ? get("ThresholdRule", iv.threshold_id) : null;
  return `<div class="ind ${iv.threshold_status}">
    <div class="name"><span>${esc(d.name)}</span>${badge(iv.threshold_status)}</div>
    <div class="val">${fmtValue(iv.value, d.unit)}</div>
    <div class="meta">${esc(iv.source_system)} · ${fmtDate(iv.reference_period)}${rule ? ` · watch ${fmtValue(rule.watch_value, d.unit)} / breach ${fmtValue(rule.breach_value, d.unit)}` : ""}</div>
  </div>`;
}
