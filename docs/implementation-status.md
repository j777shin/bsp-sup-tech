# Supervision upgrade — implementation status

Local implementation is complete for the authorized synthetic demonstration. F01–F07 and F08’s simulated-provider boundary are implemented; institutional policies and external/production integrations remain explicitly unvalidated/unconfigured. No live deployment, shared database, external communication, paid infrastructure or public copy was created.

Base: `b4708b7` (`origin/main`); branch `feat/bsp-supervision-upgrade`. Checkout initially clean, configured Git author retained. No applicable AGENTS.md or original CI/package manager/lockfile/backend was found. Python 3.9.6 / SQLite 3.51.0 / Node22.23.2 / npm10.9.8 verified. Existing HTML/CSS/ES modules retained. Development verification adds npm/Playwright with a committed lockfile; application runtime remains dependency-free.

## Observed audit and resolutions

| Observed checkout defect | Resolution / evidence |
|---|---|
| `app/js/data.js`: writes mutate browser memory and vanish on reload | `app/backend/core.py`, `service.py`, `workflow.py`: SQLite aggregates, atomic receipts/audit/outbox; legacy layer read-only |
| `app/js/main.js`: persona dropdown implies Active Directory | Explicit local synthetic identities, hashed expiring server-session cookies, institution and role authorization in `service.py`/`http.py`; demo flag required |
| `app/js/screens/w2.js`: one mutable RAM, client review, unvalidated averaging | Separate approved/draft/submitted records, exact immutable snapshot review, full baseline comparison, explicit judgments; current UI in `workspace.js` |
| `EvidenceItem.file_ref`: placeholder PDFs | Real inspectable synthetic plain text, immutable versions, precise line locators, safe content/download endpoints |
| `INS-0007`: rural name with thrift type/peers | ID/classification retained; generator, JSON and named CSV fixture references corrected to Sample Thrift Bank — Review Fixture |
| Independent review: command key could be reused with another command | Endpoint-scoped key receipts, mismatch checks, current-role reauthorization; regression tests |
| Independent review: scoped About metadata exposed other institutions | Filter scenarios/counts/groups and redact unauthorized group lead IDs; raw fixture/file paths inaccessible over HTTP |
| Independent review: queued generation could starve after revocation; crash left running forever | Fail/acknowledge revoked runs, recheck scope/role after provider, honest interrupted-run recovery, transactional outbox |
| Browser: fast click after refresh silently ignored while prior save remained busy | Global busy state/control disabling through completion; prior outcome cleared on next command |
| Browser: native confirmation’s backward Tab could leave dialog controls | Explicit focus loop, Escape and focus restoration; keyboard regression |

## Requirement coverage

| ID | Implementation / evidence | Acceptance evidence | Status / limits |
|---|---|---|---|
| F01 | `main.js`, `service.py`: operational navigation, About, legacy paths, authorized institution/group/quarter/concern/assessment context | Browser route sweep, delayed context response, group reload, server relationship/role tests, preserved edits/unknown-save recovery | Implemented locally. Group context shows authorized members; no invented group rating/aggregate assessment |
| F02 | `styles.css`, `workspace.js`: navy tokens, semantic forms/tables, matrix, responsive evidence panel, real empty/error/conflict/busy states | 1366×768 plus 683×384 CSS viewport (200% layout equivalent), primary journey actions activated by keyboard, evidence Escape/focus, native dialog trap, no page overflow | Implemented; native browser chrome zoom and screen-reader audit remain manual checks; no production accessibility certification claimed |
| F03 | `workflow.py`: preserved RAM/support/overlays, explicit section states/carry review, immutable submissions, exact reviews, terminal pointer clearing, separate finding wording approval | Return/revise/resubmit/approve, stale exact approval, no competing draft, immutable hash/storage, independent actor, rollback | Implemented with simple server-enforced demo roles, not enterprise authentication |
| F04 | `evidence.py`: metadata/content/version/precise citation, preview+commit, row errors, limits, hash dedupe, correction notices | Import concurrency, path/format rejection, script rendered as text, frozen locator manifest, permission content/download/export checks | Implemented for plain text; other formats honestly rejected with conversion fallback |
| F05 | `indicators.py`: approved/effective definition selection, decimal observations, rule families/scopes, ambiguity, null quality, reviewer rule successors | 0.068 vs0.061 =+0.7pp, source preference, zero denominators, effective/quarter boundaries, same-day explicit successors, draft NPLv2 excluded | Implemented. Thresholds/precedence/formula require BSP validation; source connectors unconfigured |
| F06 | `workflow.py`, shared evaluator: exact action authorization/issuance, immutable responses/adequacy, item coverage, owners, effective deadlines, verification/closure/reopening, authorized escalation, exact handback acceptance | Complete browser journey, actual backend restart+second session, 2/3 received vs1/3 accepted, extension/evaluator race, no automatic escalation/closure, handback stale-manifest tests | Implemented. Dispatch is simulated or manually recorded; no outbound communication. Exceptional closure deferred per brief |
| F07 | `service.py`: single snapshot/predicate for metrics/drilldowns/worker, explicit feature/data/identity modes, fixed business clock | Full eligible-set counts, distinct reviews/commitments, issuance eligibility, deduplicated jobs, extension race, scope parity | Implemented. External queue metrics explicitly unavailable; open-work metrics disclose all originating quarters |
| F08 | `generation.py`: provider interface, immutable authorized manifest, queued/running/terminal runs, citation/numeric checks, explicit adoption, provenance | Failure, cancellation, crash recovery, before/during scope+role revocation, unsupported numeric prose, stale adoption and preserved edits | Simulated adapter working. No live inference; real provider and institution connectors await authorized configuration/specifications |

## Verification and artifacts

See [verification evidence](verification.md) for exact commands, counts, failures corrected and manual gaps. The final checkpoint comprises Python integration tests, JavaScript syntax checks, Playwright browser journeys, dependency audit, whitespace/secret/diff review and reviewed CI triggers. Representative synthetic [before RAM](screenshots/before-ram.png), [after RAM](screenshots/after-ram.png) and [evidence viewer](screenshots/evidence-viewer.png) screenshots are committed. Early baseline `python3 app/serve.py 8765` and curl returned200; no original test/build/lint tooling existed.

## Business and external dependencies

Await BSP confirmation: authority matrix; legal deadlines; thresholds; rule scope precedence; SAFr scales/aggregation; overlapping NPL formula inputs; exceptional closure policy/metrics. These are business-validation dependencies, not invented implementation rules. Demo policies are identified as such and threshold successors are configurable. No source-system APIs or live-provider credentials were invented. Background meeting titles/dates were brief context only, not personally inspected evidence.

The production Docker/Compose/nginx deployment remains unchanged and static-only. It cannot host this backend; production hosting/authentication/security/migrations need a separate reviewed deployment change. This feature branch has verification-only CI and must not be deployed using legacy scripts.

## Continuation checkpoint

Use `python3 app/serve.py --demo` → http://127.0.0.1:8765/app/ . Officer/reviewer scopes are INS-0007/INS-0011; restricted officer scope INS-0001. [README](../README.md) contains the repeatable journey, actual setup commands and safe reset; [CONTRIBUTING](../CONTRIBUTING.md) describes separate short-lived branches/worktrees and PR review. SQLite schema v1 is additive; no previous deployed DB existed. Scratch implementation databases were local-only and reset to the final seed. Future schema/seed revisions require explicit migrations.

Publication checkpoint is recorded in the draft PR and final report (commit SHA is intentionally not self-embedded). GitHub connector returned404 for this private repository; existing local GitHub CLI access succeeds. Remote main confirmed via fetch/`gh repo view`. No existing Actions workflows were returned; the new workflow runs checks only. Webhook enumeration requires unavailable admin scope; no access was broadened. Publication attempted: `git push -u origin feat/bsp-supervision-upgrade` returned403, “Write access to repository not granted.” The configured GitHub account has `viewerPermission: READ`. No remote feature branch or draft PR was created; no fork or alternate account was used. The finished branch/three local commits are retained. After a repository administrator grants write access, run the same push command, then `gh pr create --draft --base main --head feat/bsp-supervision-upgrade --title "Add persistent supervisory workflow and workspace" --body-file .local/pr-body.md`. The complete draft PR description is prepared in ignored local storage.
