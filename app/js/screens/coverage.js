import { rows } from "../data.js";
import { esc, link } from "../ui.js";

// Architecture coverage: the seven core DSP modules of the Strategy and
// Roadmap (RM para 68), plus the layers and areas around them, mapped to the
// functional areas of the revised architecture, to what this prototype shows,
// and to the roadmap phase. Separates the target architecture from what the
// sprint demonstrates. Functional-area names are the ones the FSS feedback
// uses; confirm them against the revised diagram.

const LIVE = "live", SHOWN = "shown", NOT = "not";
const MODULES = [
  {
    module: "Off-site supervision", area: "Analytics; Workflow and case management",
    caps: "Risk profiles and group views; indicators and threshold monitoring; qualitative SAFr rubrics; risk rating workflow; supervisory strategy selection",
    shows: [[LIVE, "/w1/INS-0007", "Bank view"], [LIVE, "/w7/INS-0007/credit", "Risk-area dashboard"], [LIVE, "/w3/new", "Signals queue"], [LIVE, "/w2/INS-0007", "RAM working paper"]],
    gaps: "Qualitative scoring rubrics; strategy selection beyond the signal decision",
    phase: "Phase 2: standardised off-site workflows, institution profiles, initial dashboards",
  },
  {
    module: "On-site supervision", area: "Workflow and case management",
    caps: "Scoping and planning templates; RFIs and evidence; findings and severity; report drafting and approval; hand-off back to off-site",
    shows: [[SHOWN, "/w4/INS-0007", "Requests and evidence"], [SHOWN, "/w5", "Findings (issue register)"]],
    gaps: "Scoping and planning templates; report drafting",
    phase: "Phase 2 for RFI and evidence tracking; Phase 3 for on-site examinations",
  },
  {
    module: "Supervisory actions and follow-up", area: "Workflow and case management",
    caps: "Issue register; decision register with rationale and approvals; CAP tracking to validated closure; reminders and escalation",
    shows: [[SHOWN, "/w6", "Decisions and CAPs"], [LIVE, "/w5", "Review queue"]],
    gaps: "Automated reminders and escalation triggers",
    phase: "Phase 3: issue and decision registers, CAP tracking",
  },
  {
    module: "Supervisory workflow and case management", area: "Workflow and case management",
    caps: "Routing, task assignment, deadlines; supervisory pipeline; status dashboards; replaces ROAM",
    shows: [[LIVE, "/w5", "Review queue, routed by role"], [SHOWN, "/m1", "Pipeline in the management view"], [LIVE, "/w1/INS-0011", "Teams notices"]],
    gaps: "Task assignment screen; licensing and approvals (row below)",
    phase: "Phase 2: core platform with workflow",
  },
  {
    module: "Supervisory configuration and master data", area: "Configuration layer",
    caps: "SAFr taxonomy; template library; indicator definitions, thresholds, peer groups; severity levels, workflow states, closure criteria; versioned methodology",
    shows: [[LIVE, "/c1/thresholds", "Indicator and threshold library: versioned changes"]],
    gaps: "Template library; workflow states and approval matrices as configuration; who approves each kind of change (to confirm)",
    phase: "Phase 1: traceability and version control; Phase 3: master data governance",
  },
  {
    module: "Analytics enablement", area: "Analytics",
    caps: "Supervisory dashboards and sector monitoring; thematic and horizontal views; cross-institution analytics",
    shows: [[SHOWN, "/m1", "Management view: sector heatmap"], [LIVE, "/w7/INS-0007/credit", "Peer distributions"]],
    gaps: "Thematic and horizontal views (cyber, AML, resilience, ESG)",
    phase: "Phase 2: initial dashboards; Phase 3 and 4: thematic and advanced analytics",
  },
  {
    module: "Governed AI enablement", area: "AI-enabled supervisory services (cross-cutting)",
    caps: "Drafting and editing support, summarisation, supervised search; labelling, audit, explainability, supervisor approval",
    shows: [[LIVE, "/w8", "AI signal summary with its use-case card"], [SHOWN, "/flow", "Shared AI strip in the cycle"]],
    gaps: "Drafting, editing and supervised search",
    phase: "AI phase 1: drafting, summarisation, search; expanded in roadmap Phase 4",
  },
];
const AROUND = [
  {
    module: "Data collection and integration", area: "Data collection and integration",
    caps: "API-first links to DSA pipelines, registries, documents, notifications, identity; source, date and version on every value",
    shows: [[SHOWN, "/flow", "Data flow and integration layer, step by step"]],
    gaps: "Real interfaces: keys, mechanism, cadence, lineage (CS 20)",
    phase: "Phase 2: integrations",
  },
  {
    module: "Foundation layer", area: "Foundation layer",
    caps: "Access control and roles, segregation of duties, audit, retention, integration monitoring, recovery",
    shows: [[LIVE, "/m1", "Audit trail"], [LIVE, "/w5", "Sign-in and preparer ≠ reviewer"]],
    gaps: "Retention, availability, performance and recovery: requirements, not demonstrable in a prototype",
    phase: "Phase 2: access control, audit",
  },
  {
    module: "BSFI Portal", area: "Interaction channel",
    caps: "Banks' one login for submissions, requests, responses and deadlines, linked to case records",
    shows: [[SHOWN, "/flow", "Drawn as planned on the data flow"]],
    gaps: "Which interfaces exist and which are planned",
    phase: "To confirm",
  },
  {
    module: "Resource management", area: "Workflow and case management",
    caps: "Workforce and workload analytics for planning and resource allocation",
    shows: [],
    gaps: "Not in the prototype or the data model",
    phase: "To confirm",
  },
  {
    module: "Licensing and regulatory approvals", area: "Workflow and case management",
    caps: "Defined stages, evidence, reviews, delegated authority, decisions and conditions; intake via data collection; application types and approval matrices in configuration",
    shows: [],
    gaps: () => `Not in the prototype; the data model has it only as an activity type (${rows("SupervisoryActivity", (a) => a.activity_type === "licensing_application").length} record)`,
    phase: "Retained in the target; phase to confirm separately",
  },
];

const TAG = { live: '<span class="badge b-green">historically interactive</span>', shown: '<span class="badge b-blue">shown</span>' };

export function view() {
  const rowHtml = (m) => `<tr>
    <td><b>${esc(m.module)}</b><div class="small muted">${esc(m.caps)}</div></td>
    <td class="small">${esc(m.area)}</td>
    <td class="small">${m.shows.length ? m.shows.map(([st, h, t]) => `<div>${TAG[st]} ${link(h, esc(t))}</div>`).join("") : '<span class="badge b-gray">target capability</span>'}</td>
    <td class="small muted">${esc(typeof m.gaps === "function" ? m.gaps() : m.gaps)}</td>
    <td class="small">${esc(m.phase)}</td></tr>`;
  const head = `<thead><tr><th>Module</th><th>Functional area</th><th>In this prototype</th><th>Not shown</th><th>Roadmap phase</th></tr></thead>`;
  const html = `
    <h1>Architecture coverage</h1>
    <p class="sub">The target architecture and what this sprint demonstrates are not the same thing. This maps the seven core DSP modules of the Strategy and Roadmap, and the layers around them, to the functional areas of the revised architecture, to the screens that show them here, and to the roadmap phase that delivers them. <span class="src">RM para 61, 68, 72-76; FSS feedback on the revised diagram</span></p>
    <p class="small"><span class="badge b-green">historically interactive</span> in the earlier prototype · <span class="badge b-blue">shown</span> historical record view · <span class="badge b-gray">target capability</span> target only</p>
    <h2>The seven core modules</h2>
    <div class="panel" style="overflow-x:auto;padding:4px 12px"><table class="cov">${head}<tbody>${MODULES.map(rowHtml).join("")}</tbody></table></div>
    <h2>Layers and areas around them</h2>
    <div class="panel" style="overflow-x:auto;padding:4px 12px"><table class="cov">${head}<tbody>${AROUND.map(rowHtml).join("")}</tbody></table></div>
    <p class="note">Functional-area names follow the FSS feedback; confirm them against the revised diagram before presenting. The roadmap gives phases for capabilities, not for each module, so a module can span phases. Resource management, licensing and the BSFI Portal have no phase in the roadmap summary.</p>`;
  return { html };
}
