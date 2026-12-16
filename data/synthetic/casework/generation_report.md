# Synthetic casework: generation report

casework-synthetic-0.1.0, seed 20261215, demo clock 2026-12-16T09:00:00+08:00. Everything here is synthetic.

- 124 documents, 437 passages, 1059 facts
- 24 RAM versions (20 prior-period approved)
- 81 events; 6 concerns, 11 obligations, 10 proofs

## Checks and gold expectations

| Scenario | Expectation | Result | Detail |
|---|---|---|---|
| ALL | Every fact recomputes from the FRP fixtures and each passage quotes it | pass |  |
| ALL | Every document is marked synthetic and every passage belongs to a document | pass | 124 documents, 437 passages |
| ALL | Every RAM citation exists and holds: FRP values, peer medians and passage facts | pass |  |
| ALL | Every RAM's outputs equal the rules engine's recalculation, with no unexplained difference | pass | 24 RAM versions;  |
| ALL | Every recorded event is at or before the demo clock | pass | latest 2026-12-15T17:10:00+08:00 |
| ALL | Scheduled arrivals fall after the demo clock | pass | 2026-12-16T10:30:00+08:00 |
| ALL | Due dates follow the assumed authority table and the working-day calendar | pass |  |
| S1 | The programme approval appears in the minutes and in the bank's reply | pass | PSG-INS-0007-BM-2025Q3-05, PSG-INS-0007-RPL-0001-A1-02 |
| S2 | Draft citations to the locked v1 return become stale when v2 arrives | pass | 11 stale citations |
| S3 | The pair's composite ratings differ while their indicators nearly match | pass | INS-0002 Robust, INS-0003 Stable (override: Overlay carried forward from the prior R...) |
| S4 | The comment gold matches the v1 to v2 diff: 5 resolved, 2 partly, 1 unresolved, 1 cannot judge | pass | {"resolved": 5, "partly_resolved": 2, "unresolved": 1, "cannot_judge": 1} |
| S4 | v2 changes exactly one rating, the one comment C1 asked for | pass | ['/entries/6c945c82-c770-58d8-99d0-ccd47474bba1--credit/inherentRisk']; composite Robust -> Robust |
| S5 | Three proofs arrive on time; the fourth obligation is overdue with an extension request | pass | overdue: ['OBL-0004'] |
| S5 | The remediation plan lacks Board approval; the other proofs record it | pass |  |
| S8 | CON-0003 rests on a finding in the bank's 2025Q4 RAM, its directive is drafted, not yet issued, and its history runs after the seeded record, before the demo clock | pass | starts with U-ANTONIO: authorise the directive (stage 04); 1 history steps |
| S9 | CON-0004 rests on a finding in the bank's 2025Q4 RAM, every obligation has a proof (1 late by design), and its history runs after the seeded record, before the demo clock | pass | starts with U-RAMON: check the three proofs and decide each obligation (stage 05); 0 history steps |
| S10 | CON-0005 rests on a finding in the bank's 2025Q4 RAM, every obligation has a proof (0 late by design), and its history runs after the seeded record, before the demo clock | pass | starts with U-TERESA: approve or return the closure (stage 06); 4 history steps |
| S11 | CON-0006 rests on a finding in the bank's 2025Q4 RAM, every obligation has a proof (0 late by design), and its history runs after the seeded record, before the demo clock | pass | starts with U-SOFIA: take the records package into custody (stage 06); 5 history steps |

## Composite ratings, prior period (2025Q4) and current drafts

| RAM version | Overall net risk | Support | Composite |
|---|---|---|---|
| RAM-INS-0001-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0002-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0002-2026Q3-v1 | 3 | 3 | Robust |
| RAM-INS-0003-2025Q4-v1 | 3 | 2 (override) | Stable |
| RAM-INS-0003-2026Q3-v1 | 3 | 2 (override) | Stable |
| RAM-INS-0004-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0005-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0006-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0007-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0007-2026Q3-v1 | 3 | 3 | Robust |
| RAM-INS-0007-2026Q3-v2 | 3 | 3 | Robust |
| RAM-INS-0008-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0009-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0010-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0011-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0012-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0013-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0014-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0015-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0016-2025Q4-v1 | 4 | 3 | Robust |
| RAM-INS-0017-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0018-2025Q4-v1 | 3 | 3 | Robust |
| RAM-INS-0019-2025Q4-v1 | 2 | 3 | Stable |
| RAM-INS-0020-2025Q4-v1 | 3 | 3 | Robust |
