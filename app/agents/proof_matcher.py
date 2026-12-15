"""Proof matcher: judges whether the proof a bank submitted satisfies each obligation of an action.

Stage 05 (card: config/agents/proof_matcher_v1.json). For every obligation it reports adequate,
inadequate, overdue, awaiting or cannot_judge, with the passages behind it. It judges adequacy,
not only timing: a plan "signed by the President" does not meet a requirement for a
Board-approved plan, however early it arrives.

Two layers, as in the comment-resolution agent:

- Platform checks are deterministic: whether proof arrived and when, against the due date;
  whether each proof document exists, belongs to the same bank and has passages; and any
  extension request on record.
- Interpretation is the provider's: reading what a requirement needs (Board approval, an
  independent party, the subject it names) and judging whether the proof's passages show it.
  ``RulesProvider`` is the offline baseline; a model-backed provider can replace it.

Board approval is read from the facts a passage asserts (``approved_by_board``), so a passage
that says the Board has not yet approved something counts against the requirement. The agent
never writes to its inputs and never decides: the verifier does. Standard library only.
"""
import copy
import hashlib
import json
import re

AGENT_ID = "PM"
AGENT_VERSION = "proof-matcher-0.1.0"
STOP = set("""a an the and or of to in on for with by at as is are be it its this that these those from was were has have
had not no any submit provide send give set setting bring within into under all each one their our must shall will
approved approving approve approval board directors resolution signed""".split())
INDEPENDENT = re.compile(r"\b(internal audit|independent|external auditor)\b", re.I)


def stem(w):
    return w.lower()[:5]


def topic_words(text):
    out, seen = [], set()
    for w in re.findall(r"[A-Za-z]+", text):
        low = w.lower()
        if low in STOP or len(low) <= 2 or stem(low) in seen:
            continue
        seen.add(stem(low))
        out.append(low)
    return out


class RulesProvider:
    """Deterministic baseline. Keyword rules only; no network, no model."""

    name = "rules-v1"
    coverage_threshold = 0.5

    def requirement_needs(self, text, requirement_type):
        """What the proof must show. Each need is judged on its own; all formal needs must be met."""
        needs = []
        if re.search(r"\bBoard\b", text) or requirement_type == "board_resolution":
            needs.append({"kind": "board_approval", "text": "Approved, or resolved, by the Board"})
        if requirement_type == "independent_validation" or INDEPENDENT.search(text):
            needs.append({"kind": "independent", "text": "Done by Internal Audit or another independent party"})
        words = topic_words(text)
        needs.append({"kind": "topic", "words": words, "formal": not needs,
                      "text": f"Speaks to the requirement: {', '.join(words)}"})
        return needs

    def judge_topic(self, words, text):
        hay = {stem(w) for w in re.findall(r"[A-Za-z]+", text)}
        covered = [w for w in words if stem(w) in hay]
        return bool(words) and len(covered) / len(words) >= self.coverage_threshold, covered


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()


def run(obligations, proofs, extensions, library, *, institution, as_of, owner, card, approver=None, provider=None):
    """Judge each obligation from its proofs. Inputs are copied; nothing passed in is changed."""
    provider = provider or RulesProvider()
    obligations, proofs, extensions = copy.deepcopy(obligations), copy.deepcopy(proofs), copy.deepcopy(extensions)
    trace = []

    def step(action, **kw):
        trace.append({"step": len(trace) + 1, "action": action, **kw})

    inputs = {"obligations": [o["obligation_id"] for o in obligations], "proofs": [p["proof_id"] for p in proofs],
              "extensions": [e["extension_id"] for e in extensions], "as_of": as_of, "institution": institution,
              "provider": provider.name, "hash": digest({"o": obligations, "p": proofs, "e": extensions})}
    step("load_inputs", obligations=len(obligations), proofs=len(proofs))
    known = {o["obligation_id"] for o in obligations}
    if any(o["institution_id"] != institution for o in obligations) or any(p["obligation_id"] not in known for p in proofs):
        step("stop", reason="The obligations and proofs do not belong to one action at one bank")
        return _record(inputs, as_of, owner, card, trace, [], "FAILED")

    passages, documents, facts = library["passages"], library["documents"], library["facts"]
    items = []
    for o in obligations:
        oid, due = o["obligation_id"], o["due_date"]
        mine = sorted((p for p in proofs if p["obligation_id"] == oid), key=lambda p: p["submitted_at"])
        ext = [e for e in extensions if e["obligation_id"] == oid]
        warnings = [f"Extension {e['extension_id']} asks to move the due date from {e['current_due_date']} to "
                    f"{e['requested_due_date']}; it was requested {e['requested_at'][:10]}"
                    + (", after the due date" if e["requested_at"][:10] > due else "")
                    + (f". It routes to {approver['name']}, who authorised the action." if approver else ".")
                    for e in ext]
        step("check_timing", obligation=oid, due=due, proofs=[p["proof_id"] for p in mine])
        if not mine:
            late = as_of[:10] > due
            status = "overdue" if late else "awaiting"
            reason = (f"No proof by the due date {due}." if late else f"No proof yet; due {due}.")
            items.append(_item(o, status, reason, [], [], [], warnings))
            step("judged", obligation=oid, status=status)
            continue
        proof = mine[-1]
        if proof["submitted_at"][:10] > due:
            warnings.append(f"Submitted {proof['submitted_at'][:10]}, after the due date {due}.")
        psgs, problem = [], None
        for did in proof["documents"]:
            doc = documents.get(did)
            if not doc:
                problem = f"Document {did} is not in the record."
            elif doc["institution_id"] != institution:
                problem = f"Document {did} belongs to another bank."
            else:
                psgs += [p for p in passages.values() if p["document_id"] == did]
        step("resolve_documents", obligation=oid, proof=proof["proof_id"], passages=[p["passage_id"] for p in psgs],
             problem=problem)
        if problem or not psgs:
            items.append(_item(o, "cannot_judge", problem or "The proof has no readable passages.", [],
                               [], [proof["proof_id"]], warnings))
            step("judged", obligation=oid, status="cannot_judge")
            continue
        titles = " ".join(documents[d]["title"] for d in proof["documents"])
        checks, evidence, failing = [], set(), set()
        for need in provider.requirement_needs(o["text"], o["requirement_type"]):
            if need["kind"] == "board_approval":
                yes = [p["passage_id"] for p in psgs if any(facts.get(f, {}).get("approved_by_board") is True for f in p["asserts"])]
                no = [p["passage_id"] for p in psgs if any(facts.get(f, {}).get("approved_by_board") is False for f in p["asserts"])]
                met = bool(yes) and not no
                why = (f"{', '.join(no)} says the Board has not approved it." if no else
                       f"{', '.join(yes)} records Board approval." if yes else "No passage records Board approval.")
                (evidence.update(yes) if met else failing.update(no))
                checks.append({"need": need["text"], "met": met, "why": why, "passages": no or yes, "formal": True})
            elif need["kind"] == "independent":
                yes = [p["passage_id"] for p in psgs if INDEPENDENT.search(p["text"])]
                (evidence.update(yes) if yes else None)
                checks.append({"need": need["text"], "met": bool(yes), "passages": yes, "formal": True,
                               "why": f"{', '.join(yes)} names an independent party." if yes else "No passage names an independent party."})
            else:
                met, covered = provider.judge_topic(need["words"], titles + " " + " ".join(p["text"] for p in psgs))
                scored = [(len(provider.judge_topic(need["words"], p["text"])[1]), p["passage_id"]) for p in psgs]
                best = max((n for n, _ in scored), default=0)
                top = [pid for n, pid in scored if n and n == best]
                if met or need["formal"]:
                    evidence.update(top)
                checks.append({"need": need["text"], "met": met, "passages": top, "formal": need["formal"],
                               "why": f"{len(covered)} of {len(need['words'])} key words appear: {', '.join(covered) or 'none'}."})
                if not met and not need["formal"]:
                    warnings.append(f"Few of the requirement's key words appear in the proof ({len(covered)} of "
                                    f"{len(need['words'])}). Check that it covers {', '.join(w for w in need['words'] if w not in covered)}.")
        step("judge_needs", obligation=oid, checks=[{"need": c["need"], "met": c["met"]} for c in checks])
        unmet = [c for c in checks if c["formal"] and not c["met"]]
        if unmet:
            items.append(_item(o, "inadequate", " ".join(c["why"] for c in unmet),
                               checks, sorted(failing) or sorted({p for c in unmet for p in c["passages"]}),
                               [proof["proof_id"]], warnings))
        else:
            items.append(_item(o, "adequate", " ".join(c["why"] for c in checks if c["formal"]), checks, sorted(evidence),
                               [proof["proof_id"]], warnings))
        step("judged", obligation=oid, status=items[-1]["status"])

    statuses = {i["status"] for i in items}
    outcome = ("BLOCKED" if "cannot_judge" in statuses else "GAPS" if statuses & {"inadequate", "overdue"}
               else "AWAITING" if "awaiting" in statuses else "ALL_ADEQUATE")
    step("finish", outcome=outcome)
    return _record(inputs, as_of, owner, card, trace, items, outcome)


def _item(o, status, reason, checks, evidence, proofs, warnings):
    return {"obligation_id": o["obligation_id"], "status": status, "reason": reason, "checks": checks,
            "evidence": list(evidence), "proofs": list(proofs), "warnings": list(warnings)}


def _record(inputs, run_at, owner, card, trace, items, outcome):
    record = {"agent": AGENT_ID, "agent_version": AGENT_VERSION, "card": card["version"], "autonomy": card["autonomy"],
              "run_at": run_at, "inputs": inputs, "outcome": outcome, "items": items, "trace": trace,
              "notifications": [{"to": owner, "outcome": outcome,
                                 "obligations": [i["obligation_id"] for i in items if i["status"] != "adequate"]}],
              "decides_nothing": "The verifier decides each obligation; this run only reports."}
    record["run_id"] = "RUN-PM-" + digest({k: record[k] for k in ("inputs", "run_at", "items", "outcome")})[:12]
    return record
