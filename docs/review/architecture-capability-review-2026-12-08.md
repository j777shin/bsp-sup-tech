# Architecture, workflow and capability map: review against the code

8 December 2026 · reviewed at `main` @ `b9b4c41`; §0 updated for `7dfdc21`.

I compared three sources:
- the **DSP sprint prototype capability map** (image 1) and the **architecture diagram** (image 2);
- the code in `app/backend`, `app/js`, `synthetic/` and `tests/`;
- the colleague's **BSP future-state supervisory workflow** and **BSP supervisory capability map** (`BSP_End_to_End_Workflow.pdf`, two sheets).

Each finding below says whether to fix the **code** or the **diagram**, with file references.

---

## 0. Conflict markers: resolved in `7dfdc21`

`b9b4c41 fix conflicts` had left `git stash pop` markers in `app/backend/http.py`, `README.md` and `DEPLOYMENT.md`, so the server could not start. `7dfdc21 fix http issue` resolves them the recommended way, keeping both sides:
- the upstream options (`--session-cookie-name`, `--assistant-mode`, `--workers`, `--container-demo`, `--public-port`);
- the proxy options (`--host`, `--public-origin`, `Secure` cookie, `allowed_hosts` / `allowed_origins`);
- the configured cookie name in `Set-Cookie`, with a new assertion for it in `tests/test_http.py`. `python3 -m unittest discover -s tests`: 209 tests, OK.

Two small leftovers:
- `server.worker_mode` is assigned twice in `http.main()` (harmless).
- `README.md:12,24` still say `cd /Users/omakhlouk/...`.

---

## 1. Architecture diagram: what the code actually does

| # | Diagram says | Code says | Fix |
|---|---|---|---|
| A1 | Three **integration adapters**: Signals, Indicators, AI provider | Only the **AI provider adapter** exists (`ai_provider.py`, `ai_tool_provider.py`). Signals, indicators and evidence are seeded straight from `synthetic/output/dsp_synthetic_data.json` by `workflow.seed`, `prototype.seed` and `indicators.seed`. There is no adapter interface. | **Diagram:** call these "Fixture importers (seed)", not adapters. **Code (small):** wrap each seed in a `SourceAdapter.read()` so the seam really exists. |
| A2 | Signals adapter: "IDEA · SFI Pulse · ALERT · **threshold rules → Signal**" | `indicators._persist_observation` creates an `Evaluation` with breach/watch status, but **nothing turns a breach into a Signal**. Fixture signal sources are `threshold, sfi_pulse, idea, compliance_monitoring, supervisor_manual`. There is **no ALERT**. | **Code:** raise a `Signal` when an evaluation is breach or watch (deduped by evaluation id). **Diagram:** drop ALERT from P1 or add ALERT fixture rows; add compliance monitoring and manual entry. |
| A3 | Missing | `integrations.py` is an **outbound delivery adapter**: simulated dispatch, retry budget, and "unknown outcome → reconcile before retry". It is not wired to the HTTP API or UI; only `scripts/evaluate_demo.py` calls it. | **Diagram:** add a *Delivery adapter* box, because the colleague's workflow needs it ("Reconcile failed or uncertain delivery before retry"). **Code:** expose `action.deliver` / `action.reconcile` commands and show them in W6. |
| A4 | "Every imported item carries `source_system · source_version · retrieved_at`" | None of these fields exist. Each kind records something different:<br>• Observation: `source`, `sourceOwner`, `hash`, `recordedAt`<br>• Signal: the raw fixture row<br>• EvidenceVersion: `sourceOwner`, `version`, `receivedDate`, `contentHash` | **Code:** add one `provenance {sourceSystem, sourceVersion, retrievedAt, contentHash}` envelope in the import/seed path. **Or diagram:** list the real fields. |
| A5 | **Overdue worker** in the *data tier* | It is a job in the application tier (`service.evaluate_overdue`, called by `worker.cycle`). In the default `--workers embedded` mode it never runs: `http.py` only starts the generation and assistant threads, and the UI never sends `overdue.evaluate`. So escalation reviews don't appear in the normal demo. | **Diagram:** move it to the app tier as "Job runner: drafting, agent, overdue (embedded or external)". **Code:** add `evaluate_overdue` to the embedded loop. |
| A6 | Data tier: fixture, record store, overdue worker | The store is generic versioned `resources` plus **append-only `audit`**, **`commands` (idempotency receipts)**, **`outbox`** and **`sessions`** (`core.py`). Only `generation.py` marks outbox rows processed; every other outbox event has no consumer. | **Diagram:** show audit, receipts and outbox. They are the evidence behind "every action logged with its authority". Label the outbox "events recorded, no consumer yet". |
| A7 | Synthetic fixture: "15–25 banks, 8 quarters" | 20 banks; indicator history has 89 reference dates. The workspace accepts only `2026Q2` and `2026Q3` (`service.PERIODS`). | **Diagram:** "20 banks, 2 working quarters (history read-only)". |
| A8 | "Screens: 14 prototype screens" | The app has 19 navigation routes (11 main, 4 "More", 4 About). `app/js/screens/w1–w8.js`, `c1.js` and `m1.js` are **dead modules**: never imported, and they call the throwing `data.insert/update`. `institutions.js:73-81 library()` is unreachable. | **Diagram:** "11 workspaces + 4 records + 4 About". **Code:** delete the dead screens. |
| A9 | Single process | One process: HTTP plus two embedded worker threads, or `--workers external` with `python3 -m app.backend.worker --watch`. There are two deployment stories (loopback demo compose vs. Nginx public demo), and the conflict above is where they collide. | **Diagram:** add a small deployment inset: laptop demo vs. WB sandbox behind Nginx. |
| A10 | Simulated drafting and Agent step shown as peers | `generation.py` is the legacy drafting path; `ram_assistant.py` and `action_assistant.py` are the governed agent pipeline. | **Diagram:** label `generation.py` "legacy, retire after Friday". |
| A11 | Workflow box: concern, assessment version, review task, action, closure | Also Finding/FindingVersion (with its own approval), Response/ResponseAssessment, EscalationReview, Handback/HandbackVersion, Overlay, SignalState/Decision/FollowUp, InformationRequest/Receipt/Assessment, Tickler. | **Diagram:** list them by lifecycle stage (see §4). |

What the diagram gets right, and these are worth keeping prominent:
- immutable exact-version review;
- server-owned actor and authority fields (`service.FORBIDDEN_FIELDS`);
- If-Match plus idempotency keys on every command;
- scope rechecked inside each transaction;
- no fixture fallback presented as live AI.

---

## 2. Sprint capability map: card by card

The legend needs a **fourth label**. "UNTESTED" currently mixes two cases: built but not exercised on Thursday, and not built at all. I suggest:
- **REAL**: runs on synthetic data
- **SIM**: fixture behind a defined interface
- **PARTIAL**: runs, but a claimed part is missing
- **NOT BUILT**: mock or requirement only

### P1 cards where the card claims more than the code does

| Card | Claim that isn't true | Code | Do |
|---|---|---|---|
| **W2 Indicators already in the RAM** | "proposed inherent risk from the agreed rule; roll-up computed" | No rating is ever computed. `workflow.py` says so in its docstring; inherent risk is a human `<select>` (`assessment.js:65`). The UI doesn't show the definition **version** (`ram-context.js:23-26`), although submission freezes it in `methodology.indicatorDefinitions`. | Remove "proposed inherent risk / roll-up" (BSP hasn't confirmed the scales or aggregation; see README). Show the definition version. → **PARTIAL** |
| **W8 Bounded agent step** | "Drafts the **concern summary**"; "**BLOCKED** on missing or conflicting evidence"; "labelled *AI drafted, not yet reviewed*" | It drafts **RAM section rationale** (`ram_assistant.py`) and **action wording** (`action_assistant.py`), not a concern summary. There is no BLOCKED state: `CONFLICTING_OBSERVATIONS` and `MISSING_ANALYTICAL_INPUT` are only warnings (`assistant_tools.quality_issues`); only unsupported numbers block acceptance. No such banner exists. | **Code (small):** set conflicting observations and empty evidence to `severity: error`, add a `blocked` run status, and add the banner. **Card:** "drafts RAM section and action wording". |
| **W3 Signals queue → recorded disposition** | "monitor / clarify / examine / act, each with reason, **written to the concern**" | Seven legacy decisions (`prototype.DECISIONS`: dismiss, log_event, enhanced_monitoring, request_to_bank, deep_dive, propose_examination, escalate_to_rmod). They are stored on `SignalDecision`; linking to a concern is a separate `concern.link`. | **Code:** group the 7 into the colleague's 4 dispositions (monitor / clarify / assess / act). On decide, link the signal to the concern with the same reason. |
| **W2 Review routed by authority** | "tasks with **delegated** authority" | One hard-coded route, `local-demo-independent-assessment-review/v1` (`workflow._submission_contract`). No delegation. | Card: "one fixed independent-review route; product matrices P3". |
| **W6 Direct action from offsite** | Persona Antonio (Division Chief) authorises | `action.authorize` is **reviewer-only**, so Teresa does it. There are only three identities (`service.IDENTITIES`): officer, reviewer, restricted. | **Code:** add a `division_chief` identity and route `action.authorize` to it. **Or** drop Antonio from the card. |
| **W6 Owner and follow-up** | "Division Chief named as **implementation owner**" | `ownerId` is the proposing officer (`workflow.py:580`). It changes only through handback. There is no implementation-owner field. | **Code:** add `implementationOwnerId` (required at propose, bound into `termsHash`). |
| **W6/W1 Verified closure, outcome fed back** | "bank history and **next assessment updated**" | `action.close` writes a ClosureDecision and nothing else. The concern stays open, `nextReviewDate` is untouched, and no assessment trigger is created. | **Code:** on close, append a closure entry to the concern and tickler, and require or offer a new `nextReviewDate`. That is the colleague's "Update continuing record". |
| **Controls: Source, version and date on everything** | Uniform provenance | Fields differ by kind (see A4). | Same fix as A4. |
| **Controls: Institution scope and separation** | "reviewer is never the author" | True by role split plus id checks. But the same reviewer **accepts the response, verifies and closes** (`action.assessResponse/verify/close`). | Colleague's map: "keep signature, delivery, verification and closure separate". Add `verifiedBy != closedBy`, or a closure-authority identity. |

The other P1 cards match the code: One view of a bank, Risk-area panel, Judgment/rationale/overlay, Approve the exact version, Changed evidence is visible, and Run trace and audit log.

### P2 cards are mislabelled the other way: they're more built than shown

| Card | Map says | Actually | New label |
|---|---|---|---|
| W4 Requests and evidence tracker | UNTESTED | `request.create/issue/receive/assess` works (`prototype.py:267`). The "2/3 received, 1/3 accepted" wording lives in **W6**, not W4, which shows "N received · M accepted" evidence versions. | **REAL**; fix the example text |
| W8 Weekly AI signal summary | UNTESTED | `signalSummary.generate/review`, exact-version approval, writes to the tickler | **REAL pattern · SIM provider** |
| M1 Management view | UNTESTED | Read-only heatmap, queues, audit; `action.escalate` | **REAL** (read-only) |
| C1 Threshold owned and versioned | UNTESTED | `rule.publish` creates an effective-dated successor and keeps old evaluations. But the reviewer publishes alone: no owner (Paolo), no separate approval, and only institution scope. | **PARTIAL** |
| W2 Specialist view (Ramon) | UNTESTED | No specialist role | **NOT BUILT** |
| Supervisory Activity Calendar | UNTESTED | Only a "Schedule" built from queue dates (`work.js:16-29`) | **NOT BUILT** |
| AI service register | UNTESTED | Nothing in the code | **NOT BUILT** |

---

## 3. Fit with the colleague's end-to-end workflow

The prototype covers the **continuous-supervision lane, stages 02–05**, and it matches the colleague's design closely there. The exact-version approval loop ("Return / new draft → Submit exact version → Approved") is the strongest match. So is "source corrections flag affected reviews; retain the earlier basis" (`evidence.correct` plus correction notices, `SOURCE_CORRECTED` conflicts).

The differences, and how to resolve them:

| Colleague's step (stage) | Prototype today | Recommendation |
|---|---|---|
| **Disposition?** monitor / clarify / assess / act (02) | 7 legacy decision types | Use their 4 terms (W3 fix above) |
| **Monitor**: set review date and triggers (02) | `concern.nextReviewDate` only; no triggers | Keep; triggers are P2 |
| **Authorise request**: scope, period, owner, due date, approval and signature (Shared requests) | A request goes straight from draft to issued; officer only; no approval | Add `request.authorize` (reviewer) between create and issue: the same pattern as action |
| **Supervisory response?**: decision authority chooses monitor / direct action / examine (03) | Implicit; the officer simply proposes an action | Make it an explicit recorded decision after assessment approval. It is the hand-off between W2 and W6, and today it is invisible. |
| **Prepare action**: case owner / Division Chief; **Action authorised?**: product authority (04) | Officer prepares, reviewer authorises | Rename the roles to match, and add the Division Chief identity (W6 fix) |
| **Issue and confirm delivery**; reconcile before retry (04) | Issue is a recorded/simulated flag; reconciliation code exists but isn't wired | Wire `integrations.py` (A3) |
| **Accept case evidence**: completeness, source, version, permission; **return defects** (Institution exchange) | `action.respond` records items; no "return defect" | Add a reject-with-reason on received items, recorded and kept separate from adequacy |
| **Response sufficient?** (verifier) vs **Closure approved?** (closure authority) (05) | One reviewer does both | Separate them (Controls fix) |
| **Update continuing record** (06) | Missing | W6 closure feedback fix |
| **Accept records custody**, separate from PM handback (06) | `Handback` carries a `recordsCustodian` text field | Keep handback. Show records custody as P2 (the colleague puts it in P2 too). |
| Plan work and resources; Examination lane; Licensing lane | Out of scope | Same as colleague: P2/P3 |

---

## 4. Proposed revisions

Rendered versions of all three, in the style of the 30 Nov originals, are in [`revised/`](revised/). Each has an HTML source and a PNG:
- [Architecture](revised/architecture.png) ([HTML](revised/architecture.html)): changes are marked Δ1–Δ5.
- [P1 workflow](revised/workflow.png) ([HTML](revised/workflow.html)): a swimlane on the BSP workflow's stages 02–06; the steps the prototype is missing are dashed red.
- [Capability map](revised/capability-map.png) ([HTML](revised/capability-map.html)): the BSP map's six columns, four status labels, and a "BSP map:" pointer on every card.

The mermaid below is the same content in text form.

### 4.1 Revised architecture diagram (content)

```mermaid
flowchart TB
  subgraph U[Supervisory users · demo identities, not SSO]
    U1[Officer · Lara]; U2[Reviewer · Teresa]; U3[Division Chief · Antonio ⟵ add]; U4[Restricted officer]
  end
  subgraph P[Presentation · ES-module SPA, no build]
    P1[App shell · hash routes · edit buffers]
    P2[11 workspaces: My work W1 W7 W3 W2 W8 W4 W5 W6 C1 M1]
    P3[Records: Institutions · Concerns · Evidence · Drafting]
    P4[Shared UI: REAL/SIM badges · AI banner · run trace · source/date]
  end
  subgraph A[Application · one Python process]
    A1[HTTP: session · workspace · command · evidence · export/brief]
    A2[Command gate: server-owned actor · scope · If-Match · idempotency receipt]
    subgraph D[Domain modules by stage]
      D2[02 Detect: signals · dispositions · requests]
      D3[03 Assess: assessment drafts · exact versions · reviews · overlays · findings]
      D4[04 Act: actions · authorization · issuance]
      D5[05 Verify: responses · adequacy · verification · closure · escalation]
      D6[06 Record: concern history · tickler · handback]
      DC[Controls: indicator definitions · rule versions · evaluations]
    end
    J[Job runner · embedded or external: legacy drafting · agent step · overdue evaluation]
    G[Agent step · bounded tools · manifest · citations · human pause]
  end
  subgraph S[Adapters · one interface each]
    S1[Source importers: signals · indicators · evidence  · fixture today]
    S2[AI provider: deterministic demo · Azure · never fallback]
    S3[Delivery: simulated dispatch · retry · reconcile ⟵ wire up]
  end
  subgraph DT[Data · single SQLite file]
    T1[(resources · versioned, immutable where frozen)]
    T2[(audit · append-only)]
    T3[(command receipts)]
    T4[(outbox · no consumer yet)]
    T5[(sessions)]
  end
  U-->P-->A1-->A2-->D
  D-->T1 & T2 & T3 & T4
  J-->G-->S2
  S1-->D2 & DC
  D4-->S3
```

Changes from the current diagram:
- Adapters are split into **inbound / AI / outbound**.
- The **overdue worker moves to the app tier**.
- The data tier shows **audit, receipts and outbox**.
- Domain modules are numbered by the **colleague's stages 02–06**, so both documents read against each other.
- A Division Chief identity is added.

### 4.2 Revised P1 workflow: the sprint slice of the colleague's swimlane

```mermaid
flowchart LR
  A[W3 Signal in queue<br/>IDEA · SFI Pulse · threshold breach] --> B{Disposition?<br/>officer}
  B -- monitor --> M[Set next review date<br/>concern stays open]
  B -- clarify --> R[W4 Request · authorise → issue → receive → accept]
  R --> C
  B -- assess --> C[W2 Assessment & RAM<br/>evidence · agent draft · rationale · overlay]
  C --> D{Approve exact version?<br/>reviewer}
  D -- return --> C
  D -- approved --> E{Supervisory response?<br/>Division Chief ⟵ new explicit step}
  E -- monitor --> M
  E -- direct action --> F[W6 Prepare action<br/>implementation owner · items · deadlines]
  F --> G{Action authorised?<br/>Division Chief}
  G -- return --> F
  G -- authorised --> H[Issue & confirm delivery<br/>reconcile before retry]
  H --> I[Track responses · return defects]
  I --> J{Response sufficient?<br/>verifier}
  J -- gap / overdue --> K[Extend or escalate]
  K --> I
  J -- sufficient --> L{Closure approved?<br/>closure authority ≠ verifier}
  L -- approved --> N[W1 Update continuing record<br/>concern outcome · next review · tickler ✓ built 8 Dec]
  N --> M
```

The four "new" elements are exactly the code gaps listed above:
- an explicit supervisory-response decision;
- request authorisation;
- separate verifier and closure authority;
- the continuing-record update (built 8 Dec: closure requires the next review date and writes the outcome to the concern and the tickler).

Everything else already runs.

### 4.3 Revised capability map

Use the **colleague's six columns** for the sprint map, so the prototype map reads as the P1 slice of the platform map. Every cell gets one of the four labels.

| | Prepare | Detect | Assess and review | Coordinate and act | Learn and records | Shared controls |
|---|---|---|---|---|---|---|
| **P1 · Thursday** | Common institution view **W1 REAL** (source facts SIM) · Evidence linked to work **REAL** (corrections keep basis) | Common risk dashboards **W7 REAL / SIM source** · Signals + 4-way disposition **W3 PARTIAL → REAL after fix** | Assessment and RAM **W2 REAL** (no computed rating) · Exact-version review **REAL** · Bounded agent draft **REAL pattern / SIM provider**, BLOCKED state after fix | Authorised action **W6 REAL** (+ Division Chief, implementation owner) · Response and verified closure **REAL** (separate closure after fix) · Delivery reconcile **SIM, wire up** | Continuing record **REAL** (built 8 Dec) · Portfolio oversight **M1 REAL** (read-only) | Scope and separation **REAL** · Audit and run trace **REAL** · Uniform provenance **PARTIAL** |
| **P2** | Activity calendar **NOT BUILT** | Weekly AI signal summary **REAL pattern / SIM** · Requests and evidence **W4 REAL** (+ authorise step) | Specialist view **NOT BUILT** | Workflow / follow-up management (AIM/eDTS) **NOT BUILT** | Handback **REAL** · Records custody **NOT BUILT** | Threshold owned and versioned **C1 PARTIAL** · AI service register **NOT BUILT** |
| **P3** | BRAINS exam preparation | ALERT 2.0 / CREWS; live IDEA/SFI Pulse/SAFr-QiT | Working papers, SAFr prediction / consistency | Product authority matrices; institution portal (ORAS) | SReP coexistence and migration | Enterprise SSO; live connectors; retention |

Keep the bottom panels ("Human decision points", "Tested on Thursday", "For Friday"). Add one line to "Human decision points": *supervisory response choice (monitor / act / examine)*. It is in the colleague's workflow and currently appears nowhere in the sprint map.

---

## 5. Suggested order of work

1. ~~Resolve the conflict markers~~ (done in `7dfdc21`).
2. **Relabel the cards in the map:**
   - the P1 cards that overclaim: W2 roll-up, W8 BLOCKED/concern summary, W6 Division Chief;
   - the P2 cards that underclaim: W4, W8 weekly, M1.

   Cost: diagram only.
3. Small code changes that make the remaining P1 claims true, each about half a day with tests:
   - ~~closure → concern history and next review~~ (done: `action.close` requires `nextReviewDate`; closure and reopening append to `Concern.outcomeRecord`, the tickler and the concern's audit);
   - BLOCKED agent state and "AI drafted, not yet reviewed" banner;
   - 4-way disposition written to the concern;
   - `evaluate_overdue` in the embedded loop;
   - delete dead `screens/w*.js`.
4. Authority changes, after BSP confirms the authority matrix:
   - Division Chief identity and implementation owner;
   - verifier ≠ closure authority;
   - request authorisation;
   - explicit supervisory-response decision.
5. Seams for later phases:
   - provenance envelope;
   - threshold-breach → Signal;
   - source importer interface;
   - wire the delivery adapter.
