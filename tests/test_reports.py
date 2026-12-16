"""Reports, determinism, exit-code contract and the CLI surface."""
import io
import json
import os
import subprocess  # only used to spawn the engine on fixture inputs
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import errata as engine
from tests.util import RepoCase

ENGINE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "errata.py")


class ReportStructureTest(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("tool.py", "import argparse\np = argparse.ArgumentParser()"
                   "\np.add_argument('--out')\n")
        self.write("tests/test_x.py", "def test_a():\n    pass\n")

    def test_markdown_report_sections(self):
        doc = self.doc("```sh\npython tool.py --wrong\n```\nwe ship 3 tests")
        res = self.scan(doc)
        out = engine.render_markdown(res)
        for section in ("# errata scan report", "## Findings by class",
                        "## Drift findings", "ER-001", "ER-005"):
            self.assertIn(section, out)

    def test_markdown_report_clean_has_no_drift_section(self):
        doc = self.doc("```sh\npython tool.py --out x\n```\n")
        res = self.scan(doc)
        out = engine.render_markdown(res)
        self.assertNotIn("## Drift findings", out)
        self.assertIn("**CLEAN**", out)

    def test_json_report_schema(self):
        doc = self.doc("we ship 1 tests")
        res = self.scan(doc)
        payload = json.loads(engine.render_json(res))
        for key in ("version", "verdict", "drift_score", "totals",
                    "docs", "notes", "findings"):
            self.assertIn(key, payload)
        self.assertEqual(payload["totals"]["corroborated"]
                         + payload["totals"]["drifted"]
                         + payload["totals"]["unverifiable"],
                         len(payload["findings"]))

    def test_no_timestamps_or_absolute_paths_in_report(self):
        doc = self.doc("we ship 1 tests")
        res = self.scan(doc)
        out = engine.render_markdown(res)
        self.assertNotIn(self.root, out)
        self.assertNotIn("202", out)  # no years leaked from anywhere
        payload = json.loads(engine.render_json(res))
        self.assertNotIn(self.root, json.dumps(payload))

    def test_notes_rendered_when_present(self):
        doc = self.doc("we ship 1 tests")
        res = self.scan(doc)
        res.notes.append("cap note")
        self.assertIn("cap note", engine.render_markdown(res))


class DeterminismTest(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\np.add_argument('--deep', "
                   "action='store_true')\n")
        self.write("docs/a.md", "# a\n")
        self.write("tests/test_x.py", "def test_a():\n    pass\n")

    def test_two_runs_byte_identical(self):
        doc = self.doc(
            "```sh\npython tool.py --out x --wrong\n```\n"
            "see `docs/a.md`, we ship 1 tests, call `tool.main`")
        first = engine.render_markdown(self.scan(doc))
        second = engine.render_markdown(self.scan(doc))
        self.assertEqual(first, second)

    def test_json_sorted_keys(self):
        doc = self.doc("we ship 1 tests")
        raw = engine.render_json(self.scan(doc))
        self.assertEqual(raw, json.dumps(json.loads(raw), indent=2,
                                          sort_keys=True,
                                          ensure_ascii=False) + "\n")

    def test_claim_ordering_stable(self):
        doc = self.doc("```sh\npython tool.py --deep\n```\nsee `docs/a.md`")
        c1 = self.scan(doc).claims
        c2 = self.scan(doc).claims
        self.assertEqual([(c.cls, c.doc, c.line) for c in c1],
                         [(c.cls, c.doc, c.line) for c in c2])


class ExitCodeContractTest(RepoCase):
    def test_clean_scan_exits_zero(self):
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\n")
        doc = self.doc("```sh\npython tool.py --out x\n```\n")
        with redirect_stdout(io.StringIO()):
            code = engine.main(["scan", doc, "--root", self.root])
        self.assertEqual(code, 0)

    def test_drift_scan_exits_one(self):
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\n")
        doc = self.doc("```sh\npython tool.py --wrong\n```\n")
        with redirect_stdout(io.StringIO()):
            code = engine.main(["scan", doc, "--root", self.root])
        self.assertEqual(code, 1)

    def test_missing_doc_exits_two(self):
        with redirect_stdout(io.StringIO()):
            code = engine.main(["scan", "nope-does-not-exist.md",
                                "--root", self.root])
        self.assertEqual(code, 2)

    def test_oversized_doc_refused(self):
        doc = self.doc("x" * 100)
        real_getsize = os.path.getsize
        self.patched = real_getsize
        import errata
        original = errata.read_text_bounded

        def fake_read(path, cap):
            return None, "file exceeds cap for test"
        errata.read_text_bounded = fake_read
        try:
            with redirect_stdout(io.StringIO()):
                code = errata.main(["scan", doc, "--root", self.root])
        finally:
            errata.read_text_bounded = original
        self.assertEqual(code, 2)

    def test_report_files_written_atomically(self):
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\n")
        doc = self.doc("```sh\npython tool.py --out x\n```\n")
        with tempfile.TemporaryDirectory() as tmpdir:
            report = os.path.join(tmpdir, "report.md")
            jrep = os.path.join(tmpdir, "report.json")
            with redirect_stdout(io.StringIO()):
                code = engine.main(["scan", doc, "--root", self.root,
                                    "--report", report, "--json", jrep])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.exists(report))
            self.assertTrue(os.path.exists(jrep))
            leftovers = [f for f in os.listdir(tmpdir)
                         if f.startswith(".")]
            self.assertEqual(leftovers, [])

    def test_subprocess_invocation_contract(self):
        # the real CLI, end to end, in a fresh interpreter
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\n")
        doc = self.doc("```sh\npython tool.py --wrong\n```\n")
        proc = subprocess.run(
            [sys.executable, ENGINE, "scan", doc, "--root", self.root],
            capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ER-001", proc.stdout)

    def test_version_flag(self):
        with redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as ctx:
                engine.main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("1.0.0", out.getvalue())


class DriftScoreTest(RepoCase):
    def test_score_is_percent_of_checkable(self):
        self.write("tool.py",
                   "import argparse\np = argparse.ArgumentParser()\n"
                   "p.add_argument('--out')\n")
        doc = self.doc("```sh\npython tool.py --out x --wrong\n```\n")
        res = self.scan(doc)
        self.assertEqual(res.drift_score, 50)
        self.assertEqual(res.verdict, "DRIFTED")

    def test_empty_doc_is_clean_score_zero(self):
        doc = self.doc("nothing checkable at all")
        res = self.scan(doc)
        self.assertEqual(res.drift_score, 0)
        self.assertEqual(res.verdict, "CLEAN")


if __name__ == "__main__":
    unittest.main()
