"""Demo plumbing: reset the record without restarting the server, and checkpoints that start the
CON-0001 case at a later stage.

A checkpoint rebuilds the record from data/synthetic, then replays the steps a presenter would
otherwise click through, as the same people, through the same service commands. Nothing is
written around the service, so the record holds the ordinary audit entries for each replayed
step, plus one ``demo.checkpoint`` entry on the case that says which steps were replayed.
"""
import itertools
import uuid

from . import loader
from .core import require
from .service import Service

CASE = "CON-0001"
ROUND = "RND-INS-0007-2026Q3-1"
SME = "/entries/6c945c82-c770-58d8-99d0-ccd47474bba1--credit"
AMENDMENT_AT = "2026-12-16T10:45:00+08:00"
LAST_PROOF_AT = "2027-01-12T15:20:00+08:00"

CHECKPOINTS = [
    {"id": "start", "label": "The start", "stage": "03", "user": "U-TERESA", "route": f"#/case/{CASE}/review",
     "detail": "16 Dec 2026, 09:00. Lara has resubmitted v2; Teresa has not run the comment check."},
    {"id": "04", "label": "Stage 04, RAM approved", "stage": "04", "user": "U-LARA", "route": f"#/case/{CASE}/action",
     "detail": "Round 1 checked, the amended return released, v2 returned, v3 revised with the amended figures and "
               "approved by Teresa. Lara can draft the action."},
    {"id": "05", "label": "Stage 05, action issued", "stage": "05", "user": "U-LARA", "route": f"#/case/{CASE}/verify",
     "detail": "As stage 04, plus ACT-0002 drafted with three requirements and authorised by Antonio. The bank's "
               "proofs arrive as the clock moves."},
    {"id": "06", "label": "Stage 06, obligations verified", "stage": "06", "user": "U-LARA", "route": f"#/case/{CASE}/close",
     "detail": "As stage 05, plus the three proofs received by 12 Jan 2027, checked, and each obligation marked "
               "satisfied. Lara can recommend closure."},
]
BY_ID = {c["id"]: c for c in CHECKPOINTS}
REASONS = {"C9": "Confirmed on the 15 December call; note filed."}


class Replay:
    """Runs the case's steps through the service, each with its own idempotency key."""

    def __init__(self, svc):
        self.svc, self._n, self._run = svc, itertools.count(1), uuid.uuid4().hex[:8]

    def key(self):
        return f"demo-{self._run}-{next(self._n):05d}"

    # -- stage 03: the review loop, as in the app README ------------------------------------------
    def approve_ram(self):
        svc, rv = self.svc, self.svc.round_view
        svc.run_check(ROUND, "U-TERESA", rv(ROUND, "U-TERESA")["revision"], self.key())
        v = rv(ROUND, "U-TERESA")
        resolved = [c["comment_id"] for c in v["comments"] if c["agent"]["status"] == "resolved"]
        svc.decide(ROUND, "U-TERESA", v["revision"], self.key(), {"commentIds": resolved, "decision": "close"})
        svc.advance_clock("U-TERESA", AMENDMENT_AT, self.key())
        svc.run_check(ROUND, "U-TERESA", rv(ROUND, "U-TERESA")["revision"], self.key())
        r2 = svc.return_round(ROUND, "U-TERESA", rv(ROUND, "U-TERESA")["revision"], self.key(), {"newComments": [
            {"target": "/ilsWriteUps/Earnings",
             "text": "Use the amended return's figures for ROA and credit cost in the Earnings write-up."}]})["round"]
        lara = rv(r2, "U-LARA")
        finding = next(c for c in lara["comments"] if c["label"] == "C7")["paths"][0]["after"][0]["id"]
        edits = [
            {"op": "set_text", "path": f"{SME}/notebooks/qrm/cards/CARD-SME-QRM-2/text", "value":
             "NPL coverage fell from 92% to 75% on the amended return. Allowances have not kept pace with the growth in "
             "restructured loans, and provisioning is only partly adequate. The provisioning policy for restructured "
             "accounts has not changed since 2024."},
            {"op": "set_text", "path": f"/assessmentRecords/{finding}/x_proposedAction/targetDate", "value": "2027-03-31"},
            {"op": "set_text", "path": "/entries/alm-liquidity--liquidity/notebooks/inherentRisk/cards/CARD-LIQ-1/text",
             "value": "Liquid assets cover 28% of deposits, against a thrift median of 27%. Funding is mostly retail "
                      "deposits, which were stable over the year."},
            {"op": "set_text", "path": "/ilsWriteUps/Earnings", "value":
             "On the amended return, ROA fell to 0.09% year to date and credit cost rose from 0.9% to 2.9%."},
            {"op": "set_rating", "path": "/institutionalSupport/Earnings", "value": 2},
        ]
        for op in edits:
            self.edit(r2, op)
        draft = svc.store.get("RamDraft", f"DRAFT-{r2}")
        for cid in svc._changed_figures(draft["doc"], draft["institutionId"]):
            self.edit(r2, {"op": "refresh_citation", "citationId": cid})
        for c in lara["comments"]:
            self.edit(r2, {"op": "set_response", "commentId": c["comment_id"], "text": "Revised in v3."})
        svc.submit_draft(r2, "U-LARA", rv(r2, "U-LARA")["draft"]["revision"], self.key())
        svc.run_check(r2, "U-TERESA", rv(r2, "U-TERESA")["revision"], self.key())
        v = rv(r2, "U-TERESA")
        resolved = [c["comment_id"] for c in v["comments"] if c["agent"]["status"] == "resolved"]
        rev = svc.decide(r2, "U-TERESA", v["revision"], self.key(), {"commentIds": resolved, "decision": "close"})["revision"]
        for c in v["comments"]:
            if c["comment_id"] not in resolved:
                rev = svc.decide(r2, "U-TERESA", rev, self.key(), {"commentId": c["comment_id"], "decision": "close",
                                                                  "reason": REASONS.get(c["label"], "Accepted for this cycle.")})["revision"]
        case = svc.case_view(CASE, "U-TERESA")
        gates = {g["id"]: g["state"] for g in case["approval"]["gates"]}
        asm = case["assessment"]
        body = {"versionId": asm["versions"][-1]["version_id"]}
        if gates.get("stale") == "reason":
            body["staleReason"] = "The SME rating rests on the restructuring trend, not on the replaced figures."
        if gates.get("peer") == "reason":
            body["peerReason"] = "The peer bank's lower rating reflects a different credit mix."
        svc.approve(asm["id"], "U-TERESA", asm["revision"], self.key(), body)

    def edit(self, rid, op):
        draft = self.svc.round_view(rid, "U-LARA")["draft"]
        return self.svc.edit_draft(rid, "U-LARA", draft["revision"], self.key(), op)

    # -- stage 04: the action, authorised and issued ----------------------------------------------
    def issue_action(self):
        svc = self.svc
        case = svc.case_view(CASE, "U-LARA")
        aid = svc.draft_action(CASE, "U-LARA", case["revision"], self.key())["action"]
        finding = svc.case_view(CASE, "U-LARA")["stage04"]["action"]["basis"]["findings"][0]["id"]
        for op in ({"op": "set_requirement", "requirementId": "R1", "type": "board_resolution",
                    "text": "Submit a Board resolution approving a monitoring framework for restructured accounts."},
                   {"op": "add_requirement"},
                   {"op": "set_requirement", "requirementId": "R2", "type": "monitoring_report", "findingId": finding,
                    "text": "Submit the re-default monitoring report on restructured accounts."},
                   {"op": "add_requirement"},
                   {"op": "set_requirement", "requirementId": "R3", "type": "policy_update", "findingId": finding,
                    "text": "Submit the revised restructuring policy, approved by the Board."}):
            rev = svc.case_view(CASE, "U-LARA")["stage04"]["action"]["revision"]
            svc.edit_action(aid, "U-LARA", rev, self.key(), op)
        rev = svc.case_view(CASE, "U-LARA")["stage04"]["action"]["revision"]
        svc.submit_action(aid, "U-LARA", rev, self.key())
        act = svc.case_view(CASE, "U-ANTONIO")["stage04"]["action"]
        svc.decide_action(aid, "U-ANTONIO", act["revision"], self.key(),
                          {"decision": "authorise", "version": act["versions"][-1]["version"]})
        return aid

    # -- stage 05: the bank's proof, checked and verified -------------------------------------------
    def verify_all(self, to=LAST_PROOF_AT):
        svc = self.svc
        if svc.clock() < to:
            svc.advance_clock("U-LARA", to, self.key())
        s5 = svc.case_view(CASE, "U-LARA")["stage05"]
        svc.run_proof_check(s5["actionId"], "U-LARA", s5["revision"], self.key())
        for o in svc.case_view(CASE, "U-LARA")["stage05"]["obligations"]:
            if o["status"] != "satisfied":
                s5 = svc.case_view(CASE, "U-LARA")["stage05"]
                svc.decide_obligation(s5["actionId"], "U-LARA", s5["revision"], self.key(),
                                      {"obligationId": o["id"], "decision": "satisfied"})


def run_checkpoint(svc, checkpoint, user_id):
    """Replay the steps up to a checkpoint on a fresh record, and say so on the case's record."""
    cp = BY_ID[checkpoint]
    replay = Replay(svc)
    if checkpoint != "start":  # each step commits on its own, as a command does
        replay.approve_ram()
    if checkpoint in ("05", "06"):
        replay.issue_action()
    if checkpoint == "06":
        replay.verify_all()
    with svc.store.transaction():
        svc.store.set_setting("demo_reset", {"checkpoint": checkpoint, "label": cp["label"], "by": user_id})
        if checkpoint != "start":
            svc.store.audit(svc.clock(), user_id, "demo.checkpoint", CASE, "INS-0007",
                            f"The steps before this entry were replayed by the demo to reach \u201c{cp['label']}\u201d, "
                            "not done live.",
                            {"checkpoint": checkpoint})
    return svc


def reset(svc, checkpoint, user_id):
    """Rebuild the record from the fixtures in place and return a new service on it."""
    require(checkpoint in BY_ID, 422, "UNKNOWN_CHECKPOINT", f"Choose one of: {', '.join(BY_ID)}.")
    svc.user(user_id)
    path = svc.store.path
    svc.store.close()
    fresh = Service(loader.build(path))
    return run_checkpoint(fresh, checkpoint, user_id)
