"""Read models and commands for the prototype.

Indicators are computed here from FRP account values in the record (tools/frp_core), never
loaded as ready-made ratios. Commands check the caller's role, the record's revision
(If-Match) and an idempotency key, and write the audit log. Times are the record's own: it stays
on the casework's date, 16 December 2026, and moves on only when the S2 amendment arrives.
"""
import copy
import datetime as dt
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

from . import drafts  # noqa: E402
from .actions import ActionsMixin  # noqa: E402
from .verification import VerificationMixin  # noqa: E402
from .closure import ClosureMixin  # noqa: E402

CONTEXT_INDICATORS = ["restructured_share", "npl_ratio", "npl_coverage", "past_due_ratio", "credit_cost", "roa",
                      "liquid_assets_to_deposits"]
STAGES = [("01", "Sense & prioritise", ("signal.raised", "concern.opened")),
          ("02", "Choose & clarify", ("request.sent", "reply.received", "reply.item_matched")),
          ("03", "Assess & reconcile", ("agent.draft_produced", "ram.submitted", "ram.returned", "agent.run",
                                        "review.reopened", "review.comment_decided", "ram.draft_edited", "ram.approved")),
          ("04", "Authorise & issue", ("action.drafted", "action.submitted", "action.returned", "action.approved",
                                       "action.issued")),
          ("05", "Verify & resolve", ("proof.submitted", "proof.checked", "extension.requested", "extension.approved",
                                      "extension.denied", "obligation.verified", "obligation.correction_requested")),
          ("06", "Close & learn", ("closure.recommended", "closure.returned", "concern.closed", "record.updated",
                                   "records.package_built", "records.accepted"))]
CLOSED_ROUND = ("returned", "approved")
# The peer check compares banks on these, each scaled by its spread in the peer group.
PEER_INDICATORS = ["npl_ratio", "npl_coverage", "restructured_share", "roa", "equity_to_assets",
                   "liquid_assets_to_deposits", "cost_to_income"]
PEER_SIMILAR = 0.5


def add_working_days(date, n):
    """Monday to Friday; holidays are not modelled (config/reference/authority_v1.json says so)."""
    d = dt.date.fromisoformat(date)
    while n:
        d += dt.timedelta(days=1)
        n -= d.weekday() < 5
    return d.isoformat()


def _pct(v):
    if v is None:
        return "n/a"
    return f"{v * 100:.2f}%" if abs(v) < 0.02 else f"{v * 100:.1f}%"


class Service(ActionsMixin, VerificationMixin, ClosureMixin):
    def __init__(self, store):
        self.store = store
        self.core = load_slice(os.path.join(ROOT, "config/frp/core_slice_v1.json"),
                               os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
        _, defs = load_indicators(os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"), self.core)
        self.defs = {d["id"]: d for d in defs}
        with open(os.path.join(ROOT, "config/agents/comment_resolution_v1.json"), encoding="utf-8") as f:
            self.card = json.load(f)
        self.methodology = ram_engine.load_methodology()
        method = self.methodology[0]
        with open(os.path.join(ROOT, "config/reference/authority_v1.json"), encoding="utf-8") as f:
            self.authority = json.load(f)
        with open(os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"), encoding="utf-8") as f:
            rules = json.load(f)["signal_rules"]
        self.signal_rules = {r["id"]: r for r in rules["rules"]}
        self.signal_rules_status = rules["status"]
        self.labels = {scale: {lvl["score"]: lvl["label"] for lvl in ram_engine._levels(method, scale)}
                       for scale in ("inherentRisk", "qrm", "composite")}
        self._load_verification(ROOT)
        self._load_closure(ROOT)
        self._cache = {}

    _add_days = staticmethod(add_working_days)

    # -- clock, identity -------------------------------------------------------------------
    def clock(self):
        return self.store.setting("clock")

    def user(self, user_id):
        u = self.store.get("User", user_id or "")
        require(u is not None and u["side"] == "bsp", 401, "UNKNOWN_USER", "Choose a BSP demo user.")
        return u

    def session(self, user_id):
        users = [u for u in self.store.list("User") if u["side"] == "bsp"]
        return {"user": self.store.get("User", user_id) if user_id else None, "users": users, "clock": self.clock(),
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

    # -- shared pieces ----------------------------------------------------------------------
    def _today(self):
        return self.clock()[:10]

    def _round(self, round_id):
        rnd = self.store.get("ReviewRound", round_id)
        require(rnd, 404, "NOT_FOUND", "No such review round.")
        asm = self.store.get("Assessment", rnd["assessment_id"])
        before = self.store.get("RamVersion", rnd["ram_version_id"])
        after = self.store.get("RamVersion", rnd.get("resubmitted_version_id") or "")
        return rnd, asm, before, after

    def _open_round(self, rnd, need_resubmission=True):
        require(rnd["status"] not in CLOSED_ROUND, 409, "ROUND_CLOSED",
                "This round is closed. Open the latest round for this assessment.")
        require(not need_resubmission or rnd.get("resubmitted_version_id"), 409, "NOT_RESUBMITTED",
                "The preparer hasn't resubmitted this round yet.")

    def _rounds(self, asm_id):
        return sorted((r for r in self.store.list("ReviewRound") if r["assessment_id"] == asm_id),
                      key=lambda r: r.get("number", 1))

    def _draft(self, rnd):
        return self.store.get("RamDraft", rnd.get("draft_id") or "")

    def _version_doc(self, vid):
        doc = self.store.get("RamVersion", vid or "")
        return doc and {k: v for k, v in doc.items() if k not in ("id", "institutionId", "revision")}

    def _ram_summary(self, doc, status=None):
        o = doc["outputs"]
        return {"id": doc["assessment"]["id"], "status": status or doc["assessment"]["status"],
                "date": doc["assessment"]["assessmentDate"], "compositeRating": o["compositeRating"],
                "overallNetRisk": self.labels["inherentRisk"].get(o["overallNetRisk"]),
                "overallSupport": self.labels["qrm"].get(o["overallSupport"]),
                "calculatedSupport": self.labels["qrm"].get(o["calculatedOverallSupport"]),
                "supportOverridden": o["overallSupportOverridden"], "override": doc.get("overallIlsOverride"),
                "basis": doc["x_prototype"]["basisSubmissions"], "period": doc["x_prototype"]["period"]}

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
                        value = self.indicator(iid, sub["period"], c["indicator"], submission_id=newer["submission_id"])
                        item["stale"] = {"submissionId": newer["submission_id"], "receivedAt": newer["submitted_at"],
                                         "value": value, "changed": value is None or abs(value - c["value"]) > 5e-7}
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

    def _changed_figures(self, doc, iid):
        return {k: c for k, c in self._citations([doc], iid).items() if c.get("stale", {}).get("changed")}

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

    def _context(self, iid, group, prior_period, period):
        return [{"indicator": ind, "name": self.defs[ind]["name"], "worse": self.defs[ind].get("worse"),
                 "prior": self.indicator(iid, prior_period, ind) if prior_period else None,
                 "current": self.indicator(iid, period, ind), "latest": self.indicator(iid, period, ind, "latest"),
                 "peerMedian": self.peer_median(group, period, ind)} for ind in CONTEXT_INDICATORS]

    def _prior_ram(self, asm):
        """The last approved RAM of an earlier period: the one R21 compares against."""
        prior_asm = self.store.get("Assessment", asm.get("prior_assessment_id") or "")
        if not prior_asm:
            earlier = [a for a in self.store.list("Assessment", asm["institutionId"])
                       if a["period"] < asm["period"] and a["status"] == "approved"]
            prior_asm = max(earlier, key=lambda a: a["period"]) if earlier else None
        if not prior_asm:
            return None
        approved = [v for v in prior_asm["versions"] if v["status"] == "approved"]
        return self._version_doc(approved[-1]["version_id"]) if approved else None

    def _stages(self, subjects, floor=None, closed=False):
        rows = self.store.audit_rows(subjects)
        out = []
        for code, name, actions in STAGES:
            hits = [r for r in rows if r["action"] in actions]
            out.append({"code": code, "name": name, "started": hits[0]["at"] if hits else None,
                        "last": hits[-1]["at"] if hits else None})
        current = max((i for i, s in enumerate(out) if s["started"]), default=0)
        if floor:
            current = max(current, next((i for i, s in enumerate(out) if s["code"] == floor), 0))
        for i, s in enumerate(out):
            s["state"] = "done" if i < current or (closed and s["started"]) else "current" if i == current else "later"
        return out

    def _notify(self, nid, to, iid, subject, text, **extra):
        self.store.create("Notification", nid, iid, {"to": to, "at": self.clock(), "subject": subject, "text": text,
                                                     "read": False, **extra})
        self.store.audit(self.clock(), "U-SYSTEM", "notification.sent", subject, iid, None, {"to": to, "notification": nid})

    # -- citation sources the preparer can add ---------------------------------------------
    def _cite_frp(self, sub, ind):
        d = self.defs[ind]
        lines = set()
        for key in ("num", "den", "value", "total"):
            lines |= {i for _, i in d.get(key) or []}
        for part in d.get("parts") or []:
            lines |= {i for _, i in part}
        value = self.indicator(sub["institution_id"], sub["period"], ind, submission_id=sub["submission_id"])
        return {"id": f"CIT-{sub['institution_id']}-{sub['period']}-v{sub['version']}-{ind}", "kind": "frp_indicator",
                "submissionId": sub["submission_id"], "indicator": ind, "value": value, "lines": sorted(lines)}

    def citation_options(self, iid, period, prior_period):
        inst = self.store.get("Institution", iid)
        out = []
        latest, locked = self.series(iid, "latest"), self.series(iid)
        for ind in CONTEXT_INDICATORS:
            name = self.defs[ind]["name"]
            if period in latest:
                sub = latest[period]
                cit = self._cite_frp(sub, ind)
                if cit["value"] is not None:
                    out.append({"id": cit["id"], "group": f"FRP {period}, return v{sub['version']}",
                                "label": name, "value": cit["value"], "citation": cit})
            if prior_period in locked:
                cit = self._cite_frp(locked[prior_period], ind)
                if cit["value"] is not None:
                    out.append({"id": cit["id"], "group": f"FRP {prior_period} (last approved RAM)", "label": name,
                                "value": cit["value"], "citation": cit})
            med = self.peer_median(inst["peer_group"], period, ind)
            if med is not None:
                cit = {"id": f"CIT-PEER-{inst['peer_group']}-{period}-{ind}-median", "kind": "peer_statistic",
                       "peerGroup": inst["peer_group"], "period": period, "indicator": ind, "statistic": "median",
                       "value": med, "view": "locked"}
                out.append({"id": cit["id"], "group": f"Peer median, {inst['peer_group']} {period}", "label": name,
                            "value": med, "citation": cit})
        docs = {d["id"]: d for d in self.store.list("Document", iid) if d["date"] <= self._today()}
        for p in sorted(self.store.list("Passage"), key=lambda p: p["id"]):
            d = docs.get(p["document_id"])
            if d and p.get("asserts"):
                cit = {"id": f"CIT-{p['id']}", "kind": "passage", "passageId": p["id"], "factId": p["asserts"][0]}
                out.append({"id": cit["id"], "group": f"{d['title']} ({d['date']})", "label": p["text"], "citation": cit})
        return out

    # -- peer check (S3) ---------------------------------------------------------------------
    def _reference_ram(self, iid, period):
        """A peer's RAM to compare against: approved for the same period, else its most recent approved one."""
        best = None
        for a in self.store.list("Assessment", iid):
            ok = [v for v in a["versions"] if v["status"] == "approved"]
            if ok and (best is None or (a["period"] == period, a["period"]) > (best[0]["period"] == period, best[0]["period"])):
                best = (a, ok[-1])
        if not best:
            return None
        doc = self._version_doc(best[1]["version_id"])
        return {"id": best[1]["version_id"], "period": best[0]["period"], "compositeRating": doc["outputs"]["compositeRating"],
                "approvedBy": best[1]["decided_by"], "approvedAt": best[1]["decided_at"],
                "supportOverridden": doc["outputs"]["overallSupportOverridden"], "override": doc.get("overallIlsOverride")}

    def peer_check(self, iid, period, composite):
        group = self.store.get("Institution", iid)["peer_group"]
        insts = [i for i in self.store.list("Institution") if i["peer_group"] == group]
        vals = {i["id"]: {k: self.indicator(i["id"], period, k) for k in PEER_INDICATORS} for i in insts}
        scale = {}
        for k in PEER_INDICATORS:
            xs = sorted(v[k] for v in vals.values() if v[k] is not None)
            if xs:
                med = percentile(xs, 0.5)
                mad = percentile(sorted(abs(x - med) for x in xs), 0.5)
                scale[k] = max(1.4826 * mad, 0.1 * abs(med)) or None
        peers = []
        for i in insts:
            if i["id"] == iid:
                continue
            ks = [k for k in PEER_INDICATORS if scale.get(k) and vals[iid][k] is not None and vals[i["id"]][k] is not None]
            if not ks:
                continue
            dist = sum(abs(vals[iid][k] - vals[i["id"]][k]) / scale[k] for k in ks) / len(ks)
            ram = self._reference_ram(i["id"], period)
            similar = dist < PEER_SIMILAR
            peers.append({"institution": i["id"], "name": i["name"], "distance": round(dist, 2), "similar": similar,
                          "ram": ram, "flagged": bool(similar and ram and ram["compositeRating"] != composite),
                          "rows": [{"indicator": k, "name": self.defs[k]["name"], "self": vals[iid][k],
                                    "peer": vals[i["id"]][k]} for k in ks] if similar else []})
        peers.sort(key=lambda p: p["distance"])
        return {"peerGroup": group, "period": period, "composite": composite, "threshold": PEER_SIMILAR,
                "indicators": [self.defs[k]["name"] for k in PEER_INDICATORS], "peers": peers,
                "flagged": [p["institution"] for p in peers if p["flagged"]],
                "method": (f"Mean distance over {len(PEER_INDICATORS)} indicators, each scaled by its spread in the group "
                           f"(1.4826 × median absolute deviation, at least 10% of the median). Below {PEER_SIMILAR} counts "
                           "as similar; a similar bank with a different composite rating is flagged.")}

    # -- approval gates --------------------------------------------------------------------
    def _approval(self, asm, user, peer_reason="", stale_reason=""):
        latest = asm["versions"][-1]
        vid = latest["version_id"]
        doc = self._version_doc(vid)
        inst = self.store.get("Institution", asm["institutionId"])
        need = self.authority["approvals"]["ram_approval"][inst["peer_group"]]
        holders = [u["name"] for u in self.store.list("User") if u["side"] == "bsp" and u["role"] == need]
        gates = []

        def gate(gid, label, state, detail):
            gates.append({"id": gid, "label": label, "state": state, "detail": detail})

        ok = user["role"] == need and user["id"] != asm["preparer"]
        gate("authority", "Approval authority", "pass" if ok else "fail",
             f"{inst['peer_group']} RAMs are approved by a {need.replace('_', ' ')} ({', '.join(holders)})."
             + ("" if ok else f" {user['name']} is a {user['title'].lower()}." if user["id"] != asm["preparer"]
                else " The preparer can't approve their own RAM."))
        submitted = latest["status"] == "submitted"
        gate("version", "Latest version", "pass" if submitted else "fail",
             f"v{latest['version']} is the latest submitted version." if submitted else
             f"v{latest['version']} is {latest['status']}; nothing is waiting for approval.")
        rounds = [r for r in self._rounds(asm["id"]) if r.get("resubmitted_version_id") == vid]
        rnd = rounds[-1] if rounds else None
        if rnd:
            open_ = [c["label"] for c in rnd["comments"] if rnd["decisions"].get(c["comment_id"], {}).get("decision") != "close"]
            gate("comments", "Every comment closed", "fail" if open_ else "pass",
                 f"Still open: {', '.join(open_)}." if open_ else f"All {len(rnd['comments'])} comments are closed.")
            runs = [self.store.get("AgentRun", r["id"]) for r in rnd["agentRuns"]]
            runs = [r for r in runs if r["inputs"]["after"] == vid]
            since = (rnd.get("reopened") or {}).get("at", "")
            fresh = runs and runs[-1]["run_at"] >= since
            gate("check", "Comment check ran on this version", "pass" if fresh else "fail",
                 (f"Last run {runs[-1]['run_at'][11:16]}, {runs[-1]['outcome'].replace('_', ' ').lower()}." if fresh else
                  "The return changed after the last run. Run the check again." if runs else "Run the comment check first."))
        else:
            gate("comments", "Every comment closed", "pass", "No review comments on this version.")
        changed = self._changed_figures(doc, asm["institutionId"])
        if changed:
            items = "; ".join(f"{c['name']} {_pct(c['value'])} → {_pct(c['stale']['value'])}" for c in changed.values())
            gate("stale", "Cited figures still current", "pass" if stale_reason else "reason",
                 f"{len(changed)} cited figure(s) changed in an amended return: {items}. "
                 + ("Reason recorded." if stale_reason else "Approve only with a reason."))
        else:
            gate("stale", "Cited figures still current", "pass", "No cited figure has changed since it was cited.")
        override = doc.get("overallIlsOverride")
        if override:
            has = bool((override.get("reason") or "").strip())
            names = {u["id"]: u["name"] for u in self.store.list("User")}
            prior = self._prior_ram(asm)
            before = prior and prior.get("overallIlsOverride")
            gate("override", "Overrides explained (R03)", "pass" if has else "fail",
                 f"Support overridden from {self.labels['qrm'].get(doc['outputs']['calculatedOverallSupport'])} to "
                 f"{self.labels['qrm'].get(override['rating'])} by {names.get(override.get('by'), override.get('by'))}: "
                 f"“{override.get('reason') or 'no reason'}”"
                 + (f" The {prior['x_prototype']['period']} RAM's override, by {names.get(before.get('by'), before.get('by'))}: "
                    f"“{before.get('reason')}”" if before else ""))
        peer = self.peer_check(asm["institutionId"], asm["period"], doc["outputs"]["compositeRating"])
        if peer["flagged"]:
            names = ", ".join(f"{p['name']} ({p['ram']['compositeRating']})" for p in peer["peers"] if p["flagged"])
            gate("peer", "Consistent with similar peers", "pass" if peer_reason else "reason",
                 f"Rated {doc['outputs']['compositeRating']}, but {names} has nearly the same figures. "
                 + ("Reason recorded." if peer_reason else "Approve only with a reason."))
        else:
            gate("peer", "Consistent with similar peers", "pass", "No similar bank in the group is rated differently.")
        blocking = [g for g in gates if g["state"] == "fail"]
        return {"assessmentId": asm["id"], "revision": asm["revision"], "versionId": vid, "version": latest["version"],
                "status": asm["status"], "gates": gates, "peer": peer,
                "needsReason": [g["id"] for g in gates if g["state"] == "reason"],
                "canApprove": not blocking and submitted, "approved": latest["status"] == "approved" and {
                    "by": latest.get("decided_by"), "at": latest.get("decided_at"), "reasons": latest.get("reasons")}}

    # -- views -----------------------------------------------------------------------------
    def _holders(self, role):
        return [u["id"] for u in self.store.list("User") if u.get("role") == role and u["side"] == "bsp"]

    def _next_steps(self, concern):
        """Who the case waits on, and for what: one entry per person or group with a step to take."""
        owner, cid = concern["owner"], concern["id"]
        asm = next((a for a in self.store.list("Assessment", concern["institutionId"]) if a.get("concern_id") == cid), None)
        if asm and asm["status"] != "approved":
            rounds = self._rounds(asm["id"])
            if rounds and rounds[-1]["status"] == "with_preparer":
                return [{"who": [asm["preparer"]], "what": "revise the RAM and resubmit it"}]
            if rounds:
                return [{"who": [rounds[-1]["reviewer"]], "what": "review the resubmitted RAM"}]
            return [{"who": [asm["approver"]], "what": "approve the RAM"}]
        act = self._case_action(cid)
        if not act:
            return [{"who": [owner], "what": "draft the action" if asm else "work the case"}]
        if act["status"] in ("draft", "returned"):
            return [{"who": [act["drafted_by"]], "what": "finish the directive and submit it"}]
        if act["status"] == "submitted":
            return [{"who": self._holders(self._authoriser_role(act["institutionId"])[1]), "what": "authorise the directive"}]
        clo = self._case_closure(cid)
        if concern["status"] == "closed":
            pkg = self.store.get("RecordsPackage", clo["package_id"]) if clo and clo.get("package_id") else None
            if pkg and pkg["status"] == "offered":
                return [{"who": self._holders(self.closure_rules["records"]["custodian_role"]),
                         "what": "take the records package into custody"}]
            return []
        obligations = self._obligations(act)
        steps = []
        if any(e["status"] == "pending" for e in self._extensions({o["id"] for o in obligations})):
            steps.append({"who": [(self._directive_authority(act["institutionId"]) or {}).get("id")],
                          "what": "decide the extension request"})
        if any(o["status"] == "proof_received" for o in obligations):
            steps.append({"who": [owner], "what": "check the proofs and decide each obligation"})
        elif all(o["status"] == "satisfied" for o in obligations):
            if clo and clo["status"] == "submitted":
                steps.append({"who": self._holders(self._closure_role(act["institutionId"])[1]), "what": "approve the closure"})
            else:
                steps.append({"who": [owner], "what": "recommend closure"})
        elif not steps:
            steps.append({"who": [], "what": "waiting for the bank"})
        return steps

    def work(self, user_id):
        user = self.user(user_id)
        users = {u["id"]: u for u in self.store.list("User")}
        out = []
        for asm in self.store.list("Assessment"):
            if asm["status"] == "approved" and not asm.get("approved_at", "").startswith(self._today()):
                continue
            inst = self.store.get("Institution", asm["institutionId"])
            rounds = self._rounds(asm["id"])
            concern = self.store.get("Concern", asm.get("concern_id") or "")
            item = {"assessmentId": asm["id"], "institution": inst["name"], "period": asm["period"], "status": asm["status"],
                    "preparer": users[asm["preparer"]]["name"], "approver": users[asm["approver"]]["name"],
                    "concernId": concern and concern["id"], "title": concern["title"] if concern else f"RAM {asm['period']}"}
            if rounds:
                r = rounds[-1]
                item.update({"kind": "round", "id": r["id"], "round": r.get("number", 1), "roundStatus": r["status"],
                             "mine": user["id"] in (r["reviewer"], asm["preparer"])})
            else:
                item.update({"kind": "assessment", "id": asm["id"], "mine": user["id"] in (asm["approver"], asm["preparer"])})
            out.append(item)
        listed = {i["concernId"] for i in out}
        for c in self.store.list("Concern"):
            if c["id"] in listed:
                continue
            asm = next((a for a in self.store.list("Assessment", c["institutionId"]) if a.get("concern_id") == c["id"]), None)
            ram = (c.get("trigger") or {}).get("ram_version_id") or ""
            out.append({"kind": "case", "id": c["id"], "concernId": c["id"], "title": c["title"], "status": c["status"],
                        "institution": self.store.get("Institution", c["institutionId"])["name"],
                        "period": asm["period"] if asm else ram.split("-")[3] if ram.count("-") >= 3 else None,
                        "stage": c["stage"],
                        "tab": {"04": "action", "05": "verify", "06": "close"}.get(c["stage"], "review"),
                        "mine": user["id"] == c["owner"]})
        for item in out:
            concern = self.store.get("Concern", item["concernId"] or "")
            steps = self._next_steps(concern) if concern else (
                [{"who": [self.store.get("Assessment", item["assessmentId"])["approver"]], "what": "approve the RAM"}]
                if item["status"] == "awaiting_approval" else [])
            item["next"] = [{"who": [users[w]["name"] for w in s["who"] if w in users], "what": s["what"],
                             "yours": user["id"] in s["who"]} for s in steps]
            item["yourTurn"] = any(s["yours"] for s in item["next"])
        return sorted(out, key=lambda i: (not i["yourTurn"], not i["mine"], i["institution"]))

    def round_view(self, round_id, user_id):
        user = self.user(user_id)
        rnd, asm, before, after = self._round(round_id)
        iid = asm["institutionId"]
        inst = self.store.get("Institution", iid)
        prior = self._prior_ram(asm)
        concern = self.store.get("Concern", asm.get("concern_id") or "")
        draft = self._draft(rnd)
        editing = bool(draft and draft["status"] == "open" and user["id"] == asm["preparer"] and not after)
        shown = after or (draft["doc"] if editing else None)
        runs = [self.store.get("AgentRun", r["id"]) for r in rnd["agentRuns"]]
        latest = runs[-1] if runs else None
        by_comment = {i["comment_id"]: i for i in latest["items"]} if latest else {}
        responses = {r["comment_id"]: r["text"] for r in rnd["responses"]}
        if editing:
            responses = dict(draft["responses"])
        users = {u["id"]: u for u in self.store.list("User")}
        comments = []
        for c in rnd["comments"]:
            paths = cr.related_paths(c["target"])
            base = self._version_doc(c["ram_version_id"]) if c.get("carried_from") else before
            comments.append({**c, "authorName": users[c["author"]]["name"], "response": responses.get(c["comment_id"]),
                             "paths": [{"path": p, "before": cr.resolve(base, p), "after": cr.resolve(shown, p) if shown else None}
                                       for p in paths],
                             "baseline": base["assessment"]["id"],
                             "agent": by_comment.get(c["comment_id"]), "decision": rnd["decisions"].get(c["comment_id"])})
        period, group = asm["period"], inst["peer_group"]
        prior_period = prior["x_prototype"]["period"] if prior else None
        rounds = self._rounds(asm["id"])
        subjects = {asm["id"]} | {r["id"] for r in rounds} | {v["version_id"] for v in asm["versions"]}
        if concern:
            subjects |= {concern["id"], *concern.get("sources", [])}
            subjects |= {r["id"] for r in self.store.list("Request", iid) if r["concern_id"] == concern["id"]}
            subjects |= {r["id"] for r in self.store.list("Reply") if r["request_id"] in subjects}
        is_open = rnd["status"] not in CLOSED_ROUND
        approval = self._approval(asm, user) if after and after["assessment"]["id"] == asm["versions"][-1]["version_id"] else None
        view = {
            "clock": self.clock(), "user": user, "revision": rnd["revision"], "round": {
                "id": rnd["id"], "number": rnd.get("number", 1), "status": rnd["status"], "returnedAt": rnd["returned_at"],
                "dueDate": rnd["due_date"], "resubmittedAt": rnd.get("resubmitted_at"), "reviewer": users[rnd["reviewer"]],
                "preparer": users[asm["preparer"]], "reopened": rnd.get("reopened"), "previous": rnd.get("previous_round"),
                "next": rnd.get("next_round"), "plannedVersion": draft["doc"]["assessment"]["id"] if draft else None},
            "rounds": [{"id": r["id"], "number": r.get("number", 1), "status": r["status"]} for r in rounds],
            "institution": inst, "concern": concern,
            "assessment": {"id": asm["id"], "period": period, "status": asm["status"], "revision": asm["revision"],
                           "versions": asm["versions"]},
            "rams": {"prior": self._ram_summary(prior) if prior else None, "before": self._ram_summary(before),
                     "after": self._ram_summary(shown) if shown else None},
            "comments": comments, "citations": self._citations([d for d in (before, shown) if d], iid),
            "ratings": self._ratings({"prior": prior, "before": before, "after": shown}),
            "labels": self.labels, "context": {"priorPeriod": prior_period, "period": period, "peerGroup": group,
                                               "rows": self._context(iid, group, prior_period, period)},
            "run": latest and {k: latest[k] for k in ("id", "outcome", "run_at", "open_items", "blocked_on", "trace",
                                                      "notifications", "inputs", "agent_version", "autonomy")},
            "runCount": len(runs), "card": {k: self.card[k] for k in ("name", "autonomy", "job", "must_not", "fallback")},
            "stages": self._stages(subjects, concern and concern.get("stage")),
            "approval": approval,
            "can": {"runCheck": is_open and bool(after) and user["id"] in (rnd["reviewer"], asm["preparer"]),
                    "decide": is_open and bool(after) and user["id"] == rnd["reviewer"],
                    "returnRound": is_open and bool(after) and user["id"] == rnd["reviewer"],
                    "edit": editing, "approve": bool(approval and approval["canApprove"])},
        }
        if editing:
            view["draft"] = {"id": draft["id"], "revision": draft["revision"], "versionId": draft["doc"]["assessment"]["id"],
                             "issues": draft["issues"], "trail": len(draft["doc"].get("auditTrail", [])),
                             "changed": list(self._changed_figures(draft["doc"], iid).values()),
                             "support": draft["doc"]["institutionalSupport"],
                             "supportCitations": draft["doc"]["x_prototype"].get("ilsCitations", {}),
                             "options": self.citation_options(iid, period, prior_period)}
        return view

    def assessment_view(self, asm_id, user_id):
        user = self.user(user_id)
        asm = self.store.get("Assessment", asm_id)
        require(asm, 404, "NOT_FOUND", "No such assessment.")
        iid = asm["institutionId"]
        inst = self.store.get("Institution", iid)
        users = {u["id"]: u for u in self.store.list("User")}
        latest = asm["versions"][-1]
        doc = self._version_doc(latest["version_id"])
        prior = self._prior_ram(asm)
        prior_period = prior["x_prototype"]["period"] if prior else None
        changes = []
        for eid, r in self._ratings({"prior": prior, "current": doc}).items():
            if r.get("prior") and r.get("current") and r["prior"] != r["current"]:
                changes.append({"id": eid, **r})
        return {
            "clock": self.clock(), "user": user, "institution": inst,
            "assessment": {"id": asm["id"], "period": asm["period"], "status": asm["status"], "revision": asm["revision"],
                           "preparer": users[asm["preparer"]], "approver": users[asm["approver"]], "versions": asm["versions"]},
            "rams": {"prior": self._ram_summary(prior) if prior else None, "current": self._ram_summary(doc, latest["status"])},
            "ratings": self._ratings({"prior": prior, "after": doc}), "changes": changes, "labels": self.labels,
            "citations": self._citations([doc], iid),
            "context": {"priorPeriod": prior_period, "period": asm["period"], "peerGroup": inst["peer_group"],
                        "rows": self._context(iid, inst["peer_group"], prior_period, asm["period"])},
            "rounds": [{"id": r["id"], "number": r.get("number", 1), "status": r["status"]} for r in self._rounds(asm_id)],
            "approval": self._approval(asm, user),
            "audit": [r for r in self.store.audit_rows({asm_id, *(v["version_id"] for v in asm["versions"])})],
        }

    # -- the case: one concern from signal to approved RAM --------------------------------------
    def _robust_z(self, iid, group, period, ind):
        """The signal rule's statistic: distance from the other banks' median, in robust units, signed worse."""
        rule = self.signal_rules["peer_outlier_persistent"]
        mine = self.indicator(iid, period, ind)
        others = sorted(v for v in (self.indicator(i["id"], period, ind) for i in self.store.list("Institution")
                                    if i["peer_group"] == group and i["id"] != iid) if v is not None)
        if mine is None or len(others) < rule["min_peers"]:
            return None
        med = percentile(others, 0.5)
        mad = percentile(sorted(abs(x - med) for x in others), 0.5)
        scale = max(1.4826 * mad, rule["min_scale_share_of_median"] * abs(med))
        if not scale:
            return None
        sign = -1 if self.defs[ind].get("worse") == "lower" else 1
        return round(sign * (mine - med) / scale, 2)

    def _signal(self, concern, inst):
        t = concern["trigger"]
        ind, iid, group = t["indicator"], concern["institutionId"], inst["peer_group"]
        rule = self.signal_rules[t["rule"]]
        periods = sorted(p for p in self.series(iid) if p <= t["period"])[-7:]
        shown = [ind] + [k for k in ("npl_ratio", "npl_coverage") if k != ind]
        rows = []
        for p in periods:
            z = self._robust_z(iid, group, p, ind)
            rows.append({"period": p, "z": z, "flag": z is not None and z >= rule["threshold"],
                         "values": {k: self.indicator(iid, p, k) for k in shown},
                         "peerMedian": self.peer_median(group, p, ind)})
        sub = self.store.get("Submission", t["submission_id"])
        sid = next((s for s in concern.get("sources", []) if s.startswith("SIG-")), None)
        raised = next((r for r in self.store.audit_rows({sid}) if r["action"] == "signal.raised"), None) if sid else None
        return {"id": sid, "indicator": ind, "name": self.defs[ind]["name"], "period": t["period"], "view": t["view"],
                "rule": {"id": t["rule"], "threshold": rule["threshold"], "quarters": rule["quarters"], "text": rule["rule"],
                         "status": self.signal_rules_status},
                "raisedAt": raised and raised["at"], "submission": {"id": sub["submission_id"], "receivedAt": sub["submitted_at"],
                                                                     "lockedAt": sub["locked_at"], "version": sub["version"]},
                "indicators": [{"id": k, "name": self.defs[k]["name"]} for k in shown], "peerGroup": group, "rows": rows}

    def _requests(self, concern, users):
        out = []
        for req in self.store.list("Request", concern["institutionId"]):
            if req["concern_id"] != concern["id"]:
                continue
            replies = []
            for rp in self.store.list("Reply"):
                if rp["request_id"] != req["id"]:
                    continue
                docs = []
                for did in rp["documents"]:
                    d = self.store.get("Document", did)
                    docs.append({"id": did, "title": d["title"], "date": d["date"], "type": d["type"],
                                 "passages": [{"id": p["id"], "text": p["text"]} for p in self.store.list("Passage")
                                              if p["document_id"] == did]})
                replies.append({"id": rp["id"], "receivedAt": rp["received_at"], "from": rp["from"], "documents": docs})
            out.append({"id": req["id"], "revision": req["revision"], "sentAt": req["sent_at"],
                        "sentBy": users[req["sent_by"]]["name"], "via": users.get(req.get("via"), {}).get("name"),
                        "dueDate": req["due_date"], "items": req["items"], "matches": req.get("matches", {}),
                        "replies": replies})
        return out

    def case_view(self, concern_id, user_id):
        user = self.user(user_id)
        concern = self.store.get("Concern", concern_id)
        require(concern, 404, "NOT_FOUND", "No such case.")
        iid = concern["institutionId"]
        inst = self.store.get("Institution", iid)
        users = {u["id"]: u for u in self.store.list("User")}
        asm = next((a for a in self.store.list("Assessment", iid) if a.get("concern_id") == concern_id), None)
        rounds = self._rounds(asm["id"]) if asm else []
        requests = self._requests(concern, users)
        subjects = {concern_id, *concern.get("sources", [])} | {r["id"] for r in requests}
        subjects |= {rp["id"] for r in requests for rp in r["replies"]}
        if asm:
            subjects |= {asm["id"]} | {r["id"] for r in rounds} | {v["version_id"] for v in asm["versions"]}
            subjects |= {r["draft_id"] for r in rounds if r.get("draft_id")}
        stage04 = self.action_view(concern, user)
        stage05 = self.verification_view(concern, user, self._case_action(concern_id))
        if stage04["action"]:
            subjects |= {stage04["action"]["id"]} | {o["id"] for o in stage04["action"]["obligations"]}
        if stage05:
            subjects |= {r["proof"]["id"] for r in stage05["obligations"] if r["proof"]}
            subjects |= {p["id"] for r in stage05["obligations"] for p in r["proofHistory"]}
            subjects |= {e["id"] for e in stage05["extensions"]}
        stage06 = self.closure_view(concern, user, self._case_action(concern_id))
        if stage06 and stage06["closure"]:
            subjects |= {stage06["closure"]["id"]} | ({stage06["package"]["id"]} if stage06["package"] else set())
        record = [r for r in self.store.audit_rows(subjects) if r["at"] <= self.clock()]
        latest = asm and asm["versions"][-1]
        return {
            "clock": self.clock(), "user": user, "institution": inst, "revision": concern["revision"],
            "concern": {**{k: concern[k] for k in ("id", "title", "materiality", "stage", "status", "opened_at")},
                        "owner": users[concern["owner"]], "openedBy": users[concern["opened_by"]]},
            "stages": self._stages(subjects, concern.get("stage"), concern["status"] == "closed"),
            "signal": self._signal(concern, inst) if (concern.get("trigger") or {}).get("rule") else None,
            "requests": requests,
            "assessment": asm and {"id": asm["id"], "period": asm["period"], "status": asm["status"],
                                   "preparer": users[asm["preparer"]], "approver": users[asm["approver"]],
                                   "versions": asm["versions"], "revision": asm["revision"]},
            "rounds": [{"id": r["id"], "number": r.get("number", 1), "status": r["status"], "returnedAt": r["returned_at"],
                        "dueDate": r["due_date"], "comments": len(r["comments"]), "resubmitted": r.get("resubmitted_version_id")}
                       for r in rounds],
            "currentRound": rounds[-1]["id"] if rounds else None,
            "approval": self._approval(asm, user) if latest and latest["status"] in ("submitted", "approved") else None,
            "record": record,
            "stage04": stage04,
            "stage05": stage05,
            "stage06": stage06,
            "can": {"matchItems": user["id"] == concern["owner"]},
        }

    def match_item(self, request_id, user_id, if_match, key, payload):
        """The case owner records which reply passages answer a request item, and how well."""
        user = self.user(user_id)
        req = self.store.get("Request", request_id)
        require(req, 404, "NOT_FOUND", "No such request.")
        concern = self.store.get("Concern", req["concern_id"])
        require(user["id"] == concern["owner"], 403, "NOT_ALLOWED", "Only the case owner records how the reply answers each item.")
        item, status = payload.get("item"), payload.get("status")
        passages, note = payload.get("passageIds") or [], (payload.get("note") or "").strip()
        require(any(i["item"] == item for i in req["items"]), 422, "UNKNOWN_ITEM", "No such item in this request.")
        require(status in ("answered", "partly", "deferred", "missing"), 422, "INVALID_STATUS",
                "Choose answered, partly, deferred or missing.")
        docs = {d for rp in self.store.list("Reply") if rp["request_id"] == request_id for d in rp["documents"]}
        known = {p["id"] for p in self.store.list("Passage") if p["document_id"] in docs}
        require(isinstance(passages, list) and all(p in known for p in passages), 422, "UNKNOWN_PASSAGE",
                "Cite passages from this request's reply.")
        require(status == "missing" or passages, 422, "PASSAGE_REQUIRED", "Cite the passage that answers, or defers, the item.")
        require(len(note) <= 1000, 422, "NOTE_TOO_LONG", "Keep the note under 1,000 characters.")

        def perform():
            fresh = self.store.get("Request", request_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The request changed since you loaded it. Reload.")
            fresh.setdefault("matches", {})[str(item)] = {"status": status, "passages": passages, "note": note,
                                                          "by": user["id"], "at": self.clock()}
            saved = self.store.save("Request", request_id, fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "reply.item_matched", request_id, fresh["institutionId"], note or None,
                             {"item": item, "status": status, "passages": passages})
            return {"revision": saved["revision"]}

        return self.store.command(user["id"], "match-item", request_id, key, payload | {"ifMatch": if_match}, perform)

    # -- commands: the review round ----------------------------------------------------------
    def run_check(self, round_id, user_id, if_match, key):
        user = self.user(user_id)
        rnd, asm, before, after = self._round(round_id)
        require(user["id"] in (rnd["reviewer"], asm["preparer"]), 403, "NOT_ALLOWED",
                "Only the preparer or the reviewer of this round can run the check.")
        self._open_round(rnd)

        def perform():
            fresh = self.store.get("ReviewRound", round_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The round changed since you loaded it. Reload.")
            passages = {p["id"]: p for p in self.store.list("Passage")}
            documents = {d["id"]: {**d, "institution_id": d["institutionId"] or ""} for d in self.store.list("Document")}
            clean = lambda d: {k: v for k, v in d.items() if k not in ("id", "institutionId", "revision")}
            earlier = {v["version_id"]: self._version_doc(v["version_id"]) for v in asm["versions"]
                       if v["version_id"] not in (before["assessment"]["id"], after["assessment"]["id"])}
            run = cr.run(clean(before), clean(after), fresh["comments"], fresh["responses"],
                         {"passages": passages, "documents": documents}, owner=asm["preparer"], run_at=self.clock(),
                         card=self.card, superseded=self.superseded(),
                         changed_citations=set(self._changed_figures(clean(after), asm["institutionId"])),
                         earlier=earlier)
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
            self._amendment_arrives(asm["institutionId"])
            return {"runId": run["id"], "outcome": run["outcome"], "revision": saved["revision"]}

        return self.store.command(user["id"], "run-check", round_id, key, {"ifMatch": if_match}, perform)

    def decide(self, round_id, user_id, if_match, key, payload):
        """Close or keep open one comment (commentId), or close several the agent found resolved (commentIds)."""
        user = self.user(user_id)
        rnd, asm, _, _ = self._round(round_id)
        require(user["id"] == rnd["reviewer"], 403, "NOT_ALLOWED", "Only the reviewer decides comments.")
        self._open_round(rnd)
        ids = payload.get("commentIds") if "commentIds" in payload else [payload.get("commentId")]
        decision, reason = payload.get("decision"), (payload.get("reason") or "").strip()
        known = {c["comment_id"] for c in rnd["comments"]}
        require(isinstance(ids, list) and ids and all(i in known for i in ids), 422, "UNKNOWN_COMMENT",
                "No such comment in this round.")
        require(decision in ("close", "keep_open"), 422, "INVALID_DECISION", "Decide close or keep_open.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("ReviewRound", round_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The round changed since you loaded it. Reload.")
            run = self.store.get("AgentRun", fresh["agentRuns"][-1]["id"]) if fresh["agentRuns"] else None
            for cid in ids:
                agent = next((i["status"] for i in run["items"] if i["comment_id"] == cid), None) if run else None
                disagrees = agent is not None and ((decision == "close" and agent != "resolved") or
                                                   (decision == "keep_open" and agent == "resolved"))
                require(not disagrees or reason, 422, "REASON_REQUIRED",
                        "You're overruling the agent's finding on this comment. Say why, for the record.")
                fresh["decisions"][cid] = {"decision": decision, "reason": reason, "by": user["id"], "at": self.clock(),
                                           "agentStatus": agent, "agentRun": run["id"] if run else None,
                                           "overrulesAgent": disagrees}
                self.store.audit(self.clock(), user["id"], "review.comment_decided", round_id, asm["institutionId"],
                                 reason or None, {"comment": cid, "decision": decision, "agentStatus": agent,
                                                  "overrulesAgent": disagrees})
            saved = self.store.save("ReviewRound", round_id, fresh, fresh["revision"])
            return {"revision": saved["revision"], "decision": fresh["decisions"][ids[0]],
                    "decisions": {cid: fresh["decisions"][cid] for cid in ids}}

        return self.store.command(user["id"], "decide", round_id, key, payload | {"ifMatch": if_match}, perform)

    def return_round(self, round_id, user_id, if_match, key, payload):
        """Send the open comments, and any new ones, back to the preparer in a new round with a v(n+1) draft."""
        user = self.user(user_id)
        rnd, asm, before, after = self._round(round_id)
        require(user["id"] == rnd["reviewer"], 403, "NOT_ALLOWED", "Only the reviewer returns a round.")
        self._open_round(rnd)
        require(after["assessment"]["id"] == asm["versions"][-1]["version_id"], 409, "NOT_LATEST",
                "Only the latest version can be returned.")
        new = payload.get("newComments") or []
        require(isinstance(new, list) and len(new) <= 20, 422, "INVALID_COMMENTS", "Send at most 20 new comments.")
        for c in new:
            require(isinstance(c, dict) and isinstance(c.get("text"), str) and 0 < len(c["text"].strip()) <= 1000, 422,
                    "INVALID_COMMENT", "Each new comment needs text, at most 1,000 characters.")
            require(isinstance(c.get("target"), str) and (c["target"] == "/" or cr.resolve(after, c["target"]) is not None),
                    422, "UNKNOWN_ANCHOR", f"{c.get('target')} is not in {after['assessment']['id']}.")

        def perform():
            fresh = self.store.get("ReviewRound", round_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The round changed since you loaded it. Reload.")
            carried = [c for c in fresh["comments"] if fresh["decisions"].get(c["comment_id"], {}).get("decision") != "close"]
            require(carried or new, 422, "NOTHING_TO_RETURN",
                    "Every comment is closed and there is nothing new. Approve the version instead.")
            number = fresh.get("number", 1) + 1
            new_id = f"{round_id.rsplit('-', 1)[0]}-{number}"
            run = self.store.get("AgentRun", fresh["agentRuns"][-1]["id"]) if fresh["agentRuns"] else None
            agent = {i["comment_id"]: i for i in run["items"]} if run else {}
            n = max(int(c["label"][1:]) for c in fresh["comments"])
            prefix = fresh["comments"][0]["comment_id"].rsplit("-", 1)[0]
            comments = [{**c, "carried_from": round_id, "previously": {
                "round": round_id, "agentStatus": agent.get(c["comment_id"], {}).get("status"),
                "agentReason": agent.get(c["comment_id"], {}).get("reason"),
                "decision": fresh["decisions"].get(c["comment_id"])}} for c in carried]
            for k, c in enumerate(new, 1):
                comments.append({"comment_id": f"{prefix}-C{n + k}", "label": f"C{n + k}",
                                 "ram_version_id": after["assessment"]["id"], "target": c["target"], "kind": "new",
                                 "author": user["id"], "created_at": self.clock(), "text": c["text"].strip()})
            vnum = asm["versions"][-1]["version"] + 1
            planned = f"RAM-{asm['institutionId']}-{asm['period']}-v{vnum}"
            doc = copy.deepcopy(self._version_doc(after["assessment"]["id"]))
            doc["assessment"].update({"id": planned, "status": "draft", "assessmentDate": self._today()})
            doc["x_prototype"].update({"supersedes": after["assessment"]["id"], "preparedBy": asm["preparer"]})
            doc["auditTrail"] = []
            draft_id = f"DRAFT-{new_id}"
            self.store.create("RamDraft", draft_id, asm["institutionId"], {
                "round_id": new_id, "assessment_id": asm["id"], "doc": doc, "responses": {}, "status": "open", "issues": []})
            self.store.create("ReviewRound", new_id, asm["institutionId"], {
                "round_id": new_id, "number": number, "previous_round": round_id, "assessment_id": asm["id"],
                "ram_version_id": after["assessment"]["id"], "reviewer": fresh["reviewer"], "returned_at": self.clock(),
                "due_date": add_working_days(self._today(), self.authority["due_dates"]["ram_review_round"]["working_days"]),
                "comments": comments, "resubmitted_version_id": None, "resubmitted_at": None, "responses": [],
                "agentRuns": [], "decisions": {}, "status": "with_preparer", "draft_id": draft_id})
            fresh.update({"status": "returned", "next_round": new_id})
            saved = self.store.save("ReviewRound", round_id, fresh, fresh["revision"])
            a = self.store.get("Assessment", asm["id"])
            a["versions"][-1].update({"status": "returned", "decided_at": self.clock(), "decided_by": user["id"],
                                      "decision": "returned"})
            a["status"] = "with_preparer"
            self.store.save("Assessment", asm["id"], a, a["revision"])
            self.store.audit(self.clock(), user["id"], "ram.returned", after["assessment"]["id"], asm["institutionId"], None,
                             {"round": new_id, "from_round": round_id, "carried": [c["label"] for c in carried],
                              "new": [c["label"] for c in comments if c["kind"] == "new"], "draft": planned})
            self._notify(f"NTF-{new_id}-returned", asm["preparer"], asm["institutionId"], new_id,
                         f"{user['name']} returned {after['assessment']['id']}: {len(comments)} comment(s) to address in "
                         f"{planned}.")
            return {"revision": saved["revision"], "round": new_id, "draft": draft_id, "plannedVersion": planned}

        return self.store.command(user["id"], "return", round_id, key, payload | {"ifMatch": if_match}, perform)

    def edit_draft(self, round_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        rnd, asm, _, _ = self._round(round_id)
        draft = self._draft(rnd)
        require(draft and draft["status"] == "open", 409, "NO_DRAFT", "There is no open draft in this round.")
        require(user["id"] == asm["preparer"], 403, "NOT_ALLOWED", "Only the preparer edits the draft.")
        op = dict(payload)

        def perform():
            fresh = self.store.get("RamDraft", draft["id"])
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The draft changed since you loaded it. Reload.")
            if op.get("op") == "set_response":
                cid, text = op.get("commentId"), op.get("text")
                require(any(c["comment_id"] == cid for c in rnd["comments"]), 422, "UNKNOWN_COMMENT",
                        "No such comment in this round.")
                require(isinstance(text, str) and len(text) <= 1000, 422, "INVALID_TEXT", "Keep a reply under 1,000 characters.")
                fresh["responses"][cid] = text.strip()
            else:
                if op.get("op") in ("add_citation", "refresh_citation"):
                    prior = self._prior_ram(asm)
                    options = {o["id"]: o["citation"] for o in self.citation_options(
                        asm["institutionId"], asm["period"], prior["x_prototype"]["period"] if prior else None)}
                    if op["op"] == "add_citation":
                        op["citation"] = options.get(op.get("optionId"))
                    else:
                        stale = self._citations([fresh["doc"]], asm["institutionId"]).get(op.get("citationId"), {})
                        newer = stale.get("stale") and self.store.get("Submission", stale["stale"]["submissionId"])
                        op["citation"] = newer and self._cite_frp(newer, stale["indicator"])
                doc = drafts.apply(fresh["doc"], op, at=self.clock(), actor=user["id"], today=self._today(),
                                   scales={s: set(v) for s, v in self.labels.items()})
                fresh["issues"] = drafts.recompute(doc, self.clock(), self.methodology)
                fresh["doc"] = doc
            saved = self.store.save("RamDraft", draft["id"], fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "ram.draft_edited", draft["id"], asm["institutionId"], None,
                             {k: v for k, v in op.items() if k in ("op", "path", "commentId", "optionId", "citationId")})
            return {"revision": saved["revision"], "issues": fresh["issues"],
                    "composite": fresh["doc"]["outputs"]["compositeRating"]}

        return self.store.command(user["id"], "edit-draft", draft["id"], key, payload | {"ifMatch": if_match}, perform)

    def submit_draft(self, round_id, user_id, if_match, key):
        user = self.user(user_id)
        rnd, asm, _, _ = self._round(round_id)
        draft = self._draft(rnd)
        require(draft and draft["status"] == "open", 409, "NO_DRAFT", "There is no open draft in this round.")
        require(user["id"] == asm["preparer"], 403, "NOT_ALLOWED", "Only the preparer submits the draft.")

        def perform():
            fresh = self.store.get("RamDraft", draft["id"])
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The draft changed since you loaded it. Reload.")
            missing = [c["label"] for c in rnd["comments"] if not fresh["responses"].get(c["comment_id"])]
            require(not missing, 422, "RESPONSES_MISSING", f"Reply to every comment before you submit: {', '.join(missing)}.")
            doc = copy.deepcopy(fresh["doc"])
            issues = drafts.recompute(doc, self.clock(), self.methodology)
            require(not issues, 422, "DRAFT_INCOMPLETE",
                    "The draft has problems the engine can't score: " + ", ".join(i["code"] for i in issues))
            vid = doc["assessment"]["id"]
            doc["assessment"].update({"status": "submitted", "assessmentDate": self._today()})
            basis = sorted({c["submissionId"] for _, c in cr.walk(doc) if isinstance(c, dict) and c.get("kind") == "frp_indicator"
                            and self.store.get("Submission", c["submissionId"])["period"] == asm["period"]})
            doc["x_prototype"]["basisSubmissions"] = basis or doc["x_prototype"]["basisSubmissions"]
            self.store.create("RamVersion", vid, asm["institutionId"], doc, immutable=True)
            fresh.update({"status": "submitted", "submitted_version_id": vid, "doc": doc})
            self.store.save("RamDraft", draft["id"], fresh, fresh["revision"])
            r = self.store.get("ReviewRound", round_id)
            r.update({"resubmitted_version_id": vid, "resubmitted_at": self.clock(), "status": "awaiting_check",
                      "responses": [{"comment_id": c["comment_id"], "by": user["id"], "text": fresh["responses"][c["comment_id"]]}
                                    for c in r["comments"]]})
            saved = self.store.save("ReviewRound", round_id, r, r["revision"])
            a = self.store.get("Assessment", asm["id"])
            a["versions"].append({"version_id": vid, "version": a["versions"][-1]["version"] + 1, "file": None,
                                  "status": "submitted", "submitted_at": self.clock(), "decided_at": "", "decided_by": "",
                                  "decision": ""})
            a["status"] = "in_review"
            self.store.save("Assessment", asm["id"], a, a["revision"])
            self.store.audit(self.clock(), user["id"], "ram.submitted", vid, asm["institutionId"], None,
                             {"round": round_id, "supersedes": doc["x_prototype"]["supersedes"],
                              "composite": doc["outputs"]["compositeRating"], "edits": len(doc.get("auditTrail", []))})
            self._notify(f"NTF-{round_id}-resubmitted", r["reviewer"], asm["institutionId"], round_id,
                         f"{user['name']} submitted {vid} with replies to {len(r['comments'])} comment(s).")
            return {"revision": saved["revision"], "versionId": vid}

        return self.store.command(user["id"], "submit", draft["id"], key, {"ifMatch": if_match}, perform)

    def approve(self, asm_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        asm = self.store.get("Assessment", asm_id)
        require(asm, 404, "NOT_FOUND", "No such assessment.")
        vid = payload.get("versionId")
        peer_reason = (payload.get("peerReason") or "").strip()
        stale_reason = (payload.get("staleReason") or "").strip()
        require(len(peer_reason) <= 1000 and len(stale_reason) <= 1000, 422, "REASON_TOO_LONG",
                "Keep each reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("Assessment", asm_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION",
                    "The assessment changed since you loaded it. Reload.")
            require(vid == fresh["versions"][-1]["version_id"], 409, "NOT_LATEST",
                    f"You can approve only the latest version, {fresh['versions'][-1]['version_id']}.")
            result = self._approval(fresh, user, peer_reason, stale_reason)
            failed = [g for g in result["gates"] if g["state"] == "fail"]
            require(not failed, 403 if failed and failed[0]["id"] == "authority" else 409, "GATE_FAILED",
                    " ".join(f"{g['label']}: {g['detail']}" for g in failed))
            require(not result["needsReason"], 422, "REASON_REQUIRED",
                    " ".join(g["detail"] for g in result["gates"] if g["state"] == "reason"))
            reasons = {k: v for k, v in (("peer", peer_reason), ("stale", stale_reason)) if v}
            fresh["versions"][-1].update({"status": "approved", "decided_at": self.clock(), "decided_by": user["id"],
                                          "decision": "approved", "reasons": reasons})
            fresh.update({"status": "approved", "approved_version_id": vid, "approved_at": self.clock()})
            saved = self.store.save("Assessment", asm_id, fresh, fresh["revision"])
            for r in self._rounds(asm_id):
                if r.get("resubmitted_version_id") == vid and r["status"] not in CLOSED_ROUND:
                    r["status"] = "approved"
                    self.store.save("ReviewRound", r["id"], r, r["revision"])
            concern = self.store.get("Concern", fresh.get("concern_id") or "")
            if concern:
                concern.update({"stage": "04", "status": "assessment_approved"})
                self.store.save("Concern", concern["id"], concern, concern["revision"])
            self.store.audit(self.clock(), user["id"], "ram.approved", vid, fresh["institutionId"],
                             "; ".join(f"{k}: {v}" for k, v in reasons.items()) or None,
                             {"assessment": asm_id, "gates": {g["id"]: g["state"] for g in result["gates"]},
                              "peerFlagged": result["peer"]["flagged"]})
            self._notify(f"NTF-{vid}-approved", fresh["preparer"], fresh["institutionId"], asm_id,
                         f"{user['name']} approved {vid}.")
            return {"revision": saved["revision"], "approved": vid}

        return self.store.command(user["id"], "approve", asm_id, key, payload | {"ifMatch": if_match}, perform)

    # -- the S2 amendment ------------------------------------------------------------------------
    def _amendment_arrives(self, iid):
        """S2: the bank's amended return arrives once the first review check of its open RAM has run.
        The record's time moves on to the amendment's own submission time, so the stale figures show."""
        released = self.store.setting("released", [])
        for a in self.store.setting("scheduled_arrivals", []):
            sub = self.store.get("Submission", a["submission_id"])
            if a.get("kind") != "frp_amendment" or sub["institution_id"] != iid or a["submission_id"] in released:
                continue
            released.append(a["submission_id"])
            if a["at"] > self.clock():
                self.store.set_setting("clock", a["at"])
            self.store.audit(a["at"], "U-SYSTEM", "frp.amendment_received", a["submission_id"], iid, None,
                             {"supersedes": a["supersedes"]})
            self._reopen(a)
        self.store.set_setting("released", released)
        self._cache.clear()

    def _reopen(self, arrival):
        for rnd in self.store.list("ReviewRound"):
            if rnd["status"] in CLOSED_ROUND or not rnd.get("resubmitted_version_id"):
                continue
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
