"""CSV reading, type inference and per-column profiling.

Everything here is standard library only, so the tool runs anywhere Python 3.9+
is installed with nothing to pip install.
"""

from __future__ import annotations

import csv
import datetime as dt
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

# Cell values that mean "no value". Compared case-insensitively after stripping.
NULL_TOKENS = frozenset({"", "na", "n/a", "nan", "null", "none", "nil", "-", "--"})

_TRUE_TOKENS = frozenset({"true", "yes", "y", "t", "false", "no", "n", "f"})
_TRUE_ONLY = frozenset({"true", "yes", "y", "t"})
_FALSE_ONLY = frozenset({"false", "no", "n", "f"})

# (name, strptime format). ISO values are handled separately because Python's
# fromisoformat covers offsets and fractional seconds that strptime is clumsy with.
DATE_FORMATS: Tuple[Tuple[str, str], ...] = (
    ("yyyy-mm-dd", "%Y-%m-%d"),
    ("yyyy/mm/dd", "%Y/%m/%d"),
    ("dd-mm-yyyy", "%d-%m-%Y"),
    ("mm/dd/yyyy", "%m/%d/%Y"),
    ("dd Mon yyyy", "%d %b %Y"),
    ("Mon dd, yyyy", "%b %d, %Y"),
    ("dd-Mon-yyyy", "%d-%b-%Y"),
    ("yyyy-mm", "%Y-%m"),
)

DATE_LIKE_NAME_HINTS = (
    "date",
    "day",
    "time",
    "created",
    "updated",
    "opened",
    "closed",
    "posted",
    "due",
)


def is_null(value: str) -> bool:
    """True when a raw cell should be treated as missing."""
    return value.strip().lower() in NULL_TOKENS


def _is_int(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    body = text[1:] if text[0] in "+-" else text
    return body.isdigit()


def _is_float(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    try:
        number = float(text)
    except ValueError:
        return False
    return number == number and number not in (float("inf"), float("-inf"))


def _is_bool(value: str) -> bool:
    return value.strip().lower() in _TRUE_TOKENS


def _is_email(value: str) -> bool:
    text = value.strip()
    if text.count("@") != 1 or any(ch.isspace() for ch in text):
        return False
    local, _, domain = text.partition("@")
    if not local or "." not in domain:
        return False
    tld = domain.rsplit(".", 1)[-1]
    return len(tld) >= 2 and tld.isalpha()


def _is_url(value: str) -> bool:
    text = value.strip().lower()
    if not text.startswith(("http://", "https://", "ftp://")):
        return False
    rest = text.split("://", 1)[1]
    return bool(rest) and " " not in rest and "." in rest.split("/")[0]


def _is_uuid(value: str) -> bool:
    text = value.strip()
    if len(text) != 36:
        return False
    groups = text.split("-")
    if [len(part) for part in groups] != [8, 4, 4, 4, 12]:
        return False
    return all(ch in "0123456789abcdefABCDEF" for ch in text.replace("-", ""))


def parse_date(value: str) -> Tuple[Optional[str], Optional[dt.datetime]]:
    """Parse a date/datetime cell.

    Returns (format name, datetime) or (None, None) when the value is not a date.
    ISO 8601 is tried first because it is unambiguous.
    """
    text = value.strip()
    if not text:
        return None, None

    iso_candidate = text.replace("Z", "+00:00") if text.endswith("Z") else text
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        try:
            parsed = dt.datetime.fromisoformat(iso_candidate)
        except ValueError:
            parsed = None
        if parsed is not None:
            has_time = "T" in text or " " in text
            return ("iso-datetime" if has_time else "iso-date"), parsed

    for name, fmt in DATE_FORMATS:
        if name in ("yyyy-mm-dd", "yyyy-mm"):
            continue  # already covered by the ISO branch
        try:
            return name, dt.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None, None


_PREDICATES = (
    ("boolean", _is_bool),
    ("integer", _is_int),
    ("float", _is_float),
    ("date", lambda value: parse_date(value)[0] is not None),
    ("email", _is_email),
    ("url", _is_url),
    ("uuid", _is_uuid),
)


PREDICATES_BY_KIND = {name: predicate for name, predicate in _PREDICATES}


def infer_type(values: Sequence[str]) -> Tuple[str, int]:
    """Infer a column's type from its non-null values.

    Returns (kind, failures) where failures counts values that do not fit the
    chosen kind. A small number of stragglers is tolerated (up to 10% of the
    column) so one typo does not turn a numeric column into free text.
    """
    cleaned = [value.strip() for value in values if not is_null(value)]
    if not cleaned:
        return "empty", 0

    for kind, predicate in _PREDICATES:
        if all(predicate(value) for value in cleaned):
            return kind, 0

    tolerance = max(1, len(cleaned) // 10)
    for kind, predicate in _PREDICATES:
        misses = sum(1 for value in cleaned if not predicate(value))
        if misses <= tolerance:
            return kind, misses
    return "string", 0


def _fmt_number(value: float) -> str:
    if value == int(value) and abs(value) < 1e15:
        return str(int(value))
    return f"{value:,.6g}"


@dataclass
class ColumnProfile:
    """Everything the profiler learned about one column."""

    name: str
    index: int
    kind: str
    non_null: int
    nulls: int
    distinct: int
    top_values: List[Tuple[str, int]]
    min_value: Optional[str] = None
    max_value: Optional[str] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    stdev: Optional[float] = None
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    whitespace_cells: int = 0
    parse_failures: int = 0
    failure_samples: List[str] = field(default_factory=list)
    date_formats: List[str] = field(default_factory=list)
    outlier_count: int = 0
    samples: List[str] = field(default_factory=list)
    numeric_values: List[float] = field(default_factory=list, repr=False)

    @property
    def total(self) -> int:
        return self.non_null + self.nulls

    @property
    def null_rate(self) -> float:
        return self.nulls / self.total if self.total else 0.0

    @property
    def unique_ratio(self) -> float:
        return self.distinct / self.non_null if self.non_null else 0.0

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "index": self.index,
            "kind": self.kind,
            "non_null": self.non_null,
            "nulls": self.nulls,
            "null_rate": round(self.null_rate, 4),
            "distinct": self.distinct,
            "unique_ratio": round(self.unique_ratio, 4),
            "top_values": [{"value": value, "count": count} for value, count in self.top_values],
            "min": self.min_value,
            "max": self.max_value,
            "mean": None if self.mean is None else round(self.mean, 6),
            "median": None if self.median is None else round(self.median, 6),
            "stdev": None if self.stdev is None else round(self.stdev, 6),
            "min_length": self.min_length,
            "max_length": self.max_length,
            "whitespace_cells": self.whitespace_cells,
            "parse_failures": self.parse_failures,
            "failure_samples": list(self.failure_samples),
            "date_formats": list(self.date_formats),
            "outliers": self.outlier_count,
            "samples": list(self.samples),
        }


def _numeric_stats(column: ColumnProfile, numbers: List[float]) -> None:
    column.mean = statistics.fmean(numbers)
    column.median = statistics.median(numbers)
    if len(numbers) > 1:
        column.stdev = statistics.stdev(numbers)
    if len(numbers) >= 8:
        quartiles = statistics.quantiles(numbers, n=4)
        q1, q3 = quartiles[0], quartiles[2]
        spread = q3 - q1
        low = q1 - 1.5 * spread
        high = q3 + 1.5 * spread
        column.outlier_count = sum(1 for number in numbers if number < low or number > high)


def profile_column(
    name: str,
    index: int,
    values: Sequence[str],
    max_top: int = 5,
    max_samples: int = 3,
) -> ColumnProfile:
    """Profile one column of raw string cells."""
    kind, failures = infer_type(values)

    present = [value for value in values if not is_null(value)]
    stripped = [value.strip() for value in present]
    nulls = len(values) - len(present)
    counts = Counter(stripped)
    top_values = counts.most_common(max_top)

    column = ColumnProfile(
        name=name,
        index=index,
        kind=kind,
        non_null=len(present),
        nulls=nulls,
        distinct=len(counts),
        top_values=top_values,
        whitespace_cells=sum(1 for value in present if value != value.strip()),
        parse_failures=failures,
        samples=stripped[:max_samples],
    )

    if failures:
        predicate = PREDICATES_BY_KIND.get(kind)
        if predicate is not None:
            column.failure_samples = [value for value in stripped if not predicate(value)][:3]

    if present:
        lengths = [len(value) for value in present]
        column.min_length = min(lengths)
        column.max_length = max(lengths)

    if kind in ("integer", "float") and present:
        numbers: List[float] = []
        for value in stripped:
            try:
                numbers.append(float(value))
            except ValueError:
                continue
        if numbers:
            column.numeric_values = numbers
            column.min_value = _fmt_number(min(numbers))
            column.max_value = _fmt_number(max(numbers))
            _numeric_stats(column, numbers)

    elif kind == "date" and present:
        parsed: List[Tuple[str, dt.datetime]] = []
        for value in stripped:
            fmt, moment = parse_date(value)
            if moment is not None:
                parsed.append((fmt or "unknown", moment))
        if parsed:
            column.date_formats = sorted({fmt for fmt, _ in parsed})
            earliest = min(moment for _, moment in parsed)
            latest = max(moment for _, moment in parsed)
            column.min_value = earliest.strftime("%Y-%m-%d")
            column.max_value = latest.strftime("%Y-%m-%d")

    return column


@dataclass
class DatasetProfile:
    """Profile of a whole CSV file."""

    rows: int
    columns: List[ColumnProfile]
    duplicate_rows: int = 0
    ragged_rows: int = 0
    blank_rows: int = 0
    encoding: str = "utf-8"

    @property
    def column_count(self) -> int:
        return len(self.columns)

    @property
    def total_cells(self) -> int:
        return self.rows * self.column_count

    @property
    def null_cells(self) -> int:
        return sum(column.nulls for column in self.columns)

    @property
    def null_rate(self) -> float:
        return self.null_cells / self.total_cells if self.total_cells else 0.0

    def to_dict(self) -> dict:
        return {
            "rows": self.rows,
            "columns": self.column_count,
            "cells": self.total_cells,
            "null_cells": self.null_cells,
            "null_rate": round(self.null_rate, 4),
            "duplicate_rows": self.duplicate_rows,
            "ragged_rows": self.ragged_rows,
            "blank_rows": self.blank_rows,
            "encoding": self.encoding,
            "column_profiles": [column.to_dict() for column in self.columns],
        }


class CsvReadError(Exception):
    """Raised when a file cannot be read as CSV."""


def read_csv(path: str) -> Tuple[List[str], List[List[str]], str, int, int]:
    """Read a CSV file.

    Returns (header, rows, encoding_used, ragged_row_count, blank_row_count).
    Rows are returned with their original width; callers use ``cell()`` to read
    a column safely even when a row is short.
    """
    last_error: Optional[Exception] = None
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                reader = csv.reader(handle)
                try:
                    header = next(reader)
                except StopIteration:
                    return [], [], encoding, 0, 0
                raw_rows = [row for row in reader]
        except UnicodeDecodeError as error:
            last_error = error
            continue
        except FileNotFoundError as error:
            raise CsvReadError(f"no such file: {path}") from error
        except IsADirectoryError as error:
            raise CsvReadError(f"not a file: {path}") from error
        except OSError as error:
            raise CsvReadError(f"cannot read {path}: {error}") from error
        break
    else:  # pragma: no cover - latin-1 decodes anything, kept as a safety net
        raise CsvReadError(f"cannot decode {path}: {last_error}")

    header = [name.strip() for name in header]
    rows: List[List[str]] = []
    ragged = 0
    blank = 0
    width = len(header)
    for row in raw_rows:
        if all(not cell.strip() for cell in row):
            blank += 1
            continue
        if len(row) != width:
            ragged += 1
        rows.append(row)
    return header, rows, encoding, ragged, blank


def cell(row: Sequence[str], index: int) -> str:
    """Return a cell by index, or an empty string when the row is short."""
    if index < len(row):
        return row[index]
    return ""


def profile_rows(
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    ragged: int = 0,
    blank: int = 0,
    encoding: str = "utf-8",
    max_top: int = 5,
) -> DatasetProfile:
    """Build a DatasetProfile from an in-memory table."""
    columns = [
        profile_column(name, index, [cell(row, index) for row in rows], max_top=max_top)
        for index, name in enumerate(header)
    ]

    seen = Counter()
    for row in rows:
        key = tuple(value.strip() for value in row)
        seen[key] += 1
    duplicate_rows = sum(count - 1 for count in seen.values() if count > 1)

    return DatasetProfile(
        rows=len(rows),
        columns=columns,
        duplicate_rows=duplicate_rows,
        ragged_rows=ragged,
        blank_rows=blank,
        encoding=encoding,
  )
