# Retained architecture and controlled transitions

Native ES modules/HTML/CSS remain. Standard-library Python serves frontend/API; SQLite stores mutable aggregates and immutable versions plus append-only audit, outbox and command receipts. No framework, bundler, paid service or new production dependency is introduced. [Existing schema/control details](../architecture.md) remain authoritative for the retained domain implementation.

```mermaid
flowchart LR
  E[Authorized exact evidence / observations] --> M[Frozen run manifest]
  M --> T[Bounded preparation tools]
  T --> P[Validated immutable proposal]
  P --> H[Officer edits / rejects / uses in draft]
  H --> S[Exact immutable submission]
  S --> R[Independent review]
  R -->|return| H
  R -->|approve exact version| RAM[Approved RAM version pointer]
  RAM --> A[Separately authorized action]
  A --> I[Simulated or recorded issuance]
  I --> D[Item receipt and adequacy]
  D --> V[Evidence-backed verification]
  V --> C[Authorized action closure]
```

The existing RAM is a projection of the assessment's exact approved version, not a second editable copy. Approval checks the aggregate revision, submitted version and reviewer role in one transaction before moving the approved pointer. This controlled projection avoids a second unsynchronized RAM-write operation. A later/stale approval cannot silently overwrite the pointer. The prior version and evidence manifest remain immutable. Adopting assistant text changes a draft section only. A source correction creates impact-review work while preserving the prior decision and pointer. The local authority route is illustrative; product-specific BSP authority and RAR/RoE eligibility require validation.

Action terms/finding wording approval, issuance, receipt, adequacy, commitment verification, action closure, concern closure, handback and records acceptance have independent states. Closing a verified action leaves its concern open. AIM stage completion is an integration mapping requirement, not another name for these states.

## Systems of record

| Record | Demonstrated local source of truth | Intended institutional boundary |
|---|---|---|
| Source document/original | Immutable text evidence version with hash | Owning SReP/SharePoint/working-paper repository retains original |
| Analytical observation | Immutable observation, source/basis/unit/period and definition | Validated DSA/CRSU/Hub/FSSIP output |
| Draft / submission / approved RAM | Separate draft, exact AssessmentVersion and approved pointer | BSP-approved assessment/RAM workflow and methodology |
| Proposal / run / decision | Frozen manifest, immutable steps/proposal/edit/decision, run lifecycle | Approved AI service and supervisory audit policy |
| Action / response / verification | Separately authorized terms and immutable responses/decisions | Product authority and approved delivery channel |
| Official file / custody / retention | Local export/handback receipt only | eDTS official reference and FOSD-CRAD/FReMS custody |

No institutional source is replaced by the prototype. Institution/group mappings use stable synthetic identifiers; effective-dated master-data administration remains a dependency. There is no group rating calculation or averaging of SAFr ratings.

## Runtime and recovery decisions

The native command defaults to embedded generation workers and connected/unconfigured assistant mode. Explicit `--assistant-mode demo` runs deterministic assistance; it never contacts Azure. The container demo uses a separate queue owner and named SQLite volume; the API's `--workers external` avoids recovering a still-running worker on API restart. One worker owns a demo database. Provider calls execute outside write transactions, with permission/context rechecks before tool access, after inference, and before adoption.

Existing databases use additive records under schema v1; immutable snapshots are not rewritten. Assistant provenance is scoped by institution, period, assessment and run. Interrupted provider calls become explicit failures; automatic replay does not invent a completed model result. Completed proposals and human review pauses persist across restart. Uncertain external delivery is reconciled by its original hash/key. Browser dirty edit and uncertain-save recovery remain in the existing shell.

Production transition requires a supported application server, enterprise authentication and document ACLs, authorized methodology/routes, network/secrets, migration/backup policy, central monitoring, capacity and operational ownership. Containerizing a local standard-library server does not meet those gates.
