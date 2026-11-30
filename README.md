# BSP supervisory workspace

A persistent **local, synthetic demonstration** of continuous supervision. An officer investigates a concern, inspects versioned evidence, prepares the existing RAM, submits an exact snapshot, obtains independent review, and follows an authorized action through receipt, adequacy, verification and closure. Offsite work has no examination prerequisite.

## Run on macOS

Verified with Python **3.9.6**, SQLite **3.51.0** (check your version below), Node **22.23.2** and npm **10.9.8**. The application itself uses the Python standard library and native JavaScript modules; no Python packages, API credentials or database service are needed. Node/npm are for verification only.

```sh
python3 --version
python3 -c 'import sqlite3; print(sqlite3.sqlite_version)'
python3 app/serve.py --demo
```

Open **http://127.0.0.1:8765/app/**. The server binds only to loopback. `--demo` explicitly enables local synthetic identities. Records persist in this checkout’s ignored `.local/supervision.sqlite3`, including after server restart. Another checkout gets independent storage. A second browser session can select a separate identity.

To use another port and isolated database:

```sh
python3 app/serve.py 8767 --demo --database .local/colleague.sqlite3
```

No `.env` is read for this local service. The existing `.env.example` concerns the old production deployment; do not copy deployed credentials or run deployment scripts for local setup.

## Repeatable demonstration

1. Select **Lara Santos (demo) · officer**, `Sample Thrift Bank — Review Fixture` (`INS-0007`), `2026Q3`. Open Evidence and inspect the synthetic document and its cited lines.
2. Open Assessments & reviews. Inspect the prior approved version and RAM, confirm review of carried sections, then edit a section’s state, ratings, rationale and citation lines. Save and submit. The editable draft disappears; the immutable submitted card remains.
3. Switch to **Teresa Villanueva (demo) · reviewer**, open Reviews, compare the exact submitted version with its declared baseline, enter a rationale and return it.
4. Switch to officer. Review the successor draft, revise and resubmit. Switch to reviewer and approve this exact version. Finding wording has its own amendment and approval workflow.
5. As officer, propose an action linked to the approved finding, three required items and a commitment. As reviewer authorize the exact terms. As officer record **simulated issuance** and a simulation reference. No messages are sent.
6. Record response items and an institution completion claim. As reviewer explicitly accept adequate items, verify the commitment with evidence, then authorize closure. Partial receipt or self-reported completion cannot close work. The concern remains open.
7. Reload or restart the service. The record, immutable versions and audit remain. Management counts and drilldowns share the same snapshot and deadline predicate. An already-past deadline is eligible only after issuance. Evaluate overdue work, then make a separate authorized escalation decision.

Officer and reviewer are scoped to `INS-0007` and `INS-0011`. **Restricted officer (demo)** is scoped only to `INS-0001`; switching to this identity demonstrates server enforcement. Group context lists only permitted member institutions and never invents an aggregated group rating. These are server sessions in explicit demo mode, **not enterprise SSO**.

The scenario clock is **2026-12-14T01:00:00Z**, Asia/Manila, business date **2026-12-14**. It is intentionally independent of the actual date. Audit recording uses actual UTC. Q3 is the half-open interval `[2026-07-01, 2026-10-01)`. Assessments are seeded for Q3; Q2 shows source observations with no editable Q3 assessment disguised as Q2. Open-work metrics include obligations from all originating quarters and disclose that definition.

## Verification

```sh
npm ci --ignore-scripts
npm run check
python3 -m unittest discover -s tests -v
npx playwright install chromium
npm run test:ui
```

On this Mac, Playwright uses the installed Google Chrome if present. Otherwise it uses Playwright Chromium. If browser download fails because of a corporate certificate chain, configure your approved CA trust; do not disable TLS verification. UI tests use a freshly reset **`.local/ui-test.sqlite3` on port 8766**, never the interactive database. Screenshots are written under `.local/screenshots/`; failing test artifacts go under ignored `test-results/`. No bundler/build is required: the checked ES modules are served directly. CI runs syntax, Python integration and Playwright checks; it contains no deployment step.

```sh
python3 -m app.backend.worker
```

This evaluates overdue obligations transactionally using the fixed scenario clock and deduplicates escalation-review work. It does not approve actions or fabricate responses. Draft generation has a separate small in-process worker: it persists queued/running/terminal states and calls its provider outside database transactions. Interrupted running jobs become explicit failures on restart.

## Evidence and indicator imports

Evidence supports UTF-8 **plain text** only. Other formats receive an explicit rejection; convert them to text for this demo while retaining originals in the approved source repository. Evidence text is rendered as text and downloaded as `text/plain`, never executed. Limits: 1 MiB HTTP request; evidence batch 256 KB, up to 50 items, 100 KB per text document; indicator batch up to 100 items.

Evidence → Controlled manual import takes a JSON **array**, previews row errors and requires an explicit commit. Example:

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
| Operational screens, forms and evidence viewer | `app/js/workspace.js` |
| Visual tokens, responsive layout, focus | `app/styles.css` (`:root` upgrade tokens near end) |
| Static explanatory pages | `app/js/screens/{home,flow,coverage,scenarios}.js` |
| Transactional storage, immutable records, audit/outbox | `app/backend/core.py` |
| Scope, local identities, command concurrency/retry, metrics/clock | `app/backend/service.py` |
| Assessments, findings, action rules, handback | `app/backend/workflow.py` |
| Evidence limits/import/correction | `app/backend/evidence.py` |
| Decimal calculations, definitions, rules/evaluations | `app/backend/indicators.py` |
| Simulated provider interface and persisted runs | `app/backend/generation.py` |
| HTTP transport/static allowlist | `app/backend/http.py` |

See [implementation status](docs/implementation-status.md), [architecture and migrations](docs/architecture.md), [verification evidence](docs/verification.md) and [contribution guide](CONTRIBUTING.md).

## Modes, boundaries and troubleshooting

Working: SQLite persistence, exact-version assessment/finding review, evidence content/citations/imports, observations/rules, actions/responses/verification/closure, approved extensions, escalation reviews, handback, scoped exports and management drilldowns.

Simulated: identities, fixture approvals/history, drafting provider, explicitly simulated dispatch. Manually recorded dispatch is a local record of an external reference, not transmission. Live AI, institutional connectors, enterprise authentication and external reporting queues remain unconfigured/planned. No inference or institutional data transmission occurs. Provider integration requires approved configuration and a separately authorized credential setup; there is no key in this project.

BSP confirmation is still needed for legal deadlines, approval authority, scope precedence, threshold levels, SAFr scales/aggregation, the proposed NPL formula’s overlapping inputs, and exceptional closure. No automatic supervisory rating calculation is asserted.

If a port is busy, stop your local process or use another port. A stale-save error preserves your text; use **Load latest alongside my edits**, compare, and explicitly reload when ready. An uncertain save exposes **Recover original save**, retaining the original command key across reload. Evidence access is rechecked per request; changing to the restricted identity removes previously authorized access. SQLite locks return a recoverable storage error; retry the original command key.

Stop the local service before resetting **only its synthetic data**:

```sh
python3 scripts/reset-local.py
```

For an alternate local database, pass only its file name, e.g. `python3 scripts/reset-local.py colleague.sqlite3`. The script accepts no paths or database URLs and refuses symlinks. Restart with `--demo` to seed again. The legacy generator needs the untracked `refs/dsp_data_model.json`; the committed fixture and backend repeatable seed do not require it.

The existing `Dockerfile`, `compose.yaml` and production scripts remain the **legacy static deployment**, which does not serve this new API. They were not run or modified. This branch is local/demo work; production backend hosting, enterprise security and migration planning require a separate reviewed deployment change. Do not deploy this feature branch using the old guide.
