# Integration register and tested local contract

All institution/source data in this review is synthetic. A named BSP system is a reported current-state component in the supplied strategy, not evidence of accessible APIs. There are **no live BSP connectors**. Owners below are proposed validation functions from that strategy, not newly assigned people. Source references: [source register](../requirements/source-strategy-2026-12-06.md#12-source-register).

## System boundaries

| Boundary / proposed validator | Authoritative records and direction | Identifiers / versions | Auth, scope, acceptance and current status |
|---|---|---|---|
| DSA / CRSU outputs; Data Collection & Integration | Read validated analytical observations; preserve receipt/validation/correction distinctions | Institution ID, source record/revision, period, unit, source timestamp, definition ID | API/export/schema/access unverified. Local decimal observation import demonstrated; no invented XML endpoint |
| Analytics Hub / Power BI; Analytics owners | Read approved output or link to dashboard; dashboard link is not dataset access | Dataset/report identity, reporting period, basis, publication version | Workspace/dataset consent, row scope and refresh contract unavailable; unconfigured |
| FSSIP; on-premises platform owner | Separate on-premises analytical route | Source object ID, publication version, institution/group mapping | Network/auth/access route unverified; do not merge into Hub adapter |
| SReP / SharePoint; evidence owner | Read source documents/accepted submissions; source retains originals | Site/drive/item/version, immutable content hash, institution, period, locator | Actual resource grants/consent/scopes unavailable. Demo uses deliberate plain-text import |
| OneNote; working-paper owner | Read permitted working-paper sections; proposed mappings require human confirmation | Notebook/page/section ID, page revision, paragraph locator, assessment/section ID | Delegated access design and approved permissions require verification. No OneNote connection or writeback |
| AI services / FSS Creative Studio | Invoke approved bounded assessment preparation only; service inventory below | Service/deployment, prompt/tool/schema version, run ID, permitted data class | Existing Azure REST adapter is implemented. Approved endpoint/text-generation deployment/API/auth/network remain unavailable; live success unverified |
| AIM / ROAM / eDTS; workflow/product and records owners | Propose activity mapping; retain actual acknowledgment, stage and official reference from source | Task→activity→required stages, event ID, payload hash, external record ID, FRN/URL | Interface and auth unverified. Reported AIM general rollout date is 1 Jan 2027 in supplied source, not a deployed-prototype claim. No fabricated official FRN |
| FReMS / FOSD-CRAD | Export approved package for official custody; source acknowledges exact manifest | Package ID/hash, approved assessment version/hash, open-action revisions, custodian receipt | Local handback acceptance demonstrated; official custody, retention/disposal and access policy unconfigured |
| FI correspondence / approved channels | Authorized issue, receive, correct and assess response; delivery distinct from adequacy | Authorized action/terms hash, item IDs, receipt/correlation ID | Local issuance is simulated or manually recorded; no outbound mail, portal or institutional transmission |
| Enterprise identity / identity administrator | Resolve staff identity, institution/document assignment, expiry/delegation | Canonical subject and assignment IDs, effective dates, policy version | Local server demo sessions only. SSO/enterprise ACLs unconfigured |

For every real adapter the implementer must confirm system/version, business and technical owner, actual endpoint/export, read/write direction, source of truth, auth/grants, scope, freshness, event trigger, acknowledgment, bounded timeout, retry and reconciliation, support route, and a dated synthetic acceptance test. No row above implies approval of a proposed contract.

## Actual local HTTP contract (v1)

Transport: same-origin HTTP on host loopback, UTF-8 JSON, 1 MiB request limit, no redirects to external services. Errors: `{"error":{"code":"STALE_RESOURCE","message":"…"}}`. Responses use `Cache-Control: no-store`, a restrictive CSP, nosniff and HttpOnly/SameSite session cookies. Host and Origin are checked. Container-demo binding is internal; Compose publishes `127.0.0.1` only. This contract is for synthetic demonstration, not enterprise authentication.

| Method/path | Actual behavior and boundary |
|---|---|
| `GET /app/`, `/app/*.js`, CSS and allowed assets | Static public app assets only; backend/source fixtures/dot paths blocked |
| `GET /api/health` | Database probe, safe assistant configuration, worker mode and unconfigured connector status; no evidence, secret or actor data |
| `GET /api/session` | Create/continue persisted demo officer session; `POST` with exactly `{ "identity": "reviewer" }` changes demo identity |
| `GET /api/workspace?institution=INS-0007&period=2026Q3&assessment=ASM-INS-0007` | One authorized snapshot; selected assessment, versions/reviews, evidence, actions, audit, scoped portfolio counts and assistant runs/manifests/proposals/steps |
| `GET /api/bootstrap` | Permission-filtered historical synthetic reference |
| `GET /api/evidence/{versionId}/content` or `/download` | Authorized immutable UTF-8 text; no model/source HTML execution |
| `POST /api/command` | Atomic domain command with current aggregate `If-Match: "revision"` and `Idempotency-Key` of 8–200 characters |
| `GET /api/export` with workspace query | Scoped JSON snapshot, including selected assessment/history/lineage and permitted institution's related actions; not an official custody receipt |

Command body: `{ "command": "assessment.submit", "resourceId": "ASM-INS-0007", "institutionId": "INS-0007", "payload": {} }`. Actor/role/authority come from server policy, never request fields. Existing resources require their current revision; new IDs use revision `0`. Authorization precedes replay. A duplicate key with identical body returns its recorded result; changed body returns `409 IDEMPOTENCY_MISMATCH`. A changed current revision returns `412 STALE_RESOURCE`; missing precondition returns `428`; invalid current state returns `409 INVALID_TRANSITION`; denied institution/role returns `403 FORBIDDEN`. Current policy is rechecked even on retry.

Representative actual commands, all using that envelope:

| Command / resource | Required payload and effect |
|---|---|
| `evidence.preview`, `evidence.import` | Preview/commit structured UTF-8 evidence metadata/content; see [existing intake schema](../../README.md#evidence-and-indicator-imports) |
| `evidence.correct` / document | New immutable version from corrected text and reason; old citations unchanged |
| `ramAssistant.request` / new run ID | `assessmentId`, `period`, `sectionId`, deliberate `evidenceVersionIds`; optional `instructions`, `observationIds`; demo-only optional `demoScenario: "provider_failure"` |
| `ramAssistant.edit` / run | Exact `proposalVersionId`, `wording`; creates immutable successor proposal |
| `ramAssistant.accept` / run | Exact `proposalVersionId`, `proposalHash`; applies one section through existing draft save after context/version/access checks |
| `ramAssistant.reject` / run | Exact `proposalVersionId`, `reason`; preserves proposal history |
| `ramAssistant.cancel` / run | Empty payload; queued/running request becomes cancelled |
| `assessment.save` / assessment | Deliberate selected section content; ratings remain officer judgments |
| `assessment.submit` / assessment | Freeze exact draft/evidence snapshot for independent review |
| `assessment.review` / assessment | `decision` (`returned`/`approved`), exact `versionId`, `reason`; independent reviewer only |
| `action.propose` / new action | `concernId`, approved `findingVersionId`, `terms`, `deadline`, `requiredItems`, `commitments` |
| `action.authorize` / action | Exact `termsHash`, `reason`; reviewer authorization separate from issuance |
| `action.issue` / action | `mode` (`simulated`/`recorded`), `dispatchReference`, `reason`; no external transmission |
| `action.respond`, `action.assessResponse`, `action.verify`, `action.close` | Separate item receipt, item adequacy, evidence-backed commitment verification and authorized closure; payload examples executable in `scripts/evaluate_demo.py` |

The executable evaluation and existing HTTP/domain tests are the precise tested equivalent of an OpenAPI document. They exercise real command payloads rather than claiming imaginary BSP endpoints. All supported commands remain implemented in the existing domain modules.

## Failed-write reconciliation seam

`app/backend/integrations.py` is a **local Python contract harness**, not an enabled HTTP endpoint or BSP adapter. It prepares delivery only for an already issued, explicitly simulated action, freezes its revision/terms hash and a stable idempotency key, writes a deduplicated outbox receipt, then invokes an explicit `SimulatedConnector` outside the source transaction. It never changes an assessment, action authorization, issuance, closure or official records.

State: `pending → sending → acknowledged | retryable_failure | unknown`. At most three attempts. A known outage is retryable with the original payload/key. A lost acknowledgment or interrupted `sending` outcome requires reconciliation with the original key/hash; direct redelivery is denied. Destination lookup either returns the matching local simulated receipt or permits a later retry. The durable sink permits one immutable destination record. References begin `SIMULATED-ACK-`; `officialReference` is false. With no explicit simulator the seam returns `INTEGRATION_NOT_CONFIGURED`, never a fictional success. Permission and revision checks apply to preparation, dispatch and reconciliation.

For a real connector, unknown outcomes require a verified destination lookup or authorized human reconciliation; absence of a lookup contract is a blocking dependency, not permission to retry official writes. The local harness does not assert distributed exactly-once delivery. The [evaluation](../evaluation/pr2-synthetic-evaluation.json) demonstrates only its local duplicate/outage/ambiguous-ack behavior.
