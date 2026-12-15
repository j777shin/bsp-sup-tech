# Synthetic FRP returns: generation report

frp-synthetic-0.1.0, seed 20261215. 20 fictional banks, 2024Q4 to 2026Q3, 162 submissions. Every figure is synthetic.

## Gold expectations

| Scenario | Expectation | Result | Detail |
|---|---|---|---|
| ALL | every accepted submission passes every rule, tie, bound and sign check | pass |  |
| S1 | INS-0007 restructured-loan share is a persistent peer outlier first in 2026Q3 (locked view) | pass | 2026Q3 |
| S1 | INS-0007 raises no signal before 2026Q3 | pass |  |
| S1 | INS-0007 NPL ratio raises no signal in the locked view | pass |  |
| S2 | INS-0007 2026Q3 v2 is accepted after the period lock | pass |  |
| S2 | the amendment makes the NPL ratio jump (sharp-change signal in the latest view, 2026Q3) | pass |  |
| S2 | the amendment changes the NPL, allowance and profit lines | pass | 30 lines changed |
| S3 | INS-0002 and INS-0003 have near-identical indicators in 2026Q3 | pass | npl_ratio gap 0.0015, restructured_share gap 0.0000, npl_coverage gap 0.0300, roa gap 0.0004, equity_to_assets gap 0.0006 |
| S6 | INS-0015 2026Q2 v1 is rejected for the SCH 11A tie and v2 is accepted | pass | tie S11A.140150000000000000 = BS.140150000000000000: 3573873594 != 3503797641; tie S11D.140150000000000000 = S11A.140150000000000000: 3503797641 != 3573873594 |
| S7 | INS-0010 raises no signal in any quarter or view | pass |  |

## Indicator ranges by peer group, 2026Q3 (locked view)

| Indicator | UKB | TB | RCB |
|---|---|---|---|
| Gross NPL ratio | 1.9% to 2.5% | 3.9% to 4.8% | 6.0% to 8.4% |
| NPL coverage | 102.7% to 123.0% | 83.4% to 100.3% | 58.3% to 80.6% |
| Restructured-loan share | 1.1% to 1.9% | 1.6% to 6.0% | 2.3% to 3.2% |
| Past-due ratio | 3.0% to 4.0% | 6.2% to 7.7% | 9.7% to 13.4% |
| Credit cost | 0.5% to 0.6% | 0.9% to 1.0% | 1.3% to 1.7% |
| Largest sector share | 57.6% to 67.4% | 25.3% to 34.0% | 23.9% to 35.7% |
| Real estate exposure share | 18.3% to 20.2% | 22.7% to 29.6% | 8.4% to 12.1% |
| Loan growth, year on year | 7.5% to 9.9% | 7.3% to 14.0% | 6.5% to 11.5% |
| Foreclosed assets share | 0.3% to 0.3% | 1.2% to 1.3% | 2.7% to 2.9% |
| Return on assets | 1.2% to 1.5% | 1.0% to 1.3% | 0.6% to 1.1% |
| Net interest margin | 3.6% to 4.0% | 5.3% to 5.7% | 7.0% to 8.2% |
| Cost-to-income | 52.3% to 58.8% | 60.6% to 66.7% | 65.8% to 72.7% |
| Loans to deposits | 77.6% to 80.7% | 81.4% to 84.0% | 84.0% to 87.5% |
| Liquid assets to deposits | 35.2% to 36.2% | 25.7% to 27.8% | 21.7% to 23.4% |
| Equity to assets | 12.5% to 14.1% | 11.9% to 14.2% | 14.8% to 16.7% |

## Signals by bank (locked view)

- INS-0001 Universal Bank A: none
- INS-0002 Universal Bank B [S3 peer pair]: none
- INS-0003 Universal Bank C [S3 peer pair]: none
- INS-0004 Universal Bank D: none
- INS-0005 Thrift Bank E: none
- INS-0006 Thrift Bank F: none
- INS-0007 Thrift Bank G [S1 hidden deterioration; S2 amendment after lock]: 1: 2026Q3 restructured_share (peer_outlier_persistent)
- INS-0008 Thrift Bank H: none
- INS-0009 Thrift Bank I: none
- INS-0010 Thrift Bank J [S7 control bank]: none
- INS-0011 Thrift Bank K: none
- INS-0012 Thrift Bank L: none
- INS-0013 Rural Bank M: none
- INS-0014 Rural Bank N: none
- INS-0015 Rural Bank O [S6 rejected return]: none
- INS-0016 Rural Bank P: none
- INS-0017 Rural Bank Q: none
- INS-0018 Rural Bank R: none
- INS-0019 Rural Bank S: none
- INS-0020 Rural Bank T: none
