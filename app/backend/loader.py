"""Load the synthetic fixtures into a fresh supervisory record.

Reads data/synthetic/frp and data/synthetic/casework as they are committed. Returns, RAM
versions, documents and passages go in as immutable records. The casework event log becomes
the first part of the append-only audit log (source 'seed'), so the stage tracker and the
audit view show the history before the demo. The demo clock starts at the casework's clock.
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
                store.create(kind, row[id_field], inst, row)
        with open(os.path.join(casework_dir, "events.jsonl"), encoding="utf-8") as f:
            for e in map(json.loads, f):
                store.audit(e["at"], e["actor"], e["type"], e["subject"], None, None, e.get("detail"), source="seed")
        store.set_setting("clock", record["demo_clock"])
        store.set_setting("scheduled_arrivals", record["scheduled_arrivals"])
        store.set_setting("released", [])
    return store
