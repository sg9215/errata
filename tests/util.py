"""Shared helpers for the errata test suite. Builds throwaway repos."""
import os
import shutil
import tempfile
import unittest

import errata as engine


class RepoCase(unittest.TestCase):
    """Test case with a temp repo root and cleanup."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="errata-test-")
        self.root = os.path.join(self.tmp, "repo")
        os.makedirs(self.root, exist_ok=True)
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    # -- helpers ----------------------------------------------------------
    def write(self, rel, content):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def doc(self, content, name="README.md"):
        return self.write(name, content)

    def scan(self, doc, **kwargs):
        tests_dir = kwargs.pop("tests_dir", os.path.join(self.root, "tests"))
        return engine.scan_documents([doc], self.root, tests_dir)

    def verdicts(self, result, cls):
        return [(c.verdict, c) for c in result.claims if c.cls == cls]
