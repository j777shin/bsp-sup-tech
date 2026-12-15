"""Stage 05, verify and resolve: the bank's proof against each obligation, judged by the proof
matcher and decided by the verifier; extension requests decided by the action's authority.

When an action is issued, the simulated bank's answers (data/synthetic/casework/
sim_institution_responses.json) are scheduled as arrivals; the demo clock releases them as
proofs. The case owner verifies (an assumption: the design puts the verifier in the
supervisory team). Each decision needs a proof check that has seen the obligation's latest
proof, and overruling the agent needs a reason. An extension request routes to the holder of
the directive authority for the bank's peer group, as the assumed authority table says.
"""
import json
import os

from app.agents import proof_matcher as pm

from .core import require

PROOF_TIME = "T15:20:00+08:00"  # simulated responses arrive mid-afternoon, as the S5 proofs did


class VerificationMixin:
    """Mixed into Service; uses its store, clock, users, authority and notices."""

    def _load_verification(self, root):
        with open(os.path.join(root, "config/agents/proof_matcher_v1.json"), encoding="utf-8") as f:
            self.pm_card = json.load(f)
        with open(os.path.join(root, "data/synthetic/casework/sim_institution_responses.json"), encoding="utf-8") as f:
            self.sim_responses = json.load(f)

    # -- the simulated bank ------------------------------------------------------------------------
    def _schedule_proofs(self, act, obligations):
        """Called at issue: the simulated bank answers the requirement types it knows, after its delay."""
        arrivals = self.store.setting("scheduled_arrivals", [])
        for o in obligations:
            sim = next((r for r in self.sim_responses if r["institution_id"] == o["institution_id"]
                        and r["requirement_type"] == o["requirement_type"]), None)
            if not sim:
                continue
            arrivals.append({"kind": "proof", "id": f"ARR-{o['obligation_id']}", "obligation_id": o["obligation_id"],
                             "institution_id": o["institution_id"], "documents": sim["documents"],
                             "at": self._add_days(self._today(), sim["respond_after_working_days"]) + PROOF_TIME})
        self.store.set_setting("scheduled_arrivals", sorted(arrivals, key=lambda a: a["at"]))

    def _receive_proof(self, arrival):
        n = len(self.store.list("Proof")) + 1
        pid = f"PRF-{n:04d}"
        iid = arrival["institution_id"]
        contact = next((u["id"] for u in self.store.list("User") if u.get("institution_id") == iid
                        and u.get("role") == "institution_contact"), None)
        self.store.create("Proof", pid, iid, {"proof_id": pid, "obligation_id": arrival["obligation_id"],
                                              "submitted_at": arrival["at"], "submitted_by": contact,
                                              "documents": arrival["documents"], "via": "SReP (SIM)"})
        ob = self.store.get("Obligation", arrival["obligation_id"])
        ob["status"] = "proof_received"
        self.store.save("Obligation", ob["id"], ob, ob["revision"])
        self.store.audit(arrival["at"], contact, "proof.submitted", pid, iid, None, {"obligation": ob["id"]})
        act = self.store.get("Action", ob["action_id"])
        self._notify(f"NTF-{pid}", act["drafted_by"], iid, pid,
                     f"Proof {pid} arrived for {ob['id']} ({ob['requirement_type'].replace('_', ' ')}). Check it against the requirement.")

    # -- reading -------------------------------------------------------------------------------
    def _obligations(self, act):
        return [self.store.get("Obligation", o) for o in act.get("obligations", [])]

    def _proofs(self, oids):
        return sorted((p for p in self.store.list("Proof") if p["obligation_id"] in oids and p["submitted_at"] <= self.clock()),
                      key=lambda p: p["submitted_at"])

    def _extensions(self, oids):
        return [e for e in self.store.list("ExtensionRequest") if e["obligation_id"] in oids and e["requested_at"] <= self.clock()]

    def _directive_authority(self, iid):
        group = self.store.get("Institution", iid)["peer_group"]
        role = self.authority["approvals"]["directive_approval"][group]
        return next((u for u in self.store.list("User") if u.get("role") == role and u["side"] == "bsp"), None)

    def verification_view(self, concern, user, act):
        if not act or act["status"] != "issued":
            return None
        obligations = self._obligations(act)
        oids = {o["id"] for o in obligations}
        proofs, extensions = self._proofs(oids), self._extensions(oids)
        runs = [self.store.get("AgentRun", r["id"]) for r in act.get("matchRuns", [])]
        latest = runs[-1] if runs else None
        found = {i["obligation_id"]: i for i in latest["items"]} if latest else {}
        users = {u["id"]: u for u in self.store.list("User")}
        passages = {p["id"]: p for p in self.store.list("Passage")}
        owner = user["id"] == concern["owner"]
        authority = self._directive_authority(act["institutionId"])
        rows = []
        for o in obligations:
            mine = [p for p in proofs if p["obligation_id"] == o["id"]]
            proof = mine[-1] if mine else None
            docs = []
            for did in (proof or {}).get("documents", []):
                d = self.store.get("Document", did)
                docs.append({"id": did, "title": d["title"] if d else did, "date": d and d["date"],
                             "passages": [{"id": p["id"], "text": p["text"]} for p in passages.values() if p["document_id"] == did]})
            seen = bool(latest) and (not proof or proof["proof_id"] in latest["inputs"]["proofs"])
            rows.append({"id": o["id"], "type": o["requirement_type"], "text": o["text"], "due": o["due_date"],
                         "dueRule": o["due_rule"], "status": o["status"],
                         "proof": proof and {"id": proof["proof_id"], "at": proof["submitted_at"], "documents": docs,
                                             "onTime": proof["submitted_at"][:10] <= o["due_date"]},
                         "proofHistory": [{"id": p["proof_id"], "at": p["submitted_at"]} for p in mine[:-1]],
                         "agent": found.get(o["id"]) if seen else None, "checkedSinceProof": seen,
                         "decision": act.get("verifications", {}).get(o["id"])})
        ext = [{**{k: e[k] for k in ("id", "revision", "obligation_id", "requested_at", "current_due_date", "requested_due_date",
                                     "reason", "status")},
                "decision": e.get("decision"), "routesTo": users.get(e.get("routes_to") or (authority or {}).get("id")),
                "requestedBy": users.get(e["requested_by"]),
                "can": e["status"] == "pending" and bool(authority) and user["id"] == authority["id"]} for e in extensions]
        done = sum(1 for o in obligations if o["status"] == "satisfied")
        return {"actionId": act["id"], "revision": act["revision"], "obligations": rows, "extensions": ext,
                "run": latest and {k: latest[k] for k in ("id", "outcome", "run_at", "trace", "inputs", "agent_version")},
                "runCount": len(runs), "card": {k: self.pm_card[k] for k in ("name", "autonomy", "job", "must_not", "fallback")},
                "satisfied": done, "verifier": users[concern["owner"]],
                "can": {"runCheck": owner and done < len(obligations), "decide": owner}}

    # -- commands --------------------------------------------------------------------------------
    def _issued_action(self, action_id):
        act = self.store.get("Action", action_id)
        require(act, 404, "NOT_FOUND", "No such action.")
        require(act["status"] == "issued", 409, "NOT_ISSUED", "Proof is checked only against an issued action.")
        return act

    def run_proof_check(self, action_id, user_id, if_match, key):
        user = self.user(user_id)
        act = self._issued_action(action_id)
        concern = self.store.get("Concern", act["concern_id"])
        require(user["id"] == concern["owner"], 403, "NOT_ALLOWED", "Only the case owner runs the proof check.")

        def perform():
            fresh = self.store.get("Action", action_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The action changed since you loaded it. Reload.")
            obligations = [{"obligation_id": o["id"], "institution_id": o["institutionId"],
                            "requirement_type": o["requirement_type"], "text": o["text"], "due_date": o["due_date"]}
                           for o in self._obligations(fresh)]
            oids = {o["obligation_id"] for o in obligations}
            proofs = [{k: p[k] for k in ("proof_id", "obligation_id", "submitted_at", "documents")} for p in self._proofs(oids)]
            exts = [{k: e[k] for k in ("extension_id", "obligation_id", "requested_at", "current_due_date",
                                       "requested_due_date")} for e in self._extensions(oids) if e["status"] == "pending"]
            library = {"passages": {p["id"]: {"passage_id": p["id"], "document_id": p["document_id"], "text": p["text"],
                                              "asserts": p["asserts"]} for p in self.store.list("Passage")},
                       "documents": {d["id"]: {"institution_id": d["institutionId"] or "", "title": d["title"]}
                                     for d in self.store.list("Document") if d["date"] <= self._today()},
                       "facts": {f["id"]: f for f in self.store.list("Fact")}}
            run = pm.run(obligations, proofs, exts, library, institution=fresh["institutionId"], as_of=self.clock(),
                         owner=concern["owner"], card=self.pm_card, approver=self._directive_authority(fresh["institutionId"]))
            runs = fresh.setdefault("matchRuns", [])
            run["id"] = f"{run['run_id']}-{len(runs) + 1}"
            run["requested_by"] = user["id"]
            self.store.create("AgentRun", run["id"], fresh["institutionId"], run, immutable=True)
            runs.append({"id": run["id"], "outcome": run["outcome"], "at": run["run_at"], "by": user["id"]})
            saved = self.store.save("Action", action_id, fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "proof.checked", action_id, fresh["institutionId"], None,
                             {"run": run["id"], "agent": pm.AGENT_ID, "outcome": run["outcome"],
                              "statuses": {i["obligation_id"]: i["status"] for i in run["items"]}})
            return {"runId": run["id"], "outcome": run["outcome"], "revision": saved["revision"]}

        return self.store.command(user["id"], "proof-check", action_id, key, {"ifMatch": if_match}, perform)

    def decide_obligation(self, action_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        act = self._issued_action(action_id)
        concern = self.store.get("Concern", act["concern_id"])
        require(user["id"] == concern["owner"], 403, "NOT_ALLOWED", "Only the verifier decides an obligation.")
        oid, decision = payload.get("obligationId"), payload.get("decision")
        reason = (payload.get("reason") or "").strip()
        require(oid in act["obligations"], 422, "UNKNOWN_OBLIGATION", "No such obligation on this action.")
        require(decision in ("satisfied", "correction"), 422, "INVALID_DECISION", "Mark it satisfied, or request a correction.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("Action", action_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The action changed since you loaded it. Reload.")
            view = self.verification_view(concern, user, fresh)
            row = next(r for r in view["obligations"] if r["id"] == oid)
            require(row["checkedSinceProof"], 409, "CHECK_STALE",
                    "Run the proof check first; it has not seen this obligation's latest proof.")
            require(decision == "correction" or row["proof"], 409, "NO_PROOF", "There is no proof to accept yet.")
            agent = row["agent"]["status"] if row["agent"] else None
            overrules = (decision == "satisfied" and agent != "adequate") or (decision == "correction" and agent == "adequate")
            require(reason or not (overrules or decision == "correction"), 422, "REASON_REQUIRED",
                    "A correction goes to the bank with its reason." if decision == "correction" else
                    f"The agent found this {agent}. Say why you accept it.")
            fresh.setdefault("verifications", {})[oid] = {"decision": decision, "reason": reason or None, "at": self.clock(),
                                                          "by": user["id"], "agentStatus": agent, "overrulesAgent": overrules,
                                                          "proof": row["proof"] and row["proof"]["id"]}
            saved = self.store.save("Action", action_id, fresh, fresh["revision"])
            ob = self.store.get("Obligation", oid)
            ob["status"] = "satisfied" if decision == "satisfied" else "correction_requested"
            self.store.save("Obligation", oid, ob, ob["revision"])
            self.store.audit(self.clock(), user["id"], "obligation.verified" if decision == "satisfied"
                             else "obligation.correction_requested", oid, fresh["institutionId"], reason or None,
                             {"agentStatus": agent, "overrulesAgent": overrules, "proof": row["proof"] and row["proof"]["id"]})
            if decision == "correction":
                self.store.audit(self.clock(), "U-SYSTEM", "delivery.recorded", oid, fresh["institutionId"], None,
                                 {"channel": "portal (SIM)", "status": "recorded, not sent", "to": fresh["delivery"].get("to")})
            obligations = self._obligations(fresh)
            if all(o["status"] == "satisfied" for o in obligations):
                c = self.store.get("Concern", concern["id"])
                c.update({"status": "verified", "stage": "06"})
                self.store.save("Concern", c["id"], c, c["revision"])
            return {"revision": saved["revision"], "status": ob["status"]}

        return self.store.command(user["id"], "decide-obligation", action_id, key, payload | {"ifMatch": if_match}, perform)

    def decide_extension(self, ext_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        ext = self.store.get("ExtensionRequest", ext_id)
        require(ext, 404, "NOT_FOUND", "No such extension request.")
        authority = self._directive_authority(ext["institutionId"])
        require(authority and user["id"] == authority["id"], 403, "NOT_ALLOWED",
                f"Extensions follow the directive's authority: {authority['name'] if authority else 'none on record'} decides.")
        decision, reason = payload.get("decision"), (payload.get("reason") or "").strip()
        require(decision in ("approve", "deny"), 422, "INVALID_DECISION", "Approve or deny.")
        require(reason, 422, "REASON_REQUIRED", "Say why; the bank receives the decision with its reason.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("ExtensionRequest", ext_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The request changed since you loaded it. Reload.")
            require(fresh["status"] == "pending", 409, "DECIDED", "This extension request is already decided.")
            fresh.update({"status": "approved" if decision == "approve" else "denied",
                          "decision": {"by": user["id"], "at": self.clock(), "reason": reason}})
            saved = self.store.save("ExtensionRequest", ext_id, fresh, fresh["revision"])
            if decision == "approve":
                ob = self.store.get("Obligation", fresh["obligation_id"])
                before = ob["due_date"]
                ob.update({"due_date": fresh["requested_due_date"], "due_rule": f"extended from {before} by {ext_id}"})
                self.store.save("Obligation", ob["id"], ob, ob["revision"])
            self.store.audit(self.clock(), user["id"], f"extension.{fresh['status']}", ext_id, fresh["institutionId"], reason,
                             {"obligation": fresh["obligation_id"], "requestedDueDate": fresh["requested_due_date"]})
            act = self.store.get("Action", self.store.get("Obligation", fresh["obligation_id"])["action_id"])
            self._notify(f"NTF-{ext_id}-{fresh['status']}", act["drafted_by"], fresh["institutionId"], ext_id,
                         f"{user['name']} {fresh['status']} {ext_id} for {fresh['obligation_id']}: {reason}")
            return {"revision": saved["revision"], "status": fresh["status"]}

        return self.store.command(user["id"], "decide-extension", ext_id, key, payload | {"ifMatch": if_match}, perform)
