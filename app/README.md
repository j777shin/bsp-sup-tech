# Prototype app

The P05 shape: one Python process (standard library only), an isolated SQLite supervisory record per browser session, and a browser screen. Everything runs on synthetic data.

```bash
python3 app/serve.py
```

Then open http://127.0.0.1:8800/. The first API request creates an HttpOnly browser-session cookie and a fresh record from `data/synthetic`. Closing the browser ends that browser session; the next browser session starts from the fixtures again. An idle session is reset after 30 minutes and its database file is removed by the cleanup worker. The timeout can be changed with `--session-idle-minutes`.

## Deployment

The root `compose.yaml` deploys the demo at `https://172.172.232.44.nip.io/` behind nginx with the host's existing TLS certificate. Start or update it with `docker compose up -d --build`.

The backend stores temporary per-session databases under `var/sessions`; it removes expired sessions and clears abandoned session files on startup. It does not reuse the former shared case database.

This is an unauthenticated, writable demo. Its records are synthetic, but anyone with the URL can use demo identities and make changes. Do not use real supervisory data.

## What is here

| Part | File | Notes |
|---|---|---|
| Record | `backend/core.py` | Adapted from the main prototype. Versioned resources; immutable returns, RAM versions, documents and agent runs; an append-only audit log; idempotent commands. SQLite triggers enforce the immutability |
| Loader | `backend/loader.py` | Loads the FRP and casework fixtures. The casework event log becomes the start of the audit log. The seeded history of the tester cases (S8 to S11) is then replayed through the service's own commands at its recorded times, marked `seed` |
| Service | `backend/service.py` | Read models and commands. Indicators are computed from FRP account values in the record (`tools/frp_core`), never loaded as ratios |
| HTTP | `backend/http.py` | JSON API and static files. Binds 127.0.0.1 only, checks Host and Origin, sends a strict CSP, and never logs request bodies |
| Agents | `agents/comment_resolution.py`, `agents/proof_matcher.py` | The comment-resolution agent (stage 03) and the proof matcher (stage 05); see `agents/README.md` |
| Actions | `backend/actions.py` | Stage 04: the action drafted from the approved findings, its exact-version authorisation, and issue with system due dates |
| Verification | `backend/verification.py` | Stage 05: the simulated bank's proofs, received when the action is issued; the proof check, the verifier's decisions, and extension decisions |
| Closure | `backend/closure.py` | Stage 06: the closure recommendation and its approval, the continuing record, and the records package with custody |
| Drafts | `backend/drafts.py` | Edits to a RAM draft, each checked against the editable paths and written to the draft's audit trail, then a full recompute with `tools/ram` |
| Screen | `web/` | Plain HTML, CSS and JS, with no build step and no network calls beyond this server. It uses the main prototype's look: `web/bsp/` and `web/assets/` are copied from `main` (see `web/assets/README.md`), and `web/app.css` adds only this workspace's rules |

## The case workspace

The app follows one case, CON-0001 (INS-0007, Thrift Bank G), from the signal to closure and records custody, plus one approval of another bank's RAM. A second case, CON-0002 (INS-0005, Thrift Bank E, scenario S5), starts at stage 05 with three proofs and an extension request already on the record. It opens at `#/case/CON-0002/verify`. The app opens on the casework overview at `#/home`; the top-left Home button returns there from any case or approval.

**Testing by role.** Four more cases (S8 to S11) start at a later step, so that every role that acts in the journey has something waiting at the start. Each rests on a finding in the bank's 2025Q4 RAM, and each can be carried on to records custody. Pick an identity in Demo settings; the sidebar puts the cases waiting on you first, marked "Your turn", and says who every other case is with.

| Start as | Case | Waiting for you | Then |
|---|---|---|---|
| The group head | CON-0001, Thrift Bank G | Review RAM v2 (stage 03) | The offsite supervisor revises; the group head approves; the offsite supervisor drafts the action; the FSS director authorises; the offsite supervisor verifies and recommends closure; the group head approves; the records custodian takes custody |
| The group head | CON-0005, Rural Bank M (S10) | Approve or return the risk specialist's closure recommendation (stage 06) | The records custodian takes custody |
| The division chief | Universal Bank C's RAM (S3) | Approve it, with a reason for the peer difference | |
| The FSS director | CON-0003, Thrift Bank H (S8) | Authorise the offsite supervisor's directive (stage 04) | The bank answers at once; the offsite supervisor verifies and recommends closure; the group head approves; the records custodian takes custody |
| The FSS director | CON-0002, Thrift Bank E (S5) | Decide the late extension request | |
| The offsite supervisor | CON-0002, Thrift Bank E (S5) | Check the proofs: one plan lacks Board approval, one obligation is overdue | |
| The risk specialist | CON-0004, Universal Bank A (S9) | Check three proofs, one of them late, and decide each obligation (stage 05) | The risk specialist recommends closure; the division chief approves; the records custodian takes custody |
| The records custodian | CON-0006, Universal Bank D (S11) | Take the records package into custody (stage 06) | |

The institution liaison, the methodology owner, the data custodian and the AI services owner have no step in this journey yet, and the banks' compliance officers are simulated, so none of them is in the identity list.

The record's date is fixed at 16 December 2026, the casework's date, so due dates and overdue statuses don't move. There is no clock to advance. Two events that took time in the story now arrive on their own:
- **The amended return (S2):** INS-0007's amended Q3 return arrives as soon as the first comment check of CON-0001's round has run. The record's time moves on to 10:30, the amendment's own time.
- **The bank's proofs:** when a directive is issued, the simulated bank answers every requirement type it knows at once.

The layout follows the main prototype's supervisory workspace: the navy top bar with the BSP seal, the left navigation, a context bar (institution and reporting period), breadcrumbs, the page heading, a stage tracker and record tabs. The sidebar lists cases and approvals from `/api/work`, each with the step it waits on. Stage dates come from the audit log, not from typed entries.

| Route | Tab | What it shows |
|---|---|---|
| `#/case/CON-0001/signal` | Signal | Stage 01. The restructured-loan share for seven quarters, against the thrift-bank median, with its robust z-score. The three flagged quarters, the rule (`config/indicators/frp_core_indicators_v1.json`, marked provisional) and who opened the concern |
| `#/case/CON-0001/request` | Request and reply | Stage 02. REQ-0001's three items, the bank's reply and its passages. The case owner (the offsite supervisor) records, for each item, the passages that answer it and whether it is answered, partly answered, deferred or missing |
| `#/case/CON-0001/review/{round}/{comment}` | RAM review | Stage 03. One tab per review round, with Comments, Ratings and context, and Agent run views |
| `#/case/CON-0001/approval` | Approval | The approval checks for the latest version, and the version history |
| `#/case/CON-0001/action` | Action | Stage 04. The action drafted from the approved findings, its terms, the authorisation checks, and once issued, the obligations, their due dates and the delivery receipt |
| `#/case/{id}/verify` | Verify | Stage 05. Each obligation with the bank's proof and its passages, the proof matcher's finding, and the verifier's decision. Extension requests, with the decision for the authority |
| `#/case/{id}/close` | Close | Stage 06. What still blocks closure, the recommendation and its approval checks, the bank's continuing record, and the records package with its hashes and custody |
| `#/case/CON-0001/record` | Case record | Every audit entry for the case, oldest first; “Export comprehensive report” opens the full case report, including stage evidence, assessment/review history, action and proof details, closure/package information and the audit log |
| `#/approval/ASM-INS-0003-2026Q3` | | The S3 approval: Universal Bank C's RAM, its override (R03), the changes since the prior RAM (R21), and the peer check |
| `#/intake` | Data intake | Submission channels, fixture/simulation status, the intended intake path and S2/S6 examples; explicitly distinguishes proposed connectors from implemented fixture loading |

**The review loop.**
- **Round 1:** The group head (reviewer) runs the comment-resolution agent on v1 and v2. They close the comments it found resolved in one step, and decide the rest one at a time. Overruling the agent needs a reason (R06).
- **The amended return:** INS-0007's amended Q3 return (S2) arrives once the first check has run. The round reopens, and citations to the replaced return are marked "Replaced" with their new figures. The group head runs the check again before returning v2.
- **Returning v2:** The group head returns v2 to the offsite supervisor with the comments still open, plus any new ones anchored to a field. Round 2 opens with a v3 draft, due in 2 working days (an assumed rule). Closed comments stay closed. A carried comment is judged against the version it was written on.
- **The v3 draft:** The offsite supervisor edits it under each comment:
  - ratings; net risk is calculated from the heat map;
  - narratives and evidence cards, support write-ups and findings, including the proposed action and its target date;
  - sources: add, remove, or "Use the amended figure" for a changed figure;
  - a reply to each comment.

  Every edit recalculates the composite rating and goes into the draft's audit trail. The group head does not see the draft until the offsite supervisor submits it, and submitting needs a reply on every comment. v3 is then immutable.
- **Round 2:** The group head runs the check again and decides each comment.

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
- **Drafting:** The offsite supervisor, the case owner, drafts a directive from the approved v3. It starts with one requirement per finding, taken from the finding's proposed action.
- **Terms:** for each requirement the offsite supervisor sets the type (board resolution, policy update, remediation plan, independent validation or monitoring report), the text, and the finding it rests on. The page shows the due date each type would get if issued today. Terms are saved field by field and need a type and text for every requirement before they can be submitted.
- **Authorisation:** The offsite supervisor submits an exact version of the terms, with a hash. Directives to thrift banks are authorised by the FSS director, by the assumed authority table. Before authorising, the director sees five checks:
  - the authority;
  - that these exact terms were submitted;
  - that the RAM is still the approved version;
  - that every requirement rests on an approved finding;
  - that due dates are set by the system.

  The director authorises that version, or returns it to the offsite supervisor with a reason. A returned version stays on the record, and the offsite supervisor resubmits as v2.
- **Issue:** authorising issues the action at once, as a platform step:
  - each requirement becomes an obligation, due a set number of working days after issue for its type;
  - delivery is recorded with a receipt, addressed to the bank's compliance officer, and never sent.

  The case moves to stage 05.

**Verify and resolve (stage 05).**
- **Proof arrives:** at issue the simulated bank (`data/synthetic/casework/sim_institution_responses.json`) answers each requirement type it knows at once. Each answer becomes a proof with its documents, recorded as submitted by the bank's compliance officer, and the drafter gets a notice. A real bank would take weeks; the simulation skips the wait.
- **The proof check:** The offsite supervisor runs the proof matcher. For each obligation it reports adequate, inadequate, overdue, awaiting or cannot judge, with the passages behind it, the needs it read from the requirement (Board approval, an independent party, the subject) and warnings (late proof, an extension request). It decides nothing.
- **The verifier:** The offsite supervisor, the case owner, verifies (an assumption; the design puts the verifier in the supervisory team). For each obligation they mark it satisfied or requests a correction. A decision waits until a check has seen the obligation's latest proof. A correction needs a reason, and so does accepting what the agent did not find adequate. When every obligation is satisfied the case status becomes "verified" and it moves to stage 06.
- **Extensions:** an extension request goes to the holder of the directive authority for the bank's peer group (the FSS director for thrift banks). The director approves or denies it with a reason; approving moves the obligation's due date. The verifier sees the request but cannot decide it.
- **CON-0002:** the check finds OBL-0001 and OBL-0002 adequate, OBL-0003 inadequate (the plan is signed by the President, not approved by the Board) and OBL-0004 overdue, with EXT-0001 asking to move it to 26 Feb 2027 after the due date had passed.

**Close and learn (stage 06).**
- **Recommendation:** once every obligation is satisfied (on its latest proof, with no extension pending), the case moves to stage 06 and the offsite supervisor, as verifier, recommends closure. They start from a proposal drafted from the record:
  - an outcome naming each obligation and the proof it was verified on;
  - the next review: the first FRP release after closure, by the Offsite Cycle rule (15 Feb 2027, the Q4 2026 release, for a closure on 16 Dec 2026);
  - triggers to carry into the next cycle: recheck the signal's indicator against the peer group, carry the finding into the next RAM as addressed, and ask for the next monitoring report. They can drop any and add one of their own.
- **Approval:** closures of thrift-bank concerns are approved by the group head, by the assumed authority table. The group head sees four checks (authority and not the verifier, the exact recommendation with its hash, every obligation verified, a next review with triggers). The group head approves that version, or returns it to the offsite supervisor with a reason; the offsite supervisor then resubmits as v2.
- **After approval,** as platform steps:
  - the concern is closed and the tracker shows all six stages done;
  - the outcome, next review and triggers are added to the bank's continuing record (`CREC-INS-0007`);
  - The records package `PKG-CON-0001` is built: every record of the case (concern, returns, request and reply, assessment, RAM versions, rounds, drafts, agent runs, action, obligations, proofs, documents, closure) with its hash, plus the count and hash of the case's audit entries. The records custodian is notified.
- **Custody:** The records custodian takes custody. The platform first recomputes every record hash and the audit hash, and refuses if anything changed. Retention runs 10 years from closure. The retention rule, classification and next-review rule are assumed (`config/reference/closure_v1.json`).

**Demo identities:** switch user from the name at the top right (Demo settings). Notices are beside it. The group head reviews and approves thrift-bank RAMs and approves closures of thrift and rural-bank concerns. The offsite supervisor prepares, edits the draft, matches reply items and verifies their own cases. The risk specialist owns the universal and rural-bank cases. The FSS director authorises directives to thrift and universal banks and decides their extension requests. The division chief approves universal-bank RAMs and closures. The records custodian takes custody of records packages. The server checks each role. This is a demo switch, not authentication. For the demo, the identity menu lists only the offsite supervisor, the group head, the FSS director and the records custodian (`menuOrder` in `config/reference/demo_users_v1.json`). The risk specialist and the division chief stay on the record, so the tester steps that wait on them (CON-0004 and Universal Bank C's RAM) show in the sidebar but cannot be taken from the menu. Users are named by role; the workshop personas were Lara (offsite supervisor), Ramon (risk specialist), Teresa (group head), Isabel (division chief), Antonio (FSS director) and Sofia (records custodian).

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/session` | Users and the record's current time |
| GET | `/api/work` | The sidebar: cases and approvals, each with its next steps (`next`: who and what) and whether it is the current user's turn |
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
| GET | `/api/notifications` | Notices for the current user |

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
- The satisfaction survey at closure (R19) and calendar sync (R18) are not built. The records package itself is shown on screen, not exported as a package; the Case record report can be saved as a PDF.
- A requested correction is recorded, not sent, and the simulated bank does not answer it; it answers each requirement once, at issue.
- The bank cannot request an extension in the app; EXT-0001 comes from the fixtures.
- The institution liaison, the methodology owner, the data custodian and the AI services owner have no steps, and the bank side is simulated.
- No live external submission connector or upload endpoint is implemented. FRP CSVs are synthetic fixtures, replies are preloaded fixtures, and SReP proof responses are simulated; portal, API and SFTP are proposed only. The Data intake page and case report describe these boundaries and show signal-level FRP provenance.
- Demo changes are isolated by a browser-session cookie; they are not shared across browsers and are discarded on browser-session end or after 30 minutes without activity. The session cookie is not authentication; this remains an unauthenticated synthetic-data demo.
- Concerns and requests come from the fixtures: nothing in the app opens a concern or sends a request.
- Agent runs use the rules provider; a model-backed provider is not built.
