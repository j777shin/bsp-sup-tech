"""Generate synthetic FRP returns for 20 fictional banks on the core FRP slice.

    python3 tools/synthetic/generate_frp.py

Every figure is synthetic. Returns are built top-down so each one satisfies the slice's
sum rules, ties and bounds by construction; then they go through validation, locking
and, for planted scenarios, rejection or an amendment after lock. The generator
recomputes indicators and signals and stops without writing if any gold label fails.
Standard library only; the same seed gives byte-identical files.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools", "frp_core"))
from frp_core import (evaluate_indicator, evaluate_signals, load_indicators, load_slice,  # noqa: E402
                      quarter_shift, read_json)

GENERATOR_VERSION = "frp-synthetic-0.1.0"
SEED = 20261215
SIM_START, OUT_START, OUT_END = "2024Q1", "2024Q4", "2026Q3"
TZ = "+08:00"
LOCK_WORKING_DAYS = 15  # assumption: SID locks a period 15 working days after the FRP due date

# Resident sectors of SCH 11A in printed order, then non-resident lines.
SECTORS = ["gov", "agri", "micro", "sme", "cts", "corp", "housing", "personal", "other_ind"]
NONRES = ["nr_gov", "nr_pse", "nr_corp", "nr_ind"]
RISK_WEIGHT = {"agri": 1.5, "micro": 2.0, "sme": 1.5, "personal": 1.3}

# Plausible ranges chosen for the prototype; not calibrated to BSP statistics.
PEERS = {
    "UKB": {"label": "Universal and commercial banks", "name": "Universal Bank", "assets": (4e11, 2.5e12),
            "growth": 0.020, "loan_share": (0.55, 0.62), "npl": (0.020, 0.032), "restr": (0.010, 0.020),
            "cov": (1.00, 1.40), "nim": (0.035, 0.045), "cof": (0.012, 0.018), "fee": (0.010, 0.014),
            "cti": (0.52, 0.60), "eq": (0.115, 0.135), "nonres": 0.018, "sd": 0.7,
            "sectors": [0.04, 0.02, 0.005, 0.08, 0.01, 0.65, 0.09, 0.09, 0.015],
            "bs": {"cash": 0.012, "hft": 0.03, "afs": 0.12, "htm": 0.08, "ibl": 0.02, "ra": 0.005,
                   "premises": 0.012, "ropa": 0.003, "bills": 0.04, "bonds": 0.02, "subdebt": 0.01}},
    "TB": {"label": "Thrift banks", "name": "Thrift Bank", "assets": (2e10, 1.5e11),
           "growth": 0.025, "loan_share": (0.60, 0.68), "npl": (0.038, 0.052), "restr": (0.015, 0.025),
           "cov": (0.85, 1.10), "nim": (0.050, 0.060), "cof": (0.016, 0.022), "fee": (0.008, 0.011),
           "cti": (0.60, 0.68), "eq": (0.120, 0.145), "nonres": 0.0, "sd": 1.0,
           "sectors": [0.01, 0.02, 0.03, 0.20, 0.04, 0.17, 0.22, 0.28, 0.03],
           "bs": {"cash": 0.015, "hft": 0.005, "afs": 0.08, "htm": 0.06, "ibl": 0.02, "ra": 0.0,
                  "premises": 0.02, "ropa": 0.012, "bills": 0.03, "bonds": 0.0, "subdebt": 0.005}},
    "RCB": {"label": "Rural and cooperative banks", "name": "Rural Bank", "assets": (1e9, 8e9),
            "growth": 0.020, "loan_share": (0.60, 0.70), "npl": (0.060, 0.085), "restr": (0.020, 0.035),
            "cov": (0.60, 0.85), "nim": (0.070, 0.085), "cof": (0.012, 0.018), "fee": (0.006, 0.009),
            "cti": (0.66, 0.74), "eq": (0.140, 0.170), "nonres": 0.0, "sd": 1.0,
            "sectors": [0.01, 0.30, 0.18, 0.20, 0.01, 0.05, 0.08, 0.15, 0.02],
            "bs": {"cash": 0.02, "hft": 0.0, "afs": 0.04, "htm": 0.05, "ibl": 0.01, "ra": 0.0,
                   "premises": 0.03, "ropa": 0.025, "bills": 0.02, "bonds": 0.0, "subdebt": 0.0}},
}
GROUP_OF = {**{i: "UKB" for i in range(1, 5)}, **{i: "TB" for i in range(5, 13)}, **{i: "RCB" for i in range(13, 21)}}

FEATURED, PEER_PAIR, REJECTED, CONTROL = "INS-0007", ("INS-0002", "INS-0003"), "INS-0015", "INS-0010"
# S1: restructured share at the featured bank (decimal of gross loans). 2025Q4 stays inside the
# peer spread and each later step stays under the 1.5-point sharp-change step, so only the
# persistent peer-outlier rule fires, first in 2026Q3.
S1_RESTRUCTURED = {"2025Q4": 0.021, "2026Q1": 0.034, "2026Q2": 0.047, "2026Q3": 0.060}
S1_SECTOR_MULT = {"sme": 3.0, "personal": 2.0}
S2_SHIFT_TO_NPL = 0.4      # share of restructured loans reclassified as non-performing in the amendment
S2_COVERAGE = 0.75
S2_AMENDED_AT = "2026-12-16T10:30:00" + TZ
S2_RELOCKED_AT = "2026-12-16T16:00:00" + TZ
S6_PERIOD = "2026Q2"


# -- calendar ------------------------------------------------------------------------
def quarter_end(period):
    y, q = int(period[:4]), int(period[5])
    return dt.date(y + (q == 4), 1, 1) - dt.timedelta(days=1) if q == 4 else dt.date(y, 3 * q + 1, 1) - dt.timedelta(days=1)


def next_working_day(d):
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def add_working_days(d, n):
    step = 1 if n >= 0 else -1
    for _ in range(abs(n)):
        d += dt.timedelta(days=step)
        while d.weekday() >= 5:
            d += dt.timedelta(days=step)
    return d


def due_date(period):
    """FRP release: the 15th of the second month after quarter-end, moved to the next working day."""
    end = quarter_end(period)
    m = end.month + 2
    return next_working_day(dt.date(end.year + (m > 12), (m - 1) % 12 + 1, 15))


def periods(start, end):
    out, p = [], start
    while p <= end:
        out.append(p)
        p = quarter_shift(p, 1)
    return out


# -- slice structure -----------------------------------------------------------------
class Layout:
    """Named handles on the slice lines the generator fills."""

    def __init__(self, core):
        self.core = core
        res, nonres = core.rules["S11A.140150000000100000"]["terms"], core.rules["S11A.140150000000200000"]["terms"]
        self.sector_line = dict(zip(SECTORS, [i for _, i in res]))
        self.sector_line.update(zip(NONRES, [i for _, i in nonres]))
        self.leaves = {k: self._leaves(lid) for k, lid in self.sector_line.items()}

    def _leaves(self, lid):
        if lid not in self.core.rules:
            return [lid]
        out = []
        for _, child in self.core.rules[lid]["terms"]:
            out += self._leaves(child)
        return out

    @staticmethod
    def other(schedule, lid):
        """The same counterparty line in SCH 11B (restructured) or 11C (allowance)."""
        code = lid.split(".")[1]
        return f"{schedule}.{'140151' if schedule == 'S11B' else '165150'}{code[6:]}"


def bs(code):
    return "BS." + code.ljust(18, "0")


def is_(code):
    return "IS." + code.ljust(18, "0")


# -- profiles and state --------------------------------------------------------------
def draw(rng, rng_pair):
    lo, hi = rng_pair
    return lo + (hi - lo) * rng.random()


def make_profile(inst, group, rng, layout):
    p = PEERS[group]
    w = [s * math.exp(rng.gauss(0, 0.15)) for s in p["sectors"]]
    total = sum(w)
    prof = {
        "institution": inst, "group": group, "assets0": math.exp(draw(rng, tuple(map(math.log, p["assets"])))),
        "growth": p["growth"] + rng.gauss(0, 0.004), "loan_share": draw(rng, p["loan_share"]),
        "npl": draw(rng, p["npl"]), "restr": draw(rng, p["restr"]), "cov": draw(rng, p["cov"]),
        "nim": draw(rng, p["nim"]), "cof": draw(rng, p["cof"]), "fee": draw(rng, p["fee"]),
        "cti": draw(rng, p["cti"]), "eq": draw(rng, p["eq"]), "sd": p["sd"],
        "sectors": dict(zip(SECTORS, [x / total for x in w])), "nonres": p["nonres"], "bs": dict(p["bs"]),
        "deposit_mix": {"215050": 0.18, "215100": 0.45, "215200": 0.02, "215150": 0.32, "215250": 0.03} if group != "RCB"
        else {"215050": 0.08, "215100": 0.62, "215200": 0.0, "215150": 0.30, "215250": 0.0},
    }
    prof["sub"] = {}
    for k, leaves in layout.leaves.items():
        g = [rng.gammavariate(2.0, 1.0) for _ in leaves]
        prof["sub"][k] = {leaf: x / sum(g) for leaf, x in zip(leaves, g)}
    return prof


def simulate_state(prof, rng):
    """Latent quarterly paths from SIM_START to OUT_END. All randomness is drawn here."""
    noise = prof["sd"]
    states, a = {}, prof["assets0"]
    npl, restr = prof["npl"], prof["restr"]
    for p in periods(SIM_START, OUT_END):
        if p != SIM_START:
            a *= 1 + prof["growth"] + rng.gauss(0, 0.005 * noise)
        npl = max(0.005, prof["npl"] + 0.7 * (npl - prof["npl"]) + rng.gauss(0, 0.0012 * noise))
        restr = max(0.002, prof["restr"] + 0.7 * (restr - prof["restr"]) + rng.gauss(0, 0.0008 * noise))
        w = {s: v * math.exp(rng.gauss(0, 0.03 * noise)) for s, v in prof["sectors"].items()}
        tw = sum(w.values())
        states[p] = {
            "assets": a, "loan_share": prof["loan_share"] + rng.gauss(0, 0.004 * noise),
            "npl": npl, "restr": restr, "cov": prof["cov"] + rng.gauss(0, 0.02 * noise),
            "sectors": {s: v / tw for s, v in w.items()}, "restr_mult": {},
            "nim": prof["nim"] * (1 + rng.gauss(0, 0.02 * noise)), "fee": prof["fee"] * (1 + rng.gauss(0, 0.05 * noise)),
            "cti": prof["cti"] + rng.gauss(0, 0.01 * noise), "trading": rng.gauss(0, 1) * noise,
            "oci": rng.gauss(0, 0.002) * noise,
        }
    return states


# -- one return ----------------------------------------------------------------------
class BankBook:
    """Carries equity and year-to-date income across quarters for one bank."""

    def __init__(self, prof):
        e0 = prof["eq"] * prof["assets0"]
        self.equity = {"305050": 0.50 * e0, "305100": 0.05 * e0 if prof["group"] == "UKB" else 0.0, "305150": 0.0,
                       "305200": 0.12 * e0, "315050": 0.03 * e0}
        self.re_free = e0 - sum(self.equity.values())
        self.ytd = {}
        self.year = None
        self.last_q4_profit = None


def build_return(layout, prof, st, period, book, commit=True):
    """Complete values for one bank-quarter. With commit=False, book is not advanced."""
    core, I = layout.core, {}

    def put(lid, v):
        I[lid] = int(round(v))

    A, q = st["assets"], int(period[5])
    T_target = A * st["loan_share"]
    res_total = T_target * (1 - prof["nonres"])
    amounts = {s: res_total * st["sectors"][s] for s in SECTORS}
    nr_split = {"nr_gov": 0.05, "nr_pse": 0.05, "nr_corp": 0.75, "nr_ind": 0.15}
    amounts.update({k: T_target * prof["nonres"] * v for k, v in nr_split.items()})
    for k, amt in amounts.items():
        for leaf, share in prof["sub"][k].items():
            put(leaf, amt * share)
    part = core.evaluate(I)
    T = part["S11A.140150000000000000"]
    gross = {k: part[lid] for k, lid in layout.sector_line.items()}

    # Status (SCH 11D) and the SCH 11A memo lines.
    npl_total = round(st["npl"] * T)
    itl = round(0.2 * npl_total)
    pd = round(0.6 * st["npl"] * T)
    put("S11D.140150018515600000", npl_total - itl)
    put("S11D.140150018520600000", itl)
    put("S11D.140150018510600000", pd)
    put("S11D.140150018505600000", T - pd - npl_total)
    put("S11A.140150018512600000", npl_total)
    put("S11A.140150013505640000", gross["housing"] + 0.3 * gross["cts"])
    put("S11A.140150013510640000", 0.15 * gross["corp"])
    put("S11A.140150013515640000", 0.05 * gross["agri"])

    # Restructured (SCH 11B) and allowance (SCH 11C) by counterparty.
    def spread(total, weight):
        base = sum(gross[k] * weight(k) for k in gross)
        return {k: total * gross[k] * weight(k) / base if base else 0 for k in gross}

    for k, v in spread(st["restr"] * T, lambda k: st["restr_mult"].get(k, 1.0)).items():
        put(Layout.other("S11B", layout.sector_line[k]), v)
    for k, v in spread(st["cov"] * npl_total, lambda k: RISK_WEIGHT.get(k, 1.0)).items():
        put(Layout.other("S11C", layout.sector_line[k]), v)
    allowance = core.evaluate(I)["S11C.165150000000000000"]
    put("BS.165150000000000000", allowance)
    put("S11A.140150019000600000", allowance)
    put("BS.140150000000000000", T)

    # Other assets, as shares of the target balance sheet.
    b = prof["bs"]
    current = T - pd - npl_total
    assets = {"105050": b["cash"] * A, "105100": 0.002 * A, "105150": 0.07 * A, "105200": 0.03 * A,
              "110000": b["hft"] * A, "195200": b["afs"] * A, "195250": b["htm"] * A, "140050": 0,
              "140100": b["ibl"] * A, "165100": 0.001 * b["ibl"] * A, "140200": b["ra"] * A, "165180": 0,
              "170350": 0.002 * T, "175150": 0.01 * current, "195452": 0.006 * A, "195500500": b["premises"] * A,
              "195501": b["ropa"] * A, "155050": 0.003 * A, "195551": 0.01 * A}
    for k, v in assets.items():
        put(bs(k), v)
    v = core.evaluate(I)
    A_actual = v["BS.100000000000000000"]
    other_liab = {"220050": 0.01, "220100": b["bills"], "295201500": b["bonds"], "295202": b["subdebt"],
                  "225200": 0.002, "230500": 0.001, "230600": 0.004}
    borrowings = sum(other_liab[k] for k in ("220050", "220100", "295201500", "295202")) * A_actual
    dep_est = A_actual * (1 - prof["eq"] - sum(other_liab.values()) - 0.015)

    # Income: one quarter's flow, added to year to date.
    year = period[:4]
    ytd = book.ytd if book.year == year else {}
    earning = sum(v[bs(k)] for k in ("105150", "105200", "110000", "195200", "195250", "195400"))
    nii = st["nim"] * earning / 4
    int_exp = prof["cof"] * (dep_est + borrowings) / 4
    nonii = st["fee"] * A_actual / 4
    trading = 0.08 * nonii * st["trading"] if prof["group"] == "UKB" else 0.0
    flows = {"505050": nii + int_exp, "605100": int_exp, "605150": 0.0,
             "510050": 0.03 * nonii, "510100": 0.60 * nonii, "510150": trading, "510200": 0.0,
             "510250": 0.04 * nonii if prof["group"] != "RCB" else 0.0, "510300": 0.05 * nonii, "510350": 0.0,
             "510400": 0.01 * nonii}
    flows["510450"] = nonii - sum(flows[k] for k in ("510050", "510100", "510250", "510300", "510400"))
    opex = st["cti"] * (nii + nonii + trading)
    flows.update({"610050": 0.40 * opex, "610100": 0.12 * opex, "610130": 0.05 * opex, "610150": 0.30 * opex,
                  "610200": 0.10 * opex, "610250": 0.0, "610300": 0.03 * opex,
                  "700050": 0.2 * st["npl"] * T / 4, "700100": 0.002 * T / 4,
                  "700150": 0.001 * T / 4, "805000": 0.0, "810000": 0.0})
    new_ytd = {k: ytd.get(k, 0.0) + f for k, f in flows.items()}
    for k, f in new_ytd.items():
        put(is_(k), f)
    put(is_("615000"), 0)
    put(is_("615000"), max(0, 0.25 * core.evaluate(I)["IS.910000000000000000"]))
    profit = core.evaluate(I)["IS.920000000000000000"]

    # Equity: retained earnings roll at the first quarter of each year (60% retained).
    re_free = book.re_free
    if book.year is not None and book.year != year and book.last_q4_profit is not None:
        re_free += 0.6 * book.last_q4_profit
    for k, amt in book.equity.items():
        put(bs(k), amt)
    put(bs("315100"), re_free)
    put(bs("315150"), profit)
    put(bs("320000"), st["oci"] * A_actual)
    equity = core.evaluate(I)["BS.300000000000000000"]

    for k, share in other_liab.items():
        put(bs(k), share * A_actual)
    fixed_liab = sum(I[bs(k)] for k in other_liab)
    deposits = A_actual - equity - fixed_liab - round(0.015 * A_actual)
    mix = sorted(prof["deposit_mix"].items(), key=lambda kv: kv[1])  # the largest line takes the rounding
    running = 0
    for k, share in mix[:-1]:
        put(bs(k), deposits * share)
        running += I[bs(k)]
    put(bs(mix[-1][0]), deposits - running)
    v = core.evaluate(I)
    put(bs("230800"), v["BS.100000000000000000"] - v["BS.900000000000000000"])
    values = core.evaluate(I)

    if commit:
        if book.year != year:
            book.re_free = re_free
        book.ytd, book.year = new_ytd, year
        if q == 4:
            book.last_q4_profit = profit
    return values


def amend_reclassify(core, v1, shift_share, coverage):
    """S2 amendment: reclassify a share of restructured loans from current to non-performing.

    Only what the reclassification touches changes: loan status, the NPL memo, allowances,
    provisions, tax, profit and the deferred tax asset. Deposits and other liabilities are
    untouched; the balance sheet still ties because the tax saving is booked as a deferred
    tax asset."""
    I = {k: x for k, x in v1.items() if k in core.inputs}
    moved = round(shift_share * v1["S11B.140151000000000000"])
    I["S11D.140150018505600000"] -= moved
    I["S11D.140150018515600000"] += moved
    npl = I["S11A.140150018512600000"] = v1["S11A.140150018512600000"] + moved
    target = round(coverage * npl)
    old = v1["S11C.165150000000000000"]
    leaves = [k for k in core.inputs if k.startswith("S11C.")]
    running = 0
    for k in leaves[:-1]:
        I[k] = round(v1[k] * target / old)
        running += I[k]
    I[leaves[-1]] = target - running
    extra = target - old
    I["BS.165150000000000000"] = I["S11A.140150019000600000"] = target
    I["IS.700050000000000000"] += extra
    tax_v1 = I["IS.615000000000000000"]
    I["IS.615000000000000000"] = 0
    I["IS.615000000000000000"] = round(max(0, 0.25 * core.evaluate(I)["IS.910000000000000000"]))
    I["BS.155050000000000000"] += tax_v1 - I["IS.615000000000000000"]
    I["BS.315150000000000000"] = core.evaluate(I)["IS.920000000000000000"]
    return core.evaluate(I)


# -- the run -------------------------------------------------------------------------
def institution_list():
    letters = "ABCDEFGHIJKLMNOPQRST"
    out = []
    for n in range(1, 21):
        group = GROUP_OF[n]
        inst = f"INS-{n:04d}"
        scenario = {FEATURED: "S1 hidden deterioration; S2 amendment after lock", PEER_PAIR[0]: "S3 peer pair",
                    PEER_PAIR[1]: "S3 peer pair", REJECTED: "S6 rejected return", CONTROL: "S7 control bank"}.get(inst, "")
        out.append({"institution_id": inst, "name": f"{PEERS[group]['name']} {letters[n - 1]}", "type": group,
                    "peer_group": group, "peer_group_label": PEERS[group]["label"], "scenario": scenario,
                    "synthetic": "yes"})
    return out


def stamp(day, rng, start_hour=9, end_hour=17):
    minutes = rng.randrange(start_hour * 60, end_hour * 60)
    return f"{day.isoformat()}T{minutes // 60:02d}:{minutes % 60:02d}:00{TZ}"


def generate(core, seed=SEED):
    layout = Layout(core)
    insts = institution_list()
    out_periods = periods(OUT_START, OUT_END)
    period_rows = [{"period": p, "quarter_end": quarter_end(p).isoformat(), "due_date": due_date(p).isoformat(),
                    "lock_date": add_working_days(due_date(p), LOCK_WORKING_DAYS).isoformat()} for p in out_periods]
    lock_of = {r["period"]: r["lock_date"] for r in period_rows}
    submissions, values_of = [], {}

    for inst in insts:
        iid, group = inst["institution_id"], inst["type"]
        path_seed = PEER_PAIR[0] if iid == PEER_PAIR[1] else iid  # the S3 pair shares its latent paths
        prof = make_profile(iid, group, random.Random(f"{seed}:profile:{path_seed}"), layout)
        if iid == PEER_PAIR[1]:  # same business model, slightly bigger, a little weaker on credit
            prof["assets0"] *= 1.05
            prof["npl"] += 0.0015
            prof["cov"] -= 0.03
            prof["nim"] *= 0.98
        if iid in (CONTROL, FEATURED) or iid in PEER_PAIR:
            prof["sd"] *= 0.3
        if iid == FEATURED:
            prof["restr"] = 0.019
        if iid == CONTROL:
            p = PEERS[group]
            for k in ("npl", "restr", "cov", "nim", "cti", "fee", "loan_share", "eq"):
                prof[k] = sum(p[k]) / 2
            prof["growth"] = p["growth"]
        states = simulate_state(prof, random.Random(f"{seed}:state:{path_seed}"))
        if iid == FEATURED:
            for p, r in S1_RESTRUCTURED.items():
                states[p]["restr"] = r
                states[p]["restr_mult"] = dict(S1_SECTOR_MULT)
            for n, p in enumerate(periods("2025Q3", OUT_END)):
                states[p]["cov"] = prof["cov"] - 0.03 * n
        book, tstamp = BankBook(prof), random.Random(f"{seed}:times:{iid}")
        for p in periods(SIM_START, OUT_END):
            vals = build_return(layout, prof, states[p], p, book)
            if p < OUT_START:
                continue
            due = due_date(p)
            sub_day = add_working_days(due, -tstamp.randrange(0, 5))
            base = {"institution_id": iid, "period": p}
            if iid == REJECTED and p == S6_PERIOD:
                bad = dict(vals)
                leaf = layout.leaves["agri"][0]
                inputs = {k: x for k, x in vals.items() if k in core.inputs}
                inputs[leaf] += round(0.02 * vals["S11A.140150000000000000"])  # a sector line keyed twice
                bad = core.evaluate(inputs)
                s1 = stamp(sub_day, tstamp)
                submissions.append({**base, "version": 1, "submitted_at": s1, "status": "rejected", "locked_at": "",
                                    "supersedes": "", "note": "Rejected at validation: SCH 11A total does not tie to the balance sheet"})
                values_of[(iid, p, 1)] = bad
                sub_day = add_working_days(sub_day, 2)
                submissions.append({**base, "version": 2, "submitted_at": stamp(sub_day, tstamp), "status": "accepted",
                                    "locked_at": f"{lock_of[p]}T16:00:00{TZ}", "supersedes": f"SUB-{iid}-{p}-v1",
                                    "note": "Corrected resubmission"})
                values_of[(iid, p, 2)] = vals
                continue
            submissions.append({**base, "version": 1, "submitted_at": stamp(sub_day, tstamp), "status": "accepted",
                                "locked_at": f"{lock_of[p]}T16:00:00{TZ}", "supersedes": "", "note": ""})
            values_of[(iid, p, 1)] = vals
        if iid == FEATURED:
            values_of[(iid, OUT_END, 2)] = amend_reclassify(core, values_of[(iid, OUT_END, 1)], S2_SHIFT_TO_NPL, S2_COVERAGE)
            submissions.append({"institution_id": iid, "period": OUT_END, "version": 2, "submitted_at": S2_AMENDED_AT,
                                "status": "accepted", "locked_at": S2_RELOCKED_AT, "supersedes": f"SUB-{iid}-{OUT_END}-v1",
                                "note": "Amendment after lock: restructured loans reclassified as non-performing"})

    for s in submissions:
        s["submission_id"] = f"SUB-{s['institution_id']}-{s['period']}-v{s['version']}"
    submissions.sort(key=lambda s: (s["institution_id"], s["period"], s["version"]))
    return insts, period_rows, submissions, values_of


# -- views, indicators, gold -----------------------------------------------------------
def view(submissions, which):
    """Accepted submission per bank-period: 'locked' is the version first locked; 'latest' the newest accepted."""
    chosen = {}
    for s in submissions:
        if s["status"] != "accepted":
            continue
        key = (s["institution_id"], s["period"])
        if which == "latest" or key not in chosen:
            chosen[key] = s
    return chosen


def indicator_panel(defs, submissions, values_of, which):
    chosen = view(submissions, which)
    series = {}
    for (iid, p), s in chosen.items():
        series.setdefault(iid, {})[p] = values_of[(iid, p, s["version"])]
    panel = {}
    for iid, ser in series.items():
        panel[iid] = {p: {d["id"]: evaluate_indicator(d, ser, p)[0] for d in defs} for p in ser}
    return panel


def check_gold(core, defs, ind_spec, insts, submissions, values_of):
    peer = {i["institution_id"]: i["peer_group"] for i in insts}
    panels = {w: indicator_panel(defs, submissions, values_of, w) for w in ("locked", "latest")}
    signals = {w: evaluate_signals(defs, ind_spec["signal_rules"], panels[w], peer) for w in panels}
    has = lambda w, **kw: [s for s in signals[w] if all(s[k] == v for k, v in kw.items())]
    results = []

    def expect(sid, text, ok, detail=""):
        results.append({"scenario": sid, "expectation": text, "passed": bool(ok), "detail": detail})

    # Validation: accepted returns pass every check; the rejected one fails the SCH 11A tie.
    for s in submissions:
        fails = core.check(values_of[(s["institution_id"], s["period"], s["version"])])
        s["validation_failures"] = fails
        if s["status"] == "accepted" and fails:
            expect("ALL", f"{s['submission_id']} passes validation", False, "; ".join(fails[:3]))
    expect("ALL", "every accepted submission passes every rule, tie, bound and sign check",
           all(not s["validation_failures"] for s in submissions if s["status"] == "accepted"))

    f1 = has("locked", institution=FEATURED, indicator="restructured_share", rule="peer_outlier_persistent")
    expect("S1", f"{FEATURED} restructured-loan share is a persistent peer outlier first in {OUT_END} (locked view)",
           f1 and f1[0]["period"] == OUT_END, ", ".join(s["period"] for s in f1))
    early = [s for s in signals["locked"] if s["institution"] == FEATURED and s["period"] < OUT_END]
    expect("S1", f"{FEATURED} raises no signal before {OUT_END}", not early,
           "; ".join(f"{s['period']} {s['indicator']} {s['rule']}" for s in early))
    npl = has("locked", institution=FEATURED, indicator="npl_ratio")
    expect("S1", f"{FEATURED} NPL ratio raises no signal in the locked view", not npl)

    v1, v2 = values_of[(FEATURED, OUT_END, 1)], values_of[(FEATURED, OUT_END, 2)]
    changed = sorted(k for k in v1 if v1[k] != v2[k])
    expect("S2", f"{FEATURED} {OUT_END} v2 is accepted after the period lock",
           any(s["submission_id"] == f"SUB-{FEATURED}-{OUT_END}-v2" for s in submissions))
    s2 = has("latest", institution=FEATURED, period=OUT_END, indicator="npl_ratio", rule="sharp_quarterly_change")
    expect("S2", f"the amendment makes the NPL ratio jump (sharp-change signal in the latest view, {OUT_END})", s2)
    expect("S2", "the amendment changes the NPL, allowance and profit lines", all(
        k in changed for k in ("S11A.140150018512600000", "BS.165150000000000000", "IS.920000000000000000")),
           f"{len(changed)} lines changed")

    pair = [panels["locked"][i][OUT_END] for i in PEER_PAIR]
    tol = {"npl_ratio": 0.005, "restructured_share": 0.005, "npl_coverage": 0.05, "roa": 0.002, "equity_to_assets": 0.01}
    gaps = {k: abs(pair[0][k] - pair[1][k]) for k in tol}
    expect("S3", f"{PEER_PAIR[0]} and {PEER_PAIR[1]} have near-identical indicators in {OUT_END}",
           all(gaps[k] <= tol[k] for k in tol), ", ".join(f"{k} gap {gaps[k]:.4f}" for k in tol))

    rej = [s for s in submissions if s["institution_id"] == REJECTED and s["period"] == S6_PERIOD]
    expect("S6", f"{REJECTED} {S6_PERIOD} v1 is rejected for the SCH 11A tie and v2 is accepted",
           len(rej) == 2 and rej[0]["status"] == "rejected"
           and any("S11A.140150000000000000 = BS.140150000000000000" in f for f in rej[0]["validation_failures"])
           and rej[1]["status"] == "accepted" and not rej[1]["validation_failures"],
           "; ".join(rej[0]["validation_failures"][:2]) if rej else "")

    ctrl = [s for w in signals for s in signals[w] if s["institution"] == CONTROL]
    expect("S7", f"{CONTROL} raises no signal in any quarter or view", not ctrl,
           "; ".join(f"{s['period']} {s['indicator']} {s['rule']}" for s in ctrl[:5]))
    return results, panels, signals, changed


# -- output --------------------------------------------------------------------------
def csv_text(header, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    for r in rows:
        w.writerow([r.get(h, "") if isinstance(r, dict) else r[i] for i, h in enumerate(header)])
    return buf.getvalue()


def gold_document(results, signals, changed, core):
    sig = lambda w, iid: [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in s.items()}
                          for s in signals[w] if s["institution"] == iid]
    return {
        "generator": GENERATOR_VERSION, "seed": SEED,
        "scenarios": [
            {"id": "S1", "title": "Hidden credit deterioration", "institution": FEATURED,
             "planted": "Restructured loans rise for four quarters (SME and personal loans) while the NPL ratio stays flat; coverage drifts down.",
             "expected_signals_locked_view": sig("locked", FEATURED)},
            {"id": "S2", "title": "Amendment after lock", "institution": FEATURED, "period": OUT_END,
             "planted": f"v2 reclassifies {S2_SHIFT_TO_NPL:.0%} of restructured loans as non-performing after the period lock.",
             "superseded_submission": f"SUB-{FEATURED}-{OUT_END}-v1", "amendment": f"SUB-{FEATURED}-{OUT_END}-v2",
             "stale_lines": changed, "expected_signals_latest_view": [s for s in sig("latest", FEATURED) if s["period"] == OUT_END]},
            {"id": "S3", "title": "Peer inconsistency", "institutions": list(PEER_PAIR),
             "planted": "Two universal banks share latent paths, so their indicators nearly match; the RAM layer will give them different prior composites."},
            {"id": "S4", "title": "Review loop", "status": "supervisory-record layer, not generated yet"},
            {"id": "S5", "title": "Follow-up on obligations", "status": "supervisory-record layer, not generated yet"},
            {"id": "S6", "title": "Rejected return", "institution": REJECTED, "period": S6_PERIOD,
             "planted": "v1 counts one agricultural loan line twice, so SCH 11A no longer ties to the balance sheet; v2 corrects it.",
             "rejected_submission": f"SUB-{REJECTED}-{S6_PERIOD}-v1", "expected_failure": "tie S11A.140150000000000000 = BS.140150000000000000"},
            {"id": "S7", "title": "Control bank", "institution": CONTROL, "planted": "Peer-median profile with low noise.",
             "expected_signals": []},
        ],
        "checks": results,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data/synthetic/frp"))
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args(argv)
    spec_path, ind_path = os.path.join(ROOT, "config/frp/core_slice_v1.json"), os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json")
    core = load_slice(spec_path, os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
    ind_spec, defs = load_indicators(ind_path, core)

    insts, period_rows, submissions, values_of = generate(core, args.seed)
    results, panels, signals, changed = check_gold(core, defs, ind_spec, insts, submissions, values_of)

    files = {
        "institutions.csv": csv_text(["institution_id", "name", "type", "peer_group", "peer_group_label", "scenario", "synthetic"], insts),
        "periods.csv": csv_text(["period", "quarter_end", "due_date", "lock_date"], period_rows),
        "submissions.csv": csv_text(["submission_id", "institution_id", "period", "version", "submitted_at", "status",
                                     "locked_at", "supersedes", "note"], submissions),
        "validation_results.csv": csv_text(["submission_id", "result", "failed_checks", "failures"],
                                           [{"submission_id": s["submission_id"], "result": "failed" if s["validation_failures"] else "passed",
                                             "failed_checks": len(s["validation_failures"]), "failures": " | ".join(s["validation_failures"])}
                                            for s in submissions]),
        "return_values.csv": csv_text(["submission_id", "line_id", "value"],
                                      [(s["submission_id"], lid, values_of[(s["institution_id"], s["period"], s["version"])][lid])
                                       for s in submissions for lid in core.lines]),
        "gold_labels.json": json.dumps(gold_document(results, signals, changed, core), indent=2) + "\n",
    }
    report = render_report(insts, submissions, panels, signals, results, defs)
    files["generation_report.md"] = report
    manifest = {"generator": GENERATOR_VERSION, "seed": args.seed, "slice": core.spec["version"],
                "indicators": ind_spec["version"], "periods": [OUT_START, OUT_END], "institutions": len(insts),
                "submissions": len(submissions), "synthetic": True,
                "files": {n: hashlib.sha256(t.encode("utf-8")).hexdigest() for n, t in sorted(files.items())}}
    files["manifest.json"] = json.dumps(manifest, indent=2) + "\n"

    failed = [r for r in results if not r["passed"]]
    print(report)
    if failed:
        print(f"NOT WRITTEN: {len(failed)} gold expectation(s) failed", file=sys.stderr)
        return 1
    os.makedirs(args.out_dir, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(args.out_dir, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)
    print(f"wrote {len(files)} files to {os.path.relpath(args.out_dir, ROOT)}")
    return 0


def render_report(insts, submissions, panels, signals, results, defs):
    lines = ["# Synthetic FRP returns: generation report", "",
             f"{GENERATOR_VERSION}, seed {SEED}. {len(insts)} fictional banks, {OUT_START} to {OUT_END}, "
             f"{len(submissions)} submissions. Every figure is synthetic.", "", "## Gold expectations", "",
             "| Scenario | Expectation | Result | Detail |", "|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['scenario']} | {r['expectation']} | {'pass' if r['passed'] else 'FAIL'} | {r['detail']} |")
    lines += ["", f"## Indicator ranges by peer group, {OUT_END} (locked view)", "",
              "| Indicator | " + " | ".join(PEERS) + " |", "|---|" + "---|" * len(PEERS)]
    peer = {i["institution_id"]: i["peer_group"] for i in insts}
    for d in defs:
        cells = []
        for g in PEERS:
            vals = [panels["locked"][i][OUT_END][d["id"]] for i in panels["locked"] if peer[i] == g]
            vals = [v for v in vals if v is not None]
            cells.append(f"{min(vals):.1%} to {max(vals):.1%}" if vals else "n/a")
        lines.append(f"| {d['name']} | " + " | ".join(cells) + " |")
    lines += ["", "## Signals by bank (locked view)", ""]
    counts = {}
    for s in signals["locked"]:
        counts.setdefault(s["institution"], []).append(f"{s['period']} {s['indicator']} ({s['rule']})")
    for i in insts:
        got = counts.get(i["institution_id"], [])
        lines.append(f"- {i['institution_id']} {i['name']}{' [' + i['scenario'] + ']' if i['scenario'] else ''}: "
                     + (f"{len(got)}: " + "; ".join(got) if got else "none"))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
