# Verified prototype screens · 6 December 2026

These are actual browser captures of the native HTML/CSS/JavaScript application and Python API. Every institution, identity, assessment, source and action shown is synthetic. Deterministic preparation is visibly labelled; none of these captures demonstrates a successful live Azure call or a BSP source-system connection. Desktop captures use 1366×768; the narrow captures use 683×768.

The existing PR2 already tracked the unmodified official-source 118×118 PNG supplied in the build pack. The current change uses a module-relative URL; the browser regression verifies same-origin HTTP 200, `image/png`, successful decoding, deep links and reload. CSP is unchanged. The original checkout’s reported missing logo is not reproduced on this branch.

## Before and after

Before captures use the starting PR2 code at `0fe09f8`, an isolated synthetic database and officer session. After captures preserve the original routes, matrix and domain commands. The sidebar still exposes all eleven primary operational views, four supporting workspaces and four reference pages. The risk-area dashboard retains indicator history, submission validation, comparisons and peer context.

| Surface | Before | After |
|---|---|---|
| My Work | [Original queue](../screenshots/pr2-2026-12-06/before-my-work-1366.png) | [Contextual continuation and queue](../screenshots/pr2-2026-12-06/after-my-work-1366.png) |
| Assessment | [Original workbench](../screenshots/pr2-2026-12-06/before-assessment-1366.png) | [Evidence, assessment and next human decision](../screenshots/pr2-2026-12-06/after-assessment-1366.png) |
| Review queue | [Original queue](../screenshots/pr2-2026-12-06/before-review-1366.png) | [Preserved queue](../screenshots/pr2-2026-12-06/after-review-1366.png) |
| Risk-area analysis | [Original dashboard](../screenshots/pr2-2026-12-06/before-risk-area-1366.png) | [Preserved analytical dashboard](../screenshots/pr2-2026-12-06/after-risk-area-1366.png) |

[The shared supervisory schedule](../screenshots/pr2-2026-12-06/after-schedule-1366.png) uses the exact queue assignments, scope, filter and recorded due dates. It does not create another calendar or invent dates for undated work. [The evidence library](../screenshots/pr2-2026-12-06/after-evidence-1366.png) retains preview/import/correction controls.

## Preparation and human review

| Capture | Demonstrated behavior |
|---|---|
| [Deterministic preparation](../screenshots/pr2-2026-12-06/deterministic-preparation-1366.png) | Explicit local demo mode, institution/period/section context and a preserved request awaiting human review |
| [Bounded tool history](../screenshots/pr2-2026-12-06/bounded-workflow-1366.png) | Persisted authorized tool inputs/results, bounded preparation and a human review pause; no private reasoning or secrets |
| [Current and proposed wording](../screenshots/pr2-2026-12-06/proposal-comparison-1366.png) | The saved officer judgment remains distinct from a cited proposal |
| [Exact source passage](../screenshots/pr2-2026-12-06/proposal-source-1366.png) | Source owner, period, version, line range and quoted text |
| [Evidence drawer](../screenshots/pr2-2026-12-06/cited-evidence-1366.png) | Citation opens the immutable source at its cited lines |
| [Human review and adoption](../screenshots/pr2-2026-12-06/human-review-1366.png) | Editable proposed wording, gaps and deliberate draft-only adoption |
| [Narrow proposal](../screenshots/pr2-2026-12-06/proposal-narrow-683.png) | Stacked panels and retained controls; no horizontal page overflow |

Citation and numeric validation are mechanical checks. They do not establish semantic support, evidence completeness or an approved methodology. Officer adoption, assessment approval, action authorization, issuance and verified follow-up remain separate commands.

## Exact-version journey

These stages are SQLite backups taken by `scripts/evaluate_demo.py` after actual service commands. They contain the same synthetic institution `INS-0007`, period `2026Q3`, assessment `ASM-INS-0007` and action `ACT-evaluation-credit-follow-up`. The capture process reads copies of those backups; it does not insert approvals or alter the original checkpoint databases.

| Stage | Desktop evidence | Narrow evidence |
|---|---|---|
| Corrected submission awaiting independent review | [Review context](../screenshots/pr2-2026-12-06/review-1366.png), [exact baseline/submission comparison](../screenshots/pr2-2026-12-06/exact-review-comparison-1366.png) | [683px review](../screenshots/pr2-2026-12-06/review-683.png) |
| Approved assessment reflected in RAM | [Approved context](../screenshots/pr2-2026-12-06/approved-ram-1366.png), [preserved matrix](../screenshots/pr2-2026-12-06/approved-matrix-1366.png) | [683px approved RAM](../screenshots/pr2-2026-12-06/approved-ram-683.png) |
| Partial follow-up | [Action context](../screenshots/pr2-2026-12-06/partial-follow-up-1366.png), [2/3 received, 1/3 accepted, incomplete verification](../screenshots/pr2-2026-12-06/partial-follow-up-coverage-1366.png) | [683px partial follow-up](../screenshots/pr2-2026-12-06/partial-follow-up-683.png) |
| Verified follow-up and authorized action closure | [Closed action](../screenshots/pr2-2026-12-06/verified-follow-up-1366.png), [accepted information and verification](../screenshots/pr2-2026-12-06/verified-follow-up-coverage-1366.png), [audit and closure rationale](../screenshots/pr2-2026-12-06/verified-follow-up-audit-1366.png) | [683px verified follow-up](../screenshots/pr2-2026-12-06/verified-follow-up-683.png) |

Action closure does not imply that the linked concern or examination custody was automatically closed. Issuance is explicitly simulated and no message is sent to an institution.

## Exceptions

- [Source changed beside the assessment](../screenshots/pr2-2026-12-06/source-changed-assessment-1366.png) and [immutable source version history](../screenshots/pr2-2026-12-06/source-version-history-1366.png): the corrected source flags older citations for review while retaining the historical text and judgment.
- [Simulated provider failure](../screenshots/pr2-2026-12-06/simulated-provider-failure-1366.png): the request records its failure and the working RAM remains available. This is an explicit demo exception, not an observed live Azure outage.
- Automated browser coverage additionally verifies a stale section, corrected sources, rejection, missing provider configuration, timeout, unauthorized source citation and unsaved-wording recovery. The live provider remains unverified.

Regenerate the journey checkpoint data with a new directory under `.local/`, then capture it:

```sh
python3 scripts/evaluate_demo.py --checkpoint-directory .local/evaluation-visual-new
node scripts/capture-pr2-checkpoints.mjs .local/evaluation-visual-new .local/pr2-checkpoint-screenshots
```

The helper starts loopback-only services on available ports, uses temporary copies of checkpoint databases, verifies the logo and horizontal overflow, writes the images, then stops its services. Chrome is used if installed; otherwise install Playwright Chromium. It sends no institutional data to external services. Before/after and assistant exception screens were captured separately through the same browser against isolated local preview databases.

Tests use separate fixed-purpose databases. Preserve interactive user databases and actual audit timestamps; audit UTC can differ from the fixed scenario business date.

## Current running application — 7 December 2026

Captured from the running native application using the existing packaged logo and synthetic databases. Review/RAM/follow-up captures use isolated copies of this pass's evaluated checkpoints. No screenshot is evidence of live inference.

| Journey stage | Actual screenshot |
|---|---|
| My work | [Current queue](../screenshots/pr2-review-2026-12-07/my-work.png) |
| Institution | [Current assessments first](../screenshots/pr2-review-2026-12-07/institution.png) |
| Exact human review | [Review](../screenshots/pr2-review-2026-12-07/review-1366.png), [comparison](../screenshots/pr2-review-2026-12-07/exact-review-comparison-1366.png) |
| Approved RAM | [Approved matrix](../screenshots/pr2-review-2026-12-07/approved-matrix-1366.png) |
| Officer-reviewed action | [Cited proposal](../screenshots/pr2-review-2026-12-07/action-proposal.png), [separate action form](../screenshots/pr2-review-2026-12-07/officer-action-form.png) |
| Response and closure | [Partial coverage](../screenshots/pr2-review-2026-12-07/partial-follow-up-coverage-1366.png), [verified coverage](../screenshots/pr2-review-2026-12-07/verified-follow-up-coverage-1366.png) |
| Narrow layout | [Review at 683px](../screenshots/pr2-review-2026-12-07/review-683.png), [follow-up at 683px](../screenshots/pr2-review-2026-12-07/verified-follow-up-683.png) |

[Visible navigation failure and retry](../screenshots/pr2-review-2026-12-07/navigation-failure.png) was captured during a deliberately intercepted local request; retry recovered after the interception was removed.
