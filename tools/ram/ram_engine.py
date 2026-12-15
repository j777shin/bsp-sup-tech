"""RAM rating rules, and their application to RAM documents in the Sample RAM JSON 4.0 shape.

The ``Engine`` class is ported unchanged in logic from the main prototype
(``app/backend/ram_engine.py`` on ``main``, commit fa6b056). The methodology is
data: ``config/methodology/bsp-ram-interim-v0.1.json`` is a byte-for-byte copy
of the main prototype's interim, unvalidated reading of BSP's RAM workbook.

What is new here is the adapter for the document shape BSP shared
(``Sample RAM JSON.json``, schemaVersion 4.0.0). Ratings are stored there as
integers that equal the methodology scores (1 is the worst level on every
scale). ``calculate_outputs`` recomputes the document's ``outputs`` block from
the examiner's recorded ratings; it never writes a rating.

Standard library only.
"""
import hashlib
import json
import math
import os
from fractions import Fraction

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
METHODOLOGY = os.path.join(ROOT, "config", "methodology", "bsp-ram-interim-v0.1.json")
ADAPTER_VERSION = "ram-doc-adapter-0.1.0"

# Risk-area ids used in the Sample RAM JSON, mapped to the methodology's column codes.
# liquidity and irrbb are rows of the mandatory ALM activity and have no column of their own.
AREA_TO_METHOD = {"credit": "credit", "market": "market", "operational": "operational",
                  "market-conduct": "conduct", "bank-wide": "money_laundering",
                  "liquidity": None, "irrbb": None}
SUPPORT_COMPONENTS = ["Earnings", "Capital", "Liquidity", "Governance"]


def _levels(document, scale):
    definition = document["scales"][scale]
    if "sameAs" in definition:
        definition = document["scales"][definition["sameAs"]]
    return definition["levels"]


def load_methodology(path=METHODOLOGY):
    with open(path, "rb") as f:
        raw = f.read()
    return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()


class Engine:
    """Ported from the main prototype. Ratings are methodology codes (strings)."""

    def __init__(self, document):
        self.document = document
        self.scores = {scale: {level["code"]: level["score"] for level in _levels(document, scale)}
                       for scale in ("inherentRisk", "qrm", "composite")}
        self.codes = {scale: {score: code for code, score in values.items()} for scale, values in self.scores.items()}
        self.labels = {scale: {level["code"]: level["label"] for level in _levels(document, scale)}
                       for scale in ("inherentRisk", "qrm", "composite")}
        aggregation = document["aggregation"]
        self.method = aggregation["method"]
        self.tie_worse = aggregation["rounding"] == "nearest_tie_worse"

    def _value(self, score):
        return Fraction(score) if self.method == "linear" else math.exp(5 - score)

    def nearest(self, scale, weighted):
        """Weighted average of (code, weight) pairs, rounded to a rating code."""
        items = [(code, Fraction(weight)) for code, weight in weighted if code in self.scores[scale] and weight]
        total = sum(weight for _, weight in items)
        if not items or total <= 0:
            return None
        average = sum(weight * self._value(self.scores[scale][code]) for code, weight in items) / total
        candidates = sorted(self.codes[scale])
        best = None
        for score in (candidates if self.tie_worse else reversed(candidates)):
            distance = abs(self._value(score) - average)
            if best is None or distance < best[0]:
                best = (distance, score)
        return self.codes[scale][best[1]]

    def cell_net(self, inherent, qrm):
        if inherent not in self.scores["inherentRisk"] or qrm not in self.scores["qrm"]:
            return None
        return self.document["netRiskHeatMap"]["matrix"][inherent][qrm]

    def adjusted_qrm(self, qrm, compliance, internal_audit):
        tree = self.document.get("controlFunctionDecisionTree", {}).get("matrix")
        if not tree or qrm is None or compliance not in self.scores["qrm"] or internal_audit not in self.scores["qrm"]:
            return qrm, False
        return tree[qrm][compliance][internal_audit], True

    def composite(self, overall_net, support, tier=None):
        if overall_net is None or support is None:
            return {"rating": None, "options": [], "tier": None, "notApplicable": False}
        config = self.document["compositeMatrix"]
        outcomes = config["matrix"][overall_net][support]
        tier = tier or config.get("defaultTier", "upper")
        if not outcomes:
            return {"rating": None, "options": [], "tier": None, "notApplicable": True}
        index = 1 if tier == "lower" and len(outcomes) == 2 else 0
        return {"rating": outcomes[index], "options": list(outcomes), "tier": tier if len(outcomes) == 2 else None,
                "notApplicable": False}


# -- Sample RAM JSON 4.0 adapter ------------------------------------------------------------
def _code(engine, scale, score):
    return engine.codes[scale].get(score) if isinstance(score, int) and not isinstance(score, bool) else None


def _score(engine, scale, code):
    return engine.scores[scale].get(code) if code else None


def calculate_outputs(doc, methodology=None, calculated_at=None):
    """Recompute a RAM document's outputs from its recorded ratings.

    Returns (outputs, activity_net_risk, issues). Activity net risk is keyed by activity id.
    """
    method_doc, method_hash = methodology or load_methodology()
    engine = Engine(method_doc)
    acts = {a["id"]: a for a in doc["activities"]}
    issues = []
    entries = []
    for e in doc["entries"]:
        if not e.get("applicable", True):
            continue
        if e.get("inherentRisk") is None and e.get("qrm") is None:
            issues.append({"code": "ENTRY_NOT_RATED", "entryId": e["id"]})  # left out, as the RAM Hub sample does
            continue
        entries.append(e)

    # cell net risk, and recorded-vs-calculated differences
    cell = {}
    for e in entries:
        ir, q = _code(engine, "inherentRisk", e.get("inherentRisk")), _code(engine, "qrm", e.get("qrm"))
        calc = engine.cell_net(ir, q)
        cell[e["id"]] = calc
        recorded = _code(engine, "inherentRisk", e.get("netRisk"))
        if calc and recorded and calc != recorded and not (e.get("x_netRiskReason") or "").strip():
            issues.append({"code": "NET_RISK_DIFFERS_WITHOUT_REASON", "entryId": e["id"]})

    # activity level: averaged inherent risk and QRM, QRM adjusted by the control functions
    activity_net, weight = {}, {}
    for aid, a in acts.items():
        members = [e for e in entries if e["activityId"] == aid]
        if not members:
            continue
        rated = [e for e in members if _code(engine, "inherentRisk", e.get("inherentRisk")) and _code(engine, "qrm", e.get("qrm"))]
        if len(rated) != len(members):
            issues.append({"code": "ENTRY_UNRATED", "activityId": aid})
            continue
        ir = engine.nearest("inherentRisk", [(_code(engine, "inherentRisk", e["inherentRisk"]), 1) for e in members])
        q = engine.nearest("qrm", [(_code(engine, "qrm", e["qrm"]), 1) for e in members])
        f = a.get("functions") or {}
        adj, _ = engine.adjusted_qrm(q, _code(engine, "qrm", f.get("compliance")), _code(engine, "qrm", f.get("internalAudit")))
        activity_net[aid] = _score(engine, "inherentRisk", engine.cell_net(ir, adj))
        imp = a.get("importance")
        weight[aid] = imp if isinstance(imp, int) and imp > 0 else 0
        if not weight[aid]:
            issues.append({"code": "IMPORTANCE_MISSING", "activityId": aid})

    # parent aggregates: per group, per risk area, importance-weighted over its children's entries
    parents = {}
    for e in entries:
        a = acts[e["activityId"]]
        parent = a.get("parentId") or a["id"]
        parents.setdefault(parent, {}).setdefault(e["riskAreaId"], []).append(e)
    parent_aggregates = {}
    for parent, areas in parents.items():
        parent_aggregates[parent] = {}
        for area, members in areas.items():
            w = [(m, weight.get(m["activityId"], 0)) for m in members]
            parent_aggregates[parent][area] = {
                "inherentRisk": _score(engine, "inherentRisk", engine.nearest("inherentRisk", [(_code(engine, "inherentRisk", m["inherentRisk"]), x) for m, x in w])),
                "qrm": _score(engine, "qrm", engine.nearest("qrm", [(_code(engine, "qrm", m["qrm"]), x) for m, x in w])),
                "netRisk": _score(engine, "inherentRisk", engine.nearest("inherentRisk", [(cell[m["id"]], x) for m, x in w])),
                "calculated": True}

    overall = engine.nearest("inherentRisk", [(_code(engine, "inherentRisk", activity_net[a]), weight[a]) for a in activity_net])
    support_codes = [_code(engine, "qrm", doc["institutionalSupport"].get(c)) for c in SUPPORT_COMPONENTS]
    calc_support = engine.nearest("qrm", [(c, 1) for c in support_codes]) if all(support_codes) else None
    override = doc.get("overallIlsOverride")
    support = calc_support
    if override:
        if not (override.get("reason") or "").strip():
            issues.append({"code": "OVERRIDE_WITHOUT_REASON"})
        support = _code(engine, "qrm", override["rating"])
    tier = (doc.get("x_prototype") or {}).get("compositeTierCode")
    comp = engine.composite(overall, support, tier)
    outputs = {
        "calculatedAt": calculated_at,
        "engineVersion": ADAPTER_VERSION,
        "overallNetRisk": _score(engine, "inherentRisk", overall),
        "calculatedOverallSupport": _score(engine, "qrm", calc_support),
        "overallSupport": _score(engine, "qrm", support),
        "overallSupportOverridden": bool(override),
        "compositeRating": engine.labels["composite"].get(comp["rating"]),
        "compositeRatingNumber": _score(engine, "composite", comp["rating"]),
        "compositeTier": comp["tier"],
        "parentAggregates": parent_aggregates,
        "scoringStatus": "hierarchical-provisional",
        "methodology": {"id": method_doc["id"], "version": method_doc["version"], "status": method_doc["status"],
                        "sha256": method_hash},
    }
    return outputs, activity_net, issues
