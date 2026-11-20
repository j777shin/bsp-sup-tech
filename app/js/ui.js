import { label, fmtValue, screenSources, DB } from "./data.js";

// Screen names shown to users. The data model's codes (W1-W8, C1, M1) stay
// internal: routes and the component map use them, the screens never show them.
export const SCREEN = {
  W1: { name: "One view of a bank", short: "Bank view" },
  W7: { name: "Risk-area dashboard", short: "Risk areas" },
  W3: { name: "Signals queue", short: "Signals" },
  W2: { name: "RAM working paper", short: "RAM" },
  W8: { name: "AI signal summary", short: "AI summary" },
  W4: { name: "Requests and evidence", short: "Requests" },
  W5: { name: "Findings and review", short: "Findings" },
  W6: { name: "Decisions and CAPs", short: "Decisions" },
  C1: { name: "Indicator and threshold library", short: "Library" },
  M1: { name: "Management view", short: "Management" },
};
// Replace codes inside text that comes from the data model ("W3 queue row").
export const plainCodes = (s) => String(s ?? "").replace(/\b(W[1-8]|C1|M1)\b/g, (c) => SCREEN[c].name);

// The strip under each screen title: where the data on this screen comes from
// (existing systems, read only) and what the DSP becomes the record for (and
// where that work lives today). All text comes from the data model.
export function sourceStrip(code, { systems = [] } = {}) {
  const s = screenSources(code);
  const sys = systems.length ? systems : [];
  const readChips = [
    ...sys.map((x) => `<span class="chip src">${esc(x)}</span>`),
    ...s.reads.map((r) => `<span class="chip src" title="${esc(r.entity)} · ${esc(r.layer)}">${esc(r.entity)} <small>${esc(r.owner)}</small></span>`),
  ];
  const writeChips = s.writes.map((w) => `<span class="chip ${w.access.includes("W") ? "rec" : "rec ro"}" title="${esc(w.layer)}">${esc(w.entity)}${w.today ? ` <small>${esc(w.today)}</small>` : ""}</span>`);
  return `<div class="strip">
    <div><span class="strip-l">Brought together from</span>${readChips.join("") || '<span class="muted small">—</span>'}</div>
    ${writeChips.length ? `<div><span class="strip-l">${s.writes.some((w) => w.access.includes("W")) ? "Recorded here" : "Shown from the record"}</span>${writeChips.join("")}</div>` : ""}
  </div>`;
}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const BADGE = {
  // threshold / severity
  within_range: "green", watch: "amber", breach: "red", no_threshold: "gray",
  low: "green", medium: "amber", high: "red", critical: "red",
  // workflow
  new: "blue", in_review: "amber", decided: "green", escalated: "red",
  draft: "gray", returned: "amber", approved: "green", final: "navy", in_approval: "amber", retired: "gray",
  pending: "amber", rejected: "red", issued: "green", outstanding: "amber", closed: "navy",
  open: "blue", in_progress: "blue", overdue: "red", claimed_closed: "amber", validated_closed: "green", closure_rejected: "red",
  sent: "blue", partially_received: "amber", received: "green", cancelled: "gray",
  planned: "gray", completed: "green",
  received_sub: "blue", validating: "amber", accepted: "green", accepted_with_warnings: "amber",
  draft_unreviewed: "purple", edited_and_approved: "green",
  error: "red", warning: "amber",
  // ratings
  moderate: "amber", above_average: "red", strong: "green", acceptable: "green", needs_improvement: "amber", weak: "red", adequate: "green",
  very_high: "red",
  // misc
  yes: "green", partly: "amber", no: "gray", full: "navy", standard: "blue", light: "gray",
  threshold: "blue", idea: "purple", sfi_pulse: "purple", compliance_monitoring: "amber", supervisor_manual: "gray",
  user: "blue", system: "gray", ai: "purple",
};
export const badge = (v, cls) => (v == null || v === "" ? '<span class="muted">—</span>' : `<span class="badge b-${cls || BADGE[v] || "gray"}">${esc(label(v))}</span>`);
export const code = (s) => `<span class="mono">${esc(s)}</span>`;

export function table(cols, data, { rowAttrs = () => "", empty = "Nothing to show." } = {}) {
  if (!data.length) return `<p class="empty">${esc(empty)}</p>`;
  const head = cols.map((c) => `<th class="${c.num ? "num" : ""}">${esc(c.h)}</th>`).join("");
  const body = data.map((r) => `<tr ${rowAttrs(r)}>${cols.map((c) => `<td class="${c.num ? "num" : ""} ${c.cls || ""}">${c.f(r)}</td>`).join("")}</tr>`).join("");
  return `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
}

export function kpi(v, l, m = "", cls = "") {
  return `<div class="kpi ${cls}"><div class="v">${v}</div><div class="l">${esc(l)}</div>${m ? `<div class="m">${esc(m)}</div>` : ""}</div>`;
}

export function dl(pairs) {
  return `<dl class="dl">${pairs.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>`;
}

// small line chart of an indicator series with watch / breach bands
export function sparkline(vals, indRow, rule, { w = 240, h = 46 } = {}) {
  if (!vals.length) return "";
  const ys = vals.map((v) => v.value);
  const extra = rule ? [rule.watch_value, rule.breach_value] : [];
  let lo = Math.min(...ys, ...extra), hi = Math.max(...ys, ...extra);
  if (hi === lo) { hi += 1; lo -= 1; }
  const pad = (hi - lo) * 0.1; lo -= pad; hi += pad;
  const X = (i) => (vals.length === 1 ? w / 2 : 4 + (i * (w - 8)) / (vals.length - 1));
  const Y = (v) => h - 4 - ((v - lo) * (h - 8)) / (hi - lo);
  let bands = "";
  if (rule) {
    const worseUp = indRow.direction !== "lower_is_worse";
    const yb = Y(rule.breach_value), yw = Y(rule.watch_value);
    bands += worseUp
      ? `<rect x="0" y="0" width="${w}" height="${yb}" fill="#fbe4e2"/><rect x="0" y="${yb}" width="${w}" height="${Math.max(0, yw - yb)}" fill="#fff3d6"/>`
      : `<rect x="0" y="${yb}" width="${w}" height="${h - yb}" fill="#fbe4e2"/><rect x="0" y="${yw}" width="${w}" height="${Math.max(0, yb - yw)}" fill="#fff3d6"/>`;
  }
  const pts = ys.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
  const last = vals[vals.length - 1];
  const title = vals.map((v) => `${v.reference_period}: ${fmtValue(v.value, indRow.unit)}`).join("\n");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><title>${esc(title)}</title>${bands}
    <polyline points="${pts}" fill="none" stroke="#1f3a5f" stroke-width="1.5" vector-effect="non-scaling-stroke"/>
    <circle cx="${X(ys.length - 1).toFixed(1)}" cy="${Y(last.value).toFixed(1)}" r="2.5" fill="#1f3a5f"/></svg>`;
}

export function toast(msg) {
  const el = document.createElement("div");
  el.className = "toast"; el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 2600);
}

export const select = (name, options, value, { blank = null } = {}) =>
  `<select name="${name}">${blank ? `<option value="">${esc(blank)}</option>` : ""}${options.map((o) => {
    const [v, l] = Array.isArray(o) ? o : [o, label(o)];
    return `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(l)}</option>`;
  }).join("")}</select>`;

export const link = (hash, text, cls = "") => `<a href="#${hash}" class="${cls}">${text}</a>`;
export const bankLink = (inst) => link(`/w1/${inst.institution_id}`, esc(inst.short_name), "mono");
export const pct = (n, d) => (d ? Math.round((100 * n) / d) + "%" : "—");
