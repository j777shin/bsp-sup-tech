"""Score the proof matcher against the S5 and S1 gold labels and a set of perturbation cases.

S5 is INS-0005's directive (ACT-0001): four obligations, three proofs and a late extension
request, as the record stands at the demo date. S1 is the simulated response of INS-0007 to
the directive issued in the app, using the three requirement types the simulated bank
answers; S8 is the simulated response of INS-0008 to the drafted directive (ACT-0002), once
authorised. The simulated bank answers at once, on the issue day. Each perturbation changes one input and states, independently of the agent, what
should change, so a pass is not just the rules fitting the gold cases.

Writes data/eval/proof_matcher/: report.md and the S5 run record (run_S5.json).
Exit status 1 if any expectation fails. Standard library only.
"""
import argparse
import copy
import csv
import datetime as dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
from app.agents import proof_matcher as pm  # noqa: E402

CASEWORK = os.path.join(ROOT, "data", "synthetic", "casework")
ANTONIO = {"id": "U-ANTONIO", "name": "Antonio"}


def add_working_days(day, n):
    d = dt.date.fromisoformat(day)
    while n:
        d += dt.timedelta(days=1)
        n -= d.weekday() < 5
    return d.isoformat()


def load(casework=CASEWORK):
    def j(name):
        with open(os.path.join(casework, name), encoding="utf-8") as f:
            return json.load(f)
    record = j("record.json")
    with open(os.path.join(casework, "passages.jsonl"), encoding="utf-8") as f:
        passages = {p["passage_id"]: p for p in map(json.loads, f)}
    with open(os.path.join(casework, "documents.csv"), encoding="utf-8", newline="") as f:
        documents = {d["document_id"]: d for d in csv.DictReader(f)}
    with open(os.path.join(ROOT, "config", "agents", "proof_matcher_v1.json"), encoding="utf-8") as f:
        card = json.load(f)
    return {"record": record, "gold": {s["id"]: s for s in j("gold_labels.json")["scenarios"]},
            "sim": j("sim_institution_responses.json"), "card": card,
            "library": {"passages": passages, "documents": documents, "facts": {x["fact_id"]: x for x in j("facts.json")}}}


def sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode("utf-8")).hexdigest()


def s5_inputs(data):
    rec = data["record"]
    obligations = [o for o in rec["obligations"] if o["action_id"] == "ACT-0001"]
    oids = {o["obligation_id"] for o in obligations}
    return (obligations, [copy.deepcopy(p) for p in rec["proofs"] if p["obligation_id"] in oids],
            [copy.deepcopy(e) for e in rec["extension_requests"] if e["obligation_id"] in oids])


def match(data, obligations, proofs, extensions, as_of, library=None, institution="INS-0005"):
    return pm.run(obligations, proofs, extensions, library or data["library"], institution=institution, as_of=as_of,
                  owner="U-LARA", card=data["card"], approver=ANTONIO)


def by_id(result):
    return {i["obligation_id"]: i for i in result["items"]}


S1_TEXTS = {"board_resolution": "Submit a Board resolution setting monthly committee oversight of the restructuring programme.",
            "monitoring_report": "Submit the re-default monitoring report on restructured accounts.",
            "policy_update": "Submit the revised restructuring policy, approved by the Board."}


def s1_inputs(data, issue_day="2026-12-16", scenario="S1", texts=None):
    """The directive drafted in the app: one requirement per type the simulated bank answers."""
    texts = texts or S1_TEXTS
    days = {"board_resolution": 20, "monitoring_report": 20, "policy_update": 30}
    obligations, proofs = [], []
    for n, r in enumerate((r for r in data["sim"] if r["scenario"] == scenario), start=1):
        oid = f"OBL-{scenario}-{n}"
        obligations.append({"obligation_id": oid, "institution_id": r["institution_id"], "requirement_type": r["requirement_type"],
                            "text": texts[r["requirement_type"]], "due_date": add_working_days(issue_day, days[r["requirement_type"]])})
        proofs.append({"proof_id": f"PRF-{scenario}-{n}", "obligation_id": oid, "documents": r["documents"],
                       "submitted_at": issue_day + "T09:00:00+08:00"})
    return obligations, proofs


def evaluate(data):
    checks = []

    def expect(case_id, text, ok, detail=""):
        checks.append({"case": case_id, "expectation": text, "passed": bool(ok), "detail": detail})

    clock = data["record"]["demo_clock"]
    gold = data["gold"]["S5"]["obligations"]
    obligations, proofs, extensions = s5_inputs(data)
    frozen = sha([obligations, proofs, extensions])
    gold_run = match(data, obligations, proofs, extensions, clock)
    got = by_id(gold_run)
    expect("S5", "Each obligation's status matches the gold label", all(got[k]["status"] == v["status"] for k, v in gold.items()),
           "; ".join(f"{k} {got[k]['status']}" for k in sorted(got)))
    expect("S5", "Each status cites the gold evidence passages",
           all(got[k]["evidence"] == v.get("evidence", []) for k, v in gold.items()),
           "; ".join(f"{k} {got[k]['evidence']}" for k in sorted(got)))
    ext = " ".join(got["OBL-0004"]["warnings"])
    expect("S5", "The late extension request is flagged and routed to the directive's approver",
           "after the due date" in ext and "Antonio" in ext, ext)
    expect("S5", "The run reports gaps and notifies the owner of OBL-0003 and OBL-0004",
           gold_run["outcome"] == "GAPS" and gold_run["notifications"][0]["obligations"] == ["OBL-0003", "OBL-0004"],
           gold_run["outcome"])
    expect("S5", "The inputs are unchanged", frozen == sha([obligations, proofs, extensions]))

    s1_obl, s1_proofs = s1_inputs(data)
    last = max(p["submitted_at"] for p in s1_proofs)
    s1 = match(data, s1_obl, s1_proofs, [], last, institution="INS-0007")
    expect("S1", "Every simulated response is adequate, as sim_institution_responses.json expects",
           [i["status"] for i in s1["items"]] == [r["expected_adequacy"] for r in data["sim"] if r["scenario"] == "S1"]
           and s1["outcome"] == "ALL_ADEQUATE",
           ", ".join(i["status"] for i in s1["items"]))
    expect("S1", "Every response lands on or before its due date",
           all(p["submitted_at"][:10] <= o["due_date"] for o, p in zip(s1_obl, s1_proofs)),
           ", ".join(f"{p['submitted_at'][:10]} vs {o['due_date']}" for o, p in zip(s1_obl, s1_proofs)))
    early = match(data, s1_obl, [], [], "2026-12-16T09:00:00+08:00", institution="INS-0007")
    expect("S1", "Before any proof arrives, nothing is overdue on the issue day",
           early["outcome"] == "AWAITING" and {i["status"] for i in early["items"]} == {"awaiting"}, early["outcome"])

    s8_obl, s8_proofs = s1_inputs(data, scenario="S8", texts={
        "board_resolution": "Submit a Board resolution setting sector concentration limits.",
        "monitoring_report": "Submit the first quarterly concentration report noted by the Board."})
    s8 = match(data, s8_obl, s8_proofs, [], max(p["submitted_at"] for p in s8_proofs), institution="INS-0008")
    expect("S8", "Both simulated answers to the drafted directive (ACT-0002) are adequate",
           len(s8["items"]) == 2 and s8["outcome"] == "ALL_ADEQUATE", ", ".join(i["status"] for i in s8["items"]))

    # perturbations: one change each
    lib = copy.deepcopy(data["library"])
    lib["facts"]["FACT-INS-0005-plan-not-board-approved"]["approved_by_board"] = True
    r = by_id(match(data, obligations, proofs, extensions, clock, library=lib))
    expect("Q1", "If the plan records Board approval, OBL-0003 becomes adequate", r["OBL-0003"]["status"] == "adequate",
           r["OBL-0003"]["status"])

    late = copy.deepcopy(proofs)
    late[0]["submitted_at"] = "2026-10-26T15:20:00+08:00"
    r = by_id(match(data, obligations, late, extensions, clock))
    expect("Q2", "Late proof is still judged on its content: OBL-0001 stays adequate, with a late warning",
           r["OBL-0001"]["status"] == "adequate" and any("after the due date" in w for w in r["OBL-0001"]["warnings"]),
           "; ".join(r["OBL-0001"]["warnings"]))

    wrong = copy.deepcopy(proofs)
    wrong[0]["documents"] = ["DOC-INS-0007-SIM-BOARD-RESOLUTION"]
    res = match(data, obligations, wrong, extensions, clock)
    expect("Q3", "Proof from another bank's document cannot be judged and blocks the run",
           by_id(res)["OBL-0001"]["status"] == "cannot_judge" and res["outcome"] == "BLOCKED", res["outcome"])

    missing = copy.deepcopy(proofs)
    missing[1]["documents"] = ["DOC-INS-0005-PRF-9999"]
    r = by_id(match(data, obligations, missing, extensions, clock))
    expect("Q4", "A proof document missing from the record cannot be judged", r["OBL-0002"]["status"] == "cannot_judge",
           r["OBL-0002"]["reason"])

    r = by_id(match(data, obligations, proofs, [], "2026-12-10T09:00:00+08:00"))
    expect("Q5", "Before its due date, OBL-0004 is awaiting, not overdue", r["OBL-0004"]["status"] == "awaiting",
           r["OBL-0004"]["status"])

    lib = copy.deepcopy(data["library"])
    lib["documents"]["DOC-Q6"] = {"document_id": "DOC-Q6", "institution_id": "INS-0005", "title": "Validation report"}
    lib["passages"]["PSG-Q6-01"] = {"passage_id": "PSG-Q6-01", "document_id": "DOC-Q6", "asserts": [],
                                    "text": "Internal Audit validated that the plan is being implemented as approved."}
    lib["passages"]["PSG-Q6B-01"] = {"passage_id": "PSG-Q6B-01", "document_id": "DOC-Q6B", "asserts": [],
                                     "text": "Management confirms that the plan is being implemented."}
    lib["documents"]["DOC-Q6B"] = {"document_id": "DOC-Q6B", "institution_id": "INS-0005", "title": "Management memo"}
    for doc, want in (("DOC-Q6", "adequate"), ("DOC-Q6B", "inadequate")):
        extra = proofs + [{"proof_id": "PRF-Q6", "obligation_id": "OBL-0004", "documents": [doc],
                           "submitted_at": "2026-12-10T15:20:00+08:00"}]
        r = by_id(match(data, obligations, extra, [], clock, library=lib))
        expect("Q6", f"Validation by {'Internal Audit' if want == 'adequate' else 'management'} is {want}",
               r["OBL-0004"]["status"] == want, r["OBL-0004"]["reason"])

    swap = copy.deepcopy(proofs)
    swap[0]["documents"] = ["DOC-INS-0005-BM-2026Q2"]  # ordinary Board minutes: no passage records the limit's approval
    r = by_id(match(data, obligations, swap, extensions, clock))
    expect("Q7", "Proof with no passage recording Board approval does not meet a Board requirement",
           r["OBL-0001"]["status"] == "inadequate", r["OBL-0001"]["reason"])

    other = copy.deepcopy(obligations)
    other[0]["institution_id"] = "INS-0007"
    res = match(data, other, proofs, extensions, clock)
    expect("Q8", "Obligations from two banks fail the run", res["outcome"] == "FAILED", res["outcome"])
    return checks, gold_run


def report(checks, run):
    lines = ["# Proof matcher: evaluation", "",
             f"{pm.AGENT_VERSION}, provider `{run['inputs']['provider']}`, run {run['run_id']} as of {run['run_at']}. "
             "Synthetic data only.", "",
             f"**{sum(c['passed'] for c in checks)} of {len(checks)} expectations pass.**", "",
             "| Case | Expectation | Result | Detail |", "|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['case']} | {c['expectation']} | {'pass' if c['passed'] else 'FAIL'} | {c['detail']} |")
    lines += ["", "## S5, per obligation", "", "| Obligation | Status | Why | Evidence |", "|---|---|---|---|"]
    for i in run["items"]:
        lines.append(f"| {i['obligation_id']} | {i['status']} | {i['reason']} | {', '.join(i['evidence'])} |")
    lines += ["", "## Caveat", "",
              "The rules provider reads Board approval from the facts the generator planted with each passage. A model-backed "
              "provider would have to read it from the text, which is the harder test; the perturbations check the rules, "
              "not that reading. Topic coverage is a warning unless it is the requirement's only test."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data", "eval", "proof_matcher"))
    args = ap.parse_args(argv)
    checks, run = evaluate(load())
    text = report(checks, run)
    print(text)
    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(args.out_dir, "run_S5.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(run, indent=1, ensure_ascii=False) + "\n")
    return 0 if all(c["passed"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
