# Verification evidence

Current 6 December evidence is in [the new verification report](demo/verification-2026-12-06.md), [replayable evaluation](evaluation/pr2-synthetic-evaluation.json) and [screenshot gallery](demo/screenshots.md). Below are historical checkpoints; their PR states and counts are not reused as current results.

UI refinement verified on **1 December 2026** (America/New_York client date), continuing the existing feature branch and draft PR #1. The scenario evaluation date remains 14 December 2026 / Asia/Manila; actual audit UTC is separate. The initial 66-test backend checkpoint was rerun as a baseline and does not establish this iteration's acceptance.

## UI-upgrade checkpoint (22e5c54)

| Command / check | Result |
|---|---|
| `npm run check` | All application JavaScript parses; native ES modules require no bundler/build |
| `python3 -m unittest discover -s tests -v` | **86 tests passed**, 24.116s, isolated databases |
| `env -u NODE_TLS_REJECT_UNAUTHORIZED npm run test:ui` | **20 browser scenarios passed**, 41.5s, installed Chrome, one worker |
| `env -u NODE_TLS_REJECT_UNAUTHORIZED npm audit --omit=dev` | 0 vulnerabilities; no production npm dependencies |
| `git -c core.whitespace=trailing-space,space-before-tab,cr-at-eol diff --check` | Passed; the existing CSV CRLF format is retained |
| Existing `.local/supervision.sqlite3` preservation | Original file size, SHA-256 and modification time unchanged; verification never opened or reset it |
| Running application | Isolated synthetic server on loopback port 8772; complete browser workflows also run against isolated port 8766 |
| Screenshot review | All operational areas and four About pages inspected at 1366×768 and 1920×1080; narrow 390/683px layouts inspected; page/main overflow absent |
| About destination sweep | All 26 distinct internal links opened, including retained scenario/indicator/RAM deep links; no page errors |
| Publication preflight | Branch/head/base verified; PR #1 OPEN and draft; configured-account WRITE permission; checks-only workflow inspected and runner pinned to supported Ubuntu 24.04 |

Runtime remains Python 3.9.6 / SQLite 3.51.0 with native HTML/CSS/ES modules. Verification uses Node 22.23.2, npm 10.9.8 and the existing locked Playwright 1.58.2 dependency. No runtime package, provider credential or build framework was added. The earlier lockfile install was verified with `npm ci --ignore-scripts`; this iteration leaves package/lock files unchanged.

The session inherited a TLS-disabling environment variable; browser/network npm commands remove it explicitly. Playwright's earlier Chromium download failed with `SELF_SIGNED_CERT_IN_CHAIN`; no TLS bypass was introduced. Local checks use the installed `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`. Other machines use approved CA trust and `npx playwright install chromium`. The in-app browser execution tool was unavailable, so installed Chrome through local Playwright supplied browser execution and screenshots.

The subsequent [running-application review](ui-review-2026-12-01.md) records its **101 Python / 26 browser** checkpoint, additional verified fixes, preview restart and new screenshots. The checkpoint above remains historical evidence for 22e5c54.

## Regression coverage

The Python suite preserves the complete existing persistence, authorization, immutable version, exact decision, concurrency, idempotence, atomic audit/outbox, evidence safety, decimal calculation, effective-deadline, escalation and generation tests. `test_restart.py` runs **two real backend processes** against one temporary database and verifies approved content, closed actions, responses, closure decisions, session isolation and evidence after restart.

New `test_assessment_context.py` verifies two same-period assessments/different concerns, explicit/ambiguous selection, invalid relationship rejection, selected edit/generation/adoption/review isolation, safe approved-baseline carry, unresolved missing/unassessed sections, atomic rejection, corrected-source/returned-content exclusions, forged pending-state rejection, section-only attestation and untouched existing drafts.

New `test_readmodels.py` verifies authorized portfolio scope, actual assignment versus eligible pool, shared filtered counts, review destinations from older periods, closed concern exclusion, effective deadlines and UTC audit filtering. Latest approved summaries use actual approval records across assessment history without presenting submission dates as approval dates. A real-command closure regression leaves an older unassessed response in immutable history while removing its impossible queue task.

The 20 browser scenarios are grouped in:

- `journey.spec.js` (7): complete source → RAM → return/revise → exact approval → action authorization/issuance → receipt/adequacy/verification/closure; reload and another permitted page; routes and actual risk/legacy library/scenario navigation; keyboard evidence; stale-editor conflicts; structured imports and simulated failure/regeneration/explicit insertion; unknown committed-create recovery with one effect; dirty save/discard/cancel; delayed context/group/quarter changes; two independent same-period assessments; cross-group portfolio destination navigation.
- `evidence-refinement.spec.js` (5): empty new selections; older saved immutable version retained after correction and save; precise highlighted lines, source fetch and metadata-only viewer reload recovery including a valid 266-character locator; inert hostile text/file import and denied unauthorized reads; laptop nonmodal drawer and narrow inert-background modal with forward/backward focus trapping/Escape/restoration; viewer assessment/persona isolation; inspectable exact handback manifest, authorized recipient choices, explicit acknowledgement and accepted ownership.
- `interaction-refinement.spec.js` (8): deliberate field comparison, save scroll/focus restoration, conflict retaining original actor/context/text during dirty switch, scoped reload buffers and unassessed submission disabling, delayed About source reauthorization, earlier frozen-draft wording recovery, confirmed-save versus failed-refresh feedback, newly selected unsaved evidence/custom locator recovery through reload and deliberate conflict reconciliation.

During final review, regressions exposed incompatible inherited group context, historical response tasks after closure, dynamic locator restoration, named review-button values during recovery, incomplete handback inspection and a viewer locator-length mismatch. Each was corrected before final verification. Intermediate test/selector failures were investigated; no checks were disabled or successful results invented.

## Visual evidence

The [screenshot gallery](ui-refinement-screenshots.md) contains eight before/after comparisons, all operational screens and all four About pages at both desktop sizes, selected comparison content and narrow evidence/action examples. Before captures serve archived starting feature commit `06fbda4` from a separate local directory/database. After captures use the safe `scripts/refinement-scenario.py` fixture in `.local/refinement-visual.sqlite3` only. The helper retains existing scenario files and refuses non-`refinement-*.sqlite3` names and symlinks.

Actual PNG review led to corrections for crowded status/header wrapping, wide table containment, focused action detail, compact portfolio context, aligned queue filters, structured-import layout and review content placed before the long section index. Wide sources reserve a side panel; laptops use a nonmodal drawer; narrow screens use an accessible native modal. Browser checks exercise primary submissions by keyboard, visible focus, dialog trapping and source context restoration.

Measured contrast ratios using WCAG relative luminance: navy/white 16.31:1, body/canvas 13.14:1, muted/white 5.98:1, green status 6.23:1, amber 6.22:1 and red 6.31:1. Status meaning is also explicit text. The [asset note](../app/assets/brand/README.md) records the official unmodified local BSP PNG's source, dimensions and hash; no generated or altered seal is used.

Chrome's native zoom shortcut did not change viewport width or device pixel ratio in the available headless environment. The 683px CSS viewport is a reflow check, **not a recording of actual 200% browser zoom**. Native 200% zoom on the target machine and VoiceOver/screen-reader reading order/announcements remain manual checks. No production accessibility certification is claimed.

## Preservation and publication boundary

The existing user database remained byte-identical throughout; its original size was 2,904,064 bytes. Tests use temporary SQLite storage or `.local/ui-test.sqlite3`. Screenshots use separate refinement databases. Existing approved snapshots, historical source names and persisted draft states are retained. The only canonical naming update is INS-0007's generator/Institution fixture display label. No existing database reseed, reset or schema migration occurs in this iteration.

[Draft PR #1](https://github.com/WBG-ITS-Innovation/bsp-sup-tech/pull/1) exists on `feat/bsp-supervision-upgrade` against `main`; the earlier READ/403 publication blocker is resolved. The private repository's connector could not read it, so its existing authenticated GitHub CLI connection is used. Normal push and updating that same draft are authorized. Exact pushed SHAs and remote CI outcomes belong in the final report/PR; local test results above do not imply an unobserved remote CI result.

`.github/workflows/checks.yml` runs on pull requests and `feat/**` pushes, with read-only repository permissions, dependency installation, syntax/Python/browser checks and failure artifacts. It has **no deployment step**. Existing PR runs failed before browser execution because ubuntu-latest selected Ubuntu 26.04, unsupported by the pinned Playwright 1.58.2. The runner is now pinned to supported ubuntu-24.04; triggers, read-only permissions and verification steps are retained. Existing Docker/Compose/nginx/production scripts are unchanged and were never executed. No merge, force-push, reviewer assignment, institutional message or deployment is performed.

Remaining business/external checks: BSP authority/deadline/threshold/SAFr/NPL-overlap/exceptional-closure validation; enterprise identity/session/security review; approved source formats/connectors; live-provider and dispatch configuration. Current identity, drafting and issuance modes remain honestly labelled local or simulated. PDF extraction, OCR and spreadsheet parsing are unsupported and explicitly rejected.

## Original prototype parity review — 2 December 2026

The [parity audit](prototype-parity.md) compares all 14 named views with verified original baseline `b4708b73d984ef460676c8985959518b58b4cdcb`. Original files were served separately on loopback8773; current captures and interactive read-only inspection used isolated port8772 / `.local/prototype-parity-review.sqlite3`. The [14-pair gallery](screenshots/prototype-parity/gallery.html) includes original/current viewport images, detailed panels and actual signal/request/summary/overlay interaction captures. All finished initial views and restored details were opened and visually inspected. Long-history label overlap and concatenated source metrics found in that inspection were corrected; all chart points, accessible titles and full data tables remain. Naive source timestamps preserve walltime without inventing UTC; current recorded events retain actual UTC.

Verification includes the complete earlier backend/workflow and U01–U11 regression suite, plus original bank/risk/management projections, persistent diary/triage/requests/weekly summary and independent overlays. Browser regressions exercise filters, source provenance, charts/tables, drilldowns, role switches, reload, immutable versions, deliberate evidence, independent review and old exact-ID links lacking institution context. Scope mismatch, forbidden bank and missing record remain distinct failures. A final section-rating regression preserves approved composite Critical in the editor and rejects risk-scale values for institutional support, without changing saved data at startup.

The old generic source review tasks remain historical; definition/report-work-product review is not claimed as fully restored. Unvalidated original rating algorithms remain explicit illustrative previews, not automatic authoritative judgments. Original PDF/SharePoint content is unavailable, not replaced by invented current evidence. External AI/M365/identity/issuance integrations remain unconfigured, simulated or manually recorded. Human screen-reader and exhaustive 200% zoom review remain manual. See the parity table for every original view's precise differences.

| Final parity check | Result |
|---|---|
| Full Python suite | **131 passed**, 76.595s, temporary isolated databases; includes shared RAM/support/composite scale validation, immutable versions, legacy-value preservation and cross-quarter notice context |
| Full browser suite | **35 passed**, 2.7m, fresh isolated8766 server on final backend; after final About-link correction, **2 targeted overlay/legacy cases passed**, 13.7s |
| Historical reference interactions | **26 internal destinations passed**, no page errors; flow source-hover, integration-step rules and bank/indicator/period selectors exercised; cross-bank signal references preserve exact context |
| JavaScript syntax | All application modules parse |
| Production dependency audit | 0 vulnerabilities; no runtime npm dependencies |
| Whitespace / targeted secret review | Passed; no credentials or private source files added |
| Original baseline | b4708b73d984ef460676c8985959518b58b4cdcb verified through rev-parse, merge-base and actual original screens |
| Interactive preview | Supported `python3 app/serve.py --demo`, loopback8765 `/app/` returned200 |
| Existing local records after restart | **All 2,076 preexisting resource rows unchanged**, including revisions/immutable data; all1,208 prior audit and1,208 outbox rows unchanged; no old row removed |
| Additive source restoration | 12,308 missing synthetic source/state/history resources added (total14,384); one import audit/outbox pair and two version markers added; no schema migration or current saved-record replacement |

Preservation comparison uses a consistent pre-review SQLite backup and compares each original row against the reopened current store. The local backup/report remain ignored under `.local/`; row contents are not published. Screenshot and mutation fixtures remain separate. The running server is left available for review; closing a foreground Terminal or Ctrl+C stops a manually started server. A push alone never starts localhost. See README for the supported restart command. Final browser and reference-link results are above. Head-specific remote CI is checked after push and reported in the PR and handoff.

## Separate evidence-to-RAM increment

The new `feat/evidence-ram-assistant` worktree starts at verified PR #1 head `626eb68` and leaves that reviewed branch untouched. Its complete checks passed **165 Python tests** and **43 browser scenarios**, with separate development/test databases and ports8780/8781/8782. [The feature verification note](evidence-ram-assistant.md) records exact setup, scope/retry/version/transport checks, existing-checkout preservation and remaining Azure configuration blockers. [New screenshots](evidence-ram-assistant-screenshots.md) distinguish the actual unconfigured preview from explicitly labeled automated test-provider outcomes. No live model call was attempted, no new PR was opened and nothing was merged or deployed.
