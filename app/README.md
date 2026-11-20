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

Serve the repository root (the app fetches `../synthetic/output/dsp_synthetic_data.json`):

```bash
python3 -m http.server 8765
```

Then open <http://127.0.0.1:8765/app/>.

## What is in it

| Section | Screen | What it shows | Live in the demo |
|---|---|---|---|
| The integrated platform | One place for supervisory work | The systems already there and what each holds (counted from the data), the integration rule, and the hand-offs that move off email, OneNote and Word | — |
| | Data flow, end to end | Five columns left to right: origin, the source systems as owned today, what the integration layer does (validate, publish, compute, apply the rule, raise signals, draft, audit, with measured latencies), what the platform records, and the screens; a source × screen matrix; and a trace of one indicator value from the bank's report to the tickler entry | pick a bank, indicator and period to trace |
| | Demo scenarios S1–S8 | The eight storylines from the data model, the facts the dataset holds for each, and the screens to open in order | — |
| Live prototypes | W1 One view of a bank | Impact rating, core ratios, signals, directives, requests and the tickler, each with its source and date | add a tickler entry |
| | W7 Risk-area dashboard | Indicator history against the rule of the day and DSA's peer distribution, with the submission behind each value | — |
| | W3 Signals queue | Thresholds, IDEA, SFI Pulse and compliance monitoring in one queue | record a decision |
| | W2 RAM working paper | The RAM as cells prefilled from DSA values and examination findings | rate a cell, propose an override |
| | W8 AI signal summary | A labelled draft citing signals | approve, edit or reject |
| Supervisory record (static) | W4, W5, W6 | Requests and evidence, the issue register and review queue, decisions and the CAP tracker, linked to each other and to the RAM | W5 review queue: approve or return |
| Governance | C1 Indicator and threshold library | The governed definitions and rules every screen reads | change a level and watch W1, W7, W3 and M1 follow |
| | M1 Management view | Sector heatmap, signals, pipeline, CAP discipline and the audit trail | — |

Every screen carries a strip saying which systems its data is brought together
from and what the platform becomes the record for (with where that work lives
today), both taken from the data model's system-of-record entries.

Every write goes through `js/data.js`, which appends an `AuditEvent`. Writes
live in memory only: reload the page to reset to the generated dataset.

The persona selector changes who is signed in. Review queues (W5) and the
signals badge (W3) follow the selected user: Lara Santos is the S1 account
officer, Teresa Villanueva her division chief.

## Layout

```
app/
  index.html
  styles.css
  js/data.js        mock integration layer: load, indexes, read helpers, write API, audit
  js/ui.js          HTML helpers (badges, tables, sparklines, source strip)
  js/main.js        router, shell, navigation
  js/screens/*.js   one module per screen
```

Prototype "today" is 2026-12-14 (Day 1 of the sprint); the demo is Thursday 17 Dec.
Rating matrices, roll-ups and threshold levels are the same placeholders the
generator uses; each screen notes the gaps to confirm with BSP.
