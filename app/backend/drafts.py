"""Edits to a RAM draft, and the recompute that follows each one.

A draft is a working copy of the returned RAM version. The preparer changes it one field at a
time; each edit is checked against a short list of editable paths, written to the document's own
auditTrail (the Sample RAM JSON 4.0 shape: field.changed with before and after), and followed by
a full recompute: net risk per entry from the methodology's heat map (unless the entry records a
reason for differing), then the outputs from tools/ram. Nothing here touches the record; the
service saves the result.
"""
import copy
import datetime as dt
import re
import uuid

import ram_engine

from .core import DomainError, require

SUPPORT = ("Earnings", "Capital", "Liquidity", "Governance")
RATING_PATHS = [(re.compile(r"/entries/([^/]+)/(inherentRisk|qrm)"), "entry"),
                (re.compile(r"/institutionalSupport/(%s)" % "|".join(SUPPORT)), "support")]
TEXT_PATHS = [re.compile(r"/entries/[^/]+/notebooks/(inherentRisk|qrm)/overallAssessment"),
              re.compile(r"/entries/[^/]+/notebooks/(inherentRisk|qrm)/cards/[^/]+/(text|title)"),
              re.compile(r"/ilsWriteUps/(%s)" % "|".join(SUPPORT)),
              re.compile(r"/assessmentRecords/[^/]+/(title|details)"),
              re.compile(r"/assessmentRecords/[^/]+/x_proposedAction/(text|targetDate)")]
NOTEBOOK = re.compile(r"/entries/([^/]+)/notebooks/(inherentRisk|qrm)")
CARD = re.compile(r"/entries/([^/]+)/notebooks/(inherentRisk|qrm)/cards/([^/]+)")
MAX_TEXT = 4000


def _parts(path):
    return [p for p in path.split("/") if p]


def _step(x, part):
    if isinstance(x, list):
        return next((e for e in x if isinstance(e, dict) and e.get("id") == part), None)
    return x.get(part) if isinstance(x, dict) else None


def _parent(doc, path):
    x = doc
    for part in _parts(path)[:-1]:
        x = _step(x, part)
        require(x is not None, 422, "UNKNOWN_PATH", f"{path} is not in this draft.")
    return x, _parts(path)[-1]


def _trail(doc, at, actor, entity, field, before, after, action="field.changed"):
    trail = doc.setdefault("auditTrail", [])
    trail.append({"id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{doc['assessment']['id']}/{len(trail) + 1}")),
                  "timestamp": at, "action": action, "entityId": entity, "field": field,
                  "before": before, "after": after, "x_by": actor})


def _citation_list(doc, path):
    """The list a citation at this path goes into: a card's, a write-up's, or a finding's."""
    m = CARD.fullmatch(path)
    if m:
        card, _ = _parent(doc, path + "/citations")
        return card.setdefault("citations", [])
    m = re.fullmatch(r"/ilsWriteUps/(%s)" % "|".join(SUPPORT), path)
    if m:
        return doc["x_prototype"].setdefault("ilsCitations", {}).setdefault(m.group(1), [])
    m = re.fullmatch(r"/assessmentRecords/([^/]+)", path)
    if m:
        rec = _step(doc["assessmentRecords"], m.group(1))
        require(rec is not None, 422, "UNKNOWN_PATH", f"{path} is not in this draft.")
        return rec.setdefault("x_citations", [])
    raise DomainError(422, "NOT_CITABLE", "Sources attach to a card, a support write-up or a finding.")


def _notebook(doc, path):
    m = NOTEBOOK.fullmatch(path)
    require(m, 422, "UNKNOWN_PATH", "Cards go in an entry's inherent-risk or QRM notebook.")
    entry = _step(doc["entries"], m.group(1))
    require(entry is not None, 422, "UNKNOWN_PATH", f"{path} is not in this draft.")
    return entry.setdefault("notebooks", {}).setdefault(m.group(2), {"overallAssessment": "", "cards": []})


def apply(doc, op, *, at, actor, scales, today):
    """Apply one edit to a copy of doc and return it. op['citation'] is filled in by the caller."""
    doc = copy.deepcopy(doc)
    kind, path = op.get("op"), op.get("path") or ""
    if kind == "set_rating":
        hit = next(((m, what) for rx, what in RATING_PATHS for m in [rx.fullmatch(path)] if m), None)
        require(hit, 422, "NOT_A_RATING", "Only entry ratings and support ratings can be set.")
        m, what = hit
        scale = "qrm" if what == "support" or m.group(2) == "qrm" else "inherentRisk"
        value = op.get("value")
        require(isinstance(value, int) and not isinstance(value, bool) and value in scales[scale], 422, "INVALID_RATING",
                "Pick a rating from the scale.")
        parent, key = _parent(doc, path)
        before = parent.get(key)
        if before != value:
            parent[key] = value
            _trail(doc, at, actor, m.group(1), key if what == "entry" else f"institutionalSupport.{key}", before, value)
    elif kind == "set_text":
        require(any(rx.fullmatch(path) for rx in TEXT_PATHS), 422, "NOT_EDITABLE", "That field can't be edited here.")
        value = op.get("value")
        require(isinstance(value, str) and len(value) <= MAX_TEXT, 422, "INVALID_TEXT",
                f"Send text of at most {MAX_TEXT:,} characters.")
        value = value.strip()
        if path.endswith("/targetDate"):
            try:
                ok = not value or dt.date.fromisoformat(value).isoformat() > today
            except ValueError:
                ok = False
            require(ok, 422, "INVALID_DATE", "Give a target date after today, as YYYY-MM-DD.")
            value = value or None
        if NOTEBOOK.match(path):
            _notebook(doc, NOTEBOOK.match(path).group(0))
        parent, key = _parent(doc, path)
        require(isinstance(parent, dict), 422, "UNKNOWN_PATH", f"{path} is not in this draft.")
        before = parent.get(key)
        if before != value:
            parent[key] = value
            _trail(doc, at, actor, path, key, before, value)
    elif kind == "add_card":
        nb = _notebook(doc, path)
        title, text = (op.get("title") or "").strip(), (op.get("text") or "").strip()
        require(title and text and len(title) <= 200 and len(text) <= MAX_TEXT, 422, "INVALID_CARD",
                "A card needs a title and some text.")
        n = sum(1 for p, x in _walk(doc) if isinstance(x, dict) and str(x.get("id", "")).startswith("CARD-")) + 1
        card_id = f"CARD-{doc['assessment']['id'].rsplit('-', 1)[-1].upper()}-{n}"
        nb["cards"].append({"id": card_id, "title": title, "text": text, "citations": []})
        _trail(doc, at, actor, f"{path}/cards/{card_id}", "card", None, title, "card.added")
    elif kind == "add_citation":
        cit = op.get("citation")
        require(isinstance(cit, dict), 422, "UNKNOWN_SOURCE", "Pick a source from the list.")
        target = _citation_list(doc, path)
        if all(c.get("id") != cit["id"] for c in target):
            target.append(copy.deepcopy(cit))
            _trail(doc, at, actor, path, "citations", None, cit["id"], "citation.added")
    elif kind == "remove_citation":
        target = _citation_list(doc, path)
        cid = op.get("citationId")
        require(any(c.get("id") == cid for c in target), 422, "UNKNOWN_SOURCE", "That source isn't cited there.")
        target[:] = [c for c in target if c.get("id") != cid]
        _trail(doc, at, actor, path, "citations", cid, None, "citation.removed")
    elif kind == "refresh_citation":
        old_id, cit = op.get("citationId"), op.get("citation")
        require(isinstance(cit, dict), 422, "NOTHING_NEWER", "There is no newer figure for that source.")
        hits = 0
        for p, x in list(_walk(doc)):
            if isinstance(x, list):
                for i, c in enumerate(x):
                    if isinstance(c, dict) and c.get("id") == old_id:
                        x[i] = copy.deepcopy(cit)
                        hits += 1
        require(hits, 422, "UNKNOWN_SOURCE", "That source isn't cited in this draft.")
        _trail(doc, at, actor, old_id, "citation", old_id, cit["id"], "citation.refreshed")
    else:
        require(False, 422, "UNKNOWN_EDIT", "Unknown edit.")
    return doc


def _walk(x, path=""):
    yield path, x
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _walk(v, f"{path}/{k}")
    elif isinstance(x, list):
        for n, v in enumerate(x):
            yield from _walk(v, f"{path}/{n}")


def recompute(doc, at, methodology):
    """Net risk from the heat map where no reason is recorded, then outputs, as the generator does."""
    engine = ram_engine.Engine(methodology[0])
    for e in doc["entries"]:
        calc = engine.cell_net(engine.codes["inherentRisk"].get(e.get("inherentRisk")), engine.codes["qrm"].get(e.get("qrm")))
        if calc and not (e.get("x_netRiskReason") or "").strip():
            e["netRisk"] = engine.scores["inherentRisk"][calc]
    outputs, act_net, issues = ram_engine.calculate_outputs(doc, methodology, at)
    for a in doc["activities"]:
        if a["id"] in act_net:
            a["activityNetRisk"] = act_net[a["id"]]
    doc["outputs"] = outputs
    doc["compositeTier"] = outputs["compositeTier"]
    return [i for i in issues if i["code"] != "ENTRY_NOT_RATED"]
