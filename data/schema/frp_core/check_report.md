# Core FRP slice: check report

Spec `config/frp/core_slice_v1.json` (frp-core-slice-v1); indicators `config/indicators/frp_core_indicators_v1.json` (frp-core-indicators-v1).

- 166 lines: 127 inputs, 39 derived by sum rules
- By section: assets 27, liabilities 15, equity 12, income 33, loans_gross 42, loans_restructured 16, loans_allowance 16, loans_status 5
- 6 cross-schedule ties and 35 bounds
- 15 indicators resolve against the slice

## Sum rules against the printed outline

- 18 rules match the children printed under their total (counterparty trees in SCH 11A, 11B and 11C).
- 21 rules sum totals under which the dictionary prints no lines. They follow the line's description or printed order; each basis is in `sum_rules.csv`.
- 0 rules conflict with the printed outline.


## Lines the outline nests under an input line

The extracted outline attaches each unlabelled line to the line printed just above it: contra and net lines land under the gross line they adjust, and income-statement subtotals and Loan Portfolio Net land under the last item before them. None of these nestings is a sum; the rules above define how the lines combine.

- `BS.140100000000000000` (b) Interbank Loans Receivable: Allowance for Credit Losses; Interbank Loans Receivable-Net
- `BS.140150000000000000` (c) Loans and Receivables -Others: Unamortized Discount and Other Deferred Credits; Loans and Receivables - Others - Net of Amortization; Allowance for Credit Losses; Loans and Receivables -Others - Net of Specific Allowance for Credit Losses
- `BS.140200000000000000` (12) Loans and Receivables Arising from Repurchase Agreements, Certificates of Assignment/Participation with Recourse, and Securities Lending and Borrowing Transactions: Allowance for Credit Losses; Loans and Receivables Arising from RA/CA/PR/SLB - Net of Specific Allowance for Credit Losses; General Loan Loss Provision (GLLP)
- `BS.175150000000000000` General Loan Loss Provision (GLLP): Loan Portfolio Net
- `IS.605150000000000000` (3) Provision for Losses on Accrued Interest Income from Financial Assets: Net Interest Income; Non-Interest Income
- `IS.510450000000000000` (12) Other Income: Non-Interest Expense
- `IS.610300000000000000` (19) Provisions: Losses/Recoveries on Financial Assets
- `IS.700150000000000000` (22) Recovery on Charged-Off Assets: Net Profit Before Share in the Profit/(Loss) of Unconsolidated Subsidiaries, Associates and Joint Ventures Accounted for Using the Equity Method; Share in the Profit/(Loss) of Unconsolidated Subsidiaries, Associates and Joint Ventures Accounted for Using the Equity Method
- `IS.810000000000000000` (27) Minority Interest in Profit/(Loss) of Subsidiaries (for consolidated report only): Net Profit or Loss

## Worked example

One synthetic bank over 2025Q3 to 2026Q3, built to satisfy every rule, tie and bound (seed 20261215). It shows that the slice is consistent and that every indicator can be evaluated; the figures are not a scenario.

- Failed checks: 0

| Indicator | Risk area | 2026Q3 |
|---|---|---|
| Gross NPL ratio | credit | 4.50% |
| NPL coverage | credit | 80.00% |
| Restructured-loan share | credit | 4.00% |
| Past-due ratio | credit | 7.50% |
| Credit cost | credit | 0.45% |
| Largest sector share | credit | 19.13% |
| Real estate exposure share | credit | 20.00% |
| Loan growth, year on year | credit | 8.24% |
| Foreclosed assets share | credit | 1.05% |
| Return on assets | earnings | 0.44% |
| Net interest margin | earnings | 3.05% |
| Cost-to-income | earnings | 77.03% |
| Loans to deposits | liquidity | 82.55% |
| Liquid assets to deposits | liquidity | 32.70% |
| Equity to assets | capital | 11.40% |
