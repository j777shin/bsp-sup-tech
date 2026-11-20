# DSP design sprint: what one integrated platform would look like

A single-page prototype for the BSP design sprint. It is not a new system to
replace what BSP runs: it shows the existing sources (DSA pipelines, the Hub
tools, SFI Pulse, IDEA, the institution registry) brought into one place, with
source and date on every value, and the supervisory work that today lives in
OneNote, ROAM, email and Word recorded once and linked. It runs on the
synthetic dataset in `synthetic/output/` and follows the solution map and the
data model in `refs/`.

No build step and no dependencies: plain HTML, CSS and ES modules. The only
external request is Google Fonts (Archivo for headings, IBM Plex Sans for text,
IBM Plex Mono for ids and values); offline it falls back to Helvetica/Arial.

Visual rules, so later screens stay consistent: one dominant ink-blue for the
chrome and primary actions; steel blue means "read from a source system", deep
teal means "the platform is the record"; green, amber and red keep their
threshold meaning and are used for nothing else; AI drafts get a dashed border
instead of a colour. Radius is 3px for controls and tags, 6px for panels, 10px
for the one lead figure on a page.

## Run

From the repository root (the app fetches `../synthetic/output/dsp_synthetic_data.json`):

```bash
python3 app/serve.py
```

`serve.py` is the standard library's static server with caching turned off, so
an edited screen never loads against a stale module. `python3 -m http.server`
also works, but may need a hard refresh after changes.

Then open <http://127.0.0.1:8765/app/>.

## Deploy with Docker and HTTPS

For a public deployment using Docker, Nginx, Let's Encrypt and a nip.io
hostname, see the repository's [deployment guide](../DEPLOYMENT.md).

## What is in it

The screens are listed below with the data model's codes (W1-W8, C1, M1) for
reference. The app itself shows only screen names; the codes stay in the routes
and the component map (`SCREEN` in `js/ui.js`).

| Section | Screen | What it shows | Live in the demo |
|---|---|---|---|
| The integrated platform | One place for supervisory work | The systems already there and what each holds (counted from the data), the integration rule, and the hand-offs that move off email, OneNote and Word | — |
| | Data flow, end to end | Five columns left to right: origin, the source systems as owned today, what the integration layer does (validate, publish, compute, apply the rule, raise signals, draft, audit, with measured latencies), what the platform records, and the screens; a source × screen matrix; and a trace of one indicator value from the bank's report to the tickler entry | pick a bank, indicator and period to trace |
| | Architecture coverage | The seven core DSP modules of the Strategy and Roadmap, plus integration, foundation, the BSFI Portal, resource management and licensing, mapped to functional areas, to what this prototype shows (live, shown or not in prototype) and to the roadmap phase | — |
| | Demo scenarios | One scenario at a time, picked from a dropdown: the storyline from the data model, what the dataset holds for it now, and the screens to open in order | — |
| Live prototypes | W1 One view of a bank | Impact rating, core ratios, signals, directives, requests and the tickler, each with its source and date | add a tickler entry |
| | W7 Risk-area dashboard | Indicator history against the rule of the day and DSA's peer distribution, with the submission behind each value | — |
| | W3 Signals queue | Thresholds, IDEA, SFI Pulse and compliance monitoring in one queue | record a decision |
| | W2 RAM working paper | The RAM as cells prefilled from DSA values and examination findings | rate a cell, propose an override |
| | W8 AI signal summary | A labelled draft citing signals | approve, edit or reject |
| Supervisory record (static) | W4, W5, W6 | Requests and evidence, the issue register and review queue, decisions and the CAP tracker, linked to each other and to the RAM | W5 review queue: approve or return |
| Governance | C1 Indicator and threshold library | The governed definitions and rules every screen reads | change a level and watch W1, W7, W3 and M1 follow |
| | M1 Management view | Sector heatmap, signals, pipeline, CAP discipline and the audit trail | — |

The data-flow page also draws the supervision cycle the flow serves (data and
evidence → analysis and SAFr assessment → priorities and activities → findings,
decisions and follow-up → back into the next assessment), with the offsite
shortcut from a signal and AI as a service shared by every stage; each arrow is
counted from the links in the records. The AI summary carries a use-case card
(sources, output, checks, traceability, review point, decision authority), and
each demo scenario lists what BSP looks for in the vendor scenarios it exercises.

Threshold changes in the library create a new rule version effective today and
close the old one. Only each bank's latest value moves to the new version;
earlier periods keep the version they were judged against.

Every screen carries a strip saying which systems its data is brought together
from and what the platform becomes the record for (with where that work lives
today), both taken from the data model's system-of-record entries.

Every write goes through `js/data.js`, which appends an `AuditEvent`. Writes
live in memory only: reload the page to reset to the generated dataset.

## Around the record: BSP's Microsoft 365

BSP's interim platform (SReP on SharePoint, a Teams channel per bank, OneNote
working papers, Active Directory) stays in place; the prototype shows how the
DSP sits on top of it (RM para 69; Current State deck slides 5, 6, 15).
`js/m365.js` holds this layer. Nothing calls Microsoft 365:

- **SReP team sites**: W1 shows the bank's site and W4 shows each evidence file
  in the site's onsite or offsite folder. Paths are display text, not URLs.
  Banks without a site (`srep_site_exists` false) say so.
- **Teams channels**: W1 lists the notices the bank's channel would carry. Each
  is derived from a record (signal assigned, decision, review routed or
  completed, AI draft, DSA impact rating), so writes in the demo appear there
  too. Banks without a team site have no channel.
- **Active Directory**: the top bar shows who is signed in, with role and
  department. Lara Santos (S1 account officer) is the default. W5 offers
  "Sign in as Teresa Villanueva" when the S8 override waits for her; the top-bar
  menu signs in as anyone else.
- **OneNote**: shown as the "today" side of the tickler, RAM and override records.
- **Power Automate**: not drawn; which workflows run today is a gap to confirm.

The data-flow page has a Microsoft 365 lane and matrix rows for these tools.

## Layout

```
app/
  index.html
  styles.css
  js/data.js        mock integration layer: load, indexes, read helpers, write API, audit
  js/m365.js        SReP sites, Teams notices and AD sign-in, derived from the records
  js/ui.js          HTML helpers (badges, tables, sparklines, source strip)
  js/main.js        router, shell, navigation
  js/screens/*.js   one module per screen
```

Prototype "today" is 2026-12-14 (Day 1 of the sprint); the demo is Thursday 17 Dec.
Rating matrices, roll-ups and threshold levels are the same placeholders the
generator uses; each screen notes the gaps to confirm with BSP.
