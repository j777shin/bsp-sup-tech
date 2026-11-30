# Verification evidence

Verified locally on 30 November 2026 (America/New_York client date). Scenario evaluation date is deliberately 14 December 2026; actual audit UTC is separate.

## Commands and results

| Command | Result |
|---|---|
| `git fetch origin`; `git ls-remote --symref origin HEAD`; `gh repo view WBG-ITS-Innovation/bsp-sup-tech --json nameWithOwner,isPrivate,defaultBranchRef,url` | Base/default main confirmed; private repository; configured author retained |
| Baseline `python3 app/serve.py 8765`; `curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8765/app/` | 200; original static runtime served. Original repo had no build/test/lint commands |
| `python3 --version`; `python3 -c 'import sqlite3; print(sqlite3.sqlite_version)'`; `node --version`; `npm --version` | Python3.9.6, SQLite3.51.0, Node22.23.2, npm10.9.8 |
| `env -u NODE_TLS_REJECT_UNAUTHORIZED npm ci --ignore-scripts --cache .local/npm-cache` | Lockfile install with TLS verification enabled; no install scripts |
| `npm run check` | All application JavaScript parses; no application bundler/build required |
| `python3 -m unittest discover -s tests -v` | **66 tests passed** |
| `env -u NODE_TLS_REJECT_UNAUTHORIZED npm run test:ui` | **5 browser scenarios passed**, installed Chrome, 1 worker |
| `npm audit --omit=dev` | 0 vulnerabilities (no production npm dependencies); install audit also0 |
| `git -c core.whitespace=trailing-space,space-before-tab,cr-at-eol diff --check` | Passed; existing CSV CRLF line endings retained |

The session inherited a TLS-disabling environment variable; subsequent dependency/browser commands explicitly removed it. Playwright’s Chromium download then failed with `SELF_SIGNED_CERT_IN_CHAIN`. No TLS bypass was added. Tests used the already-installed `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`. On a machine without Chrome, use approved CA trust and `npx playwright install chromium`. Browser integration tools were unavailable; direct local Playwright testing supplied the browser evidence.

No old test suite failed: none existed. During implementation, tests exposed a stale-save display/fast-click race, receipt endpoint scoping, authorization/revocation and crash recovery gaps, and a dialog backward-Tab gap. These were corrected and covered with regressions. One intermediate browser failure was the test awaiting a workspace refresh after an intentionally rejected stale command; the test now asserts412 directly. A screenshot script initially used an incorrect selector; it was corrected and the captures verified.

## Coverage

Python integration tests use isolated SQLite databases. They cover immutable evidence/assessment/finding/response records, explicit carry-forward, return/withdrawal/successor pointers, exact submitted-version approval, independent finding approval, exact authorized action terms, issuance eligibility, partial receipt2/3 vs acceptance1/3, specific assessed completion claims, verification/closure/reopening, retained deadlines/extensions, handback hashes/revisions/recipient ownership, authorized escalation and stale-deadline races.

Concurrency tests run simultaneous command retries, evidence imports and overdue jobs; one resource effect/receipt/version is recorded. Different content with one key is rejected, current role/scope is rechecked before cached results, and failed mutations roll back state/audit/outbox. Shared worker/metric predicates produce full-set count/drilldown parity. A concurrent approved extension/evaluator race leaves no stale open obligation after reevaluation.

Indicator tests cover exact decimal arithmetic, +0.7pp comparison, null/missing/zero denominators, source preference, distinct ALL/SS rules, ambiguous scope ties, half-open quarter/effective boundaries, retained historical evaluations, explicit same-day successor chains and exclusion of future draft NPLv2 from active definitions.

HTTP tests exercise sessions, role/scope errors, document content/download, exports, raw-fixture/filesystem traversal denial, unsupported client authority fields, request preconditions and cross-origin rejection. `test_restart.py` starts **two actual backend processes** against the same isolated database and verifies an approved immutable snapshot, closed action, response, closure decision, retained session, separate reviewer session and evidence content after restart.

Simulated-provider tests cover queued/running/terminal states, explicit failure/cancellation, interrupted-job recovery, transactional outbox, before/during scope+role revocation, exact authorized citations, unsupported structured and omitted numeric claims, edited-draft adoption conflicts, regeneration and preserved human edits. No real inference was performed.

The five browser scenarios cover:

1. Officer evidence → RAM carry/edit → submit → reviewer return → revise/resubmit → exact approval → propose/authorize/simulate issue → receive/assess/verify/close → reload and second permitted page. Primary action submissions are activated by keyboard.
2. All operational and preserved About routes, evidence keyboard opening/Escape/focus restoration, responsive overflow at laptop and200% equivalent CSS viewport, and two-editor stale-save text/compare recovery.
3. Explicit import preview/commit, hostile script-like evidence remaining text, asynchronous simulated failure, successful separate regeneration and explicit adoption.
4. Lost response after server-committed create → reload → recover original key → exactly one action; native unsaved dialog forward/backward focus trapping and Escape preserving text.
5. Delayed old-institution response ignored after rapid switch, group deep link/reload, and Q2 context exposing no editable Q3 assessment.

## Visual evidence and manual checks

Committed screenshots, synthetic data only:

- [Baseline RAM](screenshots/before-ram.png), captured by serving archived base `b4708b7` locally, without modifying its source.
- [Updated RAM](screenshots/after-ram.png), 1366×768: separate version cards and preserved activity×risk matrix.
- [Evidence drawer](screenshots/evidence-viewer.png), 1366×768: exact version, metadata and source lines.

Additional ignored local captures: `.local/screenshots/closed-action.png` and `.local/screenshots/zoom-200-equivalent.png`. No page overflow occurred at1366×768 or683×384 CSS viewport (the layout width available at200% zoom on a1366px display). These are responsive/keyboard checks, not a screen-reader certification or a native browser-chrome zoom recording.

Measured contrast ratios using WCAG relative luminance: navy/white16.31:1; body/canvas13.14:1; muted/white5.98:1; green status6.23:1; amber6.22:1; red6.31:1. Status text remains explicit, and operational labels/table headers/states are14px or larger.

Manual follow-up checklist: native browser200% zoom on the target officer’s machine; VoiceOver/screen-reader reading order and announcements; organization-approved identity/session/security review; actual source document formats, institutional authority/threshold/deadline validation. No external authentication/inference/dispatch/connector or production deployment verification is claimed.

## Publication boundary

No existing Actions workflows were returned. The added `.github/workflows/checks.yml` performs dependency installation, syntax/Python/browser checks and failure artifacts, with read-only repository permissions and **no deploy** step. Existing deployment scripts were inspected and never executed. Webhook enumeration was unavailable without admin scope; access was not broadened. The feature branch and draft PR are authorized; no merge, force-push, reviewer assignment or separate communication is performed. Final commit/push/PR evidence is in the final task report and draft PR.

Publication attempt: `git push -u origin feat/bsp-supervision-upgrade` returned403 (write access not granted). `gh repo view ... --json viewerPermission` confirmed READ. No remote branch/draft PR exists. Three local commits remain intact; `.local/pr-body.md` contains the prepared description for publication after write access is granted.
