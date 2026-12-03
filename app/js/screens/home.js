import { DB, rows, get, label } from "../data.js";
import { esc, link, badge, SCREEN } from "../ui.js";

// Home: what it looks like when the existing sources are brought into one place.
// Left: the systems BSP already runs and what each one holds (counts from the
// dataset). Middle: the integration rule. Right: the hand-offs that stop being
// manual, taken from the data model's "system of record (today: …)" entries.
export function view() {
  const n = (en, pred) => rows(en, pred).length;
  const bySys = {};
  for (const v of rows("IndicatorValue")) bySys[v.source_system] = (bySys[v.source_system] || 0) + 1;
  const byChannel = {};
  for (const s of rows("Submission")) byChannel[s.channel] = (byChannel[s.channel] || 0) + 1;
  const latency = median(rows("Submission", (s) => s.published_at).map((s) => (new Date(s.published_at) - new Date(s.submitted_at)) / 3600000));

  const sources = [
    ["Prudential reporting intake", `${n("Submission")} report sets via ${Object.entries(byChannel).map(([c, k]) => `${label(c)} ${k}`).join(", ")}`, "DSA · DC Stream / BEAMR / MPI-XML", n("ValidationIssue") + " validation issues"],
    ["SAFr QIT", "credit, liquidity and capital ratios", "DSA · Hub", (bySys["SAFr QIT"] || 0).toLocaleString() + " values"],
    ["VisTA FIS", "earnings and growth indicators", "DSA · Hub", (bySys["VisTA FIS"] || 0).toLocaleString() + " values"],
    ["Credit Tech", "stage 2, top-20 borrowers", "DSA · Hub", (bySys["Credit Tech"] || 0).toLocaleString() + " values"],
    ["Compliance monitoring", "reserve deficiency, late reports", "FSD · Hub", (bySys["Compliance monitoring"] || 0).toLocaleString() + " values"],
    ["IDEA", "atypical account movements", "DSA", n("Signal", (s) => s.source === "idea") + " alerts"],
    ["SFI Pulse", "news by risk type and sentiment", "DSA", n("NewsItem") + " items → " + n("Signal", (s) => s.source === "sfi_pulse") + " clusters"],
    ["Peer statistics", "median, p25, p75 per peer group", "DSA", "Unavailable in this authorized reference view"],
    ["Impact rating", "SAFr impact, four factors", "DSA · today sent by email", n("ImpactRating") + " ratings"],
    ["Institution registry", "banks, groups, departments", "FSS", `${n("Institution")} banks · ${n("FinancialGroup")} groups`],
  ];

  const handoffs = Object.entries(DB.model.entities)
    .filter(([, e]) => /today:|replaces|internal lifecycle/.test(e.system_of_record))
    .map(([en, e]) => {
      const m = /\((?:today: |replaces )?([^)]*)\)/.exec(e.system_of_record);
      const today = { "internal lifecycle": "email and Excel trackers (annex 1)" }[m?.[1]] || (m ? m[1] : e.system_of_record);
      return [en, today, e.purpose, Object.keys(e.used_by).filter((k) => e.used_by[k].includes("W"))];
    });

  const html = `
    <h1>One place for supervisory work, on top of the systems BSP already runs</h1>
    <p class="sub">The DSP does not replace DSA's pipelines, the Hub tools or SFI Pulse. It reads what they publish, with source and date on every value, and becomes the record for the supervisory work that today lives in OneNote, ROAM, email and Word. Every number below is counted from the dataset. <span class="src">RM para 36, 40, 49, 60; solution map</span></p>

    <div class="cols3">
      <div class="panel lane"><h2>Already there, read as published</h2>
        ${sources.map(([name, what, owner, count]) => `<div class="sys-row"><div><b>${esc(name)}</b> <small>${esc(what)} · ${esc(owner)}</small></div><div class="n">${esc(count)}</div></div>`).join("")}</div>
      <div class="stack">
        <div class="panel" style="text-align:center"><h2>Integration layer</h2>
          <p class="small" style="margin:0 0 8px">Historical synthetic source data. Every value arrives with <b>source, date and version</b>. The DSP never edits DSA data; definitions and thresholds come from the governed library.</p>
          <div class="kpis" style="grid-template-columns:1fr 1fr">
            <div class="kpi"><div class="v">${latency.toFixed(0)} h</div><div class="l">median submission → visible</div><div class="m">target: one day (CS 13)</div></div>
            <div class="kpi"><div class="v">${n("IndicatorDefinition", (d) => d.status === "approved")}</div><div class="l">governed indicators</div><div class="m">${n("ThresholdRule", (r) => r.status === "approved")} rules in force</div></div>
          </div>
          <p class="small muted" style="margin:10px 0 0">${link("/c1", "Indicator and threshold library →")}</p></div>
        <div class="panel fnd"><h2>Audit on every change</h2><p class="small" style="margin:0">Historical audit counts are unavailable in this reference view. Current persisted events record who changed a record, when and why. ${link("/m1", "See the trail in the management view →")}</p></div>
        <div class="panel"><h2>Around it: BSP's Microsoft 365</h2><p class="small" style="margin:0">SReP team sites keep the files, Teams channels carry the notices, Active Directory is the proposed enterprise identity source. This local demonstration uses scoped synthetic sessions. OneNote working papers are represented as records. ${n("Institution", (i) => i.srep_site_exists)} of ${n("Institution")} banks have a team site. ${link("/flow", "See it in the data flow →")}</p></div>
      </div>
      <div class="panel rec"><h2>Becomes the record: what moves off email, OneNote and Word</h2>
        ${handoffs.map(([en, today, purpose, screens]) => `<div class="handoff"><div><b>${esc(today)}</b><small>today</small></div><div class="arr">→</div><div><b>${esc(en)}</b> <small>${esc(purpose)} · ${screens.map((s) => link(`/${s.toLowerCase()}`, esc(SCREEN[s].short))).join(", ")}</small></div></div>`).join("")}</div>
    </div>

    <h2>What the sprint shows, screen by screen</h2>
    <div class="row tight">
      ${card("W1", "One view of a bank", "Impact rating, ratios, signals, directives, requests and the tickler on one page, each with its source and date, instead of SReP, the Hub, OneNote and email side by side.", "/w1/INS-0007")}
      ${card("W7", "Risk-area dashboard", "Indicator history against the rule of the day and the DSA peer distribution, with the submission behind each value.", "/w7/INS-0007/credit")}
      ${card("W3", "Signals queue", "Thresholds, IDEA, SFI Pulse and compliance monitoring in one queue; each ends in a recorded decision.", "/w3/new")}
      ${card("W2", "RAM working paper", "The RAM as structured cells prefilled from DSA values and examination findings, with overrides routed for approval.", "/w2/INS-0007")}
      ${card("W8", "AI signal summary", "A labelled draft that cites signals; nothing is saved until a supervisor approves.", "/w8")}
      ${card("", "The record", "Requests, evidence, findings, decisions and corrective actions linked to each other and to the RAM. Shown, not edited, in this sprint.", "/w6")}
    </div>
    <p class="muted small">${link("/flow", "The data flow, end to end →")} and ${link("/scenarios", "Available historical scenarios")}. Historical scenarios illustrate the intended workflows; current capabilities are listed in Demo settings.</p>`;
  return { html };
}

const card = (code, title, text, hash) => `<div class="panel" style="flex:1 1 280px"><h3 style="margin-top:0">${esc(title)}</h3><p class="small" style="margin:0 0 6px">${esc(text)}</p>${link(hash, "Open →", "small")}</div>`;

function median(a) { if (!a.length) return 0; const s = [...a].sort((x, y) => x - y); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; }
