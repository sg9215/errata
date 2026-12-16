"""Regression tests: every bug found during development, pinned.

Each test documents a real defect caught by the smoke run or the
adversarial pass, so it can never silently return.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from errata import (CLASS_CLI, CLASS_PATH, CLASS_SYMBOL, CORR, DRIFT)
from tests.util import RepoCase

TOOL = """import argparse

def run_audit(path):
    return 42

def main():
    p = argparse.ArgumentParser(prog="tool")
    p.add_argument("--out", "-o")
    p.add_argument("--deep", action="store_true")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("scan")
    sub.add_parser("diff")
    p.parse_args()
"""


class RegressionSmokeRun(RepoCase):
    """The four bugs the first end-to-end smoke run exposed."""

    def setUp(self):
        super().setUp()
        self.write("tool.py", TOOL)
        self.write("helpers.py", "def format_report():\n    pass\n")
        self.write("tests/test_tool.py",
                   "import unittest\n"
                   "class TestTool(unittest.TestCase):\n"
                   "    def test_one(self):\n        pass\n"
                   "    def test_two(self):\n        pass\n")

    def test_reg001_script_resolved_against_relative_index(self):
        # bug: absolute resolved path was compared to repo-relative
        # index entries, so every CLI example was "script not found"
        doc = self.doc("```bash\npython tool.py --deep scan\n```\n")
        res = self.scan(doc)
        verdicts = [v for v, _ in self.verdicts(res, CLASS_CLI)]
        self.assertEqual(verdicts, [CORR, CORR])

    def test_reg002_boolean_flag_must_not_swallow_subcommand(self):
        # bug: --deep consumed 'diff' as its value, hiding the
        # subcommand claim entirely
        doc = self.doc("```bash\npython tool.py --deep diff\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        self.assertTrue(any(c.claim.endswith("diff") and
                            c.verdict == CORR for c in claims),
                        f"subcommand claim missing: {claims}")

    def test_reg003_file_shaped_span_not_cross_examined_as_symbol(self):
        # bug: `helpers.py` was parsed as qualified symbol helpers.py
        doc = self.doc("see `helpers.py` and `docs/guide.md`")
        res = self.scan(doc)
        syms = [c for c in res.claims if c.cls == CLASS_SYMBOL]
        self.assertEqual(syms, [])

    def test_reg004_path_claims_not_triplicated(self):
        # bug: one prose line emitted one claim per inline span on it
        doc = self.doc("see `docs/guide.md` and `docs/manual.md` here")
        res = self.scan(doc)
        paths = [c for _, c in self.verdicts(res, CLASS_PATH)]
        self.assertEqual(len(paths), 2)

    def test_reg005_drift_without_suggestion_still_has_a_code(self):
        # bug: drift claims without a near match rendered code=None
        doc = self.doc("```bash\npython tool.py --qqqqqq\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-001")
        self.assertIsNone(claim.suggestion)

    def test_reg006_leading_dots_survive_punctuation_strip(self):
        # bug: stripping leading dots turned "../reports/" into a
        # traversal-free relative path and produced a false ER-008
        doc = self.doc("the report sits under `../reports/` today")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, "UNVERIFIABLE")
        self.assertIn("escapes", claim.evidence)
        self.assertNotEqual(claim.code, "ER-008")


class RegressionEdgeCases(RepoCase):
    def test_missing_file_reference_suggested_once(self):
        self.write("docs/guide.md", "# guide\n")
        doc = self.doc("see `docs/guidd.md` for the guide")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.suggestion, "docs/guide.md")

    def test_no_dashes_in_doc_number(self):
        # "3.10 tests" must not read the 10 out of the version
        doc = self.doc("Python 3.10 tests run in CI.")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, "testcount"), [])

    def test_crlf_documents_parse(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```bash\r\npython tool.py scan\r\n```\r\n")
        res = self.scan(doc)
        self.assertEqual(len(self.verdicts(res, CLASS_CLI)), 1)

    def test_unicode_documents_parse(self):
        doc = self.doc("Résumé — see `docs/guide.md` — naïve café")
        res = self.scan(doc)  # must not raise
        self.assertIn(res.verdict, ("CLEAN", "DRIFTED"))

    def test_same_doc_scanned_twice_identical_claims(self):
        self.write("tool.py", TOOL)
        doc = self.doc(
            "```bash\npython tool.py --deep diff\n```\nsee `docs/x.md`")
        a = self.scan(doc).claims
        b = self.scan(doc).claims
        self.assertEqual(
            [(c.cls, c.line, c.verdict, c.evidence) for c in a],
            [(c.cls, c.line, c.verdict, c.evidence) for c in b])


if __name__ == "__main__":
    unittest.main()
