# Prototype app

The P05 shape: one Python process (standard library only), a SQLite supervisory record, and a browser screen. Everything runs on 127.0.0.1 against synthetic data.

```bash
python3 app/serve.py
```

Then open http://127.0.0.1:8800/. Each start rebuilds the record from `data/synthetic` into `var/record.sqlite` (gitignored). Add `--keep` to reuse the existing record and its audit log.

## What is here

| Part | File | Notes |
|---|---|---|
| Record | `backend/core.py` | Adapted from the main prototype. Versioned resources; immutable returns, RAM versions, documents and agent runs; an append-only audit log; idempotent commands. SQLite triggers enforce the immutability |
| Loader | `backend/loader.py` | Loads the FRP and casework fixtures. The casework event log becomes the start of the audit log |
| Service | `backend/service.py` | Read models and commands. Indicators are computed from FRP account values in the record (`tools/frp_core`), never loaded as ratios |
| HTTP | `backend/http.py` | JSON API and static files. Binds 127.0.0.1 only, checks Host and Origin, sends a strict CSP, and never logs request bodies |
| Agent | `agents/comment_resolution.py` | The comment-resolution agent; see `agents/README.md` |
| Drafts | `backend/drafts.py` | Edits to a RAM draft, each checked against the editable paths and written to the draft's audit trail, then a full recompute with `tools/ram` |
| Screen | `web/` | Plain HTML, CSS and JS, with no build step and no network calls beyond this server. It uses the main prototype's look: `web/bsp/` and `web/assets/` are copied from `main` (see `web/assets/README.md`), and `web/app.css` adds only this workspace's rules |

## The case workspace

The app follows one case, CON-0001 (INS-0007, Thrift Bank G), from the signal to an approved RAM, plus one approval of another bank's RAM. It opens at `#/case/CON-0001/review`.

The layout follows the main prototype's supervisory workspace: the navy top bar with the BSP seal, the left navigation, a context bar (institution, reporting period and the demo clock), breadcrumbs, the page heading, a stage tracker and record tabs. The sidebar lists cases and approvals from `/api/work`. Stage dates come from the audit log, not from typed entries.

| Route | Tab | What it shows |
|---|---|---|
| `#/case/CON-0001/signal` | Signal | Stage 01. The restructured-loan share for seven quarters, against the thrift-bank median, with its robust z-score. The three flagged quarters, the rule (`config/indicators/frp_core_indicators_v1.json`, marked provisional) and who opened the concern |
| `#/case/CON-0001/request` | Request and reply | Stage 02. REQ-0001's three items, the bank's reply and its passages. The case owner (Lara) records, for each item, the passages that answer it and whether it is answered, partly answered, deferred or missing |
| `#/case/CON-0001/review/{round}/{comment}` | RAM review | Stage 03. One tab per review round, with Comments, Ratings and context, and Agent run views |
| `#/case/CON-0001/approval` | Approval | The approval checks for the latest version, and the version history |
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
- the approver holds the authority for the bank's peer group (`config/authority_v1.json`) and is not the preparer;
- the version is the latest submitted one;
- every comment is closed;
- the check ran on this version after any reopening;
- a cited figure that changed needs a reason;
- an override needs its own reason (R03);
- a similar bank rated differently needs a reason. The peer check compares seven indicators, each scaled by its spread in the group.

Approving CON-0001's RAM moves the case to stage 04, which is not built.

**Demo identities:** switch user from the name at the top right (Demo settings). Notices are beside it. Teresa reviews and approves thrift-bank RAMs. Lara prepares, edits the draft and matches reply items. Isabel approves Universal Bank C's RAM. The server checks each role. This is a demo switch, not authentication.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/session` | Users, demo clock, next scheduled arrival |
| GET | `/api/work` | The sidebar: cases and approvals for the current user |
| GET | `/api/cases/{id}` | The case read model: concern, stages, signal, requests and replies, rounds, approval, record |
| POST | `/api/requests/{id}/matches` | `{item, status: answered, partly, deferred or missing, passageIds, note}`; case owner only; `If-Match` is the request revision |
| GET | `/api/review-rounds/{id}` | A round's read model. It includes the open draft only for the preparer |
| POST | `/api/review-rounds/{id}/agent-runs` | `If-Match` is the round revision |
| POST | `/api/review-rounds/{id}/decisions` | `{commentId, decision: close or keep_open, reason}` or `{commentIds, decision}`; round revision |
| POST | `/api/review-rounds/{id}/return` | `{newComments: [{target, text}]}`; reviewer only; round revision |
| POST | `/api/review-rounds/{id}/draft-edits` | One edit: `set_rating`, `set_text`, `add_card`, `add_citation`, `remove_citation`, `refresh_citation` or `set_response`; preparer only; `If-Match` is the draft revision |
| POST | `/api/review-rounds/{id}/submit` | Freezes the draft as the next version; draft revision |
| GET | `/api/review-rounds/{id}/audit` | Audit entries for the round |
| GET | `/api/assessments/{id}` | An assessment's read model, with its approval checks |
| POST | `/api/assessments/{id}/approval` | `{versionId, peerReason, staleReason}`; `If-Match` is the assessment revision |
| GET | `/api/agent-runs/{id}` | A stored run record |
| GET | `/api/notifications` | Notices for the current user, up to the demo clock |
| POST | `/api/demo/clock` | `{to}`; moves the clock forward and releases scheduled arrivals |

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

- Stages 04 to 06 (action, verification, close) and the top sheet are not built.
- Only CON-0001 is a case; the other scenarios exist in the record but have no screens.
- Concerns and requests come from the fixtures: nothing in the app opens a concern or sends a request.
- Agent runs use the rules provider; a model-backed provider is not built.
