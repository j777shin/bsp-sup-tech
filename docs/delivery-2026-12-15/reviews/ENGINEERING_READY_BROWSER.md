# Independent browser review — engineering-ready increment

Browser-reviewed candidate: `b845875179bd24f2568c64c769ef420445e80e7f`.

Comparison base: `1ed44b4e1d1d1766528e46fa68802a77b2d94bc7`.

**No material UI or normal-journey blocker reproduced.** This report covers the fixed b845 candidate only. The lead subsequently reported backend repairs at `fd59b5c199ccb25f06e987522851662c86344cb9` for incompatible past-due definitions and duplicate JSON keys; those exceptional-source paths and the later candidate were not browser-tested here.

## Isolation

Created an exact `git archive` in this folder's `snapshot/`; only `node_modules` is linked to the lead's installed dependency directory. Own server used port 8874, database `snapshot/.local/independent.sqlite3`, cookie `bsp_b845_independent`, explicit `--demo --assistant-mode demo`. Used a fresh Chrome context and visible UI controls at 1920×1080 and 683×900. Product code and all existing worktrees/data were unchanged. Browser and owned server were stopped after review.

No live model request, Power BI embed/token request, other external service request or remote Git action was performed. A browser-only guard prevented accidental Power BI embedding; its request count remained zero.

## Completed checks

- **Scope and directory:** default officer saw two institution rows with role, explicit server-authorized scope and a direct wider-role button. The dialog named INS-0007/INS-0011 and explained the read-only portfolio and NBFI case identities. Choosing the read-only portfolio displayed 21 rows. NBFI type filter returned one matching institution out of 21 authorized; Clear directory filters restored 21. Opened every actual profile link and returned through the UI: all 21 headings matched, including Sample Bayan Pawnshop.
- **Bank/NBFI/period context:** NBFI financial analysis switched to INS-0007's bank analysis with 6.8% NPL and exact Q3 source, then Q2 displayed 6.1% and the Q2 source. Evidence switched back to the correct NBFI documents and owner. Q2 NBFI assets were 120.00 PHP million; Q3 were 150.00. Unsupported Q2 2024 showed no return, location or preparation form. Switching a bank assessment view to the NBFI displayed an explicit bank-screen applicability guard, without a bank RAM. IDeA and ALERT both displayed Not applicable for the NBFI.
- **NBFI source and calculations:** opened the actual Q3 source viewer and inspected the fictional JSON figures, declared past-due definition and raw addresses. Current financial cards agreed with source figures: assets 150, pledged advances 125, past-due 15, ratio 12.00%, cash/payables 12/12 = 1.00. Prior/change and the arithmetic consistency disclaimer were visible. Financial documentary quality was explicitly unverified, with no regulatory threshold or rating claim.
- **Location preparation:** raw QUEZON CITY/NCR and q.c./ncr inputs remained visible beside candidate Quezon City/NCR. Both branches said PSGC Not assigned and required human/official verification. The UI explicitly disclaimed geocoding, official PSGC validation and geographic risk classification.
- **Editable follow-up and exact review:** NBFI officer saved custom information-request wording and 23 December due date against two exact source versions. Refresh restored that wording. A second edit created a distinct immutable version. A separate NBFI reviewer reviewed the second version: its form hash matched that saved draft; confirmation stated no issuance, evidence acceptance or RAM update. Returned decision matched the draft hash and `noAuthorityTransition: true`. The NBFI workspace still contained zero Action, Assessment, RAMApplication and Observation resources. Earlier wording remained visible separately; dispatch mode was `not_sent`.
- **Available bank tasks:** task choices now lead with actions rather than unexplained acronyms. The execution note distinguishes unavailable BSP services, deterministic local operations, human-authored notes and actual model execution. Created two deterministic analytical captures; evidence labels contained distinct short IDs and saved times. Saved a BRAINS preparation note using one exact capture; its record stated `human_authored`. No inference action was used.
- **Portfolio separation:** the wider identity's native analytics showed 20 matching / 20 authorized banks and explicitly separated NBFI metrics. Filtering Thrift showed five matching / 20 authorized banks. Clear analytics filters was available. NBFI was absent from the bank-type selector and bank analytical universe.
- **Visuals:** inspected the NBFI source, reviewed wording and candidate locations at desktop/narrow sizes. Actual BSP branding remains. At 683px, both document width and client width were 683; institution tabs wrapped, with tab scroll/client widths 613/613 and Actions & follow-up visible. No uncaught browser errors occurred.

## Minor polish observation

NBFI reported-item labels expose mechanical casing such as `pledged Advances`, `past Due Advances` and `short Term Payables`. Values and declared formulas are clear and consistent; human-readable casing would improve presentation. This is nonblocking polish, not an arithmetic or authority finding.

## Evidence and limits

`record-ids.json` records all 21 visited names, both NBFI draft hashes/source references, exact decision ID, authority-resource counts, capture identities, saved task-note ID and zero page-error/embed-request counts. `artifacts/` contains eight screenshots covering default/full scope, exact NBFI source, reviewed desktop/narrow wording, candidate locations, task labels/wrapped navigation and the bank-only analytics view. The isolated database remains in `snapshot/.local/`.

Not run: repository suites, live Azure or Power BI validation, deployment/hosted access, malformed/corrected-source API challenge cases, or the later fd59 candidate. This is independent engineering browser evidence, not formal Copilot, supervisory/domain acceptance or proof of live service connectivity. The lead's later source-contract repairs require their own verification record.

Lead archive location: `/Users/omakhlouk/bsp-sup-tech-publish-20261208/.local/engineering-ready-20261208/independent-browser-b845/`. Sanitized record IDs are also linked from the current handoff; selected screenshots are committed in docs/screenshots/engineering-ready-2026-12-08/.
