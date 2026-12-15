# Prototype app

The P05 shape: one Python process (standard library only), a SQLite supervisory record, and a browser screen. Everything runs on 127.0.0.1 against synthetic data.

```bash
python3 app/serve.py
```

Then open http://127.0.0.1:8800/. Each start rebuilds the record from `data/synthetic` into `var/record.sqlite` (gitignored). Add `--keep` to reuse the existing record and its audit log. To present it, follow [the demo script](../docs/demo-script.md).

**Resetting without a restart.** Demo settings has a **Reset the demo** list: back to the start, or to a checkpoint at stage 04 (RAM approved), 05 (action issued) or 06 (obligations verified). A checkpoint rebuilds the record, then replays the earlier steps through the same commands, as the same people (`backend/demo.py`). The case record keeps them as ordinary entries, followed by one "Demo" entry saying they were replayed, not done live. Each reset asks for a second click to confirm, and switches to the person the checkpoint opens as.

## What is here

| Part | File | Notes |
|---|---|---|
| Record | `backend/core.py` | Adapted from the main prototype. Versioned resources; immutable returns, RAM versions, documents and agent runs; an append-only audit log; idempotent commands. SQLite triggers enforce the immutability |
| Loader | `backend/loader.py` | Loads the FRP and casework fixtures. The casework event log becomes the start of the audit log |
| Service | `backend/service.py` | Read models and commands. Indicators are computed from FRP account values in the record (`tools/frp_core`), never loaded as ratios |
| HTTP | `backend/http.py` | JSON API and static files. Binds 127.0.0.1 only, checks Host and Origin, sends a strict CSP, and never logs request bodies |
| Agents | `agents/comment_resolution.py`, `agents/proof_matcher.py` | The comment-resolution agent (stage 03) and the proof matcher (stage 05); see `agents/README.md` |
| Actions | `backend/actions.py` | Stage 04: the action drafted from the approved findings, its exact-version authorisation, and issue with system due dates |
| Verification | `backend/verification.py` | Stage 05: simulated proofs released by the demo clock, the proof check, the verifier's decisions, and extension decisions |
| Closure | `backend/closure.py` | Stage 06: the closure recommendation and its approval, the continuing record, and the records package with custody |
| Demo | `backend/demo.py` | Reset in place, and the checkpoints replayed through the service. The tests reuse its steps |
| Drafts | `backend/drafts.py` | Edits to a RAM draft, each checked against the editable paths and written to the draft's audit trail, then a full recompute with `tools/ram` |
| Screen | `web/` | Plain HTML, CSS and JS, with no build step and no network calls beyond this server. It uses the main prototype's look: `web/bsp/` and `web/assets/` are copied from `main` (see `web/assets/README.md`), and `web/app.css` adds only this workspace's rules |

## The case workspace

The app follows one case, CON-0001 (INS-0007, Thrift Bank G), from the signal to closure and records custody, plus one approval of another bank's RAM. A second case, CON-0002 (INS-0005, Thrift Bank E, scenario S5), starts at stage 05 with three proofs and an extension request already on the record. It opens at `#/case/CON-0002/verify`. The app opens at `#/case/CON-0001/review`.

The layout follows the main prototype's supervisory workspace: the navy top bar with the BSP seal, the left navigation, a context bar (institution, reporting period and the demo clock), breadcrumbs, the page heading, a stage tracker and record tabs. The sidebar lists cases and approvals from `/api/work`. Stage dates come from the audit log, not from typed entries.

| Route | Tab | What it shows |
|---|---|---|
| `#/case/CON-0001/signal` | Signal | Stage 01. The restructured-loan share for seven quarters, against the thrift-bank median, with its robust z-score. The three flagged quarters, the rule (`config/indicators/frp_core_indicators_v1.json`, marked provisional) and who opened the concern |
| `#/case/CON-0001/request` | Request and reply | Stage 02. REQ-0001's three items, the bank's reply and its passages. The case owner (Lara) records, for each item, the passages that answer it and whether it is answered, partly answered, deferred or missing |
| `#/case/CON-0001/review/{round}/{comment}` | RAM review | Stage 03. One tab per review round, with Comments, Ratings and context, and Agent run views |
| `#/case/CON-0001/approval` | Approval | The approval checks for the latest version, and the version history |
| `#/case/CON-0001/action` | Action | Stage 04. The action drafted from the approved findings, its terms, the authorisation checks, and once issued, the obligations, their due dates and the delivery receipt |
| `#/case/{id}/verify` | Verify | Stage 05. Each obligation with the bank's proof and its passages, the proof matcher's finding, and the verifier's decision. Extension requests, with the decision for the authority |
| `#/case/{id}/close` | Close | Stage 06. What still blocks closure, the recommendation and its approval checks, the bank's continuing record, and the records package with its hashes and custody |
| `#/case/CON-0001/record` | Case record | Every audit entry for the case, oldest first, up to the demo clock |
| `#/approval/ASM-INS-0003-2026Q3` | | The S3 approval: Universal Bank C's RAM, its override (R03), the changes since the prior RAM (R21), and the peer check |

**The review loop.**
- **Round 1:** Teresa (reviewer) runs the comment-resolution agent on v1 and v2. She closes the comments it found resolved in one step, and decides the rest one at a time. Overruling the agent needs a reason (R06).
- **The amended return:** "Advance to 10:30", in the context bar, releases INS-0007's amended Q3 return (S2). The round reopens, and citations to the replaced return are marked "Replaced" with their new figures.
- **Returning v2:** Teresa returns v2 to Lara with the comments still open, plus any new ones anchored to a field. Round 2 opens with a v3 draft, due in 2 working days (an assumed rule). Closed comments stay closed. A carried comment is judged against the version it was written on.
- **The v3 draft:** Lara edits it under each comment:
  - ratings; net risk is calculated from the heat map;
  - narratives and evidence cards, support write-ups and findings, including the proposed action and its target date;
  - sources: add, remove, or "Use the amended figure" for a changed figure;
  - a reply to each comment.

  Every edit recalculates the composite rating and goes into the draft's audit trail. Teresa does not see the draft until Lara submits it, and submitting needs a reply on every comment. v3 is then immutable.
- **Round 2:** Teresa runs the check again and decides each comment.

**Approval.** Approval is refused until every check passes. Some checks pass only with a written reason, which is recorded with the approval:
- the approver holds the authority for the bank's peer group (`config/reference/authority_v1.json`) and is not the preparer;
- the version is the latest submitted one;
- every comment is closed;
- the check ran on this version after any reopening;
- a cited figure that changed needs a reason;
- an override needs its own reason (R03);
- a similar bank rated differently needs a reason. The peer check compares seven indicators, each scaled by its spread in the group.

Approving CON-0001's RAM moves the case to stage 04.

**The action (stage 04).**
- **Drafting:** Lara, the case owner, drafts a directive from the approved v3. It starts with one requirement per finding, taken from the finding's proposed action.
- **Terms:** for each requirement she sets the type (board resolution, policy update, remediation plan, independent validation or monitoring report), the text, and the finding it rests on. The page shows the due date each type would get if issued today. Terms are saved field by field and need a type and text for every requirement before they can be submitted.
- **Authorisation:** Lara submits an exact version of the terms, with a hash. Directives to thrift banks are authorised by the FSS director (Antonio), by the assumed authority table. Before authorising, he sees five checks:
  - the authority;
  - that these exact terms were submitted;
  - that the RAM is still the approved version;
  - that every requirement rests on an approved finding;
  - that due dates are set by the system.

  He authorises that version, or returns it to Lara with a reason. A returned version stays on the record, and she resubmits as v2.
- **Issue:** authorising issues the action at once, as a platform step:
  - each requirement becomes an obligation, due a set number of working days after issue for its type;
  - delivery is recorded with a receipt, addressed to the bank's compliance officer, and never sent.

  The case moves to stage 05.

**Verify and resolve (stage 05).**
- **Proof arrives:** at issue the simulated bank (`data/synthetic/casework/sim_institution_responses.json`) schedules an answer for each requirement type it knows. The demo clock button shows the next one ("bank's proof for OBL-0005 arrives (SIM)"). Advancing releases it as a proof with its documents, recorded as submitted by the bank's compliance officer, and Lara gets a notice. For an action issued on 16 Dec, the three proofs arrive on 30 Dec, 11 Jan and 12 Jan, all before their due dates.
- **The proof check:** Lara runs the proof matcher. For each obligation it reports adequate, inadequate, overdue, awaiting or cannot judge, with the passages behind it, the needs it read from the requirement (Board approval, an independent party, the subject) and warnings (late proof, an extension request). It decides nothing.
- **The verifier:** Lara, the case owner, verifies (an assumption; the design puts the verifier in the supervisory team). For each obligation she marks it satisfied or requests a correction. A decision waits until a check has seen the obligation's latest proof. A correction needs a reason, and so does accepting what the agent did not find adequate. When every obligation is satisfied the case status becomes "verified" and it moves to stage 06.
- **Extensions:** an extension request goes to the holder of the directive authority for the bank's peer group (Antonio for thrift banks). He approves or denies it with a reason; approving moves the obligation's due date. The verifier sees the request but cannot decide it.
- **CON-0002:** the check finds OBL-0001 and OBL-0002 adequate, OBL-0003 inadequate (the plan is signed by the President, not approved by the Board) and OBL-0004 overdue, with EXT-0001 asking to move it to 26 Feb 2027 after the due date had passed.

**Close and learn (stage 06).**
- **Recommendation:** once every obligation is satisfied (on its latest proof, with no extension pending), the case moves to stage 06 and Lara, as verifier, recommends closure. She starts from a proposal drafted from the record:
  - an outcome naming each obligation and the proof it was verified on;
  - the next review: the first FRP release after closure, by the Offsite Cycle rule (15 Feb 2027, the Q4 2026 release, for a closure on 12 Jan 2027);
  - triggers to carry into the next cycle: recheck the signal's indicator against the peer group, carry the finding into the next RAM as addressed, and ask for the next monitoring report. She can drop any and add one of her own.
- **Approval:** closures of thrift-bank concerns are approved by the group head (Teresa), by the assumed authority table. She sees four checks (authority and not the verifier, the exact recommendation with its hash, every obligation verified, a next review with triggers). She approves that version, or returns it to Lara with a reason; Lara then resubmits as v2.
- **After approval,** as platform steps:
  - the concern is closed and the tracker shows all six stages done;
  - the outcome, next review and triggers are added to the bank's continuing record (`CREC-INS-0007`);
  - the records package `PKG-CON-0001` is built: every record of the case (concern, returns, request and reply, assessment, RAM versions, rounds, drafts, agent runs, action, obligations, proofs, documents, closure) with its hash, plus the count and hash of the case's audit entries. Sofia, the records custodian, is notified.
- **Custody:** Sofia takes custody. The platform first recomputes every record hash and the audit hash, and refuses if anything changed. Retention runs 10 years from closure. The retention rule, classification and next-review rule are assumed (`config/reference/closure_v1.json`).

**Demo identities:** switch user from the name at the top right (Demo settings). Notices are beside it. Teresa reviews and approves thrift-bank RAMs. Lara prepares, edits the draft and matches reply items. Antonio authorises CON-0001's action and decides extension requests. Teresa also approves closure. Sofia, the records custodian, takes custody of the records package. Isabel approves Universal Bank C's RAM. The server checks each role. This is a demo switch, not authentication.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/session` | Users, demo clock, next scheduled arrival, demo checkpoints and the last reset |
| GET | `/api/work` | The sidebar: cases and approvals for the current user |
| GET | `/api/cases/{id}` | The case read model: concern, stages, signal, requests and replies, rounds, approval, action (`stage04`), verification (`stage05`), closure (`stage06`), record |
| POST | `/api/requests/{id}/matches` | `{item, status: answered, partly, deferred or missing, passageIds, note}`; case owner only; `If-Match` is the request revision |
| GET | `/api/review-rounds/{id}` | A round's read model. It includes the open draft only for the preparer |
| POST | `/api/review-rounds/{id}/agent-runs` | `If-Match` is the round revision |
| POST | `/api/review-rounds/{id}/decisions` | `{commentId, decision: close or keep_open, reason}` or `{commentIds, decision}`; round revision |
| POST | `/api/review-rounds/{id}/return` | `{newComments: [{target, text}]}`; reviewer only; round revision |
| POST | `/api/review-rounds/{id}/draft-edits` | One edit: `set_rating`, `set_text`, `add_card`, `add_citation`, `remove_citation`, `refresh_citation` or `set_response`; preparer only; `If-Match` is the draft revision |
| POST | `/api/review-rounds/{id}/submit` | Freezes the draft as the next version; draft revision |
| GET | `/api/review-rounds/{id}/audit` | Audit entries for the round |
| POST | `/api/cases/{id}/actions` | Drafts the action from the approved RAM's findings; case owner only; `If-Match` is the case revision |
| POST | `/api/actions/{id}/edits` | One edit: `set_title`, `set_summary`, `add_requirement`, `set_requirement` (`requirementId` with `type`, `text` or `findingId`) or `remove_requirement`; drafter only; `If-Match` is the action revision |
| POST | `/api/actions/{id}/submit` | Freezes the terms as the next version; action revision |
| POST | `/api/actions/{id}/decision` | `{decision: authorise or return, version, reason}`; the authority for the bank's peer group; authorising also issues; action revision |
| POST | `/api/actions/{id}/proof-checks` | Runs the proof matcher on the action's obligations and the proof received so far; case owner only; action revision |
| POST | `/api/actions/{id}/verifications` | `{obligationId, decision: satisfied or correction, reason}`; the verifier (case owner); action revision |
| POST | `/api/extensions/{id}/decision` | `{decision: approve or deny, reason}`; the directive authority for the bank's peer group; `If-Match` is the extension revision |
| POST | `/api/cases/{id}/closure` | `{outcome, triggerIds, extraTrigger}`; the verifier (case owner); `If-Match` is the case revision |
| POST | `/api/closures/{id}/decision` | `{decision: approve or return, version, reason}`; the closure authority for the bank's peer group; approving closes the case and builds the records package; closure revision |
| POST | `/api/records-packages/{id}/acceptance` | The records custodian only; recomputes every hash first; package revision |
| GET | `/api/assessments/{id}` | An assessment's read model, with its approval checks |
| POST | `/api/assessments/{id}/approval` | `{versionId, peerReason, staleReason}`; `If-Match` is the assessment revision |
| GET | `/api/agent-runs/{id}` | A stored run record |
| GET | `/api/notifications` | Notices for the current user, up to the demo clock |
| POST | `/api/demo/clock` | `{to}`; moves the clock forward and releases scheduled arrivals |
| POST | `/api/demo/reset` | `{checkpoint: start, 04, 05 or 06}`; rebuilds the record and replays to the checkpoint. Any demo user. The session lists the checkpoints and the last reset |

Every request sends `X-Demo-User`. Every POST also sends an `Idempotency-Key`. A stale `If-Match` gets 412.

`web/sketch/case-con-0001.html` is the static sketch this workspace was built from.

## Tests

```bash
python3 -m unittest discover -s app/backend -t .
```

```bash
python3 -m unittest discover -s app/agents -t .
```

## Not yet

- The top sheet is not built. Closure triggers are recorded in the continuing record but do not yet feed the signals or the next RAM.
- The satisfaction survey at closure (R19) and calendar sync (R18) are not built. The records package is shown on screen, not exported.
- A requested correction is recorded, not sent, and the simulated bank does not answer it; it answers each requirement once.
- The bank cannot request an extension in the app; EXT-0001 comes from the fixtures.
- CON-0001 and CON-0002 are the only cases; the other scenarios exist in the record but have no screens.
- Concerns and requests come from the fixtures: nothing in the app opens a concern or sends a request.
- Agent runs use the rules provider; a model-backed provider is not built.
