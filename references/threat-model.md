# Threat model

## What errata claims to be

A deterministic, offline verifier for documentation claims. It answers
"does the codebase support what this document says?" - nothing more.

## What errata can prove

- A claim is CORROBORATED: the repo positively contains the flag,
  import, symbol, file, reference or count the doc mentions.
- A claim is DRIFTED: the repo positively contradicts it (flag not in
  the argparse surface, symbol not in the module's AST, file not in
  the index, count differs, variable unreferenced).

## What errata cannot prove (and says so)

- **Third-party reality.** Imports of packages not in the repo, and
  any URL, are UNVERIFIABLE: errata is offline by design and never
  fetches anything.
- **Semantics.** errata checks that `--format` exists, not that the
  documented behavior of `--format` is accurate. Prose meaning is out
  of scope.
- **Untagged indented code.** 4-space-indented "code" is treated as
  prose (precision over recall).
- **Subparser-scoped flags.** Flags are checked against the script's
  file-level union of option strings, so a flag legal only for a
  different subcommand still corroborates (lenient direction only -
  never a false accusation).
- **Dynamic CLIs.** Scripts whose argparse surface is built at
  runtime in non-AST-visible ways produce no surface; claims about
  them are UNVERIFIABLE.
- **Tampered code.** Like any local audit, errata trusts the working
  tree it is pointed at.

## Untrusted-content defense

Documents are data, never instructions:

1. **Structural**: there is no execution path from document content
   to engine behavior. Code blocks are regex-parsed; scripts are
   AST-parsed, never imported or run. The engine imports only
   `argparse`, `ast`, `json`, `os`, `re`, `sys`, `dataclasses`,
   `typing` (AST-pinned by tests); no `subprocess`, no `socket`, no
   `urllib`, no `eval`/`exec`.
2. **Flagged**: instruction-shaped text in a document is reported as
   a data finding (ER-009) so a reviewer knows it is there.
3. **Masked**: credential-shaped strings are masked in every rendered
   output (ER-010), so reports cannot become the leak vector.
4. **Tested**: adversarial tests pin that injection payloads cannot
   flip verdicts or mint findings, and that raw fixture credentials
   never appear in reports.

## Filesystem safety

Read-only over the scan root. Path-traversal references (`../`) are
refused, never resolved. Resolution helpers enforce containment via
`os.path.commonpath`. Report writes are atomic (temp file + rename)
and the scanned documents are never modified (hash-verified in
tests).

## Resource safety

Document size cap (2 MB, refusal - not truncation - above it),
repo-walk cap (10k files, reported as a note), symbol-index cap (400
Python files, reported), per-file parse cap, bounded Levenshtein with
early exit. No retries, no loops without termination: single-pass
algorithms throughout.

## Alternatives landscape (why this exists)

- **Link checkers** (including our own `rotcheck`) verify that
  referenced URLs/files resolve - they never check that a CLI example
  or a "N tests" claim matches the code.
- **Anchor-based drift linters** (e.g. Fiberplane's drift) require
  opt-in anchors in the docs and git provenance; they detect "code
  changed under an anchored doc", not uninstrumented claims.
- **LLM-based doc assistants** check whatever a model believes;
  determinism and auditability suffer, and the failure mode is a
  confident model grading its own homework.

errata is complementary: deterministic cross-examination of the
claims themselves, on any uninstrumented Markdown, with evidence on
both sides of every verdict.
