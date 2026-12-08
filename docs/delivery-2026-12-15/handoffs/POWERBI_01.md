# POWERBI_01 handoff — 8 December 2026

Briefv2; task `tasks/ANALYTICS_01.md`; base `70d8a30dbcec87dcb565cea81a0e95c980f3d901`. Branch `feat/solution2-powerbi-01`, folder `/Users/omakhlouk/bsp-sup-tech-powerbi-20261208`. Read branch HEAD and this committed handoff; no private conversation is required. This lane changes only its permitted backend/component/vendor/scripts/tests/handoff paths. Shared application routes, service policy, index, CSP and native analytics remain the lead's integration responsibility.

## Actual remote result

- Existing workspace: `ITSTI - Innovation Lab - WBG`, `9c640a15-1952-4921-a6d8-a307a175881d`. Fresh current identity effectiveMember was verified read-only. Existing dedicated capacity `542a3b53-cff2-4afa-989b-311b9757b645`, capacity licensing mode; SKU unknown. No capacity, identity, permission, key or paid infrastructure was provisioned.
- Created exactly one visible model **BSP Solution 2 Synthetic Analytics Model**, `e21f135e-6eb4-4067-b21b-d939679305c4`, and report **BSP Solution 2 Synthetic Analytics**, `2a594490-f323-45c5-8b6a-812c6dc7ca6f`. Only these owned objects were subsequently updated/refreshed. No unrelated report/model data was reused or modified.
- Actual report URL: https://app.powerbi.com/groups/9c640a15-1952-4921-a6d8-a307a175881d/reports/2a594490-f323-45c5-8b6a-812c6dc7ca6f . Exact GET-reports `embedUrl` is saved in `scripts/powerbi/published.json`; its `config` parameter is service routing metadata, not a credential.
- Real supported SDK rendering succeeds with **report-scoped Embed tokens**, generated for only the above report/dataset, view only (`allowEdit=false`), requested lifetime15 minutes. The operator's broader Azure CLI Aad bearer remains server-side; it is never returned by the product endpoint. No Publish to web or application-registration/permission change was used.
- Tenant applied its existing “Official Use Only” sensitivity label automatically. This does not change the synthetic/fictional source status; no label policy was altered.

## Source and deterministic calculations

Exact normalized source: `scripts/powerbi/source-snapshot.json`. Original fixture SHA256 `4e3542b6c56d3f874787adff89821f8eb2b5f26d2a4554f5da4a5cb375b35688`; normalized tables SHA256 `3e101fc7f2779d9c97b4be14e85678ac0372051f667a19ae5d9c21b288d124c6`. Model/source pin time and latest verification time are in `published.json` (`publishedAt` / `verifiedAt`). This immutable pin is independent of the scenario business clock and native working corrections.

Twenty institutions; twelve quarters2023Q4–2026Q3; NPL_RATIO/CAR/LCR/ROA.876 available facts:240 each for NPL/CAR/ROA,156 for LCR. Seven institutions have no LCR observations; none were invented. Each quarter uses the latest dated observation per exact source/definition/institution/metric series. Same-date conflicts or multiple source series fail authoring rather than being pooled. `value_percentage=100*source_value`; raw ratios, source value IDs, dates, definition IDs and source systems are retained. No denominator exists, so no asset-weighted/pooled ratio is claimed.

Facts link to Institutions/Periods/Metrics. The actual model computes unweighted medians and available observation counts. Median returns blank unless one metric is in context. Actual DAX readback confirms876 rows, blank mixed-metric median,2026Q3 NPL median4.05% with n20; saved query/result in `scripts/powerbi/verification-data.json`. No official risk rating, trained BSP model or external institutional source is claimed.

## Integration contract

`app/backend/powerbi.py` exports:

- `status(actor, *, native_adjustments=False)`: safe status/metadata/filter map. No token; partial institution scopes receive the explicit full-portfolio restriction and no report IDs/URL.
- `embed(actor, *, native_adjustments=False)`: requires authenticated server-resolved actor whose institutions include all twenty exact IDs. Revalidates pinned source hash and fresh report/model/URL binding, obtains server-only operator auth, calls GenerateToken V2, then returns `accessToken`, `tokenType="Embed"`, bounded `expiration`, `allowEdit=false`, exact report/dataset `scope`, and safe status metadata. HTTP route must use normal authentication and `Cache-Control: no-store`; never include this result in workspace payloads/logs/HTML. Private injectable suppliers exist only for focused tests.

`app/js/workspace/powerbi.js` exports `renderPowerBI(model)` and `bindPowerBI(root, {filters, nativeAdjustments=false, requestEmbed})`; bind returns cleanup. Default request is authenticated `GET /api/powerbi/embed` with cache disabled. Load/reload is explicit. It handles loading, errors, cleanup, expiration renewal and scoped-token type/binding checks. Only SDKTokenType.Embed is accepted. Load `/app/assets/vendor/powerbi-client-2.25.0.min.js` before main. Version/license/notices/hash are in `app/assets/vendor/powerbi-SDK.md`; no dependency/lockfile edits.

Exact native filter map: `period→Periods.period`, `institutionType→Institutions.institution_type`, `institutionId→Institutions.institution_id`, `indicatorCode→Metrics.code`. Empty institution/type means all. Any of the twelve model periods works; the browser test exercisesQ3 andQ2. A selected quarter narrows all three visuals, including the quarter plot; the complete twelve-quarter history remains in the model and native analytics. Native working corrections trigger an explicit stale-snapshot warning; they never silently rewrite this report. Native structured facts, rather than arbitrary report selections, are assistant context. The authenticated report-open link also carries the explicit native URL filters; filters remain presentation, not security.

## Verified checks

-16 focused Python tests pass: authentication/scope, no broad Aad forwarding, exact GenerateToken report/dataset/view-only payload, bounded expiration, no token in status, binding/source/URL mismatch rejection, honest source coverage and M/PBIR arithmetic/structure.
-`npm run check` passes. Scoped whitespace check passes.
-Actual strict-TLS Chrome rendering succeeds for NPL/CAR/LCR/ROA with all three report visuals free of data errors, and for combined2026Q2/universal_commercial_bank/INS-0001/ROA filters. SDK `getFilters()` acknowledges the exact table/column/value filters. Anonymous embed401; authenticated embed200 and no-store. Fresh scoped-token replacement through SDK is verified. Durable sanitized browser result and representative screenshots are under `scripts/powerbi/`.
-Actual Power BI metadata, model refresh and DAX query succeeded. No TLS disabling, token file, HAR/trace or credential-bearing log was used.

Earlier PBIR import attempts failed on missing version schema/theme version; neither created a visible extra report. The first successful render exposed a duplicate native query projection label in the detail table; unique labels fixed it, and the actual three-visual browser run was repeated. Fabric definition-update operations have no result body; the script handles that explicitly.

## Remaining integration / limits

The isolated verification harness runs only at `http://127.0.0.1:8853/`, cookie `bsp_powerbi_8853_session`, separate in-memory sessions and no shared DB. Lead preview8851 and test ports8855–57 were untouched. The harness must not be deployed. Lead must integrate normal session/no-store routes, SDK tag/CSP and the accepted hooks, then verify the report inside the actual native analytical flow. Full application/browser suites, production hosting, enterprise SSO and human/domain acceptance were not run by this lane. Current CLI login is a local approved development dependency; an approved hosted service identity remains separate deployment work. Native analytical corrections are intentionally unsynchronized and labeled.
