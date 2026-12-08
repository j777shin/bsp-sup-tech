For the 8 December Solution2 increment on `feat/solution2-delivery-20261215`, use the [morning handoff and DSIB walkthrough](../delivery-2026-12-15/handoffs/OVERNIGHT_01.md): verified local preview8790, existing lead database preserved. Its illustrative analytical examples and deterministic assistance do not establish live BSP/Azure connections. Current Docker asset inclusion was checked statically/native; a fresh image build was not run because the local Docker daemon is unavailable. Earlier container results below are historical.

For the current bounded colleague-review pass, use [Jeongmin’s seven-minute case walkthrough and safe fresh-session procedure](jeongmin-review.md). Earlier demonstrations below remain available.

# Reproducible synthetic demonstration

Use branch `feat/evidence-ram-assistant` in the existing PR #2 worktree. No secrets or institutional services are required. Python 3.9+ with SQLite JSON support runs the native service; Node/npm/Chrome or Playwright Chromium are needed only for frontend verification. No bundler/build is required.

## Native, one process

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
python3 app/serve.py 8780 --demo --assistant-mode demo --database .local/pr2-demo.sqlite3 --session-cookie-name bsp_pr2_demo
```

Open **http://127.0.0.1:8780/app/**. Keep the process running. This explicitly selects deterministic assistance; manual workflow and existing legacy simulation remain available. Storage persists across restarts; this command never resets it. Default assistant mode without that flag is connected/unconfigured, preserving the earlier truthful preview.

## Native, separate queue owner

Terminal 1:

```sh
python3 app/serve.py 8780 --demo --assistant-mode demo --workers external --database .local/pr2-demo.sqlite3 --session-cookie-name bsp_pr2_demo
```

Terminal 2, after the API starts:

```sh
python3 -m app.backend.worker --watch --assistant-mode demo --database .local/pr2-demo.sqlite3
```

Run one worker for that database. API and worker must use the same database and assistant mode. Without a worker, queued runs remain queued and manual editing still works. For one job cycle omit `--watch`. On worker restart an interrupted call is recorded as failed; completed proposals and human pauses survive. The deadline evaluator creates escalation-review work, never automatic approval or escalation.

## Container demo

```sh
docker compose -f compose.demo.yaml up --build -d
docker compose -f compose.demo.yaml ps
curl --fail http://127.0.0.1:8765/api/health
```

Open **http://127.0.0.1:8765/app/**. This separate configuration packages Python 3.13.11 frontend/API/assets and a job-runner service using the same named `demo-data` volume. The official Python image is pinned by digest. It runs as UID10001, publishes loopback only, uses explicit deterministic assistance and has no Azure environment/credentials. The root `Dockerfile` / `compose.yaml` deploys the public HTTPS synthetic demo described in [DEPLOYMENT.md](../../DEPLOYMENT.md). `--container-demo` binds inside the container; it must be published only on host loopback as provided. This is a local demonstration using the standard-library HTTP server, not a production hosting design.

The demo bridge uses `10.254.240.0/28`, checked free on the review host, because that Docker daemon had exhausted its automatic address pools. If it overlaps your local/VPN networks, select another free private subnet with `BSP_DEMO_SUBNET=... docker compose -f compose.demo.yaml up --build -d`. Do not remove unrelated networks. Use only one active instance with this default subnet/port, or choose another free subnet and published port consistently.

```sh
docker compose -f compose.demo.yaml logs --tail 40 app worker
docker compose -f compose.demo.yaml restart
docker compose -f compose.demo.yaml down
```

`down` preserves the named volume. Do not add `-v` unless deliberately destroying this isolated synthetic demonstration. Keep existing colleague databases/volumes separate. [Actual native/container verification and dependency status](verification-2026-12-06.md) distinguish completed tests from configuration-only checks.

## Repeatable evaluation and review package

```sh
python3 scripts/evaluate_demo.py --help
python3 scripts/evaluate_demo.py
npm ci --ignore-scripts
npm run check
python3 -m unittest discover -s tests -v
npm run test:ui
```

The evaluator uses temporary storage by default; optional persistent evaluation storage must be a **new** `evaluation-*.sqlite3` under `.local`. It refuses to overwrite an existing database. Its JSON result contains expected/actual outcomes and requirement IDs; an optional full authorized JSON package can be produced for inspection. UI tests reset only dedicated `.local/ui-test.sqlite3` and assistant-test storage on test ports8781/8782. Do not run parallel UI suites against those same databases/ports.

## Eight-minute review route

1. My work: Lara Santos, synthetic officer, INS-0007 (Sample Thrift Bank07), 2026Q3. Open the assessment task; inspect the same scoped queue as a schedule. Dates come from recorded work, not a second calendar database.
2. Open institution/risk-area analysis. Inspect NPL source/basis, adjacent-quarter change (6.1%→6.8%=+0.7pp), and the credit/ECL working-paper evidence. Synthetic values/definitions are not approved methodology.
3. In RAM select a section, open **Propose update from evidence**, deliberately select exact sources/observation and request deterministic preparation. Inspect bounded steps, baseline mapping, citations, missing/conflicting evidence and actual validation limits. Follow a citation to its stored line.
4. Reject a weak proposal; request another, edit its wording and use the exact reviewed version in the draft. Confirm the approved version remains unchanged. Review eligible carried sections individually or through the existing explicit unchanged-section preview; missing/not-assessed sections cannot be bulk-promoted.
5. Submit. Switch to the reviewer, compare exact submission/baseline, return with a reason. Officer revises/resubmits. Reviewer approves the exact corrected version. The previously applied RAM remains in effect. In **RAM application**, compare changes and inspect exact cited passages, attest review, enter a rationale and choose **Apply approved version to RAM**. Confirm the exact version/hash. Show the separate applied RAM and immutable old/new application receipt. This local synthetic authority policy awaits BSP validation.
6. In Decisions and CAPs prepare action terms against an approved finding; reviewer authorizes exact terms; officer records **simulated issuance**. Record two of three requested items. Reviewer accepts only one; observe that receipt/claim alone cannot close work.
7. Record the remaining evidence, assess adequacy and independently verify the required commitment. Reviewer closes the action; concern remains open. Existing handback acceptance can be shown separately.
8. Correct a source; inspect impacted proposal/approved work and preserved historical citations. Trigger the clearly labeled demo provider failure. Show manual draft unchanged, stale-write/access denial and the audit/export. Use the executable evaluation to inspect connector outage/lost-ack reconciliation with one simulated destination record.

Timings are suggested, not measured performance claims. Fictional identities, fixed scenario business date (14 Dec2026, Manila), synthetic evidence and deterministic provider are labeled. Audit timestamps use actual UTC. No official FRN, institutional communication or live AI success is fabricated.

## Operations and recovery

`/api/health` probes database and reports safe mode/configuration, not successful inference or worker liveness. Use Compose `ps`/worker logs and persisted run states to diagnose jobs. A failed iteration produces a sanitized message; inspect the run outcome. Resource errors preserve edit/retry recovery. For a locked database retry the same command key; do not create a second action. For uncertain connector outcome reconcile its original hash/key.

Stop processes before backup/reset. A stopped `.sqlite3` can be copied to a protected local backup; when a live backup is required use SQLite's backup API, not an unsafe copy of the main file without WAL. Restore to a new isolated `.local` filename and verify immutable hashes with the evaluator/tests. There is no destructive schema migration in this increment. Rollback uses the previous Git commit and a separately preserved compatible database; never rewrite immutable approved history. Native reset remains `python3 scripts/reset-local.py pr2-demo.sqlite3` only after deliberately stopping that demo. Production backup/retention, monitoring and rollback require BSP/platform ownership and approval.

## Current review preview and action preparation (7 December)

The active isolated preview is **http://127.0.0.1:8784/app/**:

```sh
python3 app/serve.py 8784 --demo --assistant-mode demo --database .local/pr2-review-2026-12-07.sqlite3 --session-cookie-name bsp_pr2_review
```

In Decisions and CAPs, open **Propose action** with assessment `ASM-INS-0007` selected. Under **Prepare action wording**, deliberately choose the approved finding, approved section and exact evidence; enter a preparation request. Prepare the draft, inspect its cited evidence, edit/save the wording, and explicitly use the reviewed version. **Copy reviewed wording to action form** fills the concern, approved finding and terms. The officer supplies the required information, commitments and deadline before **Propose action**. A reviewer separately authorizes exact terms; issuance and independently verified closure remain separate. The saved Action retains the assistant decision, manifest, proposal hash, exact evidence citations and approved assessment/finding basis. Source changes prevent use of stale preparation.

The preview uses deterministic preparation, not live inference. See [current Azure deployment/access diagnosis and unsent IT request](../azure-connectivity-2026-12-07.md). Existing scenario business dates are labelled in the app; they are synthetic dates, not today's operational queue.
