# CLAUDE_RAM_01 handoff — configurable RAM calculation for BSP's automated-RAM request

Task: BSP's 10 December request (materials in the ignored local `refs/BSP_1210/`) for an automated RAM with examiner judgment, clickable cells and approval. Base `e9c94bd` (current `main`, merge of PR #3) · Branch `feat/ram-methodology-engine` · Folder `/Users/jshin6/code/bsp-sup-tech-ram` (git worktree of the same repository).

Authority: this is outside the CLAUDE_01 packet's permitted paths. Jeongmin explicitly authorized a "full first slice" in chat on 10 December, including backend, config and the assessment screen, and chose "average, and flag it" for the workbook's summed inherent risk. No push, PR, merge or deployment was made. The lead should review the shared-file changes listed below before integrating.

Commit identity: one commit on the branch contains the implementation, the tests, this handoff and the status entry, so the branch HEAD is the implementation commit (`git log -1 --format=%H feat/ram-methodology-engine`).

## What changed

- `config/methodology/bsp-ram-interim-v0.1.json` (new): BSP's interim workbook `RAM_Type_Formula_v2_DSP_version.xlsx` (SHA-256 `f2e13ccc…dadf52f`) as data:
  - rating scales with BSP labels (stored codes are unchanged, so `needs_improvement` displays as "Inadequate");
  - BSP risk columns (Market conduct; Bank-wide risks (MLTFPF));
  - the net-risk heat map;
  - the Compliance × Internal Audit decision tree;
  - aggregation (linear or exponential averaging, ties toward the worse rating);
  - institutional support components;
  - the Upper/Lower Tier composite matrix;
  - the judgment policy;
  - eight open questions for BSP.
  It is labelled `interim_unvalidated`.
- `app/backend/ram_engine.py` (new): a pure engine that validates the methodology and fingerprints it with `digest`. It calculates:
  - cell net risk;
  - activity net risk (averaged inherent risk × averaged QRM, adjusted by the decision tree when Compliance and Internal Audit are rated);
  - importance-weighted columns and overall net risk;
  - overall support and the composite.
  It also reports differing and unexplained cells and issues (missing importance, control functions not recorded, mandatory ALM missing).
- `app/backend/workflow.py`:
  - New editable section field `judgmentReason`.
  - A save that changes a RAM cell's ratings so the recorded net risk differs from the calculation returns `422 JUDGMENT_REASON_REQUIRED`. A reason that no longer applies is dropped.
  - Untouched earlier judgments are never blocked.
  - `assessment.submit` freezes `ramCalculation` into the immutable version (so the content hash covers it) and adds `methodology.ramMethodology` {id, version, hash, status}.
  - The seed `policyStatus` text is updated. The module docstring no longer says no rating is computed.
- `app/backend/service.py`: the workspace payload adds `ramCalculation`: the methodology summary plus calculations for the draft, submitted, approved and applied versions. Frozen versions are returned as frozen; older versions are recalculated for display and flagged `appliedRetrospectively`.
- `app/js/workspace/ram-calculation.js` (new) and `app/js/workspace/assessment.js`:
  - The RAM working paper shows a "Calculated RAM ratings" panel (overall net risk, overall support, composite with tier, examiner differences, issues, methodology and open questions). The review screen shows the same panel for the submitted version.
  - The matrix shows BSP column labels, a "Calculated X · judgment recorded / no reason recorded" marker on differing cells, a calculated activity-net-risk column and an overall row.
  - The cell panel shows a BCB-style header (institution, activity/risk, status, prepared by, reviewed by), the rating basis, the editor with a live calculated hint and a "Use calculated net risk" button, a judgment-reason field, and the version history of the cell.
  - The editor's old "copy illustrative net risk" note is replaced. Its matrix differed from BSP's heat map in 5 of 16 cells. The original `ram-context.js` reference panel is kept unchanged.
- `app/assessment.css`: styles for the above, inside the existing assessment stylesheet.
- `Dockerfile.demo`: copies `config/methodology/` so the container demo can load the methodology.
- `tests/test_ram_engine.py` (new, 12 tests): golden values from the workbook's cached results (heat map, row-20 columns, U29 composite), the documented sum-versus-mean difference on the ALM row, tie rounding, exponential averaging, validation rejections, and workflow integration (reason required, unrelated saves unblocked, frozen calculation and fingerprint, content hash).
- `tests/ui/ram-application.spec.js`: its one save that changes inherent risk now includes a `judgmentReason`, since the new rule applies.
- `docs/implementation-status.md`: dated entry.

## Checks actually run in this worktree

- `python3 -m unittest discover -s tests`: 300 tests passed (288 existing + 12 new).
- `python3 scripts/evaluate_demo.py`: passed, 34/34.
- `npm run check`: all application JavaScript parses.
- `git -c core.whitespace=trailing-space,space-before-tab,cr-at-eol diff --check`: clean.
- Browser, manual, on an isolated preview (`app/serve.py 8796 --demo --assistant-mode demo --session-cookie-name bsp_ram_engine_preview --database .local/ram-engine-preview.sqlite3`), as officer on Sample Thrift Bank 07, ASM-INS-0007:
  - The calculated panel showed overall Low, support Acceptable, composite Robust (Lower Tier: Stable), and 1 differing cell (SME lending / credit, carried High against a calculated Above average).
  - Changing that cell's inherent risk to Moderate while keeping High was blocked in the browser. With the browser check bypassed, the server returned the 422 message.
  - With a reason, it saved; the matrix showed "judgment recorded" and the summary showed no unexplained differences.
  - The matrix headers wrap and the page has no horizontal overflow at the pane width.
- **Not run:** `npm run test:ui`. `npm ci --ignore-scripts` failed with a network error (registry unreachable from this machine) and no Playwright installation exists locally. The updated `ram-application.spec.js` and any UI spec touching the matrix need a run by the lead.

## Limitations and integration notes

- **Methodology is interim.** The rules are unvalidated BSP proof-of-concept logic and must be swapped for the official RAM when Management approves it. The swap is a new JSON file with a new version; existing frozen versions keep their fingerprints.
- **Deliberate difference from the workbook.** Activity inherent risk is averaged; the workbook sums it (RAM!U11:U19). See `aggregation.activityInherentRiskNote` and the open questions.
- **Synthetic data has gaps.** It has no Compliance or Internal Audit ratings and no ALM (Liquidity, IRRBB) rows, so the decision tree is not applied and an issue is shown. 91 of 451 synthetic cells were generated with the earlier matrix and display as differing; the data was not regenerated.
- **Composite overlays still use the earlier scale.** They use strong…critical, while the calculated composite uses BSP's Robust…Distressed.
- **Not in this slice:**
  - indicator-to-rating prepopulation;
  - Excel, PowerPoint or PDF working papers and SharePoint links;
  - multi-level approval;
  - making "approval updates the RAM" a policy choice (the separate `assessment.applyRAM` step is unchanged);
  - an admin screen for editing the methodology;
  - Azure hosting.
- **Lead-owned files changed:** `workflow.py`, `service.py`, `assessment.js`, `assessment.css`, `Dockerfile.demo`. The API payload gains `ramCalculation` and the section schema gains `judgmentReason`; both are additive.

## Diagram update (10 December 2026)

New decks `docs/review/revised/pptx/{workflow,capability-map,architecture}-1210.pptx` bring the 1209 decks in line with this slice. The 1209 files are unchanged. Only `ppt/slides/slide1.xml` differs in each.

- **Workflow:**
  - The Assessment and RAM step now reads "Calculated ratings, judgement with a reason if it differs, evidence and cited draft." It replaces "No computed rating".
  - The approval decision now reads "Exact version → RAM".
- **Capability map:**
  - The "Indicators already in the RAM" card is now "Calculated RAM ratings", still PARTIAL. Its to-do is BSP validation of the method and the indicator definition version.
  - The judgment card requires a reason when net risk differs from the calculation.
  - The approval card says submit freezes the RAM calculation and the reviewer applies the approved version.
  - The one-task narrative mentions the calculated rating.
- **Architecture:**
  - Module 03 lists "Calculated RAM" and `ram_*.py`.
  - Shared controls list RAM method versions.
  - The users card adds the DSIB, NBFI and portfolio-analyst demo identities.
  - The fixture reads "20 fictional banks and 1 NBFI".

Checks:
- Each zip passes its integrity test.
- Every XML part parses.
- Each deck has the same part list as its 1209 original.
- Shape ids are unique.
- Text heights match the originals in an approximate HTML render.

Not done:
- The skill's `validate.py` was not run because `defusedxml` and `lxml` are missing.
- PowerPoint/LibreOffice rendering was not checked because neither is installed.
- The 1208 PNG exports were not regenerated.
- Other drift was not audited, such as the workspace count and the Power BI embed.
