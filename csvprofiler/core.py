"""Ties reading, profiling and checking together."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from .issues import Issue, count_by_severity, find_issues, grade, health_score
from .profile import DatasetProfile, cell, profile_rows, read_csv


@dataclass
class Analysis:
    """A finished profile of one file."""

    source: str
    header: List[str]
    rows: List[List[str]]
    profile: DatasetProfile
    issues: List[Issue]
    health: int
    sample_size: int = 10

    @property
    def grade(self) -> str:
        return grade(self.health)

    @property
    def severity_counts(self) -> dict:
        return count_by_severity(self.issues)

    def sample_rows(self) -> List[List[str]]:
        """First N rows, padded to the header width."""
        width = len(self.header)
        output = []
        for row in self.rows[: self.sample_size]:
            padded = [cell(row, index) for index in range(width)]
            output.append(padded)
        return output

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "health_score": self.health,
            "grade": self.grade,
            "severity_counts": self.severity_counts,
            "dataset": self.profile.to_dict(),
            "issues": [issue.to_dict() for issue in self.issues],
            "sample_rows": self.sample_rows(),
        }


def analyze_file(
    path: str,
    max_top: int = 5,
    sample_size: int = 10,
    name: Optional[str] = None,
) -> Analysis:
    """Read and analyze a CSV file. Raises CsvReadError when it cannot be read."""
    header, rows, encoding, ragged, blank = read_csv(path)
    profile = profile_rows(
        header,
        rows,
        ragged=ragged,
        blank=blank,
        encoding=encoding,
        max_top=max_top,
    )
    issues = find_issues(profile, header)
    return Analysis(
        source=name or os.path.basename(path),
        header=header,
        rows=rows,
        profile=profile,
        issues=issues,
        health=health_score(issues),
        sample_size=sample_size,
    )


def analyze_table(
    header: Sequence[str],
    rows: Sequence[Sequence[str]],
    source: str = "table",
    max_top: int = 5,
    sample_size: int = 10,
) -> Analysis:
    """Analyze an in-memory table (used by the tests and by library callers)."""
    header_list = [str(name).strip() for name in header]
    row_list = [list(row) for row in rows]
    profile = profile_rows(header_list, row_list, max_top=max_top)
    issues = find_issues(profile, header_list)
    return Analysis(
        source=source,
        header=header_list,
        rows=row_list,
        profile=profile,
        issues=issues,
        health=health_score(issues),
        sample_size=sample_size,
    )
