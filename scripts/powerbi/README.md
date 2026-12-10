# Dedicated synthetic Power BI report

This is an actual Fabric semantic model and Power BI PBIR report in the existing Innovation Lab workspace, not a simulated integration. It contains only the repository's fictional source data. No BSP service is connected.

`published.json` records the actual model/report IDs, returned embed/web URLs, source hashes and pin/verification times. `source-snapshot.json` is the exact normalized source. `verification-data.json` contains actual read-only DAX results. `browser-verification.json` and `screenshots/` record actual strict-TLS Chrome rendering after integration through this lane's isolated component harness.

Run the local data plan with `python3 scripts/powerbi/provision.py`. `--create` authorizes remote creation only in the hard-coded existing workspace and refuses when a published manifest already exists. It never creates capacity or changes identities/permissions. The import model uses literal synthetic M tables, without external data sources. Creation handles Fabric's asynchronous operation/results; definition updates have no result body. Existing published objects are not automatically replaced or synchronized with native working corrections.

For isolated verification, run `python3 scripts/powerbi/preview.py` on **127.0.0.1:8853**, then `node scripts/powerbi/verify-browser.mjs` with the existing Playwright installation. Where dependencies live in the lead worktree, set `BSP_PLAYWRIGHT_MODULE=/Users/omakhlouk/bsp-sup-tech-publish-20261208/node_modules/@playwright/test`. The harness is for local verification only and must not be deployed. It uses its own HttpOnly/SameSite cookie and in-memory demo sessions; no shared database or credentials are written.

The host application's integration remains lead-owned: import the backend status/embed functions, authenticate the actor using the normal server session, set `Cache-Control: no-store`, load the vendored Microsoft SDK, render/bind the component, and allow `https://app.powerbi.com` frames through CSP. See the task handoff for the exact interfaces.

The server obtains an operator credential only in memory, verifies the exact report/model binding, then uses Power BI GenerateToken V2 for **this report and dataset only**, `allowEdit=false`, lifetime15 minutes. Only that scoped `Embed` token reaches an authenticated full-portfolio viewer. A partial bank scope cannot receive it; filters never enforce security. There is no Publish to web route.

The report's unweighted median is blank when more than one metric is in context, so different ratios cannot be pooled. Quarter closing observations retain exact source/definition/value IDs. LCR is unavailable for seven institutions and stays missing. Native working corrections and arbitrary report selections are not assistant context; the component explicitly labels this snapshot boundary.
