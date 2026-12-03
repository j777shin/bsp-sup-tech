# Azure live verification — 3 December 2026

## Outcome

**Blocked before inference: no existing chat deployment allocated to BSP or this synthetic lab workload was identified.** No minimal inference, live RAM proposal, live citation review, live acceptance or insufficient-evidence model call was attempted. Automated provider doubles are not live execution evidence.

The existing feature worktree was clean at `6f4e15ba1b56e4554d5d667bff74ef8602bae3b5` when this investigation began. Its remote branch matched. PR #1 had already been merged by someone else on 3 December at 09:11:26 UTC, into `4119fe8c07a849e6ed03cc00d11779b570c77a15`; its two checks passed. This task continues additively on `feat/evidence-ram-assistant`, without resetting/rebasing the existing increment, changing PR #1 or opening a PR. The original checkout and database remain untouched.

## Read-only discovery

Existing Azure CLI: `/Users/omakhlouk/miniconda3/bin/az`.

- Signed-in user: `omakhlouk@worldbankgroup.org`, AzureCloud, World Bank tenant `31a2fec0-266b-4c67-b56e-2796d8f59c36`.
- Refreshed subscription discovery returned seven enabled subscriptions: WBG Blockchain Lab; ITSOC Dev, QA and Prod PDMZ; ITSRM QA and Prod PDMZ; ITSDW Prod Ext.
- The default subscription is **WBG Blockchain Lab**, `c6ef6cf6-c963-4b2f-b8eb-c04f12776683`. Its visible resource-group and Cognitive Services account inventories were empty. Empty permission-filtered inventories do not prove resources do not exist.
- A direct management-plane GET of `reimagine-rg` in that subscription returned HTTP 403 **`AuthorizationFailed`** for `Microsoft.Resources/subscriptions/resourcegroups/read`: the identity lacks authorization at that scope **or the scope is invalid**. Neither existence nor BSP allocation was established. This task does not assume that group is the BSP environment.
- Cognitive Services account inventories were empty in the five other non-ITSOC-Prod subscriptions. The only visible AI account was the candidate below.
- Tracked repository documentation/configuration contains the public Azure setting template and adapter documentation, but no BSP resource endpoint, resource ID or allocated deployment. No Azure OpenAI settings were present in the process environment. No secrets were printed or extracted; no resource keys, role assignments, networking policies or resources were changed.

| Visible candidate | Metadata and conclusion |
|---|---|
| `itsks-api-platform-embedding-prod`, resource group `itsai-apiservices-prd-rg`, ITSOC Prod PDMZ, East US | OpenAI account tagged **WB Conversational AI Platform - API Services (Mai)**. Endpoint `https://itsks-api-platform-embedding-prod.openai.azure.com/`. Public network access **Disabled**, with an approved private-endpoint connection. There is no established BSP/lab allocation. |
| Existing deployment `text-embedding-3-small` | OpenAI model `text-embedding-3-small`, version `1`, Standard, provisioned successfully. Embeddings cannot satisfy the adapter's Chat Completions / structured RAM proposal contract. |
| Existing deployment `text-embedding-3-large` | OpenAI model `text-embedding-3-large`, version `1`, Standard, provisioned successfully. Same incompatibility. |

An existing Cognitive Services audience token was acquired in memory. Only its audience, tenant and expiry metadata were inspected: audience `https://cognitiveservices.azure.com`, expected World Bank tenant, unexpired at discovery. No interactive sign-in was needed. Token acquisition proves identity authentication, **not inference permission** for any deployment.

## Error categories

| Category | Established result |
|---|---|
| Missing local configuration | Endpoint, deployment and API version are missing. CLI authentication is available when its existing installation is on the launch process's PATH. |
| Missing/expired sign-in | Not the current blocker: account refresh and audience-token acquisition succeeded. |
| Resource/deployment not found | No allocated BSP/lab chat target was identified in visible metadata. `reimagine-rg` returned authorization failure, so it cannot honestly be classified as absent. |
| Management-plane permission | `AuthorizationFailed` for the direct lab resource-group lookup. Listing the unrelated production AI account/deployments succeeded. |
| Inference permission | **Not established.** No allocated compatible target was available for a permitted inference probe. Resource listing is not evidence of data-plane inference access. |
| Network restrictions | Public access is disabled on the unrelated candidate. Actual inference connectivity was not probed; its private endpoint does not establish access from this Mac. |
| API/model incompatibility | Both visible deployments are embedding models; the application requires chat text generation and strict JSON Schema output. |

The smallest request needed to resume is: **identify the existing resource ID (or intended project configuration path) and deployment name allocated to BSP or this synthetic lab workload.** No key/token is needed for discovery. With that target established, recheck deployment model/version, API support, identity data-plane permission and permitted network reachability before calling it. If its metadata remains inaccessible, report the specific scope/action rather than requesting a broad role or silently selecting another workload's resource.

## Actual adapter contract and local configuration

`app/backend/ai_provider.py` uses Azure OpenAI **Chat Completions**, not the Foundry generic `/models` inference route or Responses API. `ramAssistant.request` and its worker select that provider from process environment settings. `--demo` enables synthetic application records/identities; it does not substitute the legacy simulated drafting provider into this assistant.

| Setting / capability | Verified implementation requirement |
|---|---|
| Endpoint | Approved HTTPS Azure resource root (`*.openai.azure.com`, supported Azure AI/Cognitive Services hosts), without credentials/query/fragment. A full `/openai/v1` base is accepted only with API version `v1`. |
| Deployment | Actual Azure deployment **identifier**, sent in `model`; for dated APIs also encoded in the deployment URL. Model-family names alone do not establish a deployment. |
| API family/path | `v1`: `POST {resource}/openai/v1/chat/completions`; dated version: `POST {resource}/openai/deployments/{deployment}/chat/completions?api-version={version}`. A syntactically valid dated setting alone does not prove the service supports it. |
| Authentication | Prefer explicit `AZURE_OPENAI_AUTH_MODE=azure_cli`. The server runs `az account get-access-token --resource https://cognitiveservices.azure.com` and holds the bearer token in memory. Existing key or token modes remain supported but were not used or extracted here. |
| Model capability | Text Chat Completions with strict `response_format.json_schema`, the proposal schema, and `max_completion_tokens`. Embedding-only deployments are incompatible. Completion must finish normally, with no refusal/tools and valid exact-source citations. |
| Configuration loading | **Process environment only. No `.env` file is automatically read.** Writing the template to a file does not configure the server. |

Microsoft's [Chat Completions REST reference](https://learn.microsoft.com/en-us/rest/api/microsoft-foundry/azureopenai/chat) documents the v1 path, deployment-name `model`, Cognitive Services OAuth scope and usage fields. Its [structured output guide](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs) documents supported model versions and strict schema output; current examples also show the newer `https://ai.azure.com/.default` scope. The existing adapter's Cognitive Services audience matches the REST reference and the inspected token. Compatibility still needs an actual authorized target/call, rather than changing audiences by guesswork. The [Azure OpenAI RBAC guide](https://learn.microsoft.com/en-us/azure/foundry-classic/openai/how-to/role-based-access-control) distinguishes control-plane visibility from inference capabilities.

Once an approved compatible target is established, supply its verified values through the launch environment. These are **placeholders, not discovered settings**:

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
export PATH="/Users/omakhlouk/miniconda3/bin:$PATH"
export AZURE_OPENAI_AUTH_MODE=azure_cli
export AZURE_OPENAI_ENDPOINT='<approved Azure resource endpoint>'
export AZURE_OPENAI_DEPLOYMENT='<existing allocated chat deployment>'
export AZURE_OPENAI_API_VERSION='<verified supported API version, or v1>'
python3 app/serve.py 8780 --demo \
  --database .local/evidence-ai-dev.sqlite3 \
  --session-cookie-name bsp_evidence_ai_session
```

Do not place the placeholder values in a running process. Keep the Terminal running. Inspect `/api/workspace` configuration diagnostics to verify the server sees the intended authentication mode and has no missing settings. Configuration presence is not a successful inference result. Use the existing isolated development database and cookie; never use the original checkout's saved data for acceptance tests.

## Resume live verification

1. Inspect the approved deployment metadata and network restrictions. Execute one small synthetic request using the actual adapter and validate its structured response and literal citations. Record the outcome, deployment, API family/version, resolved model, elapsed time and available token usage; do not record tokens, credentials, headers or raw provider errors.
2. On port8780, select Sample Thrift Bank07 / Q32026, an editable RAM section and exact synthetic evidence versions. Request through the normal server/UI. Compare the saved draft before/after generation; it must remain unchanged.
3. Inspect every quote against its stored source and check that each proposed claim is supported. Save an examiner edit, explicitly accept, then reload and inspect the accepted wording, immutable decision, source manifest and audit history. Submitted/approved versions and other sections must remain unchanged.
4. Repeat with a deliberately sparse synthetic source and an unsupported requested conclusion. Inspect explicit evidence gaps and absence of fabricated claims. A schema-valid quote alone does not prove semantic support.

These steps remain **not attempted with a live provider** until the allocated compatible target is supplied. The prior automated suite's successful proposals remain explicitly labeled test-provider output.

## Integration fixes and verification completed locally

Two concrete gaps identified during this inspection were corrected:

- The adapter previously discarded the service's token accounting. `AssistantRun.execution` now retains measured `elapsedMs`, API family/version, bounded resolved model identifier and reported `prompt_tokens`, `completion_tokens` and `total_tokens` where supplied. Unknown fields, URLs, credential reflections and invalid/bool/negative/overflow counts are omitted. Missing counts are not fabricated. Accounting also survives output-validation failures, accepted-result retries and restart. Cancelled results retain the existing discard behavior.
- Comparing only provider ID and deployment name allowed a queued request to switch to a different Azure resource or API configuration using the same deployment name. A nonsecret `providerConfigurationId` now freezes the normalized endpoint/deployment/API/authentication-mode binding. A changed binding fails before inference; credential rotation and equivalent v1 endpoint forms preserve the same binding. Older queued real-provider requests without the fingerprint must be requested again. No schema migration or proposal-shape change is needed.

**175 Python tests passed in 80.572 seconds**, including all existing regressions, 20 mocked Azure-adapter tests and 21 assistant-domain tests. Provider/domain tests also passed together (41 tests). These are automated tests, not live inference. The browser workflow was rechecked against the normal development preview; no frontend changes were made in this follow-up.

The normal preview was started on port8780 with its original worktree-local synthetic database and distinct cookie. Its launch environment contains `AZURE_OPENAI_AUTH_MODE=azure_cli` and the existing Azure CLI on PATH, but no guessed endpoint/deployment/API version. The HTTP workspace response confirms the server sees CLI authentication, reports only those three missing settings, and has no CLI/configuration issues. `/app/` returns200.

An actual browser request selected `INS-0007`, `2026Q3`, assessment `ASM-INS-0007`, section `CELL-0007-RET-CR` and exact evidence version `EVDV-INS-0007-1`. Run **`RAMRUN-138808bf-146f-40d6-bc20-7d15e634d450`** persisted as `not_configured` and survived reload. The saved assessment draft was byte-for-byte equal as JSON before/after; no proposal or acceptance was created, and no browser error occurred. This is blocked-configuration execution evidence, **not** a real model call or live acceptance proof. No inference latency or token usage exists for this blocked run.

![Normal application: persisted blocked request, no live inference](screenshots/evidence-ram-assistant/azure-live-blocked-2026-12-03.png)

The isolated preview can be restarted in this same honest blocked state without any secret or placeholder target values:

```sh
cd /Users/omakhlouk/bsp-sup-tech-evidence-ai
export PATH="/Users/omakhlouk/miniconda3/bin:$PATH"
export AZURE_OPENAI_AUTH_MODE=azure_cli
python3 app/serve.py 8780 --demo \
  --database .local/evidence-ai-dev.sqlite3 \
  --session-cookie-name bsp_evidence_ai_session
```
