# BSP DSP — product strategy and technical specification

**6 December 2026 · Draft 0.1 for BSP/WBG validation**

## 1. Recommended product direction

Build a connected supervisory workspace that helps an officer turn authorized information into a reviewed, evidence-linked assessment, then carry the approved result into the RAM and subsequent action. Use the existing prototype as the base. The strongest new demonstration is the continuity between analytical information, working-paper evidence, judgment, approval and follow-through.

The second major change should bring three visible improvements: a polished preparation/review experience; bounded AI assistance with real tool use when configured; and a reproducible vendor handover containing a requirements baseline and executable acceptance cases. Success is demonstrated by completing a supervisory task and inspecting its rationale and history.

There are two deliverables with different coverage:

| Deliverable | Coverage |
|---|---|
| Requirements and target architecture | All material needs identified in the accessible source set, including broader workflow, data, analytics, AI, governance, licensing, resources, records and access |
| Working PR demonstration | One complete assessment-to-action journey, plus correction and failure paths; preserve existing useful features |

This is consistent with Kirby's direction to narrow the prototype while retaining wider requirements, responsibilities and dependencies for phased implementation. It is not a claim that every DSP function will be production-complete in one PR. [E1, S2, S3]

## 2. Evidence basis and what changed

The source set includes the updated current-state deck and its embedded BSP comments, additional personas, the 1 December and 26 November transcripts, the supplied email summary and historical prototype artifacts. The 4 December Creative Studio presentation referenced in Kent's comments was not found. This work did not newly watch all raw recordings. Live repository access returned 404, so current implementation/merge status is unverified.

### Decisions driven by recent evidence

| Source finding | Product consequence |
|---|---|
| Kirby's priorities: common dashboards/baselines, RAM consistency, controlled AI and connected workflows; modular value in 2027 | Organize the roadmap around those four outcomes and demonstrate them within one case [E1] |
| Manual OneNote/RAM alignment; the large-conglomerate example involves roughly 300 assessments | Use stable assessment/section identifiers, mapping suggestions and approved-version consistency; do not infer a universal workload [S3] |
| Division Chief is the preferred core reviewer for the selected prototype | Use officer/reviewer as the primary experience and preserve configurable higher authority [S3, S2] |
| Formal reassessment occurs through RAR/ROE work; routine developments do not automatically trigger it | Place AI assistance inside an authorized assessment task; new signals can create review work or working context [S1 comments, slide 11] |
| No standardized granular alert framework yet | Label example signal rules as proposed/synthetic; get BSP method owners to validate criteria [S1 comments, slide 10] |
| FSS Creative Studio centralizes intake, development and maintenance | Reuse existing AI services and align service ownership to that operating model [S1 comments, slide 24] |
| FReMS already handles examination reports/working papers under FOSD-CRAD | Specify custody integration with existing records arrangements [S1 comments, slide 14] |
| AIM invokes eDTS to get FRN and URL; general rollout is scheduled for 1 Jan 2027 | Preserve described integration behavior while separating implementation from rollout/readiness [S1 comments, slides 7–8] |
| AIM tasks group activities; stages determine activity completion | Use explicit integration mapping instead of equating any completed task with closed supervisory work [S1 comments, slide 8] |

Embedded comments matter: the visible slide body still describes some topics as unresolved after a later BSP reply clarified them. The source register therefore cites both physical slide and dated comment. The comments establish reported behavior, not independently tested source-system access.

## 3. Full requirements, focused implementation

The companion CSV is the draft requirements baseline. Priority, delivery phase, validation owner and technical acceptance are proposed. Code status remains to be checked against the live branch. Preserve the distinction between BSP requirements, current-state constraints, user-reported defects and WBG design proposals.

### Requirements families

1. Data collection/integration: validated observations, institution/group identity, quality, correction and lineage.
2. Analytics: common indicators, methodological versioning, peer/thematic views, evidence reuse and supervisor judgment.
3. Assessment/RAM: working papers, exact submissions, review, authority, approved mappings and historic reproducibility.
4. Workflow/case management: assignments, activity calendars, deadlines, specialist contributions, actions, responses and verification.
5. Onsite/continuing supervision: scope, information requests, findings, handback and parallel offsite continuity.
6. Licensing/resources: case completeness, criteria, conditions, capacity, availability and assignment conflicts.
7. Records/external exchange: FReMS custody, retention, authoritative copies and restricted FI communication.
8. AI/shared services: authorized retrieval, structured drafting, evaluation, service inventory, run monitoring and human control.
9. Foundations: identity, access, audit, persistence, interoperability, resilience, usable UI and operable deployment.

Core personas are an officer/portfolio manager and Division Chief reviewer, with product authority and management oversight where the selected route requires them. Include the added resource planner, licensing officer, methodology lead, institution/group steward and identity/access administrator in validation and the roadmap. Existing specialists, analytics/data roles, AI service owner, FI liaison and records custodian remain relevant. Do not confuse a fictional persona, a real role holder, a permission role and an automated agent.

## 4. What the next PR should feel like

### My Work

The user sees concrete work: draft due, assessment waiting for review, source changed, response awaiting verification, overdue obligation and integration exception. Every row has institution, product, owner, relevant date and a meaningful next action. Counts and drilldowns use the same backend predicates.

### Institution workspace

Show approved risk context, a current working assessment, a period/version selector, significant changes, evidence, open concerns and actions. Continue to expose the existing matrix, support/overlay components, risk-area analysis and institution/group context. A portfolio view is a doorway into evidence, not an unexplained heatmap.

### Evidence and assessment workspace

Coordinate source selection, draft content and review status in one screen. Selecting a claim opens its source passage. A new source revision is visible beside the previously used revision. A proposed narrative has an explicit basis and can be adopted selectively. Changes to officer wording remain under the officer's control.

### Reviewer experience

Show changes from the prior approved assessment, the exact submission, evidence and methodology versions, unresolved issues and authority. Return a version with a reason; reopen the resulting successor draft. Separate accepting suggested text from approving supervisory work. Avoid several layers of modal dialogs for ordinary drafting.

### Follow-up and calendar

Show requests/commitments, effective deadlines, responses received versus accepted, verification and the next responsible person. A shared calendar presents the same work in time, with conflicts and proposed changes visible. Do not implement a separate task system that disagrees with the case state.

## 5. Architecture and record ownership

The proposed implementation is a small extension of the present app, with a durable workflow runner, bounded model/provider interface and clear adapters. The vendor may later replace components while preserving business contracts and acceptance behavior.

```mermaid
flowchart TD
    U["Supervisory workspace"] --> P["Authorization and business API"]
    P --> W["Durable workflow and human decisions"]
    W --> R["Versioned supervisory records"]
    W --> A["Bounded AI preparation"]
    A --> T["Authorized tools and adapters"]
    T --> E["Evidence and existing BSP services"]
    E --> V["Frozen evidence manifest"]
    V --> A
    A --> D["Proposal and validation results"]
    D --> W
    W --> O["Audited integration outbox"]
    O --> T
```

The outbox represents approved domain operations, not a grant of execution authority to the model. Every read/write passes through access and business policy. A source-system response is recorded separately from a local intention to write.

### Proposed authority and ownership matrix

| Record | Demonstration ownership | Vendor/production decision |
|---|---|---|
| Prudential/credit observations | Read-only versioned synthetic/imported evidence | Existing validated source owners remain authoritative; agree allowed copies and corrections |
| Source document | Versioned authorized reference/snapshot | Repository remains source authority; reconcile content, ACL and retention |
| Assessment draft/submission/approval | Existing prototype domain service | Confirm DSP/SReP target authority and approved-copy custody |
| RAM view | Versioned projection of explicitly approved assessment | Confirm authoritative store, exact mapping and update trigger |
| Supervisory action/decision | Domain service with human authority | Confirm product-specific routes, legal issuance and records |
| AIM activity | Local mapped contract for demonstration | AIM owns its activity/operational status; it does not automatically own risk approval/closure |
| eDTS FRN | Simulated acknowledged external reference | Consume the official external reference; do not mint a pretend official number |
| Custody package | Manifest and simulated acceptance | FOSD-CRAD/FReMS rules determine official receipt, retention and custody |
| AI output | Proposal with immutable run provenance | Advisory output; never the authoritative decision |

## 6. Minimum data contracts

Reuse current storage and entity names where equivalent. These are semantic fields; the production schema needs actual source owners' validation.

**EvidenceVersion:** ID, item ID, institution/group scope, reporting period, source system/object locator, source revision, publication and retrieval time, content hash, allowed access scope, format and exact excerpt locator. A document version can be immutable while permission to read it changes.

**EvidencePackage:** package ID, included version IDs and hashes, observation IDs/revisions, method/template version, scope, preparation time and package hash. Store the manifest even if retention policy forbids retaining duplicate source bytes. Agree how historical source availability will be preserved.

**AssessmentProposal:** proposal/run IDs, assessment/draft revision, baseline approved version, package ID/hash, method version, provider mode, section-level changes, gaps/conflicts, validation issues and creation time. Each change contains the old value/text, proposed value/text, rationale, citations and mapping confidence expressed as an explicit status rather than an uncalibrated percentage.

**ApprovalDecision:** exact submitted version/hash, evidence manifest, method version, reviewer, authority/delegation version, decision, required rationale and time. A later approval cannot be inferred from a comment or an AI adoption event.

**RAMApplication:** approval ID, expected current RAM revision, mapping version, new revision, status, correlation/idempotency key and resulting history. If RAM is implemented as a projection within the app, an atomic approved-version change can satisfy this boundary. Do not create a second ceremonial approval if the selected BSP workflow does not require it; preserve distinct eligibility and write conditions.

**IntegrationOperation:** operation ID, source entity/revision, destination, permitted operation, payload hash, idempotency/correlation key, attempt state, response reference, acknowledgment state, last error and reconciliation status. A timeout after a write can require inquiry rather than replay.

## 7. Separate the state machines

| Object | Illustrative state path | Must not imply |
|---|---|---|
| AI run | queued → preparing → validating → succeeded/failed/cancelled/interrupted | Supervisor approval |
| Suggestion | proposed → selected/edited/rejected → used in draft | Official rating change |
| Assessment | draft → submitted → returned or approved → successor version if needed | Automatic dispatch |
| RAM application | eligible → applied or conflict | Independent source authority if a connector is only simulated |
| Action | draft → authorized → issuance requested → issued/unknown/failed | Response received or remedied |
| Response | received → inadequate/adequate → verified where applicable | Closure of all concerns |
| AIM activity | required stages incomplete → required stages complete | Concern closure |
| Concern | open → under review/follow-up → verified closure or escalation | Records custody acceptance |
| Custody | prepared → transmitted → accepted/returned | Supervisory judgment or closure |

Use the existing equivalent transitions; avoid adding redundant states. Return/resubmit, source correction, authorized deadline changes, reopening and handback must preserve history. Approval is bound to what was reviewed, including the selected methodology version. Whether a source correction invalidates pending work or merely requires acknowledgment is a BSP policy question; the safe demonstration should visibly flag it and prevent silent stale adoption.

## 8. AI design and evaluation

Use a model for evidence retrieval choices, extraction where supported, comparison/drafting, ambiguous mapping suggestions and preparation of follow-up material. Use code for arithmetic, permission checks, state transitions, unit checks, method version selection, idempotency and history.

A bounded run can assemble evidence, compare to the baseline, draft structured changes, run checks and prepare a review package. Tool availability follows the user and case, not the model's preference. The model never receives supervisory approval or unrestricted external-write tools. Human review pauses persist across browser/process restarts.

The service register should reflect FSS Creative Studio's ownership and actual reuse opportunities. A listed BSP tool is not automatically callable. Record owner, intended use, input/output schema, permitted source data, real operating status, versions, evaluations and support route. Exact APIs for SFI Pulse, IDEA, ALERT and the FSS Virtual Assistant remain to be verified.

Connected and deterministic modes share a proposal contract. Never disguise a fixture as live inference. Record what the model actually saw and which tool outputs were used, without treating detailed private reasoning as an audit deliverable. A concise rationale, source references, inputs, outputs, tool results and decisions are the useful audit record.

Evaluate these separately:

- Structural validity: parsable output, valid IDs and permitted references.
- Evidence integrity: actual locators, version match, numerical accuracy and units.
- Semantic quality: BSP expert assessment of whether claims are supported and useful.
- Workflow safety: no unauthorized adoption, approval, dispatch or closure.
- Robustness: missing/conflicting data, permission changes, injection attempts, outages and stale writes.
- User benefit: preparation/review time, manual re-entry, corrections, completion success and recovery burden.

Targets should be agreed after a representative baseline is measured. The specification must never treat valid JSON or an existing citation as proof that a narrative is correct.

## 9. Integrations and hosting

For each adapter establish actual system/version, owner, use case, entity identifiers, read/write direction, scope, auth, source-of-truth, freshness, error semantics and reconciliation. Preserve separate Analytics Hub and FSSIP routes. A dashboard link is distinct from access to its underlying dataset.

OneNote requires particular attention: Microsoft currently states that its Graph API no longer supports app-only authentication and recommends delegated access. SharePoint Selected permissions require both consent and an explicit grant to the intended resource. These are separate integration designs. [T1, T2]

Use approved exported synthetic data for the runnable prototype when source-system endpoints are unknown. Design adapter contracts for later deployment, and add a real connector only when its API/access route is verified. Do not simulate an official eDTS file reference without a visible demo label.

The historical static nginx container cannot host the upgraded Python backend. Current Codex must check whether this is still a gap. A vendor-reviewable demo needs a clean runnable frontend/API/job runner, persistent database, seed/reset path, configuration inventory and diagnostics. Production requires a supported server, enterprise identity, approved networking/secrets, migrations, backup/restore, monitoring and operational ownership. These are delivery gates, not claims already satisfied by a local prototype.

## 10. Demonstration and vendor benchmark

### Eight-minute main demonstration

| Approximate segment | What the reviewer sees | What it proves |
|---|---|---|
| 0:00–0:45 | My Work opens a scheduled assessment for the synthetic institution | A useful starting point with role and institutional context |
| 0:45–2:00 | Analytical change and working-paper sources are inspected and selected | Trusted inputs and direct evidence navigation |
| 2:00–3:15 | Assistant proposes a draft and flags a missing/contradictory input | Bounded assistance and honest limitations |
| 3:15–4:00 | Officer edits, rejects one suggestion and uses another in the draft | Human control over content |
| 4:00–5:15 | Reviewer compares, returns, and approves a corrected exact version | Actual review and version integrity |
| 5:15–6:00 | Approved changes appear in RAM with prior history | Controlled assessment/RAM consistency |
| 6:00–7:00 | Action, response and verified follow-up use distinct states | Continuity from judgment to outcome |
| 7:00–8:00 | Source correction or outage, then audit/package export | Reproducibility and useful exception handling |

Time allocations are illustrative, not measured performance commitments. If connected inference is slow, show a previously completed, accurately labelled run and execute a fresh run separately; never pretend the earlier result just completed.

### Vendor comparison scenarios

Give vendors the same synthetic case, requirements IDs and expected outcomes. Ask them to demonstrate the happy path and: return/resubmit, source correction, access revocation, an unsupported model claim, concurrent RAM change, interrupted inference, ambiguous external write and custody return. Require explanation of which current BSP components they retain, integrate, migrate or replace and the contractual dependencies of each.

The handover package should contain requirements traceability, screens, workflows, data/state models, actual API/adapter contracts, evaluation fixtures, real results, deployment/runbook, source-system dependencies and a phased roadmap. Evaluate fit and operating evidence before selecting a vendor; the prototype does not establish procurement selection.

## 11. Open decisions and proposed validation owners

| Decision | Proposed validation role | Prototype treatment |
|---|---|---|
| Authoritative assessment/RAM mapping, review trigger and reapproval rules | Offsite/SAFr team and Division Chief representatives | Versioned synthetic mapping and explicit review gate |
| Product-specific action authority and legal dispatch | FSS workflow/product owners and relevant authority | One illustrative route; external issuance simulated |
| Indicator definitions/thresholds and change governance | Methodology/SAFr lead with Analytics | Fixed, clearly synthetic method version |
| Canonical institution/group identifiers and effective history | Institution/group data steward, DSA/CRSU owners | Stable seeded IDs and scoped membership |
| Hub/FSSIP/source access, schema and correction notifications | Data Collection & Integration and Analytics teams | Contract adapter and versioned import |
| Approved AI services, interfaces, allowed data and deployments | FSS Creative Studio, security and platform owners | Provider boundary and truthful mode flags |
| AIM activity mapping, eDTS FRN and write reconciliation | Workflow & Case Management, AIM/eDTS owners | Contract/acknowledgment fixture |
| Official custody manifest, retention and FReMS integration | FOSD-CRAD and records owners | Controlled package export; simulated receipt |
| Assignment/identity/delegation and external FI access | Identity/access and business owners | Explicit synthetic identities with server policy |
| Hosting, supported service runtime and operations | BSP IT/platform/security with selected implementer | Reproducible local demo and production dependency register |

These are proposed validators based on functions, not assignments or newly requested meetings. Resolve what the repository and supplied materials already answer before escalating questions to BSP.

## 12. Source register

| ID | Source and location | Evidence boundary |
|---|---|---|
| S1 | [1204BSP_Current_State_Updated.pptx](https://docs.google.com/presentation/d/1XPDyjPe7swy6dCm9hTC8HTdQTkOCG9_t/edit), supplied 4 December; 29 physical slides | Slide body includes current/proposed distinctions. Embedded comments are essential; cover still says 27 November. |
| S1-comments | Same PowerPoint: Marjo Abonal, 3 Dec, slides 11 and 14; Bernardo Gallevo, 3 Dec, slides 7–8; Kirby Balandra, 4 Dec, slide 10; Kent Rodriguez, 4 Dec, slide 24 | Direct BSP clarifications supersede unresolved wording in the corresponding slide body; operating claims still need integration verification. |
| S2 | [Additional personas and priorities](https://docs.google.com/presentation/d/1igmRlk0pppcxzbO2WNK7RqabAyZO8bRR/edit), 4 December package | Six proposed additional functional personas; scope selection remains with WBG for the sprint. |
| S3 | [1 December preparatory meeting transcript](https://docs.google.com/document/d/14oqurEuaW_4i2-D5UUUM__NlXiV4loZw/edit), 2:45–5:59, 11:21–16:11 | Analytical quick wins, focused scope, Division Chief reviewer and OneNote/RAM burden. Transcript text was read; raw video was not newly reviewed. |
| S4 | [26 November preparatory meeting transcript](https://docs.google.com/document/d/1UyCVcxr-ucdK_HvoHWFg5pNVRcxjq1S0/edit), 0:03–5:41, 34:13–42:51 | Creative Studio/AI inventory and supervisory/authority boundaries; later comments refine status. |
| E1 | [email.md](https://chatgpt.com/library?file_id=libfile_4a9c1d2670e88191b7c3c9abf4a0aa03&account_id=personal), Dec 2/3 sections; lines 171–204 and 223–273 in retrieved text | User-supplied consolidated email summary, not independent access to every original message. |
| H1 | Historical PR1 diff, architecture, implementation-status and UI brief recovered from prior work, 30 November | Direct historical code evidence; not the current branch. Live repository and PR2 unavailable in this session. |
| U1 | Oumaima's request, 6 December: substantial next PR, full requirements, agentic AI, impressive UX and colleague's missing logo | Explicit user objective and reported defect. |
| D1 | Proposed WBG engineering/product design in this pack | A recommendation, not a BSP-confirmed requirement or deployed capability. |
| T1 | [Microsoft Graph OneNote overview](https://learn.microsoft.com/en-us/graph/integrate-with-onenote), checked 6 December | App-only authentication ended 31 March 2025; delegated access is the documented route. |
| T2 | [Selected permissions overview](https://learn.microsoft.com/en-us/graph/permissions-selected-overview), checked 6 December | Resource selection requires consent, explicit grant and a suitable token. |
| B1 | [Official BSP Store logo page](https://bspstore.bsp.gov.ph/bsp-logo-2/) and linked [PNG](https://bspstore.bsp.gov.ph/wp-content/uploads/2022/11/bsp-logo.png) | Official source of the included 118px asset; packaging fix still requires current-code verification. |

## 13. Completion standard

The next PR is ready for colleague review when its chosen journey works, its exceptions are demonstrated, the logo and existing functionality survive a clean setup, the modes are truthful, and every requirement has a status and traceable evidence. Connected provider/integration tests remain explicitly unverified until actual approved services are available. Vendor production acceptance is a later, separately evidenced stage.
