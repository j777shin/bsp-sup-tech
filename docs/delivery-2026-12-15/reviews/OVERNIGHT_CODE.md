# OVERNIGHT_01 independent code review

- Reviewer: native read-only code-review subagent; sole write is this report.
- Base: `93ca29b2359eca5333362439666a7302655246b2`.
- Reviewed candidate: `f42503b1828bd67c0e0edf49652ed7f69604c1f0`.
- Review date: 8 December 2026. Source was read through committed `git show`/`git diff`; verification used a disposable Git archive of this exact candidate, not the moving lead working tree.
- Scope: new capability inputs/runs and derived evidence; assistant/RAM freshness hooks; command policy/replay; immutable communication preparation/download; related UI binding and meaningful tests. OVERNIGHT_01 acceptance and existing authority/transaction/preservation instructions govern this review.

## Findings

### CODE_01 — P2 / major: generic source correction can block the advertised input recovery

Location: `app/backend/capabilities.py:84` (version allocation), with the subsequent run guard at line 98.

Reproduced with supported commands in a temporary database:

1. As `dsib-officer`, call `capability.saveInputs` for `CAPIN-INS-0001-2026Q3-idea`, current 6.8%, prior 6.1%. This creates CapabilityInput revision 1 and source version 1.
2. Correct the same source through `evidence.correct`, choosing version 2 and content showing 7.0%. This is an available evidence-library path.
3. Return to the capability form and save current 7.2%. The implementation derives its next source label from CapabilityInput revision, so it attempts to reuse version 2. The command fails with `IMMUTABLE_VERSION_CONFLICT`.
4. Running the old saved input also fails with `SOURCE_CORRECTED`, instructing the officer to save current inputs. That instructed recovery cannot complete for the fresh values above.

Expected: a saved new input produces a genuinely unused immutable successor version, preserves corrected history and lets the officer inspect/run the fresh 7.2% input. The old input/output must remain stale and unchanged. This affects OVERNIGHT_01 acceptance 4–5: changed inputs, source correction and explicit recovery.

Minimal repair: allocate a collision-free server-owned source version from actual EvidenceDocument/version history inside the existing transaction, rather than from the unrelated CapabilityInput revision. Preserve idempotency and existing immutable versions. Add the generic evidence.correct→capability.saveInputs→fresh run regression. The lead has acknowledged this finding; a replacement candidate still needs focused verification.

### CODE_02 — P3 / minor: queued derived-source correction is mislabeled as permission revocation

Location: `app/backend/ram_assistant.py:409` (claim-stage `DomainError` catch), with the corresponding terminal-stage authorization catch later in `process_next`.

Reproduced in a second disposable candidate snapshot: save/run IDeA inputs, queue `ramAssistant.request` using the output, correct its underlying capability input, then execute `ram_assistant.process_next`. The new `assert_current_inputs` guard throws `SOURCE_CORRECTED`, but the broad authorization catch persists `status=failed`, `errorCode=FORBIDDEN`, message “Source authorization changed before the request ran.” There is no source-conflict code/message. The actor still has the same role and institution scope.

Expected: report an explicit corrected-source conflict with inspect/re-run guidance. Actual scope/role revocation should continue to produce FORBIDDEN. No usable output or draft overwrite occurred in this reproduction; this is a diagnosis/recovery defect, not an access bypass. It affects OVERNIGHT_01 acceptance 5 and failure recovery.

Minimal repair: distinguish corrected-source/context errors from actual authorization failures at worker claim and terminal checks; retain the source-conflict identity and preserve drafts. Add a queued-input-correction test and, where practical, a provider-in-flight correction test.

## What was verified

- Service scope and role classification for `capability.*`/`communication.*` precedes receipt replay, with handler role checks as defense in depth.
- New capability writes share aggregate revision, command receipt, audit/outbox and immutable output creation in the existing immediate transaction. No new consequential AI authority was introduced.
- Derived evidence carries server-owned exact source identities/hashes; request/adoption and RAM application validate original input freshness. Input corrections are propagated into correction-impact records without rewriting prior approvals.
- Communications freeze the exact action revision/terms hash, finding basis, selected approved assessment context, coverage/responses and embedded issuer asset. Manual actions are explicitly labeled as originally binding their finding only. Download authorization uses the stored artifact institution, independent of a caller's query.
- HTML rendering escapes source/record content; the embedded issuer artwork is read from tracked application assets. Raw comms/email/PDF surfaces remain excluded from application HTTP routes.
- No confirmed role/scope, exact-version authority, duplicate-retry or atomicity bypass was found in this bounded pass.

## Checks actually run

All commands below ran inside a temporary `git archive` of the full candidate SHA, with only disposable test databases; all temporary source/test/reproduction storage was deleted afterward.

| Check | Result |
|---|---|
| `python3 -m unittest discover -s tests -p test_capabilities.py` | 8 passed in 7.561s |
| `python3 -m unittest discover -s tests -p test_capabilities_http.py` | 2 passed in 2.838s |
| `python3 -m unittest discover -s tests -p test_ram_application.py` | 10 passed in 10.842s |
| Generic correction recovery reproduction | Confirmed CODE_01; save IMMUTABLE_VERSION_CONFLICT, old run SOURCE_CORRECTED |
| Queued derived-source correction reproduction | Confirmed CODE_02; failed/FORBIDDEN despite unchanged authorization |

Not run by this reviewer: full Python suite, browser/UI/visual walkthrough, container build, actual model inference, hosted access or expert/domain acceptance. Existing fixture checks do not establish live model quality or BSP service connectivity. Source-portfolio semantics are assigned to the independent source reviewer.

This report applies only to the stated candidate. Material repairs require focused verification against the new fixed SHA; no replacement commit is implicitly approved by this report.

## Independent repair recheck — findings closed on the final candidate

Product repair reviewed and tested: `72b02f79c2d7f6ad984ac25a25fed43b26e85548` (includes document-history allocation repair 81322a0 and worker-conflict repair 72b02f7). Final candidate: **`ac2a050dabfed1351973b2e64da869a19e138dce`**. A committed diff confirms ac2 changes only the CODE_01 regression test; all `app/` bytes are identical to the independently reviewed 72b02f7 product snapshot. All checks below used isolated exact-commit archives and temporary databases, removed after completion. No product file was edited by this reviewer.

**CODE_01: fixed and independently verified.** The allocator now starts from the EvidenceDocument revision and skips labels already present in immutable document history, inside the command's existing transaction. I reran the original sequence before the first capability analysis. A generic correction labeled 2 is preserved and fresh input saves as version 3; a separately tested generic correction labeled 3 is preserved and the skip loop allocates version 4. Both fresh runs calculate 1.1pp; original/corrected evidence bytes remain unchanged. The strengthened ac2 regression passes on ac2 and fails against the original f42503b product with IMMUTABLE_VERSION_CONFLICT, demonstrating that it detects the reviewed defect rather than merely repeating a happy path.

**CODE_02: fixed and independently verified.** Worker claim and terminal handling retain SOURCE_CORRECTED as an explicit conflicted run with inspect/re-run guidance. The focused capability suite exercises correction both before work starts and during the provider call, with no proposal retained and no draft change. Existing scope/role revocation guards continue to pass and remain FORBIDDEN; actual revocation is not converted into a source conflict.

| Exact 72b02f7 verification | Result |
|---|---|
| `test_capabilities.py` | 11 passed in 10.015s |
| `test_evidence.py` | 11 passed in 0.007s |
| `test_ram_application.py` | 10 passed in 9.679s |
| `test_ram_assistant.py -k permission_revocation` | 1 passed in 0.829s |
| `test_review_regressions.py -k revoked` | 4 passed in 3.491s |
| Independent original CODE_01 sequence with generic labels 2 and 3 | Both recover correctly; evidence history unchanged |
| Strengthened CODE_01 test on exact ac2 | 1 passed in 0.937s |
| Same strengthened test over original f42503b product in disposable snapshot | Expected failure, 1 error in 0.916s, immutable-version conflict reproduced |

No remaining confirmed finding from this review is open on final ac2. This is a bounded native independent code review with executed regressions, not Copilot review or human/domain acceptance. Full-suite/browser/container/live-provider/hosted results remain the lead's or other assigned reviewers' evidence; they were not run by this reviewer.
