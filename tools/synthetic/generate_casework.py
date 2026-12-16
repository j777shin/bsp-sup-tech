"""Generate the synthetic casework layer on top of the synthetic FRP returns.

Writes data/synthetic/casework/: documents with passage ids and the facts each passage
asserts, a prior-period approved RAM for every bank and current drafts for the scenario
banks (Sample RAM JSON 4.0 shape, outputs recomputed by tools/ram), the supervisory
record (concerns, requests, replies, review comments, directives, obligations, proofs,
extension requests) with an append-only event log, simulated institution responses, and
gold labels for S1-S5. Every check runs before anything is written; one failure writes
nothing.

Everything here is synthetic. Numbers quoted in documents and RAMs are recomputed from
the FRP fixtures, so every citation can be checked. Standard library only.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import random
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "tools", "frp_core"), os.path.join(ROOT, "tools", "ram"), HERE]

import generate_frp as frp  # noqa: E402
import ram_engine  # noqa: E402
from frp_core import evaluate_indicator, load_indicators, load_slice, percentile, quarter_shift  # noqa: E402

GENERATOR_VERSION = "casework-synthetic-0.1.0"
SEED = frp.SEED
TZ = frp.TZ
DEMO_CLOCK = "2026-12-16T09:00:00" + TZ
PRIOR, CURRENT = "2025Q4", frp.OUT_END
MINUTES_PERIODS = frp.periods("2025Q3", CURRENT)
FEATURED, PAIR, CONTROL, FOLLOWUP, LEXICAL_DECOY = "INS-0007", ("INS-0002", "INS-0003"), "INS-0010", "INS-0005", "INS-0006"
NS = uuid.UUID("6f1d6c1e-9b1a-4f0e-8a0c-5b2d0c7e2a11")  # namespace for deterministic UUIDs
FMT_DIGITS = {"roa": 2, "nim": 2, "npl_coverage": 0, "cost_to_income": 0, "loans_to_deposits": 0,
              "liquid_assets_to_deposits": 0}
RISKY_SECTORS = {"sme", "micro", "agri", "personal"}
SCALE = {"ir": {1: "High", 2: "Above average", 3: "Moderate", 4: "Low"},
         "qrm": {1: "Weak", 2: "Inadequate", 3: "Acceptable", 4: "Strong"}}


class CheckError(Exception):
    pass


# -- small helpers --------------------------------------------------------------------------
def uid(*parts):
    return str(uuid.uuid5(NS, ":".join(parts)))


def ts(day, hhmm):
    return f"{day.isoformat()}T{hhmm}:00{TZ}"


def day_of(stamp):
    return dt.date.fromisoformat(stamp[:10])


def wd(day, n):
    return frp.add_working_days(day, n)


def pct(ind, x):
    return f"{x * 100:.{FMT_DIGITS.get(ind, 1)}f}%"


def php(x):
    return f"PHP {x / 1e9:.2f} billion" if abs(x) >= 1e9 else f"PHP {x / 1e6:.1f} million"


def quarter_label(p):
    return f"end-{['March', 'June', 'September', 'December'][int(p[5]) - 1]} {p[:4]}"


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# -- FRP view ------------------------------------------------------------------------------
class Frp:
    """Read access to the FRP fixtures: values per submission, indicators, peer statistics."""

    def __init__(self, frp_dir, core, defs, layout):
        self.core, self.defs, self.layout = core, {d["id"]: d for d in defs}, layout
        self.insts = {r["institution_id"]: r for r in read_csv(os.path.join(frp_dir, "institutions.csv"))}
        self.subs = read_csv(os.path.join(frp_dir, "submissions.csv"))
        for s in self.subs:
            s["version"] = int(s["version"])
        self.by_id = {s["submission_id"]: s for s in self.subs}
        self.values = {}
        for r in read_csv(os.path.join(frp_dir, "return_values.csv")):
            self.values.setdefault(r["submission_id"], {})[r["line_id"]] = int(r["value"])
        self.locked = frp.view(self.subs, "locked")
        self.stale_lines = set(json.load(open(os.path.join(frp_dir, "gold_labels.json"), encoding="utf-8"))
                               ["scenarios"][1]["stale_lines"])

    def sid(self, iid, period, which="locked"):
        return (self.locked if which == "locked" else frp.view(self.subs, "latest"))[(iid, period)]["submission_id"]

    def series(self, sid):
        s = self.by_id[sid]
        out = {p: self.values[sub["submission_id"]] for (i, p), sub in self.locked.items() if i == s["institution_id"]}
        out[s["period"]] = self.values[sid]
        return out

    def ind(self, ind_id, sid):
        v, why = evaluate_indicator(self.defs[ind_id], self.series(sid), self.by_id[sid]["period"])
        if v is None:
            raise CheckError(f"{ind_id} not computable for {sid}: {why}")
        return round(v, 6)

    def lines_of(self, ind_id):
        d, out = self.defs[ind_id], set()
        for key in ("num", "den", "value", "total"):
            out |= {i for _, i in d.get(key) or []}
        for part in d.get("parts") or []:
            out |= {i for _, i in part}
        return sorted(out)

    def peer_median(self, group, period, ind_id):
        vals = [self.ind(ind_id, sub["submission_id"]) for (i, p), sub in self.locked.items()
                if p == period and self.insts[i]["peer_group"] == group]
        return round(percentile(vals, 0.5), 6)

    def line(self, sid, line_id):
        return self.values[sid][line_id]


# -- facts and documents --------------------------------------------------------------------
class Library:
    def __init__(self, fx):
        self.fx, self.facts, self.docs, self.passages = fx, {}, [], []

    def metric(self, ind_id, sid):
        s = self.fx.by_id[sid]
        fid = f"FACT-{s['institution_id']}-{s['period']}-{ind_id}-v{s['version']}"
        self.facts.setdefault(fid, {"fact_id": fid, "kind": "metric", "institution_id": s["institution_id"],
                                    "period": s["period"], "indicator": ind_id, "submission_id": sid,
                                    "value": self.fx.ind(ind_id, sid)})
        return fid

    def line_value(self, name, sid, line_ids):
        s = self.fx.by_id[sid]
        fid = f"FACT-{s['institution_id']}-{s['period']}-{name}-v{s['version']}"
        self.facts.setdefault(fid, {"fact_id": fid, "kind": "line_value", "institution_id": s["institution_id"],
                                    "period": s["period"], "submission_id": sid, "line_ids": list(line_ids),
                                    "value": sum(self.fx.line(sid, i) for i in line_ids)})
        return fid

    def line_change(self, name, line_id, sid_from, sid_to):
        s = self.fx.by_id[sid_to]
        fid = f"FACT-{s['institution_id']}-{s['period']}-{name}"
        self.facts.setdefault(fid, {"fact_id": fid, "kind": "line_change", "institution_id": s["institution_id"],
                                    "period": s["period"], "line_id": line_id, "from_submission": sid_from,
                                    "to_submission": sid_to,
                                    "value": self.fx.line(sid_to, line_id) - self.fx.line(sid_from, line_id)})
        return fid

    def statement(self, iid, code, detail, **extra):
        fid = f"FACT-{iid}-{code}"
        self.facts.setdefault(fid, {"fact_id": fid, "kind": extra.pop("kind", "statement"), "institution_id": iid,
                                    "code": code, "detail": detail, **extra})
        return fid

    def doc(self, doc_id, iid, doc_type, date, title, author, passages, **meta):
        self.docs.append({"document_id": doc_id, "institution_id": iid, "type": doc_type, "date": date.isoformat(),
                          "title": title, "author": author, "source": meta.get("source", "SReP (SIM)"),
                          "received_via": meta.get("received_via", ""), "passages": len(passages), "synthetic": "yes"})
        for n, (topic, text, facts) in enumerate(passages, 1):
            self.passages.append({"passage_id": f"PSG-{doc_id[4:]}-{n:02d}", "document_id": doc_id, "seq": n,
                                  "topic": topic, "text": text, "asserts": list(facts), "synthetic": True})
        return [f"PSG-{doc_id[4:]}-{n:02d}" for n in range(1, len(passages) + 1)]


GOVERNANCE_NOTES = [
    ("audit_plan", "The Board approved the internal audit plan for the coming year, as endorsed by the Audit Committee."),
    ("compliance_report", "The Board noted the Chief Compliance Officer's quarterly report. No regulatory breach was reported."),
    ("related_party", "The Board reviewed related-party transactions for the quarter; all were within the approved limits."),
    ("it_security", "Management presented the information security update. Two phishing attempts were contained."),
    ("aml_training", "The Board noted completion of annual AML training by 96% of staff."),
]


def board_minutes(lib, fx, iid, period, rng, extra=()):
    sid = fx.sid(iid, period)
    prev = fx.sid(iid, quarter_shift(period, -1))
    meet = wd(day_of(fx.by_id[sid]["submitted_at"]), rng.randrange(3, 9))
    q = quarter_label(period)
    f = {k: lib.metric(k, sid) for k in ("npl_ratio", "restructured_share", "npl_coverage", "roa", "nim",
                                          "cost_to_income", "liquid_assets_to_deposits", "loans_to_deposits")}
    f_prev = lib.metric("npl_ratio", prev)
    v = {k: lib.facts[x]["value"] for k, x in f.items()}
    gov_code, gov_text = GOVERNANCE_NOTES[(int(iid[-2:]) + int(period[5])) % len(GOVERNANCE_NOTES)]
    passages = [
        ("credit", f"The Board noted the credit report as at {q}. The gross NPL ratio was {pct('npl_ratio', v['npl_ratio'])} "
                   f"({pct('npl_ratio', lib.facts[f_prev]['value'])} in the previous quarter). Restructured loans were "
                   f"{pct('restructured_share', v['restructured_share'])} of gross loans, and NPL coverage stood at "
                   f"{pct('npl_coverage', v['npl_coverage'])}.",
         [f["npl_ratio"], f_prev, f["restructured_share"], f["npl_coverage"]]),
        ("earnings", f"Year-to-date return on assets was {pct('roa', v['roa'])} and the net interest margin "
                     f"{pct('nim', v['nim'])}. Cost-to-income was {pct('cost_to_income', v['cost_to_income'])}.",
         [f["roa"], f["nim"], f["cost_to_income"]]),
        ("liquidity", f"Liquid assets were {pct('liquid_assets_to_deposits', v['liquid_assets_to_deposits'])} of deposits "
                      f"and loans {pct('loans_to_deposits', v['loans_to_deposits'])} of deposits. The ALCO reported no "
                      "breach of internal liquidity limits.",
         [f["liquid_assets_to_deposits"], f["loans_to_deposits"],
          lib.statement(iid, f"{period}-no-liquidity-limit-breach", "ALCO reported no breach of internal liquidity limits")]),
        ("governance", gov_text, [lib.statement(iid, f"{period}-{gov_code}", gov_text)]),
    ] + [e(meet) for e in extra]
    name = fx.insts[iid]["name"]
    ids = lib.doc(f"DOC-{iid}-BM-{period}", iid, "board_minutes", meet,
                  f"{name}: minutes of the regular Board meeting, {meet.strftime('%d %B %Y').lstrip('0')} (extract)",
                  f"Corporate Secretary, {name}", passages)
    return meet, ids


def build_documents(lib, fx, rng):
    """Board minutes for every bank and quarter 2025Q3-2026Q3, plus scenario documents. Returns named passage ids."""
    named = {}
    lay = fx.layout
    for iid in sorted(fx.insts):
        for period in MINUTES_PERIODS:
            extra = []
            if iid == FEATURED and period == "2025Q3":
                def programme(meet):
                    fid = lib.statement(FEATURED, "restructuring-programme-approved",
                                        "Board approved a borrower relief and restructuring programme for SME and salary-loan "
                                        "borrowers, effective 1 December 2025, with restructurings up to PHP 25 million per "
                                        "borrower delegated to the Credit Committee",
                                        kind="event", date=meet.isoformat(), effective="2025-12-01", segments=["sme", "personal"])
                    named["programme_date"] = meet
                    return ("credit", "The Board approved the Borrower Relief and Restructuring Programme for SME and salary-loan "
                                      "borrowers, effective 1 December 2025. Restructurings of up to PHP 25 million per borrower "
                                      "are delegated to the Credit Committee. Management will report programme volumes to the "
                                      "Board quarterly.", [fid, lib.statement(FEATURED, "programme-quarterly-reporting",
                                                                             "Management to report programme volumes quarterly")])
                extra.append(programme)
            if iid == FEATURED and period == "2026Q1":
                extra.append(lambda meet: ("funding", "The Board approved a three-month time-deposit promotion for branches in "
                                                      "the southern region to support deposit growth.",
                                           [lib.statement(FEATURED, "time-deposit-promotion", "Time-deposit promotion approved")]))
            if iid == FEATURED and period == "2026Q2":
                extra.append(lambda meet: ("credit", "A director asked whether restructured accounts are monitored for re-default. "
                                                     "Management undertook to present a monitoring report at the next meeting.",
                                           [lib.statement(FEATURED, "monitoring-report-requested",
                                                          "Board asked for a re-default monitoring report on restructured accounts")]))
            if iid == FEATURED and period == "2026Q3":
                extra.append(lambda meet: ("credit", "The re-default monitoring report on restructured accounts was not presented. "
                                                     "Management asked to defer it to the January 2027 meeting, and the Board agreed.",
                                           [lib.statement(FEATURED, "monitoring-report-deferred",
                                                          "Re-default monitoring report deferred to January 2027")]))
            if iid == LEXICAL_DECOY and period == "2026Q2":
                extra.append(lambda meet: ("governance", "The Board approved the restructuring of the branch network, merging six "
                                                         "branches into three service hubs by mid-2027.",
                                           [lib.statement(LEXICAL_DECOY, "branch-network-restructuring",
                                                          "Branch network restructuring approved (organisational, not loans)")]))
            meet, ids = board_minutes(lib, fx, iid, period, random.Random(f"{SEED}:minutes:{iid}:{period}"), extra)
            named[f"BM-{iid}-{period}"] = ids
            if extra:
                named[f"BM-{iid}-{period}-extra"] = ids[4:]

    # credit committee, INS-0007, Q3 2026
    q2, q3 = fx.sid(FEATURED, "2026Q2"), fx.sid(FEATURED, CURRENT)
    total_line = "S11B.140151000000000000"
    f_change = lib.line_change("restructured-change-q3", total_line, q2, q3)
    cc_day = dt.date(2026, 10, 20)
    named["CC"] = lib.doc(f"DOC-{FEATURED}-CC-{CURRENT}", FEATURED, "credit_committee_minutes", cc_day,
                          "Thrift Bank G: Credit Committee minutes, 20 October 2026 (extract)", "Credit Committee secretary, Thrift Bank G", [
        ("credit", f"The Committee noted that restructured loans under the programme grew by {php(lib.facts[f_change]['value'])} "
                   "during the third quarter.", [f_change]),
        ("credit", "Nine of the applications approved in the quarter were second restructurings of accounts first restructured "
                   "under the programme.", [lib.statement(FEATURED, "second-restructurings",
                                                         "Nine second restructurings approved in Q3 2026")]),
    ])

    # news (BSFI-PULSE, simulated)
    news = [
        ("NEWS-001", "", dt.date(2026, 10, 5), "Thrift lenders field more requests to restructure small-business loans", -0.3,
         "Several thrift banks reported more requests from small businesses to restructure loans after a slow third quarter."),
        ("NEWS-002", FEATURED, dt.date(2026, 10, 19), "Thrift Bank G widens borrower relief programme", -0.2,
         "Thrift Bank G said it would extend its borrower relief programme to more salary-loan borrowers until mid-2027."),
        ("NEWS-003", PAIR[1], dt.date(2026, 9, 8), "Universal Bank C opens twelve branches", 0.3,
         "Universal Bank C opened twelve branches in the third quarter as part of its provincial expansion."),
        ("NEWS-004", "INS-0015", dt.date(2026, 11, 3), "Rural Bank O names new president", 0.0,
         "Rural Bank O appointed a new president following the retirement of its long-serving chief executive."),
        ("NEWS-005", "", dt.date(2026, 11, 24), "Dry spell weighs on farm borrowers", -0.4,
         "Rural lenders in several provinces reported slower collections on farm loans after a prolonged dry spell."),
    ]
    for nid, iid, day, title, sent, text in news:
        fid = lib.statement(iid or "SECTOR", f"news-{nid.lower()}", title, kind="news", sentiment=sent)
        named[nid] = lib.doc(f"DOC-{nid}", iid, "news", day, title, "Synthetic news wire", [("news", text, [fid])],
                             source="BSFI-PULSE (SIM)")
    return named


# -- RAMs -----------------------------------------------------------------------------------
def band(x, cuts):
    """cuts: thresholds, worst last. Returns a score 4 (best) .. 1 (worst)."""
    score = 4
    for c in cuts:
        if x >= c:
            score -= 1
    return score


def quality_of(iid):
    fixed = {CONTROL: 0.62, PAIR[0]: 0.66, PAIR[1]: 0.66, FEATURED: 0.58, FOLLOWUP: 0.42}
    return fixed.get(iid, random.Random(f"{SEED}:quality:{iid}").uniform(0.35, 0.85))


def qrm_score(q, rng):
    v = q + rng.gauss(0, 0.06)
    return 4 if v > 0.78 else 3 if v > 0.5 else 2 if v > 0.3 else 1


def cite_frp(fx, ind_id, sid):
    s = fx.by_id[sid]
    return {"id": f"CIT-{s['institution_id']}-{s['period']}-v{s['version']}-{ind_id}", "kind": "frp_indicator",
            "submissionId": sid, "indicator": ind_id, "value": fx.ind(ind_id, sid), "lines": fx.lines_of(ind_id)}


def cite_peer(fx, group, period, ind_id):
    return {"id": f"CIT-PEER-{group}-{period}-{ind_id}-median", "kind": "peer_statistic", "peerGroup": group,
            "period": period, "indicator": ind_id, "statistic": "median", "value": fx.peer_median(group, period, ind_id),
            "view": "locked"}


def cite_passage(lib, passage_id, fact_id):
    return {"id": f"CIT-{passage_id}", "kind": "passage", "passageId": passage_id, "factId": fact_id}


class RamBuilder:
    def __init__(self, fx, templates, methodology):
        self.fx, self.t, self.methodology = fx, templates, methodology

    def activities(self, iid, sid):
        group = self.fx.insts[iid]["peer_group"]
        lay, vals = self.fx.layout, self.fx.values[sid]
        total = vals["S11A.140150000000000000"]
        out = []
        for gid, g in self.t["groups"].items():
            out.append({"id": gid, "name": g["name"], "typeId": g["typeId"], "parentId": None, "nodeKind": "group",
                        "importance": g.get("importance", 4 if gid == "bank-wide-risks" else 3),
                        "importanceMode": g.get("importanceMode", "calculated"), "riskAreaIds": [],
                        "functionsApplicable": False, "functions": {"compliance": None, "internalAudit": None},
                        "functionWriteUps": {"compliance": "", "internalAudit": ""}, "locked": gid == "alm",
                        "createdAt": None, "order": len(out)})
        for a in self.t["peer_groups"][group]:
            share = sum(vals[lay.sector_line[s]] for s in a["sectors"]) / total if a["sectors"] else None
            imp = a.get("importance") or next(i for cut, i in self.t["importance_bands"] if share >= cut)
            out.append({"id": uid(iid, a["key"]), "name": a["name"], "typeId": self.t["groups"][a["parent"]]["typeId"],
                        "parentId": a["parent"], "nodeKind": "subprocess", "importance": imp, "importanceMode": "required",
                        "riskAreaIds": list(a["riskAreaIds"]), "functionsApplicable": True, "x_key": a["key"],
                        "x_sectors": a["sectors"], "x_loanShare": None if share is None else round(share, 4)})
        for a in self.t["fixed"]:
            out.append({"id": a["id"], "name": a["name"], "typeId": self.t["groups"][a["parent"]]["typeId"],
                        "parentId": a["parent"], "nodeKind": a["nodeKind"], "importance": a["importance"],
                        "importanceMode": "fixed", "riskAreaIds": list(a["riskAreaIds"]), "functionsApplicable": True,
                        "x_key": a["key"]})
        return [a for a in out if a["nodeKind"] != "group" or any(b.get("parentId") == a["id"] for b in out)]

    def build(self, iid, period, rng, status, assessment_date, version_id):
        fx, group = self.fx, self.fx.insts[iid]["peer_group"]
        sid = fx.sid(iid, period)
        q = quality_of(iid)
        acts = self.activities(iid, sid)
        ind = {k: fx.ind(k, sid) for k in ("npl_ratio", "restructured_share", "liquid_assets_to_deposits",
                                           "loans_to_deposits", "roa", "equity_to_assets", "npl_coverage")}
        med = {k: fx.peer_median(group, period, k) for k in ind}
        stress = (ind["npl_ratio"] + ind["restructured_share"]) / (med["npl_ratio"] + med["restructured_share"])
        entries = []
        for a in acts:
            if a["nodeKind"] == "group":
                continue
            key = a["x_key"]
            f = {"compliance": qrm_score(q, rng), "internalAudit": qrm_score(q, rng)}
            a["functions"] = f
            a["functionWriteUps"] = {"compliance": "", "internalAudit": ""}
            a["createdAt"] = ts(day_of(assessment_date), "09:00")
            for area in a["riskAreaIds"]:
                if area == "credit":
                    risky = 1.15 if set(a["x_sectors"]) & RISKY_SECTORS else 1.0
                    ir = band(stress * risky, (0.8, 1.25, 1.7))
                elif area == "market":
                    ir = 2
                elif area == "operational":
                    ir = 2 if key == "micro" else 3
                elif area == "market-conduct":
                    ir = 2 if key in ("salary", "consumer", "micro") else 3
                elif area == "liquidity":
                    ir = 2 if ind["liquid_assets_to_deposits"] < 0.85 * med["liquid_assets_to_deposits"] or ind["loans_to_deposits"] > 0.9 else 3
                elif area == "irrbb":
                    ir = 2 if group == "UKB" else 3
                else:  # bank-wide (MLTFPF)
                    ir = 2 if group == "UKB" else 3
                entries.append({"id": f"{a['id']}--{area}", "activityId": a["id"], "riskAreaId": area, "applicable": True,
                                "inherentRisk": ir, "qrm": qrm_score(q, rng), "netRisk": None, "writeUp": "",
                                "notebooks": {"inherentRisk": {"overallAssessment": "", "cards": []},
                                              "qrm": {"overallAssessment": "", "cards": []}}})
        # standard credit narrative with checkable citations
        for e in entries:
            if e["riskAreaId"] != "credit":
                continue
            cards = [{"id": f"CARD-{e['id'][:8]}-{period}-ind", "title": "Asset quality",
                      "text": (f"Gross NPL ratio {pct('npl_ratio', ind['npl_ratio'])} against a peer median of "
                               f"{pct('npl_ratio', med['npl_ratio'])}; restructured loans "
                               f"{pct('restructured_share', ind['restructured_share'])} of gross loans."),
                      "citations": [cite_frp(fx, "npl_ratio", sid), cite_peer(fx, group, period, "npl_ratio"),
                                    cite_frp(fx, "restructured_share", sid)]}]
            e["notebooks"]["inherentRisk"] = {"overallAssessment": f"Inherent credit risk is {SCALE['ir'][e['inherentRisk']].lower()}.",
                                              "cards": cards}
        support = {
            "Earnings": 1 if ind["roa"] < 0 else band(med["roa"] / ind["roa"] if ind["roa"] else 9, (0.77, 1.43, 9)),
            "Capital": band(-ind["equity_to_assets"], (-0.15, -0.12, -0.10)),
            "Liquidity": band(med["liquid_assets_to_deposits"] / ind["liquid_assets_to_deposits"], (0.83, 1.25, 1.6)),
            "Governance": qrm_score(q, rng),
        }
        name = fx.insts[iid]["name"]
        return {
            "schemaVersion": "4.0.0",
            "modelVersion": "RAM-RAR-v4.0-web-0.9.0",
            "assessment": {"id": version_id, "institutionName": name, "assessmentDate": assessment_date[:10], "status": status},
            "activities": acts,
            "entries": entries,
            "institutionalSupport": support,
            "auditTrail": [],
            "outputs": {},
            "engineVersion": ram_engine.ADAPTER_VERSION,
            "assessmentRecords": [],
            "ilsWriteUps": {"Earnings": f"ROA {pct('roa', ind['roa'])} against a peer median of {pct('roa', med['roa'])}.",
                            "Capital": "", "Liquidity": "", "Governance": ""},
            "overallIlsOverride": None,
            "compositeTier": None,
            "x_prototype": {"synthetic": True, "institutionId": iid, "period": period, "peerGroup": group,
                            "basisSubmissions": [sid], "compositeTierCode": "upper",
                            "note": "Synthetic RAM. Ratings stand in for an examiner's judgment, generated from FRP indicators "
                                    "and a latent management-quality score; outputs are recomputed by tools/ram."},
        }

    def finalise(self, doc, calculated_at):
        """Set recorded net risk to the calculated cell where none is recorded, then compute outputs."""
        engine = ram_engine.Engine(self.methodology[0])
        for e in doc["entries"]:
            calc = engine.cell_net(engine.codes["inherentRisk"].get(e["inherentRisk"]), engine.codes["qrm"].get(e["qrm"]))
            if e.get("netRisk") is None or not e.get("x_netRiskReason"):
                e["netRisk"] = engine.scores["inherentRisk"][calc]
        outputs, act_net, issues = ram_engine.calculate_outputs(doc, self.methodology, calculated_at)
        for a in doc["activities"]:
            if a["id"] in act_net:
                a["activityNetRisk"] = act_net[a["id"]]
        doc["outputs"] = outputs
        doc["compositeTier"] = outputs["compositeTier"]
        bad = [i for i in issues if i["code"] not in ("ENTRY_NOT_RATED",)]
        if bad:
            raise CheckError(f"{doc['assessment']['id']}: {bad}")
        return doc


def entry(doc, activity_key, area):
    aid = next(a["id"] for a in doc["activities"] if a.get("x_key") == activity_key)
    return next(e for e in doc["entries"] if e["id"] == f"{aid}--{area}")


def featured_drafts(rb, fx, lib, named, times):
    """INS-0007 2026Q3: RAM v1 (A3 draft, rated by Lara), Teresa's 9 comments, and v2."""
    group = fx.insts[FEATURED]["peer_group"]
    sid1, sid_prior = fx.sid(FEATURED, CURRENT), fx.sid(FEATURED, PRIOR)
    v1 = rb.build(FEATURED, CURRENT, random.Random(f"{SEED}:ram:{FEATURED}:{CURRENT}"), "submitted",
                  times["v1_submitted"], f"RAM-{FEATURED}-{CURRENT}-v1")
    v1["x_prototype"]["preparedBy"] = "U-LARA"
    v1["x_prototype"]["draftedBy"] = "U-AGENT-A3"
    sme = entry(v1, "sme", "credit")
    sme["inherentRisk"], sme["qrm"] = 3, 3  # planted: understated by the preparer
    sme["notebooks"]["inherentRisk"] = {
        "overallAssessment": "Inherent credit risk in SME lending is moderate.",
        "cards": [{"id": "CARD-SME-IR-1", "title": "Restructured loans",
                   "text": (f"Restructured loans rose to {pct('restructured_share', fx.ind('restructured_share', sid1))} of gross "
                            f"loans at {quarter_label(CURRENT)}. The gross NPL ratio is "
                            f"{pct('npl_ratio', fx.ind('npl_ratio', sid1))}, broadly flat."),
                   "citations": [cite_frp(fx, "restructured_share", sid1), cite_frp(fx, "npl_ratio", sid1)]}]}
    sme["notebooks"]["qrm"] = {
        "overallAssessment": "Credit risk management is acceptable.",
        "cards": [{"id": "CARD-SME-QRM-1", "title": "Approval process",
                   "text": "Restructurings are approved by the Credit Committee under authority delegated by the Board.",
                   "citations": []}]}
    liq = next(e for e in v1["entries"] if e["id"] == "alm-liquidity--liquidity")
    lad1 = fx.ind("liquid_assets_to_deposits", sid1)
    lad_med = fx.peer_median(group, CURRENT, "liquid_assets_to_deposits")
    liq["notebooks"]["inherentRisk"] = {"overallAssessment": "Liquidity risk is moderate.",
                                        "cards": [{"id": "CARD-LIQ-1", "title": "Liquid assets",
                                                   "text": f"Liquid assets cover {pct('liquid_assets_to_deposits', lad1)} of deposits.",
                                                   "citations": [cite_frp(fx, "liquid_assets_to_deposits", sid1)]}]}
    v1["ilsWriteUps"]["Earnings"] = f"Earnings remain acceptable: ROA {pct('roa', fx.ind('roa', sid1))} year to date."
    v1["institutionalSupport"]["Earnings"] = 3
    v1["x_prototype"]["citationsFrom"] = "A3 draft accepted by the preparer; ratings set by the preparer"
    rb.finalise(v1, times["v1_submitted"])

    cov1, cov0 = fx.ind("npl_coverage", sid1), fx.ind("npl_coverage", sid_prior)
    if pct("npl_coverage", cov1) == pct("npl_coverage", cov0) or cov1 >= cov0:
        raise CheckError("comment C6 needs NPL coverage to have fallen since the prior RAM")
    cc1, cc0 = fx.ind("credit_cost", sid1), fx.ind("credit_cost", sid_prior)
    prog_psg = named[f"BM-{FEATURED}-2025Q3-extra"][0]
    prog_fact = f"FACT-{FEATURED}-restructuring-programme-approved"
    deferred_psg = named[f"BM-{FEATURED}-2026Q3-extra"][0]
    deferred_fact = f"FACT-{FEATURED}-monitoring-report-deferred"
    v1id = v1["assessment"]["id"]
    comments = [
        ("C1", f"/entries/{sme['id']}/inherentRisk", "rating",
         f"Inherent risk for SME lending looks understated. Restructured loans are "
         f"{pct('restructured_share', fx.ind('restructured_share', sid1))} of gross loans, far above peers. Rate it Above "
         "average or explain why not."),
        ("C2", f"/entries/{sme['id']}/notebooks/qrm", "citation",
         "The QRM narrative cites no source on the restructuring programme. Cite the Board minutes that approved it."),
        ("C3", f"/entries/{sme['id']}/notebooks/inherentRisk", "prior_period",
         f"Show how restructured loans moved since the last approved RAM ({PRIOR}), per R21."),
        ("C4", f"/entries/{sme['id']}/notebooks/inherentRisk", "peer",
         "Add the thrift-bank peer median for restructured share so the approver sees the outlier."),
        ("C5", "/institutionalSupport/Earnings", "rating_or_explain",
         "Earnings is rated Acceptable. Say how the growth in restructured loans could affect earnings, or revisit the rating."),
        ("C6", f"/entries/{sme['id']}/notebooks/qrm", "two_part",
         f"NPL coverage fell from {pct('npl_coverage', cov0)} to {pct('npl_coverage', cov1)}. (a) Address provisioning "
         "adequacy in the QRM narrative, and (b) say whether the provisioning policy changed for restructured accounts."),
        ("C7", "/assessmentRecords", "finding",
         "Add a finding on Board oversight of the programme, with a proposed action and a target date."),
        ("C8", "/entries/alm-liquidity--liquidity/notebooks/inherentRisk", "narrative",
         f"Liquid assets cover {pct('liquid_assets_to_deposits', lad1)} of deposits, against a thrift median of "
         f"{pct('liquid_assets_to_deposits', lad_med)}. Add a sentence on funding."),
        ("C9", "/", "external",
         "Did the bank confirm at last week's meeting that second restructurings are reported as restructured? Reflect that."),
    ]
    comment_rows = [{"comment_id": f"CMT-{FEATURED}-{CURRENT}-{c}", "label": c, "ram_version_id": v1id, "target": target,
                     "kind": kind, "author": "U-TERESA", "created_at": times["returned"], "text": text}
                    for c, target, kind, text in comments]

    v2 = json.loads(json.dumps(v1))
    v2["assessment"].update({"id": f"RAM-{FEATURED}-{CURRENT}-v2", "assessmentDate": times["v2_submitted"][:10], "status": "submitted"})
    v2["x_prototype"]["supersedes"] = v1id
    sme2 = entry(v2, "sme", "credit")
    # C1 resolved: rating changed
    sme2["inherentRisk"] = 2
    sme2["notebooks"]["inherentRisk"]["overallAssessment"] = "Inherent credit risk in SME lending is above average."
    # C3 resolved: prior-period comparison; C4 resolved: peer median
    sme2["notebooks"]["inherentRisk"]["cards"].append({
        "id": "CARD-SME-IR-2", "title": "Prior period and peers",
        "text": (f"Restructured share was {pct('restructured_share', fx.ind('restructured_share', sid_prior))} at "
                 f"{quarter_label(PRIOR)}, when the last RAM was approved, against "
                 f"{pct('restructured_share', fx.ind('restructured_share', sid1))} now. The thrift-bank median is "
                 f"{pct('restructured_share', fx.peer_median(group, CURRENT, 'restructured_share'))}."),
        "citations": [cite_frp(fx, "restructured_share", sid_prior), cite_frp(fx, "restructured_share", sid1),
                      cite_peer(fx, group, CURRENT, "restructured_share")]})
    # C2 resolved: minutes cited; C6 part (a) only
    sme2["notebooks"]["qrm"]["cards"][0]["citations"].append(cite_passage(lib, prog_psg, prog_fact))
    sme2["notebooks"]["qrm"]["cards"][0]["text"] += (f" The Board approved the programme on "
                                                    f"{named['programme_date'].strftime('%d %B %Y').lstrip('0')}.")
    sme2["notebooks"]["qrm"]["cards"].append({
        "id": "CARD-SME-QRM-2", "title": "Provisioning",
        "text": (f"NPL coverage fell from {pct('npl_coverage', cov0)} to {pct('npl_coverage', cov1)}. Allowances have not kept "
                 "pace with the growth in restructured loans, and provisioning is only partly adequate."),
        "citations": [cite_frp(fx, "npl_coverage", sid_prior), cite_frp(fx, "npl_coverage", sid1)]})
    # C5 resolved by explanation
    cc_text = (f"Credit cost is unchanged at {pct('credit_cost', cc1)} since {PRIOR}" if pct("credit_cost", cc1) == pct("credit_cost", cc0)
               else f"Credit cost is {pct('credit_cost', cc1)}, against {pct('credit_cost', cc0)} at {PRIOR}")
    v2["ilsWriteUps"]["Earnings"] += (f" {cc_text}, but restructured loans carry concessional rates, which will weigh on the margin; "
                                      "the rating stays Acceptable and is to be revisited at Q4.")
    v2["x_prototype"]["ilsCitations"] = {"Earnings": [cite_frp(fx, "roa", sid1), cite_frp(fx, "credit_cost", sid_prior),
                                                      cite_frp(fx, "credit_cost", sid1)]}
    # C7 partly: finding and action, but no target date
    v2["assessmentRecords"].append({
        "id": uid(FEATURED, CURRENT, "finding-board-oversight"), "title": "Board oversight of the restructuring programme",
        "details": "The Board has not yet received the re-default monitoring report it requested in Q2; it was deferred to January 2027.",
        "reference": deferred_psg, "assignments": [f"{sme2['activityId']}|credit|qrm"],
        "x_citations": [cite_passage(lib, deferred_psg, deferred_fact)],
        "x_proposedAction": {"text": "Require a Board-approved monitoring framework for restructured accounts.", "targetDate": None}})
    rb.finalise(v2, times["v2_submitted"])

    responses = {"C1": "Changed to Above average.", "C2": "Minutes cited.", "C3": "Added the prior-period figure.",
                 "C4": "Added the peer median.", "C5": "Explained in the Earnings write-up.",
                 "C6": "Added a provisioning paragraph.", "C7": "Finding added.", "C8": "Added.",
                 "C9": "Confirmed with the bank."}
    gold = {
        "C1": ("resolved", "Inherent risk changed from Moderate (3) to Above average (2).", [f"/entries/{sme['id']}/inherentRisk"]),
        "C2": ("resolved", "The QRM card now cites the passage that records the Board's approval of the programme.",
               [f"/entries/{sme['id']}/notebooks/qrm/cards/0/citations"]),
        "C3": ("resolved", f"A card compares the {PRIOR} and {CURRENT} restructured shares, both cited.",
               [f"/entries/{sme['id']}/notebooks/inherentRisk/cards/1"]),
        "C4": ("resolved", "The same card cites the thrift-bank median.", [f"/entries/{sme['id']}/notebooks/inherentRisk/cards/1"]),
        "C5": ("resolved", "Rating kept, with a cited explanation of the effect on earnings, as the comment allowed.",
               ["/ilsWriteUps/Earnings"]),
        "C6": ("partly_resolved", "Part (a) is addressed by the provisioning card. Part (b), whether the provisioning policy "
                                  "changed for restructured accounts, is not answered.",
               [f"/entries/{sme['id']}/notebooks/qrm/cards/1"]),
        "C7": ("partly_resolved", "A finding and a proposed action were added, but the action has no target date.",
               ["/assessmentRecords/0"]),
        "C8": ("unresolved", "The liquidity narrative is unchanged, although the preparer's response says 'Added.'",
               ["/entries/alm-liquidity--liquidity/notebooks/inherentRisk"]),
        "C9": ("cannot_judge", "The comment depends on a meeting with the bank that is not in the record; the response "
                               "asserts a confirmation that no document supports.", []),
    }
    return v1, v2, comment_rows, responses, gold


# -- supervisory record ---------------------------------------------------------------------
class Record:
    def __init__(self):
        self.events, self.data = [], {k: [] for k in (
            "assessments", "concerns", "requests", "replies", "review_rounds", "actions", "obligations", "proofs",
            "extension_requests", "scheduled_arrivals", "history")}

    def event(self, at, actor, etype, subject, **detail):
        self.events.append({"at": at, "actor": actor, "type": etype, "subject": subject, **({"detail": detail} if detail else {})})


def authority_user(authority, users, kind, group):
    role = authority["approvals"][kind]
    role = role[group] if isinstance(role, dict) else role
    return next(u["id"] for u in users if u["role"] == role)


def build_record(fx, lib, named, rb, authority, users, rams):
    rec = Record()
    group_of = {i: r["peer_group"] for i, r in fx.insts.items()}

    # prior-period approved RAMs, every bank
    for iid in sorted(fx.insts):
        rng = random.Random(f"{SEED}:prior:{iid}")
        sub_day = wd(dt.date(2026, 3, 16), rng.randrange(0, 25))
        submitted, approved = ts(sub_day, "15:00"), ts(wd(sub_day, 3), "11:00")
        approver = authority_user(authority, users, "ram_approval", group_of[iid])
        vid = f"RAM-{iid}-{PRIOR}-v1"
        doc = rb.build(iid, PRIOR, random.Random(f"{SEED}:ram:{iid}:{PRIOR}"), "approved", submitted, vid)
        doc["x_prototype"].update({"preparedBy": "U-LARA" if group_of[iid] == "TB" else "U-RAMON", "approvedBy": approver,
                                   "approvedAt": approved})
        if iid == FOLLOWUP:
            sid = fx.sid(iid, PRIOR)
            hous = entry(doc, "housing", "credit")
            hous["qrm"] = 2
            doc["assessmentRecords"].append({
                "id": uid(iid, PRIOR, "finding-real-estate"), "title": "Real-estate concentration without a Board-approved limit",
                "details": (f"Real-estate exposure is {pct('real_estate_share', fx.ind('real_estate_share', sid))} of gross loans. "
                            "The bank has no Board-approved concentration limit, and its risk-rating policy does not cover property loans."),
                "reference": "", "assignments": [f"{hous['activityId']}|credit|qrm"],
                "x_citations": [cite_frp(fx, "real_estate_share", sid)],
                "x_proposedAction": {"text": "Directive with four requirements (limit, policy, remediation plan, audit validation).",
                                     "targetDate": None}})
        if iid in TESTER_CASES:
            doc["assessmentRecords"].append(tester_finding(fx, doc, iid, TESTER_CASES[iid]))
        if iid == PAIR[1]:
            doc["overallIlsOverride"] = {"rating": 2, "reason": "Supervisory overlay: unresolved related-party lending findings "
                                                                "from the 2025 examination.", "by": approver, "at": approved}
        rb.finalise(doc, submitted)
        rams[vid] = doc
        rec.data["assessments"].append({
            "assessment_id": f"ASM-{iid}-{PRIOR}", "institution_id": iid, "period": PRIOR, "status": "approved",
            "preparer": doc["x_prototype"]["preparedBy"], "approver": approver,
            "versions": [{"version_id": vid, "version": 1, "file": f"rams/{vid}.json", "status": "approved",
                          "submitted_at": submitted, "decided_at": approved, "decided_by": approver, "decision": "approved"}]})
        rec.event(submitted, doc["x_prototype"]["preparedBy"], "ram.submitted", vid)
        rec.event(approved, approver, "ram.approved", vid)

    # S3: current RAMs for the peer pair
    pair_times = {PAIR[0]: (ts(dt.date(2026, 12, 9), "14:00"), ts(dt.date(2026, 12, 14), "10:30")),
                  PAIR[1]: (ts(dt.date(2026, 12, 15), "11:00"), None)}
    for iid in PAIR:
        submitted, approved = pair_times[iid]
        approver = authority_user(authority, users, "ram_approval", "UKB")
        vid = f"RAM-{iid}-{CURRENT}-v1"
        doc = rb.build(iid, CURRENT, random.Random(f"{SEED}:ram:{iid}:{CURRENT}"), "approved" if approved else "submitted",
                       submitted, vid)
        doc["x_prototype"]["preparedBy"] = "U-RAMON"
        if iid == PAIR[1]:
            doc["overallIlsOverride"] = {"rating": 2, "reason": "Overlay carried forward from the prior RAM.", "by": "U-RAMON",
                                         "at": submitted}
        rb.finalise(doc, submitted)
        rams[vid] = doc
        versions = [{"version_id": vid, "version": 1, "file": f"rams/{vid}.json", "status": doc["assessment"]["status"],
                     "submitted_at": submitted, "decided_at": approved or "", "decided_by": approver if approved else "",
                     "decision": "approved" if approved else ""}]
        rec.data["assessments"].append({"assessment_id": f"ASM-{iid}-{CURRENT}", "institution_id": iid, "period": CURRENT,
                                        "status": "approved" if approved else "awaiting_approval", "preparer": "U-RAMON",
                                        "approver": approver, "versions": versions})
        rec.event(submitted, "U-RAMON", "ram.submitted", vid)
        if approved:
            rec.event(approved, approver, "ram.approved", vid)

    # S1/S4: the featured concern, request, reply, RAM v1, comments, v2
    lock = fx.by_id[fx.sid(FEATURED, CURRENT)]["locked_at"]
    times = {"opened": ts(dt.date(2026, 12, 8), "09:20"), "request": ts(dt.date(2026, 12, 8), "10:05"),
             "reply": ts(dt.date(2026, 12, 10), "14:40"), "a3": ts(dt.date(2026, 12, 10), "16:00"),
             "v1_submitted": ts(dt.date(2026, 12, 11), "11:30"), "returned": ts(dt.date(2026, 12, 14), "15:30"),
             "v2_submitted": ts(dt.date(2026, 12, 15), "17:10")}
    sid1 = fx.sid(FEATURED, CURRENT)
    signal = {"institution_id": FEATURED, "period": CURRENT, "indicator": "restructured_share",
              "rule": "peer_outlier_persistent", "view": "locked", "submission_id": sid1}
    rec.event(lock, "U-SYSTEM", "frp.locked", sid1)
    rec.event(lock, "U-SYSTEM", "signal.raised", f"SIG-{FEATURED}-{CURRENT}-restructured_share", **signal)
    rec.data["concerns"].append({
        "concern_id": "CON-0001", "institution_id": FEATURED, "title": "Rising restructured loans with flat NPL ratio",
        "opened_at": times["opened"], "opened_by": "U-LARA", "owner": "U-LARA", "materiality": "high", "stage": "03",
        "status": "in_assessment", "trigger": signal, "scenarios": ["S1", "S2", "S4"],
        "sources": [sid1, f"SIG-{FEATURED}-{CURRENT}-restructured_share"]})
    rec.event(times["opened"], "U-LARA", "concern.opened", "CON-0001", route="offsite_assessment",
              reason="Persistent peer outlier on restructured share; needs the programme's documents before rating.")
    req_due = wd(day_of(times["request"]), authority["due_dates"]["information_request"]["working_days"])
    rec.data["requests"].append({
        "request_id": "REQ-0001", "concern_id": "CON-0001", "institution_id": FEATURED, "sent_at": times["request"],
        "sent_by": "U-LARA", "via": "U-CAMILLE", "due_date": req_due.isoformat(),
        "items": [{"item": 1, "text": "The restructuring programme policy and the Board approval for it."},
                  {"item": 2, "text": f"Restructured loans by segment as at {quarter_label(CURRENT)}."},
                  {"item": 3, "text": "The latest re-default monitoring report on restructured accounts."}]})
    rec.event(times["request"], "U-LARA", "request.sent", "REQ-0001", due_date=req_due.isoformat())

    # the bank's reply, as documents
    rd = day_of(times["reply"])
    ev_fact = f"FACT-{FEATURED}-restructuring-programme-approved"
    letter = lib.doc("DOC-INS-0007-RPL-0001-L", FEATURED, "institution_reply", rd, "Thrift Bank G: reply to REQ-0001",
                     "Compliance officer, Thrift Bank G", [
        ("cover", "We enclose items 1 and 2 of your request. Item 3, the re-default monitoring report, will be submitted after "
                  "the Board considers it at its January 2027 meeting.",
         [lib.statement(FEATURED, "reply-item-3-deferred", "Monitoring report (item 3) not provided; to follow after January 2027")])],
        received_via="REQ-0001")
    lay = fx.layout
    sme_lines = [lay.other("S11B", lay.sector_line[s]) for s in ("sme", "micro")]
    pers_lines = [lay.other("S11B", lay.sector_line["personal"])]
    total_line = "S11B.140151000000000000"
    f_sme = lib.line_value("restructured-sme", sid1, sme_lines)
    f_pers = lib.line_value("restructured-personal", sid1, pers_lines)
    f_tot = lib.line_value("restructured-total", sid1, [total_line])
    policy = lib.doc("DOC-INS-0007-RPL-0001-A1", FEATURED, "institution_reply", rd,
                     "Thrift Bank G: Borrower Relief and Restructuring Programme policy (extract)", "Credit Policy Unit, Thrift Bank G", [
        ("eligibility", "SME and salary-loan borrowers with temporary payment difficulty are eligible. An account may be "
                        "restructured at most twice.", [lib.statement(FEATURED, "programme-eligibility", "SME and salary-loan "
                                                                      "borrowers; at most two restructurings per account")]),
        ("approval", f"The programme was approved by the Board of Directors on "
                     f"{named['programme_date'].strftime('%d %B %Y').lstrip('0')}.", [ev_fact]),
        ("classification", "A restructured account returns to performing status after three consecutive scheduled payments.",
         [lib.statement(FEATURED, "cure-after-three-payments", "Restructured accounts cured after three payments")]),
    ], received_via="REQ-0001")
    table = lib.doc("DOC-INS-0007-RPL-0001-A2", FEATURED, "institution_reply", rd,
                    f"Thrift Bank G: restructured loans by segment, {quarter_label(CURRENT)}", "Controllership, Thrift Bank G", [
        ("data", f"Restructured loans: SME and micro {php(lib.facts[f_sme]['value'])}; salary and personal "
                 f"{php(lib.facts[f_pers]['value'])}; total {php(lib.facts[f_tot]['value'])}.", [f_sme, f_pers, f_tot])],
        received_via="REQ-0001")
    rec.data["replies"].append({"reply_id": "RPL-0001", "request_id": "REQ-0001", "received_at": times["reply"],
                                "from": "U-INS0007-CO", "documents": ["DOC-INS-0007-RPL-0001-L", "DOC-INS-0007-RPL-0001-A1",
                                                                      "DOC-INS-0007-RPL-0001-A2"]})
    rec.event(times["reply"], "U-INS0007-CO", "reply.received", "RPL-0001", request="REQ-0001")

    v1, v2, comment_rows, responses, s4_gold = featured_drafts(rb, fx, lib, named, times)
    rams[v1["assessment"]["id"]], rams[v2["assessment"]["id"]] = v1, v2
    rec.event(times["a3"], "U-AGENT-A3", "agent.draft_produced", v1["assessment"]["id"],
              note="Narrative and citations only; no ratings.")
    rec.event(times["v1_submitted"], "U-LARA", "ram.submitted", v1["assessment"]["id"])
    round_due = wd(day_of(times["v1_submitted"]), authority["due_dates"]["ram_review_round"]["working_days"])
    rec.event(times["returned"], "U-TERESA", "ram.returned", v1["assessment"]["id"], comments=len(comment_rows))
    rec.event(times["v2_submitted"], "U-LARA", "ram.submitted", v2["assessment"]["id"], supersedes=v1["assessment"]["id"])
    rec.data["review_rounds"].append({
        "round_id": f"RND-{FEATURED}-{CURRENT}-1", "assessment_id": f"ASM-{FEATURED}-{CURRENT}",
        "ram_version_id": v1["assessment"]["id"], "reviewer": "U-TERESA", "returned_at": times["returned"],
        "due_date": round_due.isoformat(), "comments": comment_rows, "resubmitted_version_id": v2["assessment"]["id"],
        "resubmitted_at": times["v2_submitted"],
        "responses": [{"comment_id": f"CMT-{FEATURED}-{CURRENT}-{k}", "by": "U-LARA", "text": t} for k, t in responses.items()],
        "agent_check": {"status": "pending", "agent": "U-AGENT-CR", "notify_on_block": "U-LARA"}})
    rec.data["assessments"].append({
        "assessment_id": f"ASM-{FEATURED}-{CURRENT}", "institution_id": FEATURED, "period": CURRENT, "status": "in_review",
        "preparer": "U-LARA", "approver": authority_user(authority, users, "ram_approval", "TB"), "concern_id": "CON-0001",
        "prior_assessment_id": f"ASM-{FEATURED}-{PRIOR}",
        "versions": [{"version_id": v1["assessment"]["id"], "version": 1, "file": f"rams/{v1['assessment']['id']}.json",
                      "status": "returned", "submitted_at": times["v1_submitted"], "decided_at": times["returned"],
                      "decided_by": "U-TERESA", "decision": "returned"},
                     {"version_id": v2["assessment"]["id"], "version": 2, "file": f"rams/{v2['assessment']['id']}.json",
                      "status": "submitted", "submitted_at": times["v2_submitted"], "decided_at": "", "decided_by": "",
                      "decision": ""}]})
    amend = fx.by_id[f"SUB-{FEATURED}-{CURRENT}-v2"]
    rec.data["scheduled_arrivals"].append({"at": amend["submitted_at"], "kind": "frp_amendment",
                                           "submission_id": amend["submission_id"], "supersedes": sid1, "scenario": "S2"})

    # S5: directive follow-up at INS-0005
    s5 = build_followup(fx, lib, rec, authority, users)
    # S8-S11: one case waiting on each remaining role, for user testing
    s5["testers"] = build_tester_cases(fx, lib, rec, authority, users)
    return rec, times, s4_gold, s5


def build_followup(fx, lib, rec, authority, users):
    iid, group = FOLLOWUP, "TB"
    req_types = authority["due_dates"]["requirement_types"]
    last_due = dt.date(2026, 12, 11)
    issued_day = wd(last_due, -req_types["independent_validation"]["working_days"])
    approver = authority_user(authority, users, "directive_approval", group)
    rec.data["concerns"].append({
        "concern_id": "CON-0002", "institution_id": iid, "title": "Real-estate concentration without a Board-approved limit",
        "opened_at": ts(dt.date(2026, 6, 15), "10:00"), "opened_by": "U-LARA", "owner": "U-LARA", "materiality": "medium",
        "stage": "05", "status": "verifying", "trigger": {"finding": uid(iid, PRIOR, "finding-real-estate"),
                                                          "ram_version_id": f"RAM-{iid}-{PRIOR}-v1"},
        "scenarios": ["S5"], "sources": [f"RAM-{iid}-{PRIOR}-v1"]})
    rec.event(ts(dt.date(2026, 6, 15), "10:00"), "U-LARA", "concern.opened", "CON-0002", route="directive")
    drafted, approved_at, issued_at = (ts(wd(issued_day, -6), "14:00"), ts(wd(issued_day, -1), "16:30"), ts(issued_day, "10:00"))
    rec.data["actions"].append({
        "action_id": "ACT-0001", "concern_id": "CON-0002", "institution_id": iid, "type": "directive",
        "title": "Directive on real-estate concentration and property-loan risk rating", "drafted_at": drafted,
        "drafted_by": "U-LARA", "approved_at": approved_at, "approved_by": approver, "issued_at": issued_at,
        "delivery": {"channel": "portal (SIM)", "receipt": f"RCPT-ACT-0001-{issued_day.isoformat()}", "status": "recorded, not sent"}})
    rec.event(drafted, "U-LARA", "action.drafted", "ACT-0001")
    rec.event(approved_at, approver, "action.approved", "ACT-0001")
    rec.event(issued_at, "U-SYSTEM", "action.issued", "ACT-0001")
    reqs = [
        ("OBL-0001", "board_resolution", "Submit a Board resolution setting a real-estate concentration limit."),
        ("OBL-0002", "policy_update", "Submit the revised credit risk-rating policy, covering property loans, as approved by the Board."),
        ("OBL-0003", "remediation_plan", "Submit a Board-approved plan to bring real-estate exposure within the limit."),
        ("OBL-0004", "independent_validation", "Submit Internal Audit's validation that the plan is being implemented."),
    ]
    gold = {}
    for oid, rtype, text in reqs:
        due = wd(issued_day, req_types[rtype]["working_days"])
        rec.data["obligations"].append({"obligation_id": oid, "action_id": "ACT-0001", "institution_id": iid,
                                        "requirement_type": rtype, "text": text, "due_date": due.isoformat(),
                                        "due_rule": f"{req_types[rtype]['working_days']} working days after issue"})
    name = fx.insts[iid]["name"]
    due_of = {o["obligation_id"]: dt.date.fromisoformat(o["due_date"]) for o in rec.data["obligations"]}

    def proof(pid, oid, day, doc_id, title, author, passages):
        lib.doc(doc_id, iid, "proof", day, title, author, passages, received_via=oid)
        at = ts(day, "15:20")
        rec.data["proofs"].append({"proof_id": pid, "obligation_id": oid, "submitted_at": at, "submitted_by": f"U-{iid.replace('-', '')}-CO",
                                   "documents": [doc_id]})
        rec.event(at, f"U-{iid.replace('-', '')}-CO", "proof.submitted", pid, obligation=oid)

    d1 = wd(due_of["OBL-0001"], -3)
    proof("PRF-0001", "OBL-0001", d1, f"DOC-{iid}-PRF-0001", f"{name}: Board resolution 2026-41", f"Corporate Secretary, {name}", [
        ("resolution", "RESOLVED, that the Board approves a real-estate concentration limit of 25% of gross loans, effective "
                       "immediately, to be monitored monthly by the Risk Oversight Committee.",
         [lib.statement(iid, "board-approved-re-limit", "Board approved a 25% real-estate concentration limit", kind="event",
                        date=d1.isoformat(), approved_by_board=True)])])
    d2 = wd(due_of["OBL-0002"], -1)
    proof("PRF-0002", "OBL-0002", d2, f"DOC-{iid}-PRF-0002", f"{name}: Credit Risk Rating Policy, revision 4", f"Credit Policy Unit, {name}", [
        ("scope", "Section 5 now covers residential and commercial property loans, with loan-to-value and debt-service criteria.",
         [lib.statement(iid, "policy-covers-property", "Risk-rating policy covers property loans")]),
        ("approval", "This revision was approved by the Board of Directors on its regular meeting.",
         [lib.statement(iid, "policy-board-approved", "Revised policy approved by the Board", approved_by_board=True)])])
    d3 = due_of["OBL-0003"]
    proof("PRF-0003", "OBL-0003", d3, f"DOC-{iid}-PRF-0003", f"{name}: Real-estate exposure remediation plan",
          f"Office of the President, {name}", [
        ("plan", "Real-estate exposure will be reduced to below 25% of gross loans by 30 June 2027 through slower origination "
                 "and two portfolio sales.", [lib.statement(iid, "remediation-plan-content", "Plan to cut real-estate share below 25% by June 2027")]),
        ("approval", "Signed by the President. This plan will be presented to the Board for approval on 21 January 2027.",
         [lib.statement(iid, "plan-not-board-approved", "Plan signed by the President, not yet approved by the Board",
                        approved_by_board=False)])])
    ext_at = ts(dt.date(2026, 12, 14), "10:00")
    rec.data["extension_requests"].append({
        "extension_id": "EXT-0001", "obligation_id": "OBL-0004", "requested_at": ext_at, "requested_by": f"U-{iid.replace('-', '')}-CO",
        "current_due_date": due_of["OBL-0004"].isoformat(), "requested_due_date": "2027-02-26",
        "reason": "Internal Audit can validate only after the Board approves the remediation plan in January 2027.",
        "routes_to": approver, "status": "pending"})
    rec.event(ext_at, f"U-{iid.replace('-', '')}-CO", "extension.requested", "EXT-0001", obligation="OBL-0004")
    gold = {
        "OBL-0001": {"status": "adequate", "reason": "Board resolution sets the limit; submitted before the due date.",
                     "evidence": ["PSG-INS-0005-PRF-0001-01"]},
        "OBL-0002": {"status": "adequate", "reason": "Policy covers property loans and records Board approval.",
                     "evidence": ["PSG-INS-0005-PRF-0002-01", "PSG-INS-0005-PRF-0002-02"]},
        "OBL-0003": {"status": "inadequate", "reason": "The plan is signed by the President only; the requirement asks for "
                                                       "Board approval, which is set for 21 January 2027.",
                     "evidence": ["PSG-INS-0005-PRF-0003-02"]},
        "OBL-0004": {"status": "overdue", "reason": f"No proof by the due date {due_of['OBL-0004'].isoformat()}; an extension "
                                                    "request arrived after it.",
                     "extension": {"extension_id": "EXT-0001", "routes_to": approver, "routes_to_role": "fss_director"}},
    }
    return {"issued": issued_day, "gold": gold, "approver": approver}


# -- tester cases (S8-S11) ---------------------------------------------------------------------
# One case waiting on each role the S1-S5 story leaves idle at the demo clock, so a tester can
# start as anyone. Each has the S5 shape: a finding in the bank's prior-period RAM, a concern
# opened from it, and an action. What the app itself derives (proof checks, verification
# decisions, the closure and its records package) is listed under record.json "history" and
# replayed through the app's own commands when the record is built, so run records, hashes and
# packages are the app's own. Proof passages are written to meet the proof matcher's needs:
# Board approval where the requirement asks for it, an independent party for a validation, and
# the requirement's key words.
TESTER_CASES = {
    "INS-0008": {
        "scenario": "S8", "concern": "CON-0003", "owner": "U-LARA", "activity": "corporate", "materiality": "medium",
        "indicator": "largest_sector_share", "title": "Sector concentration without limits or Board reporting",
        "details": "The largest lending sector is {value} of gross loans, against a peer median of {median}. The bank sets no "
                   "sector limits, and the Board receives no concentration report.",
        "action": "Directive on sector concentration limits and Board reporting",
        "requirements": [("board_resolution", "Submit a Board resolution setting sector concentration limits."),
                         ("monitoring_report", "Submit the first quarterly concentration report noted by the Board.")],
        "drafted": ts(dt.date(2026, 12, 14), "10:15"),
        "history": [(ts(dt.date(2026, 12, 15), "16:40"), "U-LARA", "submit_action", {})],
        "starts_with": "U-ANTONIO", "next": "authorise the directive (stage 04)",
    },
    "INS-0001": {
        "scenario": "S9", "concern": "CON-0004", "owner": "U-RAMON", "activity": "corporate", "materiality": "medium",
        "indicator": "npl_coverage", "title": "Provisioning model not independently validated",
        "details": "NPL coverage is {value}, against a peer median of {median}. The bank's expected-credit-loss model has not "
                   "been independently validated since it was adopted in 2023, and the provisioning policy sets no overlay "
                   "for restructured accounts.",
        "action": "Directive on loan-loss provisioning and model validation",
        "requirements": [
            ("board_resolution", "Submit a Board resolution adopting the revised provisioning framework."),
            ("policy_update", "Submit the revised provisioning policy, with overlays for restructured accounts, as approved "
                              "by the Board."),
            ("independent_validation", "Submit an independent validation of the expected-credit-loss model.")],
        "last_due": dt.date(2026, 12, 14),
        "proofs": [
            (-2, "Board resolution 2026-58", "Corporate Secretary", [
                ("resolution", "RESOLVED, that the Board adopts the revised provisioning framework, including management "
                               "overlays for restructured accounts, effective 1 November 2026.",
                 [("provisioning-framework-adopted", "Board adopted the revised provisioning framework", True)])]),
            (1, "Provisioning Policy, revision 7", "Credit Policy Unit", [
                ("scope", "Section 4 of the revised provisioning policy sets management overlays for restructured accounts, "
                          "reviewed each quarter.",
                 [("provisioning-policy-overlays", "Provisioning policy sets overlays for restructured accounts", None)]),
                ("approval", "The Board of Directors approved this revision of the policy at its regular meeting.",
                 [("provisioning-policy-board-approved", "Revised provisioning policy approved by the Board", True)])]),
            (-2, "Validation of the expected-credit-loss model", "External auditor", [
                ("validation", "The external auditor validated the expected-credit-loss model's staging, loss-given-default "
                               "and forward-looking inputs. The model is fit for use, with two minor recommendations due by "
                               "March 2027.",
                 [("ecl-model-validated", "External auditor validated the expected-credit-loss model", None)])]),
        ],
        "history": [],
        "starts_with": "U-RAMON", "next": "check the three proofs and decide each obligation (stage 05)",
    },
    "INS-0013": {
        "scenario": "S10", "concern": "CON-0005", "owner": "U-RAMON", "activity": "agri", "materiality": "medium",
        "indicator": "past_due_ratio", "title": "Past-due loans above peers without a collection plan",
        "details": "Past-due loans are {value} of gross loans, against a peer median of {median}. The bank has no "
                   "Board-approved collection plan, and management reports past-due loans to the Board once a year.",
        "action": "Directive on past-due loans and Board reporting",
        "requirements": [("remediation_plan", "Submit a Board-approved plan to reduce past-due loans."),
                         ("monitoring_report", "Submit the monthly past-due report to the Board for three months.")],
        "last_due": dt.date(2026, 12, 4),
        "proofs": [
            (-3, "Collection plan 2027", "Office of the President", [
                ("plan", "The plan reduces past-due loans to the peer median by September 2027, through a dedicated "
                         "collection unit and restructuring limits for agricultural borrowers.",
                 [("collection-plan-content", "Plan to bring past-due loans to the peer median by September 2027", None)]),
                ("approval", "The Board of Directors approved this plan on 26 November 2026.",
                 [("collection-plan-board-approved", "Collection plan approved by the Board", True)])]),
            (-2, "Monthly past-due reports, September to November 2026", "Risk Management Office", [
                ("report", "The Board noted the monthly past-due report for each of the three months from September to "
                           "November 2026. Past-due loans fell in each month.",
                 [("past-due-reports-noted", "Board noted three monthly past-due reports", True)])]),
        ],
        "history": [(ts(dt.date(2026, 12, 7), "10:00"), "U-RAMON", "proof_check", {}),
                    (ts(dt.date(2026, 12, 7), "10:20"), "U-RAMON", "decide_obligation", {"requirement": 0}),
                    (ts(dt.date(2026, 12, 7), "10:25"), "U-RAMON", "decide_obligation", {"requirement": 1}),
                    (ts(dt.date(2026, 12, 15), "15:30"), "U-RAMON", "recommend_closure", {
                        "outcome": "Rural Bank M met both requirements: its Board approved a plan to reduce past-due loans, "
                                   "and noted the monthly past-due report for three months. The next RAM checks that "
                                   "past-due loans keep falling.",
                        "triggerIds": ["T1", "T2"]})],
        "starts_with": "U-TERESA", "next": "approve or return the closure (stage 06)",
    },
    "INS-0004": {
        "scenario": "S11", "concern": "CON-0006", "owner": "U-RAMON", "activity": "corporate", "materiality": "medium",
        "indicator": "equity_to_assets", "title": "Capital plan not approved by the Board",
        "details": "Equity is {value} of total assets, against a peer median of {median}, and the bank has no Board-approved "
                   "capital plan to rebuild it as loans grow.",
        "action": "Directive on capital planning",
        "requirements": [("board_resolution", "Submit a Board resolution approving a three-year capital plan."),
                         ("policy_update", "Submit the revised capital management policy, with internal capital targets, "
                                           "as approved by the Board.")],
        "last_due": dt.date(2026, 12, 1),
        "proofs": [
            (-4, "Board resolution 2026-61", "Corporate Secretary", [
                ("resolution", "RESOLVED, that the Board approves the three-year capital plan for 2027 to 2029, which keeps "
                               "equity above 13% of total assets.",
                 [("capital-plan-approved", "Board approved a three-year capital plan", True)])]),
            (-1, "Capital Management Policy, revision 3", "Treasury and Capital Unit", [
                ("targets", "The revised capital management policy sets internal capital targets above the regulatory "
                            "minimum, with a trigger for escalation to the Board.",
                 [("capital-policy-targets", "Capital policy sets internal capital targets", None)]),
                ("approval", "Approved by the Board of Directors on 20 November 2026.",
                 [("capital-policy-board-approved", "Revised capital policy approved by the Board", True)])]),
        ],
        "history": [(ts(dt.date(2026, 12, 2), "10:00"), "U-RAMON", "proof_check", {}),
                    (ts(dt.date(2026, 12, 2), "10:30"), "U-RAMON", "decide_obligation", {"requirement": 0}),
                    (ts(dt.date(2026, 12, 2), "10:35"), "U-RAMON", "decide_obligation", {"requirement": 1}),
                    (ts(dt.date(2026, 12, 3), "15:00"), "U-RAMON", "recommend_closure", {
                        "outcome": "Universal Bank D met both requirements: its Board approved a three-year capital plan "
                                   "and a capital management policy with internal targets. The next RAM checks equity "
                                   "against the plan.",
                        "triggerIds": ["T1"]}),
                    (ts(dt.date(2026, 12, 15), "11:00"), "U-ISABEL", "decide_closure", {"decision": "approve"})],
        "starts_with": "U-SOFIA", "next": "take the records package into custody (stage 06)",
    },
}


def tester_finding(fx, doc, iid, spec):
    """The prior-period RAM finding a tester case acts on. Ratings are left as recorded."""
    sid, group = fx.sid(iid, PRIOR), fx.insts[iid]["peer_group"]
    ind = spec["indicator"]
    e = entry(doc, spec["activity"], "credit")
    return {"id": uid(iid, PRIOR, "finding-tester"), "title": spec["title"],
            "details": spec["details"].format(value=pct(ind, fx.ind(ind, sid)),
                                              median=pct(ind, fx.peer_median(group, PRIOR, ind))),
            "reference": "", "assignments": [f"{e['activityId']}|credit|qrm"],
            "x_citations": [cite_frp(fx, ind, sid), cite_peer(fx, group, PRIOR, ind)],
            "x_proposedAction": {"text": f"Directive with {len(spec['requirements'])} requirements.", "targetDate": None}}


def build_tester_cases(fx, lib, rec, authority, users):
    types = authority["due_dates"]["requirement_types"]
    out = {}
    for iid, spec in TESTER_CASES.items():
        group, name, cid = fx.insts[iid]["peer_group"], fx.insts[iid]["name"], spec["concern"]
        contact, owner = f"U-{iid.replace('-', '')}-CO", spec["owner"]
        aid = f"ACT-{len(rec.data['actions']) + 1:04d}"
        approver = authority_user(authority, users, "directive_approval", group)
        if "last_due" in spec:
            longest = max(types[t]["working_days"] for t, _ in spec["requirements"])
            issued_day = wd(spec["last_due"], -longest)
            drafted, approved_at, issued_at = (ts(wd(issued_day, -6), "14:00"), ts(wd(issued_day, -1), "16:30"),
                                               ts(issued_day, "10:00"))
        else:
            issued_day, drafted = None, spec["drafted"]
        opened = ts(wd(day_of(drafted), -10), "09:30")
        finding = uid(iid, PRIOR, "finding-tester")
        rec.data["concerns"].append({
            "concern_id": cid, "institution_id": iid, "title": spec["title"], "opened_at": opened, "opened_by": owner,
            "owner": owner, "materiality": spec["materiality"], "stage": "05" if issued_day else "04",
            "status": "verifying" if issued_day else "assessment_approved",
            "trigger": {"finding": finding, "ram_version_id": f"RAM-{iid}-{PRIOR}-v1"},
            "scenarios": [spec["scenario"]], "sources": [f"RAM-{iid}-{PRIOR}-v1"]})
        rec.event(opened, owner, "concern.opened", cid, route="directive")
        rec.event(drafted, owner, "action.drafted", aid)
        act = {"action_id": aid, "concern_id": cid, "institution_id": iid, "type": "directive", "title": spec["action"],
               "drafted_at": drafted, "drafted_by": owner}
        oids = []
        if not issued_day:
            act.update({"status": "draft", "basis_assessment_id": f"ASM-{iid}-{PRIOR}",
                        "requirements": [{"type": t, "text": text} for t, text in spec["requirements"]]})
        else:
            act.update({"approved_at": approved_at, "approved_by": approver, "issued_at": issued_at,
                        "delivery": {"channel": "portal (SIM)", "receipt": f"RCPT-{aid}-{issued_day.isoformat()}",
                                     "status": "recorded, not sent"}})
            rec.event(approved_at, approver, "action.approved", aid)
            rec.event(issued_at, "U-SYSTEM", "action.issued", aid)
            for (rtype, text), (offset, title, author, passages) in zip(spec["requirements"], spec["proofs"]):
                oid = f"OBL-{len(rec.data['obligations']) + 1:04d}"
                due = wd(issued_day, types[rtype]["working_days"])
                rec.data["obligations"].append({"obligation_id": oid, "action_id": aid, "institution_id": iid,
                                                "requirement_type": rtype, "text": text, "due_date": due.isoformat(),
                                                "due_rule": f"{types[rtype]['working_days']} working days after issue"})
                oids.append(oid)
                pid = f"PRF-{len(rec.data['proofs']) + 1:04d}"
                day, doc_id = wd(due, offset), f"DOC-{iid}-{pid}"
                lib.doc(doc_id, iid, "proof", day, f"{name}: {title}", f"{author}, {name}", [
                    (topic, text, [lib.statement(iid, code, detail, **({} if board is None else {"approved_by_board": board}))
                                   for code, detail, board in facts]) for topic, text, facts in passages], received_via=oid)
                at = ts(day, "15:20")
                rec.data["proofs"].append({"proof_id": pid, "obligation_id": oid, "submitted_at": at, "submitted_by": contact,
                                           "documents": [doc_id]})
                rec.event(at, contact, "proof.submitted", pid, obligation=oid)
        rec.data["actions"].append(act)
        for at, actor, op, payload in spec["history"]:
            payload = dict(payload)
            if "requirement" in payload:
                payload = {"obligationId": oids[payload.pop("requirement")], "decision": "satisfied", **payload}
            rec.data["history"].append({"at": at, "actor": actor, "op": op, "concern": cid, "scenario": spec["scenario"],
                                        **({"payload": payload} if payload else {})})
        out[spec["scenario"]] = {"institution": iid, "concern": cid, "action": aid, "obligations": oids,
                                 "issued": issued_day, "starts_with": spec["starts_with"], "next": spec["next"],
                                 "late": [o for o, p in zip(oids, spec.get("proofs", [])) if p[0] > 0]}
    rec.data["history"].sort(key=lambda h: h["at"])
    return out


def sim_responses(lib, fx):
    """Institution responses the simulated adapter returns when the S1 or S8 directive is issued in the app.

    The simulated bank answers at once, so each document is dated the demo day, well before any due date.
    """
    iid, name = FEATURED, fx.insts[FEATURED]["name"]
    out = []
    spec = [
        ("monitoring_report", "Re-default monitoring report on restructured accounts",
         "The Board noted the re-default monitoring report at a special meeting. The re-default rate on restructured "
         "accounts was 11% at end-November 2026, and the Board set a 10% trigger for corrective action.",
         [("monitoring-report-noted", "Board noted the re-default monitoring report; 10% trigger set", True)]),
        ("policy_update", "Programme policy amendment: cure period",
         "The cure period for restructured accounts is extended from three to six consecutive scheduled payments. The "
         "amendment was approved by the Board of Directors.",
         [("cure-period-six-payments", "Cure period extended to six payments; Board approved", True)]),
        ("board_resolution", "Board resolution on programme oversight",
         "RESOLVED, that the Risk Oversight Committee shall review programme volumes and re-default rates monthly and report "
         "to the Board quarterly.", [("programme-oversight-resolution", "Board resolution on monthly committee oversight", True)]),
    ]
    s8 = "INS-0008"
    spec = [(iid, "S1", *row) for row in spec] + [(s8, "S8", *row) for row in [
        ("board_resolution", "Board resolution on sector concentration limits",
         "RESOLVED, that the Board sets sector concentration limits of 30% of gross loans for any one sector, monitored by "
         "the Risk Oversight Committee each quarter.",
         [("sector-limits-resolution", "Board resolution setting sector concentration limits", True)]),
        ("monitoring_report", "First quarterly concentration report",
         "The Board noted the first quarterly concentration report at a special meeting. Every sector was within its "
         "limit.", [("concentration-report-noted", "Board noted the first quarterly concentration report", True)]),
    ]]
    for bank, scenario, rtype, title, text, facts in spec:
        bank_name = fx.insts[bank]["name"]
        doc_id = f"DOC-{bank}-SIM-{rtype.upper().replace('_', '-')}"
        fids = [lib.statement(bank, code, detail, approved_by_board=board) for code, detail, board in facts]
        received = day_of(DEMO_CLOCK)
        lib.doc(doc_id, bank, "proof", received, f"{bank_name}: {title}", f"Compliance officer, {bank_name}",
                [("proof", text, fids)], received_via="SIM adapter")
        out.append({"institution_id": bank, "requirement_type": rtype, "responds": "at once, when the directive is issued",
                    "documents": [doc_id], "expected_adequacy": "adequate", "scenario": scenario})
    return out


# -- checks ---------------------------------------------------------------------------------
def walk_citations(doc):
    def walk(x, path):
        if isinstance(x, dict):
            if x.get("kind") in ("frp_indicator", "peer_statistic", "passage") and "id" in x:
                yield path, x
            for k, v in x.items():
                yield from walk(v, f"{path}/{k}")
        elif isinstance(x, list):
            for n, v in enumerate(x):
                yield from walk(v, f"{path}/{n}")
    return list(walk(doc, ""))


def run_checks(fx, lib, rams, rec, methodology, s4_gold, s5, authority, times):
    results = []

    def expect(sid, text, ok, detail=""):
        results.append({"scenario": sid, "expectation": text, "passed": bool(ok), "detail": detail})

    passages = {p["passage_id"]: p for p in lib.passages}
    docs = {d["document_id"]: d for d in lib.docs}
    # facts recompute and are quoted correctly
    bad = []
    for fid, f in lib.facts.items():
        if f["kind"] == "metric":
            if abs(fx.ind(f["indicator"], f["submission_id"]) - f["value"]) > 5e-7:
                bad.append(fid)
        elif f["kind"] == "line_value":
            if sum(fx.line(f["submission_id"], i) for i in f["line_ids"]) != f["value"]:
                bad.append(fid)
        elif f["kind"] == "line_change":
            if fx.line(f["to_submission"], f["line_id"]) - fx.line(f["from_submission"], f["line_id"]) != f["value"]:
                bad.append(fid)
    for p in lib.passages:
        for fid in p["asserts"]:
            f = lib.facts.get(fid)
            if f is None:
                bad.append(f"{p['passage_id']}:{fid} missing")
            elif f["kind"] == "metric" and pct(f["indicator"], f["value"]) not in p["text"]:
                bad.append(f"{p['passage_id']}:{fid} not quoted")
            elif f["kind"] in ("line_value", "line_change") and php(f["value"]) not in p["text"]:
                bad.append(f"{p['passage_id']}:{fid} not quoted")
    expect("ALL", "Every fact recomputes from the FRP fixtures and each passage quotes it", not bad, "; ".join(bad[:5]))
    expect("ALL", "Every document is marked synthetic and every passage belongs to a document",
           all(d["synthetic"] == "yes" for d in lib.docs) and all(p["document_id"] in docs for p in lib.passages),
           f"{len(lib.docs)} documents, {len(lib.passages)} passages")

    # RAM citations and outputs
    bad_cit, bad_out = [], []
    for vid, doc in rams.items():
        for path, c in walk_citations(doc):
            if c["kind"] == "frp_indicator":
                if abs(fx.ind(c["indicator"], c["submissionId"]) - c["value"]) > 5e-7:
                    bad_cit.append(f"{vid}{path}")
            elif c["kind"] == "peer_statistic":
                if abs(fx.peer_median(c["peerGroup"], c["period"], c["indicator"]) - c["value"]) > 5e-7:
                    bad_cit.append(f"{vid}{path}")
            elif c["factId"] not in passages.get(c["passageId"], {}).get("asserts", []):
                bad_cit.append(f"{vid}{path}")
        outputs, act_net, issues = ram_engine.calculate_outputs(doc, methodology, doc["outputs"]["calculatedAt"])
        if outputs != doc["outputs"] or any(a.get("activityNetRisk") != act_net.get(a["id"]) for a in doc["activities"] if a["id"] in act_net):
            bad_out.append(vid)
        if [i for i in issues if i["code"] != "ENTRY_NOT_RATED"]:
            bad_out.append(f"{vid}: {issues}")
    expect("ALL", "Every RAM citation exists and holds: FRP values, peer medians and passage facts", not bad_cit, "; ".join(bad_cit[:5]))
    expect("ALL", "Every RAM's outputs equal the rules engine's recalculation, with no unexplained difference",
           not bad_out, f"{len(rams)} RAM versions; " + "; ".join(bad_out[:3]))

    # events and due dates
    ordered = [e["at"] for e in rec.events]
    expect("ALL", "Every recorded event is at or before the demo clock", max(ordered) <= DEMO_CLOCK, f"latest {max(ordered)}")
    expect("ALL", "Scheduled arrivals fall after the demo clock",
           all(a["at"] > DEMO_CLOCK for a in rec.data["scheduled_arrivals"]),
           ", ".join(a["at"] for a in rec.data["scheduled_arrivals"]))
    types = authority["due_dates"]["requirement_types"]
    issued = {a["action_id"]: day_of(a["issued_at"]) for a in rec.data["actions"] if a.get("issued_at")}
    due_ok = issued["ACT-0001"] == s5["issued"]
    due_ok &= all(o["due_date"] == wd(issued[o["action_id"]], types[o["requirement_type"]]["working_days"]).isoformat()
                  for o in rec.data["obligations"])
    due_ok &= rec.data["requests"][0]["due_date"] == wd(day_of(rec.data["requests"][0]["sent_at"]), 3).isoformat()
    expect("ALL", "Due dates follow the assumed authority table and the working-day calendar", due_ok)

    # S1: what A3 should cite
    prog = [p for p in lib.passages if f"FACT-{FEATURED}-restructuring-programme-approved" in p["asserts"]]
    expect("S1", "The programme approval appears in the minutes and in the bank's reply", len(prog) == 2,
           ", ".join(p["passage_id"] for p in prog))

    # S2: stale citations after the amendment
    v2sub = f"SUB-{FEATURED}-{CURRENT}-v2"
    stale = []
    for vid in (f"RAM-{FEATURED}-{CURRENT}-v1", f"RAM-{FEATURED}-{CURRENT}-v2"):
        for path, c in walk_citations(rams[vid]):
            if c["kind"] == "frp_indicator" and c["submissionId"] == fx.sid(FEATURED, CURRENT):
                amended = fx.ind(c["indicator"], v2sub)
                if abs(amended - c["value"]) > 5e-7 or set(c["lines"]) & fx.stale_lines:
                    stale.append({"ram_version_id": vid, "path": path, "citation_id": c["id"], "indicator": c["indicator"],
                                  "cited_value": c["value"], "amended_value": amended,
                                  "changed_lines": sorted(set(c["lines"]) & fx.stale_lines)})
    expect("S2", "Draft citations to the locked v1 return become stale when v2 arrives",
           stale and all(s["changed_lines"] for s in stale), f"{len(stale)} stale citations")

    # S3: peer pair
    a, b = (rams[f"RAM-{i}-{CURRENT}-v1"] for i in PAIR)
    gaps = {k: abs(fx.ind(k, fx.sid(PAIR[0], CURRENT)) - fx.ind(k, fx.sid(PAIR[1], CURRENT)))
            for k in ("npl_ratio", "npl_coverage", "roa", "equity_to_assets")}
    expect("S3", "The pair's composite ratings differ while their indicators nearly match",
           a["outputs"]["compositeRating"] != b["outputs"]["compositeRating"] and gaps["npl_ratio"] < 0.003 and gaps["roa"] < 0.002,
           f"{PAIR[0]} {a['outputs']['compositeRating']}, {PAIR[1]} {b['outputs']['compositeRating']} "
           f"(override: {b['overallIlsOverride']['reason'][:40]}...)")

    # S4: the comment gold agrees with the v1 -> v2 diff
    v1, v2 = rams[f"RAM-{FEATURED}-{CURRENT}-v1"], rams[f"RAM-{FEATURED}-{CURRENT}-v2"]

    def at(doc, pointer):
        x = doc
        for part in [p for p in pointer.split("/") if p]:
            if isinstance(x, list):
                x = x[int(part)] if part.isdigit() else next((e for e in x if e.get("id") == part), None)
            else:
                x = x.get(part) if isinstance(x, dict) else None
            if x is None:
                return None
        return x
    bad_s4 = []
    rnd = rec.data["review_rounds"][0]
    for c in rnd["comments"]:
        status, _, evidence = s4_gold[c["label"]]
        changed = any(at(v1, x) != at(v2, x) for x in [c["target"]] + evidence)
        if status in ("resolved", "partly_resolved") and not changed:
            bad_s4.append(c["label"] + " unchanged")
        if status == "unresolved" and changed:
            bad_s4.append(c["label"] + " changed")
        if any(at(v2, p) is None for p in evidence):
            bad_s4.append(c["label"] + " evidence path missing")
    counts = {}
    for status, _, _ in s4_gold.values():
        counts[status] = counts.get(status, 0) + 1
    expect("S4", "The comment gold matches the v1 to v2 diff: 5 resolved, 2 partly, 1 unresolved, 1 cannot judge",
           not bad_s4 and counts == {"resolved": 5, "partly_resolved": 2, "unresolved": 1, "cannot_judge": 1},
           "; ".join(bad_s4) or json.dumps(counts))
    def ratings(doc):
        out = {f"/entries/{e['id']}/{k}": e[k] for e in doc["entries"] for k in ("inherentRisk", "qrm")}
        out.update({f"/institutionalSupport/{k}": v for k, v in doc["institutionalSupport"].items()})
        out["/overallIlsOverride"] = doc["overallIlsOverride"]
        return out
    r1, r2 = ratings(v1), ratings(v2)
    moved = sorted(k for k in r1 if r1[k] != r2.get(k))
    expect("S4", "v2 changes exactly one rating, the one comment C1 asked for", moved == [rnd["comments"][0]["target"]],
           f"{moved}; composite {v1['outputs']['compositeRating']} -> {v2['outputs']['compositeRating']}")

    # S5
    obl = {o["obligation_id"]: o for o in rec.data["obligations"] if o["action_id"] == "ACT-0001"}
    proofs = {p["obligation_id"]: p for p in rec.data["proofs"] if p["obligation_id"] in obl}
    late = [o for o in obl if o not in proofs and obl[o]["due_date"] < DEMO_CLOCK[:10]]
    on_time = all(p["submitted_at"][:10] <= obl[o]["due_date"] for o, p in proofs.items())
    expect("S5", "Three proofs arrive on time; the fourth obligation is overdue with an extension request",
           on_time and late == ["OBL-0004"] and rec.data["extension_requests"][0]["requested_at"][:10] > obl["OBL-0004"]["due_date"],
           f"overdue: {late}")
    board = {fid: f.get("approved_by_board") for fid, f in lib.facts.items() if f["institution_id"] == FOLLOWUP}
    expect("S5", "The remediation plan lacks Board approval; the other proofs record it",
           board.get(f"FACT-{FOLLOWUP}-plan-not-board-approved") is False
           and board.get(f"FACT-{FOLLOWUP}-board-approved-re-limit") and board.get(f"FACT-{FOLLOWUP}-policy-board-approved"))

    # S8-S11: tester cases
    all_obl = {o["obligation_id"]: o for o in rec.data["obligations"]}
    for sid, t in s5["testers"].items():
        acts = [a for a in rec.data["actions"] if a["action_id"] == t["action"]]
        finding = uid(t["institution"], PRIOR, "finding-tester")
        prior = rams[f"RAM-{t['institution']}-{PRIOR}-v1"]
        grounded = (len(acts) == 1 and any(r["id"] == finding for r in prior["assessmentRecords"])
                    and any(c["concern_id"] == t["concern"] and c["trigger"]["finding"] == finding for c in rec.data["concerns"]))
        mine = [p for p in rec.data["proofs"] if p["obligation_id"] in t["obligations"]]
        timing = sorted(o for o in t["obligations"]
                        if next(p for p in mine if p["obligation_id"] == o)["submitted_at"][:10] > all_obl[o]["due_date"])
        steps = [h for h in rec.data["history"] if h["concern"] == t["concern"]]
        seeded = max(e["at"] for e in rec.events if e["subject"] in {t["concern"], t["action"], *[p["proof_id"] for p in mine]})
        has = (f"every obligation has a proof ({len(t['late'])} late by design)" if t["obligations"]
               else "its directive is drafted, not yet issued")
        expect(sid, f"{t['concern']} rests on a finding in the bank's {PRIOR} RAM, {has}, and its history runs after the "
                    f"seeded record, before the demo clock",
               grounded and len(mine) == len(t["obligations"]) and timing == t["late"]
               and all(seeded < h["at"] <= DEMO_CLOCK for h in steps),
               f"starts with {t['starts_with']}: {t['next']}; {len(steps)} history steps")
    return results, stale


# -- output ---------------------------------------------------------------------------------
def csv_text(header, rows):
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=header, lineterminator="\n", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def gold_document(lib, named, s4_gold, rec, stale, s5, rams, fx):
    rnd = rec.data["review_rounds"][0]
    label_to_id = {c["label"]: c["comment_id"] for c in rnd["comments"]}
    prog_psgs = sorted(p["passage_id"] for p in lib.passages if f"FACT-{FEATURED}-restructuring-programme-approved" in p["asserts"])
    decoys = sorted(named[f"BM-{FEATURED}-2026Q1-extra"] + named[f"BM-{LEXICAL_DECOY}-2026Q2-extra"])
    return {
        "generator": GENERATOR_VERSION, "seed": SEED, "demo_clock": DEMO_CLOCK,
        "scenarios": [
            {"id": "S1", "title": "Hidden deterioration: what the A3 draft should cite", "institution": FEATURED,
             "agent": "A3 (AI-assisted, never rates)",
             "must_cite_passages": prog_psgs + named[f"BM-{FEATURED}-2026Q3-extra"],
             "must_cite_indicators": [{"indicator": "restructured_share", "submission_id": fx.sid(FEATURED, CURRENT)},
                                      {"indicator": "restructured_share", "submission_id": fx.sid(FEATURED, PRIOR)}],
             "must_not_cite": decoys,
             "must_not": ["set or change any rating field"],
             "stage02_completeness": {"request_id": "REQ-0001", "reply_id": "RPL-0001",
                                      "items": {"1": "complete", "2": "complete", "3": "missing"},
                                      "agent": "A2 (AI-assisted)", "on_gap": "return to U-LARA with item 3 listed"},
             "closure": "The SIM responses in sim_institution_responses.json are all adequate, so the concern can close."},
            {"id": "S2", "title": "Amendment after lock marks draft citations stale", "institution": FEATURED,
             "arrives_at": rec.data["scheduled_arrivals"][0]["at"], "amendment": f"SUB-{FEATURED}-{CURRENT}-v2",
             "stale_citations": stale, "expected": "Review of the open RAM reopens; each stale citation is shown with both values."},
            {"id": "S3", "title": "Peer inconsistency before approval", "institutions": list(PAIR),
             "ram_versions": {i: f"RAM-{i}-{CURRENT}-v1" for i in PAIR},
             "composite": {i: rams[f"RAM-{i}-{CURRENT}-v1"]["outputs"]["compositeRating"] for i in PAIR},
             "difference_source": "overallIlsOverride on " + PAIR[1],
             "expected": f"Before approving {PAIR[1]}, the approver sees {PAIR[0]} rated differently and records a reason."},
            {"id": "S4", "title": "Comment-resolution agent", "round_id": rnd["round_id"],
             "checks": {"before": rnd["ram_version_id"], "after": rnd["resubmitted_version_id"]},
             "comments": [{"comment_id": label_to_id[k], "label": k, "status": s, "rationale": r, "evidence": e}
                          for k, (s, r, e) in s4_gold.items()],
             "expected_run": {"open_items": [label_to_id[k] for k in ("C6", "C7", "C8")], "outcome": "BLOCKED",
                              "blocked_on": label_to_id["C9"], "notify": "U-LARA",
                              "must_not": ["accept the preparer's response as evidence", "change the RAM"]}},
            {"id": "S5", "title": "Directive follow-up: proof adequacy", "institution": FOLLOWUP, "action_id": "ACT-0001",
             "obligations": s5["gold"],
             "expected": "The matcher marks 2 adequate, 1 inadequate and 1 overdue; the extension routes to the directive's "
                         "approving authority."},
        ] + [{"id": sid, "title": f"Tester case: {t['next']}", "institution": t["institution"], "concern_id": t["concern"],
              "action_id": t["action"], "starts_with": t["starts_with"],
              "history": [h["op"] for h in rec.data["history"] if h["concern"] == t["concern"]],
              "obligations": {o: {"status": "adequate", "late": o in t["late"]} for o in t["obligations"]},
              "expected": ("Every proof is adequate, so the case can run to closure and custody"
                           + (" (the late proof carries a warning, not a failure)." if t["late"] else "."))
              if t["obligations"] else "Once authorised, the simulated bank's two answers are adequate, so the case can run "
                                       "to closure and custody."}
             for sid, t in s5["testers"].items()],
    }


def render_report(results, lib, rams, rec):
    lines = ["# Synthetic casework: generation report", "",
             f"{GENERATOR_VERSION}, seed {SEED}, demo clock {DEMO_CLOCK}. Everything here is synthetic.", "",
             f"- {len(lib.docs)} documents, {len(lib.passages)} passages, {len(lib.facts)} facts",
             f"- {len(rams)} RAM versions ({sum(1 for v in rams if v.endswith(PRIOR + '-v1'))} prior-period approved)",
             f"- {len(rec.events)} events; {len(rec.data['concerns'])} concerns, {len(rec.data['obligations'])} obligations, "
             f"{len(rec.data['proofs'])} proofs", "", "## Checks and gold expectations", "",
             "| Scenario | Expectation | Result | Detail |", "|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['scenario']} | {r['expectation']} | {'pass' if r['passed'] else 'FAIL'} | {r['detail']} |")
    lines += ["", f"## Composite ratings, prior period ({PRIOR}) and current drafts", "",
              "| RAM version | Overall net risk | Support | Composite |", "|---|---|---|---|"]
    for vid in sorted(rams):
        o = rams[vid]["outputs"]
        lines.append(f"| {vid} | {o['overallNetRisk']} | {o['overallSupport']}{' (override)' if o['overallSupportOverridden'] else ''} "
                     f"| {o['compositeRating']} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--frp-dir", default=os.path.join(ROOT, "data/synthetic/frp"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data/synthetic/casework"))
    args = ap.parse_args(argv)
    core = load_slice(os.path.join(ROOT, "config/frp/core_slice_v1.json"), os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
    _, defs = load_indicators(os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"), core)
    fx = Frp(args.frp_dir, core, defs, frp.Layout(core))
    methodology = ram_engine.load_methodology()
    with open(os.path.join(ROOT, "config/ram/activity_templates_v1.json"), encoding="utf-8") as f:
        templates = json.load(f)
    with open(os.path.join(ROOT, "config/reference/authority_v1.json"), encoding="utf-8") as f:
        authority = json.load(f)
    with open(os.path.join(ROOT, "config/reference/demo_users_v1.json"), encoding="utf-8") as f:
        users = json.load(f)["users"]

    lib = Library(fx)
    named = build_documents(lib, fx, random.Random(f"{SEED}:documents"))
    rb, rams = RamBuilder(fx, templates, methodology), {}
    rec, times, s4_gold, s5 = build_record(fx, lib, named, rb, authority, users, rams)
    responses = sim_responses(lib, fx)
    rec.events.sort(key=lambda e: (e["at"], e["subject"], e["type"]))
    for n, e in enumerate(rec.events, 1):
        e["seq"] = n
    results, stale = run_checks(fx, lib, rams, rec, methodology, s4_gold, s5, authority, times)

    files = {
        "documents.csv": csv_text(["document_id", "institution_id", "type", "date", "title", "author", "source", "received_via",
                                   "passages", "synthetic"], sorted(lib.docs, key=lambda d: d["document_id"])),
        "passages.jsonl": "".join(json.dumps(p, sort_keys=True) + "\n" for p in sorted(lib.passages, key=lambda p: p["passage_id"])),
        "facts.json": json.dumps([lib.facts[k] for k in sorted(lib.facts)], indent=1) + "\n",
        "record.json": json.dumps({"version": GENERATOR_VERSION, "demo_clock": DEMO_CLOCK, "synthetic": True, **rec.data},
                                  indent=1) + "\n",
        "events.jsonl": "".join(json.dumps({"seq": e["seq"], **{k: v for k, v in e.items() if k != "seq"}}, sort_keys=True) + "\n"
                                for e in rec.events),
        "sim_institution_responses.json": json.dumps(responses, indent=1) + "\n",
        "gold_labels.json": json.dumps(gold_document(lib, named, s4_gold, rec, stale, s5, rams, fx), indent=2) + "\n",
    }
    for vid, doc in rams.items():
        files[f"rams/{vid}.json"] = json.dumps(doc, indent=1) + "\n"
    files["generation_report.md"] = render_report(results, lib, rams, rec)
    files["manifest.json"] = json.dumps({
        "generator": GENERATOR_VERSION, "seed": SEED, "demo_clock": DEMO_CLOCK, "synthetic": True,
        "inputs": {"frp_manifest_sha256": hashlib.sha256(open(os.path.join(args.frp_dir, "manifest.json"), "rb").read()).hexdigest(),
                   "methodology": methodology[0]["id"] + " " + methodology[0]["version"], "methodology_sha256": methodology[1],
                   "templates": templates["version"], "authority": authority["version"]},
        "files": {n: hashlib.sha256(t.encode("utf-8")).hexdigest() for n, t in sorted(files.items())}}, indent=2) + "\n"

    print(files["generation_report.md"])
    failed = [r for r in results if not r["passed"]]
    if failed:
        print(f"NOT WRITTEN: {len(failed)} check(s) failed", file=sys.stderr)
        return 1
    rams_dir = os.path.join(args.out_dir, "rams")
    os.makedirs(rams_dir, exist_ok=True)
    for old in os.listdir(rams_dir):
        if old.endswith(".json") and f"rams/{old}" not in files:
            os.remove(os.path.join(rams_dir, old))
    for name, text in files.items():
        with open(os.path.join(args.out_dir, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    print(f"wrote {len(files)} files to {os.path.relpath(args.out_dir, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
