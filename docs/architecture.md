# Local service and migration notes

## Baseline and decision

The inspected base (`b4708b7`) had static HTML/CSS/ES modules, a Python static file server, a synthetic JSON bundle, nginx Docker deployment and no transactional backend, migrations, tests or authentication. Existing memory-only writes did not survive reload. The upgrade keeps the frontend/runtime and uses Python’s standard-library HTTP service plus SQLite, avoiding an unnecessary framework or infrastructure rewrite.

Operational pages read `/api/workspace`; `/api/bootstrap` is a permission-filtered historical fixture for About pages. Direct raw-fixture and filesystem reads over HTTP are forbidden. About content describes the earlier design and source-system seams, not proof of live integrations. Existing operational route codes remain supported.

## Storage schema v1

`app/backend/core.py` creates schema v1 transactionally where appropriate using idempotent DDL and records its application in `migrations`. There was no prior database to migrate. Each local database seeds once from the committed fixture. Immutable assessment/evidence/finding/response versions and mutable aggregates share an indexed `resources(kind,id,institution_id,revision,immutable,data,...)` table. Relationships are validated by domain commands rather than pretending JSON references are SQL foreign keys. Immutable update/delete triggers are enforced at SQLite level.

Separate relational tables hold append-only `audit`, deduplicated `outbox`, actor/method/resource/key command receipts, hashed expiring session tokens and local settings. Database constraints enforce positive revisions, JSON validity, uniqueness, immutable records and append-only audit. `BEGIN IMMEDIATE`, SQLite locking and unique receipt keys serialize racing commands/imports/workers. Domain code never trusts a client actor or role.

There is no in-place migration of browser-memory edits. Existing synthetic JSON is retained as historical reference and used to seed the preserved RAM cells, institutional support and overlays. Fictional prior approvals are labeled scenario history. `INS-0007` keeps its ID and thrift classification/peers; its canonical generator, JSON Institution row and named CSV Institution row now say **Sample Thrift Bank 07**, distinct from INS-0008. Historical source text and approved snapshots are not rewritten.

Default database: ignored `.local/supervision.sqlite3`. HTTP startup refuses paths outside this checkout’s `.local` and symlink storage. `scripts/reset-local.py` accepts only a local `.sqlite3` filename; stop the server before deliberate reset. Preserve existing local work when verifying changes: use an isolated database. The UI refinement does not migrate, reseed or rewrite an existing database. Future seed changes must be explicit migrations, not silent reseeding of an existing user database.

## Assessment and authority

`Assessment` owns `approvedVersionId`, `currentDraftId`, `activeReviewId` and `lastSubmittedVersionId`. A mutable draft has its own revision. Submission creates an immutable `AssessmentVersion` and an open `Review`, freezes the draft and removes the editable pointer. While review is open, competing drafts are rejected. Return/withdrawal creates a successor from that exact submission; approval updates only the approved pointer. Every terminal review clears the active pointer. The previous approved assessment remains authoritative through failed/returned reviews.

Sections retain RAM activity/risk cells, support and overlays. State/rationale/ratings are explicit officer judgments; no invented SAFr averaging is applied. Per-section `evidenceCitations` include immutable version IDs and validated section/line ranges. Submission freezes the evidence hashes and locators. Corrections create successor evidence versions and attention notices; they cannot rewrite approved evidence.

Findings have independently versioned wording and exact approval. Actions bind authorized terms, the approved finding version/hash, requested items, commitment terms and original deadlines. Authorization and issuance are separate. Response content and adequacy records are immutable. Receipt/acceptance counts are item-based and distinct; verification requires an assessed, adequate response containing the specific completion claim and cited evidence. Closure requires all required commitments verified, all required information accepted and a reviewer decision. Reopening preserves closure history. Closing an action never closes its concern.

Handback is optional: an immutable package includes the assessment version/hash, precise open-action revisions/hashes and receiving ownership, separate from custody. The named receiving party must accept the unchanged manifest. Offsite actions never require examination handback.

Local demo identity and command policy are in `service.py`; role/transition checks remain in domain modules. Institutions scopes are re-resolved for every request and command replay. Local demo roles are intentionally simple and await BSP validation. Enterprise SSO and granular source-system security are unconfigured. Access to metadata/content/download/export/metrics/generation provenance uses the same institution boundary.

## Indicators, clock and management

Indicators separate definitions (including draft/future status), immutable observations, immutable rule versions, scoped publication indices and immutable evaluations. Decimal strings avoid binary floating point loss. A ratio `0.068` displays 6.8%; versus `0.061`, change is +0.7 pp. Null/missing/zero-denominator quality is explicit. Published source values take precedence. Scope policy: all < subsector/group/peer < institution; equal highest matches or incomparable ties produce `AMBIGUOUS_RULE`. This demonstration precedence needs BSP approval. Draft future NPL v2 is retained as inspectable configuration, never silently selected for current approved-source observations.

The fixed scenario instant is `2026-12-14T01:00:00Z`, Asia/Manila. Quarters and effective periods are half-open. Actual audit UTC is separate. Group context narrows institution selection; it does not average ratings or invent a consolidated assessment. Institution metrics and portfolio queues explicitly state their scope across originating quarters. The ordinary risk view selects the reporting period while its trend read model retains actual available observations from other periods; it never synthesizes missing points.

A shared `eligible`/`overdue_rows` predicate drives metric counts, drilldowns and the worker: issuance exists, state is awaiting-response/follow-up/escalated, commitment is required and unverified, and effective approved deadline precedes the business date. Evaluation creates deduplicated escalation-review work only. A reviewer separately authorizes escalation against the still-current deadline. An extension/receipt/verification serializes with the evaluator; stale escalation decisions fail and reevaluation clears no-longer-overdue work.

## UI refinement read models and recovery

`service.workspace()` validates institution, period, concern, assessment and review relationships, resolves an explicit or unique assessment, and reports ambiguity as selection metadata. Drafts, versions, reviews and generation provenance are restricted to that assessment; the browser never selects `Assessment[0]`. `readmodels.py` adds permitted institution summaries, available observation history, named owners, audit history and work/management queues inside the same workspace transaction. Counts and destination rows use the same authorized collections and predicates. Personal assignment requires a recorded owner/creator; otherwise eligible work appears in the team pool. Historical unassessed responses on closed actions remain in the action record and are excluded from actionable queues.

New approved-origin unchanged sections have a server-owned `carried_forward_pending` state. Bulk carry review accepts only the previewed section IDs and approved baseline, verifies unchanged content and adequate evidence, and preserves rationale. `not_assessed` and `evidence_missing` are never bulk promoted. Existing persisted drafts remain unchanged and can be reviewed section by section. Section saves attest only the explicitly selected sections; they do not refresh unrelated review metadata.

The modular frontend retains the shell and deliberately restores scroll, focus, open editors and source context after saves. Edit buffers are scoped by actor, institution, period, assessment, draft and resource; their original revisions drive concurrency checks. Save/discard/cancel is enforced before context or identity changes. A frozen earlier draft exposes unsaved wording for copying instead of inserting it into a successor. Field comparisons require deliberate reconciliation; uncertain saves reuse the original actor-scoped command/key. Evidence viewer recovery stores only the version/locator/scroll metadata, rechecks authorized versions and refetches content. See [screen map](ui-screen-map.md) for editing entry points and [verification](verification.md) for regression evidence.

## Generation and integrations

`generation.py` defines a provider boundary and the configured deterministic synthetic adapter. No live provider/API calls exist. A run captures an immutable authorized input manifest, draft revision, baseline, evidence/observations, template/provider metadata and source-untrusted policy. Queue/run/terminal changes persist with audit/outbox. The worker calls its provider outside transactions, rechecks current authorization and role, validates citations and numeric text/structured claims, then persists success/failure. Omitted numeric claims do not bypass a conservative text-number check. This is a bounded demo validator, not proof that arbitrary natural-language inference is correct.

Cancellation acknowledges queue work; restart marks interrupted running jobs failed rather than inventing success. Adoption is explicit, checks current draft concurrency and appends provenance while preserving human wording. Regeneration creates a new run. Manual work continues after failure. Provider calls never exercise supervisory authority. Real providers, AIM/eDTS/M365/DSA/CRSU connectors and outbound delivery require actual approved specifications/configuration; none are invented here.

## Deployment boundary

The production Docker/nginx/Compose/scripts were left unchanged and never run. They serve the older static prototype and cannot host this API. Feature-branch CI only checks code/tests. This draft implementation must not be deployed via the legacy instructions; a reviewed production backend hosting/security/migration change is separate work. No paid infrastructure or public copy was created.
