import { DB, rows, get, latest, fmtValue, ageDays, label, userName, fmtDate } from "../data.js";
import { esc, link, badge, code } from "../ui.js";

// The eight demo scenarios from the data model, each with the live facts the
// dataset holds for it and the screens to open, in order, to walk it.
export function view() {
  const seeds = DB.model.scenario_seeds;
  const html = `
    <h1>Demo scenarios</h1>
    <p class="sub">Eight storylines hard-wired into the synthetic data. S1 carries the wireframes and vendor scenarios 1, 2, 3 and 5; the others seed the queue rows, the group view, the proportionality rerun and the review queue. Each card lists what the dataset holds today and the screens to open. <span class="src">Data model v0.1 · Volumes and seeds</span></p>
    <div class="row">${seeds.map(cardFor).join("")}</div>`;
  return { html };
}

function cardFor(s) {
  const iid = s.institution_id;
  const inst = get("Institution", iid);
  const open = rows("Signal", (x) => x.institution_id === iid && (x.status === "new" || x.status === "in_review"));
  const facts = [], steps = [];
  const val = (c) => { const v = latest(iid, c); const d = DB.indByCode.get(c); return v ? `${esc(d.name)} <b>${fmtValue(v.value, d.unit)}</b> ${badge(v.threshold_status)}` : null; };
  const sigLine = (x) => `${badge(x.source)} ${esc(x.title)} · ${badge(x.status)} · ${ageDays(x.detected_at)} d`;
  switch (s.id) {
    case "S1": {
      facts.push(...["CAR", "LCR", "ROA", "NPL_RATIO", "STAGE2_SHARE", "TOP20_BORROWERS", "LOAN_GROWTH_YOY"].map(val).filter(Boolean));
      facts.push(...open.map(sigLine));
      const ram = rows("RiskAssessment", (r) => r.institution_id === iid)[0];
      facts.push(`RAM ${badge(ram.status)} v${ram.version} · support ${badge(ram.institutional_support)} · composite ${badge(ram.composite_final)}`);
      facts.push(`${rows("SupervisoryDecision", (d) => d.institution_id === iid && d.status === "outstanding").length} outstanding directives · next exam ${esc(inst.next_exam_quarter)}`);
      steps.push([`/w1/${iid}`, "W1: the bank on one page, impact Medium published 12 Dec by DSA"], [`/w3/new`, "W3: three open signals (threshold, SFI Pulse, IDEA); record the decision on the NPL breach"],
        [`/w7/${iid}/credit`, "W7: NPL and stage 2 history against the Sub Sector II rule and thrift peers"], [`/w2/${iid}?cell=CELL-0007-SME-CR`, "W2: SME lending × credit, net high, linked to two findings; propose an override"],
        [`/w8?s=AIS-0007-2026W50`, "W8: this morning's AI draft citing the three signals; approve it into the tickler"]);
      break;
    }
    case "S2": case "S3": case "S4": case "S5":
      facts.push(...open.map(sigLine));
      if (s.id === "S5") facts.push(val("LIQ_ASSETS_DEPOSITS"));
      if (s.id === "S4") facts.push(`${rows("Submission", (x) => x.institution_id === iid && x.submitted_at > x.due_at && x.reference_period >= "2026-01-01").length} late reports in 2026`);
      steps.push([`/w3/${open[0]?.status || "new"}?sig=${open[0]?.signal_id || ""}`, "W3: the queue row and its evidence"]);
      if (s.id === "S5") steps.push([`/w7/${iid}/liquidity`, "W7: liquid assets to deposits falling for nine months"]);
      if (s.id === "S4") steps.push([`/m1`, "M1: late prudential reports"]);
      break;
    case "S6": {
      const imp = rows("ImpactRating", (r) => r.institution_id === iid).sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0];
      facts.push(`Impact ${badge(imp.rating)} · ${open.length} open signals · ${rows("IndicatorValue", (v) => v.institution_id === iid && v.threshold_status !== "within_range").length} values outside range`);
      facts.push(`Group ${esc(get("FinancialGroup", inst.group_id).name)} · ${rows("Institution", (b) => b.group_id === inst.group_id).length} banks · RAM at pilot size: ${rows("RAMCell", (c) => c.ram_id === "RAM-0001-2026").length} cells`);
      steps.push([`/w1/${iid}`, "W1: the control case and the group view"], [`/w2/${iid}`, "W2: the 36-activity RAM (CS 30 pilot size)"]);
      break;
    }
    case "S7": {
      const applied = rows("IndicatorDefinition", (d) => d.status === "approved" && ["light"].includes(d.min_proportionality_tier)).length;
      facts.push(`Tier ${badge(inst.proportionality_tier)} · ${applied} indicators apply · ${rows("SignificantActivity", (a) => a.institution_id === iid).length} significant activities · ${rows("RAMCell", (c) => c.ram_id === `RAM-${iid.slice(4)}-2026`).length} cells`);
      steps.push([`/w1/${iid}`, "W1: fewer core tiles"], [`/w7/${iid}/credit`, "W7: indicators switched off by proportionality are listed"], [`/w2/${iid}`, "W2: the short RAM"]);
      break;
    }
    case "S8": {
      const o = rows("Override", (x) => x.approval_status === "pending" && get("RiskAssessment", x.ram_id).institution_id === iid)[0];
      if (o) facts.push(`Override ${code(o.override_id)} ${badge(o.baseline_rating)} → ${badge(o.proposed_rating)} pending with ${esc(userName(o.approver_user_id))}`);
      const caps = rows("CorrectiveAction", (c) => c.institution_id === iid);
      facts.push(caps.map((c) => `${badge(c.status)} ${esc(c.action)} · ${fmtDate(c.target_date)}`).join("<br>"));
      steps.push([`/w5`, "W5 as Teresa Villanueva: the override in her review queue"], [`/w2/${iid}`, "W2: the RAM in review"], [`/w6/${iid}`, "W6: two CAP items overdue, one closure awaiting validation"]);
      break;
    }
  }
  return `<div class="scen" style="flex:1 1 440px">
    <h3><code>${esc(s.id)}</code>${esc(s.institution)} <span class="muted small" style="font-weight:400">${esc(s.institution_id)} · ${esc(label(inst.institution_type))}, tier ${esc(inst.proportionality_tier)}</span></h3>
    <div class="story"><b>Used for:</b> ${esc(s.used_for)}</div>
    <div class="story" style="margin-top:4px"><b>Storyline:</b> ${esc(s.storyline)}</div>
    ${s.note ? `<div class="note">${esc(s.note)}</div>` : ""}
    <h4 style="margin:10px 0 4px;font-size:12px;color:var(--ink-3)">In the dataset now</h4>
    <div class="small">${facts.map((f) => `<div style="padding:2px 0">${f}</div>`).join("")}</div>
    <h4 style="margin:10px 0 2px;font-size:12px;color:var(--ink-3)">Walk it</h4>
    <ol class="steps">${steps.map(([h, t]) => `<li>${link(h, esc(t))}</li>`).join("")}</ol>
  </div>`;
}
