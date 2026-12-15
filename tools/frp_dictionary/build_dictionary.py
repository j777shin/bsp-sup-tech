"""Turn the BSP FRP data dictionary PDF into a machine-readable account table.

Input is the positioned text-run dump made by extract_lines.js. The PDF is one
wide table, printed with headers on page 1 and continued without headers on
the remaining pages. Every row has a one-line Unit cell and, except for a few
heading rows, one 18-digit account code. The other cells are vertically
centred on the row and may wrap onto several lines, with the same line pitch
inside a cell as between neighbouring cells. So:

1. split the page into columns by x position (stable across all 150 pages);
2. within a column, join runs on the same line into visual lines;
3. split each column's lines into consecutive cells, one per row or none, so
   that every cell is centred on its row's Unit cell (dynamic programming);
4. normalise schedule, outline label and line kind, and read a best-effort
   parent from the printed outline.

Standard library only (Python 3.9+).

    python3 build_dictionary.py runs.jsonl --out-dir data/schema/frp
"""

import argparse
import collections
import csv
import functools
import json
import re
import sys
from pathlib import Path

# Left edge (points) of each column. A run belongs to the last column whose
# left edge is at or before the run's x. Measured from the page-1 headers and
# the x histogram of all runs; a few rows on page 84 are printed ~12pt further
# left, which the database and report edges allow for.
COLUMNS = [
    ("unit", 0),
    ("book_codes", 85),
    ("system", 115),
    ("database", 150),
    ("report", 182),
    ("account_code", 218),
    ("schedule", 262),
    ("special_field", 300),
    ("special_values", 335),
    ("account_name", 383),
    ("description", 470),
    ("format", 605),
    ("frequency", 640),
]

CODE_RE = re.compile(r"^\d{18}$")
SAME_LINE = 0.15  # runs on one line have equal tops; squeezed rows overlap by 0.3pt
LINE_PITCH = 5.5  # distance between the tops of consecutive lines in a cell
TALL_LINE = 6.0  # a taller box is a line followed by a line break in its cell
CENTRE_TOLERANCE = 3.0  # max distance (pt) between a cell's centre and its row's
LINE_PITCH_MAX = 7.0  # lines of one cell are never further apart than this
CELL_REWARD = 10.0  # prefer separate centred cells over one merged centred cell
SPLIT_PENALTY = 2.0  # ending a cell on a tall line whose next slot holds a line
LOWERCASE_START_PENALTY = 3.0  # a cell starting mid-sentence (breaks half-pitch ties)
# Columns whose cells always start a particular way; same penalty otherwise.
CELL_START = {"schedule": re.compile(r"^(SCH|BS|IS)\b")}
ORPHAN_PENALTY = 1000.0  # cost of a line that cannot be centred on any row
HEADER_BOTTOM = 84.0  # page 1 only: table headers sit above this
NAME_INTO_DESCRIPTION = re.compile(r"\s(?=[Tt]his refers to\b)")

FIELDS = [
    "seq",
    "schedule",
    "account_code",
    "parent_seq",
    "depth",
    "line_kind",
    "outline_label",
    "account_name",
    "special_field",
    "special_values",
    "book_codes",
    "frequency",
    "unit",
    "format",
    "description",
    "schedules",
    "system",
    "database",
    "report",
    "page",
    "row_on_page",
]


def column_of(x):
    name = COLUMNS[0][0]
    for col, left in COLUMNS:
        if x >= left:
            name = col
    return name


def clean(text):
    return re.sub(r"\s+", " ", text).strip()


def load_lines(path):
    by_page = collections.defaultdict(list)
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            raw = raw.strip()
            if raw:
                line = json.loads(raw)
                by_page[line["p"]].append(line)
    return by_page


def visual_lines(runs):
    """Join a column's runs that share a line; return [(top, slot_end, text)].

    Measured from the line's top. A box taller than TALL_LINE belongs to a
    line followed by a line break inside the cell (often an invisible blank
    line), so that line also fills the next line slot: slot_end = top + pitch.
    """
    lines = []
    for run in sorted(runs, key=lambda r: (r["y"], r["x"])):
        if lines and run["y"] - lines[-1][0] < SAME_LINE:
            lines[-1][1].append(run)
        else:
            lines.append((run["y"], [run]))
    out = []
    for top, rs in lines:
        tall = max(r["h"] for r in rs) >= TALL_LINE
        text = clean(" ".join(r["t"] for r in sorted(rs, key=lambda r: r["x"])))
        out.append((top, top + (LINE_PITCH if tall else 0.0), text))
    return out


def cell_centre(lines, i, k):
    return (lines[i][0] + lines[k][1]) / 2


def assign_cells(lines, centres, start_re=None):
    """Split sorted lines into consecutive cells, each centred on one row.

    Returns ({row_index: [line indices]}, [orphan line indices]). A cell's
    lines are at most LINE_PITCH_MAX apart and its centre is within
    CENTRE_TOLERANCE of the row's centre. Cells are rewarded, so separate
    centred cells beat one merged cell; the total offset is minimised; lines
    left in no cell are reported as orphans.
    """
    n, m = len(lines), len(centres)
    tops = [t for t, _, _ in lines]
    # reach[i]: last line that can share a cell with line i (no gap > pitch)
    reach = list(range(n))
    for i in range(n - 2, -1, -1):
        if tops[i + 1] - tops[i] <= LINE_PITCH_MAX:
            reach[i] = reach[i + 1]

    @functools.lru_cache(maxsize=None)
    def best(i, j):
        # minimal cost of placing lines[i:] into rows[j:]; returns (cost, plan)
        if i == n:
            return (0.0, ())
        if j == m:
            return (ORPHAN_PENALTY * (n - i), tuple(("orphan", k) for k in range(i, n)))
        options = [best(i, j + 1)]  # row j gets no cell in this column
        for k in range(i, reach[i] + 1):
            offset = abs(cell_centre(lines, i, k) - centres[j])
            if offset <= CENTRE_TOLERANCE:
                cost, plan = best(k + 1, j + 1)
                # A tall last line followed by a line exactly one slot below is
                # more likely continued by that line than ended by a blank one.
                if k + 1 < n and lines[k][1] > lines[k][0] and abs(lines[k + 1][0] - lines[k][1]) < 0.5:
                    cost += SPLIT_PENALTY
                # Row centres can be off by half a pitch (see visual_lines), so
                # sliding a cell by one line may fit equally well; prefer cells
                # that start a sentence.
                first = lines[i][2]
                if first[:1].islower() and not OUTLINE_RE.match(first + " "):
                    cost += LOWERCASE_START_PENALTY
                if start_re and not start_re.match(first):
                    cost += LOWERCASE_START_PENALTY
                options.append((cost + offset - CELL_REWARD, (("cell", j, i, k),) + plan))
        cost, plan = best(i + 1, j)  # give up on line i
        options.append((cost + ORPHAN_PENALTY, (("orphan", i),) + plan))
        return min(options, key=lambda o: o[0])

    sys.setrecursionlimit(max(10000, 4 * (n + m) + 100))
    _, plan = best(0, 0)
    cells, orphans = {}, []
    for step in plan:
        if step[0] == "cell":
            _, j, i, k = step
            cells[j] = list(range(i, k + 1))
        else:
            orphans.append(step[1])
    return cells, orphans


def parse_page(page, runs, problems):
    if page == 1:
        runs = [r for r in runs if r["y"] > HEADER_BOTTOM]
    columns = collections.defaultdict(list)
    for run in runs:
        if not clean(run["t"]):
            continue
        col = column_of(run["x"])
        # A long name can run into its description with no gap between them.
        m = NAME_INTO_DESCRIPTION.search(run["t"]) if col == "account_name" else None
        if m:
            columns[col].append(dict(run, t=run["t"][:m.start()]))
            columns["description"].append(dict(run, t=run["t"][m.start():].strip()))
        else:
            columns[col].append(run)

    # Every row, including the few heading rows without an account code, has a
    # one-line Unit cell ("PHP/US$" or "PHP"), so that column anchors the rows.
    anchors = visual_lines(columns.pop("unit", []))
    if not anchors:
        return []
    centres = [(top + end) / 2 for top, end, _ in anchors]
    rows = [{"unit": unit, "page": page, "row_on_page": n}
            for n, (_, _, unit) in enumerate(anchors, start=1)]

    for col, col_runs in columns.items():
        lines = visual_lines(col_runs)
        cells, orphans = assign_cells(lines, centres, CELL_START.get(col))
        for j, idx in cells.items():
            rows[j][col] = " ".join(lines[q][2] for q in idx)
        for q in orphans:
            problems.append(f"page {page}: {col} line not centred on any row: {lines[q][2][:70]!r}")
    for r in rows:
        code = r.get("account_code", "")
        if code and not CODE_RE.match(code):
            problems.append(f"page {page}: row {r['row_on_page']}: not an account code: {code!r}")
        if r["unit"] not in ("PHP", "PHP/US$"):
            problems.append(f"page {page}: row {r['row_on_page']}: unexpected unit {r['unit']!r}")
    return rows


OUTLINE_RE = re.compile(
    r"^(?:\((?:[0-9]+|[a-z]|[ivx]+)\)|[0-9]+\.|[A-Z]\.|[a-z]\.|[ivx]+\.)\s"
)


def outline_style(label):
    """'(1)' -> '(n)', '(a)' -> '(a)', '(ii)' -> '(i)', 'A.' -> 'A.' ..."""
    if not label:
        return ""
    inner = label.strip("().")
    if inner.isdigit():
        kind = "n"
    elif re.fullmatch(r"[ivx]+", inner) and inner != "i" or inner in ("i", "ii"):
        kind = "i"
    elif inner.isupper():
        kind = "A"
    else:
        kind = "a"
    return f"({kind})" if label.startswith("(") else f"{kind}."


ROMAN = {"i": 1, "v": 5, "x": 10}


def outline_ordinal(label):
    """'(3)' -> 3, 'b.' -> 2, '(iv)' -> 4, 'C.' -> 3; 0 if unknown."""
    inner = label.strip("().").lower()
    if inner.isdigit():
        return int(inner)
    if outline_style(label).startswith(("(i", "i")):
        total = 0
        for a, b in zip(inner, inner[1:] + " "):
            v = ROMAN.get(a, 0)
            total += -v if ROMAN.get(b, 0) > v else v
        return total
    return ord(inner) - 96 if len(inner) == 1 and inner.isalpha() else 0


def line_kind(name):
    n = re.sub(r"^less:\s*", "", name.lower())
    if n.startswith("subtotal") or n.endswith("subtotal"):
        return "subtotal"
    if n.startswith("total") or " total" in n.split("(")[0]:
        return "total"
    if re.search(r"(-|–)\s*net\b|\bnet of\b|\bnet$", n):
        return "net"
    if n.startswith("allowance for"):
        return "allowance"
    if n.startswith(("unamortized", "accumulated")):
        return "adjustment"
    return "item"


def finish(row):
    sched = row.get("schedule", "")
    # "SCH 11A, 11A1, 11A2, 11A3, 11A4" -> primary "SCH 11A" plus every variant.
    # Wrapped schedule cells sometimes print both lines at the same height, so
    # read the set of numbers rather than relying on their order.
    if "SCH" in sched:
        variants = list(dict.fromkeys(re.findall(r"\b\d+[A-Z]?\d*\b", sched)))
        primary = min(variants, key=lambda v: (len(v), variants.index(v))) if variants else ""
        row["schedule"] = "SCH " + primary if primary else sched
        row["schedules"] = ";".join("SCH " + v for v in [primary] + sorted(v for v in variants if v != primary))
    else:
        row["schedules"] = sched
    # On some pages "Absolute Amount" and the frequency touch and extract as one run.
    fmt = row.get("format", "")
    if fmt.startswith("Absolute Amount ") and len(fmt) > len("Absolute Amount "):
        extra = fmt[len("Absolute Amount "):]
        row["format"] = "Absolute Amount"
        row["frequency"] = (extra + " " + row.get("frequency", "")).strip()
    name = row.get("account_name", "")
    m = OUTLINE_RE.match(name + " ")
    neg = re.match(r"^-(\d+)\s", name)  # the source printed "(1)" as "-1"
    row["outline_label"] = m.group(0).strip() if m else (f"({neg.group(1)})" if neg else "")
    row["line_kind"] = line_kind(name) if row.get("account_code") else "heading"
    return row


def add_outline_hierarchy(rows):
    """Parent and depth from the printed outline, within each schedule.

    Account codes are not a usable tree: in the loan schedules a code combines
    a product and a counterparty dimension. The printed outline is what the
    schedule sums follow, so read it with a stack of outline styles:

    * a labelled row ("(1)", "a.", "A." ...) continues the open level of the
      same style whose last ordinal is one less (closing everything below
      it); a first label ("1.", "(a)" ...) with no such level opens a new
      level, because numbering restarts at deeper levels ("1. Loans to
      Government" ... "c. GOCCs" > "1. Social Security Institutions");
    * an unlabelled item or heading ("Residents", "Debt Securities") behaves
      like one more style, so consecutive ones are siblings;
    * an unlabelled allowance / adjustment / net line attaches to the open row
      without opening a level;
    * a total or subtotal line closes everything and sits at depth 0.

    It is a best-effort reading of the layout, not a validated sum structure.
    """
    stack = []  # [(style, ordinal, seq)]
    current = None
    for r in rows:
        if r["schedule"] != current:
            current, stack = r["schedule"], []
        style = outline_style(r["outline_label"])
        ordinal = outline_ordinal(r["outline_label"]) if style else 0
        kind = r["line_kind"]
        if not style and kind in ("total", "subtotal"):
            stack, parent = [], None
        elif not style and kind in ("allowance", "adjustment", "net"):
            parent = stack[-1][2] if stack else None
        else:
            style = style or "U"
            same = [k for k, (st, _, _) in enumerate(stack) if st == style]
            follows = [k for k in same if ordinal and stack[k][1] == ordinal - 1]
            if follows:
                level = follows[-1]
            elif same and not (ordinal == 1 and stack[-1][0] != style):
                level = same[-1]
            else:
                level = None
            if level is not None:
                del stack[level:]
            parent = stack[-1][2] if stack else None
            stack.append((style, ordinal, r["seq"]))
        r["parent_seq"] = parent or ""
    depth_of = {}
    for r in rows:
        depth_of[r["seq"]] = depth_of[r["parent_seq"]] + 1 if r["parent_seq"] else 0
        r["depth"] = depth_of[r["seq"]]


def schedule_summary(rows):
    groups = collections.OrderedDict()
    for r in rows:
        groups.setdefault(r["schedule"], []).append(r)
    out = []
    for sched, rs in groups.items():
        out.append({
            "schedule": sched,
            "rows": len(rs),
            "unique_codes": len({r.get("account_code") for r in rs} - {None, ""}),
            "first_page": min(r["page"] for r in rs),
            "last_page": max(r["page"] for r in rs),
            "variants": ";".join(sorted({v for r in rs for v in r["schedules"].split(";") if v})),
            "special_fields": ";".join(sorted({r.get("special_field", "") for r in rs} - {"", "N/A"})),
            "frequencies": ";".join(sorted({r.get("frequency", "") for r in rs} - {""})),
            "first_account": rs[0].get("account_name", ""),
        })
    return out


def write_csv(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("runs", help="JSONL from extract_lines.js")
    ap.add_argument("--out-dir", default="data/schema/frp")
    args = ap.parse_args(argv)

    problems = []
    rows = []
    for page, runs in sorted(load_lines(args.runs).items()):
        rows.extend(finish(r) for r in parse_page(page, runs, problems))
    for seq, r in enumerate(rows, start=1):
        r["seq"] = seq
    add_outline_hierarchy(rows)
    schedules = schedule_summary(rows)

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "frp_accounts.csv", FIELDS, rows)
    write_csv(out / "frp_schedules.csv", list(schedules[0].keys()) if schedules else [], schedules)
    (out / "extraction_problems.txt").write_text("".join(p + "\n" for p in problems), encoding="utf-8")

    print(f"rows: {len(rows)}  unique codes: {len({r.get('account_code') for r in rows} - {None})}  "
          f"schedules: {len(schedules)}  problems: {len(problems)}")
    for p in problems[:20]:
        print("  " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
