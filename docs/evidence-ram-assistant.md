# Evidence-to-RAM assistant increment

**Historical implementation note.** The existing draft PR #2 is now extended by the [6 December bounded workflow](ai/workflow.md), [current runbook](demo/runbook.md), [requirements traceability](requirements/traceability.csv) and [actual verification](demo/verification-2026-12-06.md). The older single-call/no-tools and no-demo-provider descriptions below record the earlier increment. The current explicit demo mode and bounded connected tool loop supersede them. PR #1 is merged; PR #2 remains draft/open. Current screenshots are [here](demo/screenshots.md).

## Starting point and isolation

Started on 2 December 2026 from **`626eb68e336de6507864c732c2a51bb17ee648fc`**. After fetching origin, PR #1 was **OPEN**, ready for review, on `feat/bsp-supervision-upgrade`, with `mergeStateStatus=CLEAN`, no merge commit and both head checks passed. Its verified current head was used because it had not merged. The initial original checkout was clean; neither the requested sibling worktree nor the new local/remote branch existed.

All implementation is in `/Users/omakhlouk/bsp-sup-tech-evidence-ai`, branch **`feat/evidence-ram-assistant`**. PR #1 and the original branch remain unchanged by this task. This increment does not open another PR, merge or deploy. Repository setup/architecture/status/parity documentation was read; the explicit request to branch from the open PR head and not open a PR takes precedence over CONTRIBUTING's ordinary main-branch/draft-PR workflow.

The original checkout's database file/WAL/shared-memory fingerprints, original branch SHA and status were recorded before implementation, without opening that database for writes. They are checked again before handoff. No preexisting server was listening on 8765/8766 at this increment's start; this work leaves those ports alone. The new preview uses **8780**, a worktree-local synthetic database and a distinct session cookie. Cookies are not separated by port, so the distinct cookie prevents overwriting a colleague's original review session.

## Run the preview

From the new worktree:

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
python3 app/serve.py 8780 --demo --database .local/evidence-ai-dev.sqlite3 --session-cookie-name bsp_evidence_ai_session
```

Open **http://127.0.0.1:8780/app/**. Keep the Terminal running for a manually started preview. The database is synthetic, persistent and separate from `/Users/omakhlouk/bsp-sup-tech/.local/supervision.sqlite3`. Restarting retains requests and proposals; an interrupted running request becomes an explicit failure, while manual assessment work remains available. Repeating initialization does not rewrite existing records or approved versions.

No AI setting is required to start the application. Without approved provider configuration, the assistant shows **AI connection not configured**, identifies missing settings and records a blocked request. It does not substitute a generated fixture or change the working draft.

## Examiner walkthrough

1. Use the officer identity and choose an authorized bank, reporting quarter and assessment. Open **RAM working paper** and select a section, then **Propose update from evidence**. The source library's **Use this version for a RAM proposal** action also carries an explicitly chosen version into the workflow while requiring a section selection.
2. Choose exact stored evidence versions for that bank and reporting quarter. Preview each source; an earlier immutable version from that quarter is a valid deliberate choice. The model receives only the selected source bodies, source-quality metadata, saved target section and examiner request.
3. Request an update. Requesting and generation leave the working section unchanged. A usable response has bounded proposed wording, exact supporting passages and identified evidence gaps. Inspect the current/proposed comparison and open each citation against the actual stored text.
4. Edit and save proposed wording if needed. This creates another immutable proposal version, not an assessment change. Inspect previous proposal versions and source history at any time.
5. Reject with a reason, or explicitly accept and apply the exact reviewed version. Acceptance replaces only the target section's rationale, adds its cited passages and marks that section updated through the existing assessment-save workflow. Ratings, other sections and submitted/approved versions are retained. The ordinary submission and independent assessment review remain separate.
6. If the draft, target, approved baseline, source version or source-document head changed, the proposal is preserved with a **Not applied** explanation. Inspect current work and request a new proposal. Repeating an accepted operation does not create another draft revision or decision.

With no configured model, steps 1–2 and the honest blocked request are available in the production preview. Automated tests exercise generation/edit/reject/accept/conflict/failure behavior with explicitly labeled test-only providers. Test output is not evidence of a successful Azure model call.

## Azure connection and actual verification

**3 December follow-up:** [Read-only Azure discovery](azure-live-verification-2026-12-03.md) refreshed all seven enabled subscriptions and verified an unexpired Cognitive Services audience token. The only visible AI account is allocated to Mai and contains two embedding-only deployments. A direct lab `reimagine-rg` lookup returned `AuthorizationFailed`; its existence and BSP allocation remain unverified. No live inference was attempted. PR #1 has since merged; this existing feature branch is preserved and extended without rewriting its history or changing the original checkout.

The existing PR #1 `generation.py` adapter remains explicitly simulated and separate. The new `ai_provider.py` path uses server-side Azure OpenAI REST, with no simulated fallback. It creates no resources or credentials and changes no organizational permissions. The current environment and project configuration had no Azure/model settings; Azure CLI had an active enabled account, but no approved endpoint/deployment/API version was identified. A read-only resource inventory did not identify a BSP project target or establish an approved binding to any shared model. Login alone is not proof of model access. The existing CLI is installed at `/Users/omakhlouk/miniconda3/bin/az`; it is not currently on the new worktree process’s PATH. For CLI authentication, launch with that existing installation available on PATH. **No live model call was attempted; none succeeded.**

Required process settings are:

| Setting | Meaning |
|---|---|
| `AZURE_OPENAI_ENDPOINT` | Existing approved HTTPS Azure resource endpoint; `/openai/v1` is accepted only with API version `v1` |
| `AZURE_OPENAI_DEPLOYMENT` | Existing approved model deployment with structured-output support |
| `AZURE_OPENAI_API_VERSION` | Explicit supported dated version, optionally `-preview`, or `v1` |
| Authentication | Existing `AZURE_OPENAI_API_KEY`, existing `AZURE_OPENAI_AUTH_TOKEN`, or explicit `AZURE_OPENAI_AUTH_MODE=azure_cli` using an already approved CLI identity and inference permissions |
| `AZURE_OPENAI_TIMEOUT_SECONDS` | Optional 5–60 second network timeout, default 30 |

[The public setting template](../config/azure-ai.env.example) contains no credentials. Values must be supplied through the approved process environment. The service does not automatically load `.env` files. Local `.env.*` files are ignored, and no secret file was created. Configuration presence is reported separately from verified connectivity. The endpoint and credentials are not returned in browser diagnostics, run records or errors. Known authentication, deployment, rate-limit, refusal, timeout and invalid-response failures have safe specific classifications.

The adapter supports Azure's [current v1 API](https://learn.microsoft.com/en-us/azure/foundry/openai/latest) and [structured outputs](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs). The actual approved deployment's capability, API access, networking and inference role must still be verified with a synthetic request after configuration is supplied. No resource or deployment is assumed to exist.

## Persistence and correctness

- `AssistantManifest` freezes the bank, assessment/draft revisions, target-section snapshot/hash, baseline, exact selected source content/hashes and each source-document head/revision.
- `AssistantRun` persists request, configuration state, provider/model identity, queue/running/terminal status and the current proposal pointer. A queued request cannot silently switch to another provider/model after restart.
- `AssistantProposalVersion` is immutable, including proposed wording, verified literal passages, gaps, provenance and human-edit metadata. Shape and literal-source verification do not establish semantic entailment; human review remains necessary.
- `AssistantDecision` is immutable and records the exact accepted/rejected version/hash, actor, time and applied draft revision where relevant. Normal command receipts make uncertain retries safe; a repeated acceptance with a new key also cannot apply twice.

Commands use existing `If-Match`, actor-scoped idempotency receipts, role/institution checks and `BEGIN IMMEDIATE` transactions. Provider calls occur outside transactions. Authorization is rechecked before/after the call and before application. Only the selected bank/quarter's actual stored versions can be requested; cross-bank and cross-period sources are rejected. Corrections after a request do not silently retarget a proposal to a newer source. Applying a proposal uses the existing selected-section save path and rolls back any invalid change before storing a conflict result.

The model has no tools or application authority. Sources and examiner input are untrusted data; structured schema validation, exact version/line/quote verification, bounded requests/responses, no redirect following, timeout handling and sanitized errors precede a usable proposal. Source line splitting in the viewer now matches the backend's line-boundary semantics, including CR and Unicode separators, without rewriting the stored source. All model/source text is rendered as text.

All original prototype views and tabs, My work, existing evidence import/correction, simulated signal summaries and independent RAM/overlay/action workflows remain accessible. There is no global navigation or framework replacement and no schema/seed migration for this feature.

## Verification and screenshots

Baseline: **131 Python tests passed** at the starting implementation. Feature verification adds provider-transport, domain, production-HTTP/restart/session-isolation and browser scenarios. Unit/transport/browser doubles live under `tests/` only; their servers visibly identify **Automated test provider · no live model call**. The normal preview never enables those doubles.

The standard worktree UI test server uses port8781 and `.local/ui-test.sqlite3`; the assistant-only test server uses port8782 and `.local/assistant-ui-test.sqlite3`. Both remove inherited Azure settings and use separate test cookies. Tests with record changes never use the original checkout's database or the persistent development preview.

```sh
npm ci --ignore-scripts
npm run check
python3 -m unittest discover -s tests -v
npm run test:ui
```

Final local verification:

| Check | Result |
|---|---|
| Complete Python suite | **165 passed**, 84.907s; includes original131, 14 Azure transport/config tests, 17 assistant domain tests and 3 production HTTP/restart/session tests |
| Complete browser suite | **43 passed**, 2.7m; all35 original scenarios plus8 assistant scenarios |
| Focused browser check | Proposal/source inspection and evidence-library reload cases also passed after substantive source-fixture improvements |
| JavaScript syntax / whitespace | Passed |
| Production dependency audit | 0 vulnerabilities; runtime remains standard-library Python/native modules |
| Original checkout preservation | Original branch SHA and clean working-tree status unchanged; original DB, WAL and shared-memory bytes, modification times and SHA-256 fingerprints unchanged |
| Actual development preview | Port8780 `/app/` returned200; a blocked request persisted one manifest/run, zero proposal versions, and left the draft unchanged |
| Actual model execution | No live model call attempted; approved target configuration missing |

[Actual screenshots and test/live distinction](evidence-ram-assistant-screenshots.md) include the unconfigured8780 preview, reviewed/accepted/rejected proposals, a stale-context conflict, provider failure and an actual source-line inspection. Images were opened and visually inspected. The older PR #1 screenshot artifacts regenerated by the regression suite were restored from the starting history so this branch includes only new feature screenshots.

Focused implementation commits are `e10703c` (server/provider/persistence/tests) and `9744eb6` (examiner UI/source viewer/browser tests), followed by this documentation/screenshots commit. Final full SHAs and push/remote checks are recorded in the handoff. Provider and citation tests distinguish actual transport behavior under mocked responses from live inference, which remains unverified until approved configuration is supplied.

## Carrying this increment onto main

Only commits in `626eb68e336de6507864c732c2a51bb17ee648fc..feat/evidence-ram-assistant` belong to this increment. After PR #1 merges, update `origin/main`, then carry those new commits in order (or rebase that exact range onto updated main). This avoids replaying PR #1's prototype/backend/UI commits, including if PR #1 is squash-merged. No new PR is opened by this task.
