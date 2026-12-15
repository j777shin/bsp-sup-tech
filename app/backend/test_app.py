"""Tests for the record, the service and the HTTP layer. Run: python3 -m unittest discover -s app/backend -t ."""
import http.client
import json
import os
import sqlite3
import sys
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from app.backend import loader  # noqa: E402
from app.backend.core import DomainError  # noqa: E402
from app.backend.http import serve  # noqa: E402
from app.backend.service import Service  # noqa: E402

ROUND = "RND-INS-0007-2026Q3-1"


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.store = loader.build(":memory:")
        self.svc = Service(self.store)

    def tearDown(self):
        self.store.close()

    def view(self, user="U-TERESA"):
        return self.svc.round_view(ROUND, user)

    def test_load(self):
        self.assertEqual(len(self.store.list("RamVersion")), 24)
        self.assertEqual(len(self.store.list("Submission")), 162)
        self.assertEqual(len([r for r in self.store.audit_rows() if r["source"] == "seed"]), 60)

    def test_records_are_immutable_and_the_audit_append_only(self):
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.conn.execute("UPDATE audit SET actor_id='x'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.conn.execute("UPDATE resources SET data='{}' WHERE id='RAM-INS-0007-2026Q3-v1'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.conn.execute("DELETE FROM return_values WHERE submission_id='SUB-INS-0007-2026Q3-v1'")

    def test_view_computes_context_from_account_values(self):
        v = self.view()
        self.assertEqual(len(v["comments"]), 9)
        self.assertEqual([s["state"] for s in v["stages"]][:4], ["done", "done", "current", "later"])
        row = next(r for r in v["context"]["rows"] if r["indicator"] == "restructured_share")
        self.assertEqual((row["prior"], row["current"]), (0.021, 0.06))
        self.assertLess(row["peerMedian"], 0.03)
        self.assertIsNone(v["run"])

    def test_run_check_is_permissioned_idempotent_and_audited(self):
        rev = self.view()["revision"]
        with self.assertRaises(DomainError) as e:
            self.svc.run_check(ROUND, "U-ANTONIO", rev, "key-antonio-1")
        self.assertEqual(e.exception.status, 403)
        first = self.svc.run_check(ROUND, "U-TERESA", rev, "key-run-0001")
        self.assertEqual(first["outcome"], "BLOCKED")
        self.assertTrue(self.svc.run_check(ROUND, "U-TERESA", rev, "key-run-0001")["replayed"])
        with self.assertRaises(DomainError) as e:
            self.svc.run_check(ROUND, "U-TERESA", rev, "key-run-0002")
        self.assertEqual(e.exception.status, 412)
        v = self.view()
        self.assertEqual(v["runCount"], 1)
        self.assertEqual({c["label"]: c["agent"]["status"] for c in v["comments"]}["C9"], "cannot_judge")
        self.assertEqual(len(self.svc.notifications("U-LARA")), 1)
        self.assertEqual([r["action"] for r in self.svc.audit(ROUND)][-2:], ["agent.run", "notification.sent"])

    def test_overruling_the_agent_needs_a_reason(self):
        rev = self.svc.run_check(ROUND, "U-TERESA", self.view()["revision"], "key-run-0001")["revision"]
        c8 = "CMT-INS-0007-2026Q3-C8"
        with self.assertRaises(DomainError) as e:
            self.svc.decide(ROUND, "U-LARA", rev, "key-dec-0001", {"commentId": c8, "decision": "close"})
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(DomainError) as e:
            self.svc.decide(ROUND, "U-TERESA", rev, "key-dec-0002", {"commentId": c8, "decision": "close"})
        self.assertEqual(e.exception.code, "REASON_REQUIRED")
        out = self.svc.decide(ROUND, "U-TERESA", rev, "key-dec-0003", {"commentId": c8, "decision": "close", "reason": "Not needed."})
        self.assertTrue(out["decision"]["overrulesAgent"])
        self.assertEqual(self.svc.audit(ROUND)[-1]["reason"], "Not needed.")

    def test_amendment_reopens_review_and_marks_citations_stale(self):
        before = self.view()
        self.assertFalse(any(c.get("stale") for c in before["citations"].values()))
        self.svc.advance_clock("U-TERESA", "2026-12-16T10:45:00+08:00", "key-clock-01")
        v = self.view()
        self.assertEqual(v["round"]["status"], "reopened")
        npl = v["citations"]["CIT-INS-0007-2026Q3-v1-npl_ratio"]
        self.assertEqual((npl["value"], npl["stale"]["value"]), (0.038779, 0.062779))
        row = next(r for r in v["context"]["rows"] if r["indicator"] == "npl_ratio")
        self.assertEqual((row["current"], row["latest"]), (0.038779, 0.062779))
        run = self.svc.run_check(ROUND, "U-LARA", v["revision"], "key-run-0003")
        warned = [i for i in self.svc.agent_run(run["runId"])["items"] if any("since replaced" in w for w in i["warnings"])]
        self.assertTrue(warned)


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = loader.build(":memory:")
        cls.server = serve(cls.store, 0)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.store.close()

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}", "X-Demo-User": "U-TERESA", **(headers or {})}
        data = json.dumps(body).encode() if body is not None else None
        if data:
            h["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        raw = r.read()
        conn.close()
        return r.status, r.getheader("Content-Security-Policy"), raw

    def test_session_and_headers(self):
        status, csp, raw = self.call("GET", "/api/session")
        self.assertEqual(status, 200)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(json.loads(raw)["user"]["id"], "U-TERESA")

    def test_refusals(self):
        self.assertEqual(self.call("GET", "/api/session", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.call("GET", "/api/session", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("POST", f"/api/review-rounds/{ROUND}/agent-runs", headers={"If-Match": "1"})[0], 428)
        self.assertEqual(self.call("GET", "/../serve.py")[0], 404)
        self.assertEqual(self.call("GET", f"/api/review-rounds/{ROUND}", headers={"X-Demo-User": "U-INS0007-CO"})[0], 401)

    def test_static_screen(self):
        status, _, raw = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"app.js", raw)


if __name__ == "__main__":
    unittest.main()
