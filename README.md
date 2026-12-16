<p align="center">
  <img src="assets/banner.png" alt="errata" width="880">
</p>

# errata

**Documentation makes claims. Code holds the truth.**

A zero-dependency, offline cross-examiner for documentation drift.
errata scans Markdown documents, extracts every machine-checkable
claim - CLI flags, subcommands, imports, symbols, environment
variables, test counts, file references - and verifies each one
against the actual codebase. Every claim gets a verdict with cited
evidence on both sides, and a rename suggestion when the drift looks
like a rename. Nothing in the scanned document is ever executed;
instruction-shaped text is flagged as data, credentials are masked in
every output.

```text
$ python3 errata.py scan README.md --root .

- verdict: **DRIFTED** (3 drifted of 21 claims examined)

> **ER-001** | README.md:13 | CLI examples
> - claim: invoice.py --output
> - evidence: not defined by argparse in invoice.py

> **ER-005** | README.md:46 | test counts
> - claim: '12 tests'
> - evidence: 3 test definitions actually counted
```

(Committed, real output: the deliberately drifted demo repo in
[examples/demo-repo](examples/demo-repo/README.md) and its full
report
[examples/reports/demo-repo.report.md](examples/reports/demo-repo.report.md)
- all ten finding codes in one scan, byte-replayable.)

[![CI](https://github.com/sg9215/errata/actions/workflows/ci.yml/badge.svg)](https://github.com/sg9215/errata/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org)
[![Dependencies](https://img.shields.io/badge/dependencies-zero-success)](#security-model)
[![Finding codes](https://img.shields.io/badge/finding_codes-10-red)](references/finding-codes.md)
[![Tests](https://img.shields.io/badge/tests-144-brightgreen)](tests/)

## The problem

AI agents now write documentation at machine speed, and the docs start
lying the moment the next refactor lands. A README says `--output`
where argparse says `--out`; it promises "142 passing tests" where
118 exist; it references `docs/cookbook.md`, which was never
committed; it teaches users to set an env var the code never reads.
The examples above are not hypothetical - they are the demo fixture,
but you have read all of them in real READMEs.

The pain is well documented on the human side, too: developers spend
three to ten hours a week searching for answers that should already
be documented, and new hires take months longer to become productive
when documentation is not current (2025 GetDX study, cited by
[dosu](https://dosu.dev/blog/how-to-catch-documentation-drift-claude-code-github-actions));
teams describe their docs as "actively harmful" once they go stale
([r/ExperiencedDevs](https://www.reddit.com/r/ExperiencedDevs/comments/1qejexx/documentation_is_three_years_out_of_date_and)).

## What makes it different

Existing tools each cover one slice:

- **Link checkers** (including my own
  [rotcheck](https://github.com/sg9215/rotcheck)) verify that
  referenced URLs and relative files resolve - never that a CLI
  example or a "N tests" claim matches the code.
- **Anchor-based drift linters** (e.g.
  [Fiberplane drift](https://blog.fiberplane.com/blog/drift-documentation-linter))
  need opt-in anchors in the docs plus git provenance; they detect
  "code changed under an anchored spec", not uninstrumented claims.
- **LLM-based assistants** judge whatever the model believes;
  determinism and auditability suffer.

errata is the missing piece: deterministic cross-examination of the
claims themselves, on any uninstrumented Markdown, with the codebase
as the record. It only accuses with evidence - when the code side
cannot positively contradict a claim, the verdict is honestly
UNVERIFIABLE, never a false accusation.

## Features

- **Six claim classes, ten finding codes** (ER-001..ER-010): CLI
  flags and subcommands verified against the script's argparse AST,
  imports against repo modules and the stdlib name list, test-count
  claims against an AST count, env vars against a repo-wide
  word-boundary search, symbols against the repo's AST index, file
  references against the file index - plus injection and credential
  data flags.
- **Rename suggestions**: "did you mean `--out`?" via bounded edit
  distance, on flags, subcommands, imports, symbols and paths.
- **Three verdicts**: CORROBORATED / DRIFTED / UNVERIFIABLE with cited
  evidence on both sides and a drift score.
- **Untrusted-data policy**: documents are parsed, never executed;
  instruction-shaped text is flagged as data (ER-009), credential
  shapes are masked everywhere (ER-010).
- **Deterministic and CI-ready**: byte-identical reports on re-run,
  a stable exit-code contract, and committed examples that CI
  regenerates and diffs.
- **Self-verifying**: this README is scanned by errata in CI - the
  engine must survive its own cross-examination on every commit.

## Architecture

Single stdlib-only engine (`errata.py`, Python 3.10+):

```
documents ── parse_markdown ──► code blocks / inline spans / prose
repo root ── build_index ──► files / modules / classes / functions
                │
                ▼
 six claim extractors + two data-flag scanners
                │
        mask_credentials (every rendered string)
                │
      sort ──► verdicts, drift score ──► md + json reports
```

Scripts referenced in examples are AST-parsed, never imported or run.
Full details in [references/engine-design.md](references/engine-design.md),
the claim rules in [references/claim-taxonomy.md](references/claim-taxonomy.md),
the code catalog in [references/finding-codes.md](references/finding-codes.md),
and the honest limits in
[references/threat-model.md](references/threat-model.md).

## Installation

No installation: one file, no dependencies, no network.

```sh
git clone https://github.com/sg9215/errata
cd errata
python3 errata.py --version
```

## Usage

Scan one or more documents against a repo root:

```sh
python3 errata.py scan README.md --root .
python3 errata.py scan README.md CONTRIBUTING.md --root . --report report.md --json report.json
```

By default test-count claims are verified against `tests/`; override
with `--tests-dir`:

```sh
python3 errata.py scan docs/ --root . --tests-dir test/unit
```

The taxonomy:

```sh
python3 errata.py codes
```

Exit codes are a contract: 0 CLEAN, 1 DRIFTED, 2 usage or input
error - wire the scan into CI as a gate.

## Configuration

None. The engine is read-only over the scan root, performs no
network access, and writes nothing except the report files you ask
for (atomically).

## Security model

- Zero dependencies, stdlib only; imports AST-pinned by tests (no
  subprocess, no socket, no urllib, no eval/exec).
- Scanned documents are data: no execution path exists from document
  content to engine behavior; injection payloads are flagged (ER-009)
  and provably cannot flip verdicts; credential shapes are masked in
  every output (ER-010).
- Read-only: documents are hash-verified unmodified by tests; path
  traversal is refused, never resolved; all walks, parses and edits
  are bounded with reported caps.
- Honest limits (see [references/threat-model.md](references/threat-model.md)):
  third-party imports and URLs stay UNVERIFIABLE offline; subparser
  flags are checked against the file-level surface (lenient
  direction only); dynamic CLIs yield no surface and no verdict.

## Testing

The suite is 144 tests - unit, CLI, adversarial and regression -
including five pinned regressions from the first end-to-end smoke run
(that number in the previous sentence is a claim; the CI self-scan
below verifies it against the real count):

```sh
cd tests && python3 -m unittest discover -v
```

CI additionally regenerates the committed demo report and diffs it
byte-for-byte, checks determinism (a second regeneration is
identical), proves the raw fixture credential never appears in any
report, requires exit 1 with all ten codes on the drifted demo
fixture, and self-scans this README expecting exit 0.

## Known limitations

- Offline by design: no URL checks (use rotcheck for links), no
  third-party package resolution.
- Semantic truth is out of scope: errata verifies that a flag exists,
  not that its documented behavior is accurate.
- Indented 4-space code blocks are treated as prose (precision over
  recall).
- Markdown link targets are not checked (link rot is rotcheck's
  problem).
- Positional-argument counts are not verified; only the first
  positional is cross-examined (against subcommands, when they
  exist).

## License

MIT - see [LICENSE](LICENSE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Security reports follow
[SECURITY.md](SECURITY.md).
