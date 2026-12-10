UNSENT — owner verification of existing approved inference access

Please confirm or restore the existing approved Chat Completions data-plane access for principal 4229a870-1fa5-4ea9-817e-e7d792e79976 (tenant 31a2fec0-266b-4c67-b56e-2796d8f59c36) on https://hanw-oai.openai.azure.com/, deployment gpt4-turbo, API2024-10-21, existing AzureCLI/Entra authentication.

The effective8851 application configuration matches this target and intended principal. No static key/token override is present. The Cognitive Services audience, tenant and token expiry are valid. A strict-TLS synthetic POST at2026-12-08T16:33:07.908Z returned401 PermissionDenied explicitly naming missing Microsoft.CognitiveServices/accounts/OpenAI/deployments/chat/completions/action. RequestID4bd1af30-a2a9-4b0f-97ce-e5a788c67baa.

Please confirm the target ARM resource ID/subscription and approved network route: hanw-oai was not visible in successful permission-filtered inventories of seven enabled same-tenant subscriptions. If this target changed, provide the existing approved compatible endpoint/deployment/API/auth scope. No new resource, capacity, API key, identity, subscription switch or broad role grant is requested. After confirmation we will run one fresh synthetic request through the application and inspect its exact sources and claims.

Separate diagnostic: Conda CLI management HTTPS rejects an enterprise certificate chain with MissingAuthorityKeyIdentifier; native standard-library strict-TLS ARM requests succeed and existing token acquisition works. Trust-chain repair is separate from the explicit data-action denial. Do not disable TLS.

This request has not been sent. No accounts, roles, credentials or resources were changed.
