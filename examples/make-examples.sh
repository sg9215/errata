#!/usr/bin/env bash
# Regenerate the committed demo reports with the real engine.
# The demo fixture is deliberately drifted, so the engine exits 1 by
# contract - that is the expected, validated outcome here.
# CI replays these reports and diffs byte-for-byte.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p reports
set +e
python3 ../errata.py scan demo-repo/README.md \
  --root demo-repo \
  --tests-dir demo-repo/tests \
  --report reports/demo-repo.report.md \
  --json reports/demo-repo.report.json > /dev/null
rc=$?
set -e
# 0 = CLEAN, 1 = DRIFTED (expected for this fixture), else = failure
if [ "$rc" -ne 0 ] && [ "$rc" -ne 1 ]; then
  echo "engine failed with exit code $rc" >&2
  exit "$rc"
fi
echo "regenerated: reports/demo-repo.report.md (.json), engine exit $rc"
