"""CLI claim extraction: flags, subcommands, module form, near matches."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from errata import (CLASS_CLI, CORR, DRIFT, UNVER)
from tests.util import RepoCase

TOOL = """
import argparse

def main():
    p = argparse.ArgumentParser(prog="tool")
    p.add_argument("--out", "-o")
    p.add_argument("--deep", action="store_true")
    p.add_argument("--format", choices=["json", "md"])
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("scan")
    sub.add_parser("diff")
    p.parse_args()
"""


class CliBase(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("tool.py", TOOL)


class CliFlagVerdictsTest(CliBase):
    def test_known_flag_corroborated(self):
        doc = self.doc("```sh\npython tool.py --deep --out x.md\n```\n")
        res = self.scan(doc)
        v = [v for v, _ in self.verdicts(res, CLASS_CLI)]
        self.assertEqual(v, [CORR, CORR])

    def test_unknown_flag_drifted_with_code(self):
        doc = self.doc("```sh\npython tool.py --verbose\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-001")

    def test_unknown_flag_near_match_suggestion(self):
        doc = self.doc("```sh\npython tool.py --our x\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.suggestion, "--out")

    def test_equals_form_flag(self):
        doc = self.doc("```sh\npython tool.py --format=json\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, CORR)

    def test_short_group_expanded(self):
        doc = self.doc("```sh\npython tool.py -od\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        flags = {c.claim.split()[-1] for c in claims}
        self.assertEqual(flags, {"-o", "-d"})

    def test_flag_value_not_treated_as_positional(self):
        doc = self.doc("```sh\npython tool.py --format json scan\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        self.assertEqual(len(claims), 2)  # --format + scan, not 'json'
        self.assertTrue(any(c.verdict == CORR and
                            c.claim.endswith("scan") for c in claims))

    def test_boolean_flag_does_not_eat_subcommand(self):
        doc = self.doc("```sh\npython tool.py --deep diff\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        self.assertEqual(len(claims), 2)
        self.assertTrue(any("diff" in c.claim for c in claims))


class CliSubcommandTest(CliBase):
    def test_known_subcommand_corroborated(self):
        doc = self.doc("```sh\npython tool.py scan\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, CORR)

    def test_unknown_subcommand_drifted_er002(self):
        doc = self.doc("```sh\npython tool.py scna\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-002")
        self.assertEqual(claim.suggestion, "scan")

    def test_no_subcommand_no_positional_claim(self):
        doc = self.doc("```sh\npython tool.py --deep\n```\n")
        res = self.scan(doc)
        self.assertEqual(len(self.verdicts(res, CLASS_CLI)), 1)


class CliScriptResolutionTest(RepoCase):
    def test_script_path_resolved_relative_to_root(self):
        # regression: absolute path vs relative index (smoke bug)
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython tool.py --deep\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, CORR)

    def test_dotted_script_in_subdirectory(self):
        self.write("scripts/tool.py", TOOL)
        doc = self.doc("```sh\npython scripts/tool.py scan\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, CORR)

    def test_module_dash_m_form(self):
        self.write("pkg/__init__.py", "")
        self.write("pkg/cli.py", TOOL)
        doc = self.doc("```sh\npython -m pkg.cli scan\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        self.assertTrue(claims, "module form must produce claims")

    def test_missing_script_near_match_is_er003(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython took.py scan\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-003")
        self.assertEqual(claim.suggestion, "tool.py")

    def test_missing_script_no_near_match_is_unverifiable(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython your-script.py --flag\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, UNVER)
        self.assertIn("illustrative", claim.evidence)

    def test_no_argparse_surface_is_unverifiable(self):
        self.write("plain.py", "print('hi')\n")
        doc = self.doc("```sh\npython plain.py --whatever\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, UNVER)
        self.assertIn("no argparse surface", claim.evidence)

    def test_broken_script_is_unverifiable(self):
        self.write("broken.py", "def (:\n")
        doc = self.doc("```sh\npython broken.py --x\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_CLI)
        self.assertEqual(verdict, UNVER)
        self.assertIn("syntax error", claim.evidence)

    def test_dollar_prompt_prefix(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```console\n$ python tool.py scan\n```\n")
        res = self.scan(doc)
        self.assertTrue(any(
            v == CORR for v, _ in self.verdicts(res, CLASS_CLI)))

    def test_python3_invocation(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython3 tool.py scan\n```\n")
        res = self.scan(doc)
        self.assertEqual(len(self.verdicts(res, CLASS_CLI)), 1)

    def test_traversal_script_refused(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython ../../etc/tool.py scan\n```\n")
        res = self.scan(doc)
        for _, c in self.verdicts(res, CLASS_CLI):
            self.assertNotEqual(c.verdict, CORR)

    def test_double_dash_ends_flag_parsing(self):
        self.write("tool.py", TOOL)
        doc = self.doc("```sh\npython tool.py -- --weird-file.md\n```\n")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_CLI)]
        self.assertFalse(any("--weird" in c.claim for c in claims))


if __name__ == "__main__":
    unittest.main()
