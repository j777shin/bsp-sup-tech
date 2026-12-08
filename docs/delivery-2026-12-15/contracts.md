# Interfaces and ownership v1

Current INSTITUTIONS_01 extension (8 December; lead is sole product writer): `GET /api/workspace?...&hub=1` adds scoped `institutionHub` and `supervisoryTasks` without changing legacy read models. Master rows are independent of analytics, `authoritative=false`; current-period source/assessment results are separate from continuing obligations. Directory filters never expand server-resolved role scope.

Officer-only `task.saveNote` creates immutable SupervisoryTaskNote with exact source fingerprints. `replyReview.prepare` freezes exact action/finding/selected reply/latest-reply list/current source context; `replyReview.save` saves immutable editable wording; independent reviewer-only `replyReview.review` binds exact draftID/contentHash and a rationale. Existing transaction/audit/outbox/revision/idempotency policy applies, including authorization before replay. Context is rechecked at preparation, save and review. These commands never accept reply adequacy, verify remediation, issue an action, apply RAM or send communication. Existing manual actions have no intrinsic quarter; reply context requires their actual bound/matching saved assessment period, never an invented date. No schema migration or historical-record rewrite.

Lead owns new `institution_workspace.py`, `supervisory_tasks.py`, institution/task/reply views, shared router/service/policy, tests and current records. Specialists are read-only reviewers with fixed reports. Existing separate worktrees and earlier ownership/checkpoint history below remain preserved.

Python standard library HTTP + SQLite generic versioned resources; native ES modules/CSS. No framework/build change or new dependency. Existing commands: `POST /api/command`, `If-Match: aggregate revision`, `Idempotency-Key`, body `{command,resourceId,institutionId,payload}`. Server session owns identity and scope. `412 STALE_RESOURCE`, `409 INVALID_TRANSITION`, exact-version conflict and replay policies remain per CONTRIBUTING.

## CODEX_01 (lead-owned contract)

Add `assessment.applyRAM` for provisional demo **reviewer** only. Payload `{versionId,contentHash,reason}` identifies the current approved AssessmentVersion. Require exact current approval/review and intact current evidence manifest; no silent application of a draft, obsolete approval or corrected source. Approval does not call apply. If the version is already applied, a fresh key fails `409 INVALID_TRANSITION`; the original idempotency key replays the same result without duplicate receipts.

Assessment gains `appliedRAMVersionId` and `lastRAMApplicationId`; `approvedVersionId` continues to mean the approved assessment. Preserve older databases by treating their pre-increment approved pointer as the pre-existing RAM baseline until pinned on the first subsequent approval/application. Do not invent historical human application receipts or rewrite immutable records. Expose the effective RAM ID in workspace data with an explicit legacy-baseline label. New command returns the updated Assessment, with its receipt ID. Existing draft/start/review/assistant/action interfaces remain stable.

Immutable `RAMApplication` binds assessment/institution/period, old/new exact version IDs/hashes, approval/review identity, exact evidence manifest, changed section old/new values, actor/time/reason. It shares the existing atomic resource/audit/outbox/receipt transaction. Shared UI, case export and verification must distinguish approved assessment, applied RAM and pending application.

Material section-state changes (including not applicable, evidence missing and re-assessment) participate in the comparison and new receipt change list even when wording/ratings/evidence remain identical. `updated` and `carried_forward_reviewed` normalize to assessed only for comparison selection; receipts retain exact old/new states. Historical immutable versions and receipts are not rewritten.

Example success payload: `{versionId:"ASV-current-approved",contentHash:"<displayed exact hash>",reason:"Reviewed exact approved version and sources for RAM application."}` → updated Assessment referencing a new immutable RAMApplication. Example failure: same current aggregate revision with a prior approved version → `409 EXACT_VERSION_MISMATCH`, unchanged RAM/audit/receipts. Source correction → explicit conflict and manual review path; historical evidence remains readable.

Lead owns backend, shared schemas/policies, `app/js/workspace/assessment.js`, exports, navigation hooks, shared documentation and CODEX_01 tests. Claude must not edit these.

## CLAUDE_01 (existing stable interface)

Claude owns only `app/js/workspace/action-assistant.js`, `tests/ui/action-assistant.spec.js`, `docs/delivery-2026-12-15/handoffs/CLAUDE_01.md` and new `docs/screenshots/delivery-2026-12-15/claude-01-*` files. Reuse `evidenceChoice` and existing evidence binding without changing shared files. Existing `actionAssistant.request` payload remains `{assessmentId,period,sectionId,findingVersionId,evidenceVersionIds,observationIds,instructions?}`. 1–12 distinct immutable evidence IDs, scoped institution/period, selected current approved assessment/finding basis. Proposal/edit/accept/copy behavior is unchanged. No new endpoint, schema or fixture accepted into the runtime path.

## Isolation and actual commands

Lead folder `/Users/omakhlouk/bsp-sup-tech-evidence-ai`, branch `feat/solution2-delivery-20261215`, preview port 8790, `.local/solution2-lead.sqlite3`, cookie `bsp_solution2_lead`; browser-test ports 8791/8792. Claude folder `/Users/omakhlouk/bsp-sup-tech-claude-20261215`, branch `feat/solution2-claude-01`, preview port 8793, `.local/solution2-claude.sqlite3`, cookie `bsp_solution2_claude`; browser-test ports 8794/8795. Worktree-local test DB names are fixed by the existing harness: never run two suites in one checkout concurrently. No configuration or data copies; explicit demo mode needs no credentials.

`python3 app/serve.py 8790 --demo --assistant-mode demo --database .local/solution2-lead.sqlite3 --session-cookie-name bsp_solution2_lead`; URL `http://127.0.0.1:8790/app/`. Claude substitutes its port/database/cookie. Keep terminal open; restart after backend changes with the same command/database.

`npm ci --ignore-scripts`; `npm run check`; `python3 -m unittest discover -s tests -v`; `python3 scripts/evaluate_demo.py`; `BSP_UI_PORT=8791 BSP_ASSISTANT_UI_PORT=8792 npm run test:ui`. Claude uses8794/8795. Playwright uses installed Chrome here. No application build step. Use scoped whitespace check from CONTRIBUTING. Preserve existing ports8780/8784 and older checkouts.

## OVERNIGHT_01 — lead-owned extension

Reuse existing transaction, scope, revision, receipt and immutable-resource contracts. No migration, framework or dependency change. New officer-only prefixes are checked before receipt replay and again in handlers:

- `capability.saveInputs`, resource `CAPIN-<institution>-<period>-<idea|pulse|alert>`, payload `{capabilityId,period,asOf,currentPercent,priorPercent}` or the PULSE `{capabilityId,period,asOf,headline,excerpt}` form. Save a successor EvidenceVersion and mutable CapabilityInput. Allocate a collision-free label from the document's actual version history, including generic evidence corrections.
- `capability.run`, resource is current CapabilityInput, payload `{sourceVersionId}`. Exact input revision/version, supported institution type and bounded Decimal percentages are server checked. Immutable CapabilityRun and derived EvidenceVersion retain input identity/hash, institution/period/as-of/time/actor, method/version, validation and separate synthetic/illustrative/unavailable modes. DSIB example scope is only INS-0001; ALERT is rural/thrift; PULSE is not DSIB-only.
- `communication.prepare`, resource is saved Action, payload `{termsHash,assessmentVersionId}`. Freeze exact action revision/terms, approved finding, same-case approved assessment context, coverage/responses and embedded selected artwork in immutable CommunicationArtifact. Assistant-prepared actions use their bound approved assessment; manual actions explicitly label the selected approval as communication context rather than inventing an original assessment basis. Preparing a file never authorizes, issues, accepts evidence, verifies remediation or closes a concern.
- `GET /api/communications/<id>/download` returns standalone escaped HTML from the stored snapshot, after session/scope authorization using the artifact's stored institution. Workspace metadata omits the embedded artwork; raw comms/email/source PDF remain outside the static surface.

`evidence.assert_current_inputs` validates server-owned derived input manifests recursively. Request/adoption/RAM application reject stale derived sources; correction impacts include downstream evidence/runs/communications and existing work, excluding the corrected source itself. Queued/during-call corrections become explicit SOURCE_CORRECTED conflicts with manual recovery; genuine authorization revocation remains FORBIDDEN. Historical approvals/receipts/artifacts are never rewritten.

Verification checkout `/Users/omakhlouk/bsp-sup-tech-overnight-verify`: browser ports8811/8812, additional overnight test server8813 with unique worktree-local SQLite file/cookie and `.local/overnight-artifacts/`. The normal8790 lead database/cookie are unchanged. Review checkout and fixed exact SHAs are specified by `tasks/COPILOT_OVERNIGHT.md`; do not move it during review.
