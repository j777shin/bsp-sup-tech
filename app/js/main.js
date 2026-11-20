import { DB, load, rows, onChange, myReviews, notify, AS_OF } from "./data.js";
import { esc } from "./ui.js";
import { identity } from "./m365.js";
import * as home from "./screens/home.js";
import * as scenarios from "./screens/scenarios.js";
import * as flow from "./screens/flow.js";
import * as coverage from "./screens/coverage.js";
import * as w1 from "./screens/w1.js";
import * as w7 from "./screens/w7.js";
import * as w3 from "./screens/w3.js";
import * as w2 from "./screens/w2.js";
import * as w8 from "./screens/w8.js";
import * as w4 from "./screens/w4.js";
import * as w5 from "./screens/w5.js";
import * as w6 from "./screens/w6.js";
import * as c1 from "./screens/c1.js";
import * as m1 from "./screens/m1.js";

// Navigation follows the design sprint: the integrated picture and the demo
// scenarios first, then the live prototypes (W1, W7, W3, W2, W8), then the
// parts of the record that are shown but static in this sprint (W4-W6), then
// the governed library and the management view.
const NAV = [
  { group: "The integrated platform", items: [
    { id: "home", code: "", title: "One place for supervisory work" },
    { id: "flow", code: "", title: "Data flow, end to end" },
    { id: "coverage", code: "", title: "Architecture coverage" },
    { id: "scenarios", code: "S1-8", title: "Demo scenarios" },
  ] },
  { group: "Live prototypes", items: [
    { id: "w1", code: "W1", title: "One view of a bank" },
    { id: "w7", code: "W7", title: "Risk-area dashboard" },
    { id: "w3", code: "W3", title: "Signals queue" },
    { id: "w2", code: "W2", title: "RAM working paper" },
    { id: "w8", code: "W8", title: "AI signal summary" },
  ] },
  { group: "Supervisory record (static in this sprint)", items: [
    { id: "w4", code: "W4", title: "Requests and evidence" },
    { id: "w5", code: "W5", title: "Findings and review" },
    { id: "w6", code: "W6", title: "Decisions and CAPs" },
  ] },
  { group: "Governance", items: [
    { id: "c1", code: "C1", title: "Indicator and threshold library" },
    { id: "m1", code: "M1", title: "Management view" },
  ] },
];
const SCREENS = { home, flow, coverage, scenarios, w1, w7, w3, w2, w8, w4, w5, w6, c1, m1 };

function route() {
  const h = location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  const parts = path.split("/").filter(Boolean);
  const query = Object.fromEntries(new URLSearchParams(qs || ""));
  return { screen: parts[0] || "home", params: parts.slice(1), query };
}

function shell() {
  const r = route();
  const pendingReviews = myReviews().length;
  const openSignals = rows("Signal", (s) => (s.status === "new" || s.status === "in_review") && s.assigned_to_user_id === DB.currentUser.user_id).length;
  const counts = { w5: pendingReviews, w3: openSignals };
  const nav = NAV.map((g) => `<div class="group">${esc(g.group)}</div>${g.items.map((i) =>
    `<a href="#/${i.id}" class="${r.screen === i.id ? "active" : ""}"><span>${esc(i.title)}</span>${counts[i.id] ? `<span class="count">${counts[i.id]}</span>` : ""}</a>`).join("")}`).join("");
  const users = rows("User").filter((u) => u.user_id !== "USR-SAFRTWG");
  const me = identity();
  document.getElementById("app").innerHTML = `
    <div class="topbar">
      <span class="brand">DSP design sprint <small>what one integrated platform would look like</small></span>
      <span class="tag">Synthetic data, fictional banks</span>
      <span class="tag">Today ${AS_OF}, demo Thu 17 Dec</span>
      <span class="spacer"></span>
      <details class="signin">
        <summary><span class="small">Signed in through Active Directory</span><b>${esc(me.name)}</b><span class="small">${esc(me.role)}, ${esc(me.dept)}</span></summary>
        <div class="signin-menu">
          <p class="small muted">Single sign-on and roles come from BSP's directory (RM para 69). For the demo, sign in as another user:</p>
          <select id="persona">${users.map((u) => `<option value="${u.user_id}" ${u.user_id === DB.currentUser.user_id ? "selected" : ""}>${esc(u.display_name)}, ${esc(u.role.replace(/_/g, " "))}</option>`).join("")}</select>
        </div>
      </details>
    </div>
    <nav class="sidenav">${nav}</nav>
    <main id="main"></main>`;
  document.getElementById("persona").onchange = (e) => { DB.currentUser = DB.by.User.get(e.target.value); notify(); };
  renderScreen();
}

function renderScreen() {
  const r = route();
  const mod = SCREENS[r.screen] || home;
  const main = document.getElementById("main");
  const scroll = main.scrollTop;
  try {
    const out = mod.view(r.params, r.query);
    main.innerHTML = out.html;
    if (out.after) out.after(main);
  } catch (err) {
    main.innerHTML = `<div class="panel"><h2>Screen error</h2><pre>${esc(err.stack || err)}</pre></div>`;
    console.error(err);
  }
  main.scrollTop = scroll;
}

window.addEventListener("hashchange", shell);
onChange(shell);

load().then(shell).catch((err) => {
  document.getElementById("app").innerHTML = `<div class="loading">Could not load the dataset: ${esc(err.message)}.<br>Serve the repository root (for example <code>python3 -m http.server</code>) and open <code>/app/</code>.</div>`;
});
