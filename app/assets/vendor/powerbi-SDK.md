Microsoft `powerbi-client` **2.25.0**, pinned local build. MIT license and bundled dependency notices are retained alongside it. No package/lockfile change.

Downloaded from `https://cdn.jsdelivr.net/npm/powerbi-client@2.25.0/dist/powerbi.min.js`.

SHA256: `30c97c2a4c02b857e76711369344cb9a7efdb39ed1d66d819b7289dbc8f8c5fa` (244733 bytes).

License: `https://cdn.jsdelivr.net/npm/powerbi-client@2.25.0/LICENSE.txt` → `powerbi-client-2.25.0.LICENSE.txt`. One upstream trailing space is normalized; license wording is unchanged.

Bundled notices: `https://cdn.jsdelivr.net/npm/powerbi-client@2.25.0/dist/powerbi.js.LICENSE.min.txt` → `powerbi-client-2.25.0.NOTICES.txt`. The upstream bundle's comment refers to its upstream notice filename; the complete notice contents are preserved here.

Integration: load `/app/assets/vendor/powerbi-client-2.25.0.min.js` before the application's main module. It exposes `window.powerbi` and `window['powerbi-client'].models`. The host must allow Power BI frames in CSP. The client receives only a fifteen-minute, view-only Embed token scoped to the dedicated synthetic report/model via an authenticated no-store API response. The operator's Azure CLI bearer remains server-side. Never place tokens in HTML, URLs or local/session storage.
