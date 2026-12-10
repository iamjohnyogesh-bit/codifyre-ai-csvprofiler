"""Tests for the data-quality checks and the health score."""

import unittest

from csvprofiler.core import analyze_table
from csvprofiler.issues import (
    count_by_severity,
    find_issues,
    grade,
    health_score,
    Issue,
)
from csvprofiler.profile import profile_rows


def codes(analysis):
    return [issue.code for issue in analysis.issues]


class HeaderChecks(unittest.TestCase):
    def test_duplicate_header(self):
        analysis = analyze_table(["id", "id", "name"], [["1", "2", "Ada"]])
        self.assertIn("duplicate-header", codes(analysis))

    def test_blank_header(self):
        analysis = analyze_table(["id", "", "name"], [["1", "2", "Ada"]])
        self.assertIn("blank-header", codes(analysis))

    def test_padded_header(self):
        analysis = analyze_table(["id", "full  name"], [["1", "Ada"], ["2", "Bob"]])
        self.assertIn("header-whitespace", codes(analysis))


class DatasetChecks(unittest.TestCase):
    def test_duplicate_rows(self):
        rows = [["1", "Ada"]] * 5 + [["2", "Bob"]]
        analysis = analyze_table(["id", "name"], rows)
        self.assertIn("duplicate-rows", codes(analysis))

    def test_ragged_rows(self):
        profile = profile_rows(["a", "b"], [["1"], ["2", "3"]], ragged=1)
        issues = find_issues(profile, ["a", "b"])
        self.assertIn("ragged-rows", [issue.code for issue in issues])

    def test_no_rows(self):
        analysis = analyze_table(["a", "b"], [])
        self.assertIn("no-rows", codes(analysis))

    def test_small_sample(self):
        analysis = analyze_table(["a"], [["1"], ["2"]])
        self.assertIn("small-sample", codes(analysis))


class ColumnChecks(unittest.TestCase):
    def test_mostly_empty_column(self):
        rows = [[""] for _ in range(8)] + [["x"], ["y"]]
        analysis = analyze_table(["note"], rows)
        self.assertIn("high-null-rate", codes(analysis))

    def test_constant_column(self):
        rows = [[str(index), "IN"] for index in range(12)]
        analysis = analyze_table(["id", "country"], rows)
        self.assertIn("constant-column", codes(analysis))

    def test_empty_column(self):
        rows = [[str(index), ""] for index in range(12)]
        analysis = analyze_table(["id", "note"], rows)
        self.assertIn("empty-column", codes(analysis))

    def test_mixed_types(self):
        rows = [[str(index)] for index in range(10)] + [["unknown"]]
        analysis = analyze_table(["amount"], rows)
        self.assertIn("mixed-types", codes(analysis))

    def test_mixed_date_formats(self):
        rows = [["2026-01-01"], ["2026-02-01"], ["03/04/2026"]]
        analysis = analyze_table(["opened"], rows)
        self.assertIn("mixed-date-formats", codes(analysis))

    def test_cell_whitespace(self):
        rows = [[" Ada "], ["Bob"]]
        analysis = analyze_table(["name"], rows)
        self.assertIn("cell-whitespace", codes(analysis))

    def test_numeric_outliers(self):
        rows = [[str(number)] for number in range(1, 13)] + [["9000"]]
        analysis = analyze_table(["qty"], rows)
        self.assertIn("numeric-outliers", codes(analysis))

    def test_negative_measure(self):
        rows = [[str(number)] for number in range(10, 22)] + [["-5"]]
        analysis = analyze_table(["total_amount"], rows)
        self.assertIn("negative-measure", codes(analysis))

    def test_candidate_key(self):
        rows = [[f"key-{index}", "x"] for index in range(12)]
        analysis = analyze_table(["record_id", "label"], rows)
        self.assertIn("candidate-key", codes(analysis))


class HealthScoreTests(unittest.TestCase):
    def test_clean_file_scores_100(self):
        rows = [[str(index), f"name-{index}", f"2026-01-{(index % 28) + 1:02d}"] for index in range(30)]
        analysis = analyze_table(["id", "name", "created"], rows)
        self.assertEqual(analysis.issues, [])
        self.assertEqual(analysis.health, 100)
        self.assertEqual(analysis.grade, "excellent")

    def test_penalties_are_weighted(self):
        issues = [
            Issue("a", "high", "t", "d"),
            Issue("b", "medium", "t", "d"),
            Issue("c", "low", "t", "d"),
        ]
        self.assertEqual(health_score(issues), 100 - 10 - 5 - 2)

    def test_score_never_negative(self):
        issues = [Issue(f"c{index}", "high", "t", "d") for index in range(20)]
        self.assertEqual(health_score(issues), 0)

    def test_grade_boundaries(self):
        self.assertEqual(grade(95), "excellent")
        self.assertEqual(grade(80), "good")
        self.assertEqual(grade(60), "fair")
        self.assertEqual(grade(10), "poor")

    def test_counts_by_severity(self):
        issues = [Issue("a", "high", "t", "d"), Issue("b", "high", "t", "d"), Issue("c", "low", "t", "d")]
        self.assertEqual(count_by_severity(issues), {"high": 2, "medium": 0, "low": 1})

    def test_issues_sorted_by_severity(self):
        analysis = analyze_table(["id", " note"], [["1", " a "], ["1", " a "]])
        severities = [issue.severity for issue in analysis.issues]
        order = {"high": 0, "medium": 1, "low": 2}
        self.assertEqual(severities, sorted(severities, key=lambda value: order[value]))


if __name__ == "__main__":
    unittest.main()
