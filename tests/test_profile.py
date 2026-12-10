"""Tests for CSV reading and type inference."""

import os
import tempfile
import unittest

from csvprofiler.profile import (
    cell,
    infer_type,
    is_null,
    parse_date,
    profile_column,
    profile_rows,
    read_csv,
)


class TypeInferenceTests(unittest.TestCase):
    def test_integer_column(self):
        self.assertEqual(infer_type(["1", "2", "-3"]), ("integer", 0))

    def test_float_column(self):
        self.assertEqual(infer_type(["1.5", "2.25", "-0.5"]), ("float", 0))

    def test_integer_is_not_boolean(self):
        self.assertEqual(infer_type(["0", "1", "1", "0"])[0], "integer")

    def test_boolean_column(self):
        self.assertEqual(infer_type(["true", "no", "YES"]), ("boolean", 0))

    def test_date_column(self):
        self.assertEqual(infer_type(["2026-01-02", "2026-03-04"]), ("date", 0))

    def test_slash_date_column(self):
        self.assertEqual(infer_type(["01/02/2026", "03/04/2026"]), ("date", 0))

    def test_email_column(self):
        self.assertEqual(infer_type(["a@example.com", "b.c@sub.example.co.in"]), ("email", 0))

    def test_url_column(self):
        self.assertEqual(infer_type(["https://example.com/a", "http://x.io"]), ("url", 0))

    def test_uuid_column(self):
        self.assertEqual(
            infer_type(["123e4567-e89b-12d3-a456-426614174000"]),
            ("uuid", 0),
        )

    def test_string_column(self):
        self.assertEqual(infer_type(["alpha", "beta"]), ("string", 0))

    def test_empty_column(self):
        self.assertEqual(infer_type(["", "NA", "null"]), ("empty", 0))

    def test_tolerates_one_straggler(self):
        kind, failures = infer_type(["1", "2", "3", "4", "5", "6", "7", "8", "9", "oops"])
        self.assertEqual(kind, "integer")
        self.assertEqual(failures, 1)

    def test_null_tokens(self):
        for token in ["", "  ", "NA", "n/a", "NULL", "None", "-"]:
            self.assertTrue(is_null(token), token)
        for token in ["0", "no", "false", "x"]:
            self.assertFalse(is_null(token), token)

    def test_parse_date_formats(self):
        self.assertEqual(parse_date("2026-12-01")[0], "iso-date")
        self.assertEqual(parse_date("2026-12-01T10:30:00")[0], "iso-datetime")
        self.assertEqual(parse_date("01/12/2026")[0], "mm/dd/yyyy")
        self.assertEqual(parse_date("01-Dec-2026")[0], "dd-Mon-yyyy")
        self.assertEqual(parse_date("not a date"), (None, None))


class ColumnProfileTests(unittest.TestCase):
    def test_counts_and_top_values(self):
        column = profile_column("colour", 0, ["red", "blue", "red", "", "red"])
        self.assertEqual(column.nulls, 1)
        self.assertEqual(column.non_null, 4)
        self.assertEqual(column.distinct, 2)
        self.assertEqual(column.top_values[0], ("red", 3))
        self.assertAlmostEqual(column.null_rate, 0.2)

    def test_numeric_statistics(self):
        column = profile_column("amount", 0, ["10", "20", "30", "40"])
        self.assertEqual(column.kind, "integer")
        self.assertEqual(column.min_value, "10")
        self.assertEqual(column.max_value, "40")
        self.assertAlmostEqual(column.mean, 25.0)
        self.assertAlmostEqual(column.median, 25.0)
        self.assertIsNotNone(column.stdev)

    def test_outliers_flagged(self):
        values = [str(number) for number in range(1, 13)] + ["5000"]
        column = profile_column("qty", 0, values)
        self.assertGreaterEqual(column.outlier_count, 1)

    def test_date_range(self):
        column = profile_column("when", 0, ["2026-01-05", "2026-03-09", "2026-02-01"])
        self.assertEqual(column.kind, "date")
        self.assertEqual(column.min_value, "2026-01-05")
        self.assertEqual(column.max_value, "2026-03-09")
        self.assertEqual(column.date_formats, ["iso-date"])

    def test_whitespace_counted(self):
        column = profile_column("name", 0, [" Ada ", "Bob", " Cy"])
        self.assertEqual(column.whitespace_cells, 2)
        self.assertEqual(column.top_values[0][0], "Ada")

    def test_short_rows_read_as_empty(self):
        header = ["a", "b"]
        rows = [["1"], ["2", "3"]]
        profile = profile_rows(header, rows)
        self.assertEqual(profile.columns[1].nulls, 1)
        self.assertEqual(cell(rows[0], 1), "")


class ReadCsvTests(unittest.TestCase):
    def write(self, text, encoding="utf-8"):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, encoding=encoding, newline=""
        )
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_reads_header_and_rows(self):
        path = self.write("id,name\n1,Ada\n2,Bob\n")
        header, rows, encoding, ragged, blank = read_csv(path)
        self.assertEqual(header, ["id", "name"])
        self.assertEqual(rows, [["1", "Ada"], ["2", "Bob"]])
        self.assertEqual((ragged, blank), (0, 0))

    def test_counts_ragged_and_blank_rows(self):
        path = self.write("a,b\n1,2\n3\n\n4,5\n")
        header, rows, encoding, ragged, blank = read_csv(path)
        self.assertEqual(header, ["a", "b"])
        self.assertEqual(len(rows), 3)
        self.assertEqual(ragged, 1)
        self.assertEqual(blank, 1)

    def test_header_is_stripped(self):
        path = self.write(" id , name \n1,Ada\n")
        header, rows, encoding, ragged, blank = read_csv(path)
        self.assertEqual(header, ["id", "name"])

    def test_quoted_commas(self):
        path = self.write('a,b\n1,"Smith, John"\n')
        header, rows, encoding, ragged, blank = read_csv(path)
        self.assertEqual(rows[0][1], "Smith, John")
        self.assertEqual(ragged, 0)

    def test_empty_file(self):
        path = self.write("")
        header, rows, encoding, ragged, blank = read_csv(path)
        self.assertEqual(header, [])
        self.assertEqual(rows, [])

    def test_duplicate_rows_counted(self):
        header = ["a", "b"]
        rows = [["1", "2"], ["1", "2"], ["3", "4"]]
        profile = profile_rows(header, rows)
        self.assertEqual(profile.rows, 3)
        self.assertEqual(profile.duplicate_rows, 1)

    def test_dataset_totals(self):
        profile = profile_rows(["a", "b"], [["1", ""], ["", "2"]])
        self.assertEqual(profile.total_cells, 4)
        self.assertEqual(profile.null_cells, 2)
        self.assertAlmostEqual(profile.null_rate, 0.5)


if __name__ == "__main__":
    unittest.main()
