# BSP supervisory workspace

A persistent **local, synthetic demonstration** of continuous supervision. An officer investigates a concern, inspects versioned evidence, prepares the existing RAM, submits an exact snapshot, obtains independent review, and follows an authorized action through receipt, adequacy, verification and closure. Offsite work has no examination prerequisite.

## Current PR: institution-centred supervisory work

8 December 2026: [PR #3](https://github.com/WBG-ITS-Innovation/bsp-sup-tech/pull/3), `feat/solution2-connected-workflow`, continues from current main `827adcb`. PR #2 is merged. The default Institutions directory makes every authorized institution discoverable across a fictional demonstration portfolio of 20 banks and one pawnshop NBFI, with search, type/group/period/data-availability filters and direct workspaces. It clearly identifies the missing authoritative BSP register. Portfolio analytics remains one click away, with calculated trends, a movement heatmap and an actual filtered CSV. Open a bank to inspect sources, authorized peers and statistical baselines, save analytical evidence and editable investigation material, then continue into the existing exact-version assessment/review/RAM/action/communication workflow. Institution tabs connect profile, financial analysis, applicable task insights, exact documents, assessments/RAM, findings and follow-up. Saved reply comparisons and editable proposed responses have separate exact wording review; FLORA procedures live in Internal operations. Existing routes and Jeongmin's closure, HTTP and deployment fixes remain.

From this checkout, a separate offline demonstration needs no credentials:

```sh
python3 app/serve.py 8860 --demo --assistant-mode demo --database .local/analytics-demo.sqlite3 --session-cookie-name bsp_analytics_demo
```

Open **http://127.0.0.1:8860/app/**. Choose **Portfolio analyst · read only** in Demo settings for all 21 fictional institutions. The default bank officer sees only assigned INS-0007/0011; choose NBFI case officer for the separate source/financial/location/follow-up example, and NBFI case reviewer for exact wording review. Bank analytics and Power BI still cover only the original 20 banks. This explicit mode uses deterministic assessment assistance and honestly marks analytical Azure generation unavailable. Saved work persists in that database. Native analysis works independently of external services.

The real synthetic Power BI report is embedded with report/model-scoped, view-only tokens; it requires the full-portfolio identity and an approved existing Power BI CLI session on the server. Report filters are presentation, not security; native working corrections are labeled as different from its published snapshot. Real Azure application requests succeeded during this increment, but the latest recheck returned upstream `401 PermissionDenied` for the approved principal on `hanw-oai`; that resource's owner must restore inference-operation access before a new live acceptance run. Do not infer live access from demo tests. See the [current handoff, screenshots, checks and exact dependencies](docs/delivery-2026-12-15/handoffs/ENGINEERING_READY_01.md) and [Power BI source/model/authoring record](scripts/powerbi/README.md). Local CLI credentials are not a hosted identity; hosted/enterprise access and human product/domain acceptance remain pending.

## Historical bounded evidence-to-RAM checkpoint

Verified 6 December 2026: default branch `main`; PR #1 merged; existing [draft PR #2](https://github.com/WBG-ITS-Innovation/bsp-sup-tech/pull/2) continues on `feat/evidence-ram-assistant`. The original analytical tabs and workflow controls remain. My work now provides contextual continuation and a schedule from the same queue; assessment preparation shows evidence, baseline, gaps, bounded steps and the next human decision.

For the complete runnable demonstration, explicitly select deterministic assistance:

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
python3 app/serve.py 8780 --demo --assistant-mode demo --database .local/pr2-demo.sqlite3 --session-cookie-name bsp_pr2_demo
```

Open **http://127.0.0.1:8780/app/**. The [runbook](docs/demo/runbook.md) also documents a separate job runner and a loopback-only full-stack Docker demo using `docker compose -f compose.demo.yaml up --build -d`. Storage and human review pauses persist. Neither option needs credentials or institutional connections. The connected mode remains the default when `--assistant-mode` is omitted and never silently falls back to a fixture.

Review [before/after and complete-journey screenshots](docs/demo/screenshots.md), [actual checks](docs/demo/verification-2026-12-06.md), [all 50 requirements and current coverage](docs/requirements/traceability.csv), [integration/API contracts](docs/integrations/contracts.md), [bounded provider/tool limits](docs/ai/workflow.md) and [vendor handover](docs/vendor-handover/README.md). `python3 scripts/evaluate_demo.py` replays the complete synthetic return/resubmit/approved-RAM/action/verified-follow-up journey and exceptions without touching an interactive database. Valid citations/JSON are mechanical checks; expert semantic evaluation and live Azure/BSP integrations remain unverified.

## Earlier evidence-to-RAM feature increment

This branch adds an evidence-to-RAM assistant separately from PR #1. It starts at `626eb68` in the sibling `bsp-sup-tech-evidence-ai` worktree. Use its isolated preview:

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
python3 app/serve.py 8780 --demo --database .local/evidence-ai-dev.sqlite3 --session-cookie-name bsp_evidence_ai_session
```

Open http://127.0.0.1:8780/app/ . From a selected RAM section, choose **Propose update from evidence**. Requests freeze exact source versions; reviewed proposals can be edited, rejected or explicitly applied to the working section. The real Azure adapter has no simulated fallback. Without approved configuration the UI reports **AI connection not configured** and retains the draft. See [setup, demonstration, correctness and verification](docs/evidence-ram-assistant.md), including the exact missing settings, [screenshots](docs/evidence-ram-assistant-screenshots.md) and the distinction between automated test output and a live model call. Original prototype views and workflows remain available.

The [3 December Azure discovery report](docs/azure-live-verification-2026-12-03.md) records the authenticated read-only investigation, visible embedding-only candidate, lab authorization error and exact allocation information still needed before live inference.

## Run on macOS

Verified with Python **3.9.6**, SQLite **3.51.0** (check your version below), Node **22.23.2** and npm **10.9.8**. The application itself uses the Python standard library and native JavaScript modules; no Python packages, API credentials or database service are needed. Node/npm are for verification only.

```sh
python3 --version
python3 -c 'import sqlite3; print(sqlite3.sqlite_version)'
python3 app/serve.py --demo
```

Open **http://127.0.0.1:8765/app/**. The server binds only to loopback. `--demo` explicitly enables local synthetic identities. Records persist in this checkout’s ignored `.local/supervision.sqlite3`, including after server restart. Another checkout gets independent storage. A second browser session can select a separate identity.

Keep that Terminal tab open while reviewing; request logs are normal and the command continues running. Pressing Ctrl+C or closing the tab stops the preview. A Git push does not start a local server. After backend code changes, stop the old server with Ctrl+C, run the same demo command again, then reload the browser. Restarting preserves the existing database; do not reset it for a UI review.

If the browser reports `ERR_CONNECTION_REFUSED`, verify the listener and response:

```sh
lsof -nP -iTCP:8765 -sTCP:LISTEN
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8765/app/
```

If no server is listening, run the demo command from this checkout. If an older server is listening, restart it in its Terminal so the current Python backend is loaded along with the current frontend.

To use another port and isolated database:

```sh
python3 app/serve.py 8767 --demo --database .local/colleague.sqlite3
```

No `.env` is read for this local service. The existing `.env.example` concerns the old production deployment; do not copy deployed credentials or run deployment scripts for local setup.

## Repeatable demonstration

1. Open **Demo settings** from the header identity menu and select **Lara Santos · officer**, `Sample Thrift Bank 07` (`INS-0007`), `2026Q3`. Open Evidence library (More workspaces) and inspect the synthetic document and its cited lines.
2. Open the selected assessment from My work, the institution detail or RAM working paper. Inspect its approved version and full RAM. New synthetic drafts identify genuine carried sections as **Carried forward · review needed**: preview, select and confirm only unchanged eligible sections. **Not assessed** and **Evidence missing** are never bulk-promoted. Existing local drafts keep their original states; review their sections individually rather than resetting data. Select a matrix cell, review its rationale/ratings and deliberately chosen evidence/cited lines, then Save section and Submit for review. Submitted content is preserved and no competing draft opens.
3. In Demo settings switch to **Teresa Villanueva · reviewer**. Open the eligible review pool or Reviews queue. Compare the selected submitted version with its declared baseline, filter changed/unchanged sections, enter a rationale and choose **Return for revision**. Confirm the displayed submission.
4. Switch to officer, select that successor assessment, review unresolved sections, revise and resubmit. Switch to reviewer and choose **Approve assessment**, confirming this exact submission. Finding wording has its own amendment and approval workflow.
5. As officer, open the selected institution’s Decisions and CAPs → Current actions and choose **Propose action**, linked to the approved finding, three required items and a commitment. As reviewer authorize the exact terms. As officer record **simulated issuance** and a simulation reference. No messages are sent.
6. Record only the response items actually received, deliberately select relevant evidence for each, and record any institution completion claim. As reviewer explicitly accept adequate items, verify the commitment with evidence, then authorize closure with the concern’s next review date. Partial receipt or self-reported completion cannot close work. Closure (and any reopening) is added to the concern’s action outcomes and the institution tickler; the concern’s status remains the officer’s separate judgment.
7. My work distinguishes explicit personal assignment from an eligible team pool across permitted institutions. Counts open the matching filtered queues. Reload or restart the service. The record, immutable versions and audit remain. Management counts and drilldowns share the same snapshot and deadline predicate. An already-past deadline is eligible only after issuance. Evaluate overdue work, then make a separate authorized escalation decision.

Officer and reviewer are scoped to `INS-0007` and `INS-0011`. **Restricted officer (demo)** is scoped only to `INS-0001`; switching to this identity demonstrates server enforcement. Group context lists only permitted member institutions and never invents an aggregated group rating. These are server sessions in explicit demo mode, **not enterprise SSO**.

The scenario clock is **2026-12-14T01:00:00Z**, Asia/Manila, business date **2026-12-14**. It is intentionally independent of the actual date. Audit recording uses actual UTC. Q3 is the half-open interval `[2026-07-01, 2026-10-01)`. Assessments are seeded for Q3; Q2 shows source observations with no editable Q3 assessment disguised as Q2. Open-work metrics include obligations from all originating quarters and disclose that definition.

## Original prototype preservation

All 14 original named views are accessible alongside My work. Signals, concerns, weekly signal summaries, assessment drafting, requests and the stored evidence library remain distinct. See [the baseline parity audit](docs/prototype-parity.md) for the verified b4708b7 comparison, full tab mapping, restored actions and remaining differences, and [the before/after gallery](docs/prototype-parity-screenshots.md) for actual screens. Startup imports only missing synthetic source history with version markers; existing saved records and immutable versions are preserved. Historical scenario tasks are not replayed as new approvals.

## Verification

```sh
npm ci --ignore-scripts
npm run check
python3 -m unittest discover -s tests -v
npx playwright install chromium
npm run test:ui
```

On this Mac, Playwright uses the installed Google Chrome if present. Otherwise it uses Playwright Chromium. If browser download fails because of a corporate certificate chain, configure your approved CA trust; do not disable TLS verification. On this feature branch, UI tests use freshly reset **`.local/ui-test.sqlite3` on port8781** and a separate **`.local/assistant-ui-test.sqlite3` on port8782** for explicitly labeled test-provider scenarios, never the interactive database. The original review ports8765/8766 are left alone. Screenshots are written under `.local/screenshots/`; failing test artifacts go under ignored `test-results/`. No bundler/build is required: the checked ES modules are served directly. CI runs syntax, Python integration and Playwright checks; it contains no deployment step.

```sh
python3 -m app.backend.worker
```

This runs one generation/assistant/deadline cycle using the fixed scenario clock and deduplicates escalation-review work. It does not approve actions or fabricate responses. Add `--database .local/pr2-demo.sqlite3 --assistant-mode demo --watch` to use it as the separate persistent queue owner with an API started using `--workers external`. Otherwise the API retains its embedded generation workers. Use one queue owner per database and matching assistant modes. Interrupted running jobs become explicit failures on worker restart; completed proposals and human decisions remain.

## Evidence and indicator imports

Evidence supports UTF-8 **plain text** only. Other formats receive an explicit rejection; convert them to text for this demo while retaining originals in the approved source repository. Evidence text is rendered as text and downloaded as `text/plain`, never executed. Limits: 1 MiB HTTP request; evidence batch 256 KB, up to 50 items, 100 KB per text document; indicator batch up to 100 items.

Evidence → **Import evidence** supports structured metadata and optional UTF-8 `.txt` file content. Preview validation, correct errors and explicitly commit. Indicator observations have a structured entry form with decimal source units; Advanced JSON accepts the arrays below:

```json
[{"title":"Synthetic credit file review","sourceOwner":"Institution reporting team","period":"2026Q3","receivedDate":"2026-10-15","version":"1","content":"Section 1. Review\nThree files require verification.","qualityStatus":"unverified"}]
```

For indicator imports select Indicator observations, then use decimal strings:

```json
[{"indicatorCode":"NPL_RATIO","period":"2026Q3","value":"0.068","unit":"%","source":"Published synthetic return","qualityStatus":"verified"}]
```

Identical document versions/hashes and observation identities/hashes are idempotent even with a different command key; conflicting immutable content is rejected. Correct an existing document through **Create corrected version**, using its concurrency revision. Earlier approved citations keep their original versions and locators; correction notices identify affected work. Indicator definitions, observations, rule versions and evaluations are separate. Rules can be published by the reviewer for the selected institution. Historical evaluations retain their original rules; successors apply to new eligible evaluations.

## Architecture and editing

| Change | Entry point |
|---|---|
| Navigation, hash/deep links, context, save recovery | `app/js/main.js` |
| Screen map and operational modules | `docs/ui-screen-map.md`, `app/js/workspace/*.js` |
| Shared labels/dates/tables, evidence choices/viewer | `app/js/components.js`, `app/js/evidence.js` |
| Visual tokens, responsive layout, focus | `app/styles.css`, scoped `app/about.css` and `app/assessment.css` |
| Static explanatory pages | `app/js/screens/{home,flow,coverage,scenarios}.js` |
| Transactional storage, immutable records, audit/outbox | `app/backend/core.py` |
| Scope, local identities, command concurrency/retry, metrics/clock | `app/backend/service.py` |
| Authorized portfolio queues, institution summaries and observation history | `app/backend/readmodels.py` |
| Assessments, findings, action rules, handback | `app/backend/workflow.py` |
| Evidence limits/import/correction | `app/backend/evidence.py` |
| Decimal calculations, definitions, rules/evaluations | `app/backend/indicators.py` |
| Simulated provider interface and persisted runs | `app/backend/generation.py` |
| Bounded assistant, tools, Azure transport and model tool loop | `app/backend/{ram_assistant,assistant_tools,ai_provider,ai_tool_provider}.py` |
| Simulated delivery/reconciliation contract harness | `app/backend/integrations.py` |
| HTTP transport/static allowlist | `app/backend/http.py` |

See the [screen map and UI editing guide](docs/ui-screen-map.md), [before/after screenshot gallery](docs/ui-refinement-screenshots.md), [implementation status](docs/implementation-status.md), [architecture and migrations](docs/architecture.md), [verification evidence](docs/verification.md) and [contribution guide](CONTRIBUTING.md).

## Modes, boundaries and troubleshooting

Working: SQLite persistence, exact-version assessment/finding review, evidence content/citations/imports, observations/rules, actions/responses/verification/closure, approved extensions, escalation reviews, handback, scoped exports and management drilldowns.

Simulated: identities, fixture approvals/history, legacy drafting provider, explicitly selected deterministic assistant and simulated dispatch/reconciliation. Manually recorded dispatch is a local record of an external reference, not transmission. Assistance requires explicit sources, preview and draft-only adoption. The connected Azure adapter supports bounded model-selected read tools and has mocked transport coverage; no live inference succeeded in this review. Approved Azure endpoint/text deployment/API/auth/network, institutional connectors, enterprise authentication and external reporting queues remain dependencies. There is no institutional transmission, credential provisioning or fixture fallback reported as live AI.

BSP confirmation is still needed for legal deadlines, approval authority, scope precedence, threshold levels, SAFr scales/aggregation, the proposed NPL formula’s overlapping inputs, and exceptional closure. No automatic supervisory rating calculation is asserted.

If a port is busy, stop your local process or use another port. A stale-save error preserves your text; use **Compare changes** to compare local and current field values and deliberately reconcile before saving. Dirty context/identity switches offer Save and switch, Discard and switch, or Cancel. Record/actor/draft-scoped edit buffers survive reloads; later workflow transitions keep earlier unsaved wording available for recovery. An uncertain save exposes **Recover original save**, retaining the original command key across reload. Evidence access is rechecked per request; changing to the restricted identity removes previously authorized access. SQLite locks return a recoverable storage error; retry the original command key.

Reset is optional and destroys that local synthetic workspace. Preserve existing work when verifying UI changes: use a separate `.local/refinement-*.sqlite3` database as documented in the screen map. Only if you deliberately want to reset your own stopped local demo:

```sh
python3 scripts/reset-local.py
```

For an alternate local database, pass only its file name, e.g. `python3 scripts/reset-local.py colleague.sqlite3`. The script accepts no paths or database URLs and refuses symlinks. Restart with `--demo` to seed again. The legacy generator needs the untracked `refs/dsp_data_model.json`; the committed fixture and backend repeatable seed do not require it.

The `Dockerfile` / `compose.yaml` deployment serves the synthetic demo app and API behind Nginx, with SQLite in a persistent Docker volume. It is **not production-ready**: anyone who can reach the site can switch demo identities and change synthetic records. Do not enter real or confidential data. Enterprise authentication and server-side user/role/institution mapping require a separately approved implementation. See [DEPLOYMENT.md](DEPLOYMENT.md) for the public-demo deployment and its limitations. The separate `Dockerfile.demo` / `compose.demo.yaml` setup is for local review on host loopback; see [the runbook](docs/demo/runbook.md).
