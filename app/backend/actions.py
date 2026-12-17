"""Stage 04, authorise and issue: a supervisory action drafted from an approved RAM's findings.

The case owner drafts the action from the findings of the approved RAM version. Each
requirement names its type and the finding it rests on. The owner submits an exact version of
the terms; the holder of the delegated authority for the bank's peer group authorises that
version, or returns it with a reason. Authorising issues it at once, as a platform step:
obligations are registered with due dates the system sets from the requirement type, and
delivery is recorded with a receipt. Nothing is sent. Authority and due-date rules are the
assumed ones in config/reference/authority_v1.json.
"""
import copy
import datetime as dt
import hashlib
import json

from .core import holder_names, require

REQUIREMENT_LABELS = {
    "board_resolution": "Board resolution", "policy_update": "Policy update", "remediation_plan": "Remediation plan",
    "independent_validation": "Independent validation", "monitoring_report": "Monitoring report",
}
ROLE_LABELS = {"fss_director": "FSS director", "group_head": "group head", "division_chief": "division chief"}
EDITABLE = ("draft", "returned")
MAX_TEXT = 2000


def _when(ts):
    d = dt.datetime.fromisoformat(ts)
    return f"{d.day} {d:%b %Y}, {d:%H:%M}"


def _hash(terms):
    return hashlib.sha256(json.dumps(terms, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


class ActionsMixin:
    """Mixed into Service; uses its store, clock, users, authority and notices."""

    # -- reading -------------------------------------------------------------------------------
    def _requirement_types(self):
        days = self.authority["due_dates"]["requirement_types"]
        return [{"id": k, "label": REQUIREMENT_LABELS.get(k, k.replace("_", " ")), "workingDays": v["working_days"]}
                for k, v in days.items()]

    def _case_action(self, concern_id):
        hits = [a for a in self.store.list("Action") if a["concern_id"] == concern_id]
        return hits[-1] if hits else None

    def _approved_basis(self, concern):
        """The approved RAM version of the case's assessment, and its findings."""
        asm = next((a for a in self.store.list("Assessment", concern["institutionId"])
                    if a.get("concern_id") == concern["id"]), None)
        if not asm or asm["status"] != "approved":
            return asm, None, []
        vid = asm["approved_version_id"]
        doc = self._version_doc(vid)
        findings = [{"id": r["id"], "title": r["title"], "details": r.get("details"),
                     "proposedAction": (r.get("x_proposedAction") or {}).get("text"),
                     "targetDate": (r.get("x_proposedAction") or {}).get("targetDate")}
                    for r in doc.get("assessmentRecords", [])]
        return asm, vid, findings

    def _authoriser_role(self, iid):
        group = self.store.get("Institution", iid)["peer_group"]
        return group, self.authority["approvals"]["directive_approval"][group]

    def _action_gates(self, act, user):
        """What must hold before this exact version can be authorised. Same shape as the RAM gates."""
        gates = []

        def gate(gid, label, state, detail):
            gates.append({"id": gid, "label": label, "state": state, "detail": detail})

        group, role = self._authoriser_role(act["institutionId"])
        holders = [u["name"] for u in self.store.list("User") if u["side"] == "bsp" and u["role"] == role]
        ok = user["role"] == role and user["id"] != act["drafted_by"]
        gate("authority", "Delegated authority", "pass" if ok else "fail",
             f"Directives to {group} banks are authorised by the {ROLE_LABELS.get(role, role)}{holder_names(holders, ROLE_LABELS.get(role, role))}."
             + ("" if ok else " The drafter can't authorise their own action." if user["id"] == act["drafted_by"]
                else f" Your role is {user['title'][:1].lower()}{user['title'][1:]}."))
        latest = act["versions"][-1] if act["versions"] else None
        submitted = bool(latest and latest["status"] == "submitted" and act["status"] == "submitted")
        gate("version", "Exact terms submitted", "pass" if submitted else "fail",
             f"Terms v{latest['version']} were submitted {_when(latest['submitted_at'])}, hash {latest['hash']}."
             if submitted else "No submitted terms are waiting for authorisation.")
        asm = self.store.get("Assessment", act["basis"]["assessmentId"])
        approved = asm["status"] == "approved" and asm.get("approved_version_id") == act["basis"]["ramVersionId"]
        gate("basis", "Rests on an approved RAM", "pass" if approved else "fail",
             f"{act['basis']['ramVersionId']} is the approved version." if approved
             else f"{act['basis']['ramVersionId']} is no longer the approved version.")
        terms = latest["terms"] if latest else act["terms"]
        known = {f["id"] for f in act["basis"]["findings"]}
        loose = [r["id"] for r in terms["requirements"] if r.get("findingId") not in known]
        gate("grounded", "Every requirement rests on a finding", "fail" if loose else "pass",
             f"Not linked to an approved finding: {', '.join(loose)}." if loose
             else f"All {len(terms['requirements'])} requirements cite a finding in {act['basis']['ramVersionId']}.")
        gate("due", "Due dates set by the system", "pass",
             "Each due date counts working days from issue, by requirement type (assumed table).")
        return gates

    def _due_preview(self, terms):
        days = self.authority["due_dates"]["requirement_types"]
        out = {}
        for r in terms["requirements"]:
            if r.get("type") in days:
                n = days[r["type"]]["working_days"]
                out[r["id"]] = {"workingDays": n, "ifIssuedToday": self._add_days(self._today(), n)}
        return out

    def action_view(self, concern, user):
        """The case's stage 04 block, for case_view."""
        act = self._case_action(concern["id"])
        asm, vid, findings = self._approved_basis(concern)
        users = {u["id"]: u for u in self.store.list("User")}
        group, role = self._authoriser_role(concern["institutionId"])
        out = {"requirementTypes": self._requirement_types(), "basis": {"ramVersionId": vid, "findings": findings},
               "authoriser": {"role": role, "label": ROLE_LABELS.get(role, role),
                              "names": [u["name"] for u in users.values() if u.get("role") == role]},
               "action": None,
               "can": {"draft": bool(vid) and act is None and user["id"] == concern["owner"]}}
        if not act:
            return out
        latest = act["versions"][-1] if act["versions"] else None
        shown = act["terms"] if act["status"] in EDITABLE else latest["terms"]
        obligations = [self.store.get("Obligation", o) for o in act.get("obligations", [])]
        out["action"] = {
            **{k: act.get(k) for k in ("id", "revision", "status", "type", "basis", "drafted_at", "delivery",
                                       "approved_at", "issued_at")},
            "draftedBy": users[act["drafted_by"]], "approvedBy": users.get(act.get("approved_by")),
            "recipient": users.get((act.get("delivery") or {}).get("to")),
            "terms": shown, "versions": act["versions"], "due": self._due_preview(shown),
            "gates": self._action_gates(act, user) if act["status"] == "submitted" else None,
            "obligations": [{k: o[k] for k in ("id", "requirement_type", "text", "due_date", "due_rule", "status",
                                               "finding_id")} for o in obligations],
        }
        out["can"].update({
            "edit": act["status"] in EDITABLE and user["id"] == act["drafted_by"],
            "decide": act["status"] == "submitted" and not any(
                g["state"] == "fail" for g in self._action_gates(act, user)),
        })
        return out

    # -- commands --------------------------------------------------------------------------------
    def draft_action(self, concern_id, user_id, if_match, key):
        user = self.user(user_id)
        concern = self.store.get("Concern", concern_id)
        require(concern, 404, "NOT_FOUND", "No such case.")
        require(user["id"] == concern["owner"], 403, "NOT_ALLOWED", "Only the case owner drafts the action.")
        asm, vid, findings = self._approved_basis(concern)
        require(vid, 409, "RAM_NOT_APPROVED", "Draft the action once the RAM is approved; it rests on approved findings.")
        require(findings, 409, "NO_FINDINGS", "The approved RAM has no findings to act on.")

        def perform():
            fresh = self.store.get("Concern", concern_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The case changed since you loaded it. Reload.")
            require(self._case_action(concern_id) is None, 409, "ACTION_EXISTS", "This case already has an action.")
            n = len(self.store.list("Action")) + 1
            aid = f"ACT-{n:04d}"
            inst = self.store.get("Institution", concern["institutionId"])
            first = findings[0]
            terms = {"title": f"Directive to {inst['name']}: {first['title'].lower()}",
                     "summary": first["details"] or "",
                     "requirements": [{"id": f"R{i + 1}", "type": None, "text": f["proposedAction"] or "",
                                       "findingId": f["id"]} for i, f in enumerate(findings)]}
            self.store.create("Action", aid, concern["institutionId"], {
                "action_id": aid, "concern_id": concern_id, "type": "directive", "status": "draft",
                "basis": {"assessmentId": asm["id"], "ramVersionId": vid,
                          "findings": [{"id": f["id"], "title": f["title"]} for f in findings]},
                "terms": terms, "versions": [], "obligations": [],
                "drafted_at": self.clock(), "drafted_by": user["id"]})
            self.store.audit(self.clock(), user["id"], "action.drafted", aid, concern["institutionId"], None,
                             {"concern": concern_id, "ramVersion": vid, "findings": [f["id"] for f in findings]})
            return {"action": aid}

        return self.store.command(user["id"], "draft-action", concern_id, key, {"ifMatch": if_match}, perform)

    def _editable(self, action_id, user):
        act = self.store.get("Action", action_id)
        require(act, 404, "NOT_FOUND", "No such action.")
        require(user["id"] == act["drafted_by"], 403, "NOT_ALLOWED", "Only the drafter edits the action's terms.")
        require(act["status"] in EDITABLE, 409, "NOT_EDITABLE", "The terms are submitted; they can change only if returned.")
        return act

    def edit_action(self, action_id, user_id, if_match, key, payload):
        user = self.user(user_id)
        self._editable(action_id, user)
        op = dict(payload)
        types = self.authority["due_dates"]["requirement_types"]

        def text(value, what):
            require(isinstance(value, str) and len(value.strip()) <= MAX_TEXT, 422, "INVALID_TEXT",
                    f"Give the {what} as text of at most {MAX_TEXT:,} characters.")
            return value.strip()

        def perform():
            act = self.store.get("Action", action_id)
            require(act["revision"] == if_match, 412, "STALE_REVISION", "The action changed since you loaded it. Reload.")
            require(act["status"] in EDITABLE, 409, "NOT_EDITABLE", "The terms are submitted.")
            terms, kind = act["terms"], op.get("op")
            known = {f["id"] for f in act["basis"]["findings"]}
            if kind in ("set_title", "set_summary"):
                terms[kind[4:]] = text(op.get("value"), kind[4:])
            elif kind == "add_requirement":
                ids = [int(r["id"][1:]) for r in terms["requirements"]]
                terms["requirements"].append({"id": f"R{max(ids, default=0) + 1}", "type": None, "text": "",
                                              "findingId": act["basis"]["findings"][0]["id"]})
            elif kind in ("set_requirement", "remove_requirement"):
                req = next((r for r in terms["requirements"] if r["id"] == op.get("requirementId")), None)
                require(req, 422, "UNKNOWN_REQUIREMENT", "No such requirement in these terms.")
                if kind == "remove_requirement":
                    terms["requirements"].remove(req)
                else:
                    if "type" in op:
                        require(op["type"] in types, 422, "INVALID_TYPE", "Pick a requirement type from the list.")
                        req["type"] = op["type"]
                    if "text" in op:
                        req["text"] = text(op["text"], "requirement")
                    if "findingId" in op:
                        require(op["findingId"] in known, 422, "UNKNOWN_FINDING", "Link the requirement to an approved finding.")
                        req["findingId"] = op["findingId"]
            else:
                require(False, 422, "UNKNOWN_EDIT", "Unknown edit.")
            saved = self.store.save("Action", action_id, act, act["revision"])
            self.store.audit(self.clock(), user["id"], "action.edited", action_id, act["institutionId"], None,
                             {k: v for k, v in op.items() if k in ("op", "requirementId", "type", "findingId")})
            return {"revision": saved["revision"]}

        return self.store.command(user["id"], "edit-action", action_id, key, payload | {"ifMatch": if_match}, perform)

    def submit_action(self, action_id, user_id, if_match, key):
        user = self.user(user_id)
        self._editable(action_id, user)
        types = self.authority["due_dates"]["requirement_types"]

        def perform():
            act = self.store.get("Action", action_id)
            require(act["revision"] == if_match, 412, "STALE_REVISION", "The action changed since you loaded it. Reload.")
            terms = act["terms"]
            problems = []
            if not terms["title"].strip():
                problems.append("a title")
            if not terms["requirements"]:
                problems.append("at least one requirement")
            for r in terms["requirements"]:
                if r.get("type") not in types:
                    problems.append(f"a type for {r['id']}")
                if not r.get("text", "").strip():
                    problems.append(f"the text of {r['id']}")
            require(not problems, 422, "TERMS_INCOMPLETE", f"The terms need {', '.join(problems)}.")
            version = len(act["versions"]) + 1
            frozen = copy.deepcopy(terms)
            act["versions"].append({"version": version, "terms": frozen, "hash": _hash(frozen), "status": "submitted",
                                    "submitted_at": self.clock(), "submitted_by": user["id"]})
            act["status"] = "submitted"
            saved = self.store.save("Action", action_id, act, act["revision"])
            self.store.audit(self.clock(), user["id"], "action.submitted", action_id, act["institutionId"], None,
                             {"version": version, "hash": act["versions"][-1]["hash"]})
            _, role = self._authoriser_role(act["institutionId"])
            for u in self.store.list("User"):
                if u.get("role") == role and u["side"] == "bsp":
                    self._notify(f"NTF-{action_id}-v{version}-submitted-{u['id']}", u["id"], act["institutionId"], action_id,
                                 f"{user['name']} submitted {action_id} v{version} for your authorisation.")
            return {"revision": saved["revision"], "version": version}

        return self.store.command(user["id"], "submit-action", action_id, key, {"ifMatch": if_match}, perform)

    def decide_action(self, action_id, user_id, if_match, key, payload):
        """Authorise the exact submitted version (and issue it), or return it to the drafter with a reason."""
        user = self.user(user_id)
        act = self.store.get("Action", action_id)
        require(act, 404, "NOT_FOUND", "No such action.")
        decision, reason = payload.get("decision"), (payload.get("reason") or "").strip()
        require(decision in ("authorise", "return"), 422, "INVALID_DECISION", "Authorise or return.")
        require(decision == "authorise" or reason, 422, "REASON_REQUIRED", "Say why the terms go back to the drafter.")
        require(len(reason) <= 1000, 422, "REASON_TOO_LONG", "Keep the reason under 1,000 characters.")

        def perform():
            fresh = self.store.get("Action", action_id)
            require(fresh["revision"] == if_match, 412, "STALE_REVISION", "The action changed since you loaded it. Reload.")
            latest = fresh["versions"][-1] if fresh["versions"] else None
            require(latest and payload.get("version") == latest["version"], 409, "NOT_LATEST",
                    f"Decide on the latest submitted terms, v{latest['version'] if latest else '?'}.")
            gates = self._action_gates(fresh, user)
            failed = [g for g in gates if g["state"] == "fail"]
            if failed:
                require(False, 403 if failed[0]["id"] == "authority" else 409, "GATE_FAILED",
                        " ".join(f"{g['label']}: {g['detail']}" for g in failed))
            latest.update({"status": "authorised" if decision == "authorise" else "returned",
                           "decided_at": self.clock(), "decided_by": user["id"], "reason": reason or None})
            if decision == "return":
                fresh["status"] = "returned"
                saved = self.store.save("Action", action_id, fresh, fresh["revision"])
                self.store.audit(self.clock(), user["id"], "action.returned", action_id, fresh["institutionId"], reason,
                                 {"version": latest["version"]})
                self._notify(f"NTF-{action_id}-v{latest['version']}-returned", fresh["drafted_by"], fresh["institutionId"],
                             action_id, f"{user['name']} returned {action_id} v{latest['version']}: {reason}")
                return {"revision": saved["revision"], "status": "returned"}
            saved = self._issue(fresh, latest, user, gates)
            return {"revision": saved["revision"], "status": "issued", "obligations": saved["obligations"]}

        return self.store.command(user["id"], "decide-action", action_id, key, payload | {"ifMatch": if_match}, perform)

    def _issue(self, act, version, user, gates):
        """The platform step after authorisation: register obligations with system due dates, record delivery."""
        now, today, iid = self.clock(), self._today(), act["institutionId"]
        days = self.authority["due_dates"]["requirement_types"]
        start = len(self.store.list("Obligation"))
        ids = []
        self.store.audit(now, user["id"], "action.approved", act["id"], iid, None,
                         {"version": version["version"], "hash": version["hash"],
                          "gates": {g["id"]: g["state"] for g in gates}})
        for i, r in enumerate(version["terms"]["requirements"]):
            oid = f"OBL-{start + i + 1:04d}"
            n = days[r["type"]]["working_days"]
            self.store.create("Obligation", oid, iid, {
                "obligation_id": oid, "action_id": act["id"], "institution_id": iid, "requirement_type": r["type"],
                "text": r["text"], "finding_id": r["findingId"], "requirement_id": r["id"],
                "due_date": self._add_days(today, n), "due_rule": f"{n} working days after issue", "status": "open"})
            ids.append(oid)
        contact = next((u for u in self.store.list("User") if u.get("institution_id") == iid
                        and u.get("role") == "institution_contact"), None)
        receipt = f"RCPT-{act['id']}-{today}"
        act.update({"status": "issued", "approved_at": now, "approved_by": user["id"], "issued_at": now,
                    "authorised_version": version["version"], "obligations": ids,
                    "delivery": {"channel": "portal (SIM)", "to": contact and contact["id"], "receipt": receipt,
                                 "status": "recorded, not sent"}})
        saved = self.store.save("Action", act["id"], act, act["revision"])
        self.store.audit(now, "U-SYSTEM", "action.issued", act["id"], iid, None,
                         {"version": version["version"], "obligations": ids, "receipt": receipt, "channel": "portal (SIM)"})
        self._bank_answers(act, [self.store.get("Obligation", o) for o in ids])
        concern = self.store.get("Concern", act["concern_id"])
        answered = any(self.store.get("Obligation", o)["status"] == "proof_received" for o in ids)
        concern.update({"stage": "05", "status": "verifying" if answered else "awaiting_proof"})
        self.store.save("Concern", concern["id"], concern, concern["revision"])
        self._notify(f"NTF-{act['id']}-issued", act["drafted_by"], iid, act["id"],
                     f"{user['name']} authorised {act['id']} v{version['version']}. It was issued with "
                     f"{len(ids)} obligation{'s' if len(ids) != 1 else ''}; receipt {receipt}.")
        return saved
