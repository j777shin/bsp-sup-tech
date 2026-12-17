"""Tests for the record, the service and the HTTP layer. Run: python3 -m unittest discover -s app/backend -t ."""
import http.client
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from app.backend import loader  # noqa: E402
from app.backend.core import DomainError  # noqa: E402
from app.backend.http import serve  # noqa: E402
from app.backend.sessions import SessionRegistry  # noqa: E402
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
        rows = self.store.audit_rows()
        with open(os.path.join(ROOT, "data/synthetic/casework/events.jsonl"), encoding="utf-8") as f:
            events = sum(1 for _ in f)
        self.assertEqual(events, 81)
        # the event log, then the replayed tester history (S8-S11): all of it seed, none of it live
        self.assertEqual({r["source"] for r in rows}, {"seed"})
        self.assertEqual(len(rows), 98)
        self.assertEqual(self.svc.clock(), "2026-12-16T09:00:00+08:00")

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
        # the first check also brings the amended return (S2), which reopens the round
        self.assertEqual(len(self.svc.notifications("U-LARA")), 2)
        self.assertEqual([r["action"] for r in self.svc.audit(ROUND)][-3:], ["agent.run", "notification.sent", "review.reopened"])
        self.assertEqual(self.svc.clock(), "2026-12-16T10:30:00+08:00")

    def test_overruling_the_agent_needs_a_reason(self):
        self.svc.run_check(ROUND, "U-TERESA", self.view()["revision"], "key-run-0001")
        rev = self.view()["revision"]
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

    def test_amendment_arrives_after_the_first_check_and_marks_citations_stale(self):
        before = self.view()
        self.assertFalse(any(c.get("stale") for c in before["citations"].values()))
        self.svc.run_check(ROUND, "U-TERESA", before["revision"], "key-run-0001")
        v = self.view()
        self.assertEqual(v["round"]["status"], "reopened")
        npl = v["citations"]["CIT-INS-0007-2026Q3-v1-npl_ratio"]
        self.assertEqual((npl["value"], npl["stale"]["value"]), (0.038779, 0.062779))
        row = next(r for r in v["context"]["rows"] if r["indicator"] == "npl_ratio")
        self.assertEqual((row["current"], row["latest"]), (0.038779, 0.062779))
        run = self.svc.run_check(ROUND, "U-LARA", v["revision"], "key-run-0003")
        self.assertEqual(len([r for r in self.store.audit_rows() if r["action"] == "frp.amendment_received"]), 1)  # once
        warned = {i["comment_id"][-2:] for i in self.svc.agent_run(run["runId"])["items"]
                  if any("that changed in" in w for w in i["warnings"])}
        self.assertEqual(warned, {"C5", "C6"})  # only findings resting on a changed figure


SME = "/entries/6c945c82-c770-58d8-99d0-ccd47474bba1--credit"


class CaseTests(unittest.TestCase):
    """CON-0001 from signal to approved RAM, and the INS-0003 approval (S3)."""

    def setUp(self):
        self.store = loader.build(":memory:")
        self.svc = Service(self.store)
        self.n = 0

    def tearDown(self):
        self.store.close()

    def key(self):
        self.n += 1
        return f"key-case-{self.n:04d}"

    def test_case_view_shows_the_signal_request_and_record(self):
        v = self.svc.case_view("CON-0001", "U-LARA")
        flagged = [r["period"] for r in v["signal"]["rows"] if r["flag"]]
        self.assertEqual(flagged, ["2026Q1", "2026Q2", "2026Q3"])  # three quarters running, as the rule needs
        self.assertEqual(v["signal"]["submission"]["receivedAt"], "2026-11-12T15:01:00+08:00")
        self.assertEqual(v["requests"][0]["dueDate"], "2026-12-11")
        self.assertEqual(sum(len(d["passages"]) for d in v["requests"][0]["replies"][0]["documents"]), 5)
        self.assertEqual([r["action"] for r in v["record"]][:3], ["signal.raised", "frp.locked", "concern.opened"])
        self.assertEqual(v["currentRound"], ROUND)

    def test_only_the_owner_matches_reply_items(self):
        rev = self.svc.case_view("CON-0001", "U-LARA")["requests"][0]["revision"]
        body = {"item": 3, "status": "deferred", "passageIds": ["PSG-INS-0007-RPL-0001-L-01"]}
        with self.assertRaises(DomainError) as e:
            self.svc.match_item("REQ-0001", "U-TERESA", rev, self.key(), body)
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(DomainError) as e:
            self.svc.match_item("REQ-0001", "U-LARA", rev, self.key(), {**body, "passageIds": ["PSG-INS-0005-PRF-0001-01"]})
        self.assertEqual(e.exception.code, "UNKNOWN_PASSAGE")
        self.svc.match_item("REQ-0001", "U-LARA", rev, self.key(), body)
        v = self.svc.case_view("CON-0001", "U-LARA")
        self.assertEqual(v["requests"][0]["matches"]["3"]["status"], "deferred")
        self.assertEqual(v["record"][-1]["action"], "reply.item_matched")

    def round_view(self, rid, user="U-TERESA"):
        return self.svc.round_view(rid, user)

    def edit(self, rid, op):
        return self.svc.edit_draft(rid, "U-LARA", self.round_view(rid, "U-LARA")["draft"]["revision"], self.key(), op)

    def test_full_loop_return_revise_recheck_and_approve(self):
        v = self.round_view(ROUND)
        self.svc.run_check(ROUND, "U-TERESA", v["revision"], self.key())
        v = self.round_view(ROUND)
        resolved = [c["comment_id"] for c in v["comments"] if c["agent"]["status"] == "resolved"]
        self.assertEqual(len(resolved), 5)
        self.svc.decide(ROUND, "U-TERESA", v["revision"], self.key(), {"commentIds": resolved, "decision": "close"})
        # nothing to approve while comments are open
        asm = self.svc.case_view("CON-0001", "U-TERESA")["assessment"]
        with self.assertRaises(DomainError) as e:
            self.svc.approve(asm["id"], "U-TERESA", asm["revision"], self.key(), {"versionId": "RAM-INS-0007-2026Q3-v2"})
        self.assertEqual(e.exception.code, "GATE_FAILED")
        v = self.round_view(ROUND)
        self.assertEqual(v["round"]["status"], "reopened")  # the amended return arrived after the first check
        self.svc.run_check(ROUND, "U-TERESA", v["revision"], self.key())
        v = self.round_view(ROUND)
        with self.assertRaises(DomainError) as e:
            self.svc.return_round(ROUND, "U-LARA", v["revision"], self.key(), {})
        self.assertEqual(e.exception.status, 403)
        out = self.svc.return_round(ROUND, "U-TERESA", v["revision"], self.key(), {"newComments": [
            {"target": "/ilsWriteUps/Earnings", "text": "Use the amended return's figures for ROA and credit cost in the Earnings write-up."}]})
        r2 = out["round"]
        self.assertEqual(out["plannedVersion"], "RAM-INS-0007-2026Q3-v3")
        v1 = self.round_view(ROUND)
        self.assertEqual(v1["round"]["status"], "returned")
        self.assertFalse(v1["can"]["decide"])
        lara = self.round_view(r2, "U-LARA")
        self.assertEqual([c["label"] for c in lara["comments"]], ["C6", "C7", "C8", "C9", "C10"])
        self.assertTrue(lara["can"]["edit"])
        self.assertEqual(lara["round"]["dueDate"], "2026-12-18")
        self.assertNotIn("draft", self.round_view(r2))  # the reviewer doesn't see the unsubmitted draft
        with self.assertRaises(DomainError) as e:
            self.svc.edit_draft(r2, "U-TERESA", lara["draft"]["revision"], self.key(), {"op": "set_response", "commentId": "x"})
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(DomainError) as e:
            self.edit(r2, {"op": "set_text", "path": "/assessment/id", "value": "x"})
        self.assertEqual(e.exception.code, "NOT_EDITABLE")

        self.edit(r2, {"op": "set_text", "path": f"{SME}/notebooks/qrm/cards/CARD-SME-QRM-2/text", "value":
                       "NPL coverage fell from 92% to 75% on the amended return. Allowances have not kept pace with the growth "
                       "in restructured loans, and provisioning is only partly adequate. The provisioning policy for "
                       "restructured accounts has not changed since 2024."})
        self.edit(r2, {"op": "refresh_citation", "citationId": "CIT-INS-0007-2026Q3-v1-npl_coverage"})
        finding = next(c for c in lara["comments"] if c["label"] == "C7")["paths"][0]["after"][0]["id"]
        with self.assertRaises(DomainError) as e:
            self.edit(r2, {"op": "set_text", "path": f"/assessmentRecords/{finding}/x_proposedAction/targetDate", "value": "2026-01-01"})
        self.assertEqual(e.exception.code, "INVALID_DATE")
        self.edit(r2, {"op": "set_text", "path": f"/assessmentRecords/{finding}/x_proposedAction/targetDate", "value": "2027-03-31"})
        self.edit(r2, {"op": "set_text", "path": "/entries/alm-liquidity--liquidity/notebooks/inherentRisk/cards/CARD-LIQ-1/text",
                       "value": "Liquid assets cover 28% of deposits, against a thrift median of 27%. Funding is mostly retail "
                                "deposits, which were stable over the year."})
        for cit in ("CIT-INS-0007-2026Q3-v1-roa", "CIT-INS-0007-2026Q3-v1-credit_cost"):
            self.edit(r2, {"op": "refresh_citation", "citationId": cit})
        self.edit(r2, {"op": "set_text", "path": "/ilsWriteUps/Earnings", "value":
                       "On the amended return, ROA fell to 0.09% year to date and credit cost rose from 0.9% to 2.9%."})
        out = self.edit(r2, {"op": "set_rating", "path": "/institutionalSupport/Earnings", "value": 2})
        self.assertEqual(out["issues"], [])
        draft = self.store.get("RamDraft", f"DRAFT-{r2}")
        self.assertTrue(all(t["x_by"] == "U-LARA" for t in draft["doc"]["auditTrail"]))
        with self.assertRaises(DomainError) as e:
            self.svc.submit_draft(r2, "U-LARA", draft["revision"], self.key())
        self.assertEqual(e.exception.code, "RESPONSES_MISSING")
        for c in lara["comments"]:
            self.edit(r2, {"op": "set_response", "commentId": c["comment_id"], "text": "Revised in v3."})
        self.svc.submit_draft(r2, "U-LARA", self.round_view(r2, "U-LARA")["draft"]["revision"], self.key())
        with self.assertRaises(sqlite3.DatabaseError):
            self.store.conn.execute("UPDATE resources SET data='{}' WHERE id='RAM-INS-0007-2026Q3-v3'")

        v = self.round_view(r2)
        run = self.svc.agent_run(self.svc.run_check(r2, "U-TERESA", v["revision"], self.key())["runId"])
        status = {i["comment_id"][-3:].lstrip("-"): i["status"] for i in run["items"]}
        self.assertEqual(status, {"C6": "resolved", "C7": "resolved", "C8": "resolved", "C9": "cannot_judge",
                                  "C10": "resolved"})
        self.assertIn("RAM-INS-0007-2026Q3-v1", run["inputs"]["earlier"])  # carried comments judged against v1
        v = self.round_view(r2)
        ids = [c["comment_id"] for c in v["comments"]]
        rev = self.svc.decide(r2, "U-TERESA", v["revision"], self.key(),
                              {"commentIds": ids[:3] + ids[4:], "decision": "close"})["revision"]
        self.svc.decide(r2, "U-TERESA", rev, self.key(), {"commentId": ids[3], "decision": "close",
                                                         "reason": "Confirmed on the 15 December call; note filed."})

        case = self.svc.case_view("CON-0001", "U-TERESA")
        gates = {g["id"]: g["state"] for g in case["approval"]["gates"]}
        self.assertEqual(gates, {"authority": "pass", "version": "pass", "comments": "pass", "check": "pass",
                                 "stale": "reason", "peer": "pass"})
        asm = case["assessment"]
        for user, body, code in (("U-LARA", {"versionId": "RAM-INS-0007-2026Q3-v3"}, "GATE_FAILED"),
                                 ("U-TERESA", {"versionId": "RAM-INS-0007-2026Q3-v2"}, "NOT_LATEST"),
                                 ("U-TERESA", {"versionId": "RAM-INS-0007-2026Q3-v3"}, "REASON_REQUIRED")):
            with self.assertRaises(DomainError) as e:
                self.svc.approve(asm["id"], user, asm["revision"], self.key(), body)
            self.assertEqual(e.exception.code, code)
        self.svc.approve(asm["id"], "U-TERESA", asm["revision"], self.key(), {
            "versionId": "RAM-INS-0007-2026Q3-v3", "staleReason": "The SME rating rests on the restructuring trend."})
        case = self.svc.case_view("CON-0001", "U-TERESA")
        self.assertEqual(case["assessment"]["status"], "approved")
        self.assertEqual(case["concern"]["stage"], "04")
        self.assertEqual([s["state"] for s in case["stages"]][:4], ["done", "done", "done", "current"])
        self.assertEqual(case["record"][-2]["action"], "ram.approved")

    def test_peer_check_needs_a_reason_before_ins_0003_is_approved(self):
        asm = "ASM-INS-0003-2026Q3"
        v = self.svc.assessment_view(asm, "U-ISABEL")
        self.assertEqual(v["approval"]["peer"]["flagged"], ["INS-0002"])
        self.assertIn("override", {g["id"] for g in v["approval"]["gates"]})
        rev = v["assessment"]["revision"]
        with self.assertRaises(DomainError) as e:
            self.svc.approve(asm, "U-TERESA", rev, self.key(), {"versionId": "RAM-INS-0003-2026Q3-v1"})
        self.assertEqual(e.exception.status, 403)  # thrift-bank group head; UKB needs a division chief
        with self.assertRaises(DomainError) as e:
            self.svc.approve(asm, "U-ISABEL", rev, self.key(), {"versionId": "RAM-INS-0003-2026Q3-v1"})
        self.assertEqual(e.exception.code, "REASON_REQUIRED")
        self.svc.approve(asm, "U-ISABEL", rev, self.key(), {"versionId": "RAM-INS-0003-2026Q3-v1",
                                                            "peerReason": "The related-party overlay still applies."})
        rows = [r for r in self.store.audit_rows({"RAM-INS-0003-2026Q3-v1"}) if r["action"] == "ram.approved"]
        self.assertEqual(rows[-1]["reason"], "peer: The related-party overlay still applies.")


class ActionTests(unittest.TestCase):
    """Stage 04: the action drafted from CON-0001's approved findings, authorised and issued."""

    def setUp(self):
        self.store = loader.build(":memory:")
        self.svc = Service(self.store)
        self.n = 0

    def tearDown(self):
        self.store.close()

    def key(self):
        self.n += 1
        return f"key-act-{self.n:04d}"

    def approve_v3(self):
        """The shortest path to an approved v3: return v2, reply to each comment, close everything, approve."""
        svc, rv = self.svc, self.svc.round_view
        svc.run_check(ROUND, "U-TERESA", rv(ROUND, "U-TERESA")["revision"], self.key())
        r2 = svc.return_round(ROUND, "U-TERESA", rv(ROUND, "U-TERESA")["revision"], self.key(), {})["round"]
        for c in rv(r2, "U-LARA")["comments"]:
            svc.edit_draft(r2, "U-LARA", rv(r2, "U-LARA")["draft"]["revision"], self.key(),
                           {"op": "set_response", "commentId": c["comment_id"], "text": "Revised in v3."})
        svc.submit_draft(r2, "U-LARA", rv(r2, "U-LARA")["draft"]["revision"], self.key())
        svc.run_check(r2, "U-TERESA", rv(r2, "U-TERESA")["revision"], self.key())
        v = rv(r2, "U-TERESA")
        svc.decide(r2, "U-TERESA", v["revision"], self.key(), {"commentIds": [c["comment_id"] for c in v["comments"]],
                                                              "decision": "close", "reason": "Accepted for this cycle."})
        asm = svc.case_view("CON-0001", "U-TERESA")["assessment"]
        svc.approve(asm["id"], "U-TERESA", asm["revision"], self.key(), {
            "versionId": "RAM-INS-0007-2026Q3-v3", "staleReason": "The figures the ratings rest on are unchanged."})
        return svc.case_view("CON-0001", "U-LARA")

    def edit(self, aid, op, user="U-LARA"):
        rev = self.svc.case_view("CON-0001", user)["stage04"]["action"]["revision"]
        return self.svc.edit_action(aid, user, rev, self.key(), op)

    def test_nothing_to_draft_before_the_ram_is_approved(self):
        case = self.svc.case_view("CON-0001", "U-LARA")
        self.assertFalse(case["stage04"]["can"]["draft"])
        with self.assertRaises(DomainError) as e:
            self.svc.draft_action("CON-0001", "U-LARA", case["revision"], self.key())
        self.assertEqual(e.exception.code, "RAM_NOT_APPROVED")

    def test_draft_return_resubmit_authorise_and_issue(self):
        case = self.approve_v3()
        s4 = case["stage04"]
        self.assertTrue(s4["can"]["draft"])
        self.assertEqual(s4["basis"]["ramVersionId"], "RAM-INS-0007-2026Q3-v3")
        self.assertEqual(s4["authoriser"], {"role": "fss_director", "label": "FSS director", "names": ["FSS director"]})
        with self.assertRaises(DomainError) as e:  # only the case owner drafts
            self.svc.draft_action("CON-0001", "U-TERESA", case["revision"], self.key())
        self.assertEqual(e.exception.status, 403)
        aid = self.svc.draft_action("CON-0001", "U-LARA", case["revision"], self.key())["action"]
        self.assertEqual(aid, "ACT-0006")  # ACT-0001 to ACT-0005 are the seeded S5 and S8-S11 directives
        act = self.svc.case_view("CON-0001", "U-LARA")["stage04"]["action"]
        finding = act["basis"]["findings"][0]["id"]
        self.assertEqual(act["terms"]["requirements"][0]["text"],
                         "Require a Board-approved monitoring framework for restructured accounts.")

        with self.assertRaises(DomainError) as e:  # a requirement needs a type
            self.svc.submit_action(aid, "U-LARA", act["revision"], self.key())
        self.assertEqual(e.exception.code, "TERMS_INCOMPLETE")
        self.edit(aid, {"op": "set_requirement", "requirementId": "R1", "type": "board_resolution",
                        "text": "Submit a Board resolution approving a monitoring framework for restructured accounts."})
        self.edit(aid, {"op": "add_requirement"})
        with self.assertRaises(DomainError) as e:
            self.edit(aid, {"op": "set_requirement", "requirementId": "R2", "findingId": "not-a-finding"})
        self.assertEqual(e.exception.code, "UNKNOWN_FINDING")
        self.edit(aid, {"op": "set_requirement", "requirementId": "R2", "type": "monitoring_report",
                        "text": "Submit the re-default monitoring report on restructured accounts."})
        rev = self.svc.case_view("CON-0001", "U-LARA")["stage04"]["action"]["revision"]
        self.svc.submit_action(aid, "U-LARA", rev, self.key())
        with self.assertRaises(DomainError) as e:  # submitted terms are frozen
            self.edit(aid, {"op": "set_title", "value": "x"})
        self.assertEqual(e.exception.code, "NOT_EDITABLE")

        act = self.svc.case_view("CON-0001", "U-ANTONIO")["stage04"]["action"]
        self.assertEqual({g["id"]: g["state"] for g in act["gates"]},
                         {"authority": "pass", "version": "pass", "basis": "pass", "grounded": "pass", "due": "pass"})
        for user, body, code in (("U-TERESA", {"decision": "authorise", "version": 1}, "GATE_FAILED"),
                                 ("U-ANTONIO", {"decision": "return", "version": 1}, "REASON_REQUIRED"),
                                 ("U-ANTONIO", {"decision": "authorise", "version": 2}, "NOT_LATEST")):
            with self.assertRaises(DomainError) as e:
                self.svc.decide_action(aid, user, act["revision"], self.key(), body)
            self.assertEqual(e.exception.code, code)
        self.svc.decide_action(aid, "U-ANTONIO", act["revision"], self.key(), {
            "decision": "return", "version": 1, "reason": "Add the restructuring policy update, linked to the finding."})
        self.edit(aid, {"op": "add_requirement"})
        self.edit(aid, {"op": "set_requirement", "requirementId": "R3", "type": "policy_update", "findingId": finding,
                        "text": "Submit the revised restructuring policy, approved by the Board."})
        rev = self.svc.case_view("CON-0001", "U-LARA")["stage04"]["action"]["revision"]
        self.assertEqual(self.svc.submit_action(aid, "U-LARA", rev, self.key())["version"], 2)

        act = self.svc.case_view("CON-0001", "U-ANTONIO")["stage04"]["action"]
        out = self.svc.decide_action(aid, "U-ANTONIO", act["revision"], self.key(), {"decision": "authorise", "version": 2})
        self.assertEqual(out["obligations"], ["OBL-0012", "OBL-0013", "OBL-0014"])
        case = self.svc.case_view("CON-0001", "U-LARA")
        act = case["stage04"]["action"]
        self.assertEqual(act["status"], "issued")
        self.assertEqual([v["status"] for v in act["versions"]], ["returned", "authorised"])
        # issued Wed 16 Dec 2026; due dates count working days from issue
        self.assertEqual({o["requirement_type"]: o["due_date"] for o in act["obligations"]},
                         {"board_resolution": "2027-01-13", "monitoring_report": "2027-01-13", "policy_update": "2027-01-27"})
        self.assertEqual(act["delivery"], {"channel": "portal (SIM)", "to": "U-INS0007-CO",
                                           "receipt": "RCPT-ACT-0006-2026-12-16", "status": "recorded, not sent"})
        self.assertEqual(case["concern"]["stage"], "05")
        self.assertEqual([s["state"] for s in case["stages"]][3:5], ["done", "current"])
        actions = [r["action"] for r in case["record"] if r["subject"] == aid and r["action"].startswith("action.")]
        self.assertEqual([a for a in actions if a != "action.edited"],
                         ["action.drafted", "action.submitted", "action.returned", "action.submitted",
                          "action.approved", "action.issued"])
        with self.assertRaises(sqlite3.DatabaseError):  # nothing edits the record behind the service
            self.store.conn.execute("UPDATE audit SET reason='x' WHERE subject=?", (aid,))
        with self.assertRaises(DomainError) as e:
            self.svc.draft_action("CON-0001", "U-LARA", case["revision"], self.key())
        self.assertEqual(e.exception.code, "ACTION_EXISTS")


class VerifyTests(unittest.TestCase):
    """Stage 05: proof checked by the proof matcher, decided by the verifier; extensions by the authority."""

    setUp, tearDown, key, approve_v3 = ActionTests.setUp, ActionTests.tearDown, ActionTests.key, ActionTests.approve_v3

    def s5(self, user="U-LARA", case="CON-0002"):
        return self.svc.case_view(case, user)["stage05"]

    def check(self, aid="ACT-0001", case="CON-0002"):
        return self.svc.run_proof_check(aid, "U-LARA", self.s5(case=case)["revision"], self.key())

    def decide(self, oid, decision, reason="", aid="ACT-0001", case="CON-0002", user="U-LARA"):
        return self.svc.decide_obligation(aid, user, self.s5(case=case)["revision"], self.key(),
                                          {"obligationId": oid, "decision": decision, "reason": reason})

    def test_s5_proofs_are_checked_against_gold_and_the_verifier_decides(self):
        rows = {r["id"]: r for r in self.s5()["obligations"]}
        self.assertEqual(rows["OBL-0003"]["proof"]["id"], "PRF-0003")
        self.assertIsNone(rows["OBL-0003"]["agent"])
        with self.assertRaises(DomainError) as e:  # no decision before a check has seen the proof
            self.decide("OBL-0001", "satisfied")
        self.assertEqual(e.exception.code, "CHECK_STALE")
        with self.assertRaises(DomainError) as e:  # only the case owner runs the check
            self.svc.run_proof_check("ACT-0001", "U-TERESA", self.s5()["revision"], self.key())
        self.assertEqual(e.exception.status, 403)
        self.assertEqual(self.check()["outcome"], "GAPS")
        rows = {r["id"]: r for r in self.s5()["obligations"]}
        self.assertEqual({k: r["agent"]["status"] for k, r in rows.items()},
                         {"OBL-0001": "adequate", "OBL-0002": "adequate", "OBL-0003": "inadequate", "OBL-0004": "overdue"})
        self.assertEqual(rows["OBL-0003"]["agent"]["evidence"], ["PSG-INS-0005-PRF-0003-02"])
        self.assertIn("EXT-0001", " ".join(rows["OBL-0004"]["agent"]["warnings"]))

        with self.assertRaises(DomainError) as e:  # accepting what the agent found inadequate needs a reason
            self.decide("OBL-0003", "satisfied")
        self.assertEqual(e.exception.code, "REASON_REQUIRED")
        with self.assertRaises(DomainError) as e:
            self.decide("OBL-0001", "satisfied", user="U-TERESA")
        self.assertEqual(e.exception.status, 403)
        self.decide("OBL-0001", "satisfied")
        self.decide("OBL-0003", "correction", "The plan is signed by the President; the directive asks for Board approval.")
        rows = {r["id"]: r for r in self.s5()["obligations"]}
        self.assertEqual(rows["OBL-0001"]["status"], "satisfied")
        self.assertFalse(rows["OBL-0001"]["decision"]["overrulesAgent"])
        self.assertEqual(rows["OBL-0003"]["status"], "correction_requested")
        self.assertEqual(rows["OBL-0003"]["decision"]["agentStatus"], "inadequate")
        record = [r["action"] for r in self.svc.case_view("CON-0002", "U-LARA")["record"] if r["source"] == "app"]
        self.assertEqual([a for a in record if a.startswith(("proof.", "obligation."))],
                         ["proof.checked", "obligation.verified", "obligation.correction_requested"])

    def test_the_extension_goes_to_the_directive_authority(self):
        ext = self.s5()["extensions"][0]
        self.assertEqual((ext["id"], ext["routesTo"]["name"], ext["can"]), ("EXT-0001", "FSS director", False))
        rev = lambda: self.svc.store.get("ExtensionRequest", "EXT-0001")["revision"]  # noqa: E731
        with self.assertRaises(DomainError) as e:
            self.svc.decide_extension("EXT-0001", "U-LARA", rev(), self.key(), {"decision": "approve", "reason": "ok"})
        self.assertEqual(e.exception.status, 403)
        with self.assertRaises(DomainError) as e:
            self.svc.decide_extension("EXT-0001", "U-ANTONIO", rev(), self.key(), {"decision": "approve"})
        self.assertEqual(e.exception.code, "REASON_REQUIRED")
        self.assertTrue(self.s5("U-ANTONIO")["extensions"][0]["can"])
        self.svc.decide_extension("EXT-0001", "U-ANTONIO", rev(), self.key(), {
            "decision": "approve", "reason": "Validation needs the Board-approved plan; the new date allows for it."})
        row = next(r for r in self.s5()["obligations"] if r["id"] == "OBL-0004")
        self.assertEqual((row["due"], row["dueRule"]), ("2027-02-26", "extended from 2026-12-11 by EXT-0001"))
        with self.assertRaises(DomainError) as e:
            self.svc.decide_extension("EXT-0001", "U-ANTONIO", rev(), self.key(), {"decision": "deny", "reason": "x"})
        self.assertEqual(e.exception.code, "DECIDED")
        self.check()
        row = next(r for r in self.s5()["obligations"] if r["id"] == "OBL-0004")
        self.assertEqual(row["agent"]["status"], "awaiting")  # no longer overdue once the date moved

    def issue(self):
        """Issue CON-0001's action with three requirements, as in ActionTests."""
        case = self.approve_v3()
        aid = self.svc.draft_action("CON-0001", "U-LARA", case["revision"], self.key())["action"]
        finding = self.svc.case_view("CON-0001", "U-LARA")["stage04"]["action"]["basis"]["findings"][0]["id"]
        for op in ({"op": "set_requirement", "requirementId": "R1", "type": "board_resolution",
                    "text": "Submit a Board resolution approving a monitoring framework for restructured accounts."},
                   {"op": "add_requirement"},
                   {"op": "set_requirement", "requirementId": "R2", "type": "monitoring_report", "findingId": finding,
                    "text": "Submit the re-default monitoring report on restructured accounts."},
                   {"op": "add_requirement"},
                   {"op": "set_requirement", "requirementId": "R3", "type": "policy_update", "findingId": finding,
                    "text": "Submit the revised restructuring policy, approved by the Board."}):
            ActionTests.edit(self, aid, op)
        rev = self.svc.case_view("CON-0001", "U-LARA")["stage04"]["action"]["revision"]
        self.svc.submit_action(aid, "U-LARA", rev, self.key())
        act = self.svc.case_view("CON-0001", "U-ANTONIO")["stage04"]["action"]
        self.svc.decide_action(aid, "U-ANTONIO", act["revision"], self.key(), {"decision": "authorise", "version": 1})
        return aid

    def test_the_simulated_bank_answers_at_once_and_the_proofs_are_checked(self):
        aid = self.issue()
        rows = {r["type"]: r for r in self.s5(case="CON-0001")["obligations"]}
        self.assertEqual({t: r["status"] for t, r in rows.items()},
                         {"board_resolution": "proof_received", "monitoring_report": "proof_received",
                          "policy_update": "proof_received"})
        self.assertTrue(all(r["proof"]["at"] == "2026-12-16T10:30:00+08:00" and r["proof"]["onTime"] for r in rows.values()))
        self.assertIn(rows["board_resolution"]["proof"]["id"], " ".join(n["text"] for n in self.svc.notifications("U-LARA")))
        case = self.svc.case_view("CON-0001", "U-LARA")
        self.assertEqual(case["concern"]["status"], "verifying")
        self.assertEqual(self.check(aid, "CON-0001")["outcome"], "ALL_ADEQUATE")
        for r in rows.values():
            self.decide(r["id"], "satisfied", aid=aid, case="CON-0001")
        case = self.svc.case_view("CON-0001", "U-LARA")
        self.assertEqual(case["stage05"]["satisfied"], 3)
        self.assertEqual(case["concern"]["status"], "verified")
        self.assertIn("proof.submitted", [r["action"] for r in case["record"]])


class ClosureTests(unittest.TestCase):
    """Stage 06: closure recommended by the verifier, approved by the authority; record and package after."""

    setUp, tearDown, key, approve_v3 = ActionTests.setUp, ActionTests.tearDown, ActionTests.key, ActionTests.approve_v3
    issue, s5, check, decide = VerifyTests.issue, VerifyTests.s5, VerifyTests.check, VerifyTests.decide

    def s6(self, user="U-LARA", case="CON-0001"):
        return self.svc.case_view(case, user)["stage06"]

    def verified(self):
        aid = self.issue()
        self.check(aid, "CON-0001")
        for oid in self.store.get("Action", aid)["obligations"]:
            self.decide(oid, "satisfied", aid=aid, case="CON-0001")
        return aid

    def recommend(self, triggers=("T1", "T2"), extra=""):
        s6 = self.s6()
        return self.svc.recommend_closure("CON-0001", "U-LARA", self.svc.case_view("CON-0001", "U-LARA")["revision"],
                                          self.key(), {"outcome": s6["proposal"]["outcome"], "triggerIds": list(triggers),
                                                       "extraTrigger": extra})

    def test_nothing_to_close_while_an_obligation_is_open(self):
        self.issue()
        s6 = self.s6()
        self.assertFalse(s6["can"]["recommend"])
        self.assertEqual(len(s6["blockers"]), 3)
        with self.assertRaises(DomainError) as e:
            self.svc.recommend_closure("CON-0001", "U-LARA", self.svc.case_view("CON-0001", "U-LARA")["revision"],
                                       self.key(), {"outcome": "x", "triggerIds": ["T1"]})
        self.assertEqual(e.exception.code, "NOT_VERIFIED")
        s2 = self.svc.case_view("CON-0002", "U-LARA")["stage06"]  # S5: OBL-0003 and OBL-0004 are not satisfied
        self.assertIn("EXT-0001 is waiting for a decision.", s2["blockers"])

    def test_recommend_return_approve_record_and_custody(self):
        aid = self.verified()
        case = self.svc.case_view("CON-0001", "U-LARA")
        self.assertEqual((case["concern"]["status"], case["concern"]["stage"]), ("verified", "06"))
        p = case["stage06"]["proposal"]
        self.assertEqual(p["nextReview"]["date"], "2027-02-15")  # Q4 2026 release, the first after 16 Dec 2026
        self.assertEqual([t["kind"] for t in p["triggers"]], ["signal_watch", "ram_handback", "follow_up"])
        self.assertIn(case["stage05"]["obligations"][0]["proof"]["id"], p["outcome"])
        with self.assertRaises(DomainError) as e:
            self.recommend(triggers=("T9",))
        self.assertEqual(e.exception.code, "UNKNOWN_TRIGGER")
        with self.assertRaises(DomainError) as e:
            self.recommend(triggers=())
        self.assertEqual(e.exception.code, "TRIGGERS_REQUIRED")
        cid = self.recommend()["closure"]

        clo = lambda: self.s6("U-TERESA")["closure"]  # noqa: E731
        s6 = self.s6("U-TERESA")
        self.assertEqual({g["id"]: g["state"] for g in s6["gates"]},
                         {"authority": "pass", "version": "pass", "verified": "pass", "next": "pass"})
        for user, body, code in (("U-ANTONIO", {"decision": "approve", "version": 1}, "GATE_FAILED"),
                                 ("U-TERESA", {"decision": "return", "version": 1}, "REASON_REQUIRED"),
                                 ("U-TERESA", {"decision": "approve", "version": 2}, "NOT_LATEST")):
            with self.assertRaises(DomainError) as e:
                self.svc.decide_closure(cid, user, clo()["revision"], self.key(), body)
            self.assertEqual(e.exception.code, code)
        self.svc.decide_closure(cid, "U-TERESA", clo()["revision"], self.key(), {
            "decision": "return", "version": 1, "reason": "Keep the monitoring-report follow-up for the next cycle."})
        self.assertTrue(self.s6()["can"]["recommend"])
        self.assertEqual(self.recommend(triggers=("T1", "T2", "T3"))["version"], 2)
        out = self.svc.decide_closure(cid, "U-TERESA", clo()["revision"], self.key(), {"decision": "approve", "version": 2})
        self.assertEqual(out["package"], "PKG-CON-0001")

        case = self.svc.case_view("CON-0001", "U-SOFIA")
        self.assertEqual(case["concern"]["status"], "closed")
        self.assertEqual([s["state"] for s in case["stages"]], ["done"] * 6)
        entry = case["stage06"]["record"]["entries"][-1]
        self.assertEqual((entry["concern"], entry["nextReview"]["date"], [t["id"] for t in entry["triggers"]]),
                         ("CON-0001", "2027-02-15", ["T1", "T2", "T3"]))
        pkg = case["stage06"]["package"]
        kinds = {i["kind"] for i in pkg["items"]}
        self.assertTrue({"Concern", "Submission", "Request", "Reply", "Assessment", "RamVersion", "ReviewRound", "AgentRun",
                         "Action", "Obligation", "Proof", "Document", "Closure"} <= kinds)
        self.assertEqual(pkg["status"], "offered")
        self.assertTrue(case["stage06"]["can"]["accept"])
        with self.assertRaises(DomainError) as e:  # only the custodian takes custody
            self.svc.accept_package(pkg["id"], "U-LARA", pkg["revision"], self.key())
        self.assertEqual(e.exception.status, 403)
        out = self.svc.accept_package(pkg["id"], "U-SOFIA", pkg["revision"], self.key())
        self.assertEqual(out["retainUntil"], "2036-12-16")
        record = [r["action"] for r in self.svc.case_view("CON-0001", "U-LARA")["record"] if r["source"] == "app"]
        self.assertEqual([a for a in record if a.split(".")[0] in ("closure", "concern", "record", "records")],
                         ["closure.recommended", "closure.returned", "closure.recommended", "concern.closed",
                          "record.updated", "records.package_built", "records.accepted"])

    def test_custody_is_refused_if_a_record_changed_after_packaging(self):
        aid = self.verified()
        cid = self.recommend()["closure"]
        self.svc.decide_closure(cid, "U-TERESA", self.s6("U-TERESA")["closure"]["revision"], self.key(),
                                {"decision": "approve", "version": 1})
        pkg = self.s6("U-SOFIA")["package"]
        act = self.store.get("Action", aid)  # a write behind the service, which the hash catches
        self.store.save("Action", aid, {**act, "note": "edited"}, act["revision"])
        with self.assertRaises(DomainError) as e:
            self.svc.accept_package(pkg["id"], "U-SOFIA", pkg["revision"], self.key())
        self.assertEqual(e.exception.code, "PACKAGE_CHANGED")


class TesterCaseTests(unittest.TestCase):
    """S8-S11: at the start, each acting role has a case waiting on them, and each case runs on to custody."""

    setUp, tearDown, key = ActionTests.setUp, ActionTests.tearDown, ActionTests.key

    def turns(self, user):
        return {w.get("concernId") or w["assessmentId"]: [n["what"] for n in w["next"] if n["yours"]]
                for w in self.svc.work(user) if w["yourTurn"]}

    def test_every_acting_role_starts_with_a_turn(self):
        self.assertEqual(self.turns("U-LARA"), {"CON-0002": ["check the proofs and decide each obligation"]})
        self.assertEqual(self.turns("U-TERESA"), {"CON-0001": ["review the resubmitted RAM"],
                                                  "CON-0005": ["approve the closure"]})
        self.assertEqual(self.turns("U-ISABEL"), {"ASM-INS-0003-2026Q3": ["approve the RAM"]})
        self.assertEqual(self.turns("U-ANTONIO"), {"CON-0002": ["decide the extension request"],
                                                   "CON-0003": ["authorise the directive"]})
        self.assertEqual(self.turns("U-RAMON"), {"CON-0004": ["check the proofs and decide each obligation"]})
        self.assertEqual(self.turns("U-SOFIA"), {"CON-0006": ["take the records package into custody"]})
        self.assertEqual(self.svc.work("U-SOFIA")[0]["concernId"], "CON-0006")  # your turn sorts first

    def test_s8_authorised_directive_is_answered_and_verified(self):
        act = self.svc.case_view("CON-0003", "U-ANTONIO")["stage04"]["action"]
        self.assertEqual({g["id"]: g["state"] for g in act["gates"]},
                         {"authority": "pass", "version": "pass", "basis": "pass", "grounded": "pass", "due": "pass"})
        self.svc.decide_action(act["id"], "U-ANTONIO", act["revision"], self.key(), {"decision": "authorise", "version": 1})
        s5 = self.svc.case_view("CON-0003", "U-LARA")["stage05"]
        self.assertEqual([r["status"] for r in s5["obligations"]], ["proof_received", "proof_received"])
        run = self.svc.run_proof_check(act["id"], "U-LARA", s5["revision"], self.key())
        self.assertEqual(run["outcome"], "ALL_ADEQUATE")

    def test_s9_proofs_are_adequate_one_late(self):
        s5 = self.svc.case_view("CON-0004", "U-RAMON")["stage05"]
        self.assertEqual(self.svc.run_proof_check(s5["actionId"], "U-RAMON", s5["revision"], self.key())["outcome"],
                         "ALL_ADEQUATE")
        rows = self.svc.case_view("CON-0004", "U-RAMON")["stage05"]["obligations"]
        self.assertEqual([r["proof"]["onTime"] for r in rows], [True, False, True])
        self.assertTrue(any("after the due date" in w for w in rows[1]["agent"]["warnings"]))

    def test_s10_closure_approved_then_s10_and_s11_packages_taken_into_custody(self):
        s6 = self.svc.case_view("CON-0005", "U-TERESA")["stage06"]
        self.assertTrue(s6["can"]["decide"])
        self.assertEqual({g["state"] for g in s6["gates"]}, {"pass"})
        out = self.svc.decide_closure(s6["closure"]["id"], "U-TERESA", s6["closure"]["revision"], self.key(),
                                      {"decision": "approve", "version": 1})
        self.assertEqual(out["package"], "PKG-CON-0005")
        for case in ("CON-0006", "CON-0005"):  # the seeded package's hashes hold as well as a live one's
            pkg = self.svc.case_view(case, "U-SOFIA")["stage06"]["package"]
            self.assertEqual(self.svc.accept_package(pkg["id"], "U-SOFIA", pkg["revision"], self.key())["status"], "accepted")
        record = self.svc.case_view("CON-0006", "U-SOFIA")["record"]
        self.assertEqual([r["source"] for r in record if r["action"] == "concern.closed"], ["seed"])
        self.assertEqual(record[-1]["action"], "records.accepted")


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
        self.assertEqual(self.call("POST", "/api/demo/clock", {"to": "2027-01-12T15:20:00+08:00"},
                                   {"If-Match": "1", "Idempotency-Key": "key-clock-0001"})[0], 404)  # no clock to move
        self.assertEqual(self.call("GET", f"/api/review-rounds/{ROUND}", headers={"X-Demo-User": "U-INS0007-CO"})[0], 401)

    def test_public_origin_is_exact_and_host_restricted(self):
        store = loader.build(":memory:")
        server = serve(store, 0, public_origin="https://demo.example")
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def request(host, origin=None):
            headers = {"Host": host, "X-Demo-User": "U-TERESA"}
            if origin:
                headers["Origin"] = origin
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request("GET", "/api/session", headers=headers)
            response = conn.getresponse()
            response.read()
            conn.close()
            return response.status

        try:
            self.assertEqual(request("demo.example", "https://demo.example"), 200)
            self.assertEqual(request("demo.example", "https://evil.example"), 403)
            self.assertEqual(request("evil.example"), 403)
        finally:
            server.shutdown()
            server.server_close()
            store.close()

    def test_static_screen(self):
        status, _, raw = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"app.js", raw)


class SessionRegistryTests(unittest.TestCase):
    TOKEN_A = "10000000-0000-4000-8000-000000000001"
    TOKEN_B = "10000000-0000-4000-8000-000000000002"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = [0]
        self.sessions = SessionRegistry(self.tmp.name, idle_timeout=30, cleanup_interval=None,
                                        clock=lambda: self.now[0])

    def tearDown(self):
        self.sessions.close()
        self.tmp.cleanup()

    def test_sessions_are_isolated_and_expire_back_to_seed(self):
        with self.sessions.access(self.TOKEN_A) as first:
            first.store.set_setting("session-test", "changed")
            first_path = first.store.path
        with self.sessions.access(self.TOKEN_B) as second:
            self.assertIsNone(second.store.setting("session-test"))
            self.assertEqual(second.case_view("CON-0001", "U-LARA")["currentRound"], ROUND)
        self.now[0] = 31
        self.assertEqual(self.sessions.cleanup_idle(), 2)
        self.assertFalse(os.path.exists(first_path))
        with self.assertRaises(DomainError) as error:
            with self.sessions.access(self.TOKEN_A, create=False):
                pass
        self.assertEqual(error.exception.code, "SESSION_EXPIRED")
        with self.sessions.access(self.TOKEN_A) as fresh:
            self.assertIsNone(fresh.store.setting("session-test"))
            self.assertNotEqual(fresh.store.path, first_path)

    def test_bad_session_token_is_rejected(self):
        with self.assertRaises(DomainError) as error:
            with self.sessions.access("../record.sqlite"):
                pass
        self.assertEqual(error.exception.code, "INVALID_SESSION")


class SessionHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.now = [0]
        cls.sessions = SessionRegistry(cls.tmp.name, idle_timeout=30, cleanup_interval=None,
                                       clock=lambda: cls.now[0])
        cls.server = serve(None, 0, sessions=cls.sessions)
        cls.port = cls.server.server_port
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.sessions.close()
        cls.tmp.cleanup()

    def call(self, path, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        request_headers = {"Host": f"127.0.0.1:{self.port}", "X-Demo-User": "U-TERESA", **(headers or {})}
        conn.request("GET", path, headers=request_headers)
        response = conn.getresponse()
        result = response.status, response.getheader("Set-Cookie"), response.read()
        conn.close()
        return result

    def test_session_cookie_bootstraps_and_scopes_api_requests(self):
        status, cookie, body = self.call("/api/session")
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertNotIn("Max-Age", cookie)
        self.assertEqual(json.loads(body)["user"]["id"], "U-TERESA")
        self.assertEqual(self.call("/api/work")[0], 401)
        token_a = cookie.split(";", 1)[0].split("=", 1)[1]
        with self.sessions.access(token_a) as first:
            first.store.set_setting("session-test", "changed")
        status, cookie_b, _ = self.call("/api/session")
        self.assertEqual(status, 200)
        token_b = cookie_b.split(";", 1)[0].split("=", 1)[1]
        with self.sessions.access(token_b) as second:
            self.assertIsNone(second.store.setting("session-test"))
        status, renewed_cookie, body = self.call("/api/work", {"Cookie": cookie.split(";", 1)[0]})
        self.assertEqual(status, 200)
        self.assertIsNone(renewed_cookie)
        self.assertIn(b"CON-0001", body)
        self.now[0] = 31
        status, _, body = self.call("/api/work", {"Cookie": cookie.split(";", 1)[0]})
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body)["error"]["code"], "SESSION_EXPIRED")
        status, renewed_cookie, _ = self.call("/api/session", {"Cookie": cookie.split(";", 1)[0]})
        self.assertEqual(status, 200)
        self.assertIsNone(renewed_cookie)
        with self.sessions.access(token_a) as fresh:
            self.assertIsNone(fresh.store.setting("session-test"))


if __name__ == "__main__":
    unittest.main()
