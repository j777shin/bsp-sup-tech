# Engineering review handoff — 8 December 2026

Same [PR #3](https://github.com/WBG-ITS-Innovation/bsp-sup-tech/pull/3), `feat/solution2-connected-workflow`, starting verified head `1ed44b4e1d1d1766528e46fa68802a77b2d94bc7` with both checks green. Planning target remains **Tuesday 15 December 2026**. Current product candidate **62de5e7cdf0058efff5388e31e956e21fa6edbf9**. Final pushed head, CI run links and engineering-ready flag are reported on the PR; this record freezes the tested product, separately from external-demo acceptance. No merge, deployment, role assignment or external message.

## Role, scope, filters and preview

**Preview:** http://127.0.0.1:8851/app/ from `/Users/omakhlouk/bsp-sup-tech-publish-20261208`, database `.local/analytics-review.sqlite3`, cookie `bsp_analytics_review`. The process was restarted with the existing approved Azure endpoint/deployment/auth configuration; existing data was not reset. Served JS/CSS/brand bytes are checked against this checkout. Backend is unchanged since fd59; subsequent commits only change tests, one inquiry link and layout.

“2 of2 permitted” describes an assigned role, not the master: default **Lara Santos / officer**, INS-0007 and INS-0011. **Teresa Villanueva / reviewer** has the same two-bank scope. A fresh default session uses Q3 2026, blank search and all permitted type/group/availability filters. Existing sessions can retain their selected filters. The new directory names the current role, distinguishes matching rows from authorized scope, provides Clear directory filters and a direct wider-role shortcut. Demo settings lists the actual current institution IDs. Server authorization is preserved.

**Wider view:** Institutions → **View role and scope / choose wider read-only portfolio** (or top-right identity menu) → Demo identity **Portfolio analyst · read only** → clear directory filters. This role sees21 fictional institutions, not permission to edit them. Native bank analytics remains20. Select **NBFI case officer** for the one NBFI working case; **NBFI case reviewer** records its separate exact-wording decision. Existing bank/DSIB role scopes are unchanged.

**Three short steps:** (1) Choose the read-only portfolio, open a bank's financial analysis and exact source; the Power BI tab uses explicit quarter/type/bank/metric filters. (2) Choose NBFI case officer, open Sample Bayan Pawnshop/Q3, inspect financial and raw/candidate location evidence, and save editable follow-up wording. (3) Choose NBFI case reviewer and review that exact saved wording. Nothing is dispatched; bank RAM remains a separate authorized operation in the bank workflow.

An explicit credential-free offline preview remains at8830, same preserved `.local/publication-preview.sqlite3`/cookie `bsp_solution2_publication`, `--assistant-mode demo`. README's separate8860 startup is also supported; deterministic assistance is simulation, not live AI.

## Actual coverage and NBFI journey

**21 fictional records:20 banks +1 NBFI.** Bank types remain3 universal/commercial,3 cooperative,2 digital,5 thrift,7 rural; the new explicitly fictional **Sample Bayan Pawnshop / NBFI-0001** has Q2/Q3 2026 documentary returns, raw branch addresses and a declared management past-due definition. No actual licence, official institution ID, complete BSP roster, approved NBFI regulatory metric schema or peer/model coverage is asserted.

Original `synthetic/output/dsp_synthetic_data.json` and published Power BI source/model metadata remain byte-identical. The directory composes `synthetic/nbfi_demo.json`; a separate missing-only import adds exact unverified EvidenceDocument/Version records on fresh and already-seeded databases. It never runs bank seeding for the NBFI. Preview upgrade preserved all **12,041 pre-existing bank resources byte-for-byte**. Existing worktrees and all 24 preserved local files remain unchanged.

**TANAW-inspired local analysis:** assets PHP150m versus120m (+30m), past-due pledged advances15/125 =12.00% versus7/90 =7.78% (+4.22pp), cash/payables12/12 =1.00× versus18/10 =1.80× (−0.80×). Figures and formulas are source-linked and deterministic. Liabilities of PHP105m plus equity of PHP45m reconcile to assets of PHP150m; the balance check is arithmetic, not audit verification. No bank NPL/CAR/LCR, bank thresholds, official rating, IDeA or ALERT applies. Incompatible past-due definitions suppress prior/change and expose both definitions; duplicate JSON fields require source review rather than last-value selection.

**SENTRIX-inspired local preparation:** retain raw q.c./QUEZON CITY and ncr/NCR beside candidate Quezon City/NCR. PSGC codes remain **null / unverified**, with an explicit official-lookup dependency. No geocoding or geographic risk classification is claimed. Both remain supporting systems, not AI agents or actual BSP connections.

The normal-UI journey is source → exact financial/location facts → human-edited request wording/due date → immutable saved version/hash/sources → separate reviewer. Two exact versions survived refresh in independent review; reviewer decided the second hash. It remained `not_sent`, `noAuthorityTransition=true`, with zero NBFI Action, Assessment, RAMApplication or Observation records. [Independent record IDs](../reviews/ENGINEERING_READY_RECORDS.json): second draft `NBFI-1196d046-2cbd-48a3-835f-275e0a48e769`, hash500b59f300f990b0d2ef47a3c4242ec4129f3d5f651b538b5a5e1e85478ba5af; decision `NBFI-ec1c008f-bc10-4502-8699-4fc689637af9`. Exact current/prior sources: EVDV-dd8d7df706022daa057cd8ff / EVDV-7fe38d341b378e8bf9e5d21c.

The shared8851 preview contains one explicitly synthetic **pending** version, `NBFI-b63dab86-3c75-4f5c-a81a-0554596d2ac3`; it is not sent or approved. Repeated walkthroughs preserved it. Existing bank/examination examples and earlier approvals remain untouched.

## Executable capability coverage

Reuse [the sourced10+7 mapping](../reviews/INSTITUTIONS_SOURCE.md) and current application catalogue. **Zero actual connected BSP AI services.** The following records describe executable local work; a card is not counted as an integration. Prototype scope restrictions are not new assertions about BSP-wide eligibility.

| Capability | Executable input → result → saved/reviewed use | Actual execution boundary |
| --- | --- | --- |
| FSS Virtual Assistant | Scoped current-period question terms → exact matching source lines → officer saves exact-source working material; bank assessment handoff retains every chosen current source | Deterministic lexical retrieval + human note; no generated policy answer |
| FLORA | Internal training/access/handoff query → matching repository procedures/source links | Deterministic local procedure finder; no FOSD/Copilot Studio connection |
| ERRA | Exact directive/reply/source versions → requested/received comparison → editable immutable response wording → separate exact review | Deterministic coverage; no semantic adequacy or issuance decision |
| FSS-DRAFT | Deliberately chosen assessment section/sources → editable proposal → adoption/submission/exact human review; RAM separate | Explicit demo runs are deterministic simulation. Current8851 live Azure path fails authorization; saved execution, not configuration, proves a response |
| BRAINS | Bank source/assessment/open-work facts → editable human scoping material → exact-source note | Deterministic readiness + human authorship; no official or automatic examination scope |
| IDeA | Explicit synthetic DSIB INS-0001/NPL history → median/MAD atypicality → exact capture/manual or provider-assisted explanation → assessment | Executed illustrative statistical baseline; not trained BSP IDeA |
| BSFI-PULSE | Fictional bank market headline/excerpt → declared term counts → derived versioned evidence → working assessment | Illustrative token/term-count example; no learned sentiment or live feed |
| ALERT1.0 | Rural/thrift comparable NPL history → four-quarter OLS/holdout/persistence facts → capture/note/follow-up | Illustrative baseline, not BSP forecasting; no NBFI or unsupported-bank use |
| SAFr Prediction Tool | Source/assessment input-readiness facts → editable investigation note → saved exact-source material | Preparation only; no predicted rating or trained model |
| CREWS | Authorized known bank-group members → relationship checklist → saved human material | Deterministic known relationships; no contagion or aggregate risk prediction |

Original tests exercise IDeA/ALERT/PULSE, FSS-DRAFT demo/exact review/RAM and ERRA; new browser checks execute/save BRAINS/SAFr/CREWS and inspect distinct capture labels, while source inquiry and FLORA procedure searches are exercised. Existing bank/period/evidence/assessment/AI-input switching remains server-scoped. The NBFI header's initial empty shortcut was repaired to a word in the actual source definition and checked in the normal browser.

Of the seven supporting systems, QiT has a native analogue plus the actual synthetic Power BI report; TANAW/SENTRIX now have the local NBFI journey above. SReP/AIM remain local workflow analogues, not M365/PowerApps sync; BSP Project CODEX has no regulatory-publication runtime and is distinct from OpenAI Codex; ORAS has no licensing connector. All actual BSP interfaces and their owner/version/ACL contracts remain dependencies.

## Current live AI, Power BI and hosting

**Live AI demo: blocked.** Fresh actual8851 `analytics.explain` used current INS-0007/Q3 exact capture ANCAP-5f17aa1ccb9a446e, current 6.8%, prior 6.1%, change 0.7pp. Run ANEXP-REVIEW-2ae1a9061245479490d0da0ca64a24da failed: “The approved Azure identity cannot access this model deployment. Check its existing resource access; the draft is unchanged.” No output version or accepted model response. The earlier strict-TLS401 identifies missing `Microsoft.CognitiveServices/accounts/OpenAI/deployments/chat/completions/action`; the [exact owner request](AZURE_ACCESS_REQUEST.md) remains unsent. Target endpoint/deployment/principal are established for that diagnostic; ARM resource ID/subscription/network route remain unverified. No RBAC, key, account, resource or TLS policy changed. Once existing approved access is restored, repeat through-app supported-input generation and expert claim/source review.

**Power BI: actual authenticated synthetic report works.** Fresh1920/683px browser checks rendered all-bank Q3/NPL and INS-0007/thrift/Q2/CAR, acknowledged all four selected filters, showed the selected bank with no unrelated bank or visual error, and replaced the scoped view token successfully. The actual filtered report shows **14.10% CAR**, matching native14.1%. Report2a594490-f323-45c5-8b6a-812c6dc7ca6f/model e21f135e-6eb4-4067-b21b-d939679305c4 remain fixed at876facts, through Q3 2026. SnapshotSHA2563e101fc7f2779d9c97b4be14e85678ac0372051f667a19ae5d9c21b288d124c6. Only native period/type/bank/metric filters synchronize to report presentation; report slicers do not update application/assistant context. **Application edits do not refresh this data.** NBFI is excluded; bank-only report context is checked before token issuance, and partial scopes still fail before credentials. Narrow charts now have a contained horizontal scroll region and clear cue; no document overflow. Operator bearer stays server-side; no new capacity/report publication.

**Hosted demo: not established.** [Deployment inspection](../reviews/ENGINEERING_READY_SOURCE_HOST.md) found only a blueprint: no configured actual host/domain/operator or locally supplied `.env`; CI verifies containers and does not deploy. Backend has no az, no connected-AI environment/configuration and only an internal network. Compose's backend-data volume is the configured SQLite storage design. Owner must identify the approved existing target/hostname/operator, authentication/audience, runtime identity/egress/configuration and backup/restore arrangements. Remote configuration elsewhere is unknown. Local CLI-backed integration and synthetic demo roles do not establish hosted identity/private access or second-device validation.

## Verification and engineering readiness

| Candidate / actual check | Result |
| --- | --- |
| bf9aa50 (final backend) — complete Python suite | **288 passed**,193.711s |
| bf9aa50 — complete Chrome/Playwright suite | **64 passed**,5.4minutes, no retries |
| b845875 — deterministic evaluation; backend changes after it affect only NBFI source interpretation | **34 passed / 0 failed** |
| fd59b5c — focused NBFI/institution/HTTP contracts | **23 passed**,28.496s |
| 62de5e7 (final product) — affected analytics/NBFI browser paths | **6 passed**,43.1s, including source-inquiry shortcut, incompatible-definition warning, immutable wording/review and report identity teardown |
| fd59b5c — independent source/calculation repair recheck | **10 NBFI tests passed**,11.026s + native HTML/syntax checks; both P2 findings resolved |
| Current code/records — JS, requirements and whitespace | Pass; all 50 source requirements retain metadata and valid implementation/evidence paths |
| Actual8851 — desktop/narrow/UI/PBI and fresh Azure request | Browser screenshots/current served files verified; PBI renders/filter/token renewal pass; source-grounded Azure request fails permission with no response version |

The final product adds only the source-inquiry link and display layout after the complete bf9 backend regression; these were separately exercised above and the exact final pushed head is checked again by GitHub CI. Final CI run links/ready state are recorded in PR3, not inferred from older green heads. Logs/snapshots are preserved under `.local/engineering-ready-20261208/`.

Independent [code](../reviews/ENGINEERING_READY_CODE.md), [source/hosting](../reviews/ENGINEERING_READY_SOURCE_HOST.md) and [browser](../reviews/ENGINEERING_READY_BROWSER.md) evidence is committed with fixed scope. Both P2 source/calculation findings are repaired and independently rechecked; no material code finding remains within that review. Initial full UIb845 ran63/64 because one assertion expected the former count wording; the corrected test retains filters/CSV/source/history checks and now verifies matching-versus-authorized counts explicitly. Focused exceptional-source UI initially sent an unquoted If-Match and was corrected to the existing HTTP contract; this was test setup, not bypassed application validation. Capture scripting also corrected its absolute API URL and the product's empty source-inquiry shortcut. These earlier failures are preserved in ignored logs, not described as passes.

Directory, native analytics, bank/NBFI workspace, assistance and actual Power BI were inspected at1920px and683px. Tabs wrap, capture labels include distinguishing version suffix/time, filters have reset actions and task labels lead with the action. [Desktop directory](../../screenshots/engineering-ready-2026-12-08/02-directory-1920.png), [NBFI financial workspace](../../screenshots/engineering-ready-2026-12-08/05-nbfi-financial-1920.png), [native analytics](../../screenshots/engineering-ready-2026-12-08/native-analytics-1920.png), [Power BI](../../screenshots/engineering-ready-2026-12-08/12-powerbi-1920.png); narrow/assistance/source/review examples share that folder.

Engineering-review readiness is assessed separately from live-AI/hosted-demo acceptance. The user authorizes marking PR3 ready after exact pushed-head CI passes and material code findings are closed; the PR records that final action. Formal supervisory/domain/semantic acceptance and hosted/live challenge evaluation remain pending. Next ready owner work is Jeongmin's engineering review and the existing product/EVAL_01 walkthrough; restoring Azure and selecting the approved host proceed independently. No merge or messages were sent.
