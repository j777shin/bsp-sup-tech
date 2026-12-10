# UI screen map and editing guide

The application keeps native HTML/CSS/ES modules and the existing hash routes. Every record link includes its real institution, concern, assessment and reporting period where relevant. A selected assessment is resolved explicitly or uniquely; ambiguous contexts present a choice, never the first array item.

| Route | Screen and selection | Implementation |
|---|---|---|
| `#/start` (default) | Supplied BSP seal, supervisory journey and explicit synthetic DSIB/thrift case entry; identity switching remains in Demo settings | `workspace/capabilities.js` |
| `#/capabilities` | Dated10-capability/7-supporting-system catalog, proposed contracts and validation boundaries. `capability=idea/pulse/alert`, optional `capabilityRun`, institution/period select scoped illustrative inputs/results/history and exact-evidence assessment handoff | `workspace/capabilities.js`, `backend/portfolio.py`, `backend/capabilities.py` |
| `#/home` | Assigned work / eligible team pool / all permitted work. `workScope`, `workType`, `workInstitution`, `workSearch` are independent portfolio filters; obligations span periods | `app/js/workspace/work.js`, `backend/readmodels.py` |
| `#/w1?view=detail`, `#/institutions` | One view of a bank restores identity/impact/signals/diary/collaboration/source directives and CAPs/group context. Separate searchable register; bare `w1` retains earlier register links. Legacy `w1/INS-…` opens detail | `workspace/institutions.js`, `workspace/bank-overview.js`, `backend/prototype_views.py` |
| `#/w7` | Original Risk-area dashboard with full persisted history, proportionality, rule/peer/source lineage and submission validation; `risk` selects area, `analysisBasis` separates individual/consolidated records. Competing sources require an explicit context-scoped observation choice. Legacy `w7/INS-…/credit` works | `workspace/institutions.js`, `backend/indicator_views.py`, `backend/prototype_views.py` |
| `#/w3` | Original Signals queue; `signalStatus`, `signalInstitution`, `mine`, source/severity/search; `signal` or legacy `sig` selects triage context. Mutable state overlays immutable original source | `workspace/signals.js`, `backend/prototype.py` |
| `#/concerns` | Separate open/monitoring/closed concern queue; `concernsFilter`, `concernInstitution`, `concernSearch`; `concern` selects its focused record. Earlier w3 links carrying these selectors remain compatible | `workspace/concerns.js` |
| `#/w2` | Selected RAM working paper; `assessment`, `concern`, `section`, `period`. Ambiguous same-period assessments show a selector | `workspace/assessment.js`, `app/assessment.css` |
| `#/w5` | Current reviews, original issue register, independent overlay review and source review history tabs. `review`/`assessment` opens exact submitted comparison; `finding`/`overlay` selects details | `workspace/findings.js`, `workspace/assessment.js`, `workspace/ram-context.js`, `backend/overlays.py` |
| `#/w8` | Original weekly AI signal summary; `summary` or legacy `s`, optional `summaryVersion`; cited deterministic generation and manual approve/edit/reject into tickler | `workspace/signal-summary.js`, `backend/prototype.py` |
| `#/drafting` | Separate simulated drafting workspace for the selected editable assessment; reached from RAM, with deliberate source selection and explicit insertion. Earlier w8 links with assessment selector remain compatible | `workspace/assessment.js` |
| `#/w4` | Original Requests and evidence: activities, source metadata index, request register/detail and persistent dispatch/receipt/adequacy. `request`, `activity`, `requestStatus`, `requestSearch` | `workspace/requests.js`, `backend/prototype.py` |
| `#/evidence` | Separate stored evidence table; `document` selects metadata/version history/correction. Exact version/locator preview. Earlier w4 document links remain compatible | `workspace/evidence.js`, shared `app/js/evidence.js` |
| `#/w6` | Current actions / original Decision register / original CAP tracker tabs. Selected-institution action register; `sourceTab=decisions` or `sourceTab=caps`, `sourceInstitution`, `sourceState`, `sourceSearch` for history; `actionStatus`, `actionSearch`; `action` opens focused terms, responses, adequacy, commitments and history. Handback remains conditional. Saved-action communication drafts and deterministic request coverage remain separate from authority/adequacy decisions | `workspace/actions.js`, `workspace/action-sources.js`, `backend/prototype_views.py` |
| `#/m1` | Original department/heatmap/signal/assessment/exam/report dashboard plus authorized portfolio review/overdue/escalation queues; `managementTab=overview/queues/audit`; `dept` filters the overview and `managementQueue`, `workInstitution` filter work queues. Audit search/type/actor/page filters use actual recorded UTC data | `workspace/management.js` |
| `#/c1` | Original Indicators / Thresholds / Peers tabs; `tab`, `libraryCode`, `peerGroup`; complete source metadata, authorized peer context and current scoped reviewer publication | `workspace/library.js`, `backend/prototype_views.py` |
| `#/overview`, `flow`, `coverage`, `scenarios` | Preserved historical explanatory pages; canonical institution display names and truthful capability/reference-count labels | `app/js/screens/…`, scoped `app/about.css` |

`app/js/workspace.js` only dispatches routes. `components.js` centralizes explicit status names, dates, quarters, semantic tables, empty states, icons and confirmations. `main.js` owns the shell, authenticated loading, URL/context, actor/record-scoped local edit buffers, conflict comparison, safe switch/save/discard/cancel, retry recovery and deliberate focus/scroll restoration. Screen modules expose `render(data, route, href)` and `bind(root, api)`; editable forms expose their actual `data-resource-id`, assessment/draft/section context, and asynchronous `form.save`.

All original 14 view names are visible in navigation alongside My work and the additional workspaces. See [the original-baseline parity audit](prototype-parity.md) for the complete panel/action comparison and remaining differences. The compact context bar distinguishes institution work from portfolio queues. Portfolio work-queue filters never silently inherit the currently selected institution/quarter. Short table headers and quality/status values stay intact; wide data tables scroll inside keyboard-focusable regions. Operational tokens live once in `app/styles.css`; historical About layout selectors live under `.about-content` in a separate cascade layer. `app/assessment.css` is a focused workbench component stylesheet, not a second global token system.

Reviewer work includes outstanding response items, adequate completion claims awaiting verification and verified actions awaiting closure, as eligible team decisions. A reviewer-created returned draft is available to the officer pool unless it has an actual preparer/assignment. Per-item response decisions accumulate in immutable history; the latest decision for each named item wins without erasing other items. Coverage is derived on read so old cached totals do not require an existing-database rewrite.

Indicator source choices use `observation.<institution>.<period>.<basis>.<code>` URL keys. `indicator_views.py` resolves authorized candidates and exact Decimal changes against the adjacent quarter with the same source, reporting basis, group, units and definition. An unresolved source has no arbitrarily selected headline/risk; absent or ambiguous prior quarters remain gaps. Percentage/pp source fractions display percentage-point changes, while scalar indicators keep their actual units. The technical library shows definition state/effective dates and open-ended rule intervals separately from actual publication pointers.

## Evidence and imports

Shared `evidence.js` starts new evidence choices empty, lists immutable versions including older saved selections, supplies search/selected counts and previews precise lines. Wide screens reserve a side panel; laptops use a nonmodal drawer; narrow screens use a native modal with inert background, focus trapping and restoration. Content is still permission-checked and rendered as text. Viewer metadata is scoped to the actor/institution/assessment; document content is not stored in browser recovery state.

The primary import path uses structured fields and optional UTF-8 `.txt` file content, then row validation, explicit preview and commit. Indicator observations have structured decimal-source-unit fields and optional derived inputs. Advanced JSON remains available; no PDF extraction, OCR, CSV/spreadsheet parser or connector is claimed. Server byte/item limits, generated version IDs, idempotence, correction and immutable history remain enforced.

## Identity, clock and assets

Demo settings hold local identity switching, the fixed scenario date, capability details and the simulated-provider failure control. Date-dependent queues retain “As of … · Scenario date” labels. The scenario instant remains 2026-12-14T01:00:00Z / Asia/Manila; actual audit UTC is separate. No live model or enterprise identity integration was introduced.

The [asset note](../app/assets/brand/README.md) records the official BSP Store PNG, official source pages, dimensions and hash. The supplied 855px seal is used in Start and the shared shell; the retained 118px PNG remains the favicon. Saved communication HTML embeds the selected supplied JPEG. All selected files preserve their bytes/aspect ratio and are tracked under app/assets/brand; raw comms/email are never served. generic navigation icons use a consistent local SVG sprite. Tokens are proposed application choices, not official BSP brand standards or production approval.

## Safe verification fixtures

`python3 scripts/refinement-scenario.py` creates a new `.local/refinement-visual.sqlite3` only. It refuses filenames without the `refinement-` prefix and retains an existing scenario instead of resetting it. Run it at a separate port:

```sh
python3 app/serve.py 8772 --demo --database .local/refinement-visual.sqlite3
```

This synthetic scenario has two distinct same-period concerns/assessments, an open exact submission and a partially received/accepted action for screenshots. It never opens `.local/supervision.sqlite3`. The UI test server uses only `.local/ui-test.sqlite3`; Python tests use temporary isolated databases. Do not reset existing user data to reproduce a screenshot.

## Evidence-to-RAM increment

The new assistant stays within `#/w2`: `assistant=1`, explicit `section`, optional `assistantRun`, `assistantProposal` and deliberate `assistantEvidence` context. `workspace/ram-assistant.js` renders the current/proposed comparison, exact source viewer links, gaps, human edits and outcomes. The evidence version history links into this workflow without silently choosing an assessment or section. Ordinary RAM/support/overlay section navigation clears a different section's proposal; crafted mismatched links cannot expose an apply action. Approved views remain read only. Existing view/tab navigation is unchanged. See [the increment note](evidence-ram-assistant.md) for the separate preview, server contracts and verification.
