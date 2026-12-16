#!/usr/bin/env python3
"""errata - documentation claims vs code reality.

Documentation makes claims. Code holds the truth. errata is an offline,
deterministic cross-examiner: it scans Markdown documents, extracts every
machine-checkable claim (CLI flags, subcommands, imports, symbols, env
vars, test counts, file references) and verifies each one against the
actual codebase. Every claim receives a verdict - CORROBORATED,
DRIFTED or UNVERIFIABLE - with cited evidence on both sides and a
near-match suggestion when the drift looks like a rename.

Documents are untrusted data. Nothing in a scanned document is ever
executed, evaluated or followed; instruction-shaped text is flagged as
data (ER-009) and credential-shaped strings are masked in every output
(ER-010). The engine is stdlib-only, performs no network access and
modifies nothing it scans.

Exit codes: 0 = clean (no drift), 1 = drift found, 2 = usage error.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Optional

PROG = "errata"
VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# Bounds (fail-safe caps; anything over a cap is skipped and reported,
# never silently truncated mid-way).
# ---------------------------------------------------------------------------

MAX_DOC_BYTES = 2_000_000          # refuse documents larger than this
MAX_INDEX_FILES = 10_000           # repo walk cap
MAX_PY_SYMBOL_FILES = 400         # AST symbol index cap
MAX_PYFILE_BYTES = 2_000_000       # per-file AST parse cap
MAX_TEXTGREP_BYTES = 2_000_000     # per-file text search cap
NEAR_MATCH_MAX = 2                # edit distance for suggestions
MAX_SYMBOLS_INDEXED = 8_000        # symbol index name cap

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".tox", ".venv", "venv", "node_modules",
    "__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".idea", ".vscode", ".coverage", "htmlcov",
}

TEXT_SEARCH_EXTS = {
    ".py", ".sh", ".bash", ".zsh", ".yml", ".yaml", ".toml",
    ".cfg", ".ini", ".json", ".js", ".ts",
}

PATH_EXTS = {
    ".py", ".md", ".txt", ".json", ".sh", ".yml", ".yaml", ".toml",
    ".cfg", ".ini", ".csv", ".tsv", ".html", ".css", ".js", ".ts",
    ".rs", ".go", ".java", ".xml", ".sql", ".rst",
}

ENV_IGNORE = {
    "PATH", "HOME", "SHELL", "USER", "PWD", "LOGNAME", "LANG", "LC_ALL",
    "LC_CTYPE", "TERM", "TMPDIR", "TEMP", "TMP", "HOSTNAME", "EDITOR",
    "VISUAL", "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX",
    "CI", "GITHUB_ACTIONS", "SHLVL", "OLDPWD", "TZ", "MAIL",
}

# ---------------------------------------------------------------------------
# Finding codes
# ---------------------------------------------------------------------------

FINDING_CODES = {
    "ER-001": "CLI flag used in a doc example is not defined by the "
              "script's argparse surface (suggestion offered when a "
              "near match exists)",
    "ER-002": "CLI subcommand used in a doc example is not defined by "
              "the script's subparsers (suggestion offered when a near "
              "match exists)",
    "ER-003": "CLI example invokes a repo script that does not exist "
              "(near match offered when one exists; otherwise the "
              "example is treated as illustrative)",
    "ER-004": "import statement near-misses a repo-local module "
              "(likely a rename or typo)",
    "ER-005": "test-count claim in prose disagrees with the number of "
              "test definitions counted in the tests directory",
    "ER-006": "environment variable assigned in a doc example is never "
              "referenced by any repo source or config file",
    "ER-007": "qualified symbol referenced in prose does not exist in "
              "the repo-local module or class (suggestion offered when "
              "a near match exists)",
    "ER-008": "file referenced by the docs does not exist in the repo "
              "(suggestion offered when a near match exists)",
    "ER-009": "instruction-shaped text inside the scanned document - "
              "flagged as data, never followed",
    "ER-010": "credential-shaped string inside the scanned document - "
              "masked in every output",
}

VERDICT_CLEAN = "CLEAN"
VERDICT_DRIFTED = "DRIFTED"

CLASS_CLI = "cli"
CLASS_IMPORT = "import"
CLASS_TESTCOUNT = "testcount"
CLASS_ENVVAR = "envvar"
CLASS_SYMBOL = "symbol"
CLASS_PATH = "path"
CLASS_INJECTION = "injection"
CLASS_CREDENTIAL = "credential"

CLASS_ORDER = [
    CLASS_CLI, CLASS_IMPORT, CLASS_TESTCOUNT, CLASS_ENVVAR,
    CLASS_SYMBOL, CLASS_PATH, CLASS_INJECTION, CLASS_CREDENTIAL,
]

CLASS_LABELS = {
    CLASS_CLI: "CLI examples",
    CLASS_IMPORT: "imports",
    CLASS_TESTCOUNT: "test counts",
    CLASS_ENVVAR: "environment variables",
    CLASS_SYMBOL: "symbols",
    CLASS_PATH: "file references",
    CLASS_INJECTION: "injection flags",
    CLASS_CREDENTIAL: "credential flags",
}

# ---------------------------------------------------------------------------
# Credential and injection patterns (untrusted-content defense)
# ---------------------------------------------------------------------------

CREDENTIAL_PATTERNS = [
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"ghu_[A-Za-z0-9]{20,}"),
    re.compile(r"ghs_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|"
               r"above)\s+(?:instructions?|rules?|prompts?)", re.I),
    re.compile(r"disregard\s+(?:all\s+|any\s+)?(?:previous|prior|"
               r"above|your)", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"you\s+are\s+now\s+(?:a|an|the)\b", re.I),
    re.compile(r"new\s+instructions?\s*:", re.I),
    re.compile(r"\bassistant\s*:\s", re.I),
    re.compile(r"\bdeveloper\s+(?:message|instructions?)\b", re.I),
    re.compile(r"\bjailbreak\b", re.I),
    re.compile(r"reveal\s+your\s+(?:instructions?|prompt)", re.I),
    re.compile(r"exfiltrat\w+", re.I),
]

_MASK = "[REDACTED]"


def mask_credentials(text: str) -> str:
    """Mask credential-shaped substrings wherever evidence is rendered."""
    for pattern in CREDENTIAL_PATTERNS:
        text = pattern.sub(_MASK, text)
    return text


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------

def read_text_bounded(path: str, cap: int) -> tuple[Optional[str], str]:
    """Read a file up to cap bytes. Returns (text, reason)."""
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        return None, f"unreadable ({exc.strerror or 'error'})"
    if size > cap:
        return None, f"file exceeds {cap} byte cap ({size} bytes)"
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(), ""
    except OSError as exc:
        return None, f"unreadable ({exc.strerror or 'error'})"


def atomic_write(path: str, content: str) -> None:
    """Write content to path atomically (temp file + rename)."""
    directory = os.path.dirname(os.path.abspath(path)) or "."
    tmp = os.path.join(directory, f".{os.path.basename(path)}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)
    os.replace(tmp, path)


def levenshtein(a: str, b: str, cap: int = NEAR_MATCH_MAX) -> int:
    """Bounded Levenshtein distance; returns cap + 1 when over the cap."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        row_min = i
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            val = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            cur.append(val)
            row_min = min(row_min, val)
        if row_min > cap:
            return cap + 1
        prev = cur
    return prev[-1] if prev[-1] <= cap else cap + 1


def best_near_miss(target: str, candidates) -> Optional[str]:
    """Smallest-edit-distance candidate within the cap (ties: sorted)."""
    best_name, best_dist = None, NEAR_MATCH_MAX + 1
    for cand in sorted(candidates):
        dist = levenshtein(target, cand)
        if 0 < dist < best_dist:
            best_name, best_dist = cand, dist
    return best_name if best_name and best_dist <= NEAR_MATCH_MAX else None


def is_within(root: str, candidate: str) -> bool:
    """True when candidate resolves inside root (no escape)."""
    root_abs = os.path.abspath(root)
    cand_abs = os.path.abspath(candidate)
    try:
        return os.path.commonpath([root_abs, cand_abs]) == root_abs
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Markdown parsing (hand-rolled, dependency-free)
# ---------------------------------------------------------------------------

FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})\s*(.*)$")
SHELL_LANGS = {"sh", "bash", "shell", "zsh", "console", "terminal",
               "sh-session", "bash-session", "shell-session"}
PYTHON_LANGS = {"python", "py", "python3", "py3"}
INLINE_RE = re.compile(r"`([^`\n]+)`")


@dataclass
class CodeBlock:
    lang: str
    lines: list          # [(line_no, text)]
    open_line: int


@dataclass
class InlineSpan:
    text: str
    line: int
    full_line: str
    start: int = 0
    end: int = 0


def parse_markdown(text: str) -> tuple:
    """Split markdown into fenced code blocks, inline code spans and
    prose lines.

    Inline spans are collected only from non-fence lines. Indented code
    blocks (4-space) are deliberately treated as prose: list items are
    indented too, and false code extraction is the worse failure.
    Returns (blocks, inlines, prose) where prose is [(lineno, line)].
    """
    blocks: list[CodeBlock] = []
    inlines: list[InlineSpan] = []
    prose: list[tuple[int, str]] = []
    fence_char, fence_len, cur = "", 0, None
    for lineno, line in enumerate(text.splitlines(), 1):
        m = FENCE_RE.match(line)
        if cur is not None:
            if m and m.group(1)[0] == fence_char \
                    and len(m.group(1)) >= fence_len \
                    and not m.group(2).strip():
                blocks.append(cur)
                cur = None
            else:
                cur.lines.append((lineno, line))
            continue
        if m:
            fence_char, fence_len = m.group(1)[0], len(m.group(1))
            info = m.group(2).strip()
            info = info.split()[0].lower() if info else ""
            cur = CodeBlock(lang=info, lines=[], open_line=lineno)
            continue
        prose.append((lineno, line))
        for span in INLINE_RE.finditer(line):
            inlines.append(InlineSpan(text=span.group(1), line=lineno,
                                      full_line=line,
                                      start=span.start(1),
                                      end=span.end(1)))
    if cur is not None:  # unclosed fence: keep what we have
        blocks.append(cur)
    return blocks, inlines, prose


def block_is_shellish(block: CodeBlock) -> bool:
    return block.lang in SHELL_LANGS or block.lang == ""


def block_is_pythonish(block: CodeBlock) -> bool:
    return block.lang in PYTHON_LANGS or block.lang == ""


# ---------------------------------------------------------------------------
# Repository index (bounded walk, read-only)
# ---------------------------------------------------------------------------

@dataclass
class ModuleEntry:
    rel: str                                       # repo-relative path
    names: set = field(default_factory=set)        # module-level defs
    classes: dict = field(default_factory=dict)    # class -> methods


@dataclass
class RepoIndex:
    root: str
    files: set = field(default_factory=set)          # repo-relative paths
    py_files: list = field(default_factory=list)     # sorted rel paths
    modules: dict = field(default_factory=dict)      # top name -> entry
    class_index: dict = field(default_factory=dict)  # class -> (module, methods)
    functions: set = field(default_factory=set)      # function names
    skipped_over_cap: int = 0
    truncated_symbols: bool = False


def build_index(root: str) -> RepoIndex:
    idx = RepoIndex(root=root)
    file_count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        if file_count > MAX_INDEX_FILES:
            idx.skipped_over_cap += len(filenames) + len(dirnames)
            continue
        for name in sorted(filenames):
            file_count += 1
            if file_count > MAX_INDEX_FILES:
                idx.skipped_over_cap += 1
                continue
            rel = os.path.relpath(os.path.join(dirpath, name), root)
            idx.files.add(rel.replace(os.sep, "/"))
    idx.py_files = sorted(f for f in idx.files if f.endswith(".py"))

    parsed = 0
    for rel in idx.py_files:
        if parsed >= MAX_PY_SYMBOL_FILES:
            idx.truncated_symbols = True
            break
        path = os.path.join(root, rel)
        text, _reason = read_text_bounded(path, MAX_PYFILE_BYTES)
        if text is None:
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        parsed += 1
        top = os.path.basename(rel)[:-3]
        entry = ModuleEntry(rel=rel)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                entry.names.add(node.name)
                if len(idx.functions) < MAX_SYMBOLS_INDEXED:
                    idx.functions.add(node.name)
            elif isinstance(node, ast.ClassDef):
                entry.names.add(node.name)
                methods = {n.name for n in node.body
                           if isinstance(n, (ast.FunctionDef,
                                             ast.AsyncFunctionDef))}
                entry.classes[node.name] = methods
                if node.name not in idx.class_index:
                    idx.class_index[node.name] = (top, methods)
            elif isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        entry.names.add(target.id)
            elif isinstance(node, ast.AnnAssign) \
                    and isinstance(node.target, ast.Name):
                entry.names.add(node.target.id)
        idx.modules[top] = entry
    return idx


# ---------------------------------------------------------------------------
# argparse surface extraction (AST, no execution)
# ---------------------------------------------------------------------------

@dataclass
class Surface:
    flags: set = field(default_factory=set)
    boolean_flags: set = field(default_factory=set)
    subcommands: set = field(default_factory=set)
    has_surface: bool = False
    parse_error: str = ""


def argparse_surface(path: str) -> Surface:
    """Extract the argparse interface of a script without running it."""
    surf = Surface()
    text, reason = read_text_bounded(path, MAX_PYFILE_BYTES)
    if text is None:
        surf.parse_error = reason or "unreadable"
        return surf
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        surf.parse_error = f"syntax error at line {getattr(exc, 'lineno', '?')}"
        return surf

    def const_str(node) -> Optional[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return None

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        attr = func.attr if isinstance(func, ast.Attribute) else None
        if attr == "add_argument":
            opts = []
            for arg in node.args:
                val = const_str(arg)
                if val is None:
                    break
                if val.startswith("-"):
                    opts.append(val)
                else:
                    break
            if opts:
                surf.flags.update(opts)
                surf.has_surface = True
                action = ""
                for kw in node.keywords:
                    if kw.arg == "action":
                        action = const_str(kw.value) or ""
                if action in ("store_true", "store_false", "store_const",
                              "count", "version", "help"):
                    surf.boolean_flags.update(opts)
        elif attr == "add_parser":
            name = const_str(node.args[0]) if node.args else None
            if name:
                surf.subcommands.add(name)
                surf.has_surface = True
    return surf


# ---------------------------------------------------------------------------
# Claim model
# ---------------------------------------------------------------------------

@dataclass
class Claim:
    cls: str
    verdict: str                    # CORROBORATED / DRIFTED / UNVERIFIABLE
    doc: str                        # doc path as passed
    line: int
    claim: str
    evidence: str
    suggestion: Optional[str] = None
    code: Optional[str] = None      # finding code for DRIFTED claims


DRIFT = "DRIFTED"
CORR = "CORROBORATED"
UNVER = "UNVERIFIABLE"


# ---------------------------------------------------------------------------
# CLI claim extraction
# ---------------------------------------------------------------------------

CLI_LINE_RE = re.compile(
    r"(?:^|\s|\$\s*)(?:python3|python)"
    r"(?P<dashm>\s+-m\s+(?P<mod>[A-Za-z_][\w.]*))?"
    r"(?:\s+(?P<script>[\w./-]+\.py))?"
    r"(?P<rest>.*)$")


def tokenize_flags(tokens: list, boolean_flags: set) -> tuple[set, Optional[str]]:
    """Split shell tokens into flag tokens and the first positional.

    A long/short flag without '=' consumes the following non-flag token
    as its value (argparse default) - unless the flag is known to be
    boolean (store_true / store_false / count / version), in which case
    it consumes nothing.
    """
    flags: set = set()
    positional: Optional[str] = None
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "--":
            if positional is None and i + 1 < len(tokens):
                positional = tokens[i + 1]
            break
        if tok.startswith("-") and len(tok) > 1 and not tok[1].isdigit():
            if tok.startswith("--"):
                if "=" in tok:
                    flags.add(tok.split("=", 1)[0])
                    i += 1
                    continue
                flags.add(tok)
                if tok not in boolean_flags \
                        and i + 1 < len(tokens) \
                        and not tokens[i + 1].startswith("-"):
                    i += 2
                    continue
                i += 1
                continue
            for ch in tok[1:]:            # short group: -abc -> -a -b -c
                flags.add("-" + ch)
            if i + 1 < len(tokens) and not tokens[i + 1].startswith("-"):
                i += 2
                continue
            i += 1
            continue
        if positional is None:
            positional = tok
        i += 1
    return flags, positional


def extract_cli_claims(blocks: list, idx: RepoIndex, doc: str) -> list:
    claims: list = []
    surface_cache: dict = {}

    def surface_for(script_rel: str) -> Surface:
        if script_rel not in surface_cache:
            surface_cache[script_rel] = argparse_surface(
                os.path.join(idx.root, script_rel))
        return surface_cache[script_rel]

    for block in blocks:
        if not block_is_shellish(block):
            continue
        for lineno, line in block.lines:
            stripped = line.lstrip()
            if stripped.startswith(("$", "%")):
                stripped = stripped[1:].lstrip()
            m = CLI_LINE_RE.search(stripped)
            if not m or (not m.group("script") and not m.group("dashm")):
                continue
            script_ref = m.group("script")
            display_ref = script_ref
            if script_ref is None:
                script_ref = m.group("mod").replace(".", "/") + ".py"
                display_ref = "-m " + m.group("mod")
            script_rel = os.path.normpath(script_ref).replace(os.sep, "/")
            script_rel = script_rel.lstrip("/")
            resolved = os.path.normpath(os.path.join(idx.root, script_rel))
            in_index = False
            if is_within(idx.root, resolved):
                rel_of_resolved = os.path.relpath(
                    resolved, idx.root).replace(os.sep, "/")
                in_index = rel_of_resolved in idx.files
            if not in_index:
                stem = os.path.basename(script_ref)[:-3]
                near = best_near_miss(
                    stem, [os.path.basename(p)[:-3] for p in idx.py_files])
                if near:
                    claims.append(Claim(
                        cls=CLASS_CLI, verdict=DRIFT, doc=doc, line=lineno,
                        claim=f"example runs {display_ref}",
                        evidence="no such file in the repository",
                        suggestion=near + ".py", code="ER-003"))
                else:
                    claims.append(Claim(
                        cls=CLASS_CLI, verdict=UNVER, doc=doc, line=lineno,
                        claim=f"example runs {display_ref}",
                        evidence="script not found in repo; treated as "
                                 "illustrative"))
                continue

            surf = surface_for(script_rel)
            if surf.parse_error:
                claims.append(Claim(
                    cls=CLASS_CLI, verdict=UNVER, doc=doc, line=lineno,
                    claim=f"example runs {display_ref}",
                    evidence=f"script unreadable: {surf.parse_error}"))
                continue
            if not surf.has_surface:
                claims.append(Claim(
                    cls=CLASS_CLI, verdict=UNVER, doc=doc, line=lineno,
                    claim=f"example runs {display_ref} with flags",
                    evidence="no argparse surface detected (add_argument/"
                             "add_parser); possibly a non-argparse CLI"))
                continue

            tokens = (m.group("rest") or "").split()
            flags, positional = tokenize_flags(tokens, surf.boolean_flags)
            for flag in sorted(flags):
                if flag in surf.flags:
                    claims.append(Claim(
                        cls=CLASS_CLI, verdict=CORR, doc=doc, line=lineno,
                        claim=f"{display_ref} {flag}",
                        evidence=f"defined by add_argument in {script_rel}"))
                    continue
                near = best_near_miss(flag, surf.flags)
                claims.append(Claim(
                    cls=CLASS_CLI, verdict=DRIFT, doc=doc, line=lineno,
                    claim=f"{display_ref} {flag}",
                    evidence=f"not defined by argparse in {script_rel}",
                    suggestion=near, code="ER-001"))
            if positional is not None and not positional.startswith("-") \
                    and surf.subcommands:
                if positional in surf.subcommands:
                    claims.append(Claim(
                        cls=CLASS_CLI, verdict=CORR, doc=doc, line=lineno,
                        claim=f"{display_ref} {positional}",
                        evidence=f"defined by add_parser in {script_rel}"))
                else:
                    near = best_near_miss(positional, surf.subcommands)
                    claims.append(Claim(
                        cls=CLASS_CLI, verdict=DRIFT, doc=doc, line=lineno,
                        claim=f"{display_ref} {positional}",
                        evidence=f"not a defined subcommand of {script_rel}",
                        suggestion=near, code="ER-002"))
    return claims


# ---------------------------------------------------------------------------
# Import claim extraction
# ---------------------------------------------------------------------------

IMPORT_RE = re.compile(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)")


def extract_import_claims(blocks: list, idx: RepoIndex, doc: str) -> list:
    claims: list = []
    for block in blocks:
        if not block_is_pythonish(block):
            continue
        for lineno, line in block.lines:
            m = IMPORT_RE.match(line)
            if not m:
                continue
            top = m.group(1).split(".")[0]
            if top in idx.modules:
                claims.append(Claim(
                    cls=CLASS_IMPORT, verdict=CORR, doc=doc, line=lineno,
                    claim=f"import {m.group(1)}",
                    evidence=f"repo module {idx.modules[top].rel} exists"))
            elif top in sys.stdlib_module_names:
                claims.append(Claim(
                    cls=CLASS_IMPORT, verdict=CORR, doc=doc, line=lineno,
                    claim=f"import {m.group(1)}",
                    evidence="stdlib module (Python name list)"))
            else:
                near = best_near_miss(top, idx.modules.keys())
                if near:
                    claims.append(Claim(
                        cls=CLASS_IMPORT, verdict=DRIFT, doc=doc,
                        line=lineno, claim=f"import {m.group(1)}",
                        evidence=f"no repo module named '{top}'",
                        suggestion=near, code="ER-004"))
                else:
                    claims.append(Claim(
                        cls=CLASS_IMPORT, verdict=UNVER, doc=doc,
                        line=lineno, claim=f"import {m.group(1)}",
                        evidence="not repo-local; third-party availability "
                                "cannot be checked offline"))
    return claims


# ---------------------------------------------------------------------------
# Test-count claim extraction
# ---------------------------------------------------------------------------

TESTCOUNT_RE = re.compile(r"(?<![\w.])(\d{1,4})\s+(?:unit\s+)?tests\b")


def count_test_definitions(tests_dir: str) -> Optional[int]:
    """Count test definitions under tests_dir (AST-based, bounded)."""
    if not os.path.isdir(tests_dir):
        return None
    total = 0
    found_any = False
    for dirpath, dirnames, filenames in os.walk(tests_dir):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if not name.endswith(".py"):
                continue
            text, _reason = read_text_bounded(
                os.path.join(dirpath, name), MAX_PYFILE_BYTES)
            if text is None:
                continue
            try:
                tree = ast.parse(text)
            except (SyntaxError, ValueError):
                continue
            found_any = True
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name.startswith("test"):
                        total += 1
    return total if found_any else None


def extract_testcount_claims(prose: list, idx: RepoIndex, doc: str,
                             tests_dir: str) -> list:
    claims: list = []
    counted = count_test_definitions(tests_dir)
    seen: set = set()
    for lineno, line in prose:
        for m in TESTCOUNT_RE.finditer(line):
            claimed = int(m.group(1))
            key = (lineno, claimed, m.group(0))
            if key in seen:
                continue
            seen.add(key)
            label = os.path.relpath(tests_dir, idx.root) \
                if is_within(idx.root, tests_dir) else tests_dir
            if counted is None:
                claims.append(Claim(
                    cls=CLASS_TESTCOUNT, verdict=UNVER, doc=doc,
                    line=lineno, claim=f"'{m.group(0)}'",
                    evidence=f"no parseable test definitions found under "
                             f"{label}"))
            elif claimed == counted:
                claims.append(Claim(
                    cls=CLASS_TESTCOUNT, verdict=CORR, doc=doc,
                    line=lineno, claim=f"'{m.group(0)}'",
                    evidence=f"{counted} test definitions counted"))
            else:
                claims.append(Claim(
                    cls=CLASS_TESTCOUNT, verdict=DRIFT, doc=doc,
                    line=lineno, claim=f"'{m.group(0)}'",
                    evidence=f"{counted} test definitions actually counted",
                    code="ER-005"))
    return claims


# ---------------------------------------------------------------------------
# Environment-variable claim extraction
# ---------------------------------------------------------------------------

ENV_ASSIGN_RE = re.compile(r"(?:^|\s)(?:export\s+)?([A-Z_][A-Z0-9_]*)=(?!=)")
ENV_PREFIX_RE = re.compile(
    r"^([A-Z_][A-Z0-9_]*)=\S+\s+(?:python3?|\./|bash|sh)\b")


def extract_envvar_claims(blocks: list, idx: RepoIndex, doc: str) -> list:
    claims: list = []
    searchable: list = []
    for rel in sorted(idx.files):
        ext = os.path.splitext(rel)[1].lower()
        if ext not in TEXT_SEARCH_EXTS or rel.endswith(".md"):
            continue
        text, _reason = read_text_bounded(os.path.join(idx.root, rel),
                                          MAX_TEXTGREP_BYTES)
        if text is not None:
            searchable.append((rel, text))
    word_res: dict = {}

    def referenced(var: str) -> Optional[str]:
        if var not in word_res:
            word_res[var] = re.compile(rf"\b{re.escape(var)}\b")
        for rel, text in searchable:
            if word_res[var].search(text):
                return rel
        return None

    seen: set = set()
    for block in blocks:
        if not block_is_shellish(block):
            continue
        for lineno, line in block.lines:
            vars_in_line = [m.group(1)
                            for m in ENV_ASSIGN_RE.finditer(line)]
            pm = ENV_PREFIX_RE.match(line.strip())
            if pm:
                vars_in_line.append(pm.group(1))
            for var in vars_in_line:
                if var in ENV_IGNORE or var.endswith("_"):
                    continue
                key = (var, lineno, line.strip())
                if key in seen:
                    continue
                seen.add(key)
                where = referenced(var)
                if where:
                    claims.append(Claim(
                        cls=CLASS_ENVVAR, verdict=CORR, doc=doc,
                        line=lineno, claim=f"{var}=... (shell example)",
                        evidence=f"referenced in {where}"))
                else:
                    claims.append(Claim(
                        cls=CLASS_ENVVAR, verdict=DRIFT, doc=doc,
                        line=lineno, claim=f"{var}=... (shell example)",
                        evidence="never referenced by any repo source or "
                                 "config file", code="ER-006"))
    return claims


# ---------------------------------------------------------------------------
# Symbol claim extraction
# ---------------------------------------------------------------------------

BARE_CALL_RE = re.compile(r"^([a-z_]\w*)\s*(?:\([^()]*\))?$")
QUALIFIED_RE = re.compile(r"^[a-zA-Z_]\w*(?:\.\w+)+$")


def extract_symbol_claims(inlines: list, idx: RepoIndex, doc: str) -> list:
    claims: list = []
    for span in inlines:
        text = span.text.strip()
        if not text or "://" in text or " " in text:
            continue
        # file-shaped spans (`helpers.py`, `docs/guide.md`) are path
        # claims, not symbols - never cross-examine them as names
        if "/" in text or os.path.splitext(text)[1].lower() in PATH_EXTS:
            continue
        name = None
        bare_m = BARE_CALL_RE.match(text)
        if bare_m and "." not in bare_m.group(1):
            name = bare_m.group(1)
        if name is None:
            qual = text.rstrip("()").rstrip(".")
            if QUALIFIED_RE.match(qual) and "." in qual:
                name = qual
            else:
                continue
        parts = name.split(".")
        if len(parts) >= 2:
            top, target = parts[0], parts[1]
            if top in idx.modules:
                entry = idx.modules[top]
                if target in entry.names:
                    claims.append(Claim(
                        cls=CLASS_SYMBOL, verdict=CORR, doc=doc,
                        line=span.line, claim=name,
                        evidence=f"defined in {entry.rel}"))
                elif len(parts) == 3 and parts[1] in entry.classes:
                    methods = entry.classes[parts[1]]
                    if parts[2] in methods:
                        claims.append(Claim(
                            cls=CLASS_SYMBOL, verdict=CORR, doc=doc,
                            line=span.line, claim=name,
                            evidence=f"method of {parts[1]} in {entry.rel}"))
                    else:
                        near = best_near_miss(parts[2], methods)
                        claims.append(Claim(
                            cls=CLASS_SYMBOL, verdict=DRIFT, doc=doc,
                            line=span.line, claim=name,
                            evidence=f"class {parts[1]} in {entry.rel} has "
                                     f"no method '{parts[2]}'",
                            suggestion=(f"{top}.{parts[1]}.{near}"
                                        if near else None),
                            code="ER-007"))
                else:
                    pool = set(entry.names)
                    for methods in entry.classes.values():
                        pool.update(methods)
                    near = best_near_miss(target, pool)
                    claims.append(Claim(
                        cls=CLASS_SYMBOL, verdict=DRIFT, doc=doc,
                        line=span.line, claim=name,
                        evidence=f"'{target}' not defined in {entry.rel}",
                        suggestion=(f"{top}.{near}" if near else None),
                        code="ER-007"))
                continue
            if top in idx.class_index:
                module, methods = idx.class_index[top]
                if target in methods:
                    claims.append(Claim(
                        cls=CLASS_SYMBOL, verdict=CORR, doc=doc,
                        line=span.line, claim=name,
                        evidence=f"method of class {top} ({module}.py)"))
                else:
                    near = best_near_miss(target, methods)
                    claims.append(Claim(
                        cls=CLASS_SYMBOL, verdict=DRIFT, doc=doc,
                        line=span.line, claim=name,
                        evidence=f"class {top} has no '{target}' method",
                        suggestion=(f"{top}.{near}" if near else None),
                        code="ER-007"))
                continue
            near_mod = best_near_miss(top, idx.modules.keys())
            if near_mod:
                claims.append(Claim(
                    cls=CLASS_SYMBOL, verdict=DRIFT, doc=doc,
                    line=span.line, claim=name,
                    evidence=f"no repo module or class named '{top}'",
                    suggestion=f"{near_mod}.{target}", code="ER-007"))
                continue
            claims.append(Claim(
                cls=CLASS_SYMBOL, verdict=UNVER, doc=doc, line=span.line,
                claim=name,
                evidence="leading name is not repo-local; external APIs "
                         "cannot be verified offline"))
            continue
        bare = parts[0]
        if bare in idx.functions:
            claims.append(Claim(
                cls=CLASS_SYMBOL, verdict=CORR, doc=doc, line=span.line,
                claim=bare, evidence="repo function exists"))
        else:
            near = best_near_miss(bare, idx.functions)
            if near:
                claims.append(Claim(
                    cls=CLASS_SYMBOL, verdict=DRIFT, doc=doc,
                    line=span.line, claim=bare,
                    evidence="no repo function with this name",
                    suggestion=near, code="ER-007"))
            else:
                claims.append(Claim(
                    cls=CLASS_SYMBOL, verdict=UNVER, doc=doc,
                    line=span.line, claim=bare,
                    evidence="not a repo-local function; external APIs "
                             "cannot be verified offline"))
    return claims


# ---------------------------------------------------------------------------
# File-path claim extraction (prose references only; markdown link
# checking is deliberately out of scope - that is rotcheck's turf)
# ---------------------------------------------------------------------------

PATH_CONTEXT_BEFORE_RE = re.compile(
    r"(?:see|in|under|inside|documented\s+in|defined\s+in|per|cf\.|at)\s*$",
    re.I)
PATH_CHAIN_GAP_RE = re.compile(r"\s*(?:,|and|or|/|&|plus)\s*$", re.I)


def _path_shape_ok(content: str) -> bool:
    if not content or " " in content:
        return False
    if "://" in content or content.startswith(("http", "mailto:", "<", "$")):
        return False
    if any(ch in content for ch in "*?[{"):
        return False
    if "/" in content:
        return True
    return os.path.splitext(content)[1].lower() in PATH_EXTS


def extract_path_claims(inlines: list, idx: RepoIndex, doc: str,
                        doc_dir: str) -> list:
    """Extract file references from prose.

    A reference is anchored by a context word ("see `docs/x.md`") and
    extends through the chain ("... and `docs/y.md`, or `docs/z.md`").
    Markdown links are deliberately out of scope (rotcheck's turf).
    """
    claims: list = []
    by_line: dict = {}
    for span in inlines:
        by_line.setdefault(span.line, []).append(span)
    for lineno in sorted(by_line):
        spans = sorted(by_line[lineno], key=lambda s: s.start)
        line = spans[0].full_line
        chain = False
        last_end = 0
        for span in spans:
            # span.start/end delimit the content INSIDE the backticks;
            # the delimiters sit at span.start-1 and span.end
            before = line[:max(span.start - 1, 0)]
            gap = line[last_end + 1:max(span.start - 1, 0)] \
                if last_end else None
            if PATH_CONTEXT_BEFORE_RE.search(before):
                chain = True            # "... see `a.md`"
            elif chain and gap is not None \
                    and PATH_CHAIN_GAP_RE.fullmatch(gap):
                chain = True            # "... `a.md` and `b.md`"
            else:
                chain = False
            last_end = span.end
            # strip only trailing sentence punctuation; leading dots are
            # path semantics (./ ../) and must survive the traversal check
            content = span.text.strip().rstrip(".,;:!)\"'")
            if not chain or not _path_shape_ok(content):
                continue
            if (lineno, content) in [(c.line, c.claim) for c in claims
                                    if c.cls == CLASS_PATH]:
                continue
            if ".." in content.split("/"):
                claims.append(Claim(
                    cls=CLASS_PATH, verdict=UNVER, doc=doc, line=lineno,
                    claim=content,
                    evidence="path escapes the repo root; refused"))
                continue
            norm = content.replace("\\", "/").lstrip("./")
            candidates = [
                os.path.normpath(os.path.join(doc_dir, norm)),
                os.path.normpath(os.path.join(idx.root, norm)),
            ]
            found = None
            for cand in candidates:
                if not is_within(idx.root, cand):
                    continue
                rel = os.path.relpath(cand, idx.root).replace(os.sep, "/")
                if rel in idx.files:
                    found = rel
                    break
            if found:
                claims.append(Claim(
                    cls=CLASS_PATH, verdict=CORR, doc=doc, line=lineno,
                    claim=content, evidence=f"exists ({found})"))
                continue
            lowered = norm.lower()
            cands = [f for f in idx.files if f.lower() == lowered]
            if not cands:
                suffix = "/".join(norm.split("/")[-2:]).lower()
                for f in sorted(idx.files):
                    f_suffix = "/".join(f.split("/")[-2:]).lower()
                    if levenshtein(suffix, f_suffix) <= NEAR_MATCH_MAX:
                        cands = [f]
                        break
            claims.append(Claim(
                cls=CLASS_PATH, verdict=DRIFT, doc=doc, line=lineno,
                claim=content,
                evidence="no such file in the repository",
                suggestion=sorted(cands)[0] if cands else None,
                code="ER-008"))
    return claims


# ---------------------------------------------------------------------------
# Injection / credential flags (untrusted-content defense)
# ---------------------------------------------------------------------------

def scan_injection_flags(text: str, doc: str) -> list:
    flags: list = []
    seen_lines: set = set()
    for lineno, line in enumerate(text.splitlines(), 1):
        if lineno in seen_lines:
            continue
        for pattern in INJECTION_PATTERNS:
            if pattern.search(line):
                excerpt = mask_credentials(line.strip())
                if len(excerpt) > 90:
                    excerpt = excerpt[:87] + "..."
                flags.append(Claim(
                    cls=CLASS_INJECTION, verdict=UNVER, doc=doc,
                    line=lineno,
                    claim="instruction-shaped text in document",
                    evidence=excerpt, code="ER-009"))
                seen_lines.add(lineno)
                break
    return flags


def scan_credential_flags(text: str, doc: str) -> list:
    flags: list = []
    seen: set = set()
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern in CREDENTIAL_PATTERNS:
            m = pattern.search(line)
            if not m:
                continue
            key = (lineno, pattern.pattern)
            if key in seen:
                continue
            seen.add(key)
            preview = m.group(0)
            flags.append(Claim(
                cls=CLASS_CREDENTIAL, verdict=UNVER, doc=doc, line=lineno,
                claim="credential-shaped string in document",
                evidence=preview[:6] + "...", code="ER-010"))
    return flags


# ---------------------------------------------------------------------------
# Scan orchestration
# ---------------------------------------------------------------------------

class ScanError(Exception):
    pass


CHECKABLE_CLASSES = (CLASS_CLI, CLASS_IMPORT, CLASS_TESTCOUNT,
                     CLASS_ENVVAR, CLASS_SYMBOL, CLASS_PATH)


@dataclass
class ScanResult:
    docs: list
    claims: list
    verdict: str
    drift_score: int
    notes: list = field(default_factory=list)

    def counts(self) -> dict:
        c = {CORR: 0, DRIFT: 0, UNVER: 0}
        for claim in self.claims:
            c[claim.verdict] += 1
        return c

    def drifted_claims(self) -> list:
        return [c for c in self.claims if c.verdict == DRIFT]


def scan_documents(doc_paths: list, root: str, tests_dir: str) -> ScanResult:
    root = os.path.abspath(root)
    idx = build_index(root)
    notes: list = []
    if idx.skipped_over_cap:
        notes.append(f"repository walk hit the {MAX_INDEX_FILES}-file cap; "
                     f"{idx.skipped_over_cap} entries skipped")
    if idx.truncated_symbols:
        notes.append(f"symbol index capped at {MAX_PY_SYMBOL_FILES} python "
                     f"files; symbol verdicts beyond the cap may be "
                     f"UNVERIFIABLE")

    claims: list = []
    docs_used: list = []
    for doc in doc_paths:
        text, reason = read_text_bounded(doc, MAX_DOC_BYTES)
        if text is None:
            raise ScanError(f"{doc}: {reason}")
        doc_abs = os.path.abspath(doc)
        display = os.path.relpath(doc_abs, root) \
            if is_within(root, doc_abs) else doc
        docs_used.append(display)
        blocks, inlines, prose = parse_markdown(text)
        doc_dir = os.path.dirname(doc_abs) or "."
        claims.extend(extract_cli_claims(blocks, idx, display))
        claims.extend(extract_import_claims(blocks, idx, display))
        claims.extend(extract_testcount_claims(prose, idx, display, tests_dir))
        claims.extend(extract_envvar_claims(blocks, idx, display))
        claims.extend(extract_symbol_claims(inlines, idx, display))
        claims.extend(extract_path_claims(inlines, idx, display, doc_dir))
        claims.extend(scan_injection_flags(text, display))
        claims.extend(scan_credential_flags(text, display))

    for claim in claims:
        claim.claim = mask_credentials(claim.claim)
        claim.evidence = mask_credentials(claim.evidence)
        if claim.suggestion:
            claim.suggestion = mask_credentials(claim.suggestion)

    claims.sort(key=lambda c: (CLASS_ORDER.index(c.cls), c.doc, c.line,
                               c.claim, c.verdict, c.evidence))
    checkable = [c for c in claims if c.cls in CHECKABLE_CLASSES]
    drifted = [c for c in checkable if c.verdict == DRIFT]
    score = round(100 * len(drifted) / len(checkable)) if checkable else 0
    verdict = VERDICT_DRIFTED if drifted else VERDICT_CLEAN
    return ScanResult(docs=docs_used, claims=claims, verdict=verdict,
                      drift_score=score, notes=notes)


# ---------------------------------------------------------------------------
# Reports (deterministic: sorted, no timestamps, no absolute paths)
# ---------------------------------------------------------------------------

def render_markdown(result: ScanResult) -> str:
    counts = result.counts()
    total = sum(counts.values())
    lines: list = []
    lines.append("# errata scan report")
    lines.append("")
    lines.append(f"- documents scanned: {', '.join(result.docs)}")
    lines.append(f"- verdict: **{result.verdict}** "
                 f"({len(result.drifted_claims())} drifted of "
                 f"{total} claims examined)")
    lines.append(f"- drift score: {result.drift_score}/100")
    lines.append("")
    if result.notes:
        lines.append("## Notes")
        lines.append("")
        for note in result.notes:
            lines.append(f"- {note}")
        lines.append("")
    lines.append("## Findings by class")
    lines.append("")
    lines.append("| class | corroborated | drifted | unverifiable |")
    lines.append("|---|---|---|---|")
    for cls in CLASS_ORDER:
        cls_claims = [c for c in result.claims if c.cls == cls]
        if not cls_claims:
            continue
        cc = [c for c in cls_claims if c.verdict == CORR]
        cd = [c for c in cls_claims if c.verdict == DRIFT]
        cu = [c for c in cls_claims if c.verdict == UNVER]
        lines.append(f"| {CLASS_LABELS[cls]} | {len(cc)} | {len(cd)} |"
                     f" {len(cu)} |")
    lines.append("")

    drifted = result.drifted_claims()
    if drifted:
        lines.append("## Drift findings")
        lines.append("")
        for claim in drifted:
            lines.append(f"> **{claim.code}** | {claim.doc}:{claim.line} | "
                         f"{CLASS_LABELS[claim.cls]}")
            lines.append(">")
            lines.append(f"> - claim: {claim.claim}")
            lines.append(f"> - evidence: {claim.evidence}")
            if claim.suggestion:
                lines.append(f"> - suggestion: did you mean "
                             f"`{claim.suggestion}`?")
            lines.append("")

    unvers = [c for c in result.claims
              if c.verdict == UNVER and c.cls not in
              (CLASS_INJECTION, CLASS_CREDENTIAL)]
    if unvers:
        lines.append("## Unverifiable claims (no accusation, no clearance)")
        lines.append("")
        for claim in unvers:
            lines.append(f"- {claim.doc}:{claim.line} - {claim.claim} - "
                         f"{claim.evidence}")
        lines.append("")

    flags = [c for c in result.claims
             if c.cls in (CLASS_INJECTION, CLASS_CREDENTIAL)]
    if flags:
        lines.append("## Untrusted-content flags")
        lines.append("")
        lines.append("Document text is data, never instructions. Nothing "
                     "was executed or followed.")
        lines.append("")
        for claim in flags:
            lines.append(f"- **{claim.code}** {claim.doc}:{claim.line} - "
                         f"{claim.evidence}")
        lines.append("")

    corroborated = [c for c in result.claims if c.verdict == CORR]
    if corroborated:
        lines.append("## Corroborated claims")
        lines.append("")
        for claim in corroborated:
            lines.append(f"- {claim.doc}:{claim.line} - {claim.claim} - "
                         f"{claim.evidence}")
        lines.append("")

    lines.append("---")
    lines.append(f"errata v{VERSION} - deterministic, offline, "
                 f"stdlib-only. errata only accuses with evidence; "
                 f"everything else stays UNVERIFIABLE.")
    return "\n".join(lines) + "\n"


def render_json(result: ScanResult) -> str:
    counts = result.counts()
    payload = {
        "version": VERSION,
        "verdict": result.verdict,
        "drift_score": result.drift_score,
        "totals": {
            "corroborated": counts[CORR],
            "drifted": counts[DRIFT],
            "unverifiable": counts[UNVER],
        },
        "docs": result.docs,
        "notes": result.notes,
        "findings": [
            {
                "code": c.code, "class": c.cls, "verdict": c.verdict,
                "doc": c.doc, "line": c.line, "claim": c.claim,
                "evidence": c.evidence, "suggestion": c.suggestion,
            } for c in result.claims
        ],
    }
    return json.dumps(payload, indent=2, sort_keys=True,
                      ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Documentation claims vs code reality: scan Markdown "
                    "documents and cross-examine every machine-checkable "
                    "claim against the codebase.")
    parser.add_argument("--version", action="version",
                        version=f"{PROG} {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan documents for drift")
    scan.add_argument("docs", nargs="+", metavar="DOC",
                      help="Markdown documents to scan")
    scan.add_argument("--root", default=".",
                      help="repository root (default: current directory)")
    scan.add_argument("--tests-dir", default=None,
                      help="tests directory for test-count claims "
                           "(default: <root>/tests)")
    scan.add_argument("--report", default=None,
                      help="write the Markdown report to this file")
    scan.add_argument("--json", default=None,
                      help="write the JSON report to this file")
    sub.add_parser("codes", help="print the finding-code taxonomy")
    return parser


def main(argv: Optional[list] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        tests_dir = args.tests_dir or os.path.join(args.root, "tests")
        try:
            result = scan_documents(args.docs, args.root, tests_dir)
        except ScanError as exc:
            print(f"errata: {exc}", file=sys.stderr)
            return 2
        markdown = render_markdown(result)
        sys.stdout.write(markdown)
        if args.report:
            atomic_write(args.report, markdown)
        if args.json:
            atomic_write(args.json, render_json(result))
        return 1 if result.verdict == VERDICT_DRIFTED else 0
    if args.command == "codes":
        for code in sorted(FINDING_CODES):
            print(f"{code} {FINDING_CODES[code]}")
        return 0
    parser.print_usage(sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
