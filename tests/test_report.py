"""Tests for the HTML dashboard and the text renderer."""

import datetime as dt
import unittest

from csvprofiler.core import analyze_table
from csvprofiler.render import render_text
from csvprofiler.report import build_report


def sample_analysis():
    rows = [
        ["1001", "  Ada Lovelace ", "2026-01-05", "250.00"],
        ["1002", "Grace Hopper", "2026-02-11", "120.50"],
        ["1002", "Grace Hopper", "2026-02-11", "120.50"],
        ["1003", "", "03/04/2026", "90"],
    ]
    return analyze_table(["order_id", "customer", "opened", "amount"], rows, source="sample.csv")


class HtmlReportTests(unittest.TestCase):
    def setUp(self):
        self.analysis = sample_analysis()
        self.html = build_report(self.analysis, generated_at=dt.datetime(2026, 12, 10, 9, 30))

    def test_document_shell(self):
        self.assertTrue(self.html.startswith("<!DOCTYPE html>"))
        self.assertIn("<title>csvprofiler report - sample.csv</title>", self.html)
        self.assertIn("</html>", self.html)

    def test_branding_and_license(self):
        self.assertIn("Codifyre AI", self.html)
        self.assertIn("MIT licensed", self.html)

    def test_theme_toggle_present(self):
        self.assertIn('id="theme-toggle"', self.html)
        self.assertIn("localStorage", self.html)
        self.assertIn("body.classList.toggle('light')", self.html)
        self.assertIn("try {", self.html)

    def test_dark_is_default(self):
        # The light class is only added by the script when the visitor chose it.
        self.assertNotIn('<body class="light"', self.html)

    def test_health_and_counts_rendered(self):
        self.assertIn(f">{self.analysis.health}</div>", self.html)
        self.assertIn(self.analysis.grade, self.html)

    def test_findings_rendered(self):
        self.assertIn("Findings", self.html)
        for issue in self.analysis.issues:
            self.assertIn(issue.title.replace("&", "&amp;"), self.html)

    def test_sample_rows_rendered(self):
        self.assertIn("Ada Lovelace", self.html)
        self.assertIn("Grace Hopper", self.html)

    def test_values_are_escaped(self):
        analysis = analyze_table(["payload"], [["<script>alert(1)</script>"], ["ok"]])
        page = build_report(analysis)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_single_file_no_external_assets(self):
        for marker in ("<link", "src=\"http", "@import"):
            self.assertNotIn(marker, self.html)

    def test_timestamp_rendered(self):
        self.assertIn("2026-12-10 09:30", self.html)


class TextRenderTests(unittest.TestCase):
    def setUp(self):
        self.analysis = sample_analysis()
        self.text = render_text(self.analysis)

    def test_header_lines(self):
        self.assertIn("Codifyre AI csvprofiler", self.text)
        self.assertIn("File:   sample.csv", self.text)
        self.assertIn("rows x", self.text)

    def test_health_line(self):
        self.assertIn(f"Health: {self.analysis.health}/100", self.text)

    def test_columns_listed(self):
        for name in ("order_id", "customer", "opened", "amount"):
            self.assertIn(name, self.text)

    def test_findings_listed(self):
        self.assertIn("Findings (", self.text)
        self.assertIn("HIGH", self.text)

    def test_clean_file_message(self):
        rows = [[str(index), f"name-{index}"] for index in range(30)]
        text = render_text(analyze_table(["id", "name"], rows))
        self.assertIn("Findings: none", text)


if __name__ == "__main__":
    unittest.main()
