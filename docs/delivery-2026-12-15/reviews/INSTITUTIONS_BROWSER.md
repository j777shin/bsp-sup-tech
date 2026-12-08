# Independent institution-workflow browser review

Reviewed exact candidate: `d61b36193a1efb861b4b7a36deaed285c07847a1` in `/Users/omakhlouk/bsp-sup-tech-institutions-review-20261208`.

**All three bounded journeys completed. No material blocker reproduced. One P3 editing issue was reproduced and reported immediately; the lead confirmed it and reported a pending repair. That later repair is not browser-verified by this report.**

Used actual Chrome/Playwright through normal visible controls, separate from the automated suites. The in-app browser execution tool was unavailable in this session. Product files were read only. Own server was `python3 app/serve.py 8861 --demo --assistant-mode demo --database .local/institutions-independent.sqlite3 --session-cookie-name bsp_inst_independent`; browser and server were stopped after review, with no listener remaining on 8861. Other previews, test ports and databases were untouched.

## Directory, navigation and applicability

- Default officer directory showed only its two permitted institutions. Full-portfolio read-only identity showed 20. Clicked every one of the 20 actual directory profile links and returned through the UI: every profile heading matched its institution; no uncaught browser errors occurred.
- Financial availability filter retained all seven partially covered institutions. No-financial-results filter correctly returned zero for this fixture. Short-name search `STB07` returned one bank; clearing restored 20. Missing financial observations did not remove institution records.
- Switched bank and quarter across insight, evidence, assessment, finding and action views. Institution navigation and route IDs followed the selected context. Q2 2026 correctly reported no saved assessment rather than displaying a Q3 assessment as current.
- Cooperative-bank IDeA displayed **Not applicable**. Switching to the explicit synthetic DSIB made IDeA available. Thrift-bank ALERT explicitly scoped itself to rural/thrift NPL and four-quarter OLS, without claiming a trained BSP model.
- Visually inspected desktop 1440×1000 and narrow 683×900. Actual BSP seal and established navy/gold branding remain. Directory and reply pages both measured document scroll/client width 683; their table content remained readable. Institution task navigation and mobile menu operated normally.

## DSIB: negative statistical flag to exact assessment review

The actual DSIB NPL screen displayed 2.27% versus 2.34%, −0.07 pp, historical median 2.855 and robust z-score −4.64. The flag remained an unusual historical movement, not automatic deterioration. Opened the captured source and verified its exact current/prior/history, `movement: improved`, negative score, exploratory cut-off and uncertainty language.

Saved a manual investigation note explicitly distinguishing unusual improvement from deterioration, then continued into Corporate lending: large corporates / credit. Manually selected the exact captured evidence, edited the rationale, retained existing ratings and saved the section. Explicitly reviewed 183 eligible unchanged carried sections and submitted. A separate DSIB reviewer saw the exact saved note in the frozen submission and approved only that displayed version. New approved version `ASV-13a87f4e8b5343b0` remained separate from applied RAM `ASV-INS-0001-baseline`; no RAM application was performed. No model request was needed.

## Thrift forecast to saved follow-up material

Opened ALERT through the institution task entry, then inspected its actual captured source: four future quarters 2026Q4–2027Q3, exploratory two-quarter holdout MAE 1.58 pp versus persistence 1.25 pp. The source explicitly disclaims a current-quarter forecast, confidence interval, significance test, trained BSP accuracy and causal/risk conclusions.

Saved an analytical capture and manual note. **Prepare follow-up with saved evidence** carried the exact capture ID and saved note into the existing action-preparation form: the correct source was checked and the preparation request matched the saved note. Preview opened that precise stored forecast/support package. A manual action was then proposed with explicit requested items; authorization remained a separate reviewer action. Issuance was explicitly simulated with no external message sent.

## Examination reply: comparison, edited wording and separate review

Recorded only the portfolio-return item, deliberately leaving board monitoring evidence missing. Institution reply evaluation displayed the exact directive, finding/terms fingerprint, received response and selected evidence. The saved deterministic comparison correctly marked the absent board evidence and showed both items **Not accepted at preparation**.

Edited and saved proposed response wording. Its immutable exact saved draft survived refresh and was shown to a separate reviewer. Reviewer recorded a wording-only decision with exact draft/hash confirmation. Returning to authorized follow-up still showed **1/2 received, 0/2 accepted, 0/1 verified**, with action in **Follow-up** and simulated issuance. Wording review did not accept evidence, verify commitments, close the action or send a response.

Exact comparison: `REPLY-c79edad0-223d-4cc5-8759-9a92fba0f643`; edited draft: `REPLY-2b781cd7-eef1-4e4a-bc64-cb19763cd7e5`; wording decision: `REPLY-44a74bc4-1193-4bca-84bc-bceacea9954e`.

## Finding and disposition

**P3 — proposed-response editor resets to the comparison template after save/refresh.** Reproduce: compare reply → edit proposed response → save → refresh as officer. The editable textarea shows `review.proposedText` rather than the latest saved draft text. The edited immutable wording remains correctly visible below in **Exact proposed response for review**, so no data loss or authority bypass occurred. `app/js/workspace/reply-review.js` renders the editor from `review.proposedText`. Expected: start the next edit from the selected saved draft, while preserving earlier versions. Lead confirmed and reported a pending repair with additional refresh/edit/review coverage; follow-up candidate verification is separate.

## Artifacts and limits

Ignored `.local/institutions-independent/` contains `journey-summary.json` with all 20 visited names and exact record IDs, plus `01-directory-1440.png`, `02-directory-683.png`, `03-dsib-source-note-1440.png`, `04-dsib-review-683.png`, `05-followup-transfer-1440.png`, `06-reviewed-reply-683.png`, `07-separate-action-controls-683.png`. Desktop directory, narrow DSIB comparison and narrow reply comparison were visually inspected. Own isolated database preserves the synthetic journey.

No live Azure inference, Power BI request, external BSP service, production publication, remote operation or role/configuration change was performed. Did not run repository test suites, exercise every named capability's dependency, or repeat later source-readiness/editor repairs. Current Azure authorization and authoritative roster/model/service dependencies remain separate. This is independent engineering browser evidence, not formal Copilot or BSP/domain acceptance.
