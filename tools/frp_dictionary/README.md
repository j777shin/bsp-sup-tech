# FRP data dictionary extractor

Turns BSP's *Financial Reporting Package for Banks* data dictionary (the 150-page
PDF in `refs/BSP-provided/Data-schema/`) into the machine-readable tables in
[`data/schema/frp/`](../../data/schema/frp/README.md). The synthetic FRP returns
for the alternative prototype will be generated against these tables, so their
account codes, schedules and line structure follow BSP's own schema.

No installs: the extractor uses macOS's built-in PDFKit, and the builder uses only
the Python standard library (3.9+).

## Rebuild

```bash
osascript -l JavaScript tools/frp_dictionary/extract_lines.js "$PWD/refs/BSP-provided/Data-schema/DSA-FINANCIAL REPORTING PACKAGE for BANKS.pdf" > .local/frp_runs.jsonl
```

```bash
python3 tools/frp_dictionary/build_dictionary.py .local/frp_runs.jsonl --out-dir data/schema/frp
```

The extraction takes a few minutes (one PDFKit call per character). The builder
takes a few seconds, prints row/code/schedule counts and writes any line it could
not place to `extraction_problems.txt` (currently empty).

## How it works

The PDF is one wide spreadsheet table printed across 150 pages. Headers appear on
page 1 only, and column positions are identical on every page.

1. **`extract_lines.js`** dumps text runs with page coordinates. It works from
   individual character boxes because PDFKit's own line selections join
   neighbouring cells that share a baseline (it bridges them with one wide space).
2. **`build_dictionary.py`** assigns each run to a column by x position. It
   anchors rows on the one-line Unit cell, which every row has (a few heading rows
   have no account code). It then splits each column's lines into cells with a
   small dynamic program: each cell must be centred on its row and keep the normal
   line pitch. Separate cells beat merged ones, and cells that start mid-sentence
   are penalised. That last rule breaks the half-line ties caused by cells that
   end in an invisible blank line.
3. It normalises the schedule cell, outline label and line kind, and derives a
   best-effort parent from the printed outline.

## Checks done (15 December 2026)

- 4,039 rows, one per Unit cell. 4,030 carry an account code (3,419 distinct;
  codes repeat across schedules) and 9 are headings without a code. The 4,030
  codes match a plain-text count of 18-digit codes in the PDF.
- 82 schedules: BS, IS and 80 numbered schedules (`SCH 1` … `SCH 42`, with letter
  and number variants).
- No unplaced lines. The constant columns (database `DB2`, report `FRP`, format
  `Absolute Amount`) are identical on every row, except one row on page 5 whose
  format is blank in the source.
- No description starts mid-sentence, and every row has one.
- Same output under the system Python 3.9.6 and Python 3.13.
- Pages 98, 112 and 126 were rendered to images and compared row by row with the
  output. Page 98 has squeezed rows, page 112 a regular page, and page 126 a
  heading row without a code.

## Known limits

- **Source quirks are kept as printed:**
  - outline labels such as `(1)` appear as `-1` in names (`outline_label` gives
    `(1)`);
  - a few cells repeat text;
  - some descriptions in squeezed rows (for example page 98) are cut off in the
    source.
- **Frequency is blank for 1,233 rows** (all of pages 55–86, 90–95 and 128–134,
  and parts of six neighbouring pages) because the source leaves those cells
  empty.
- **The hierarchy is inferred, not validated.** `parent_seq` and `depth` come from
  the printed outline. Contra and net lines (allowances, unamortized discounts,
  "- Net") attach to the nearest open line. Validate sums per schedule before
  relying on them for generation.
- **Undocumented codes.** The PDF doesn't define the book codes (0–4) or the
  meaning of special-identifier values (for example Transaction Type `10, 77, 99`).
