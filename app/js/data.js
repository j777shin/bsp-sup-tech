// Mock integration layer over the synthetic JSON dataset.
// Reads are indexed lookups over the tables; writes mutate the in-memory
// tables and append an AuditEvent, as the data model requires for every
// user action. Nothing is persisted: reload the page to reset the demo.

export const DB = {
  meta: null, t: null, by: {}, currentUser: null, listeners: [],
};

export const AS_OF = "2026-12-14";
export const NOW = new Date("2026-12-14T09:00:00");

const PK = {
  Department: "department_id", User: "user_id", FinancialGroup: "group_id", Institution: "institution_id",
  PeerGroup: "peer_group_id", IndicatorDefinition: "indicator_id", ThresholdRule: "threshold_id", Submission: "submission_id",
  ValidationIssue: "validation_id", IndicatorValue: "value_id", PeerStatistic: "peer_stat_id", ImpactRating: "impact_rating_id",
  NewsItem: "news_id", Signal: "signal_id", SignalDecision: "decision_id", SupervisoryActivity: "activity_id",
  TicklerEntry: "entry_id", SignificantActivity: "sig_activity_id", RiskAssessment: "ram_id", RAMCell: "cell_id",
  SupportAssessment: "support_id", Override: "override_id", ReviewTask: "review_id", InformationRequest: "rfi_id",
  EvidenceItem: "evidence_id", Finding: "finding_id", SupervisoryDecision: "sup_decision_id", CorrectiveAction: "cap_item_id",
  AISummary: "summary_id", AISummaryItem: "item_id", AuditEvent: "event_id",
};
const PREFIX = {
  SIG: "Signal", DEC: "SignalDecision", TIC: "TicklerEntry", OVR: "Override", REV: "ReviewTask", RFI: "InformationRequest",
  EVD: "EvidenceItem", FND: "Finding", SDC: "SupervisoryDecision", CAP: "CorrectiveAction", AUD: "AuditEvent", THR: "ThresholdRule",
  IND: "IndicatorDefinition", NEWS: "NewsItem", IV: "IndicatorValue", SUB: "Submission", ACT: "SupervisoryActivity", RAM: "RiskAssessment",
  CELL: "RAMCell", SUP: "SupportAssessment", AIS: "AISummary", INS: "Institution", USR: "User", IMP: "ImpactRating",
};

export async function load(url = "../synthetic/output/dsp_synthetic_data.json") {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Could not load ${url}: ${res.status}`);
  const doc = await res.json();
  DB.meta = doc.meta;
  DB.model = doc.model;
  DB.t = doc.tables;
  for (const [en, rows] of Object.entries(DB.t)) {
    const m = new Map();
    for (const r of rows) m.set(r[PK[en]], r);
    DB.by[en] = m;
  }
  buildIndexes();
  DB.currentUser = DB.by.User.get("USR-LSANTOS");
}

function buildIndexes() {
  // latest indicator value per (institution, code) and full series
  DB.series = new Map();
  for (const r of DB.t.IndicatorValue) {
    const k = r.institution_id + "|" + indCode(r.indicator_id);
    if (!DB.series.has(k)) DB.series.set(k, []);
    DB.series.get(k).push(r);
  }
  for (const arr of DB.series.values()) arr.sort((a, b) => a.reference_period.localeCompare(b.reference_period));
  DB.indByCode = new Map();
  for (const d of DB.t.IndicatorDefinition) {
    if (d.status === "approved" && !DB.indByCode.has(d.code)) DB.indByCode.set(d.code, d);
  }
  DB.peerStats = new Map();
  for (const p of DB.t.PeerStatistic) DB.peerStats.set(p.peer_group_id + "|" + indCode(p.indicator_id) + "|" + p.reference_period, p);
  DB.nextIds = {};
  for (const [pre, en] of Object.entries(PREFIX)) {
    let max = 0, width = 5;
    for (const id of DB.by[en].keys()) {
      const m = /^([A-Z]+)-(\d+)$/.exec(id);
      if (m && m[1] === pre) { max = Math.max(max, +m[2]); width = m[2].length; }
    }
    DB.nextIds[pre] = { n: max, width };
  }
}

// ------------------------------------------------------------ read helpers
export const get = (en, id) => (id ? DB.by[en].get(id) : null);
export const rows = (en, pred) => (pred ? DB.t[en].filter(pred) : DB.t[en]);
export const entityOf = (id) => PREFIX[String(id).split("-")[0]];
export const indCode = (indicatorId) => indicatorId.slice(4).replace(/-v\d+$/, "");
export const ind = (code) => DB.indByCode.get(code);
export const series = (instId, code) => DB.series.get(instId + "|" + code) || [];
export const latest = (instId, code) => { const s = series(instId, code); return s.length ? s[s.length - 1] : null; };
export const peerStat = (peerId, code, period) => DB.peerStats.get(peerId + "|" + code + "|" + period);
export const userName = (id) => (get("User", id) || {}).display_name || (id ? id : "—");
export const instName = (id) => (get("Institution", id) || {}).name || id;

export function tierApplies(indicatorRow, inst) {
  const rank = { light: 0, standard: 1, full: 2 };
  return rank[inst.proportionality_tier] >= rank[indicatorRow.min_proportionality_tier];
}

export function fmtValue(v, unit) {
  if (v == null) return "—";
  if (unit === "%") return (v * 100).toFixed(1) + "%";
  if (unit === "pp") return (v * 100).toFixed(1) + " pp";
  if (unit === "days") return `${Math.round(v)} d`;
  if (unit === "count") return `${Math.round(v)}`;
  return String(v);
}
export const fmtDate = (s) => (s ? s.slice(0, 10) : "—");
export const fmtDT = (s) => (s ? s.slice(0, 16).replace("T", " ") : "—");
export const dayDiff = (a, b) => Math.round((new Date(a.slice(0, 10)) - new Date(b.slice(0, 10))) / 86400000);
export const ageDays = (s) => dayDiff(AS_OF, s);
export const daysLeft = (s) => dayDiff(s, AS_OF);
export const label = (s) => (s == null ? "—" : String(s).replace(/_/g, " "));
export const periodLabel = (d) => {
  const [y, m] = d.split("-");
  return `${y}Q${Math.ceil(+m / 3)}`;
};
export const activeThresholds = (code) => rows("ThresholdRule", (r) => indCode(r.indicator_id) === code && r.status === "approved" && !r.effective_to);

export function statusOf(indRow, v, rule) {
  if (!rule) return "no_threshold";
  const { watch_value: w, breach_value: b } = rule;
  if (indRow.direction === "lower_is_worse") return v <= b ? "breach" : v <= w ? "watch" : "within_range";
  return v >= b ? "breach" : v >= w ? "watch" : "within_range";
}

// SAFr roll-up placeholders (same as the generator; gaps to confirm with BSP)
export const INH = ["low", "moderate", "above_average", "high"];
export const QRM = ["strong", "acceptable", "needs_improvement", "weak"];
export const COMPOSITE = ["strong", "adequate", "needs_improvement", "weak", "critical"];
const NET_MATRIX = [[0, 0, 1, 1], [0, 1, 1, 2], [1, 2, 2, 3], [2, 3, 3, 3]];
const COMPOSITE_MATRIX = [[0, 0, 1, 2], [1, 1, 2, 3], [1, 2, 3, 3], [2, 3, 3, 4]];
export const netRisk = (inh, qrm) => INH[NET_MATRIX[INH.indexOf(inh)][QRM.indexOf(qrm)]];
const roundTieBetter = (x) => Math.ceil(x - 0.5);

export function rollUp(ramId) {
  const cells = rows("RAMCell", (c) => c.ram_id === ramId && c.net_risk);
  const byAct = new Map();
  for (const c of cells) {
    const a = byAct.get(c.sig_activity_id) || [];
    a.push(INH.indexOf(c.net_risk));
    byAct.set(c.sig_activity_id, a);
  }
  let num = 0, den = 0;
  for (const [sa, nets] of byAct) {
    const m = get("SignificantActivity", sa).materiality;
    num += (Math.max(...nets) + 1) * m; den += m;
  }
  const overall = den ? INH[roundTieBetter(num / den) - 1] : null;
  const sup = rows("SupportAssessment", (s) => s.ram_id === ramId);
  const supportIdx = sup.length ? roundTieBetter(sup.reduce((a, s) => a + QRM.indexOf(s.rating) + 1, 0) / sup.length) - 1 : null;
  const support = supportIdx != null ? QRM[supportIdx] : null;
  const composite = overall && support ? COMPOSITE[COMPOSITE_MATRIX[INH.indexOf(overall)][supportIdx]] : null;
  return { overall, support, composite };
}

// ------------------------------------------------------------ write API
export function newId(prefix) {
  const c = DB.nextIds[prefix];
  c.n += 1;
  return `${prefix}-${String(c.n).padStart(c.width, "0")}`;
}
export const nowStr = () => {
  // demo clock: prototype "today" with the real wall-clock time of day
  const d = new Date();
  return `${AS_OF}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

export function insert(en, row) {
  DB.t[en].push(row);
  DB.by[en].set(row[PK[en]], row);
  if (en === "IndicatorValue") buildIndexes();
  return row;
}

export function audit(action, objectType, objectId, { before = null, after = null, reason = null, version = null, actorType = "user" } = {}) {
  const ev = {
    event_id: newId("AUD"), occurred_at: nowStr() + ":00", actor_type: actorType,
    actor_user_id: actorType === "user" ? DB.currentUser.user_id : null, action, object_type: objectType, object_id: objectId,
    object_version: version, before, after, reason,
  };
  insert("AuditEvent", ev);
  return ev;
}

export function update(en, id, patch, action = "update", reason = null) {
  const row = get(en, id);
  const before = {}, after = {};
  for (const [k, v] of Object.entries(patch)) {
    if (row[k] !== v) { before[k] = row[k]; after[k] = v; row[k] = v; }
  }
  audit(action, en, id, { before, after, reason, version: row.version ?? null });
  notify();
  return row;
}

export function notify() { for (const fn of DB.listeners) fn(); }
export function onChange(fn) { DB.listeners.push(fn); }

// Which systems feed a screen, from the data model's component map and the
// source systems on the indicator values. "today" is the system of record the
// data model says the work product lives in before the DSP.
export function screenSources(code) {
  const ents = Object.entries(DB.model.entities).filter(([, e]) => e.used_by[code]);
  const parse = (sor) => { const m = /^(.*?)\s*\((today:|replaces|internal|evidence|issue|CAP|AI|replaces ROAM)?\s*([^)]*)\)/.exec(sor); return m ? { owner: m[1].trim(), today: (m[2] ? m[2] + " " : "") + m[3] } : { owner: sor, today: null }; };
  const reads = ents.filter(([, e]) => e.layer !== "Supervisory record" && e.layer !== "AI services" && e.layer !== "Foundation")
    .map(([en, e]) => ({ entity: en, layer: e.layer, ...parse(e.system_of_record), access: e.used_by[code] }));
  const writes = ents.filter(([, e]) => e.layer === "Supervisory record" || e.layer === "AI services")
    .map(([en, e]) => ({ entity: en, layer: e.layer, ...parse(e.system_of_record), access: e.used_by[code] }));
  const systems = [...new Set(rows("IndicatorValue").map((v) => v.source_system))];
  return { reads, writes, systems };
}

// pending review tasks for the current user (drives the nav badge and W5/W6 queues)
export const myReviews = () => rows("ReviewTask", (r) => r.status === "pending" && r.reviewer_user_id === DB.currentUser.user_id);
