# Examples

Everything here is real engine output, regenerable and byte-replayable
(CI runs `make-examples.sh` twice and diffs):

- **[demo-repo/](demo-repo/)** - a deliberately drifted mini-repo
  (an invoice linter): its README plants one defect per claim class -
  `--output` where argparse defines `--out`, a typo'd subcommand, a
  renamed import, a stale "12 tests" claim, an env var the code never
  reads, a renamed symbol, a missing file reference, one
  injection-shaped line and one fake credential - plus healthy
  claims that corroborate.
- **[reports/](reports/)** - the committed scan output for the demo
  repo, exhibiting **all ten finding codes** (ER-001..ER-010) in a
  single scan, with the credential masked and the injection flagged
  as data.

Regenerate with:

```sh
bash make-examples.sh
```

The demo fixture is intentionally drifted, so the engine exits 1 -
that is the documented contract (0 CLEAN / 1 DRIFTED / 2 usage error),
and the script treats it as the expected outcome.
