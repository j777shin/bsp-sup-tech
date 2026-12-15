"""Read models and commands for the prototype.

Indicators are computed here from FRP account values in the record (tools/frp_core), never
loaded as ready-made ratios. Commands check the caller's role, the record's revision
(If-Match) and an idempotency key, and write the audit log. Times are the demo clock's.
"""
import json
import os
import sys

from .core import DomainError, require

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for p in (os.path.join(ROOT, "tools", "frp_core"), os.path.join(ROOT, "tools", "ram")):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.agents import comment_resolution as cr  # noqa: E402
from frp_core import evaluate_indicator, load_indicators, load_slice, percentile  # noqa: E402
import ram_engine  # noqa: E402

CONTEXT_INDICATORS = ["restructured_share", "npl_ratio", "npl_coverage", "past_due_ratio", "credit_cost", "roa",
                      "liquid_assets_to_deposits"]
STAGES = [("01", "Sense & prioritise", ("signal.raised", "concern.opened")),
          ("02", "Choose & clarify", ("request.sent", "reply.received")),
          ("03", "Assess & reconcile", ("agent.draft_produced", "ram.submitted", "ram.returned", "agent.run",
                                        "review.reopened", "review.comment_decided")),
          ("04", "Authorise & issue", ("action.approved", "action.issued")),
          ("05", "Verify & resolve", ("proof.submitted",)),
          ("06", "Close & learn", ("concern.closed",))]


class Service:
    def __init__(self, store):
        self.store = store
        self.core = load_slice(os.path.join(ROOT, "config/frp/core_slice_v1.json"),
                               os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
        _, defs = load_indicators(os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"), self.core)
        self.defs = {d["id"]: d for d in defs}
        with open(os.path.join(ROOT, "config/agents/comment_resolution_v1.json"), encoding="utf-8") as f:
            self.card = json.load(f)
        method, _ = ram_engine.load_methodology()
        self.labels = {scale: {lvl["score"]: lvl["label"] for lvl in ram_engine._levels(method, scale)}
                       for scale in ("inherentRisk", "qrm", "composite")}
        self._cache = {}

    # -- clock, identity -------------------------------------------------------------------
    def clock(self):
        return self.store.setting("clock")

    def user(self, user_id):
        u = self.store.get("User", user_id or "")
        require(u is not None and u["side"] == "bsp", 401, "UNKNOWN_USER", "Choose a BSP demo user.")
        return u

    def session(self, user_id):
        users = [u for u in self.store.list("User") if u["side"] == "bsp"]
        pending = [a for a in self.store.setting("scheduled_arrivals", []) if a["at"] > self.clock()]
        return {"user": self.store.get("User", user_id) if user_id else None, "users": users, "clock": self.clock(),
                "nextArrival": pending[0] if pending else None,
                "notice": "Synthetic data. Every bank, figure and document is fictional."}

    # -- FRP views --------------------------------------------------------------------------
    def _subs(self, iid):
        clock = self.clock()
        return sorted((s for s in self.store.list("Submission", iid) if s["status"] == "accepted" and s["submitted_at"] <= clock),
                      key=lambda s: (s["period"], s["version"]))

    def _values(self, sid):
        if sid not in self._cache:
            self._cache[sid] = self.store.values(sid)
        return self._cache[sid]

    def series(self, iid, which="locked"):
        chosen = {}
        for s in self._subs(iid):
            if which == "latest" or s["period"] not in chosen:
                chosen[s["period"]] = s
        return chosen

    def indicator(self, iid, period, ind, which="locked", submission_id=None):
        chosen = self.series(iid, which)
        vals = {p: self._values(s["submission_id"]) for p, s in chosen.items()}
        if submission_id:
            vals[period] = self._values(submission_id)
        v, _ = evaluate_indicator(self.defs[ind], vals, period)
        return None if v is None else round(v, 6)

    def peer_median(self, group, period, ind):
        vals = [self.indicator(i["id"], period, ind) for i in self.store.list("Institution") if i["peer_group"] == group]
        vals = [v for v in vals if v is not None]
        return round(percentile(vals, 0.5), 6) if vals else None

    def superseded(self):
        clock, out = self.clock(), {}
        for s in self.store.list("Submission"):
            if s["supersedes"] and s["status"] == "accepted" and s["submitted_at"] <= clock:
                old = self.store.get("Submission", s["supersedes"])
                if old and old["status"] == "accepted":
                    out[old["submission_id"]] = s["submission_id"]
        return out

    # -- review round -----------------------------------------------------------------------
    def _round(self, round_id):
        rnd = self.store.get("ReviewRound", round_id)
        require(rnd, 404, "NOT_FOUND", "No such review round.")
        asm = self.store.get("Assessment", rnd["assessment_id"])
        before = self.store.get("RamVersion", rnd["ram_version_id"])
        after = self.store.get("RamVersion", rnd["resubmitted_version_id"])
        return rnd, asm, before, after

    def _ram_summary(self, doc):
        o = doc["outputs"]
        return {"id": doc["id"], "status": doc["assessment"]["status"], "date": doc["assessment"]["assessmentDate"],
                "compositeRating": o["compositeRating"], "overallNetRisk": self.labels["inherentRisk"].get(o["overallNetRisk"]),
                "overallSupport": self.labels["qrm"].get(o["overallSupport"]), "supportOverridden": o["overallSupportOverridden"],
                "basis": doc["x_prototype"]["basisSubmissions"]}

    def _citations(self, docs, iid):
        superseded, out = self.superseded(), {}
        for doc in docs:
            for _, c in cr.walk(doc):
                if not (isinstance(c, dict) and c.get("kind") in cr.CITATION_KINDS and "id" in c) or c["id"] in out:
                    continue
                item = {"id": c["id"], "kind": c["kind"]}
                if c["kind"] == "frp_indicator":
                    sub = self.store.get("Submission", c["submissionId"])
                    item.update({"indicator": c["indicator"], "name": self.defs[c["indicator"]]["name"], "value": c["value"],
                                 "period": sub["period"], "submissionId": c["submissionId"], "version": sub["version"],
                                 "lines": c["lines"]})
                    if c["submissionId"] in superseded:
                        newer = self.store.get("Submission", superseded[c["submissionId"]])
                        item["stale"] = {"submissionId": newer["submission_id"], "receivedAt": newer["submitted_at"],
                                         "value": self.indicator(iid, sub["period"], c["indicator"],
                                                                 submission_id=newer["submission_id"])}
                elif c["kind"] == "peer_statistic":
                    item.update({"indicator": c["indicator"], "name": self.defs[c["indicator"]]["name"], "value": c["value"],
                                 "period": c["period"], "peerGroup": c["peerGroup"], "statistic": c["statistic"]})
                else:
                    p = self.store.get("Passage", c["passageId"])
                    d = self.store.get("Document", p["document_id"]) if p else None
                    item.update({"passageId": c["passageId"], "text": p["text"] if p else None,
                                 "document": d["title"] if d else None, "documentDate": d["date"] if d else None,
                                 "assertsCitedFact": bool(p and c["factId"] in p["asserts"])})
                out[c["id"]] = item
        return out

    def _ratings(self, docs):
        out = {}
        for role, doc in docs.items():
            if not doc:
                continue
            acts = {a["id"]: a for a in doc["activities"]}
            for e in doc["entries"]:
                r = out.setdefault(e["id"], {"activity": acts[e["activityId"]]["name"], "riskArea": e["riskAreaId"]})
                r[role] = {"inherentRisk": e["inherentRisk"], "qrm": e["qrm"], "netRisk": e["netRisk"]}
            for k, v in doc["institutionalSupport"].items():
                out.setdefault(f"support:{k}", {"activity": "Institutional support", "riskArea": k})[role] = {"rating": v}
        return out

    def _stages(self, subjects):
        rows = self.store.audit_rows(subjects)
        out = []
        for code, name, actions in STAGES:
            hits = [r for r in rows if r["action"] in actions]
            out.append({"code": code, "name": name, "started": hits[0]["at"] if hits else None,
                        "last": hits[-1]["at"] if hits else None})
        current = max((i for i, s in enumerate(out) if s["started"]), default=0)
        for i, s in enumerate(out):
            s["state"] = "done" if i < current else "current" if i == current else "later"
        return out

    def round_view(self, round_id, user_id):
        user = self.user(user_id)
        rnd, asm, before, after = self._round(round_id)
        iid = asm["institutionId"]
        inst = self.store.get("Institution", iid)
        prior_asm = self.store.get("Assessment", asm.get("prior_assessment_id") or "")
        prior = self.store.get("RamVersion", prior_asm["versions"][-1]["version_id"]) if prior_asm else None
        concern = self.store.get("Concern", asm.get("concern_id") or "")
        runs = [self.store.get("AgentRun", r["id"]) for r in rnd["agentRuns"]]
        latest = runs[-1] if runs else None
        by_comment = {i["comment_id"]: i for i in latest["items"]} if latest else {}
        responses = {r["comment_id"]: r["text"] for r in rnd["responses"]}
        users = {u["id"]: u for u in self.store.list("User")}
        comments = []
        for c in rnd["comments"]:
            paths = cr.related_paths(c["target"])
            comments.append({**c, "authorName": users[c["author"]]["name"], "response": responses.get(c["comment_id"]),
                             "paths": [{"path": p, "before": cr.resolve(before, p), "after": cr.resolve(after, p)} for p in paths],
                             "agent": by_comment.get(c["comment_id"]), "decision": rnd["decisions"].get(c["comment_id"])})
        current = asm["period"]
        group = inst["peer_group"]
        prior_period = prior["x_prototype"]["period"] if prior else None
        context = []
        for ind in CONTEXT_INDICATORS:
            row = {"indicator": ind, "name": self.defs[ind]["name"], "worse": self.defs[ind].get("worse"),
                   "prior": self.indicator(iid, prior_period, ind) if prior_period else None,
                   "current": self.indicator(iid, current, ind), "latest": self.indicator(iid, current, ind, "latest"),
                   "peerMedian": self.peer_median(group, current, ind)}
            context.append(row)
        subjects = {round_id, rnd["ram_version_id"], rnd["resubmitted_version_id"], asm["id"]}
        if concern:
            subjects |= {concern["id"], *concern.get("sources", [])}
            subjects |= {r["id"] for r in self.store.list("Request", iid) if r["concern_id"] == concern["id"]}
            subjects |= {r["id"] for r in self.store.list("Reply") if r["request_id"] in subjects}
        return {
            "clock": self.clock(), "user": user, "revision": rnd["revision"], "round": {
                "id": rnd["id"], "status": rnd["status"], "returnedAt": rnd["returned_at"], "dueDate": rnd["due_date"],
                "resubmittedAt": rnd["resubmitted_at"], "reviewer": users[rnd["reviewer"]], "preparer": users[asm["preparer"]],
                "reopened": rnd.get("reopened")},
            "institution": inst, "concern": concern, "assessment": {"id": asm["id"], "period": current, "status": asm["status"]},
            "rams": {"prior": self._ram_summary(prior) if prior else None, "before": self._ram_summary(before),
                     "after": self._ram_summary(after)},
            "comments": comments, "citations": self._citations([d for d in (before, after) if d], iid),
            "ratings": self._ratings({"prior": prior, "before": before, "after": after}),
            "labels": self.labels, "context": {"priorPeriod": prior_period, "period": current, "peerGroup": group,
                                               "rows": context},
            "run": latest and {k: latest[k] for k in ("id", "outcome", "run_at", "open_items", "blocked_on", "trace",
                                                      "notifications", "inputs", "agent_version", "autonomy")},
            "runCount": len(runs), "card": {k: self.card[k] for k in ("name", "autonomy", "job", "must_not", "fallback")},
            "stages": self._stages(subjects),
            "can": {"runCheck": user["id"] in (rnd["reviewer"], asm["preparer"]), "decide": user["id"] == rnd["reviewer"]},
        }

    # -- commands ---------------------------------------------------------------------------
    def run_check(self, round_id, user_id, if_match, key):
        user = self.user(user_id)
        rnd, asm, before, after = self._round(round_id)
        require(user["id"] in (rnd["reviewer"], asm["preparer"]), 403, "NOT_ALLOWED",
                "Only the preparer or the reviewer of this round can run the check.")

        def perform():
            fresh = self.store.get("ReviewRound", round_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The round changed since you loaded it. Reload.")
            passages = {p["id"]: p for p in self.store.list("Passage")}
            documents = {d["id"]: {**d, "institution_id": d["institutionId"] or ""} for d in self.store.list("Document")}
            clean = lambda d: {k: v for k, v in d.items() if k not in ("id", "institutionId", "revision")}
            run = cr.run(clean(before), clean(after), fresh["comments"], fresh["responses"],
                         {"passages": passages, "documents": documents}, owner=asm["preparer"], run_at=self.clock(),
                         card=self.card, superseded=self.superseded())
            run["id"] = f"{run['run_id']}-{len(fresh['agentRuns']) + 1}"
            run["requested_by"] = user["id"]
            self.store.create("AgentRun", run["id"], asm["institutionId"], run, immutable=True)
            fresh["agentRuns"].append({"id": run["id"], "outcome": run["outcome"], "at": run["run_at"], "by": user["id"]})
            fresh["status"] = {"BLOCKED": "blocked", "OPEN_ITEMS": "open_items", "ALL_RESOLVED": "all_resolved"}.get(
                run["outcome"], "check_failed")
            saved = self.store.save("ReviewRound", round_id, fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "agent.run", round_id, asm["institutionId"], None,
                             {"run": run["id"], "agent": cr.AGENT_ID, "outcome": run["outcome"], "open": run["open_items"],
                              "blocked": run["blocked_on"], "provider": run["inputs"]["provider"]})
            for n in run["notifications"]:
                if n["comments"]:
                    nid = f"NTF-{run['id']}"
                    self.store.create("Notification", nid, asm["institutionId"], {
                        "to": n["to"], "at": self.clock(), "subject": round_id, "run": run["id"],
                        "text": f"Comment check {run['outcome'].replace('_', ' ').lower()}: {len(n['comments'])} comment(s) need a person.",
                        "comments": n["comments"], "read": False})
                    self.store.audit(self.clock(), "U-AGENT-CR", "notification.sent", round_id, asm["institutionId"], None,
                                     {"to": n["to"], "notification": nid})
            return {"runId": run["id"], "outcome": run["outcome"], "revision": saved["revision"]}

        return self.store.command(user["id"], "run-check", round_id, key, {"ifMatch": if_match}, perform)

    def decide(self, round_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        rnd, asm, _, _ = self._round(round_id)
        require(user["id"] == rnd["reviewer"], 403, "NOT_ALLOWED", "Only the reviewer decides comments.")
        cid, decision, reason = payload.get("commentId"), payload.get("decision"), (payload.get("reason") or "").strip()
        require(any(c["comment_id"] == cid for c in rnd["comments"]), 422, "UNKNOWN_COMMENT", "No such comment in this round.")
        require(decision in ("close", "keep_open"), 422, "INVALID_DECISION", "Decide close or keep_open.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("ReviewRound", round_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The round changed since you loaded it. Reload.")
            run = self.store.get("AgentRun", fresh["agentRuns"][-1]["id"]) if fresh["agentRuns"] else None
            agent = next((i["status"] for i in run["items"] if i["comment_id"] == cid), None) if run else None
            disagrees = agent is not None and ((decision == "close" and agent != "resolved") or
                                               (decision == "keep_open" and agent == "resolved"))
            require(not disagrees or reason, 422, "REASON_REQUIRED",
                    "You're overruling the agent's finding on this comment. Say why, for the record.")
            fresh["decisions"][cid] = {"decision": decision, "reason": reason, "by": user["id"], "at": self.clock(),
                                       "agentStatus": agent, "agentRun": run["id"] if run else None, "overrulesAgent": disagrees}
            saved = self.store.save("ReviewRound", round_id, fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "review.comment_decided", round_id, asm["institutionId"], reason or None,
                             {"comment": cid, "decision": decision, "agentStatus": agent, "overrulesAgent": disagrees})
            return {"revision": saved["revision"], "decision": fresh["decisions"][cid]}

        return self.store.command(user["id"], "decide", round_id, key, payload | {"ifMatch": if_match}, perform)

    def advance_clock(self, user_id, to, key):
        user = self.user(user_id)
        clock = self.clock()
        require(isinstance(to, str) and len(to) == 25 and to > clock, 422, "INVALID_TIME",
                "Move the demo clock forward to a full timestamp, for example 2026-12-16T10:30:00+08:00.")

        def perform():
            self.store.set_setting("clock", to)
            self.store.audit(to, user["id"], "demo.clock_advanced", "DEMO-CLOCK", None, None, {"from": clock, "to": to})
            released = self.store.setting("released", [])
            for a in self.store.setting("scheduled_arrivals", []):
                if a["at"] <= to and a["submission_id"] not in released:
                    released.append(a["submission_id"])
                    sub = self.store.get("Submission", a["submission_id"])
                    self.store.audit(a["at"], "U-SYSTEM", "frp.amendment_received", a["submission_id"], sub["institution_id"],
                                     None, {"supersedes": a["supersedes"]})
                    self._reopen(a)
            self.store.set_setting("released", released)
            self._cache.clear()
            return {"clock": to, "released": released}

        return self.store.command(user["id"], "clock", "DEMO-CLOCK", key, {"to": to}, perform)

    def _reopen(self, arrival):
        for rnd in self.store.list("ReviewRound"):
            after = self.store.get("RamVersion", rnd["resubmitted_version_id"])
            if arrival["supersedes"] not in after["x_prototype"]["basisSubmissions"]:
                continue
            rnd["reopened"] = {"at": arrival["at"], "reason": "source_changed", "submission": arrival["submission_id"],
                               "supersedes": arrival["supersedes"]}
            rnd["status"] = "reopened"
            self.store.save("ReviewRound", rnd["id"], rnd, rnd["revision"])
            self.store.audit(arrival["at"], "U-SYSTEM", "review.reopened", rnd["id"], rnd["institutionId"], None,
                             {"because": arrival["submission_id"], "supersedes": arrival["supersedes"]})
            for to in (rnd["reviewer"], self.store.get("Assessment", rnd["assessment_id"])["preparer"]):
                nid = f"NTF-{rnd['id']}-reopened-{to}"
                self.store.create("Notification", nid, rnd["institutionId"], {
                    "to": to, "at": arrival["at"], "subject": rnd["id"], "read": False,
                    "text": f"{arrival['submission_id']} replaced the return the RAM cites. Review reopened; cited figures are stale."})

    def notifications(self, user_id):
        user = self.user(user_id)
        return sorted((n for n in self.store.list("Notification") if n["to"] == user["id"] and n["at"] <= self.clock()),
                      key=lambda n: n["at"], reverse=True)

    def audit(self, subject):
        return [r for r in self.store.audit_rows() if r["subject"] == subject or r["details"].get("run", "").startswith(subject)]

    def agent_run(self, run_id):
        run = self.store.get("AgentRun", run_id)
        require(run, 404, "NOT_FOUND", "No such run.")
        return run


__all__ = ["Service", "DomainError"]
