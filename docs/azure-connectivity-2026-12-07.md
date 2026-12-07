# Azure connectivity investigation — 7 December 2026

No live inference was attempted or reported successful. No resources, permissions, credentials or system trust were changed.

| Check | Actual result | Minimum next step |
|---|---|---|
| Exact failing command | `az cognitiveservices account list --query '[].{name:name,group:resourceGroup,kind:kind,endpoint:properties.endpoint}' -o json` | Restore verified management-plane TLS first |
| Hostname | `management.azure.com`; independent Requests GET reproduces failure | IT inspect enterprise certificate chain for this hostname |
| CLI/runtime | `/Users/omakhlouk/miniconda3/bin/az`, Azure CLI 2.85.0; Conda Python 3.13.11, OpenSSL 3.6.5 | Supply compatible approved enterprise chain/bundle |
| Existing CA configuration | `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` point to `/Users/omakhlouk/certs/wbg-ca-bundle-full.pem`; 154 CAs including WBG root and issuing CAs | Existing bundle is insufficient for this runtime |
| Proxy/overrides | No proxy environment variables or TLS-disable override found in the launch environment | Explicit proxy configuration not established; network interception is not inferred solely from the CLI error |
| Trusted local retry | Separate ignored `.local/azure-trusted-ca.pem` combines Requests public roots with 17 existing World Bank CA certificates from the System keychain, selected by CA constraints and enterprise subject; process-scoped `REQUESTS_CA_BUNDLE` retry | Same `CERTIFICATE_VERIFY_FAILED: Missing Authority Key Identifier`; adding existing approved CAs did not resolve strict chain validation |
| Independent native TLS | macOS curl verified HTTPS to management endpoint and received HTTP 400 for `/` | This establishes native TLS reachability, not CLI authorization or inference |
| Identity | `az account show` returns cached Enabled account/subscription | Cached state is not successful authenticated discovery |
| Approved endpoint/deployment | Not established in this pass; previous discovery only identified unrelated embedding deployments | After TLS repair, read existing approved project resources; administrator identifies allocated text deployment if absent |
| Adapter interface | Azure Chat Completions strict JSON schema, explicit dated API version or `v1`; supports API key, Entra token or existing Azure CLI identity | Supply verified supported deployment/interface and existing inference role; no keys need be printed |
| Inference permission/network | Unverified: no approved compatible target established | Check data-plane role and route on that exact approved target after discovery |

The CA bundle contains public certificates only and is ignored; it is not committed. TLS verification remained enabled. No certificate was trusted merely because a failing server supplied it. No permissive flags or system-wide trust changes were used.

## Unsent IT request

Please provide an approved certificate chain/CA bundle compatible with our existing Azure CLI 2.85.0 / Conda Python 3.13.11 / OpenSSL 3.6.5 runtime for verified HTTPS to `management.azure.com`. Both the existing WBG bundle and a separate bundle using installed System-keychain WBG CAs fail with `Missing Authority Key Identifier`. Native macOS curl reaches the hostname with certificate verification enabled. Please validate enterprise TLS interception/chain completeness and supply the approved correction; do not disable TLS verification.

After trusted discovery is restored, please identify any existing BSP/synthetic-lab allocated Azure text-generation endpoint and deployment supporting Chat Completions strict structured output, its approved API version, and the existing identity/network route permitted to infer. An embedding-only production resource is insufficient. No new paid resource or permission change is requested by this investigation.
