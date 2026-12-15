# Agents

## Comment-resolution agent (`comment_resolution.py`)

The agent the Day 2 room chose. At stage 03, after a reviewer returns a RAM version with comments and the preparer resubmits, it checks the new version against each comment. Its card is `config/agents/comment_resolution_v1.json`: job, owner, limits, stop conditions and fallback.

**What it returns.** For each comment, one of `resolved`, `partly_resolved`, `unresolved` or `cannot_judge`, with the asks it read from the comment, which were met, and the RAM paths or documents that show it. The run's outcome is one of:

- `ALL_RESOLVED`: every comment is resolved.
- `OPEN_ITEMS`: some comments are open; they are listed.
- `BLOCKED`: at least one comment can't be judged from the record. The owner is notified with the list.
- `FAILED`: the two versions aren't a returned version and its resubmission.

Every run carries a step-by-step trace and input hashes. It never decides anything: the reviewer does.

**How it judges.** Two layers:

- **Platform checks** are deterministic code:
  - finding each comment's anchor in both versions, and the related paths a reply may change (for example, a rating and its narrative);
  - diffing them;
  - checking every new citation. A passage citation counts only if the passage exists, asserts the cited fact, and belongs to the same bank.
- **Interpretation** goes through a provider with two methods: `extract_asks(text)` and `judge_narrative(topic, new_text)`. `RulesProvider` is the offline baseline: keyword rules for asks, and word coverage for narrative. A model-backed provider (for example Azure OpenAI, as in the main prototype's `ai_provider.py`) can replace it without changing the checks or the scoring.

**Across rounds and amended returns.** Two optional inputs:
- `changed_citations` is a list of citation ids whose figure differs in the amended return. With it, the agent warns only where a finding's evidence cites a changed figure ("Cites a figure from … that changed in …"). Without it, the agent warns wherever a citation points to a replaced return.
- `earlier` holds the earlier versions of the same assessment. A comment carried over from round 1 is judged against the version it was written on (v1), not against the version just returned (v2). The run records their hashes under `inputs.earlier`.

The asks reader also understands more verbs: use, refresh, describe, discuss, note, mention, clarify, expand, quantify, assess, set, replace, link and justify. Round 2's new comment C10 needed "use".

**Limits it keeps.**
- It doesn't change its inputs, and the evaluation checks this.
- It doesn't take the preparer's response as evidence. It flags a response that claims a fix the versions don't show.
- When a comment depends on a meeting or call, the record must hold notes for that bank before the agent judges it. Without them it stops with BLOCKED.

## Proof matcher (`proof_matcher.py`)

At stage 05, after an action is issued and the bank submits proof, it judges each obligation from the proof on record. Its card is `config/agents/proof_matcher_v1.json`. It judges adequacy, not only timing: a remediation plan signed by the President does not meet a requirement for a Board-approved plan, however early it arrives.

**What it returns.** For each obligation, one of `adequate`, `inadequate`, `overdue` (no proof and the due date has passed), `awaiting` (no proof yet, not due) or `cannot_judge`, with the needs it read from the requirement, which were met, the passages behind the status, and warnings. The run's outcome is one of:

- `ALL_ADEQUATE`: every obligation has adequate proof.
- `GAPS`: some proof is inadequate or some obligation is overdue.
- `AWAITING`: nothing is inadequate, but some proof has not arrived.
- `BLOCKED`: some proof can't be read, or a document belongs to another bank.
- `FAILED`: the obligations and proofs don't belong to one action at one bank.

Like the comment-resolution agent, it keeps a trace and input hashes, notifies the owner of the obligations that are not adequate, and decides nothing: the verifier does.

**How it judges.**
- **Platform checks:** whether proof arrived and when, against the due date; whether each document exists, belongs to the bank and has passages; any extension request on record. A late proof is still judged on its content, with a warning. An extension request is flagged, with whether it came after the due date and who decides it.
- **Interpretation**, through `RulesProvider`: the needs a requirement states. "Board" in the text, or a board-resolution requirement, needs a passage recording Board approval; a passage saying the Board has not approved counts against it. Independent validation needs a passage naming Internal Audit or another independent party. Every requirement is also checked for its subject words. That check decides only when there is no formal need; otherwise low coverage is a warning.

**Caveat.** Board approval is read from the facts the generator planted with each passage (`facts.json`, `approved_by_board`). A model-backed provider would have to read it from the text, which is the harder test.

## Evaluation

```bash
python3 tools/eval/eval_comment_resolution.py
```

This scores the agent against the S4 gold labels in `data/synthetic/casework`, plus nine perturbation cases. Each case changes one input and states what should change:

| Case | Input change | What should happen |
|---|---|---|
| P1 | v1 resubmitted unchanged | Every comment is unresolved, and the run still blocks on C9 |
| P2 | A target date added | C7 is resolved |
| P3 | A citation to a missing passage | C2 is not resolved |
| P4 | A citation to another bank's minutes | C2 is not resolved |
| P5 | Meeting notes on record | C9 can be judged |
| P6 | Meeting notes on record, and v2 answers C9 | C9 is resolved |
| P7 | After the S2 amendment | Evidence citing the locked v1 return is flagged stale |
| P7b | After the amendment, with the list of figures that changed | Only C5 (ROA, credit cost) and C6 (coverage) are flagged, because their evidence cites a changed figure |
| P8 | A version pair that doesn't match | The run fails |

The results go to `data/eval/comment_resolution/`: `report.md`, plus `run_S4.json`, the gold-case run record, ready for the app to use as a fixture.

### Proof matcher

```bash
python3 tools/eval/eval_proof_matcher.py
```

This scores the proof matcher against the S5 gold labels (INS-0005's four obligations), the three S1 simulated responses (each expected adequate and on time when the action is issued on 16 Dec 2026), and eight perturbations, Q1 to Q8: Board approval recorded, late proof, another bank's document, a missing document, before the due date, validation by Internal Audit or by management, no Board passage, and obligations from two banks. The results go to `data/eval/proof_matcher/`: `report.md` and `run_S5.json`. All 17 expectations pass.

### Comment-resolution caveat

**Caveat.** The rules were written alongside the nine gold comments, so the gold case alone proves little. The perturbations and the unit tests with other wordings are the better test. A held-out set of comments written by supervisors is still needed.

```bash
python3 -m unittest discover -s app/agents -t .
```

Standard library only; output is identical under Python 3.9 and 3.13.
