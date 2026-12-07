# Azure connectivity investigation — 7 December 2026

**Final outcome:** Trusted authenticated management discovery succeeded using the existing CLI token in memory and native macOS curl with normal system certificate verification. No approved BSP text-generation target was identified: seven visible subscription inventories contain only an unrelated production embedding account; its two deployments are embeddings. The documented lab group returns `AuthorizationFailed`.

No live inference was attempted or reported successful. No resources, permissions, credentials or system trust were changed.

| Check | Actual result | Minimum next step |
|---|---|---|
| Exact failing command | `az cognitiveservices account list --query '[].{name:name,group:resourceGroup,kind:kind,endpoint:properties.endpoint}' -o json` | CLI TLS still needs repair; trusted native read-only discovery subsequently succeeded |
| Hostname | `management.azure.com`; independent Requests GET reproduces failure | IT inspect enterprise certificate chain for this hostname |
| CLI/runtime | `/Users/omakhlouk/miniconda3/bin/az`, Azure CLI 2.85.0; Conda Python 3.13.11, OpenSSL 3.6.5 | Supply compatible approved enterprise chain/bundle |
| Existing CA configuration | `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` point to `/Users/omakhlouk/certs/wbg-ca-bundle-full.pem`; 154 CAs including WBG root and issuing CAs | Existing bundle is insufficient for this runtime |
| Proxy/overrides | No proxy environment variables or TLS-disable override found in the launch environment | Explicit proxy configuration not established; network interception is not inferred solely from the CLI error |
| Trusted local retry | Separate ignored `.local/azure-trusted-ca.pem` combines Requests public roots with 17 existing World Bank CA certificates from the System keychain, selected by CA constraints and enterprise subject; process-scoped `REQUESTS_CA_BUNDLE` retry | Same `CERTIFICATE_VERIFY_FAILED: Missing Authority Key Identifier`; adding existing approved CAs did not resolve strict chain validation |
| Independent native TLS | macOS curl verified HTTPS to management endpoint and received HTTP 400 for `/` | This establishes native TLS reachability, not CLI authorization or inference |
| Identity | `az account show` returns cached Enabled account/subscription | Cached state alone is insufficient; later management token acquisition and native verified discovery succeeded |
| Approved endpoint/deployment | Native verified discovery across all seven enabled subscriptions found only `itsks-api-platform-embedding-prod`; current deployment metadata confirms `text-embedding-3-small` and `text-embedding-3-large` (version1, Succeeded). No BSP/lab allocation established | Identify an existing allocated text-generation resource/deployment and grant/confirm existing appropriate read/inference access through approved administration |
| Adapter interface | Azure Chat Completions strict JSON schema, explicit dated API version or `v1`; supports API key, Entra token or existing Azure CLI identity | Supply verified supported deployment/interface and existing inference role; no keys need be printed |
| Inference permission/network | Unverified: no approved compatible target established | Check data-plane role and route on the approved text target once identified; public access is Disabled on the unrelated embedding account, which was not probed for inference |

The CA bundle contains public certificates only and is ignored; it is not committed. TLS verification remained enabled. No certificate was trusted merely because a failing server supplied it. No permissive flags or system-wide trust changes were used.

## Unsent IT request

Please provide an approved certificate chain/CA bundle compatible with our existing Azure CLI 2.85.0 / Conda Python 3.13.11 / OpenSSL 3.6.5 runtime for verified HTTPS to `management.azure.com`. Both the existing WBG bundle and a separate bundle using installed System-keychain WBG CAs fail with `Missing Authority Key Identifier`. Native macOS curl reaches the hostname with certificate verification enabled. Please validate enterprise TLS interception/chain completeness and supply the approved correction; do not disable TLS verification.

Trusted native management discovery is now restored. Please identify any existing BSP/synthetic-lab allocated Azure text-generation endpoint and deployment supporting Chat Completions strict structured output, its approved API version, and the existing identity/network route permitted to infer. An embedding-only production resource is insufficient. No new paid resource or permission change is requested by this investigation.

## Trusted native discovery actually completed

The existing `az account get-access-token --resource https://management.azure.com/` succeeded. Its token remained in process memory and was passed to `/usr/bin/curl --config -` through stdin; no token appeared in command arguments, logs, screenshots or committed files. Native curl used ordinary system certificate verification without overrides. Read-only Cognitive Services inventory GETs succeeded across ITSOC QA/Prod/Dev, ITSDW Prod Ext, ITSRM QA/Prod and WBG Blockchain Lab. Six inventories were empty; permission-filtered emptiness does not prove resources do not exist. The only visible account is the unrelated production embedding account described above. Deployment GET succeeded and confirmed only the two embedding models. A direct read of documented lab `reimagine-rg` in WBG Blockchain Lab returned `AuthorizationFailed`; existence and allocation remain unestablished. No subscription default was changed.

**Minimum administrator action for live AI:** identify the existing approved BSP/synthetic-lab text-generation resource/deployment, supported structured-output API interface/version, and the current identity's permitted read/inference scope and network route. The lab-group read failure may require the correct resource scope or approved access; this investigation did not change permissions. Repair of CLI/Python strict certificate-chain validation remains a separate IT issue; it no longer prevents the native management inventory. No inference permission or model-network reachability can be established from successful management listing or token acquisition.
