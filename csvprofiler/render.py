"""Plain-text summary output for a terminal."""

from __future__ import annotations

from typing import List

from . import __version__
from .core import Analysis
from .profile import ColumnProfile


def _short(value: str, limit: int = 24) -> str:
    text = value.replace("\n", " ").replace("\r", " ")
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "\u2026"


def _column_detail(column: ColumnProfile) -> str:
    if column.kind in ("integer", "float"):
        parts = [f"range {column.min_value}..{column.max_value}"]
        if column.mean is not None:
            parts.append(f"mean {column.mean:,.4g}")
        if column.outlier_count:
            parts.append(f"{column.outlier_count} outliers")
        return ", ".join(parts)
    if column.kind == "date":
        formats = "/".join(column.date_formats) if column.date_formats else "date"
        return f"{column.min_value} to {column.max_value} ({formats})"
    if column.kind == "boolean":
        top = ", ".join(f"{value} ({count})" for value, count in column.top_values[:2])
        return f"top {top}" if top else ""
    if column.kind == "empty":
        return "all values empty"
    if column.kind == "string" and column.distinct == 1:
        return f"constant '{_short(column.top_values[0][0], 30)}'"
    top = ", ".join(f"{_short(value, 18)} ({count})" for value, count in column.top_values[:3])
    if column.max_length is not None and column.min_length != column.max_length:
        return f"len {column.min_length}-{column.max_length}; top {top}"
    return f"top {top}" if top else ""


def render_text(analysis: Analysis) -> str:
    """Build the terminal report."""
    profile = analysis.profile
    lines: List[str] = []
    lines.append(f"Codifyre AI csvprofiler {__version__}")
    lines.append(f"File:   {analysis.source}")
    lines.append(
        f"Shape:  {profile.rows} rows x {profile.column_count} columns "
        f"({profile.total_cells} cells, encoding {profile.encoding})"
    )
    lines.append(
        f"Empty:  {profile.null_cells} cells ({profile.null_rate * 100:.1f}%)   "
        f"duplicate rows: {profile.duplicate_rows}   ragged rows: {profile.ragged_rows}"
    )
    counts = analysis.severity_counts
    lines.append(
        f"Health: {analysis.health}/100 ({analysis.grade})   "
        f"{counts['high']} high, {counts['medium']} medium, {counts['low']} low"
    )
    lines.append("")

    if profile.columns:
        name_width = min(28, max(6, max(len(column.name) for column in profile.columns)))
        header = f"  {'column'.ljust(name_width)}  {'type'.ljust(8)}  {'empty'.rjust(5)}  {'unique'.rjust(6)}  detail"
        lines.append("Columns")
        lines.append(header)
        lines.append("  " + "-" * (len(header) - 2))
        for column in profile.columns:
            lines.append(
                "  "
                + _short(column.name or f"column {column.index + 1}", name_width).ljust(name_width)
                + f"  {column.kind.ljust(8)}"
                + f"  {str(column.nulls).rjust(5)}"
                + f"  {str(column.distinct).rjust(6)}"
                + f"  {_column_detail(column)}"
            )
        lines.append("")

    if analysis.issues:
        lines.append(f"Findings ({len(analysis.issues)})")
        for issue in analysis.issues:
            where = f" [{issue.column}]" if issue.column else ""
            lines.append(f"  {issue.severity.upper():<6} {issue.title}{where}")
            lines.append(f"         {issue.detail}")
    else:
        lines.append("Findings: none. The file is clean by every check.")
    return "\n".join(lines)
