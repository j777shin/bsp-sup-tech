# Independent native analytics implementation review

Final reviewed candidate: `0a4679849a028e01a714f61edb3c5c1203c5c97b`, against original base `70d8a30`.

**Conclusion: no material finding remains open within this bounded implementation review.** All reproduced findings below are resolved at the final candidate. This is an independent native/backend and Power BI boundary review, not the outstanding Copilot report or a browser journey review. Product code was read only; only this report was edited.

## Findings and disposition

| Finding | Reproduced on | Final disposition |
| --- | --- | --- |
| P2: external worker restart leaves explanations running forever | `18d2077` | Resolved: external worker startup recovers analytical runs. Actual replacement `--watch` exited cleanly, left the interrupted run `failed / WORKER_INTERRUPTED`, and preserved the human note. |
| P2: MAD/forecast baselines combine incompatible source/definition history | `18d2077` | Resolved: training uses only the contiguous compatible suffix, including source, definition and unit; missing latest values or insufficient compatible history produce no baseline. Effective-definition succession regression passes. |
| P2: institution history points retain the current quarter | `18d2077` | Resolved: all 12 observed native-rendered links match their own quarter; future forecast points have no navigation link. |
| P3: a missing institution chart value reports one available observation | `18d2077` | Resolved: native-rendered exact-values row shows an em dash and count 0 for a missing observation. |
| P2: correcting the captured analytical document during inference still publishes its old explanation | `d1bb162` | Resolved: exact document head and revision are checked before and after generation. Queued and in-flight correction regressions reject the result and preserve notes/source history. |
| P2: correcting a working source hides the known Power BI mismatch warning | `d1bb162` | Resolved: `source_review_required` counts as a native mismatch, including historical inputs and generic corrections after working adjustment. Independent final reproduction retained both native and Power BI mismatch flags. |
| P2: correction before an explanation request freezes the new head alongside the old captured version | `3fdcf30` | Resolved at final candidate: request and worker require the captured source ID itself to equal the document head. Independent request returned 409 SOURCE_CORRECTED with no run created. Native rendering hides Ask Azure for that superseded capture and offers Save analytical evidence; saving fresh evidence restores assistance. |

Original baseline reproduction closed the old NPL definition at 2026-07-01 and added an approved successor in a copied fixture/disposable DB. The former implementation correctly suppressed adjacent-quarter change but still emitted a mixed-definition forecast of 10.45%, 11.20%, 11.94%, 12.68%. The new compatible-suffix tests reject this series. Original captured-document race reproduction corrected the capture's own EvidenceDocument from inside the fake provider's `generate()` call; the former worker published a ready explanation citing the superseded package. Both this race and the distinct before-request case now fail safely. All findings were sent to the lead as soon as reproduced.

## Verification

Final exact archive: `/var/folders/5x/4pj_n2753k76gvmksf0d8c7r0000gp/T/bsp-native-review-0a46798-7rehfzgr`.

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest tests.test_analytics tests.test_analytics_http tests.test_powerbi tests.test_ai_tool_provider`: **38 passed in 18.539 seconds** on the final candidate. This includes scoped export/embed HTTP checks, immutable analytical history, correction races at all three timings, baseline comparability, unavailable provider behavior, manual notes, bounded provider synthesis, pinned report/model verification and restricted view-token behavior. No real external provider is invoked by these tests.

Additional independent reproductions and source checks:

- All 12 historical `service.workspace` quarters, 2023Q4 through 2026Q3, returned the requested period without fabricating a saved assessment. An officer's exact successful command/idempotency-key replay as the read-only portfolio identity was rejected with 403 FORBIDDEN before replay.
- A correction of a raw analytical input made inside provider generation was rejected after the call as conflicted / SOURCE_CORRECTED, with no explanation version created and saved human note unchanged.
- On the final candidate, correcting a captured package before request returned 409 SOURCE_CORRECTED, created no explanation run, and preserved the immutable capture. A fresh capture created a distinct evidence version and restored Ask Azure in native render output. Subsequent adjustment and generic correction retained the saved human note byte for byte.
- Clean snapshot parity comparison found **876 native usable institution/quarter/metric values and 876 pinned Power BI facts, with zero value differences**. Fraction-to-percent values were compared as Decimal values, not formatted display strings. Missing LCR observations remain absent in both.
- Actual external worker restart, all 12 history link targets, missing-value chart count and parity were independently reproduced on `3fdcf30`; their product files are unchanged at the final candidate except for the added current-capture selection guard in the institution view. The final targeted suite rechecked them on the final candidate.
- Reviewed Power BI authorization requires all 20 fictional institutions before credentials/token issuance, issues a bounded report/model-specific read token, excludes tokens from workspace data, validates report/model binding and pinned snapshot hash, and marks native working/source-review mismatches. Read-only identity mutation rejection remains before idempotency replay. Report filters remain presentation only.
- Reviewed source capture preserves immutable reported snapshots, exact source/version hashes, unverified working-input quality, and derived-input freshness. Calculations and movement remain server-owned. Analytical notes/AI outputs create no automatic assessment approval or RAM application. Peer facts are excluded from the institution evidence package.
- Short-token renewal change `79a5cd2` was inspected as source: short valid lifetimes schedule renewal at a bounded half-life with a 30-second floor; this reviewer did not run its browser timer regression.

Reproduction archives retained for audit: `bsp-native-review-18d2077-6y8lmbw3`, `bsp-native-review-d1bb162-nikate3e`, `bsp-native-review-3fdcf30-77aukntb`, and the final archive named above, all under `/var/folders/5x/4pj_n2753k76gvmksf0d8c7r0000gp/T/`. Native-render inputs for the final stale/fresh capture checks are `/tmp/bsp-native-review-render-0a-stale.json` and `/tmp/bsp-native-review-render-0a-fresh.json`; these contain synthetic review data only. No colleague database was opened for mutation; own worker processes were stopped.

## Checks not run

No browser, screenshot-writing UI suite, visual inspection, live Azure inference, or live Power BI session was performed by this reviewer in this implementation review. Native rendering checks actual generated HTML and links but does not establish browser behavior. No full repository suite, deployment, remote operation or production publication was performed. Test fakes do not establish provider connectivity. The complete evidence-to-review/RAM/action browser journey, visual/keyboard coverage and live provider/report verification remain separate lead/browser checks.
