"""Comment-resolution agent: checks a resubmitted RAM version against each reviewer comment.

The agent the Day 2 room chose (card: config/agents/comment_resolution_v1.json). It sits at
stage 03, after the reviewer returns a RAM version and the preparer resubmits. For every
comment it reports resolved, partly_resolved, unresolved or cannot_judge, with the evidence,
and stops with BLOCKED when a comment cannot be judged from the record.

Two layers, kept apart on purpose:

- Platform checks are deterministic code: resolving each comment's anchor in both versions,
  diffing them, and checking that every new citation resolves (the passage exists, asserts
  the cited fact and belongs to the same institution).
- Interpretation is the provider's job: turning comment text into asks, and judging whether
  new narrative answers an ask. ``RulesProvider`` is the offline, deterministic baseline.
  A model-backed provider can replace it behind the same two methods; the platform checks
  and the scoring stay the same.

The agent never writes to its inputs, never treats the preparer's response as evidence, and
never accepts, approves or closes anything. Standard library only.
"""
import copy
import hashlib
import json
import re

AGENT_ID = "CR"
AGENT_VERSION = "comment-resolution-0.1.0"
CITATION_KINDS = ("frp_indicator", "peer_statistic", "passage")
RATING_LABELS = {"inherentRisk": {1: "high", 2: "above average", 3: "moderate", 4: "low"},
                 "qrm": {1: "weak", 2: "inadequate", 3: "acceptable", 4: "strong"}}
PERIOD = re.compile(r"\b(20\d\d)Q([1-4])\b")


# -- JSON paths -----------------------------------------------------------------------------
def resolve(doc, pointer):
    """Follow a '/a/b/0' path; list steps match an element's id, or an index. None if missing."""
    x = doc
    for part in [p for p in pointer.split("/") if p]:
        if isinstance(x, list):
            x = next((e for e in x if isinstance(e, dict) and e.get("id") == part), None) if not part.isdigit() \
                else (x[int(part)] if int(part) < len(x) else None)
        elif isinstance(x, dict):
            x = x.get(part)
        else:
            return None
        if x is None:
            return None
    return x


def related_paths(target):
    """The anchor and the paths a reply to it may reasonably change."""
    parts = [p for p in target.split("/") if p]
    if not parts:
        return ["/"]
    if parts[0] == "entries" and len(parts) >= 3:
        base = f"/entries/{parts[1]}"
        field = parts[2] if parts[2] != "notebooks" else (parts[3] if len(parts) > 3 else "")
        out = [target, f"{base}/{field}", f"{base}/notebooks/{field}", f"{base}/netRisk", f"{base}/writeUp"]
        return list(dict.fromkeys(p for p in out if not p.endswith("/")))
    if parts[0] == "institutionalSupport" and len(parts) == 2:
        return [target, f"/ilsWriteUps/{parts[1]}", f"/x_prototype/ilsCitations/{parts[1]}", "/overallIlsOverride"]
    return [target]


def walk(x, path=""):
    if isinstance(x, dict):
        yield path, x
        for k, v in x.items():
            yield from walk(v, f"{path}/{k}")
    elif isinstance(x, list):
        for n, v in enumerate(x):
            yield from walk(v, f"{path}/{n}")
    else:
        yield path, x


def citations(x, base):
    return {c["id"]: (base + p, c) for p, c in walk(x) if isinstance(c, dict) and c.get("kind") in CITATION_KINDS and "id" in c}


def strings(x):
    return [v for _, v in walk(x) if isinstance(v, str) and len(v) > 20]


# -- provider: comment text -> asks; narrative -> answered? ------------------------------------
STOP = set("""a an the and or of to in on for with by at as is are be it its this that these those from was were has have
had not no any how whether why what when which who did do does so than then there their our your his her them they
we you i me my show add say address explain include reflect state rate revisit cite lower raise use make give see sees
approver approve looks look far well above below more less each one two why could would should may might will can
must per so""".split())
META = set("narrative qrm rating sentence card write-up writeup paragraph section text entry comment ram".split())


def stem(w):
    return w.lower()[:5]


def topic_words(text):
    """Key words of an ask, one per stem, in the order they appear."""
    out, seen = [], set()
    for w in re.findall(r"[A-Za-z][A-Za-z\-]+", text):
        low = w.lower()
        if low in STOP or low in META or len(low) <= 2 or stem(low) in seen:
            continue
        seen.add(stem(low))
        out.append(low)
    return out


class RulesProvider:
    """Deterministic baseline. Keyword rules only; no network, no model."""

    name = "rules-v1"
    coverage_threshold = 0.6

    def extract_asks(self, text):
        """Split a comment into asks. Each ask has alternatives; any one alternative meets it."""
        parts = re.split(r"\(\s*[a-z]\s*\)", text)
        if len(parts) > 1:
            sentences = [p.strip(" ,.;") for p in parts[1:]]
            sentences = [re.sub(r"(^and\s+)|([,;]?\s+and$)", "", s) for s in sentences if s]
        else:
            sentences = [s.strip() for s in re.split(r"(?<=[.?!])\s+", text) if s.strip()]
        asks, question = [], None
        for s in sentences:
            low = s.lower().rstrip(".")
            if s.endswith("?"):
                question = {"kind": "question", "text": s, "events": re.findall(r"\b(meeting|call|visit|discussion|told us|confirm\w*)\b", low)}
                asks.append({"text": s, "alternatives": [question]})
                continue
            if not re.match(r"^(please\s+)?(rate|revisit|cite|show|add|say|address|explain|include|reflect|state|lower|raise|"
                            r"give|provide|update|remove|correct|confirm|use|refresh|describe|discuss|note|mention|clarify|"
                            r"expand|quantify|assess|set|replace|link|justify)\b", low):
                continue  # context, not an ask
            if re.match(r"^reflect (that|this|it)\b", low) and question:
                asks.append({"text": s, "alternatives": [{"kind": "depends_on_question", "text": s}]})
                continue
            if low.startswith("add a finding"):
                head, _, rest = low.partition(", with ")
                asks.append({"text": head, "alternatives": [{"kind": "new_finding", "topic": topic_words(head[len("add a finding"):])}]})
                for piece in re.split(r"\s+and\s+", rest):
                    if "proposed action" in piece:
                        asks.append({"text": piece, "alternatives": [{"kind": "finding_field", "field": "x_proposedAction.text"}]})
                    elif "target date" in piece or "deadline" in piece:
                        asks.append({"text": piece, "alternatives": [{"kind": "finding_field", "field": "x_proposedAction.targetDate"}]})
                continue
            alternatives = []
            for alt in re.split(r",?\s+or\s+(?=(?:explain|revisit|rate|say|lower|raise)\b)", low):
                alternatives.append(self._one(alt, s))
            asks.append({"text": s, "alternatives": alternatives})
        return asks

    def _one(self, alt, original):
        if re.match(r"^(rate|revisit|lower|raise)\b", alt):
            level = next((lvl for scale in RATING_LABELS.values() for lvl in scale.values()
                          if re.search(rf"\b{lvl}\b", alt)), None)
            return {"kind": "rating_change", "level": level}
        if alt.startswith("cite"):
            source = ("credit_committee_minutes" if "committee" in alt else "board_minutes" if "minutes" in alt
                      else "news" if "news" in alt else None)
            return {"kind": "new_passage_citation", "document_type": source}
        if "peer median" in alt or "peer average" in alt:
            return {"kind": "new_peer_citation", "topic": topic_words(alt.replace("peer median", ""))}
        if "since the last approved" in alt or "prior period" in alt or "previous period" in alt or "r21" in alt:
            m = PERIOD.search(original)
            return {"kind": "new_prior_period_citation", "period": m.group(0) if m else None, "topic": topic_words(PERIOD.sub("", alt))}
        return {"kind": "narrative", "topic": topic_words(alt)}

    def judge_narrative(self, topic, new_text):
        """Does the new text speak to the topic? Returns (met, covered words)."""
        hay = {stem(w) for w in re.findall(r"[A-Za-z][A-Za-z\-]+", new_text)}
        covered = [w for w in topic if stem(w) in hay]
        return bool(topic) and len(covered) / len(topic) >= self.coverage_threshold, covered


# -- the agent ------------------------------------------------------------------------------
def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()


def run(before, after, comments, responses, library, *, owner, run_at, card, provider=None, superseded=None,
        changed_citations=None, earlier=None):
    """Check `after` against each comment on `before`. Inputs are not modified.

    library: {"passages": {id: passage}, "documents": {id: document}}
    superseded: {submission_id: newer submission_id}, to flag stale evidence.
    changed_citations: optional ids of citations whose figure differs in the newer submission. When given,
        only those are flagged; without it, any citation of a superseded submission is.
    earlier: optional {version id: document} of earlier versions of the same assessment. A comment carried
        over from an earlier round is judged against the version it was written on (its ram_version_id),
        so work done in between counts.
    Returns the run record.
    """
    provider = provider or RulesProvider()
    superseded = superseded or {}
    before, after = copy.deepcopy(before), copy.deepcopy(after)
    earlier = {k: copy.deepcopy(v) for k, v in (earlier or {}).items() if k != before["assessment"]["id"]}
    trace, items = [], []
    meta_b, meta_a = before.get("x_prototype", {}), after.get("x_prototype", {})
    institution = meta_b.get("institutionId")
    inputs = {"before": before["assessment"]["id"], "after": after["assessment"]["id"],
              "before_sha256": digest(before), "after_sha256": digest(after),
              "comments": [c["comment_id"] for c in comments], "provider": provider.name}
    if earlier:
        inputs["earlier"] = {k: digest(v) for k, v in sorted(earlier.items())}

    def step(action, **detail):
        trace.append({"step": len(trace) + 1, "action": action, **detail})

    step("load_inputs", **inputs)
    if meta_a.get("supersedes") != before["assessment"]["id"] or meta_a.get("institutionId") != institution:
        step("stop", reason="The resubmitted version does not supersede the returned version of the same assessment")
        return _record(inputs, run_at, owner, card, trace, [], "FAILED")
    if any((d.get("x_prototype") or {}).get("institutionId") != institution for d in earlier.values()):
        step("stop", reason="An earlier version belongs to another institution")
        return _record(inputs, run_at, owner, card, trace, [], "FAILED")

    responses = {r["comment_id"]: r["text"] for r in responses}
    for c in comments:
        cid = c["comment_id"]
        base = earlier.get(c.get("ram_version_id"), before)
        step("read_comment", comment=cid, target=c["target"],
             **({"baseline": base["assessment"]["id"]} if base is not before else {}))
        if c["target"] != "/" and resolve(base, c["target"]) is None:
            items.append(_item(c, "cannot_judge", "The comment's anchor is not in the returned version.", [], [], responses))
            step("judge", comment=cid, status="cannot_judge", reason="anchor missing")
            continue
        paths = related_paths(c["target"])
        b_sub = {p: resolve(base, p) for p in paths}
        a_sub = {p: resolve(after, p) for p in paths}
        changed = [p for p in paths if b_sub[p] != a_sub[p]]
        b_cits = {}
        for p in paths:
            b_cits.update(citations(b_sub[p], p if p != "/" else ""))
        a_cits = {}
        for p in paths:
            a_cits.update(citations(a_sub[p], p if p != "/" else ""))
        new_cits = {k: v for k, v in a_cits.items() if k not in b_cits}
        valid, invalid = {}, {}
        for k, (path, cit) in new_cits.items():
            problem = _citation_problem(cit, library, institution)
            (invalid if problem else valid)[k] = (path, cit, problem)
        old_strings = set()
        for p in paths:
            old_strings |= set(strings(b_sub[p]))
        new_text = " ".join(s for p in paths for s in strings(a_sub[p]) if s not in old_strings)
        step("diff", comment=cid, paths=paths, changed=changed, new_citations=sorted(valid), invalid_citations=sorted(invalid))

        asks = provider.extract_asks(c["text"])
        step("extract_asks", comment=cid, asks=[a["text"] for a in asks])
        judged, unjudgeable = [], []
        question_ok = True
        for ask in asks:
            results = []
            for alt in ask["alternatives"]:
                met, why, evidence = _judge_alt(alt, provider, base, after, c, paths, changed, valid, new_text,
                                                library, institution)
                if alt["kind"] == "question":
                    question_ok = met is not None
                if alt["kind"] == "depends_on_question" and not question_ok:
                    met, why = None, "Depends on the question above, which the record cannot answer."
                results.append({"kind": alt["kind"], "met": met, "why": why, "evidence": evidence})
            if any(r["met"] is True for r in results):
                outcome = True
            elif any(r["met"] is None for r in results):
                outcome = None
            else:
                outcome = False
            if outcome is None:
                unjudgeable.append(ask["text"])
            judged.append({"ask": ask["text"], "met": outcome, "checks": results})
        evidence = sorted({e for j in judged for r in j["checks"] if r["met"] for e in r["evidence"]})
        if changed_citations is None:  # broad: any citation of a replaced return near the anchor
            stale = sorted((path, cit["submissionId"]) for path, cit in a_cits.values() if cit.get("submissionId") in superseded)
        else:  # narrow: only changed figures inside the evidence the finding rests on
            stale = sorted((path, cit["submissionId"]) for k, (path, cit) in a_cits.items() if k in changed_citations
                           and cit.get("submissionId") in superseded and any(path.startswith(e) for e in evidence))
        if unjudgeable or not asks:
            status = "cannot_judge"
            reason = ("No ask could be read from the comment." if not asks else
                      "Cannot be judged from the record: " + "; ".join(unjudgeable))
        else:
            met = [j for j in judged if j["met"]]
            status = "resolved" if len(met) == len(judged) else "partly_resolved" if met else "unresolved"
            reason = "; ".join(f"{'met' if j['met'] else 'not met'}: {j['ask']}" for j in judged)
        warnings = [f"Invalid citation {k}: {problem}" for k, (_, _, problem) in sorted(invalid.items())]
        warnings += [f"Cites a figure from {sid} that changed in {superseded[sid]}, at {p}" if changed_citations is not None
                     else f"Cites {sid}, since replaced by {superseded[sid]}, at {p}" for p, sid in stale]
        items.append(_item(c, status, reason, judged, evidence, responses, warnings))
        step("judge", comment=cid, status=status)

    blocked = [i["comment_id"] for i in items if i["status"] == "cannot_judge"]
    open_items = [i["comment_id"] for i in items if i["status"] in ("partly_resolved", "unresolved")]
    outcome = "BLOCKED" if blocked else "OPEN_ITEMS" if open_items else "ALL_RESOLVED"
    if blocked:
        step("stop", reason="Some comments cannot be judged from the record", comments=blocked)
    step("notify", to=owner, outcome=outcome)
    record = _record(inputs, run_at, owner, card, trace, items, outcome)
    record["open_items"], record["blocked_on"] = open_items, blocked
    return record


def _citation_problem(cit, library, institution):
    if cit["kind"] != "passage":
        return None
    p = library["passages"].get(cit.get("passageId"))
    if p is None:
        return "passage not found"
    if cit.get("factId") not in p.get("asserts", []):
        return "passage does not assert the cited fact"
    doc = library["documents"].get(p["document_id"], {})
    if doc.get("institution_id") not in (institution, ""):
        return f"passage belongs to {doc.get('institution_id')}"
    return None


def _judge_alt(alt, provider, before, after, comment, paths, changed, valid, new_text, library, institution):
    """Returns (met: True/False/None for cannot judge, why, evidence paths)."""
    kind = alt["kind"]
    if kind == "rating_change":
        rating_paths = [p for p in paths if p.rsplit("/", 1)[-1] in ("inherentRisk", "qrm") or p.startswith("/institutionalSupport/")]
        for p in rating_paths:
            b, a = resolve(before, p), resolve(after, p)
            if isinstance(b, int) and b != a:
                scale = "qrm" if p.endswith("qrm") or p.startswith("/institutionalSupport/") else "inherentRisk"
                if alt["level"] and RATING_LABELS[scale].get(a) != alt["level"]:
                    return False, f"{p} changed to {a}, not {alt['level']}", [p]
                return True, f"{p} changed from {b} to {a}", [p]
        return False, "No rating at the anchor changed", []
    if kind == "new_passage_citation":
        hits = [path for path, cit, _ in valid.values() if cit["kind"] == "passage" and (
            not alt["document_type"] or library["documents"][library["passages"][cit["passageId"]]["document_id"]]["type"]
            == alt["document_type"])]
        return (True, "New passage citation", sorted(hits)) if hits else (False, "No new valid passage citation of that kind", [])
    if kind == "new_peer_citation":
        hits = [path for path, cit, _ in valid.values() if cit["kind"] == "peer_statistic"
                and (not alt["topic"] or any(stem(w) in {stem(t) for t in alt["topic"]} for w in cit["indicator"].split("_")))]
        return (True, "New peer statistic citation", sorted(hits)) if hits else (False, "No new peer statistic citation", [])
    if kind == "new_prior_period_citation":
        period = alt["period"] or (before.get("x_prototype", {}).get("priorPeriod"))
        hits = [path for path, cit, _ in valid.values() if cit["kind"] == "frp_indicator"
                and (period is None or cit["submissionId"].split("-")[-2] == period)
                and (not alt["topic"] or any(stem(w) in {stem(t) for t in alt["topic"]} for w in cit["indicator"].split("_")))]
        return (True, "New prior-period citation", sorted(hits)) if hits else (False, "No new citation for the prior period", [])
    if kind == "narrative":
        met, covered = provider.judge_narrative(alt["topic"], new_text)
        return met, _coverage(covered, alt["topic"]), [p for p in changed if met]
    if kind == "new_finding":
        b = {r.get("id") for r in before.get("assessmentRecords", [])}
        new = [n for n, r in enumerate(after.get("assessmentRecords", [])) if r.get("id") not in b]
        return (True, "New finding", [f"/assessmentRecords/{n}" for n in new]) if new else (False, "No new finding", [])
    if kind == "finding_field":
        b = {r.get("id") for r in before.get("assessmentRecords", [])}
        hits = []
        for n, r in enumerate(after.get("assessmentRecords", [])):
            if r.get("id") in b:
                continue
            value = r
            for k in alt["field"].split("."):
                value = value.get(k) if isinstance(value, dict) else None
            if value:
                hits.append(f"/assessmentRecords/{n}/{alt['field'].replace('.', '/')}")
        return (True, f"New finding has {alt['field']}", hits) if hits else (False, f"No new finding has {alt['field']}", [])
    if kind == "question":
        notes = [d for d in library["documents"].values() if d.get("institution_id") == institution
                 and d.get("type") in ("meeting_notes", "call_notes", "correspondence")]
        if alt["events"] and not notes:
            return None, "The record has no meeting or call notes for this institution", []
        if not alt["events"]:
            return None, "An open question with nothing in the versions to check", []
        # The record can answer it, so it is judgeable: the resubmitted version must now give the answer.
        topic = topic_words(alt["text"])
        met, covered = provider.judge_narrative(topic, new_text)
        ids = sorted(d["document_id"] for d in notes)
        return met, f"The record holds {', '.join(ids)}. " + _coverage(covered, topic), [p for p in changed if met]
    if kind == "depends_on_question":
        topic = topic_words(comment["text"].split("?")[0])
        met, covered = provider.judge_narrative(topic, new_text)
        return met, _coverage(covered, topic), [p for p in changed if met]
    return None, f"Unknown ask kind {kind}", []


def _coverage(covered, topic):
    missing = [w for w in topic if w not in covered]
    if not covered:
        return "No new wording on " + ", ".join(topic) if topic else "No new wording"
    return f"New wording covers {len(covered)} of {len(topic)} key words" + (f"; missing {', '.join(missing)}" if missing else "")


def _item(comment, status, reason, judged, evidence, responses, warnings=()):
    response = responses.get(comment["comment_id"])
    claims_done = bool(response) and not re.search(r"\b(not|no|will|later|disagree)\b", response.lower())
    return {"comment_id": comment["comment_id"], "status": status, "reason": reason, "asks": judged,
            "evidence": list(evidence), "preparer_response": response,
            "response_not_supported": bool(claims_done and status in ("unresolved", "partly_resolved")),
            "warnings": list(warnings)}


def _record(inputs, run_at, owner, card, trace, items, outcome):
    record = {"agent": AGENT_ID, "agent_version": AGENT_VERSION, "card": card["version"], "autonomy": card["autonomy"],
              "run_at": run_at, "inputs": inputs, "outcome": outcome, "items": items, "trace": trace,
              "notifications": [{"to": owner, "outcome": outcome,
                                 "comments": [i["comment_id"] for i in items if i["status"] != "resolved"]}],
              "decides_nothing": "The reviewer decides each comment; this run only reports."}
    record["run_id"] = "RUN-CR-" + digest({k: record[k] for k in ("inputs", "run_at", "items", "outcome")})[:12]
    return record
