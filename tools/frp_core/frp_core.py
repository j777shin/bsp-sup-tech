"""Core FRP slice: load the authored spec, evaluate its sum rules, check ties and bounds,
and evaluate indicator definitions. Standard library only (Python 3.9+).

Line ids look like BS.140150000000000000 or S11A.140150000000100000.
"""
import csv
import json
import re
from collections import OrderedDict

PREFIX = {"BS": "BS", "IS": "IS", "SCH 11A": "S11A", "SCH 11B": "S11B", "SCH 11C": "S11C", "SCH 11D": "S11D"}
SCHEDULE = {v: k for k, v in PREFIX.items()}
LINE_ID = re.compile(r"^(BS|IS|S11[A-D])\.(\d{18})$")
TERM = re.compile(r"\s*([+-])?\s*([A-Za-z0-9_]+(?:\.\d{18})?)\s*")


class SpecError(Exception):
    pass


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_expr(expr, groups=None):
    """Return [(sign, line_id)] for 'A + B - C'; named groups expand in place."""
    groups = groups or {}
    terms, pos = [], 0
    while pos < len(expr):
        m = TERM.match(expr, pos)
        if not m or m.end() == pos:
            raise SpecError(f"cannot parse expression near: {expr[pos:pos + 40]!r}")
        sign = -1 if m.group(1) == "-" else 1
        if m.group(1) is None and terms:
            raise SpecError(f"missing + or - before {m.group(2)!r} in {expr!r}")
        name = m.group(2)
        if LINE_ID.match(name):
            terms.append((sign, name))
        elif name in groups and isinstance(groups[name], str):
            terms.extend((sign * s, i) for s, i in parse_expr(groups[name]))
        else:
            raise SpecError(f"unknown term {name!r} in {expr!r}")
        pos = m.end()
    if not terms:
        raise SpecError("empty expression")
    return terms


def load_dictionary(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_key, by_seq = {}, {}
    for r in rows:
        r["seq"], r["depth"] = int(r["seq"]), int(r["depth"] or 0)
        r["parent_seq"] = int(r["parent_seq"]) if r["parent_seq"] else None
        by_seq[r["seq"]] = r
        if r["account_code"]:
            by_key.setdefault((r["schedule"], r["account_code"]), r)  # first printing wins
    return rows, by_key, by_seq


class Slice:
    def __init__(self, spec, dictionary):
        self.spec = spec
        self.rows, self.by_key, self.by_seq = dictionary
        self.lines = OrderedDict()   # id -> info
        self.rules = OrderedDict()   # target id -> {terms, expr, basis, source}
        self.ties, self.bounds = [], []
        self._build()
        self.order = self._topo_order()

    # -- construction ---------------------------------------------------------
    def _add_line(self, section, schedule, row, may_be_negative=False, from_tree=False):
        lid = f"{PREFIX[schedule]}.{row['account_code']}"
        if lid in self.lines:
            raise SpecError(f"{lid} listed twice")
        self.lines[lid] = {"id": lid, "section": section, "schedule": schedule, "code": row["account_code"],
                           "label": row["outline_label"], "name": row["account_name"], "page": row["page"],
                           "seq": row["seq"], "description": row["description"],
                           "may_be_negative": bool(may_be_negative), "from_tree": from_tree}

    def _row(self, schedule, code):
        row = self.by_key.get((schedule, code))
        if row is None:
            raise SpecError(f"{schedule} {code} is not in the dictionary")
        return row

    def _build(self):
        for sec in self.spec["sections"]:
            schedule = sec["schedule"]
            tree = sec.get("outline_tree")
            if tree:
                members = [r for r in self.rows if r["schedule"] == schedule
                           and tree["first_seq"] <= r["seq"] <= tree["last_seq"] and r["depth"] <= tree["max_depth"]]
                if not members:
                    raise SpecError(f"empty outline tree in {sec['id']}")
                for r in members:
                    self._add_line(sec["id"], schedule, r, from_tree=True)
                for r in members:
                    kids = [k for k in members if k["parent_seq"] == r["seq"]]
                    if kids:
                        lid = f"{PREFIX[schedule]}.{r['account_code']}"
                        self.rules[lid] = {"terms": [(1, f"{PREFIX[schedule]}.{k['account_code']}") for k in kids],
                                           "basis": "outline: printed children", "source": "outline"}
            for item in sec.get("lines", []):
                code, neg = (item, False) if isinstance(item, str) else (item["code"], item.get("may_be_negative", False))
                self._add_line(sec["id"], schedule, self._row(schedule, code), neg)
        for rule in self.spec["rules"]:
            target = rule["target"]
            if target in self.rules and self.rules[target]["source"] == "authored":
                raise SpecError(f"two authored rules for {target}")
            self.rules[target] = {"terms": parse_expr(rule["expr"]), "basis": rule["basis"], "source": "authored"}
        for target, rule in self.rules.items():
            for lid in [target] + [i for _, i in rule["terms"]]:
                if lid not in self.lines:
                    raise SpecError(f"rule for {target} uses {lid}, which is not in the slice")
            rule["expr"] = format_terms(rule["terms"])
        for tie in self.spec.get("ties", []):
            left, right = parse_expr(tie["left"]), parse_expr(tie["right"])
            self._require_known(left + right, "tie")
            self.ties.append({"left": left, "right": right, "basis": tie["basis"],
                              "text": f"{format_terms(left)} = {format_terms(right)}"})
        for b in self.spec.get("bounds", []):
            if "expr" in b:
                small, large = b["expr"].split("<=")
                pairs = [(parse_expr(small), parse_expr(large))]
            else:
                old, new = b["code_map"]
                pairs = []
                for lid in self.lines:
                    pre, code = lid.split(".")
                    if pre == b["small"]:
                        if not code.startswith(old):
                            raise SpecError(f"{lid} does not start with {old}")
                        other = f"{b['large']}.{new}{code[len(old):]}"
                        if other not in self.lines:
                            raise SpecError(f"bound family: {other} is not in the slice")
                        if _plain(self.lines[lid]["name"]) != _plain(self.lines[other]["name"]):
                            raise SpecError(f"bound family pairs different lines: {lid} / {other}")
                        pairs.append(([(1, lid)], [(1, other)]))
            for small, large in pairs:
                self._require_known(small + large, "bound")
                self.bounds.append({"small": small, "large": large,
                                    "text": f"{format_terms(small)} <= {format_terms(large)}"})

    def _require_known(self, terms, what):
        for _, lid in terms:
            if lid not in self.lines:
                raise SpecError(f"{what} uses {lid}, which is not in the slice")

    def _topo_order(self):
        order, state = [], {}

        def visit(lid, path):
            if state.get(lid) == 2:
                return
            if state.get(lid) == 1:
                raise SpecError("rule cycle: " + " -> ".join(path + [lid]))
            state[lid] = 1
            for _, dep in self.rules.get(lid, {"terms": []})["terms"]:
                visit(dep, path + [lid])
            state[lid] = 2
            if lid in self.rules:
                order.append(lid)

        for lid in self.rules:
            visit(lid, [])
        return order

    # -- use ------------------------------------------------------------------
    @property
    def inputs(self):
        return [lid for lid in self.lines if lid not in self.rules]

    def evaluate(self, inputs):
        """Complete a return: inputs give leaf values (missing leaves are zero)."""
        unknown = set(inputs) - set(self.lines)
        if unknown:
            raise SpecError(f"values for lines outside the slice: {sorted(unknown)[:3]}")
        derived_given = set(inputs) & set(self.rules)
        if derived_given:
            raise SpecError(f"derived lines cannot be inputs: {sorted(derived_given)[:3]}")
        values = {lid: int(inputs.get(lid, 0)) for lid in self.inputs}
        for lid in self.order:
            values[lid] = sum(s * values[i] for s, i in self.rules[lid]["terms"])
        return values

    def check(self, values):
        """Return a list of failed checks for a complete return."""
        failed = []
        total = lambda terms: sum(s * values[i] for s, i in terms)
        for tie in self.ties:
            if total(tie["left"]) != total(tie["right"]):
                failed.append(f"tie {tie['text']}: {total(tie['left'])} != {total(tie['right'])}")
        for b in self.bounds:
            if total(b["small"]) > total(b["large"]):
                failed.append(f"bound {b['text']}: {total(b['small'])} > {total(b['large'])}")
        for lid, info in self.lines.items():
            if values[lid] < 0 and not info["may_be_negative"]:
                failed.append(f"negative {lid} {info['name']}: {values[lid]}")
        for lid in self.order:
            if values[lid] != sum(s * values[i] for s, i in self.rules[lid]["terms"]):
                failed.append(f"rule {lid} does not add up")
        return failed

    def printed_children(self, lid):
        info = self.lines[lid]
        pre = lid.split(".")[0]
        kids = [r for r in self.rows if r["schedule"] == info["schedule"] and r["parent_seq"] == info["seq"]]
        return [f"{pre}.{r['account_code']}" for r in kids if r["account_code"]]

    def outline_comparison(self, target):
        """Compare a rule's terms with the children printed under its target in the dictionary.

        Returns (state, note); state is matches, no_children or differs."""
        kids = self.printed_children(target)
        terms = {i for _, i in self.rules[target]["terms"]}
        outside = [i for i in kids if i not in self.lines]
        if not kids:
            return "no_children", "the dictionary prints no lines under this total"
        missing = sorted(i for i in kids if i in self.lines and i not in terms)
        extra = sorted(terms - set(kids))
        if not missing and not extra:
            return "matches", f"{len(outside)} printed child line(s) outside the slice" if outside else ""
        parts = []
        if extra:
            parts.append("rule adds " + "; ".join(self.lines[i]["name"] for i in extra))
        if missing:
            parts.append("outline also nests " + "; ".join(self.lines[i]["name"] for i in missing))
        return "differs", " | ".join(parts)

    def nested_under_inputs(self):
        """Input lines under which the outline prints other slice lines (contra and net lines)."""
        out = []
        for lid in self.inputs:
            kids = [i for i in self.printed_children(lid) if i in self.lines]
            if kids:
                out.append((lid, kids))
        return out


def _plain(name):
    """Name without its outline number or footnote marker, for pairing lines across schedules."""
    return re.sub(r"\s+[a-z]/$", "", name).lstrip("0123456789. ")


def format_terms(terms):
    out = []
    for k, (s, i) in enumerate(terms):
        out.append(("- " if s < 0 else ("+ " if k else "")) + i)
    return " ".join(out)


def load_slice(spec_path, dictionary_path):
    return Slice(read_json(spec_path), load_dictionary(dictionary_path))


# -- indicators -----------------------------------------------------------------
def quarter_shift(period, n):
    year, q = int(period[:4]), int(period[5])
    k = year * 4 + (q - 1) + n
    return f"{k // 4}Q{k % 4 + 1}"


def load_indicators(path, core):
    spec = read_json(path)
    groups = spec.get("groups", {})
    defs = []
    for ind in spec["indicators"]:
        c = ind["calc"]
        d = {"id": ind["id"], "name": ind["name"], "risk_area": ind["risk_area"], "worse": ind["worse"], "type": c["type"]}
        if c["type"] == "ratio":
            d["num"], d["den"] = parse_expr(c["numerator"], groups), parse_expr(c["denominator"], groups)
            d["annualise"], d["average"] = set(c.get("annualise", [])), set(c.get("average", []))
            for part in ("num", "den"):
                flows = {i.split(".")[0] == "IS" for _, i in d[part]}
                if len(flows) > 1:
                    raise SpecError(f"{ind['id']}: {part} mixes IS and balance-sheet lines")
            num_is = d["num"][0][1].startswith("IS.")
            den_is = d["den"][0][1].startswith("IS.")
            if num_is != den_is and not ({"numerator", "denominator"} & d["annualise"]):
                raise SpecError(f"{ind['id']}: an IS flow over a stock must be annualised")
        elif c["type"] == "growth":
            d["value"], d["lag"] = parse_expr(c["value"], groups), int(c["lag_quarters"])
        elif c["type"] == "max_share":
            d["parts"] = [parse_expr(p) for p in groups[c["parts"]]]
            d["total"] = parse_expr(c["total"], groups)
        else:
            raise SpecError(f"{ind['id']}: unknown type {c['type']}")
        for terms in [d.get("num", []), d.get("den", []), d.get("value", []), d.get("total", [])] + d.get("parts", []):
            for _, lid in terms:
                if lid not in core.lines:
                    raise SpecError(f"{ind['id']} uses {lid}, which is not in the slice")
        defs.append(d)
    return spec, defs


def evaluate_indicator(d, series, period):
    """series: {period: complete values}. Returns (value or None, reason)."""
    def total(terms, p):
        vals = series.get(p)
        return None if vals is None else sum(s * vals[i] for s, i in terms)

    if d["type"] == "ratio":
        q = int(period[5])
        parts = {}
        for name, terms, key in (("numerator", d["num"], "num"), ("denominator", d["den"], "den")):
            v = total(terms, period)
            if v is None:
                return None, "MISSING_PERIOD"
            if name in d["average"]:
                prev = total(terms, quarter_shift(period, -1))
                if prev is None:
                    return None, "MISSING_PREVIOUS_QUARTER"
                v = (v + prev) / 2
            if name in d["annualise"]:
                v = v * 4 / q
            parts[name] = v
        if parts["denominator"] == 0:
            return None, "ZERO_DENOMINATOR"
        return parts["numerator"] / parts["denominator"], None
    if d["type"] == "growth":
        now, then = total(d["value"], period), total(d["value"], quarter_shift(period, -d["lag"]))
        if now is None or then is None:
            return None, "MISSING_COMPARISON"
        return (None, "ZERO_BASE") if then == 0 else (now / then - 1, None)
    if d["type"] == "max_share":
        t = total(d["total"], period)
        if not t:
            return None, "ZERO_DENOMINATOR"
        return max(total(p, period) for p in d["parts"]) / t, None
    raise SpecError(d["type"])


# -- signals --------------------------------------------------------------------
def percentile(values, q):
    """Linear-interpolation percentile of a non-empty list."""
    v = sorted(values)
    pos = (len(v) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def evaluate_signals(defs, signal_spec, panel, peer_group):
    """Apply signal rules to indicator values.

    panel: {institution: {period: {indicator_id: value or None}}}
    peer_group: {institution: group}
    Returns a list of dicts sorted by institution, period, indicator and rule.
    """
    rules = {r["id"]: r for r in signal_spec["rules"]}
    persistent, sharp, floor = rules["peer_outlier_persistent"], rules["sharp_quarterly_change"], rules["floor"]
    periods = sorted({p for inst in panel.values() for p in inst})
    out = []
    for inst, series in panel.items():
        for d in defs:
            k, higher = d["id"], d["worse"] == "higher"
            streak = 0
            for p in periods:
                v = series.get(p, {}).get(k)
                if v is None:
                    streak = 0
                    continue
                others = [panel[o][p][k] for o in panel if o != inst and peer_group[o] == peer_group[inst]
                          and panel[o].get(p, {}).get(k) is not None]
                if len(others) >= persistent["min_peers"]:
                    med = percentile(others, 0.5)
                    mad = percentile([abs(o - med) for o in others], 0.5)
                    scale = max(1.4826 * mad, persistent["min_scale_share_of_median"] * abs(med))
                    z = ((v - med) if higher else (med - v)) / scale if scale else 0.0
                    streak = streak + 1 if z > persistent["threshold"] else 0
                    if streak >= persistent["quarters"]:
                        out.append({"institution": inst, "period": p, "indicator": k, "rule": persistent["id"],
                                    "value": v, "reference": med,
                                    "detail": f"robust z {z:.1f}; {streak} consecutive quarters"})
                else:
                    streak = 0
                prev = series.get(quarter_shift(p, -1), {}).get(k)
                step = sharp["steps"].get(k)
                if step is not None and prev is not None:
                    worsening = (v - prev) if higher else (prev - v)
                    if worsening > step:
                        out.append({"institution": inst, "period": p, "indicator": k, "rule": sharp["id"],
                                    "value": v, "reference": prev, "detail": f"step {step}"})
                level = floor["levels"].get(k, {})
                if ("below" in level and v < level["below"]) or ("above" in level and v > level["above"]):
                    out.append({"institution": inst, "period": p, "indicator": k, "rule": floor["id"],
                                "value": v, "reference": level.get("below", level.get("above")), "detail": ""})
    return sorted(out, key=lambda s: (s["institution"], s["period"], s["indicator"], s["rule"]))
