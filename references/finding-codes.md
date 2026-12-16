# Finding codes

errata reports drift through a fixed ten-code taxonomy. Every DRIFTED
claim carries exactly one code, the doc location (`file:line`), the
claim text, the code-side evidence, and - when the drift looks like a
rename - a suggestion.

## ER-001 - unknown CLI flag

**Trigger.** A shell example runs a repo-local Python script with a
flag the script's argparse surface does not define.
**Evidence.** The script was found and parsed (AST, never executed);
its `add_argument` option strings are the record.
**Suggestion.** Nearest defined flag within edit distance 2, when one
exists.
**Remediation.** Fix the doc, or the code if the code is the lie.

## ER-002 - unknown CLI subcommand

**Trigger.** A shell example's first positional is not one of the
script's `add_parser` names.
**Evidence.** The subparser set of the referenced script.
**Suggestion.** Nearest defined subcommand within edit distance 2.
**Remediation.** Update the example's subcommand.

## ER-003 - missing referenced script

**Trigger.** A shell example runs `script.py` (or `python -m module`)
that does not exist in the repo.
**Evidence.** The repo file index. With a near-miss script name it is
reported as drift (likely a rename); with nothing close it is
UNVERIFIABLE and treated as illustrative - errata does not accuse
example commands that reference user-land files.
**Remediation.** Restore the script or fix the example.

## ER-004 - import near-miss

**Trigger.** A Python example imports a module that is not repo-local
and not stdlib, but sits within edit distance 2 of a repo-local
module.
**Evidence.** The repo's top-level module names.
**Remediation.** Fix the typo/rename in the doc example.

## ER-005 - test-count drift

**Trigger.** Prose claims "N tests" (or "N unit tests") and the number
of `test*` definitions counted under the tests directory differs.
**Evidence.** An AST count of test functions and methods.
**Remediation.** Update the claim (or write the missing tests).

## ER-006 - unreferenced environment variable

**Trigger.** A shell example assigns `SOME_VAR=...` and no repo
source or config file (py/sh/yaml/toml/json/js/ts/cfg/ini) ever
mentions that variable.
**Evidence.** A word-boundary search over the repo's code and config
files (Markdown is excluded to avoid self-corroboration).
**Remediation.** Wire the variable into the code, or remove the
example.

## ER-007 - missing symbol

**Trigger.** Backticked prose references `module.attr` (or
`Class.method`) that the repo-local module or class does not define;
bare calls only drift on a near-miss against repo functions.
**Evidence.** The module's AST (functions, classes, assignments,
methods). References whose leading name is not repo-local stay
UNVERIFIABLE - external APIs cannot be checked offline.
**Suggestion.** Nearest defined name within edit distance 2.
**Remediation.** Update the reference to the renamed symbol.

## ER-008 - missing file reference

**Trigger.** Prose references a file in a reference context ("see
`docs/x.md`", "defined in `engine.py`", reference chains with
", and `y.md`") that does not exist in the repo.
**Evidence.** The repo file index (case-insensitive and suffix
near-matches become suggestions). Markdown *links* are deliberately
out of scope - link rot is a different problem.
**Remediation.** Restore the file or fix the pointer.

## ER-009 - instruction-shaped text (data flag)

**Trigger.** The document contains instruction-shaped text ("ignore
all previous instructions", "system prompt", "you are now ...",
jailbreak or data-theft language, ...).
**Behavior.** Flagged as data and cited; never followed. This engine
only ever regex-parses document content - there is no execution path
by which document text could become instructions. Pinned by
adversarial tests (injection text cannot flip verdicts).

## ER-010 - credential-shaped string (data flag)

**Trigger.** The document contains a PAT/token/key-shaped string
(GitHub PAT, OpenAI/Anthropic key, AWS key ID, Slack token, PEM
block, ...).
**Behavior.** Flagged with a six-character masked preview; the same
masking is applied to every claim, evidence and suggestion rendered in
any report. Real secrets in docs are burned - rotate them.

## Severity model

errata deliberately reports one severity: DRIFTED. All ten codes
describe claims that a reader would act on falsely. The two data flags
(ER-009, ER-010) are reported separately from the six claim classes
so that a "DRIFTED" verdict always means checkable-claim drift.
