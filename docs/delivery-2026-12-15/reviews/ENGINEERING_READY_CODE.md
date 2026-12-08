# Independent code review — engineering-ready increment

Base: `1ed44b4e1d1d1766528e46fa68802a77b2d94bc7`. Initial candidate: `b845875179bd24f2568c64c769ef420445e80e7f`. Read-only specialist review used exact Git objects and disposable databases; no product files, live services or existing databases were changed.

Two P2 findings were independently reproduced:

1. Different past-due management definitions were compared across quarters. Q2 corrected to >90days while Q3 remained >30days still returned12.00% versus7.78%, change4.22pp. Repair07a7baa preserves current values but suppresses incompatible previous/change and exposes both definitions and the reason.
2. Duplicate JSON fields silently selected the last value: duplicate assets150/999 returned999.00. Repairfd59b5c rejects duplicate keys as source-review-required, with no fallback or newly prepared follow-up.

Independent bounded recheck at **`fd59b5c199ccb25f06e987522851662c86344cb9`** confirmed both resolved. Current12.00% remains; previous/change are null for incompatible definitions; API and rendered HTML show the warning and both definitions. Other comparable changes30.00/-0.80 remain. Prior drafts become stale. Duplicate fields yield unavailable/sourceReviewRequired/no metrics, preserve historical source versions and reject new saves/reviews without authority records. **10 NBFI tests passed in11.026s; JavaScript syntax passed. No material finding remained open within this scope.**

Earlier initial-candidate checks passed29 focused tests in34.645s, loaded all 21 workspaces and confirmed the bank population20/medianNPL4.05%. NBFI had no bank observations, evaluations, rules, assessments, findings, actions or RAM applications. Original bank fixture and published Power BI data were unchanged. Main827adcb action/closure and HTTP-origin handlers remained AST-identical.

Final static delta confirmation at **81ed3d21ec438d14c9278c9dc4d5a72d2b596ebb**: only product change afterfd59 was the NBFI inquiry term pastDue→redemption. Redemption occurs in both exact source definitions and matches the lexical tokenizer. Other changes strengthen UI count assertions. NBFI backend unchanged; both P2 conclusions remain valid. Lead's subsequent62de5e7 changes only contained report scrolling and NBFI card layout; actual browser validation and CI are separate evidence.

Not performed by this code reviewer: browser automation, live Azure/Power BI requests, deployment or supervisory/domain acceptance. Bounded review supports engineering review subject to final candidate CI and lead verification; it is not formal Copilot or product approval.

## Bank-request context finding and recheck

A subsequent bounded check on1af43e8 found a third P2: after a full-portfolio user navigated from NBFI to global bank analytics, the displayed bank facts were valid but CSV and Power BI still inherited the NBFI route institution. Both endpoints correctly rejected that context. Root reproduced local workspace200/20bank rows with both actions422 NOT_APPLICABLE. This was an integration defect, not an authorization bypass.

Independent static recheck **69604bee657dacfe73d724eee1df7f5eb0e2eb1d** confirms resolved: both request anchors use the explicit selected bank or the server-authorized bank analytical detail. Backend NBFI rejection, role/token and bank action/RAM controls are byte-identical. New regression covers actual NBFI navigation, fullCSV20/noNBFI, selectedCSV1, mock report requestINS-0007 and direct NBFI rejection. Lead separately ran7 focused browser tests (45.3s) and actual8851 NBFI→bankCSV20→authenticated report successfully. The independent recheck was static; it did not claim those lead executions.
