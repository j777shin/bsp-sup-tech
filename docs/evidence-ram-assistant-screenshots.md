# Evidence-to-RAM screenshots

These are actual browser captures of the new increment. **No live Azure/model call was attempted.** The normal development preview is unconfigured. All successful proposal images below are explicitly labeled automated test-provider output, with test doubles confined to `tests/`. The normal application has no such fallback. See [the implementation and verification note](evidence-ram-assistant.md).

## 3 December follow-up · CLI identity available, chat target missing

The normal8780 server reads `azure_cli` authentication mode, but an allocated endpoint/deployment/API version is still missing. The selected-source request persisted without creating a proposal or changing the RAM draft. [Discovery and exact remaining blocker](azure-live-verification-2026-12-03.md).

![Normal application: persisted blocked request, no live inference](screenshots/evidence-ram-assistant/azure-live-blocked-2026-12-03.png)

## Actual development preview · Azure connection not configured

Captured from the normal application on8780. The blocked request was persisted, and the draft was verified unchanged. No model call was made.

![Actual development preview · Azure connection not configured](screenshots/evidence-ram-assistant/preview-8780-not-configured-1366.png)

## Automated test · current/proposed wording and sources

Test-provider output, not live Azure. The exact stored credit-file passage and evidence gaps are inspected before a human decision.

![Automated test · current/proposed wording and sources](screenshots/evidence-ram-assistant/test-only-proposal-review-1366.png)

## Automated test · reviewed wording applied once

A human edit and acceptance change only the selected working section. Duplicate acceptance retains the same revision and decision.

![Automated test · reviewed wording applied once](screenshots/evidence-ram-assistant/test-only-accepted-proposal-1366.png)

## Automated test · actual stored citation lines

The source has CR and Unicode line boundaries. The literal passage Second is verified and highlighted at actual line2 without rewriting the source.

![Automated test · actual stored citation lines](screenshots/evidence-ram-assistant/test-only-mixed-newline-citation-1366.png)

## Automated test · stale draft conflict

Concurrent changes retain the proposal and human draft with a Not applied explanation.

![Automated test · stale draft conflict](screenshots/evidence-ram-assistant/test-only-stale-proposal-1366.png)

## Automated test · failed request preserves manual work

Invalid citations, failures and timeouts never produce a usable proposal or change the assessment.

![Automated test · failed request preserves manual work](screenshots/evidence-ram-assistant/test-only-provider-failure-1366.png)

## Automated test · rejection retained in history

Rejection stores the exact proposal version and reason; the assessment stays unchanged.

![Automated test · rejection retained in history](screenshots/evidence-ram-assistant/test-only-rejected-proposal-1366.png)
