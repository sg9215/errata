# Claim taxonomy

errata extracts six classes of machine-checkable claims from Markdown
documents and verifies each against the codebase. One principle
governs all of them: **accuse only with evidence** - a claim is
DRIFTED only when the code side positively contradicts it; otherwise
it is CORROBORATED or UNVERIFIABLE.

## 1. CLI examples (`cli`)

**Where.** Fenced code blocks tagged sh/bash/shell/console/terminal
(or untagged), including `$ ` prompt forms.

**Extraction.** Lines invoking `python`/`python3` with a `.py` script
or `-m module`; tokens after the script name are split into flags
(`--opt`, `--opt=v`, `-abc` expands to `-a -b -c`), flag values (the
next non-flag token, except for known boolean flags), and the first
positional.

**Verification.** The referenced script is resolved under the repo
root (traversal refused) and its argparse surface is extracted from
the AST: option strings from every `add_argument` call, subcommands
from `add_parser`, boolean flags from `action='store_true'/'store_false'/
'count'/'version'/'help'`. Flags are checked against option strings;
the first positional is checked against subcommands only when the
script has subparsers.

**Honesty rules.** A script with no detected argparse surface yields
UNVERIFIABLE (the CLI may be click-based); a missing script with no
near match is an illustrative example (UNVERIFIABLE); subparser
flags are checked against the file-level union (documented limitation).

## 2. Imports (`import`)

**Where.** Fenced code blocks tagged python (or untagged).

**Extraction.** `import X` / `from X import ...` statements; the top
segment is the claim.

**Verification.** Repo-local module (file or package) -> CORROBORATED;
stdlib name (from `sys.stdlib_module_names`) -> CORROBORATED; near-miss
of a repo module (edit distance <= 2) -> DRIFTED with suggestion;
everything else (third-party) -> UNVERIFIABLE, because third-party
availability cannot be checked offline.

## 3. Test counts (`testcount`)

**Where.** Prose lines (outside code fences).

**Extraction.** "N tests" / "N unit tests" (plural form, numbers of
1-4 digits, not preceded by a word character or dot - so "3.10" is
never read as a count).

**Verification.** `test*` function/method definitions under the tests
directory are counted by AST. Equal -> CORROBORATED; different ->
DRIFTED with the real count as evidence. No parseable test files ->
UNVERIFIABLE.

## 4. Environment variables (`envvar`)

**Where.** Shell-ish code blocks.

**Extraction.** `VAR=...` assignments (with or without `export`,
including `VAR=x python ...` prefix forms). Universal system variables
(PATH, HOME, PYTHONPATH, ...) are ignored via a fixed list.

**Verification.** Word-boundary search across the repo's code and
config files (py/sh/yaml/yaml/toml/json/js/ts/cfg/ini - Markdown
excluded so a doc cannot corroborate itself). Referenced somewhere ->
CORROBORATED with the file; referenced nowhere -> DRIFTED.

## 5. Symbols (`symbol`)

**Where.** Inline code spans in prose.

**Extraction.** Qualified names (`mod.attr`, `Class.method`) and
bare calls (`func()`). File-shaped spans (containing `/` or ending in
a known extension) are skipped - they are path references, not names.

**Verification.** Against the repo's AST symbol index (module-level
functions/classes/assignments, class methods). Repo-local and defined
-> CORROBORATED; missing with a near match (edit distance <= 2) ->
DRIFTED with suggestion; leading name not repo-local -> UNVERIFIABLE
(external API). A bare call is only DRIFTED on a near-miss against a
repo function - otherwise it stays UNVERIFIABLE.

## 6. File references (`path`)

**Where.** Inline code spans in prose, anchored by a reference context
word (see / in / under / inside / documented in / defined in / per /
cf. / at) and extended through chains (", and `y.md`", ", `z.md`").

**Extraction.** No whitespace, no URL, no globs, no `$`; must contain
`/` or end in a known code/doc extension. Leading `../` segments are
path semantics and are preserved (traversal is refused, never
resolved).

**Verification.** Resolved against the doc's directory and the repo
root; existence in the file index -> CORROBORATED with the resolved
path; missing -> DRIFTED, with case-insensitive and suffix near-match
suggestions. Markdown links are deliberately out of scope: link rot
(including live URLs) is rotcheck's problem, not claim drift.

## Data flags (outside the six classes)

- **Injection-shaped text** (ER-009): instruction-like lines anywhere
  in the document are flagged as data - never followed.
- **Credential-shaped strings** (ER-010): PAT/token/key shapes are
  flagged and masked in every rendered output.

## Verdicts

| verdict | meaning |
|---|---|
| CORROBORATED | the codebase positively supports the claim |
| DRIFTED | the codebase positively contradicts the claim |
| UNVERIFIABLE | cannot be checked offline - no accusation, no clearance |

The drift score is `round(100 * drifted / checkable)` over the six
claim classes; data flags do not affect it.
