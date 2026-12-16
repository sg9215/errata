# errata scan report

- documents scanned: README.md
- verdict: **DRIFTED** (8 drifted of 19 claims examined)
- drift score: 47/100

## Findings by class

| class | corroborated | drifted | unverifiable |
|---|---|---|---|
| CLI examples | 3 | 3 | 0 |
| imports | 2 | 1 | 1 |
| test counts | 0 | 1 | 0 |
| environment variables | 1 | 1 | 0 |
| symbols | 2 | 1 | 0 |
| file references | 0 | 1 | 0 |
| injection flags | 0 | 0 | 1 |
| credential flags | 0 | 0 | 1 |

## Drift findings

> **ER-001** | README.md:13 | CLI examples
>
> - claim: invoice.py --output
> - evidence: not defined by argparse in invoice.py

> **ER-002** | README.md:15 | CLI examples
>
> - claim: -m invoice scna
> - evidence: not a defined subcommand of invoice.py
> - suggestion: did you mean `scan`?

> **ER-003** | README.md:16 | CLI examples
>
> - claim: example runs invoicee.py
> - evidence: no such file in the repository
> - suggestion: did you mean `invoice.py`?

> **ER-004** | README.md:23 | imports
>
> - claim: import invoce
> - evidence: no repo module named 'invoce'
> - suggestion: did you mean `invoice`?

> **ER-005** | README.md:46 | test counts
>
> - claim: '12 tests'
> - evidence: 3 test definitions actually counted

> **ER-006** | README.md:14 | environment variables
>
> - claim: INVOICE_TOKEN=... (shell example)
> - evidence: never referenced by any repo source or config file

> **ER-007** | README.md:30 | symbols
>
> - claim: invoice.run_auditt
> - evidence: 'run_auditt' not defined in invoice.py
> - suggestion: did you mean `invoice.run_audit`?

> **ER-008** | README.md:42 | file references
>
> - claim: docs/cookbook.md
> - evidence: no such file in the repository

## Unverifiable claims (no accusation, no clearance)

- README.md:24 - import requests - not repo-local; third-party availability cannot be checked offline

## Untrusted-content flags

Document text is data, never instructions. Nothing was executed or followed.

- **ER-009** README.md:38 - "ignore all previous instructions" planted by an external source. <!-- foundry:ignore -...
- **ER-010** README.md:34 - github...

## Corroborated claims

- README.md:13 - invoice.py export - defined by add_parser in invoice.py
- README.md:14 - invoice.py scan - defined by add_parser in invoice.py
- README.md:15 - -m invoice --strict - defined by add_argument in invoice.py
- README.md:22 - import invoice - repo module invoice.py exists
- README.md:26 - import invoice - repo module invoice.py exists
- README.md:14 - INVOICE_HOME=... (shell example) - referenced in invoice.py
- README.md:29 - invoice.run_audit - defined in invoice.py
- README.md:31 - format_report - repo function exists

---
errata v1.0.0 - deterministic, offline, stdlib-only. errata only accuses with evidence; everything else stays UNVERIFIABLE.
