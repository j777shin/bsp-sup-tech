# Independent analytics browser review

Browser-reviewed candidate: `79a5cd2a28baf90500f8579bf9c2dc46c2d4b25c`.

**No material product blocker reproduced in this bounded journey.** Native Chrome/Playwright was used through normal UI controls, separately from the automated suites. The in-app browser execution tool was unavailable after tool discovery. No product files, tracked screenshots, colleague data or test ports were changed.

## Isolation and completed journey

Own server: `python3 app/serve.py 8861 --demo --assistant-mode demo --database .local/independent-analytics.sqlite3 --session-cookie-name bsp_independent_analytics`. Own Chrome context at 1440×1000 and 683×900. Browser and server were stopped after review; port8861 has no listener.

- Default analysis displayed the officer's two permitted institutions. Visually checked the actual BSP seal, navy/gold branding, readable charts and navigation.
- Chose the full-portfolio read-only identity, then Q2 2026 / Rural / ROA / Sample Valley Rural Bank. Downloaded the actual CSV: one data row, INS-0012, 1.34% ROA, previous1.4%, change−0.06pp; filter/table/source agreed. Missing values elsewhere remained em dashes.
- Drilled into the institution and clicked historical Q3 2024. The source became `IV-0012-ROA-2024Q3`, 1.18%, previous1.22%, change−0.04pp. Back retained Rural, the selected institution, ROA and the clicked historical period. At683px, document scroll/client width were both683; visually checked the responsive filter/cards layout and used the mobile navigation toggle.
- As officer, changed the synthetic NPL working input from6.8% to7.4%. The source/movement became7.4% versus6.1%, +1.3pp. The original source identity/history and separate applied RAM baseline remained visible. Saved an analytical capture and a manual investigation note; refresh preserved the exact note.
- Continued with saved material into assessment. Selecting Retail lending / credit preselected the exact capture evidence and copied the manual note into instructions. Used explicitly labeled **deterministic demo**, edited the proposal to the saved note, reviewed citations/gaps and explicitly adopted it. No live Azure inference was requested.
- Explicitly reviewed the23 eligible unchanged sections, submitted, switched to reviewer and inspected the changed rationale. Approved the exact Version2. The application panel correctly kept RAM atVersion1 until separate comparison, attestation, rationale and exact version/hash confirmation. Applying produced matching Version2 and one application receipt.
- Proposed a manual action, saved a communication draft, downloaded it and opened the standalone HTML in Chrome. Visible BSP artwork loaded (715×429 source image). The file contains `COMM-a3c4746dc12d42f3`, action terms hash, approved assessment `ASV-8a8c4b63721c4672`, 7.4%/6.1%, the saved rationale and explicit synthetic/not-official/not-sent wording. Its exact saved action state is `proposed`; authorization/issuance was not claimed or exercised. No uncaught page errors were recorded.

## Minor observations

| Severity | Reproduction / actual | Expected polish |
|---|---|---|
| P3 | Download a communication while the action remains proposed: the deadline column says **Effective approved due** despite no action authorization. The prominent draft disclaimer and saved proposed state are present. | Use a neutral effective-date label or qualify unapproved terms. |
| P3 | Open that HTML's assessment-context table: `carried_forward_reviewed` is rendered as a raw state identifier and wraps heavily in the narrow state column. | Render the established human-readable state label. |

## Evidence and limits

All local artifacts are in this checkout's ignored `.local/independent-analytics/`: `01-default.png`, `02-filtered-683.png`, `03-investigation-683.png`, `04-assessment-handoff-683.png`, `05-applied-683.png`, `06-opened-communication.png`, `filtered-rural-roa.csv`, `communication.html`. Default, narrow portfolio/investigation and downloaded communication screenshots were visually inspected. The isolated database retains the synthetic review history.

Read the separate `ANALYTICS_NATIVE.md` review: it records correction-race/source guards reproduced from `d1bb162011789c3e90b293c2e5d875deea20da20` and verified resolved at `0a4679849a028e01a714f61edb3c5c1203c5c97b`. Those later repairs and final `dd4f960` were **not browser-retested here**; their independent isolated code/test evidence remains separate from this fixed79a5cd2 journey.

Not performed: fresh live Azure inference (the separately diagnosed401 authorization blocker remains), full UI/Python/evaluation suites, deployment, action authorization/issuance/closure, or independent Power BI canvas-value/access-boundary verification. A genuine Power BI rendered-status message was observed with full-portfolio identity, but no claim of visual report validation is made here. No formal Copilot or BSP/domain acceptance is established by this synthetic review.

## Lead disposition after the independent review

Both P3 presentation observations are repaired in30d9e096f6b86196847ef4c38df4d1a1f97cf134: the neutral “Effective due” heading makes no approval claim, and assessment/verification state identifiers render as readable words. Immutable source/action/assessment records and hashes are unchanged. Lead ran13 capability/communication Python checks and a focused browser follow-up; see verification.md for actual results. This disposition is by the lead and does not expand the independent review's fixed79a5cd2 scope.
