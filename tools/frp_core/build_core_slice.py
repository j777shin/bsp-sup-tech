"""Resolve the core FRP slice spec against the extracted dictionary, write its tables,
compare each sum rule with the printed outline, and prove the rules can all hold with a
worked example bank. Standard library only.

    python3 tools/frp_core/build_core_slice.py

Exits non-zero if the spec does not resolve or the worked example fails a check.
"""
import argparse
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frp_core import (SpecError, evaluate_indicator, load_indicators, load_slice,  # noqa: E402
                      quarter_shift)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def write_tables(core, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "core_lines.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["line_id", "section", "schedule", "account_code", "outline_label", "account_name",
                    "role", "may_be_negative", "rule", "page", "description"])
        for lid, i in core.lines.items():
            rule = core.rules.get(lid)
            w.writerow([lid, i["section"], i["schedule"], i["code"], i["label"], i["name"],
                        "derived" if rule else "input", "yes" if i["may_be_negative"] else "",
                        rule["expr"] if rule else "", i["page"], i["description"]])
    comparisons = {}
    with open(os.path.join(out_dir, "sum_rules.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["target", "target_name", "expr", "source", "basis", "outline", "outline_note"])
        for lid in core.order:
            r = core.rules[lid]
            comparisons[lid] = core.outline_comparison(lid)
            w.writerow([lid, core.lines[lid]["name"], r["expr"], r["source"], r["basis"], *comparisons[lid]])
    with open(os.path.join(out_dir, "checks.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "check", "basis"])
        for t in core.ties:
            w.writerow(["tie", t["text"], t["basis"]])
        for b in core.bounds:
            w.writerow(["bound", b["text"], ""])
    return comparisons


# -- worked example ------------------------------------------------------------------
def example_return(core, rng, scale, period):
    """One synthetic bank-quarter built to satisfy every rule, tie and bound."""
    q = int(period[5])
    ytd = q / 4
    I = {}

    def put(lid, v):
        I[lid] = int(round(v))

    tree = [l for l in core.inputs if l.startswith("S11A.") and core.lines[l]["from_tree"]]
    weights = {l: rng.random() ** 2 for l in tree}
    loans = 0.6 * scale
    for l in tree:
        put(l, loans * weights[l] / sum(weights.values()))
    part = core.evaluate(I)
    T = part["S11A.140150000000000000"]
    pd, npl, itl = round(0.03 * T), round(0.035 * T), round(0.01 * T)
    put("S11D.140150018510600000", pd)
    put("S11D.140150018515600000", npl)
    put("S11D.140150018520600000", itl)
    put("S11D.140150018505600000", T - pd - npl - itl)
    put("S11A.140150018512600000", npl + itl)
    for code, share in (("140150013505640000", 0.12), ("140150013510640000", 0.06), ("140150013515640000", 0.02)):
        put(f"S11A.{code}", share * T)
    for l in core.inputs:
        pre, code = l.split(".")
        if pre == "S11B":
            put(l, 0.04 * part[f"S11A.140150{code[6:]}"])
        if pre == "S11C":
            put(l, 0.8 * (npl + itl) * part[f"S11A.140150{code[6:]}"] / T)
    C = core.evaluate(I)["S11C.165150000000000000"]
    put("BS.165150000000000000", C)
    put("S11A.140150019000600000", C)
    put("BS.140150000000000000", T)
    bs = {"170350": 0.002 * T, "175150": 0.01 * T, "140050": 0, "140100": 0.03 * scale, "165100": 0.0003 * scale,
          "140200": 0.01 * scale, "165180": 0, "105050": 0.01 * scale, "105100": 0.002 * scale,
          "105150": 0.08 * scale, "105200": 0.03 * scale, "110000": 0.02 * scale, "195200": 0.1 * scale,
          "195250": 0.06 * scale, "195452": 0.005 * scale, "195500500": 0.015 * scale, "195501": 0.01 * scale,
          "155050": 0.004 * scale, "195551": 0.01 * scale,
          "215050": 0.14 * scale, "215100": 0.33 * scale, "215200": 0.02 * scale, "215150": 0.23 * scale,
          "215250": 0.02 * scale, "220050": 0.01 * scale, "220100": 0.02 * scale, "295201500": 0.02 * scale,
          "295202": 0.01 * scale, "225200": 0.002 * scale, "230500": 0.001 * scale, "230600": 0.004 * scale,
          "305050": 0.05 * scale, "305100": 0, "305150": 0, "305200": 0.02 * scale, "315050": 0.005 * scale,
          "315100": 0.03 * scale, "320000": 0.001 * scale}
    for k, v in bs.items():
        put("BS." + k.ljust(18, "0"), v)
    deposits = sum(bs[k] for k in ("215050", "215100", "215200", "215150", "215250"))
    is_ = {"505050": 0.07 * T, "605100": 0.02 * deposits, "605150": 0, "510050": 0.0005 * scale,
           "510100": 0.006 * scale, "510150": 0.001 * scale, "510450": 0.001 * scale, "610050": 0.012 * scale,
           "610100": 0.004 * scale, "610130": 0.001 * scale, "610150": 0.008 * scale, "610200": 0.002 * scale,
           "610300": 0.0005 * scale, "700050": 0.004 * T, "700100": 0.001 * T, "700150": 0.0005 * T}
    for k, v in is_.items():
        put("IS." + k.ljust(18, "0"), v * ytd)
    put("IS.615000000000000000", max(0, 0.25 * core.evaluate(I)["IS.910000000000000000"]))
    put("BS.315150000000000000", core.evaluate(I)["IS.920000000000000000"])
    v = core.evaluate(I)
    put("BS.230800000000000000", v["BS.100000000000000000"] - v["BS.900000000000000000"])
    return core.evaluate(I)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", default=os.path.join(ROOT, "config/frp/core_slice_v1.json"))
    ap.add_argument("--indicators", default=os.path.join(ROOT, "config/indicators/frp_core_indicators_v1.json"))
    ap.add_argument("--dictionary", default=os.path.join(ROOT, "data/schema/frp/frp_accounts.csv"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "data/schema/frp_core"))
    args = ap.parse_args(argv)
    try:
        core = load_slice(args.spec, args.dictionary)
        ind_spec, indicators = load_indicators(args.indicators, core)
    except SpecError as e:
        print(f"spec error: {e}", file=sys.stderr)
        return 2
    comparisons = write_tables(core, args.out_dir)

    rng = random.Random(20261215)
    periods = [quarter_shift("2026Q3", -k) for k in range(4, -1, -1)]
    series, failures = {}, []
    for n, p in enumerate(periods):
        series[p] = example_return(core, rng, 50_000_000_000 * 1.02 ** n, p)
        failures += [f"{p}: {f}" for f in core.check(series[p])]
    results = [(d, *evaluate_indicator(d, series, "2026Q3")) for d in indicators]

    state_of = {lid: c[0] for lid, c in comparisons.items()}
    sections = {}
    for i in core.lines.values():
        sections[i["section"]] = sections.get(i["section"], 0) + 1
    count = lambda st: sum(1 for v in state_of.values() if v == st)
    lines = [
        "# Core FRP slice: check report",
        "",
        f"Spec `{os.path.relpath(args.spec, ROOT)}` ({core.spec['version']}); indicators `{os.path.relpath(args.indicators, ROOT)}` ({ind_spec['version']}).",
        "",
        f"- {len(core.lines)} lines: {len(core.inputs)} inputs, {len(core.rules)} derived by sum rules",
        "- By section: " + ", ".join(f"{k} {v}" for k, v in sections.items()),
        f"- {len(core.ties)} cross-schedule ties and {len(core.bounds)} bounds",
        f"- {len(indicators)} indicators resolve against the slice",
        "",
        "## Sum rules against the printed outline",
        "",
        f"- {count('matches')} rules match the children printed under their total (counterparty trees in SCH 11A, 11B and 11C).",
        f"- {count('no_children')} rules sum totals under which the dictionary prints no lines. They follow the line's description or printed order; each basis is in `sum_rules.csv`.",
        f"- {count('differs')} rules conflict with the printed outline.",
        "",
    ]
    for lid, (st, note) in comparisons.items():
        if st == "differs":
            lines.append(f"  - `{lid}` {core.lines[lid]['name']}: {note}")
    nested = core.nested_under_inputs()
    lines += ["", "## Lines the outline nests under an input line", "",
              "The extracted outline attaches each unlabelled line to the line printed just above it: contra and net lines land under "
              "the gross line they adjust, and income-statement subtotals and Loan Portfolio Net land under the last item before them. "
              "None of these nestings is a sum; the rules above define how the lines combine.", ""]
    for lid, kids in nested:
        lines.append(f"- `{lid}` {core.lines[lid]['name']}: " + "; ".join(core.lines[k]["name"] for k in kids))
    lines += ["", "## Worked example", "",
              f"One synthetic bank over {periods[0]} to {periods[-1]}, built to satisfy every rule, tie and bound (seed 20261215). "
              "It shows that the slice is consistent and that every indicator can be evaluated; the figures are not a scenario.", ""]
    lines += [f"- Failed checks: {len(failures)}"] + [f"  - {f}" for f in failures[:20]]
    lines += ["", "| Indicator | Risk area | 2026Q3 |", "|---|---|---|"]
    for d, value, reason in results:
        shown = reason if value is None else (f"{value:.2%}")
        lines.append(f"| {d['name']} | {d['risk_area']} | {shown} |")
    report = "\n".join(lines) + "\n"
    with open(os.path.join(args.out_dir, "check_report.md"), "w", encoding="utf-8") as f:
        f.write(report)
    print(report)
    missing = [d["id"] for d, value, _ in results if value is None]
    if failures or missing:
        print(f"FAILED: {len(failures)} check(s), indicators without a value: {missing}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
