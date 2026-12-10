"""End-to-end tests for the command line interface."""

import contextlib
import io
import json
import os
import tempfile
import unittest

from csvprofiler.cli import main

CSV_TEXT = (
    "order_id,customer,opened,amount\n"
    "1001,Ada Lovelace,2026-01-05,250.00\n"
    "1002,Grace Hopper,2026-02-11,120.50\n"
    "1002,Grace Hopper,2026-02-11,120.50\n"
    "1003,,03/04/2026,90\n"
)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.csv_path = os.path.join(self.tmp.name, "orders.csv")
        with open(self.csv_path, "w", encoding="utf-8", newline="") as handle:
            handle.write(CSV_TEXT)

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_text_summary(self):
        code, out, err = self.run_cli([self.csv_path])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Codifyre AI csvprofiler", out)
        self.assertIn("orders.csv", out)
        self.assertIn("Health:", out)

    def test_html_report_written(self):
        out_path = os.path.join(self.tmp.name, "report.html")
        code, out, err = self.run_cli([self.csv_path, "--out", out_path])
        self.assertEqual(code, 0)
        self.assertTrue(os.path.exists(out_path))
        with open(out_path, encoding="utf-8") as handle:
            page = handle.read()
        self.assertIn("<!DOCTYPE html>", page)
        self.assertIn("Codifyre AI", page)
        self.assertIn("HTML report written to", out)

    def test_json_output(self):
        code, out, err = self.run_cli([self.csv_path, "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["source"], "orders.csv")
        self.assertIn("dataset", payload)
        self.assertIn("issues", payload)
        self.assertEqual(payload["dataset"]["rows"], 4)
        self.assertEqual(len(payload["dataset"]["column_profiles"]), 4)
        self.assertTrue(any(issue["code"] == "duplicate-rows" for issue in payload["issues"]))

    def test_quiet_mode(self):
        code, out, err = self.run_cli(["profile", self.csv_path, "--quiet"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")

    def test_missing_file(self):
        code, out, err = self.run_cli([os.path.join(self.tmp.name, "nope.csv")])
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_no_arguments_prints_help(self):
        code, out, err = self.run_cli([])
        self.assertEqual(code, 2)
        self.assertIn("usage:", out)

    def test_version_flag(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as caught:
                main(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("csvprofiler 1.0.0", out.getvalue())

    def test_rejects_bad_top(self):
        code, out, err = self.run_cli([self.csv_path, "--top", "0"])
        self.assertEqual(code, 2)
        self.assertIn("--top", err)

    def test_unwritable_report_path(self):
        code, out, err = self.run_cli([self.csv_path, "--out", os.path.join(self.tmp.name, "no", "dir", "x.html")])
        self.assertEqual(code, 2)
        self.assertIn("cannot write report", err)


if __name__ == "__main__":
    unittest.main()
