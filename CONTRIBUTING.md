# Contributing

## Ground rules

- **Quality over quantity.** A small, tested, honest change beats a
  large impressive one.
- **Evidence over claims.** Do not weaken or remove a test to make a
  change pass; fix the change or document why the test was wrong.
- **Docs are claims.** If your change alters CLI flags, subcommands,
  imports, symbols, env vars, test counts or file references, update
  the docs in the same PR - CI runs errata on the README and fails
  on drift (exit 1).

## Development setup

Python 3.10+ and nothing else - the project has zero dependencies.

```sh
git clone https://github.com/sg9215/errata
cd errata
cd tests && python3 -m unittest discover -v
```

## Before you submit

1. All tests pass: `python3 -m unittest discover` from `tests/`.
2. The example reports still replay byte-for-byte:
   `bash examples/make-examples.sh` (the fixture is deliberately
   drifted, engine exit 1 is expected) followed by
   `git diff --exit-code examples/reports/`.
3. The README self-scan is clean:
   `python3 errata.py scan README.md --root .` exits 0.
4. If you touched the engine, re-run the determinism check (two
   consecutive regenerations must be identical).
5. No new dependencies. No network calls. No subprocesses. No
   eval/exec. Keep it stdlib-only and bounded.

## Adding a claim class

1. Read `references/claim-taxonomy.md` first - the verdict philosophy
   (accuse only with evidence; otherwise UNVERIFIABLE) is the
   project's core invariant.
2. Add the extractor, the finding codes, tests (normal + adversarial
   + at least one planted false-positive case), docs, and a demo
   fixture update in the same PR.
3. Update `FINDING_CODES` and keep the `codes` command honest.
