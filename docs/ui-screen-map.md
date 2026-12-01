# UI screen map and editing guide

The application keeps native HTML/CSS/ES modules and the existing hash routes. Every record link includes its real institution, concern, assessment and reporting period where relevant. A selected assessment is resolved explicitly or uniquely; ambiguous contexts present a choice, never the first array item.

| Route | Screen and selection | Implementation |
|---|---|---|
| `#/home` | Assigned work / eligible team pool / all permitted work. `workScope`, `workType`, `workInstitution`, `workSearch` are independent portfolio filters; obligations span periods | `app/js/workspace/work.js`, `backend/readmodels.py` |
| `#/w1` | Searchable institution register; `view=detail` selects institution detail. Legacy `w1/INS-…` remains a detail link | `workspace/institutions.js` |
| `#/w7` | Risk-area indicators; `risk` selects area, `analysisBasis` separates individual/consolidated records. Competing sources require an explicit context-scoped observation choice. Legacy `w7/INS-…/credit` works | `workspace/institutions.js`, `backend/indicator_views.py` |
| `#/w3` | Open/monitoring/closed concern queue; `concernsFilter`, `concernInstitution`, `concernSearch`; `concern` selects its focused record | `workspace/concerns.js` |
| `#/w2` | Selected RAM working paper; `assessment`, `concern`, `section`, `period`. Ambiguous same-period assessments show a selector | `workspace/assessment.js`, `app/assessment.css` |
| `#/w5` | All permitted open reviews across originating periods; `review`/`assessment` opens exact submitted comparison. Changed/unchanged filter and finding review remain separate | `workspace/assessment.js` |
| `#/w8` | Secondary simulated drafting workspace for the selected editable assessment; reached from the RAM, with deliberate source selection and explicit insertion | `workspace/assessment.js` |
| `#/w4` | Searchable evidence table; `document` selects metadata/version history/correction. Preview opens the exact version/locator | `workspace/evidence.js`, shared `app/js/evidence.js` |
| `#/w6` | Selected-institution action register; `actionStatus`, `actionSearch`; `action` opens focused terms, responses, adequacy, commitments and history. Handback remains conditional | `workspace/actions.js` |
| `#/m1` | Authorized portfolio review/overdue/escalation queues; `managementQueue`, `workInstitution`. Audit search/type/actor/page filters use actual recorded UTC data | `workspace/management.js` |
| `#/c1` | Discoverable indicator/rule library; `libraryCode` selects family. Reviewer demonstration rule publication remains institution-scoped | `workspace/institutions.js` |
| `#/overview`, `flow`, `coverage`, `scenarios` | Preserved historical explanatory pages; canonical institution display names and truthful capability/reference-count labels | `app/js/screens/…`, scoped `app/about.css` |

`app/js/workspace.js` only dispatches routes. `components.js` centralizes explicit status names, dates, quarters, semantic tables, empty states, icons and confirmations. `main.js` owns the shell, authenticated loading, URL/context, actor/record-scoped local edit buffers, conflict comparison, safe switch/save/discard/cancel, retry recovery and deliberate focus/scroll restoration. Screen modules expose `render(data, route, href)` and `bind(root, api)`; editable forms expose their actual `data-resource-id`, assessment/draft/section context, and asynchronous `form.save`.

The compact context bar distinguishes institution work from portfolio queues. Portfolio filters never silently inherit the currently selected institution/quarter. Short table headers and quality/status values stay intact; wide data tables scroll inside keyboard-focusable regions. Operational tokens live once in `app/styles.css`; historical About layout selectors live under `.about-content` in a separate cascade layer. `app/assessment.css` is a focused workbench component stylesheet, not a second global token system.

Reviewer work includes outstanding response items, adequate completion claims awaiting verification and verified actions awaiting closure, as eligible team decisions. A reviewer-created returned draft is available to the officer pool unless it has an actual preparer/assignment. Per-item response decisions accumulate in immutable history; the latest decision for each named item wins without erasing other items. Coverage is derived on read so old cached totals do not require an existing-database rewrite.

Indicator source choices use `observation.<institution>.<period>.<basis>.<code>` URL keys. `indicator_views.py` resolves authorized candidates and exact Decimal changes against the adjacent quarter with the same source, reporting basis, group, units and definition. An unresolved source has no arbitrarily selected headline/risk; absent or ambiguous prior quarters remain gaps. Percentage/pp source fractions display percentage-point changes, while scalar indicators keep their actual units. The technical library shows definition state/effective dates and open-ended rule intervals separately from actual publication pointers.

## Evidence and imports

Shared `evidence.js` starts new evidence choices empty, lists immutable versions including older saved selections, supplies search/selected counts and previews precise lines. Wide screens reserve a side panel; laptops use a nonmodal drawer; narrow screens use a native modal with inert background, focus trapping and restoration. Content is still permission-checked and rendered as text. Viewer metadata is scoped to the actor/institution/assessment; document content is not stored in browser recovery state.

The primary import path uses structured fields and optional UTF-8 `.txt` file content, then row validation, explicit preview and commit. Indicator observations have structured decimal-source-unit fields and optional derived inputs. Advanced JSON remains available; no PDF extraction, OCR, CSV/spreadsheet parser or connector is claimed. Server byte/item limits, generated version IDs, idempotence, correction and immutable history remain enforced.

## Identity, clock and assets

Demo settings hold local identity switching, the fixed scenario date, capability details and the simulated-provider failure control. Date-dependent queues retain “As of … · Scenario date” labels. The scenario instant remains 2026-12-14T01:00:00Z / Asia/Manila; actual audit UTC is separate. No live model or enterprise identity integration was introduced.

The [asset note](../app/assets/brand/README.md) records the official BSP Store PNG, official source pages, dimensions and hash. The seal and favicon use the same unmodified local PNG; generic navigation icons use a consistent local SVG sprite. Tokens are proposed application choices, not official BSP brand standards or production approval.

## Safe verification fixtures

`python3 scripts/refinement-scenario.py` creates a new `.local/refinement-visual.sqlite3` only. It refuses filenames without the `refinement-` prefix and retains an existing scenario instead of resetting it. Run it at a separate port:

```sh
python3 app/serve.py 8772 --demo --database .local/refinement-visual.sqlite3
```

This synthetic scenario has two distinct same-period concerns/assessments, an open exact submission and a partially received/accepted action for screenshots. It never opens `.local/supervision.sqlite3`. The UI test server uses only `.local/ui-test.sqlite3`; Python tests use temporary isolated databases. Do not reset existing user data to reproduce a screenshot.
