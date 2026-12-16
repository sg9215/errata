# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-16

### Added

- First release: deterministic, offline cross-examination of
  documentation claims against the codebase.
- Six claim classes: CLI examples (flags, subcommands, `-m` module
  form), imports, test counts, environment variables, symbols and
  file references - with CORROBORATED / DRIFTED / UNVERIFIABLE
  verdicts and cited evidence on both sides.
- Ten finding codes (ER-001..ER-010) including two untrusted-content
  data flags: injection-shaped text (ER-009, flagged, never followed)
  and credential-shaped strings (ER-010, masked in every output).
- Rename suggestions via bounded edit distance on flags, subcommands,
  imports, symbols and paths.
- Deterministic Markdown + JSON reports (sorted, no timestamps, no
  absolute paths) with atomic writes and a stable exit-code contract
  (0 CLEAN / 1 DRIFTED / 2 usage error).
- `codes` command printing the taxonomy.
- Deliberately drifted demo fixture whose committed report exhibits
  all ten finding codes; byte-replayable in CI.
- Self-scan: errata's CI scans its own README and requires exit 0,
  including a checkable test-count claim.
- 144 unit, CLI, adversarial and regression tests (five pinned
  regressions from the first end-to-end smoke run).

### Security

- Zero dependencies, stdlib only; imports AST-pinned by tests (no
  subprocess/socket/urllib, no eval/exec).
- Documents are parsed, never executed; path traversal refused;
  bounded walks, parses and documents; scanned files never modified
  (hash-verified in tests and CI).

[1.0.0]: https://github.com/sg9215/errata/releases/tag/v1.0.0
