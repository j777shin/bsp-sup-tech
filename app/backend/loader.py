"""Load the synthetic fixtures into a fresh supervisory record.

Reads data/synthetic/frp and data/synthetic/casework as they are committed. Returns, RAM
versions, documents and passages go in as immutable records. The casework event log becomes
the first part of the append-only audit log (source 'seed'), so the stage tracker and the
audit view show the history before the demo. The record's time starts at the casework's clock.
"""
import csv
import json
import os

from .core import Store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FRP = os.path.join(ROOT, "data", "synthetic", "frp")
CASEWORK = os.path.join(ROOT, "data", "synthetic", "casework")

RECORD_KINDS = {"assessments": ("Assessment", "assessment_id"), "concerns": ("Concern", "concern_id"),
                "requests": ("Request", "request_id"), "replies": ("Reply", "reply_id"),
                "review_rounds": ("ReviewRound", "round_id"), "actions": ("Action", "action_id"),
                "obligations": ("Obligation", "obligation_id"), "proofs": ("Proof", "proof_id"),
                "extension_requests": ("ExtensionRequest", "extension_id")}


def _csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _settle_seed_assessments(store):
    """Approved seed assessments name their approved version, as the app's approval does."""
    for asm in store.list("Assessment"):
        if asm["status"] == "approved" and "approved_version_id" not in asm:
            vid = [v for v in asm["versions"] if v["status"] == "approved"][-1]["version_id"]
            store.save("Assessment", asm["id"], {**asm, "approved_version_id": vid}, asm["revision"])


def _settle_draft_action(store, act):
    """A seed action still in draft: the terms the drafter wrote, resting on the approved RAM's finding."""
    concern = store.get("Concern", act["concern_id"])
    asm = store.get("Assessment", act["basis_assessment_id"])
    ram = store.get("RamVersion", asm["approved_version_id"])
    finding = concern["trigger"]["finding"]
    found = [r for r in ram["assessmentRecords"] if r["id"] == finding]
    terms = {"title": act["title"], "summary": found[0]["details"],
             "requirements": [{"id": f"R{i + 1}", "type": r["type"], "text": r["text"], "findingId": finding}
                              for i, r in enumerate(act["requirements"])]}
    store.save("Action", act["id"], {
        **{k: v for k, v in act.items() if k not in ("requirements", "basis_assessment_id")},
        "terms": terms, "versions": [], "obligations": [],
        "basis": {"assessmentId": asm["id"], "ramVersionId": ram["id"],
                  "findings": [{"id": r["id"], "title": r["title"]} for r in found]}}, act["revision"])


def _settle_seed_actions(store):
    """Seed actions were issued before the app existed: give them the shape the app writes
    (one authorised version of the terms, the obligation list, statuses), from what they record."""
    users = store.list("User")
    for act in store.list("Action"):
        if "versions" in act:
            continue
        if act.get("status") == "draft":
            _settle_draft_action(store, act)
            continue
        obligations = [o for o in store.list("Obligation") if o["action_id"] == act["id"]]
        proved = {p["obligation_id"] for p in store.list("Proof")}
        concern = store.get("Concern", act["concern_id"])
        ram_id = (concern.get("trigger") or {}).get("ram_version_id")
        ram = store.get("RamVersion", ram_id) if ram_id else None
        finding = (concern.get("trigger") or {}).get("finding")
        for i, o in enumerate(obligations):
            store.save("Obligation", o["id"], {**o, "finding_id": finding, "requirement_id": f"R{i + 1}",
                                               "status": o.get("status") or
                                               ("proof_received" if o["id"] in proved else "open")}, o["revision"])
        found = [{"id": r["id"], "title": r["title"]} for r in (ram or {}).get("assessmentRecords", []) if r["id"] == finding]
        terms = {"title": act.get("title", act["id"]), "summary": "",
                 "requirements": [{"id": f"R{i + 1}", "type": o["requirement_type"], "text": o["text"],
                                   "findingId": finding} for i, o in enumerate(obligations)]}
        contact = next((u["id"] for u in users if u.get("institution_id") == act["institutionId"]
                        and u.get("role") == "institution_contact"), None)
        store.save("Action", act["id"], {
            **act, "status": "issued", "terms": terms, "authorised_version": 1, "obligations": [o["id"] for o in obligations],
            "basis": {"assessmentId": None, "ramVersionId": ram_id, "findings": found},
            "versions": [{"version": 1, "terms": terms, "hash": "seed", "status": "approved",
                          "submitted_at": act["drafted_at"], "submitted_by": act["drafted_by"]}],
            "delivery": {**act.get("delivery", {}), "to": contact}}, act["revision"])


def build(db_path, frp_dir=FRP, casework_dir=CASEWORK):
    if db_path != ":memory:" and os.path.exists(db_path):
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(db_path + suffix):
                os.remove(db_path + suffix)
    store = Store(db_path)
    record = _json(os.path.join(casework_dir, "record.json"))
    users = _json(os.path.join(ROOT, "config", "reference", "demo_users_v1.json"))["users"]
    with store.transaction():
        for u in users:
            store.create("User", u["id"], u.get("institution_id"), u, immutable=True)
        for i in _csv(os.path.join(frp_dir, "institutions.csv")):
            store.create("Institution", i["institution_id"], i["institution_id"], i, immutable=True)
        for s in _csv(os.path.join(frp_dir, "submissions.csv")):
            s["version"] = int(s["version"])
            store.create("Submission", s["submission_id"], s["institution_id"], s, immutable=True)
        with open(os.path.join(frp_dir, "return_values.csv"), encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            next(reader)
            store.conn.executemany("INSERT INTO return_values VALUES(?,?,?)", ((a, b, int(c)) for a, b, c in reader))
        for d in _csv(os.path.join(casework_dir, "documents.csv")):
            store.create("Document", d["document_id"], d["institution_id"] or None, d, immutable=True)
        with open(os.path.join(casework_dir, "passages.jsonl"), encoding="utf-8") as f:
            for p in map(json.loads, f):
                store.create("Passage", p["passage_id"], None, p, immutable=True)
        for name in sorted(os.listdir(os.path.join(casework_dir, "rams"))):
            doc = _json(os.path.join(casework_dir, "rams", name))
            store.create("RamVersion", doc["assessment"]["id"], doc["x_prototype"]["institutionId"], doc, immutable=True)
        for key, (kind, id_field) in RECORD_KINDS.items():
            for row in record[key]:
                inst = row.get("institution_id")
                if kind == "ReviewRound":
                    inst = store.get("Assessment", row["assessment_id"])["institutionId"]
                    row = {**row, "agentRuns": [], "decisions": {}, "status": "awaiting_check"}
                if kind in ("Proof", "ExtensionRequest"):
                    inst = store.get("Obligation", row["obligation_id"])["institutionId"]
                store.create(kind, row[id_field], inst, row)
        for f in _json(os.path.join(casework_dir, "facts.json")):
            store.create("Fact", f["fact_id"], f.get("institution_id"), f, immutable=True)
        _settle_seed_assessments(store)
        _settle_seed_actions(store)
        with open(os.path.join(casework_dir, "events.jsonl"), encoding="utf-8") as f:
            for e in map(json.loads, f):
                store.audit(e["at"], e["actor"], e["type"], e["subject"], None, None, e.get("detail"), source="seed")
        store.set_setting("clock", record["demo_clock"])
        store.set_setting("scheduled_arrivals", record["scheduled_arrivals"])
        store.set_setting("released", [])
    _replay_history(store, record.get("history", []), record["demo_clock"])
    return store


def _replay_history(store, steps, clock):
    """The seeded steps the app derives itself (proof checks, verification, closure and its records
    package), run through the app's own commands at their recorded times, so run records, hashes and
    packages are the app's own. Their audit entries are marked 'seed', like the event log's."""
    if not steps:
        return
    from .service import Service  # the service needs the built record
    svc = Service(store)
    store.audit_source = "seed"
    try:
        for n, step in enumerate(steps, 1):
            store.set_setting("clock", step["at"])
            key, user, payload = f"seed-history-{n:03d}", step["actor"], step.get("payload", {})
            concern = store.get("Concern", step["concern"])
            act = svc._case_action(concern["id"])
            if step["op"] == "submit_action":
                svc.submit_action(act["id"], user, act["revision"], key)
            elif step["op"] == "proof_check":
                svc.run_proof_check(act["id"], user, act["revision"], key)
            elif step["op"] == "decide_obligation":
                svc.decide_obligation(act["id"], user, act["revision"], key, payload)
            elif step["op"] == "recommend_closure":
                svc.recommend_closure(concern["id"], user, concern["revision"], key, payload)
            elif step["op"] == "decide_closure":
                clo = svc._case_closure(concern["id"])
                svc.decide_closure(clo["id"], user, clo["revision"], key, {**payload, "version": clo["versions"][-1]["version"]})
            else:
                raise ValueError(f"Unknown history step {step['op']}")
    finally:
        store.audit_source = "app"
        store.set_setting("clock", clock)
