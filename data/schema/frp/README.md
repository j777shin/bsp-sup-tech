# FRP schema (banks)

Generated from BSP's *Financial Reporting Package for Banks* data dictionary by
[`tools/frp_dictionary`](../../../tools/frp_dictionary/README.md). Do not edit by
hand: rebuild instead. This is a **schema**, with no bank data in it.

## `frp_accounts.csv`: one row per dictionary line, in printed order

| Column | Meaning |
|---|---|
| `seq` | Row number in printed order; the key for `parent_seq` |
| `schedule` | `BS`, `IS` or `SCH n`; for multi-variant cells, the main schedule |
| `account_code` | 18-digit FRP account code; empty on 9 heading rows. The same code can appear in several schedules |
| `parent_seq` | `seq` of the parent line in the printed outline (best effort, see limits) |
| `depth` | Outline depth within the schedule, 0 = top |
| `line_kind` | `item`, `total`, `subtotal`, `net`, `allowance`, `adjustment` or `heading` |
| `outline_label` | Leading label such as `(1)`, `a.`, `A.`; `-1` in the source is read as `(1)` |
| `account_name` | Line name as printed |
| `special_field`, `special_values` | Special identifier, e.g. `Transaction Type` with allowed values `10, 77, 99` |
| `book_codes` | Books the line applies to, e.g. `0, 1, 2, 3, 4` (meaning not stated in the source) |
| `frequency` | Reporting frequency by bank type (UKB, TB, RCB); blank where the source leaves it empty (1,233 rows, mostly pages 55–86, 90–95, 128–134) |
| `unit`, `format` | `PHP/US$` or `PHP`; `Absolute Amount` |
| `description` | Account description as printed |
| `schedules` | Every schedule variant in the cell, e.g. `SCH 11A;SCH 11A1;…;SCH 11A4` |
| `system`, `database`, `report` | Constant source fields (`Supervisory Reporting Systems`, `DB2`, `FRP`) |
| `page`, `row_on_page` | Where the line is in the PDF, for checking |

## `frp_schedules.csv`: one row per schedule

Row and code counts, page range, variants, special identifiers, frequencies and
the first line of each of the 82 schedules.

## `extraction_problems.txt`

Lines the builder could not place in a row. Empty for the current build.
