"""Import, test-count, env-var, symbol and path claim extraction."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from errata import (CLASS_ENVVAR, CLASS_IMPORT, CLASS_PATH, CLASS_SYMBOL,
                    CLASS_TESTCOUNT, CORR, DRIFT, UNVER)
from tests.util import RepoCase

PY_BLOCK = "```python\n{}\n```\n"


class ImportClaimsTest(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("engine.py", "VALUE = 1\n")

    def test_repo_module_corroborated(self):
        doc = self.doc(PY_BLOCK.format("import engine"))
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_IMPORT)
        self.assertEqual(verdict, CORR)

    def test_from_import_corroborated(self):
        doc = self.doc(PY_BLOCK.format("from engine import VALUE"))
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_IMPORT)
        self.assertEqual(verdict, CORR)

    def test_stdlib_corroborated(self):
        doc = self.doc(PY_BLOCK.format("import json"))
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_IMPORT)
        self.assertEqual(verdict, CORR)
        self.assertIn("stdlib", claim.evidence)

    def test_third_party_unverifiable(self):
        doc = self.doc(PY_BLOCK.format("import requests"))
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_IMPORT)
        self.assertEqual(verdict, UNVER)

    def test_near_miss_drifted_er004(self):
        doc = self.doc(PY_BLOCK.format("import engin"))
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_IMPORT)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-004")
        self.assertEqual(claim.suggestion, "engine")

    def test_import_only_from_python_or_bare_blocks(self):
        doc = self.doc("```js\nimport engine\n```\n")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_IMPORT), [])


class TestCountClaimsTest(RepoCase):
    def test_exact_count_corroborated(self):
        self.write("tests/test_a.py",
                   "def test_one():\n    pass\n\ndef test_two():\n    pass\n")
        doc = self.doc("We ship 2 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, CORR)

    def test_mismatch_drifted_er005(self):
        self.write("tests/test_a.py", "def test_one():\n    pass\n")
        doc = self.doc("We ship 4 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-005")
        self.assertIn("1 test definitions actually counted", claim.evidence)

    def test_unittest_methods_counted(self):
        self.write("tests/test_a.py",
                   "import unittest\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_x(self):\n"
                   "        pass\n"
                   "    def test_y(self):\n"
                   "        pass\n")
        doc = self.doc("2 tests.")
        res = self.scan(doc)
        (verdict, _), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, CORR)

    def test_async_tests_counted(self):
        self.write("tests/test_a.py",
                   "async def test_async():\n    pass\n")
        doc = self.doc("1 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, CORR)

    def test_singular_claim_form_not_matched(self):
        self.write("tests/test_a.py",
                   "async def test_async():\n    pass\n")
        doc = self.doc("we ship 1 test.")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_TESTCOUNT), [])

    def test_no_tests_dir_unverifiable(self):
        doc = self.doc("We ship 5 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, UNVER)

    def test_version_numbers_not_counted(self):
        doc = self.doc("Requires Python 3.10 tests pass everywhere.")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_TESTCOUNT), [])

    def test_plain_prose_not_matched(self):
        doc = self.doc("All the tests pass.")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_TESTCOUNT), [])

    def test_helper_functions_not_counted(self):
        self.write("tests/test_a.py",
                   "def helper_test_thing():\n    pass\n")
        doc = self.doc("0 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, CORR)

    def test_syntax_broken_test_file_skipped(self):
        self.write("tests/broken.py", "def (:\n")
        doc = self.doc("0 tests.")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_TESTCOUNT)
        self.assertEqual(verdict, UNVER)


class EnvVarClaimsTest(RepoCase):
    def test_referenced_in_code_corroborated(self):
        self.write("app.py", "import os\nos.environ['ERRATA_MODE'] = 'x'\n")
        doc = self.doc("```sh\nERRATA_MODE=strict python app.py\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_ENVVAR)
        self.assertEqual(verdict, CORR)

    def test_referenced_in_yaml_corroborated(self):
        self.write(".github/workflows/ci.yml", "env:\n  ERRATA_MODE: strict\n")
        doc = self.doc("```sh\nexport ERRATA_MODE=strict\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_ENVVAR)
        self.assertEqual(verdict, CORR)

    def test_unreferenced_drifted_er006(self):
        self.write("app.py", "print('no vars here')\n")
        doc = self.doc("```sh\nSECRET_PORT=8080 python app.py\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_ENVVAR)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-006")

    def test_system_vars_ignored(self):
        self.write("app.py", "print('x')\n")
        doc = self.doc("```sh\nPATH=/usr/bin python app.py\n```\n")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_ENVVAR), [])

    def test_export_prefix_form(self):
        self.write("app.py", "MODE = 'ERRATA_ON'\n")
        doc = self.doc("```sh\nexport ERRATA_ON=1\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_ENVVAR)
        self.assertEqual(verdict, CORR)

    def test_comparison_not_an_assignment(self):
        self.write("app.py", "print(1 == 2)\n")
        doc = self.doc("```sh\npython app.py\n```\n")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_ENVVAR), [])

    def test_env_claims_only_from_shell_blocks(self):
        self.write("app.py", "print('x')\n")
        doc = self.doc("```json\n{\"ERRATA_TOKEN\": \"x\"}\n```\n")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_ENVVAR), [])

    def test_markdown_files_do_not_cause_self_corroboration(self):
        # the doc itself mentioning a var must NOT count as a reference
        self.write("app.py", "print('x')\n")
        doc = self.doc("```sh\nERRATA_TOKEN=z python app.py\n```\n")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_ENVVAR)
        self.assertEqual(verdict, DRIFT)


class SymbolClaimsTest(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("engine.py",
                   "def run_audit():\n    pass\n\n"
                   "class Audit:\n"
                   "    def start(self):\n        pass\n")

    def test_module_symbol_corroborated(self):
        doc = self.doc("call `engine.run_audit` to begin")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, CORR)

    def test_module_symbol_drifted_with_suggestion(self):
        doc = self.doc("call `engine.run_auditt` to begin")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-007")
        self.assertEqual(claim.suggestion, "engine.run_audit")

    def test_class_method_symbol_corroborated(self):
        doc = self.doc("call `engine.Audit.start` to begin")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, CORR)

    def test_bare_call_near_miss(self):
        doc = self.doc("call `run_auditt()` to begin")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.suggestion, "run_audit")

    def test_bare_call_external_unverifiable(self):
        doc = self.doc("call `requests.get()` in examples")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, UNVER)

    def test_external_qualified_unverifiable(self):
        doc = self.doc("see `flask.Flask` docs")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, UNVER)

    def test_file_shaped_span_not_a_symbol(self):
        # regression: helpers.py was once cross-examined as a symbol
        self.write("helpers.py", "def helper():\n    pass\n")
        doc = self.doc("see `helpers.py` for the helpers")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_SYMBOL), [])

    def test_near_miss_module_suggestion(self):
        doc = self.doc("see `engin.run_audit`")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_SYMBOL)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.suggestion, "engine.run_audit")


class PathClaimsTest(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("docs/guide.md", "# guide\n")
        self.write("engine.py", "x = 1\n")

    def test_existing_reference_corroborated(self):
        doc = self.doc("see `docs/guide.md` for details")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, CORR)
        self.assertEqual(claim.evidence, "exists (docs/guide.md)")

    def test_missing_reference_drifted_er008(self):
        doc = self.doc("see `docs/manual.md` for details")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.code, "ER-008")

    def test_case_insensitive_near_match_suggestion(self):
        doc = self.doc("see `docs/GUIDE.md` for details")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, DRIFT)
        self.assertEqual(claim.suggestion, "docs/guide.md")

    def test_traversal_path_refused(self):
        doc = self.doc("see `../../etc/passwd` for details")  # foundry:ignore - traversal payload string; the engine must refuse it
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, UNVER)
        self.assertIn("escapes", claim.evidence)

    def test_url_not_a_path_claim(self):
        doc = self.doc("see `https://example.com/guide.md` online")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_PATH), [])

    def test_no_context_word_no_claim(self):
        doc = self.doc("the file `docs/manual.md` is missing")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_PATH), [])

    def test_relative_to_doc_directory(self):
        self.write("docs/README.md", "see `guide.md` inside")
        res = self.scan(os.path.join(self.root, "docs/README.md"))
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, CORR)

    def test_duplicate_spans_reported_once(self):
        # regression: one line used to emit a claim per inline span
        doc = self.doc("see `docs/manual.md` and `docs/manual.md` again")
        res = self.scan(doc)
        claims = [c for _, c in self.verdicts(res, CLASS_PATH)]
        self.assertEqual(len(claims), 1)

    def test_bare_code_file_in_context_checked(self):
        doc = self.doc("defined in `engine.py` itself")
        res = self.scan(doc)
        (verdict, claim), = self.verdicts(res, CLASS_PATH)
        self.assertEqual(verdict, CORR)

    def test_glob_not_a_path_claim(self):
        doc = self.doc("see `docs/*.md` for all files")
        res = self.scan(doc)
        self.assertEqual(self.verdicts(res, CLASS_PATH), [])


if __name__ == "__main__":
    unittest.main()
