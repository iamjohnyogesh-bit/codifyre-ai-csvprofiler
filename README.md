# Codifyre AI csvprofiler

**Point it at a CSV, get a data-quality verdict in one command.**

`csvprofiler` reads a comma-separated file, works out what each column actually
contains, and reports the problems that quietly break analysis: duplicate rows,
columns that are mostly empty, dates in two formats, numbers with a stray value,
padded text that will not join. You get three outputs from the same run: a
terminal summary, JSON for scripts, and a single-file HTML dashboard you can
email to someone who does not have Python.

No dependencies. No build step. Python 3.9+ and the standard library.

---

## Why this exists

Every data task starts with a CSV somebody exported from somewhere. The export
looks fine until an aggregation is wrong because `2026-01-05` and `05/01/2026`
both landed in the same column, or a join silently drops rows because one side
has `" IN"` and the other has `"IN"`. Those defects are cheap to find up front
and expensive to find after a report goes out.

`csvprofiler` answers, per column and for the file as a whole:

- What type is this column really? (integer, float, boolean, date, email, URL, UUID, text)
- How much of it is empty, and is that enough to matter?
- Does any value contradict the column's type?
- Are there exact duplicate rows?
- Are there rows with the wrong number of fields (an unescaped comma)?
- Are dates stored in more than one format?
- Are there numeric outliers, or negative values in a column that looks like a measure?
- Are there padded values that will break grouping and joins?

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-csvprofiler.git
cd codifyre-ai-csvprofiler

# terminal summary + HTML dashboard
python3 -m csvprofiler profile examples/orders_raw.csv --out report.html

# open the dashboard (macOS: open, Linux: xdg-open, Windows: start)
open report.html
```

That is the whole install. There is nothing to `pip install`.

Optional: install the `csvprofiler` console script instead of typing `python -m`.

```bash
pip install -e .
csvprofiler profile examples/orders_raw.csv --out report.html
```

## What the terminal output looks like

Real output for `examples/orders_raw.csv`, a 42-row order export seeded with the
usual mess (two duplicated rows, mixed date formats, padded names, one bad email,
a refund, a corporate bulk order):

```text
Codifyre AI csvprofiler 1.0.0
File:   orders_raw.csv
Shape:  42 rows x 9 columns (378 cells, encoding utf-8-sig)
Empty:  39 cells (10.3%)   duplicate rows: 2   ragged rows: 0
Health: 58/100 (fair)   2 high, 2 medium, 6 low

Columns
  column         type      empty  unique  detail
  ----------------------------------------------
  order_id       integer       0      40  range 1001..1040, mean 1,020
  customer_name  string        0      40  len 8-15; top Vikram Rao (2), Imran Sheikh (2), Ada Sharma (1)
  email          email         0      40  len 12-25; top vikram.rao@exampl… (2), imran.sheikh@exam… (2), ada.sharma@exampl… (1)
  country        string        0       4  len 2-5; top IN (39), US (1), in (1)
  opened_date    date          0      40  2026-01-05 to 2026-04-26 (iso-date/mm/dd/yyyy)
  amount         float         2      38  range -450..85000, mean 4,601, 3 outliers
  quantity       integer       3       6  range 1..40, mean 2.846, 5 outliers
  status         string        0       4  len 4-9; top paid (36), shipped (3), refunded (2)
  notes          string       34       8  len 10-30; top express shipping (1), damaged item (1), missing amount (1)

Findings (10)
  HIGH   Duplicate rows
         2 of 42 rows (4.8%) repeat an earlier row exactly.
  HIGH   Mostly empty column [notes]
         'notes' is empty in 34 of 42 rows (81.0%).
  MEDIUM More than one date format [opened_date]
         'opened_date' mixes formats: iso-date, mm/dd/yyyy. Parse with one format and the rest become null.
  MEDIUM Values that do not match the column type [email]
         'email' looks like email but 1 value(s) do not parse as one. Example: 'not-an-email'.
  LOW    Padded cell values [country]
         'country' has 1 value(s) with leading or trailing spaces. Joins and grouping will miss matches.
  LOW    Padded cell values [customer_name]
         'customer_name' has 2 value(s) with leading or trailing spaces. Joins and grouping will miss matches.
  LOW    Padded cell values [email]
         'email' has 1 value(s) with leading or trailing spaces. Joins and grouping will miss matches.
  LOW    Negative values in a measure [amount]
         'amount' drops to -450. Confirm negatives are valid (credits, refunds) rather than a sign error.
  LOW    Numeric outliers [amount]
         'amount' has 3 value(s) outside 1.5x the interquartile range (min -450, max 85000).
  LOW    Numeric outliers [quantity]
         'quantity' has 5 value(s) outside 1.5x the interquartile range (min 1, max 40).
```

## The HTML dashboard

`--out report.html` writes one self-contained file: no CDN, no fonts, no
JavaScript bundles, nothing to fetch. It opens offline, survives being emailed as
an attachment, and renders in any modern browser.

- **Health score** for the file with a grade (excellent / good / fair / poor)
- **Summary cards**: rows, columns, empty-cell rate, duplicate rows, ragged rows, findings
- **Findings** sorted by severity, each with the column it affects and what to do about it
- **Columns table**: inferred type, empty count with a rate bar, distinct count, range or length, most common values
- **First rows**: the raw sample, so the report is readable without the original file
- **Dark theme by default**, with a light toggle. The choice is remembered in
  `localStorage`, wrapped so a blocked-storage browser still renders the report.

## Other ways to run it

JSON, for pipelines and CI:

```bash
python3 -m csvprofiler profile examples/orders_raw.csv --json
```

```json
{
  "source": "orders_raw.csv",
  "health_score": 58,
  "grade": "fair",
  "severity_counts": { "high": 2, "medium": 2, "low": 6 },
  "dataset": { "rows": 42, "columns": 9, "null_rate": 0.1032, "...": "..." },
  "issues": [{ "code": "duplicate-rows", "severity": "high", "title": "Duplicate rows" }],
  "sample_rows": [["1001", "Ada Sharma ", "ada.sharma@example.com"]]
}
```

As a library:

```python
from csvprofiler.core import analyze_file

analysis = analyze_file("orders.csv")
print(analysis.health, analysis.grade)          # 58 fair
for issue in analysis.issues:
    print(issue.severity, issue.title, issue.column)
```

Useful flags:

| flag | meaning |
| --- | --- |
| `-o, --out PATH` | write the self-contained HTML dashboard |
| `--json` | print the full result as JSON instead of the text summary |
| `--top N` | most-common values kept per column (default 5) |
| `--sample N` | rows shown in the HTML sample table (default 10) |
| `--quiet` | print nothing on success, useful in scripts |

Exit codes: `0` the file was profiled (findings do not change the code), `2` the
file could not be read or the arguments were wrong.

## What it checks

| code | severity | what it means |
| --- | --- | --- |
| `no-rows` | high | header only, no data |
| `duplicate-header` | high | two columns share a name |
| `blank-header` | high | a column has no name |
| `duplicate-rows` | high / medium | rows that repeat an earlier row exactly (high at 2% or more) |
| `high-null-rate` | high | column empty in 50% or more of rows |
| `null-rate` | medium | column empty in 20% to 50% of rows |
| `empty-column` | medium | column has no values at all |
| `constant-column` | medium | every row holds the same value |
| `mixed-types` | medium | values that do not parse as the column's inferred type |
| `mixed-date-formats` | medium | more than one date format in one column |
| `ragged-rows` | medium | rows whose field count differs from the header |
| `cell-whitespace` | low | leading or trailing spaces in values |
| `header-whitespace` | low | padding or double spaces in column names |
| `numeric-outliers` | low | values outside 1.5x the interquartile range |
| `negative-measure` | low | negative values in an amount/quantity-style column |
| `blank-rows` | low | empty rows ignored while profiling |
| `small-sample` | low | fewer than 10 rows, so rates are unreliable |
| `candidate-key` | low | a column that is unique in every row and named like an id |

## How the numbers are made

**Type inference** runs over non-null cells in this order: boolean, integer,
float, date, email, URL, UUID, then text. A column is typed as the first kind
that fits *all* values. If none fits cleanly, the first kind that fits at least
90% wins and the leftovers are reported as `mixed-types`, so one typo does not
turn a numeric column into free text. Booleans are only `true/false/yes/no/y/n`;
`0` and `1` stay integers because they are usually counts.

**Health score** starts at 100 and subtracts 10 per high finding, 5 per medium
and 2 per low, floored at 0. 90+ is excellent, 75+ good, 50+ fair, below that poor.

**Outliers** use the interquartile range: values below Q1 - 1.5xIQR or above
Q3 + 1.5xIQR. Needs at least 8 values, otherwise the check is skipped.

**Duplicate rows** compare the trimmed full row, so a difference in padding alone
still counts as a duplicate.

## Project layout

```text
csvprofiler/
  __init__.py        version
  __main__.py        python -m csvprofiler
  cli.py             argument parsing, exit codes, file writing
  core.py            Analysis object, analyze_file / analyze_table
  profile.py         CSV reading, type inference, per-column statistics
  issues.py          the checks, severity weighting, health score
  render.py          terminal summary
  report.py          self-contained HTML dashboard
examples/
  orders_raw.csv     a deliberately messy 42-row order export
tests/
  test_profile.py    reading, inference, statistics
  test_issues.py     every check plus the health score
  test_report.py     HTML and text rendering, escaping
  test_cli.py        end-to-end CLI behaviour
```

## Tests

73 unit and end-to-end tests, standard library `unittest`, no test dependencies:

```bash
python3 -m unittest discover -s tests -t . -v
```

## License

MIT. Copyright (c) 2026 Yogesh Ramasubbu. See [LICENSE](LICENSE).

---

Built by [Codifyre AI](https://github.com/iamjohnyogesh-bit).
