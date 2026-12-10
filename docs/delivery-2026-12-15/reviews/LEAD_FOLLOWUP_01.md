# Lead follow-up to supplied integration report

Delivery target: Tuesday 15 December 2026, Solution 2. Lead: `/Users/omakhlouk/bsp-sup-tech-evidence-ai`, branch `feat/solution2-delivery-20261215`.

## Evidence and scope

The user supplied a terminal/integration transcript. It ends by instructing the user to launch Copilot, and contains no completed independent Copilot findings. The expected `COPILOT_01.md` report is absent in the review checkout. Do not describe this follow-up as verification of an unavailable Copilot review or as Copilot approval.

Original combined candidate: `738578015e7d6ad8ce9c29d4d43c00263a29797b`, preserved in `/Users/omakhlouk/bsp-sup-tech-review-20261215`. Its base is `16d268f9d48d6f7e0b54c1de9c0238700390d03d`. Lead started at documentation-only successor `99509045da22e41e486f4585c95f93302ddc3c07`; no uncommitted product code existed. The 11 modified PNGs and 10 untracked screenshots in the lead checkout plus the original checkout's email remain preserved.

Verified transcript claims: Claude's source commit `f78d5ed` and integrated commit `7385780` have identical stable patch IDs and modify 14 files within the four permitted path groups only. The saved combined logs independently confirm 216 Python tests, 52 browser tests and 34/0 deterministic evaluation on 7385780. These are historical results, separate from fresh repair checks below. The transcript's only concrete product observation is focus clipping.

## Findings and disposition

| Local ID / source | Severity | Verification against7385780 | Repair |
|---|---|---|---|
| FOCUS_01 / supplied transcript | Minor | Committed683px screenshot and fresh Chrome measurement reproduce clipping: buttonRight610px, list clipRight610px, outline extent6px. The scroll container clips the global outline because the row has no inline padding. | Confirmed and fixed in129be24: row padding10px8px retains the bounded scroll list and gives the 6px outline room. Browser assertions measure actual outline extent against clipping bounds at desktop and 683px, then exercise Enter/Escape and exact-source preview. |
| RAM_STATE_01 / independent lead review | Major / P2 | Supported officer save changes a section from assessed to not_applicable with identical rationale, ratings and evidence. After exact submission/approval both workspace comparison and immutable application receipt report 0 changed sections because section state is excluded. A regression test reproduced the omission before the repair. | Confirmed and fixed in129be24: material states participate in comparison selection; updated/carried_forward_reviewed remain equivalent assessed bookkeeping. Full before/after states stay in new immutable receipts, and UI comparison/history display the section state. |

Repair candidate: **`129be24e6a8d9dfef6f8520622dbbbd6b357eea5`**. No API request shape, permission, approval, schema, framework or provider change. Old immutable versions/receipts are preserved. Source paths: `app/backend/ram_application.py`, `app/js/workspace/ram-application.js`, `app/styles.css`; checks in `tests/test_ram_application.py` and `tests/ui/{ram-application,action-assistant}.spec.js`.

## Checks and artifacts

- New state-only regression failed against the original implementation, with expected changed section absent. After repair, 10 RAM tests pass in 9.599s. Coverage adds not_applicable→evidence_missing→updated exact-version applications, receipt equality after restart and a negative control for bookkeeping-only carry-forward.
- Focused browser run on 129be24:3 passed in 30.5s (existing connected journey, narrow keyboard/source preview, expanded RAM scenario including a state-only successor, approval, application, export and reload). Desktop/multi-source focus geometry is additionally covered by the full action-source scenario.
- Explicit deterministic service evaluation: 34 passed / 0 failed. JavaScript parsing, 50-row requirement references and scoped whitespace pass. Live inference is not established by these checks.
- Fresh desktop pending-state and 683px applied-state screenshots, plus repaired focus-ring screenshot, were visually inspected. Test artifacts/logs are in `/Users/omakhlouk/bsp-sup-tech-verify-review-20261215/.local/delivery-2026-12-15/review-followup/`; original review checkout stays at 7385780. **Full Python suite: 218 passed in 132.786s. Full browser suite: 52 passed in 3.2m**, both on 129be24; no retries or disabled assertions. The three inspected after-repair screenshots are saved as new `docs/screenshots/delivery-2026-12-15/followup-*` files, preserving all previous screenshots.
- Independent read-only repair review found no concrete defect in state normalization, escaping, receipt snapshots or focus padding. It was not a Copilot review and did not rerun tests.

## Delivery status and next tasks

Working locally: scoped exact evidence/preview/search/count/selection guards, deterministic assistance/manual fallback, saved editable assessment, frozen independent review, separate controlled RAM application, action authorization/simulated issuance, response/verification/closure, persisted history and actual export. CLAUDE_01 is integrated; sign-in is not an outstanding blocker for that completed task.

Blocked release dependencies: approved Azure text-generation endpoint/deployment/API/auth/network; approved private full-stack hosting target/access route. Fresh provider status is configured=false, executionMode=not_configured, connectionVerified=false; no live call attempted. Enterprise identity, official institutional updates and real dispatch remain unconfigured/simulated. Domain/product acceptance, live factual-quality evaluation and release rehearsals remain pending.

Next ready engineering task: **EVAL_01**, inventory the existing 34 mechanical evaluation checks against the planned 24-case corpus, define 16 development fixtures/expected outcomes and reserve 8 independent challenge cases; keep model-quality scoring separate from fixture validation. Packet: `../tasks/EVAL_01.md`. Independent full candidate review is also ready through `../tasks/COPILOT_02.md`; it has not been launched here.

Local preview 8790 was restarted with its original database/cookie. HTTP200 and deterministic_demo mode were verified; all 14,384 stored domain records have identical bytes/revisions before and after restart. Original22 file hashes remain unchanged. The new review checkout is clean at 129be24; its 20 generated PNGs were archived before restoring only those test outputs. No push, main merge, remote review invocation, infrastructure change or publication occurred.
