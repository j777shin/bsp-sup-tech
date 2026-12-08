# Application

The persistent local supervisory workspace uses Python’s standard-library service and native HTML/CSS/ES modules. From the repository root:

```sh
python3 app/serve.py --demo
```

Open http://127.0.0.1:8765/app/ . Records persist in ignored `.local/supervision.sqlite3`. `--demo` explicitly enables synthetic local identities; it is not enterprise SSO.

See the root [README](../README.md) for verified macOS setup, identities, repeatable demonstration, tests and safe reset; [CONTRIBUTING](../CONTRIBUTING.md) for collaboration; [implementation status](../docs/implementation-status.md) and [architecture](../docs/architecture.md) for decisions and limitations.

- `js/main.js`: shell, hash navigation, shared context, save/retry/conflict recovery.
- `js/workspace.js`: small route dispatcher; `js/workspace/*.js` contain focused operational screens.
- `styles.css`: one visual-token and shared-component system; `about.css` scopes historical layouts and `assessment.css` supplies workbench components.
- `js/components.js` and `js/evidence.js`: shared labels, dates, tables, confirmations, deliberate evidence choices and responsive exact-version viewer.
- `backend/`: SQLite storage, local sessions, authoritative domain workflows, evidence/indicator imports, management/evaluator and simulated drafting.
- `js/screens/{home,flow,coverage,scenarios}.js`: retained read-only historical explanatory content under About.
- `js/data.js` and `js/m365.js`: compatibility reads for About; operational writes use the service. Old individual screen modules remain in the tree for historical reference but are not operational route handlers.

The previous app had memory-only writes and a static server. Serving only these files with `python3 -m http.server` no longer supports operational workflows. The root `compose.yaml` deployment runs the API behind Nginx; see the root [deployment guide](../DEPLOYMENT.md). It is a synthetic demo, not a production supervisory system.

Live providers, source-system connectors, enterprise authentication and actual dispatch are unconfigured. The adapter/identity/issuance labels distinguish working local persistence from simulation. Policy examples await BSP validation.
