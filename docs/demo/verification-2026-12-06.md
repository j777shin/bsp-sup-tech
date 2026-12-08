# Verification — 6 December 2026 (America/New_York)

The actual source is the existing draft PR #2, branch `feat/evidence-ram-assistant`, base `main`. GitHub CLI verified PR #1 merged at `2026-12-03T09:11:26Z` (`4119fe8`) and PR #2 open/draft. Starting feature head was `0fe09f82ad54860800b722a4127399e55f8205b2`. The merge of `origin/main` is an ordinary feature-branch history update; no PR was merged and no production deployment occurred. The connected GitHub plugin returned 404/422; authenticated `gh` supplied these facts.

## Actual checks

| Check | Observed result / boundary |
|---|---|
| Clean starting baseline | Detached original `0fe09f8`: **175 Python tests passed**, 87.813s; **43 browser tests passed**, 2.6m; JavaScript parse passed. Earlier results against a concurrently changing tree were discarded as baseline evidence |
| Final complete Python suite | **197 passed**, 100.234s; includes original domain/HTTP/restart cases and new tool/metadata/evaluation/runtime regressions |
| Final complete browser suite | **46 passed**, 2.7m; all original browser scenarios plus new logo/schedule/narrow-assessment checks |
| JavaScript | `npm run check` passed against the integrated source |
| Complete synthetic service replay | **32/32 cases passed**, exact expected/actual results and 27 exercised requirement aspects in [recorded JSON](../evaluation/pr2-synthetic-evaluation.json). This is not full acceptance of27 requirements |
| Focused delivery/journey tests | **5 passed** after the late-result race fix; concurrent dispatch, three-attempt budget, scope revocation after receipt, reconciliation and immutable source action |
| Actual native API + external worker process | **1 passed**: health, PNG/CSP, queued run processed by separate worker, ready human pause, manual draft unchanged, actual API restart/persisted session, Host denial |
| Docker configuration/build/start | `docker compose -f compose.demo.yaml config --quiet`, pinned Python 3.13.11 image build and separate app/worker startup passed. App healthy; worker running; nonroot UID10001 and named volume; host loopback 8765 only |
| Actual container request/restart | Logo HTTP200, `image/png`, 9,149 bytes and decoded by browser checks. External worker produced deterministic `ready` proposal with8 persisted steps and `review_proposal` pause; draft unchanged. Restart preserved the exact run and pause |
| Traceability | `python3 scripts/check-requirements.py` checks50 unique IDs, preserved source metadata, statuses, actual existing implementation/evidence paths and dependencies |
| Whitespace / contracts | Git whitespace and actual local HTTP/provider contracts checked; no invented BSP endpoint |
| Screenshots | [Actual before/after, sources, independent review, approved RAM, partial and verified follow-up, exceptions and narrow viewports](screenshots.md). All capture helper viewports decoded logo and had no horizontal page overflow |
| Live Azure / BSP integrations | **Not run — approved deployment and source-system dependencies unavailable.** Current safe process diagnostics report missing endpoint, text deployment, API version and approved authentication configuration |
| Semantic/business evaluation | **Not run**: BSP expert factual support/usefulness, approved methodology/authority, representative task timing/manual handoffs, enterprise security and manual screen-reader/native zoom audit |

Native runtime here is Python 3.9.6 / SQLite 3.51.0; tests use installed Chrome and the locked Playwright 1.58.2 dependency. Container runtime is official Python 3.13.11 slim, digest-pinned in `Dockerfile.demo`. No runtime package install or live credential is required. Hosted CI uses Python 3.11/Node 22 and now also builds/starts/smokes the isolated demo. Local results do not imply an unobserved CI result.

The first Docker attempt encountered this host's exhausted automatic subnet pools. A separate free `10.254.240.0/28` demo bridge was checked against existing networks and made parameterizable as `BSP_DEMO_SUBNET`; unrelated networks were preserved. A moving Python 3.11 image pull was slow; the final image uses the available official pinned Python 3.13.11 digest. These are local runtime/configuration facts, not source-system dependencies.

## What the evaluation establishes

One coherent INS-0007/2026Q3 case imports credit/ECL working-paper text, selects exact evidence/observation, rejects one proposal, edits/adopts another, reviews only eligible unchanged sections, submits, returns/revises/resubmits, approves an exact version and projects it into RAM. New submissions freeze synthetic methodology/template/mapping and illustrative authority-route hashes; return/resubmit retains assistant lineage. The previous approved version and its evidence remain unchanged.

An independently authorized action is separately issued as a simulation. Two of three items received and one accepted cannot close it. Completion claims do not establish verification. After adequate evidence and independent commitment verification, the reviewer closes the action while the concern remains open. Source correction identifies impacted proposal/approved work without rewriting history. Stale writes and wrong-scope/role reads/writes are denied; provider failure preserves manual work. Local connector outage/lost acknowledgment requires reconciliation and creates one simulated destination record.

Model-selected tool behavior is tested with mocked Azure transport, including actual scoped source reads before citation, wrong/extra tool arguments, unavailable tools, duplicate IDs, input/call/token/time budgets and access revocation per tool. Deterministic and mocked outputs test workflow/validator behavior, not live inference quality. Conservative number/unit checks distinguish0.7pp from0.7%; a supported literal quote/valid schema does not establish semantic entailment. Ambiguous/missing/conflicting inputs require human judgment. No productivity improvement, compliance certification or official rating method is claimed.

## Preserved boundaries and dependencies

Original NAV 11, supporting 4 and reference 4 routes remain, including the full RAM matrix, support/overlays and w7 analytical source/trend/peer views. Existing working-tree `email.md` and original checkout remain outside this change. UI/evaluation/checkpoint storage is isolated under ignored `.local`; interactive databases are not reset. Existing PNG already matched the supplied pack; module-relative use and packaging regressions strengthen that existing asset.

[All 50 requirement statuses](../requirements/traceability.csv) distinguish demonstrated local controls, simulation, partial implementation, contract-only/unconfigured and later modules. [Integration contracts](../integrations/contracts.md) identify the actual missing endpoint/schema/auth/scope/owner/acknowledgment, separately for Analytics Hub and FSSIP, evidence/OneNote, Creative Studio AI, AIM/eDTS, FReMS/custody and enterprise identity. [Vendor handover](../vendor-handover/README.md) records methodology/authority/deadline/retention decisions and phased modules. The local delivery harness is not distributed exactly-once delivery or an institutional connector. Production hosting remains unapproved/unverified.
