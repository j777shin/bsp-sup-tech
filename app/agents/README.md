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

**Caveat.** The rules were written alongside the nine gold comments, so the gold case alone proves little. The perturbations and the unit tests with other wordings are the better test. A held-out set of comments written by supervisors is still needed.

```bash
python3 -m unittest discover -s app/agents -t .
```

Standard library only; output is identical under Python 3.9 and 3.13.
