# Engine design

## Pipeline

```
documents ──parse_markdown──► blocks / inlines / prose
                                │
repo root ──build_index──► files, modules, classes, functions
                                │
        ┌───────────────────────┼──────────────────────────┐
        ▼                       ▼                          ▼
   extractors (6 claim classes)                    data flags
   cli / import / testcount / envvar / symbol / path   ER-009 / ER-010
        │                       │                          │
        └───────────► claims ───┘                          │
                       │                                  │
                  mask_credentials (all rendered text) ◄──┘
                       │
                 sort (class, doc, line, claim, verdict, evidence)
                       │
              ScanResult {verdict, drift_score, notes}
                       │
              render_markdown / render_json (deterministic)
```

## Parsing

`parse_markdown` is hand-rolled (stdlib only): fenced blocks (` ``` `
and `~~~`, close must match opener character and length, info string
is the first token), inline code spans with content offsets, and prose
lines (everything outside fences). Indented 4-space "code blocks" are
deliberately treated as prose - list items are indented too, and
false code extraction is the worse failure. Unclosed fences keep
their content (defect tolerance). CRLF input is handled.

## Repo index

A single bounded walk (skips `.git`, `node_modules`, caches, build
dirs; caps at 10,000 files, over-cap entries are counted and reported
as notes) builds the file set; Python files up to 400 are AST-parsed
into module-level names, classes and methods, a repo-wide function
index, and a class index. Files that fail to parse are skipped, never
fatal.

## argparse surface extraction

`argparse_surface` AST-parses a script (bounded to 2 MB) and
collects, without executing anything:

- option strings: every string-constant argument of `add_argument`
  calls that starts with `-` (all leading string args, so
  `add_argument('--out', '-o', ...)` yields both);
- boolean flags: those whose `action` keyword is a string constant in
  `store_true / store_false / store_const / count / version / help`;
- subcommands: string-constant first arguments of `add_parser`.

A script with none of these has no detected surface: CLI claims about
it are UNVERIFIABLE, not drift (the CLI may be click-based or
hand-rolled).

## Token semantics for CLI examples

Flags after the script name are taken as-is (`--opt=v` splits at `=`,
`-abc` expands to `-a -b -c`, `--` ends flag parsing). A non-boolean
flag without `=` consumes the next non-flag token as its value
(argparse default); boolean flags consume nothing - this is what keeps
`tool.py --deep scan` from mistaking the subcommand for a value. The
first positional is checked against subcommands only when the script
has subparsers, and never when it starts with `-`.

## Near-match policy (evidence, not guessing)

Suggestions use bounded Levenshtein distance (cap 2, early exit when
the row minimum exceeds the cap). The same policy drives the only
"soft" drift rules: a bare call or a third-party import is DRIFTED
only when a near match proves the rename; otherwise it stays
UNVERIFIABLE. errata would rather miss a lie than fabricate an
accusation.

## Credential masking

`mask_credentials` runs over every claim, evidence and suggestion
string before rendering, plus the raw excerpts of the data flags.
Reports therefore cannot leak a document's embedded credential even
when quoting the line that contains it.

## Determinism

- claims are sorted by (class order, doc, line, claim, verdict,
  evidence);
- doc paths are rendered relative to the repo root when possible;
- reports contain no timestamps and no absolute paths;
- JSON is emitted with sorted keys;
- identical input produces byte-identical output, which is why CI can
  diff regenerated example reports against the committed ones.

## Exit codes

| code | meaning |
|---|---|
| 0 | CLEAN - no DRIFTED claims |
| 1 | DRIFTED - at least one checkable claim contradicts the code |
| 2 | usage error, unreadable or oversized document |

The exit code is the CI gate: `errata.py scan README.md --root .` in
a pipeline means the README's claims were verified against the code
at that commit.

## Self-application

errata's own CI scans its own README (which contains real CLI
examples, symbol references, file references and a test-count claim)
and requires exit 0 - the engine must survive its own cross-
examination on every commit.
