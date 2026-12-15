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
| Screen | `web/` | Plain HTML, CSS and JS, with no build step and no network calls beyond this server. It uses the main prototype's look: `web/bsp/` and `web/assets/` are copied unchanged from `main` (see `web/assets/README.md`), and `web/app.css` adds only this screen's rules |

## The review-loop screen (stage 03)

The screen follows INS-0007's review round: Teresa returned RAM v1 with 9 comments, and Lara resubmitted v2.

The layout follows the main prototype's supervisory workspace: the navy top bar with the BSP seal, the left navigation, a context bar (institution, reporting period and the demo clock), breadcrumbs, the page heading, record tabs (Comments, Ratings and context, Agent run, Record) and a summary strip.

- **Heading, summary strip and stage tracker:** dates come from the audit log, not from typed entries.
- **Run the check:** this runs the comment-resolution agent on the exact v1 and v2. The run is stored, cannot be changed, and is audited. When some comments are open or blocked, the preparer is notified.
- **For each comment, the screen shows:**
  - the agent's asks, which of them were met, and its warnings;
  - the preparer's response, which is never used as evidence;
  - what changed between v1 and v2, with each citation expandable to its passage or FRP figure;
  - the reviewer's decision. Overruling the agent needs a reason (R06), and the reason goes into the record;
  - the anchored entry's ratings in the prior approved RAM, v1 and v2.
- **Ratings and context tab:** composite ratings for the prior approved RAM, v1 and v2, and indicators for the prior period, the current period and the peer median (R21).
- **Agent run tab:** the agent's job and limits, and the run trace.
- **Record tab:** the round's audit entries.
- **Demo clock:** "Advance to 10:30", in the context bar, releases INS-0007's amended Q3 return (S2). The round reopens, citations to the replaced return are marked "Replaced" and show their new figures, and running the check again flags the comments that cite it.

**Demo identities:** switch user from the name at the top right (Demo settings). Notices are beside it. Teresa (reviewer) can run the check and decide. Lara (preparer) can run the check and receives the notices. Other users can only read. This is a demo switch, not authentication.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/session` | Users, demo clock, next scheduled arrival |
| GET | `/api/review-rounds/{id}` | The screen's read model |
| POST | `/api/review-rounds/{id}/agent-runs` | Needs `If-Match` (round revision) and `Idempotency-Key` |
| POST | `/api/review-rounds/{id}/decisions` | `{commentId, decision: close or keep_open, reason}`; same headers |
| GET | `/api/review-rounds/{id}/audit` | Audit entries for the round |
| GET | `/api/agent-runs/{id}` | A stored run record |
| GET | `/api/notifications` | Notices for the current user, up to the demo clock |
| POST | `/api/demo/clock` | `{to}`; moves the clock forward and releases scheduled arrivals |

Every request sends `X-Demo-User`.

## Tests

```bash
python3 -m unittest discover -s app/backend -t .
```

```bash
python3 -m unittest discover -s app/agents -t .
```

## Not yet

Only the INS-0007 round has a screen. The other stages, the top sheet and the S3 peer check are still to come. RAM editing, returning a version and approval are not built. Agent runs use the rules provider; a model-backed provider is not built.
