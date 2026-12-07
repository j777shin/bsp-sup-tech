# Contributing

Follow the verified setup and demonstration in [README.md](README.md). Use synthetic data only. Every checkout stores its own database under ignored `.local/`; do not copy deployed credentials or connect a local process to institutional services.

## Two contributors

Both contributors branch from the confirmed default branch `main`. Keep implementation changes on short-lived feature branches and review through GitHub:

```sh
git fetch origin
git switch main
git pull --ff-only
git switch -c feat/your-focused-change
```

For parallel checkouts without disturbing another person’s working files:

```sh
git worktree add ../bsp-supervision-evidence -b feat/evidence-improvement origin/main
```

Run your worktree on a different port (`python3 app/serve.py 8767 --demo`). Do not share `.local` databases between running worktrees. Never hard-reset, force-push or include another contributor’s unrelated changes. Use your configured Git author; do not invent institutional identities.

```sh
npm ci --ignore-scripts
npm run check
python3 -m unittest discover -s tests -v
npm run test:ui
git -c core.whitespace=trailing-space,space-before-tab,cr-at-eol diff --check
```

Playwright requires installed Chrome or `npx playwright install chromium`. On `feat/evidence-ram-assistant`, tests create only worktree-local `.local/ui-test.sqlite3` (port8781) and `.local/assistant-ui-test.sqlite3` (port8782, test-only provider). Preserve the original review ports8765/8766. The normal preview uses8780 with its own database and `--session-cookie-name bsp_evidence_ai_session`. CSV fixtures use existing CRLF line endings, hence `cr-at-eol` in the whitespace check. There is no application build step. Do not add a bundler, framework or service without a concrete need.

Stage only intended files, make focused commits, then push your branch and open a draft PR against `main`. Include the changed behavior, migration implications, exact checks, synthetic demonstration steps and any limitation. Obtain review; do not merge automatically or deploy this local demonstration using the legacy production scripts. The current feature CI runs verification only.

## Change contracts

- Mutable domain commands use the matching aggregate `revision` in `If-Match`; stale writes return `412 STALE_RESOURCE`. A current but invalid transition returns `409 INVALID_TRANSITION`.
- Retry the same operation with its original `Idempotency-Key`. Keys are scoped to the local workspace, current actor, HTTP method/endpoint and resource. Different payloads with the same key return `409 IDEMPOTENCY_MISMATCH`. Authorization is checked again before replay.
- Resolve identity and scope on the server. Never accept actor, role or approval identity from a request. Extend both the server command policy and domain-role checks when introducing an authorized transition.
- Domain writes, append-only audit, outbox and command receipt commit together under `BEGIN IMMEDIATE`. Provider calls occur outside transactions. Do not mutate immutable source/version records.
- Preserve approved, draft and submitted identities separately. Submission must freeze the exact content and evidence locator/hash manifest. Finding wording and action terms have independent approvals.
- Render document/model content as text. Keep source ownership, supervisory ownership, authority and records custody distinct.
- Extend focused integration tests when changing state transitions, money/ratio arithmetic, authorization, concurrency or deadlines. Avoid tests that only repeat implementation details.

Change navigation in `main.js`, focused operational modules in `app/js/workspace/`, shared evidence in `app/js/evidence.js`, and tokens in `app/styles.css`, workflow decisions in `backend/workflow.py`, evidence in `backend/evidence.py` and indicator rules in `backend/indicators.py`. Keep [implementation status](docs/implementation-status.md) current. New SQLite migrations must preserve existing immutable records and come with an existing-database test; never edit a historical approved snapshot to make a test pass.

Verified 6 December 2026: PR #1 merged; the current draft is [PR #2](https://github.com/WBG-ITS-Innovation/bsp-sup-tech/pull/2), on `feat/evidence-ram-assistant` against `main`. Extend that open work rather than opening a duplicate. Preserve existing `.local/supervision.sqlite3` and development databases; use the isolated [demo runbook](docs/demo/runbook.md) and [screen map](docs/ui-screen-map.md). Do not bulk-complete unassessed/missing evidence sections or silently attach current documents to new work. Run `python3 scripts/evaluate_demo.py` when changing end-to-end contracts. The bounded provider's tool transport is mocked in tests; live inference requires approved configuration and must be reported separately.
