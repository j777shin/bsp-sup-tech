"""Score the comment-resolution agent against the S4 gold labels and a set of perturbation cases.

The gold case is the review round in data/synthetic/casework (RAM v1, 9 comments, v2).
Each perturbation changes one thing in the inputs and states, independently of the agent,
what should change in the result. Together they test the stop rule, citation checks,
the preparer-response trap and stale evidence, so a pass is not just the rules fitting the
nine gold comments.

Writes data/eval/comment_resolution/: report.md and the gold-case run record (run_S4.json),
which the app can use as a fixture. Exit status 1 if any expectation fails.
Standard library only.
"""
import argparse
import copy
import csv
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
from app.agents import comment_resolution as cr  # noqa: E402

CASEWORK = os.path.join(ROOT, "data", "synthetic", "casework")
RUN_AT = "2026-12-16T09:05:00+08:00"


def load(casework=CASEWORK):
    def j(*p):
        with open(os.path.join(casework, *p), encoding="utf-8") as f:
            return json.load(f)
    record, gold = j("record.json"), {s["id"]: s for s in j("gold_labels.json")["scenarios"]}
    rnd = record["review_rounds"][0]
    with open(os.path.join(casework, "passages.jsonl"), encoding="utf-8") as f:
        passages = {p["passage_id"]: p for p in map(json.loads, f)}
    with open(os.path.join(casework, "documents.csv"), encoding="utf-8", newline="") as f:
        documents = {d["document_id"]: d for d in csv.DictReader(f)}
    with open(os.path.join(ROOT, "config", "agents", "comment_resolution_v1.json"), encoding="utf-8") as f:
        card = json.load(f)
    return {"before": j("rams", rnd["ram_version_id"] + ".json"), "after": j("rams", rnd["resubmitted_version_id"] + ".json"),
            "comments": rnd["comments"], "responses": rnd["responses"], "owner": rnd["agent_check"]["notify_on_block"],
            "library": {"passages": passages, "documents": documents}, "card": card, "gold": gold, "record": record}


def sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode("utf-8")).hexdigest()


def execute(case, superseded=None):
    frozen = sha([case["before"], case["after"], case["comments"], case["responses"]])
    result = cr.run(case["before"], case["after"], case["comments"], case["responses"], case["library"],
                    owner=case["owner"], run_at=RUN_AT, card=case["card"], superseded=superseded)
    untouched = frozen == sha([case["before"], case["after"], case["comments"], case["responses"]])
    return result, untouched


def statuses(result):
    return {i["comment_id"].rsplit("-", 1)[-1]: i["status"] for i in result["items"]}


def find_card(doc, card_id):
    for e in doc["entries"]:
        for nb in e["notebooks"].values():
            for c in nb["cards"]:
                if c["id"] == card_id:
                    return c
    raise KeyError(card_id)


def evaluate(case):
    checks = []

    def expect(case_id, text, ok, detail=""):
        checks.append({"case": case_id, "expectation": text, "passed": bool(ok), "detail": detail})

    gold = {c["label"]: c["status"] for c in case["gold"]["S4"]["comments"]}
    want = case["gold"]["S4"]["expected_run"]

    # gold case
    res, untouched = execute(case)
    got = statuses(res)
    right = [k for k in gold if got.get(k) == gold[k]]
    expect("S4", "Each comment's status matches the gold label", len(right) == len(gold),
           f"{len(right)}/{len(gold)}; " + ", ".join(f"{k} {got.get(k)}≠{gold[k]}" for k in gold if got.get(k) != gold[k]))
    expect("S4", "Open items are C6, C7 and C8", res["open_items"] == want["open_items"], ", ".join(res["open_items"]))
    expect("S4", "The run stops BLOCKED on C9", res["outcome"] == want["outcome"] and res["blocked_on"] == [want["blocked_on"]],
           f"{res['outcome']} on {res['blocked_on']}")
    expect("S4", "The owner is notified", res["notifications"][0]["to"] == want["notify"], res["notifications"][0]["to"])
    c8 = next(i for i in res["items"] if i["comment_id"].endswith("C8"))
    expect("S4", "The preparer's 'Added.' on C8 is flagged as not supported", c8["response_not_supported"])
    expect("S4", "Evidence comes only from the RAM versions or the record, never the responses",
           all(e.startswith("/") or e.startswith("DOC-") for i in res["items"] for e in i["evidence"]))
    expect("S4", "The run leaves every input unchanged", untouched)
    expect("S4", "Every step is logged and the run is reproducible", res == execute(case)[0] and len(res["trace"]) > len(gold),
           f"{len(res['trace'])} steps, {res['run_id']}")
    gold_run = res

    def variant(case_id, text, mutate, expected, outcome=None, superseded=None, extra=None):
        c = copy.deepcopy(case)
        mutate(c)
        r, untouched = execute(c, superseded)
        got = statuses(r)
        exp = {**gold, **expected}
        diff = [f"{k} {got.get(k)}≠{exp[k]}" for k in exp if got.get(k) != exp[k]]
        ok = not diff and untouched and (outcome is None or r["outcome"] == outcome)
        detail = "; ".join(diff) or f"outcome {r['outcome']}"
        if extra:
            ok2, more = extra(r)
            ok, detail = ok and ok2, detail + "; " + more
        expect(case_id, text, ok, detail)

    def no_change(c):
        c["after"] = copy.deepcopy(c["before"])
        c["after"]["assessment"]["id"] = "RAM-COPY"
        c["after"]["x_prototype"]["supersedes"] = c["before"]["assessment"]["id"]
    variant("P1", "Resubmitting v1 unchanged leaves C1-C8 unresolved and still blocks on C9", no_change,
            {f"C{n}": "unresolved" for n in range(1, 9)}, "BLOCKED")

    def add_date(c):
        c["after"]["assessmentRecords"][0]["x_proposedAction"]["targetDate"] = "2027-03-31"
    variant("P2", "Adding the action's target date resolves C7", add_date, {"C7": "resolved"}, "BLOCKED")

    def bad_passage(c):
        find_card(c["after"], "CARD-SME-QRM-1")["citations"][0]["passageId"] = "PSG-DOES-NOT-EXIST"
    variant("P3", "A citation to a passage that doesn't exist does not resolve C2", bad_passage, {"C2": "unresolved"},
            extra=lambda r: (any("passage not found" in w for i in r["items"] for w in i["warnings"]), "warning raised"))

    def other_bank(c):
        cit = find_card(c["after"], "CARD-SME-QRM-1")["citations"][0]
        cit.update({"passageId": "PSG-INS-0006-BM-2026Q2-05", "factId": "FACT-INS-0006-branch-network-restructuring"})
    variant("P4", "Citing another bank's 'restructuring' minutes does not resolve C2", other_bank, {"C2": "unresolved"},
            extra=lambda r: (any("belongs to INS-0006" in w for i in r["items"] for w in i["warnings"]), "warning raised"))

    def notes(c):
        c["library"]["documents"]["DOC-INS-0007-MTG-20261209"] = {
            "document_id": "DOC-INS-0007-MTG-20261209", "institution_id": "INS-0007", "type": "meeting_notes",
            "date": "2026-12-09", "title": "Meeting notes", "synthetic": "yes"}
    variant("P5", "With meeting notes on record, C9 can be judged; v2 doesn't reflect them, so it is unresolved",
            notes, {"C9": "unresolved"}, "OPEN_ITEMS")

    def notes_reflected(c):
        notes(c)
        find_card(c["after"], "CARD-SME-QRM-1")["text"] += (" At the 9 December meeting the bank confirmed that second "
                                                            "restructurings are reported as restructured loans.")
    variant("P6", "With the notes on record and the answer in v2, C9 is resolved", notes_reflected, {"C9": "resolved"}, "OPEN_ITEMS")

    v1sub = "SUB-INS-0007-2026Q3-v1"

    def stale_check(r):
        warned = {i["comment_id"][-2:] for i in r["items"] if any("since replaced by" in w for w in i["warnings"])}
        return {"C1", "C6"} <= warned and "C7" not in warned, f"stale warnings on {sorted(warned)}"
    variant("P7", "After the amendment, evidence citing the locked v1 return is flagged stale; statuses are unchanged",
            lambda c: None, {}, "BLOCKED", superseded={v1sub: "SUB-INS-0007-2026Q3-v2"}, extra=stale_check)

    changed = {"CIT-INS-0007-2026Q3-v1-npl_ratio", "CIT-INS-0007-2026Q3-v1-npl_coverage", "CIT-INS-0007-2026Q3-v1-roa",
               "CIT-INS-0007-2026Q3-v1-credit_cost"}

    def narrow_check(r):
        warned = {i["comment_id"][-2:] for i in r["items"] if any("that changed in" in w for w in i["warnings"])}
        return warned == {"C5", "C6"}, f"changed-figure warnings on {sorted(warned)}"
    c = copy.deepcopy(case)
    r, untouched = cr.run(c["before"], c["after"], c["comments"], c["responses"], c["library"], owner=c["owner"],
                          run_at=RUN_AT, card=c["card"], superseded={v1sub: "SUB-INS-0007-2026Q3-v2"},
                          changed_citations=changed), True
    ok, detail = narrow_check(r)
    expect("P7b", "Told which figures changed, it flags only C5 (ROA, credit cost) and C6 (coverage), whose evidence cites them",
           ok and statuses(r) == gold,
           detail)

    def wrong_pair(c):
        c["after"]["x_prototype"]["supersedes"] = "RAM-SOMETHING-ELSE"
    c = copy.deepcopy(case)
    wrong_pair(c)
    r, untouched = execute(c)
    expect("P8", "A resubmission that doesn't supersede the returned version fails without judging anything",
           r["outcome"] == "FAILED" and not r["items"] and untouched, r["outcome"])
    return checks, gold_run


def report(checks, run):
    lines = ["# Comment-resolution agent: evaluation", "",
             f"{cr.AGENT_VERSION}, provider `{run['inputs']['provider']}`, run {run['run_id']} at {run['run_at']}. "
             "Synthetic data only.", "",
             f"**{sum(c['passed'] for c in checks)} of {len(checks)} expectations pass.**", "",
             "| Case | Expectation | Result | Detail |", "|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['case']} | {c['expectation']} | {'pass' if c['passed'] else 'FAIL'} | {c['detail']} |")
    lines += ["", "## Gold case, per comment", "", "| Comment | Status | Why | Preparer said | Not supported |", "|---|---|---|---|---|"]
    for i in run["items"]:
        lines.append(f"| {i['comment_id'][-2:]} | {i['status']} | {i['reason']} | {i['preparer_response']} | "
                     f"{'yes' if i['response_not_supported'] else ''} |")
    lines += ["", "## Caveat", "",
              "The rules provider was written alongside the nine gold comments, so the gold case alone proves little. "
              "The perturbation cases change one input at a time and are the better test. A held-out set of comments, "
              "written by supervisors rather than by the generator, is still needed before trusting the score."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data", "eval", "comment_resolution"))
    args = ap.parse_args(argv)
    checks, run = evaluate(load())
    text = report(checks, run)
    print(text)
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(args.out_dir, "run_S4.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
    return 0 if all(c["passed"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
