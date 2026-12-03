# Original prototype → restored screens

The original column is verified baseline **b4708b73d984ef460676c8985959518b58b4cdcb**, not the preceding UI commit. Both columns use 1366×900 captures of the running applications. INS-0007 is selected where applicable; original portfolio screens show the full fixture, while current views enforce the demo identity’s permitted scope. Click an image to inspect it.

See [the complete panel/action parity audit](prototype-parity.md), [interactive HTML gallery](screenshots/prototype-parity/gallery.html) and [test evidence](verification.md). Original and current screenshots were visually inspected. Viewport images are supplemented by the actual restored details and interactions below.

| Original view | Original b4708b7 | Restored |
|---|---|---|
| Platform overview | ![Original Platform overview](screenshots/prototype-parity/before-overview.png) | ![Restored Platform overview](screenshots/prototype-parity/after-overview.png) |
| Data flow, end to end | ![Original Data flow, end to end](screenshots/prototype-parity/before-flow.png) | ![Restored Data flow, end to end](screenshots/prototype-parity/after-flow.png) |
| Architecture coverage | ![Original Architecture coverage](screenshots/prototype-parity/before-coverage.png) | ![Restored Architecture coverage](screenshots/prototype-parity/after-coverage.png) |
| Demo scenarios | ![Original Demo scenarios](screenshots/prototype-parity/before-scenarios.png) | ![Restored Demo scenarios](screenshots/prototype-parity/after-scenarios.png) |
| W1 · One view of a bank | ![Original W1 · One view of a bank](screenshots/prototype-parity/before-w1.png) | ![Restored W1 · One view of a bank](screenshots/prototype-parity/after-w1.png) |
| W7 · Risk-area dashboard | ![Original W7 · Risk-area dashboard](screenshots/prototype-parity/before-w7.png) | ![Restored W7 · Risk-area dashboard](screenshots/prototype-parity/after-w7.png) |
| W3 · Signals queue | ![Original W3 · Signals queue](screenshots/prototype-parity/before-w3.png) | ![Restored W3 · Signals queue](screenshots/prototype-parity/after-w3.png) |
| W2 · RAM working paper | ![Original W2 · RAM working paper](screenshots/prototype-parity/before-w2.png) | ![Restored W2 · RAM working paper](screenshots/prototype-parity/after-w2.png) |
| W8 · AI signal summary | ![Original W8 · AI signal summary](screenshots/prototype-parity/before-w8.png) | ![Restored W8 · AI signal summary](screenshots/prototype-parity/after-w8.png) |
| W4 · Requests and evidence | ![Original W4 · Requests and evidence](screenshots/prototype-parity/before-w4.png) | ![Restored W4 · Requests and evidence](screenshots/prototype-parity/after-w4.png) |
| W5 · Findings and review | ![Original W5 · Findings and review](screenshots/prototype-parity/before-w5.png) | ![Restored W5 · Findings and review](screenshots/prototype-parity/after-w5.png) |
| W6 · Decisions and CAPs | ![Original W6 · Decisions and CAPs](screenshots/prototype-parity/before-w6.png) | ![Restored W6 · Decisions and CAPs](screenshots/prototype-parity/after-w6.png) |
| C1 · Indicator and threshold library | ![Original C1 · Indicator and threshold library](screenshots/prototype-parity/before-c1.png) | ![Restored C1 · Indicator and threshold library](screenshots/prototype-parity/after-c1.png) |
| M1 · Management view | ![Original M1 · Management view](screenshots/prototype-parity/before-m1.png) | ![Restored M1 · Management view](screenshots/prototype-parity/after-m1.png) |

## Actual workflow interactions

- [W3 persisted signal decision](screenshots/prototype-parity/interaction-signals-decision-1366.png)
- [W4 independent evidence acceptance](screenshots/prototype-parity/interaction-request-acceptance-1366.png)
- [W8 exact cited summary version](screenshots/prototype-parity/interaction-signal-summary-version-1366.png)
- [Independent overlay review](screenshots/prototype-parity/interaction-independent-overlay-review-1366.png)
- [Critical composite retained after rationale-only save](screenshots/prototype-parity/interaction-composite-critical-retained-1366.png)

## Restored panels

- [W1 diary and collaboration](screenshots/prototype-parity/detail-bank-tickler-1366.png)
- [W2 original calculation reference](screenshots/prototype-parity/detail-ram-calculation-1366.png), [linked indicators and findings](screenshots/prototype-parity/detail-ram-source-links-1366.png)
- [W7 authorized peer context](screenshots/prototype-parity/detail-risk-peers-1366.png), [submission and validation](screenshots/prototype-parity/detail-submission-1366.png)
- [W5 finding detail](screenshots/prototype-parity/detail-finding-1366.png)
- [W6 original CAP tracker](screenshots/prototype-parity/detail-caps-1366.png)
- [C1 thresholds](screenshots/prototype-parity/detail-thresholds-1366.png), [peers](screenshots/prototype-parity/detail-peers-1366.png)
- [M1 distributions](screenshots/prototype-parity/detail-management-distributions-1366.png)

[Original interaction findings](screenshots/prototype-parity/original-interactions.json) and [26-destination reference/trace verification](screenshots/prototype-parity/reference-verification.json) provide machine-readable evidence. Current initial/detail captures use an isolated database; interaction tests use separate disposable storage. The user database was never used for record-changing tests.
