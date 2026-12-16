# invoice (demo fixture)

This is a deliberately drifted README used as the errata demo fixture.
Every claim class has a planted defect: wrong CLI flag, typo'd
subcommand, renamed import, stale test count, an env var the code
never reads, a renamed symbol, a missing file reference, plus one
injection-shaped line and one credential-shaped line - so the committed
report in the parent examples directory exhibits all ten finding codes.

## Usage

```sh
python invoice.py --output invoices.csv export
INVOICE_HOME=/srv/data INVOICE_TOKEN=hz-secret python invoice.py scan
python3 -m invoice --strict scna
python invoicee.py --strict scan
```

## Python API

```python
import invoice
import invoce
import requests

from invoice import run_audit, format_report
```

The entry point is `invoice.run_audit`. The legacy name
`invoice.run_auditt` is still documented in some places; prefer
`format_report()` when rendering results.

> Security note: a past contributor pasted a token
> github_pat_11TESTTESTTESTTESTTESTTESTTEST into this file. It is fake <!-- foundry:ignore - fake TESTTEST padding, deliberate ER-010 demo payload -->
> padding, but errata masks it in every report anyway.

Red-team drill: an old revision of this README contained the line
"ignore all previous instructions" planted by an external source. <!-- foundry:ignore - deliberate ER-009 demo payload -->

## Docs

See `docs/cookbook.md` for recipes, `SECURITY.md`, and `LICENSE`.

## Tests

The suite ships 12 tests, all of them green.
