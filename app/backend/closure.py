"""Stage 06, close and learn: closure recommended by the verifier and approved by the authority,
the continuing record updated, and the case's records handed to the custodian as a package.

Once every obligation is satisfied, the verifier recommends closure with the outcome, the next
review (the first FRP release after closure, by the Offsite Cycle) and the triggers to carry
into the next cycle. The holder of the closure authority for the bank's peer group approves that
exact recommendation, or returns it with a reason. Approval closes the concern and, as platform
steps, adds an entry to the bank's continuing record and builds the records package: every record
of the case with its hash, and the hash of its audit entries. The records custodian accepts it
into custody after the platform recomputes every hash. Rules are the assumed ones in
config/reference/closure_v1.json and authority_v1.json.
"""
import datetime as dt
import json
import os

from .core import digest, holder_names, require

ROLE_LABELS = {"fss_director": "FSS director", "group_head": "group head", "division_chief": "division chief"}
MAX_TEXT = 2000


def release_date(period, add_days):
    """FRP release for a quarter: the 15th of the second month after quarter-end, or the next working day."""
    year, q = int(period[:4]), int(period[-1])
    month = 3 * q + 2
    year, month = (year + 1, month - 12) if month > 12 else (year, month)
    d = dt.date(year, month, 15)
    return d.isoformat() if d.weekday() < 5 else add_days((d - dt.timedelta(days=1)).isoformat(), 1)


def _day(date):
    d = dt.date.fromisoformat(date)
    return f"{d.day} {d:%b %Y}"


def next_period(period):
    year, q = int(period[:4]), int(period[-1])
    return f"{year + 1}Q1" if q == 4 else f"{year}Q{q + 1}"


class ClosureMixin:
    """Mixed into Service; uses its store, clock, users, authority, notices and stage 04-05 views."""

    def _load_closure(self, root):
        with open(os.path.join(root, "config/reference/closure_v1.json"), encoding="utf-8") as f:
            self.closure_rules = json.load(f)

    # -- reading -------------------------------------------------------------------------------
    def _case_closure(self, concern_id):
        hits = [c for c in self.store.list("Closure") if c["concern_id"] == concern_id]
        return hits[-1] if hits else None

    def _closure_role(self, iid):
        group = self.store.get("Institution", iid)["peer_group"]
        return group, self.authority["approvals"]["closure_approval"][group]

    def _case_period(self, concern):
        asm = next((a for a in self.store.list("Assessment", concern["institutionId"])
                    if a.get("concern_id") == concern["id"]), None)
        if asm:
            return asm["period"]
        ram = (concern.get("trigger") or {}).get("ram_version_id") or ""
        return ram.split("-")[3] if ram.count("-") >= 3 else None

    def _next_review(self, concern):
        period = self._case_period(concern) or "2026Q3"
        while release_date(period, self._add_days) <= self._today():
            period = next_period(period)
        return {"period": period, "date": release_date(period, self._add_days),
                "rule": f"{self.closure_rules['next_review']['rule'][:1].upper()}{self.closure_rules['next_review']['rule'][1:]}: "
                        f"{self.closure_rules['next_review']['release']}"}

    def _closure_blockers(self, concern, act):
        """Why the case can't be recommended for closure yet; empty when it can."""
        if not act or act["status"] != "issued":
            return ["The action is not issued yet."]
        out = []
        decisions = act.get("verifications", {})
        proofs = {}
        for p in self.store.list("Proof"):
            if p["submitted_at"] <= self.clock():
                proofs[p["obligation_id"]] = max(proofs.get(p["obligation_id"], ""), p["proof_id"])
        for o in self._obligations(act):
            d = decisions.get(o["id"])
            if o["status"] != "satisfied":
                out.append(f"{o['id']} is not satisfied ({o['status'].replace('_', ' ')}).")
            elif d and proofs.get(o["id"]) and d["proof"] != proofs[o["id"]]:
                out.append(f"{o['id']} has a newer proof than the one verified.")
        for e in self._extensions({o["id"] for o in self._obligations(act)}):
            if e["status"] == "pending":
                out.append(f"{e['id']} is waiting for a decision.")
        return out

    def _proposal(self, concern, act):
        """What the verifier starts from: an outcome drafted from the record, the next review, and triggers."""
        inst = self.store.get("Institution", concern["institutionId"])
        obligations = self._obligations(act)
        decisions = act.get("verifications", {})
        proved = "; ".join(f"{o['id']} {o['requirement_type'].replace('_', ' ')} ({decisions.get(o['id'], {}).get('proof')})"
                           for o in obligations)
        nxt = self._next_review(concern)
        outcome = (f"{inst['name']} met all {len(obligations)} requirements of {act['id']}, each verified against its proof: "
                   f"{proved}. The concern is resolved; the next review checks that it stays so.")
        triggers = []
        t = concern.get("trigger") or {}
        if t.get("indicator"):
            name = self.defs[t["indicator"]]["name"]
            triggers.append({"id": "T1", "kind": "signal_watch", "indicator": t["indicator"], "period": nxt["period"],
                             "text": f"Recheck {name.lower()} against its peer group ({inst['peer_group_label']}) in the "
                                     f"Q{nxt['period'][-1]} {nxt['period'][:4]} return. Open a new concern if it is "
                                     f"still a persistent outlier."})
        for f in act["basis"]["findings"]:
            triggers.append({"id": f"T{len(triggers) + 1}", "kind": "ram_handback", "finding": f["id"],
                             "text": f"Carry the finding “{f['title']}” into the Q{nxt['period'][-1]} "
                                     f"{nxt['period'][:4]} RAM as addressed, citing {act['id']} and its verified proof."})
        monitoring = [o["id"] for o in obligations if o["requirement_type"] == "monitoring_report"]
        if monitoring:
            triggers.append({"id": f"T{len(triggers) + 1}", "kind": "follow_up",
                             "text": f"Ask for the next monitoring report ({', '.join(monitoring)}) with the "
                                     f"Q{nxt['period'][-1]} {nxt['period'][:4]} return."})
        return {"outcome": outcome, "nextReview": nxt, "triggers": triggers}

    def _closure_gates(self, clo, user):
        gates = []

        def gate(gid, label, state, detail):
            gates.append({"id": gid, "label": label, "state": state, "detail": detail})

        concern = self.store.get("Concern", clo["concern_id"])
        group, role = self._closure_role(concern["institutionId"])
        label = self.store.get("Institution", concern["institutionId"])["peer_group_label"]
        holders = [u["name"] for u in self.store.list("User") if u["side"] == "bsp" and u["role"] == role]
        latest = clo["versions"][-1]
        ok = user["role"] == role and user["id"] != latest["submitted_by"]
        gate("authority", "Closure authority", "pass" if ok else "fail",
             f"Concerns about {label.lower()} are closed by the {ROLE_LABELS.get(role, role)}{holder_names(holders, ROLE_LABELS.get(role, role))}."
             + ("" if ok else " The verifier can't approve their own recommendation." if user["id"] == latest["submitted_by"]
                else f" Your role is {user['title'][:1].lower()}{user['title'][1:]}."))
        submitted = latest["status"] == "submitted" and clo["status"] == "submitted"
        gate("version", "Exact recommendation submitted", "pass" if submitted else "fail",
             f"Recommendation v{latest['version']}, hash {latest['hash']}." if submitted else "Nothing is waiting for approval.")
        blockers = self._closure_blockers(concern, self._case_action(concern["id"]))
        gate("verified", "Every obligation verified", "fail" if blockers else "pass",
             " ".join(blockers) if blockers else "Each obligation is satisfied, decided on its latest proof, with no "
                                                 "extension pending.")
        gate("next", "Next review and triggers set", "pass" if latest["triggers"] else "fail",
             f"Next review {_day(latest['nextReview']['date'])} with {len(latest['triggers'])} trigger"
             f"{'s' if len(latest['triggers']) != 1 else ''}." if latest["triggers"]
             else "Closure needs at least one trigger for the next cycle.")
        return gates

    def closure_view(self, concern, user, act):
        if not act or act["status"] != "issued":
            return None
        users = {u["id"]: u for u in self.store.list("User")}
        group, role = self._closure_role(concern["institutionId"])
        clo = self._case_closure(concern["id"])
        blockers = self._closure_blockers(concern, act)
        owner = user["id"] == concern["owner"]
        crec = self.store.get("ContinuingRecord", f"CREC-{concern['institutionId']}")
        pkg = self.store.get("RecordsPackage", clo["package_id"]) if clo and clo.get("package_id") else None
        custodian = self.closure_rules["records"]["custodian_role"]
        out = {"blockers": blockers, "proposal": None if blockers else self._proposal(concern, act),
               "approver": {"role": role, "label": ROLE_LABELS.get(role, role),
                            "names": [u["name"] for u in users.values() if u.get("role") == role]},
               "custodian": [u["name"] for u in users.values() if u.get("role") == custodian],
               "closure": clo and {k: clo.get(k) for k in ("id", "revision", "status", "versions", "approved_at",
                                                           "approved_by", "package_id")},
               "gates": self._closure_gates(clo, user) if clo and clo["status"] == "submitted" else None,
               "record": crec and {"id": crec["id"], "entries": crec["entries"]},
               "package": pkg and {k: pkg[k] for k in ("id", "revision", "status", "built_at", "hash", "items", "audit",
                                                       "classification", "custody")},
               "can": {"recommend": owner and not blockers and (not clo or clo["status"] == "returned"),
                       "accept": bool(pkg) and pkg["status"] == "offered" and user["role"] == custodian}}
        out["can"]["decide"] = bool(out["gates"]) and not any(g["state"] == "fail" for g in out["gates"])
        return out

    # -- commands --------------------------------------------------------------------------------
    def recommend_closure(self, concern_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        concern = self.store.get("Concern", concern_id)
        require(concern, 404, "NOT_FOUND", "No such case.")
        require(user["id"] == concern["owner"], 403, "NOT_ALLOWED", "The verifier, the case owner, recommends closure.")
        act = self._case_action(concern_id)
        blockers = self._closure_blockers(concern, act)
        require(not blockers, 409, "NOT_VERIFIED", "Closure needs every obligation verified. " + " ".join(blockers))
        outcome = (payload.get("outcome") or "").strip()
        require(outcome, 422, "OUTCOME_REQUIRED", "Write the outcome the continuing record will keep.")
        require(len(outcome) <= MAX_TEXT, 422, "TEXT_TOO_LONG", "Keep the outcome under 2,000 characters.")
        proposal = self._proposal(concern, act)
        offered = {t["id"]: t for t in proposal["triggers"]}
        chosen = payload.get("triggerIds") or []
        require(all(t in offered for t in chosen), 422, "UNKNOWN_TRIGGER", "Choose from the proposed triggers.")
        triggers = [offered[t] for t in chosen]
        extra = (payload.get("extraTrigger") or "").strip()
        require(len(extra) <= 500, 422, "TEXT_TOO_LONG", "Keep the extra trigger under 500 characters.")
        if extra:
            triggers.append({"id": f"T{len(offered) + 1}", "kind": "custom", "text": extra})
        require(triggers, 422, "TRIGGERS_REQUIRED", "Keep at least one trigger for the next cycle.")

        def perform():
            fresh = self.store.get("Concern", concern_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The case changed since you loaded it. Reload.")
            clo = self._case_closure(concern_id)
            require(not clo or clo["status"] == "returned", 409, "CLOSURE_PENDING",
                    "A closure recommendation is already with the approver.")
            terms = {"outcome": outcome, "nextReview": proposal["nextReview"], "triggers": triggers}
            version = {"version": len(clo["versions"]) + 1 if clo else 1, **terms, "hash": digest(terms)[:16],
                       "status": "submitted", "submitted_at": self.clock(), "submitted_by": user["id"]}
            if clo:
                clo["versions"].append(version)
                clo["status"] = "submitted"
                self.store.save("Closure", clo["id"], clo, clo["revision"])
                cid = clo["id"]
            else:
                cid = f"CLS-{len(self.store.list('Closure')) + 1:04d}"
                self.store.create("Closure", cid, concern["institutionId"], {
                    "closure_id": cid, "concern_id": concern_id, "action_id": act["id"], "status": "submitted",
                    "versions": [version]})
            self.store.audit(self.clock(), user["id"], "closure.recommended", cid, concern["institutionId"], None,
                             {"version": version["version"], "hash": version["hash"], "nextReview": proposal["nextReview"]["date"],
                              "triggers": [t["id"] for t in triggers]})
            _, role = self._closure_role(concern["institutionId"])
            for u in self.store.list("User"):
                if u.get("role") == role and u["side"] == "bsp":
                    self._notify(f"NTF-{cid}-v{version['version']}-{u['id']}", u["id"], concern["institutionId"], cid,
                                 f"{user['name']} recommends closing {concern_id} (v{version['version']}). Approve or return it.")
            return {"closure": cid, "version": version["version"]}

        return self.store.command(user["id"], "recommend-closure", concern_id, key, payload | {"ifMatch": if_match}, perform)

    def decide_closure(self, closure_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        clo = self.store.get("Closure", closure_id)
        require(clo, 404, "NOT_FOUND", "No such closure.")
        decision, reason = payload.get("decision"), (payload.get("reason") or "").strip()
        require(decision in ("approve", "return"), 422, "INVALID_DECISION", "Approve the closure, or return it.")
        require(decision == "approve" or reason, 422, "REASON_REQUIRED", "Say why it goes back to the verifier.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("Closure", closure_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The closure changed since you loaded it. Reload.")
            latest = fresh["versions"][-1]
            require(payload.get("version") == latest["version"], 409, "NOT_LATEST",
                    f"Decide the latest recommendation, v{latest['version']}.")
            gates = self._closure_gates(fresh, user)
            failed = [g for g in gates if g["state"] == "fail" and (decision == "approve" or g["id"] == "authority")]
            require(not failed, 403 if any(g["id"] == "authority" for g in failed) else 409, "GATE_FAILED",
                    " ".join(g["detail"] for g in failed))
            latest.update({"status": "approved" if decision == "approve" else "returned", "decided_by": user["id"],
                           "decided_at": self.clock(), "reason": reason or None})
            concern = self.store.get("Concern", fresh["concern_id"])
            if decision == "return":
                fresh["status"] = "returned"
                saved = self.store.save("Closure", closure_id, fresh, fresh["revision"])
                self.store.audit(self.clock(), user["id"], "closure.returned", closure_id, fresh["institutionId"], reason,
                                 {"version": latest["version"]})
                self._notify(f"NTF-{closure_id}-v{latest['version']}-returned", latest["submitted_by"], fresh["institutionId"],
                             closure_id, f"{user['name']} returned the closure of {concern['id']}: {reason}")
                return {"revision": saved["revision"], "status": "returned"}
            return self._close(fresh, latest, concern, user, gates)

        return self.store.command(user["id"], "decide-closure", closure_id, key, payload | {"ifMatch": if_match}, perform)

    def _close(self, clo, version, concern, user, gates):
        """The platform steps after approval: close the concern, update the continuing record, build the package."""
        now, iid = self.clock(), concern["institutionId"]
        clo.update({"status": "approved", "approved_at": now, "approved_by": user["id"]})
        self.store.audit(now, user["id"], "concern.closed", concern["id"], iid, version.get("reason"),
                         {"closure": clo["id"], "version": version["version"], "gates": {g["id"]: g["state"] for g in gates}})
        concern.update({"status": "closed", "stage": "06", "closed_at": now})
        self.store.save("Concern", concern["id"], concern, concern["revision"])
        act = self._case_action(concern["id"])
        entry = {"concern": concern["id"], "title": concern["title"], "closed_at": now, "approved_by": user["id"],
                 "verifier": version["submitted_by"], "outcome": version["outcome"], "nextReview": version["nextReview"],
                 "triggers": version["triggers"], "action": act["id"], "obligations": act["obligations"],
                 "ramVersion": act["basis"]["ramVersionId"], "closure": clo["id"]}
        rid = f"CREC-{iid}"
        crec = self.store.get("ContinuingRecord", rid)
        if crec:
            crec["entries"].append(entry)
            self.store.save("ContinuingRecord", rid, crec, crec["revision"])
        else:
            self.store.create("ContinuingRecord", rid, iid, {"institution_id": iid, "entries": [entry]})
        self.store.audit(now, "U-SYSTEM", "record.updated", clo["id"], iid, None,
                         {"record": rid, "nextReview": version["nextReview"]["date"],
                          "triggers": [t["id"] for t in version["triggers"]]})
        pid = f"PKG-{concern['id']}"
        clo["package_id"] = pid
        saved = self.store.save("Closure", clo["id"], clo, clo["revision"])
        items = self._package_items(concern)
        audit = self._package_audit(items)
        rules = self.closure_rules["records"]
        self.store.create("RecordsPackage", pid, iid, {
            "package_id": pid, "concern_id": concern["id"], "status": "offered", "built_at": now, "items": items,
            "audit": audit, "hash": digest({"items": items, "audit": audit}), "classification": rules["classification"],
            "custody": None})
        self.store.audit(now, "U-SYSTEM", "records.package_built", pid, iid, None,
                         {"items": len(items), "auditEntries": audit["entries"], "closure": clo["id"]})
        for u in self.store.list("User"):
            if u.get("role") == rules["custodian_role"]:
                self._notify(f"NTF-{pid}-{u['id']}", u["id"], iid, pid,
                             f"{concern['id']} was closed. Records package {pid} ({len(items)} records) waits for custody.")
        self._notify(f"NTF-{clo['id']}-approved", version["submitted_by"], iid, clo["id"],
                     f"{user['name']} approved the closure of {concern['id']}. Next review {version['nextReview']['date']}.")
        return {"revision": saved["revision"], "status": "approved", "package": pid}

    # -- the records package ---------------------------------------------------------------------
    def _package_items(self, concern):
        """Every record of the case, as (kind, id, revision, immutable, hash), in the order a case runs."""
        iid, cid = concern["institutionId"], concern["id"]
        refs = [("Concern", cid)] + [("Submission", s) for s in concern.get("sources", []) if s.startswith("SUB-")]
        reqs = [r for r in self.store.list("Request", iid) if r["concern_id"] == cid]
        replies = [rp for rp in self.store.list("Reply") if rp["request_id"] in {r["id"] for r in reqs}]
        refs += [("Request", r["id"]) for r in reqs] + [("Reply", rp["id"]) for rp in replies]
        docs = [d for rp in replies for d in rp["documents"]]
        asm = next((a for a in self.store.list("Assessment", iid) if a.get("concern_id") == cid), None)
        if asm:
            refs.append(("Assessment", asm["id"]))
            basis = []
            for v in asm["versions"]:
                refs.append(("RamVersion", v["version_id"]))
                basis += self.store.get("RamVersion", v["version_id"])["x_prototype"]["basisSubmissions"]
            refs += [("Submission", s) for s in dict.fromkeys(basis)]
            for r in self._rounds(asm["id"]):
                refs.append(("ReviewRound", r["id"]))
                if r.get("draft_id"):
                    refs.append(("RamDraft", r["draft_id"]))
                refs += [("AgentRun", run["id"]) for run in r["agentRuns"]]
        act = self._case_action(cid)
        if act:
            refs.append(("Action", act["id"]))
            refs += [("Obligation", o) for o in act["obligations"]]
            oids = set(act["obligations"])
            for p in self.store.list("Proof"):
                if p["obligation_id"] in oids:
                    refs.append(("Proof", p["id"]))
                    docs += p["documents"]
            refs += [("ExtensionRequest", e["id"]) for e in self.store.list("ExtensionRequest") if e["obligation_id"] in oids]
            refs += [("AgentRun", run["id"]) for run in act.get("matchRuns", [])]
        refs += [("Document", d) for d in dict.fromkeys(docs)]
        clo = self._case_closure(cid)
        if clo:
            refs.append(("Closure", clo["id"]))
        out, seen = [], set()
        for kind, rid in refs:
            if (kind, rid) in seen:
                continue
            seen.add((kind, rid))
            r = self.store.get(kind, rid)
            if r is None:
                continue
            row = self.store.conn.execute("SELECT immutable FROM resources WHERE kind=? AND id=?", (kind, rid)).fetchone()
            out.append({"kind": kind, "id": rid, "revision": r["revision"], "immutable": bool(row[0]),
                        "hash": digest(r)[:16]})
        return out

    def _package_audit(self, items, upto=None):
        subjects = {i["id"] for i in items} | {s for s in (self.store.get("Concern", items[0]["id"]) or {}).get("sources", [])}
        rows = [r for r in self.store.audit_rows(subjects) if upto is None or r["sequence"] <= upto]
        return {"entries": len(rows), "upto": rows[-1]["sequence"] if rows else 0,
                "hash": digest([{k: r[k] for k in ("sequence", "at", "actor_id", "action", "subject", "reason", "details")}
                                for r in rows])[:16]}

    def accept_package(self, package_id, user_id, if_match, key):
        user = self.user(user_id)
        pkg = self.store.get("RecordsPackage", package_id)
        require(pkg, 404, "NOT_FOUND", "No such records package.")
        rules = self.closure_rules["records"]
        require(user["role"] == rules["custodian_role"], 403, "NOT_ALLOWED", "Only the records custodian takes custody.")

        def perform():
            fresh = self.store.get("RecordsPackage", package_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The package changed since you loaded it. Reload.")
            require(fresh["status"] == "offered", 409, "ALREADY_ACCEPTED", "This package is already in custody.")
            now_items = {(i["kind"], i["id"]): i for i in self._package_items(self.store.get("Concern", fresh["concern_id"]))}
            changed = [i["id"] for i in fresh["items"] if now_items.get((i["kind"], i["id"]), {}).get("hash") != i["hash"]]
            require(not changed, 409, "PACKAGE_CHANGED", f"These records changed since the package was built: {', '.join(changed)}.")
            audit = self._package_audit(fresh["items"], fresh["audit"]["upto"])
            require(audit == fresh["audit"], 409, "AUDIT_CHANGED", "The case's audit entries don't match the package.")
            closed = fresh["built_at"][:10]
            until = f"{int(closed[:4]) + rules['retention_years']}{closed[4:]}"
            fresh.update({"status": "accepted", "custody": {
                "by": user["id"], "at": self.clock(), "retainUntil": until,
                "rule": f"{rules['retention_years']} years from {rules['retention_from']} (assumed)",
                "verified": f"All {len(fresh['items'])} record hashes and the audit hash recomputed and matched."}})
            saved = self.store.save("RecordsPackage", package_id, fresh, fresh["revision"])
            self.store.audit(self.clock(), user["id"], "records.accepted", package_id, fresh["institutionId"], None,
                             {"hash": fresh["hash"], "retainUntil": until, "items": len(fresh["items"])})
            return {"revision": saved["revision"], "status": "accepted", "retainUntil": until}

        return self.store.command(user["id"], "accept-package", package_id, key, {"ifMatch": if_match}, perform)
