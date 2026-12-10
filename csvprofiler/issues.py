"""Data-quality checks that run over a DatasetProfile."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from .profile import DATE_LIKE_NAME_HINTS, ColumnProfile, DatasetProfile

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
SEVERITY_WEIGHT = {"high": 10, "medium": 5, "low": 2}

# Columns that look like an identifier rather than a measure.
_ID_NAME_RE = re.compile(r"(^id$|_id$|^key$|_key$|^code$|_code$|^ref$|_ref$)", re.IGNORECASE)
_WHITESPACE_NAME_RE = re.compile(r"(^\s|\s$|\s{2,})")


@dataclass
class Issue:
    """One finding, with enough detail to act on without opening the file."""

    code: str
    severity: str
    title: str
    detail: str
    column: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "column": self.column,
        }


def _percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def _check_header(header: Sequence[str], issues: List[Issue]) -> None:
    if not header:
        return
    seen: Dict[str, int] = {}
    for name in header:
        seen[name] = seen.get(name, 0) + 1
    duplicates = [name for name, count in seen.items() if count > 1]
    if duplicates:
        issues.append(
            Issue(
                code="duplicate-header",
                severity="high",
                title="Duplicate column names",
                detail="Repeated header names: " + ", ".join(repr(name) for name in duplicates)
                + ". Most tools keep only the last column with that name.",
            )
        )
    blanks = [str(index + 1) for index, name in enumerate(header) if not name.strip()]
    if blanks:
        issues.append(
            Issue(
                code="blank-header",
                severity="high",
                title="Unnamed columns",
                detail="Column position(s) " + ", ".join(blanks) + " have no header name.",
            )
        )
    padded = [name for name in header if name and _WHITESPACE_NAME_RE.search(name)]
    if padded:
        issues.append(
            Issue(
                code="header-whitespace",
                severity="low",
                title="Whitespace in column names",
                detail="These headers carry padding or double spaces: "
                + ", ".join(repr(name) for name in padded)
                + ". Lookups by name will fail elsewhere.",
            )
        )


def _check_columns(profile: DatasetProfile, issues: List[Issue]) -> None:
    for column in profile.columns:
        label = column.name or f"column {column.index + 1}"

        if column.kind == "empty":
            issues.append(
                Issue(
                    code="empty-column",
                    severity="medium",
                    title="Column has no values",
                    detail=f"'{label}' is empty for all {profile.rows} rows.",
                    column=label,
                )
            )
            continue

        if column.null_rate >= 0.5:
            issues.append(
                Issue(
                    code="high-null-rate",
                    severity="high",
                    title="Mostly empty column",
                    detail=f"'{label}' is empty in {column.nulls} of {column.total} rows ({_percent(column.null_rate)}).",
                    column=label,
                )
            )
        elif column.null_rate >= 0.2:
            issues.append(
                Issue(
                    code="null-rate",
                    severity="medium",
                    title="Many empty cells",
                    detail=f"'{label}' is empty in {column.nulls} of {column.total} rows ({_percent(column.null_rate)}).",
                    column=label,
                )
            )

        if column.non_null > 1 and column.distinct == 1:
            issues.append(
                Issue(
                    code="constant-column",
                    severity="medium",
                    title="Single-value column",
                    detail=f"'{label}' holds the same value ('{column.top_values[0][0]}') in every non-empty row, so it carries no information.",
                    column=label,
                )
            )

        if column.parse_failures:
            issues.append(
                Issue(
                    code="mixed-types",
                    severity="medium",
                    title="Values that do not match the column type",
                    detail=f"'{label}' looks like {column.kind} but {column.parse_failures} value(s) do not parse as one. Example: "
                    + ", ".join(repr(value) for value in (column.failure_samples or column.samples[:2])) + ".",
                    column=label,
                )
            )

        if column.whitespace_cells:
            issues.append(
                Issue(
                    code="cell-whitespace",
                    severity="low",
                    title="Padded cell values",
                    detail=f"'{label}' has {column.whitespace_cells} value(s) with leading or trailing spaces. Joins and grouping will miss matches.",
                    column=label,
                )
            )

        if column.kind == "date" and len(column.date_formats) > 1:
            issues.append(
                Issue(
                    code="mixed-date-formats",
                    severity="medium",
                    title="More than one date format",
                    detail=f"'{label}' mixes formats: " + ", ".join(column.date_formats)
                    + ". Parse with one format and the rest become null.",
                    column=label,
                )
            )

        if column.outlier_count:
            issues.append(
                Issue(
                    code="numeric-outliers",
                    severity="low",
                    title="Numeric outliers",
                    detail=f"'{label}' has {column.outlier_count} value(s) outside 1.5x the interquartile range (min {column.min_value}, max {column.max_value}).",
                    column=label,
                )
            )

        if column.kind in ("integer", "float") and column.min_value is not None:
            if column.min_value.startswith("-"):
                name = column.name.lower()
                if any(hint in name for hint in ("amount", "price", "total", "qty", "quantity", "count", "paid")):
                    issues.append(
                        Issue(
                            code="negative-measure",
                            severity="low",
                            title="Negative values in a measure",
                            detail=f"'{label}' drops to {column.min_value}. Confirm negatives are valid (credits, refunds) rather than a sign error.",
                            column=label,
                        )
                    )


def _check_dataset(profile: DatasetProfile, issues: List[Issue]) -> None:
    if profile.rows == 0:
        issues.append(
            Issue(
                code="no-rows",
                severity="high",
                title="No data rows",
                detail="The file has a header but no rows.",
            )
        )
        return

    if profile.duplicate_rows:
        rate = profile.duplicate_rows / profile.rows
        issues.append(
            Issue(
                code="duplicate-rows",
                severity="high" if rate >= 0.02 else "medium",
                title="Duplicate rows",
                detail=f"{profile.duplicate_rows} of {profile.rows} rows ({_percent(rate)}) repeat an earlier row exactly.",
            )
        )

    if profile.ragged_rows:
        issues.append(
            Issue(
                code="ragged-rows",
                severity="medium",
                title="Rows with the wrong number of fields",
                detail=f"{profile.ragged_rows} row(s) do not match the {profile.column_count}-column header. They are usually a sign of an unescaped comma or line break.",
            )
        )

    if profile.blank_rows:
        issues.append(
            Issue(
                code="blank-rows",
                severity="low",
                title="Blank rows skipped",
                detail=f"{profile.blank_rows} empty row(s) were ignored while profiling.",
            )
        )

    if profile.rows < 10:
        issues.append(
            Issue(
                code="small-sample",
                severity="low",
                title="Very small dataset",
                detail=f"Only {profile.rows} row(s); rates and outliers are unreliable at this size.",
            )
        )

    # A column that is unique in every row and named like a key is worth knowing about.
    for column in profile.columns:
        if column.kind == "string" and column.non_null == profile.rows and column.unique_ratio == 1.0:
            if _ID_NAME_RE.search(column.name or ""):
                issues.append(
                    Issue(
                        code="candidate-key",
                        severity="low",
                        title="Possible primary key",
                        detail=f"'{column.name}' is unique across all rows and named like an identifier.",
                        column=column.name,
                    )
                )
        elif column.kind == "integer" and column.non_null == profile.rows and column.unique_ratio == 1.0:
            if _ID_NAME_RE.search(column.name or "") or any(
                hint in (column.name or "").lower() for hint in DATE_LIKE_NAME_HINTS
            ):
                pass  # numeric ids and timestamps are not worth a separate note


def find_issues(profile: DatasetProfile, header: Sequence[str]) -> List[Issue]:
    """Run every check and return issues sorted by severity."""
    issues: List[Issue] = []
    _check_header(header, issues)
    _check_dataset(profile, issues)
    _check_columns(profile, issues)
    issues.sort(key=lambda issue: (SEVERITY_ORDER.get(issue.severity, 3), issue.code, issue.column or ""))
    return issues


def count_by_severity(issues: Sequence[Issue]) -> Dict[str, int]:
    counts = {"high": 0, "medium": 0, "low": 0}
    for issue in issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    return counts


def health_score(issues: Sequence[Issue]) -> int:
    """0-100 score: each finding costs points, weighted by severity."""
    penalty = sum(SEVERITY_WEIGHT.get(issue.severity, 1) for issue in issues)
    return max(0, min(100, 100 - penalty))


def grade(score: int) -> str:
    if score >= 90:
        return "excellent"
    if score >= 75:
        return "good"
    if score >= 50:
        return "fair"
    return "poor"


def grade_color(score: int) -> str:
    if score >= 90:
        return "#2ea043"
    if score >= 75:
        return "#3fb950"
    if score >= 50:
        return "#d29922"
    return "#f85149"
