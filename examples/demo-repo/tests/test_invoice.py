import unittest

from invoice import run_audit, format_report


class TestAudit(unittest.TestCase):
    def test_audit_runs(self):
        self.assertEqual(run_audit("."), 0)

    def test_format_report_empty(self):
        self.assertEqual(format_report([]), "")

    def test_format_report_lines(self):
        self.assertEqual(format_report([1, 2]), "1\n2")


if __name__ == "__main__":
    unittest.main()
