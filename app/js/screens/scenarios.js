import { DB, rows, get, latest, fmtValue, ageDays, label, userName, fmtDate } from "../data.js";
import { esc, link, badge, code, select, SCREEN, plainCodes } from "../ui.js";

// The eight demo scenarios from the data model, one at a time: pick one from
// the dropdown, read its storyline, check what the dataset holds for it now,
// then open the screens in order to walk it.
const TITLE = {
  S1: "the full walkthrough",
  S2: "an IDEA alert in the queue",
  S3: "a cluster of negative news",
  S4: "a late report, escalated",
  S5: "liquidity drifting down",
  S6: "the control case and the group view",
  S7: "proportionality for a small bank",
  S8: "an override to approve and overdue CAPs",
};
// The six vendor demonstration scenarios and what BSP looks for (CS slide 42).
const VENDOR = {
  1: ["A bank's submission arrives and the baseline dashboard updates", "Within the agreed latency; every number with its source and date"],
  2: ["A threshold breach appears in the signals queue and the supervisor decides", "A recorded decision with a reason, dismissals included; the escalation register updates"],
  3: ["The supervisor overrides the SAFr baseline rating", "Rationale, evidence and approver required; the audit log shows who, when and why"],
  4: ["A DSA analyst adds an indicator and a threshold", "Done by configuration, approved, with version history; no code"],
  5: ["An AI summary drafts the week's signals for one bank", "Labelled as AI, sources shown, approved or rejected by the supervisor, logged"],
  6: ["An examiner who has never seen the platform runs scenario 2", "Completed without help or a manual"],
};
const TESTS = { S1: [1, 2, 3, 5], S2: [2], S3: [2], S4: [2], S5: [2], S6: [1], S7: [], S8: [3] };
const bankName = (s) => get("Institution", s.institution_id)?.name || s.institution;

export function view(params) {
  const seeds = DB.model.scenario_seeds;
  const i = Math.max(0, seeds.findIndex((s) => s.id === params[0]));
  const s = seeds[i];
  const prev = seeds[i - 1], next = seeds[i + 1];
  const html = `
    <h1>Demo scenarios</h1>
    <p class="sub">${seeds.length} authorized historical ${seeds.length === 1 ? "storyline" : "storylines"}. Pick a scenario to inspect its synthetic source context and related screens. <span class="src">Data model v0.1, Volumes and seeds</span></p>
    <div class="toolbar scen-bar">
      <label>Scenario ${select("scen", seeds.map((x) => [x.id, `${bankName(x)}: ${TITLE[x.id] || ""}`]), s.id)}</label>
      <span class="spacer"></span>
      ${prev ? `<a class="btn" href="#/scenarios/${prev.id}">← Previous</a>` : ""}
      ${next ? `<a class="btn" href="#/scenarios/${next.id}">Next →</a>` : ""}
      <span class="muted small">${i + 1} of ${seeds.length}</span>
    </div>
    ${detail(s)}`;
  const after = (root) => { root.querySelector("select[name=scen]").onchange = (e) => { location.hash = `/scenarios/${e.target.value}`; }; };
  return { html, after };
}

function detail(s) {
  const iid = s.institution_id;
  const inst = get("Institution", iid);
  const open = rows("Signal", (x) => x.institution_id === iid && (x.status === "new" || x.status === "in_review"));
  const facts = [], steps = [];
  const val = (c) => { const v = latest(iid, c); const d = DB.indByCode.get(c); return v ? `${esc(d.name)} <b>${fmtValue(v.value, d.unit)}</b> ${badge(v.threshold_status)}` : null; };
  const sigLine = (x) => `${badge(x.source)} ${esc(x.title)}, ${label(x.status)}, ${ageDays(x.detected_at)} days old`;
  // steps: [hash, screen, what to show there]
  switch (s.id) {
    case "S1": {
      facts.push(...["CAR", "LCR", "ROA", "NPL_RATIO", "STAGE2_SHARE", "TOP20_BORROWERS", "LOAN_GROWTH_YOY"].map(val).filter(Boolean));
      facts.push(...open.map(sigLine));
      const ram = rows("RiskAssessment", (r) => r.institution_id === iid)[0];
      facts.push(`RAM ${badge(ram.status)} v${ram.version}, support ${badge(ram.institutional_support)}, composite ${badge(ram.composite_final)}`);
      facts.push(`${rows("SupervisoryDecision", (d) => d.institution_id === iid && d.status === "outstanding").length} outstanding directives, next exam ${esc(inst.next_exam_quarter)}`);
      steps.push([`/w1/${iid}`, "W1", "The bank on one page; impact Medium published 12 Dec by DSA"],
        [`/w3/new`, "W3", "Three open signals (threshold, SFI Pulse, IDEA); record the decision on the NPL breach"],
        [`/w7/${iid}/credit`, "W7", "NPL and stage 2 history against the Sub Sector II rule and thrift peers"],
        [`/w2/${iid}?cell=CELL-0007-SME-CR`, "W2", "SME lending × credit, net high, linked to two findings; propose an override"],
        [`/w8?s=AIS-0007-2026W50`, "W8", "This morning's AI draft citing the three signals; approve it into the tickler"]);
      break;
    }
    case "S2": case "S3": case "S4": case "S5":
      facts.push(...open.map(sigLine));
      if (s.id === "S5") facts.push(val("LIQ_ASSETS_DEPOSITS"));
      if (s.id === "S4") facts.push(`${rows("Submission", (x) => x.institution_id === iid && x.submitted_at > x.due_at && x.reference_period >= "2026-01-01").length} late reports in 2026`);
      steps.push([`/w3/${open[0]?.status || "new"}?sig=${open[0]?.signal_id || ""}`, "W3", "The queue row and its evidence"]);
      if (s.id === "S5") steps.push([`/w7/${iid}/liquidity`, "W7", "Liquid assets to deposits falling for nine months"]);
      if (s.id === "S4") steps.push([`/m1`, "M1", "Late prudential reports across the sector"]);
      break;
    case "S6": {
      const imp = rows("ImpactRating", (r) => r.institution_id === iid).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0];
      facts.push(`Impact ${badge(imp.rating)}, ${open.length} open signals, ${rows("IndicatorValue", (v) => v.institution_id === iid && v.threshold_status !== "within_range").length} values outside range`);
      facts.push(`Group ${esc(get("FinancialGroup", inst.group_id).name)}: ${rows("Institution", (b) => b.group_id === inst.group_id).length} banks; RAM at pilot size, ${rows("RAMCell", (c) => c.ram_id === "RAM-0001-2026").length} cells`);
      steps.push([`/w1/${iid}`, "W1", "The control case and the group view"], [`/w2/${iid}`, "W2", "The 36-activity RAM (CS 30 pilot size)"]);
      break;
    }
    case "S7": {
      const applied = rows("IndicatorDefinition", (d) => d.status === "approved" && ["light"].includes(d.min_proportionality_tier)).length;
      facts.push(`Tier ${badge(inst.proportionality_tier)}: ${applied} indicators apply, ${rows("SignificantActivity", (a) => a.institution_id === iid).length} significant activities, ${rows("RAMCell", (c) => c.ram_id === `RAM-${iid.slice(4)}-2026`).length} RAM cells`);
      steps.push([`/w1/${iid}`, "W1", "Fewer core tiles"], [`/w7/${iid}/credit`, "W7", "Indicators switched off by proportionality are listed"], [`/w2/${iid}`, "W2", "The short RAM"]);
      break;
    }
    case "S8": {
      const o = rows("Override", (x) => x.approval_status === "pending" && get("RiskAssessment", x.ram_id).institution_id === iid)[0];
      if (o) facts.push(`Override ${code(o.override_id)} ${badge(o.baseline_rating)} → ${badge(o.proposed_rating)} pending with ${esc(userName(o.approver_user_id))}`);
      else facts.push("No override pending: it has been decided in this session");
      for (const c of rows("CorrectiveAction", (c) => c.institution_id === iid)) facts.push(`${badge(c.status)} ${esc(c.action)}, due ${fmtDate(c.target_date)}`);
      steps.push([`/w5`, "W5", "Sign in as Teresa Villanueva: the override is in her review queue"], [`/w2/${iid}`, "W2", "The RAM in review"], [`/w6/${iid}`, "W6", "Two CAP items overdue, one closure awaiting validation"]);
      break;
    }
  }
  const story = s.storyline.split(/;\s+/);
  return `<div class="scen-view">
    <div class="panel scen-story">
      <h2>${esc(bankName(s))}</h2>
      <p class="muted small" style="margin:-4px 0 10px">${esc(label(inst.institution_type))}, Sub Sector ${esc(inst.sub_sector)}, tier ${esc(inst.proportionality_tier)}. ${link(`/w1/${iid}`, "Open the bank view")}</p>
      <p style="margin:0 0 10px"><b>Used for:</b> ${esc(plainCodes(s.used_for))}</p>
      <h3>Storyline</h3>
      ${story.length > 1 ? `<ul class="story-list">${story.map((x) => `<li>${esc(plainCodes(x))}</li>`).join("")}</ul>` : `<p style="margin:0">${esc(plainCodes(s.storyline))}</p>`}
      ${s.note ? `<p class="note">${esc(plainCodes(s.note))}</p>` : ""}
      ${accept(s)}
    </div>
    <div class="stack">
      <div class="panel scen-walk"><h2>Walk it</h2>
        <ol class="walk">${steps.map(([h, c, t]) => `<li><a href="#${h}"><b>${esc(SCREEN[c].name)}</b><span>${esc(t)}</span></a></li>`).join("")}</ol></div>
      <div class="panel"><h2>In the dataset now</h2>
        <div class="small">${facts.filter(Boolean).map((f) => `<div class="fact">${f}</div>`).join("")}</div></div>
    </div>
  </div>`;
}

// How to judge the scenario: what BSP looks for in the vendor scenarios it
// exercises, and the two questions from the FSS feedback, recorded in the
// Thursday feedback grid (works, does not work, missing, question; CS 50).
function accept(s) {
  const vs = TESTS[s.id] || [];
  return `<h3>How to judge it</h3>
    ${vs.length ? `<table class="accept"><thead><tr><th>Vendor scenario</th><th>BSP looks for</th></tr></thead><tbody>${vs.map((k) => `<tr><td><b>${k}.</b> ${esc(VENDOR[k][0])}</td><td>${esc(VENDOR[k][1])}</td></tr>`).join("")}</tbody></table>`
      : '<p class="small muted" style="margin:0 0 6px">No vendor scenario: this is the Day 2 proportionality rerun for a rural bank.</p>'}
    ${s.id === "S1" ? `<p class="small muted" style="margin:4px 0 0">Vendor scenario 4 runs on the ${link("/c1/thresholds?code=CAR", "indicator and threshold library")}; scenario 6 has a new examiner rerun scenario 2.</p>` : ""}
    <div class="questions"><b>Ask the table, for each step</b>
      <span>Does it improve supervision?</span><span>Does it make the work easier?</span>
      <small>Record each answer as works, does not work, missing or question, against the feature it tests.</small></div>`;
}
