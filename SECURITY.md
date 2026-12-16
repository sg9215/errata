# Security Policy

## Supported versions

Only the latest release line receives security fixes.

## Reporting a vulnerability

Open a private security advisory via the GitHub
"Report a vulnerability" option, or contact the maintainer through a
GitHub issue asking for a private channel. Please include a minimal
reproduction and, if relevant, the finding code you believe is
affected. Reports are triaged within 7 days.

## What this project considers a security issue

- Any path by which content from a scanned document could be
  executed, evaluated, or used to change engine behavior beyond the
  reported findings.
- Any leak of a credential-shaped string from a scanned document
  into an unmasked report location.
- Any write outside the report files explicitly requested on the
  command line.
- Path traversal: any way a document reference can cause the engine
  to read, resolve or confirm a location outside the scan root.

## Design guarantees (and their tests)

- The engine imports only `argparse`, `ast`, `json`, `os`, `re`,
  `sys`, `dataclasses`, `typing` - no subprocess, socket or urllib,
  no eval or exec calls (AST-pinned by `tests/test_security.py`).
- Scanned documents are treated as untrusted data; instruction-
  shaped text is flagged (ER-009) and cannot flip verdicts
  (adversarial tests pin this).
- Credential-shaped strings are masked in every rendered output
  (ER-010); CI proves the raw fixture credential never appears in
  any report.
- Scanned documents are never modified (SHA-256 verified in tests
  and CI).
