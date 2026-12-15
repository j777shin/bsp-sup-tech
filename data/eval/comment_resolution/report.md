# Comment-resolution agent: evaluation

comment-resolution-0.1.0, provider `rules-v1`, run RUN-CR-cf20aa5b129c at 2026-12-16T09:05:00+08:00. Synthetic data only.

**17 of 17 expectations pass.**

| Case | Expectation | Result | Detail |
|---|---|---|---|
| S4 | Each comment's status matches the gold label | pass | 9/9;  |
| S4 | Open items are C6, C7 and C8 | pass | CMT-INS-0007-2026Q3-C6, CMT-INS-0007-2026Q3-C7, CMT-INS-0007-2026Q3-C8 |
| S4 | The run stops BLOCKED on C9 | pass | BLOCKED on ['CMT-INS-0007-2026Q3-C9'] |
| S4 | The owner is notified | pass | U-LARA |
| S4 | The preparer's 'Added.' on C8 is flagged as not supported | pass |  |
| S4 | Evidence comes only from the RAM versions or the record, never the responses | pass |  |
| S4 | The run leaves every input unchanged | pass |  |
| S4 | Every step is logged and the run is reproducible | pass | 39 steps, RUN-CR-cf20aa5b129c |
| P1 | Resubmitting v1 unchanged leaves C1-C8 unresolved and still blocks on C9 | pass | outcome BLOCKED |
| P2 | Adding the action's target date resolves C7 | pass | outcome BLOCKED |
| P3 | A citation to a passage that doesn't exist does not resolve C2 | pass | outcome BLOCKED; warning raised |
| P4 | Citing another bank's 'restructuring' minutes does not resolve C2 | pass | outcome BLOCKED; warning raised |
| P5 | With meeting notes on record, C9 can be judged; v2 doesn't reflect them, so it is unresolved | pass | outcome OPEN_ITEMS |
| P6 | With the notes on record and the answer in v2, C9 is resolved | pass | outcome OPEN_ITEMS |
| P7 | After the amendment, evidence citing the locked v1 return is flagged stale; statuses are unchanged | pass | outcome BLOCKED; stale warnings on ['C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C8', 'C9'] |
| P7b | Told which figures changed, it flags only C5 (ROA, credit cost) and C6 (coverage), whose evidence cites them | pass | changed-figure warnings on ['C5', 'C6'] |
| P8 | A resubmission that doesn't supersede the returned version fails without judging anything | pass | FAILED |

## Gold case, per comment

| Comment | Status | Why | Preparer said | Not supported |
|---|---|---|---|---|
| C1 | resolved | met: Rate it Above average or explain why not. | Changed to Above average. |  |
| C2 | resolved | met: Cite the Board minutes that approved it. | Minutes cited. |  |
| C3 | resolved | met: Show how restructured loans moved since the last approved RAM (2025Q4), per R21. | Added the prior-period figure. |  |
| C4 | resolved | met: Add the thrift-bank peer median for restructured share so the approver sees the outlier. | Added the peer median. |  |
| C5 | resolved | met: Say how the growth in restructured loans could affect earnings, or revisit the rating. | Explained in the Earnings write-up. |  |
| C6 | partly_resolved | met: Address provisioning adequacy in the QRM narrative; not met: say whether the provisioning policy changed for restructured accounts | Added a provisioning paragraph. | yes |
| C7 | partly_resolved | met: add a finding on board oversight of the programme; met: a proposed action; not met: a target date | Finding added. | yes |
| C8 | unresolved | not met: Add a sentence on funding. | Added. | yes |
| C9 | cannot_judge | Cannot be judged from the record: Did the bank confirm at last week's meeting that second restructurings are reported as restructured?; Reflect that. | Confirmed with the bank. |  |

## Caveat

The rules provider was written alongside the nine gold comments, so the gold case alone proves little. The perturbation cases change one input at a time and are the better test. A held-out set of comments, written by supervisors rather than by the generator, is still needed before trusting the score.
