# Proof matcher: evaluation

proof-matcher-0.1.0, provider `rules-v1`, run RUN-PM-dad2a531423d as of 2026-12-16T09:00:00+08:00. Synthetic data only.

**18 of 18 expectations pass.**

| Case | Expectation | Result | Detail |
|---|---|---|---|
| S5 | Each obligation's status matches the gold label | pass | OBL-0001 adequate; OBL-0002 adequate; OBL-0003 inadequate; OBL-0004 overdue |
| S5 | Each status cites the gold evidence passages | pass | OBL-0001 ['PSG-INS-0005-PRF-0001-01']; OBL-0002 ['PSG-INS-0005-PRF-0002-01', 'PSG-INS-0005-PRF-0002-02']; OBL-0003 ['PSG-INS-0005-PRF-0003-02']; OBL-0004 [] |
| S5 | The late extension request is flagged and routed to the directive's approver | pass | Extension EXT-0001 asks to move the due date from 2026-12-11 to 2027-02-26; it was requested 2026-12-14, after the due date. It routes to Antonio, who authorised the action. |
| S5 | The run reports gaps and notifies the owner of OBL-0003 and OBL-0004 | pass | GAPS |
| S5 | The inputs are unchanged | pass |  |
| S1 | Every simulated response is adequate, as sim_institution_responses.json expects | pass | adequate, adequate, adequate |
| S1 | Every response lands on or before its due date | pass | 2026-12-16 vs 2027-01-13, 2026-12-16 vs 2027-01-27, 2026-12-16 vs 2027-01-13 |
| S1 | Before any proof arrives, nothing is overdue on the issue day | pass | AWAITING |
| S8 | Both simulated answers to the drafted directive (ACT-0002) are adequate | pass | adequate, adequate |
| Q1 | If the plan records Board approval, OBL-0003 becomes adequate | pass | adequate |
| Q2 | Late proof is still judged on its content: OBL-0001 stays adequate, with a late warning | pass | Submitted 2026-10-26, after the due date 2026-10-23. |
| Q3 | Proof from another bank's document cannot be judged and blocks the run | pass | BLOCKED |
| Q4 | A proof document missing from the record cannot be judged | pass | Document DOC-INS-0005-PRF-9999 is not in the record. |
| Q5 | Before its due date, OBL-0004 is awaiting, not overdue | pass | awaiting |
| Q6 | Validation by Internal Audit is adequate | pass | PSG-Q6-01 names an independent party. |
| Q6 | Validation by management is inadequate | pass | No passage names an independent party. |
| Q7 | Proof with no passage recording Board approval does not meet a Board requirement | pass | No passage records Board approval. |
| Q8 | Obligations from two banks fail the run | pass | FAILED |

## S5, per obligation

| Obligation | Status | Why | Evidence |
|---|---|---|---|
| OBL-0001 | adequate | PSG-INS-0005-PRF-0001-01 records Board approval. | PSG-INS-0005-PRF-0001-01 |
| OBL-0002 | adequate | PSG-INS-0005-PRF-0002-02 records Board approval. | PSG-INS-0005-PRF-0002-01, PSG-INS-0005-PRF-0002-02 |
| OBL-0003 | inadequate | PSG-INS-0005-PRF-0003-02 says the Board has not approved it. | PSG-INS-0005-PRF-0003-02 |
| OBL-0004 | overdue | No proof by the due date 2026-12-11. |  |

## Caveat

The rules provider reads Board approval from the facts the generator planted with each passage. A model-backed provider would have to read it from the text, which is the harder test; the perturbations check the rules, not that reading. Topic coverage is a warning unless it is the requirement's only test.
