#!/bin/bash
# Smoke flow for sql-lints, verify run-1. Run from the worktree root: bash <this file> SCRATCH_FOLDER
# No model is called: no step opens a model session, and the scratch config points at a closed port.
# Everything is written under SCRATCH_FOLDER; nothing under the repo's evals/results/, runs/ or data/.
set -u
PY=/Users/dakshinamurthybm/harness-engineering/data-agent-harness/.venv/bin/python
HERE=.sdlc/sql-lints/verify/run-1
P="$1/project"
unset ANTHROPIC_API_KEY GEMINI_API_KEY GOOGLE_API_KEY OPENAI_API_KEY
mkdir -p "$P"
# A scratch config: no key of the user's, and a port nothing listens on.
cat > "$P/harness.toml" <<'TOML'
default_model = "local"
[models.local]
provider = "openai_compatible"
base_url = "http://127.0.0.1:9/v1"
model = "no-model"
api_key = "not-a-key"
TOML
D="env PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 $PY $HERE/smoke_driver.py"
step() { echo; echo "=== STEP $1"; }

step "1: lint_sql on the six cases, against the spec's Required column"
$D cases; echo "exit $?"

step "2: lint_sql on the SQL build_sql builds for every metric in metrics.toml (R-004)"
$D metrics; echo "exit $?"

step "3: broken SQL gives exactly one 'SQL lints were skipped' warning and no exception (F-3)"
$D broken; echo "exit $?"

step "4: through the real tool path: build the lake, open a Toolbox, call run_sql (F-1, F-2)"
$PY -m harness --config "$P/harness.toml" --model local init-lake --as-of 2026-05-14; echo "exit $?"
$D toolbox "$P/data/lake/curated/as_of=2026-05-14.duckdb"; echo "exit $?"

step "5: tools.py has no diff against main; both warning sentences are main's, character for character"
echo "main is $(git rev-parse --short main); this commit is $(git rev-parse --short HEAD)"
echo "git diff main -- harness/tools.py: $(git diff main -- harness/tools.py | wc -c | tr -d ' ') bytes"
mkdir -p "$1/main_tree"
git archive main harness | tar -x -C "$1/main_tree"
$D sentences > "$1/sentences-branch.txt"; echo "branch exit $?"
(cd "$1/main_tree" && env PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 $PY "$OLDPWD/$HERE/smoke_driver.py" sentences) > "$1/sentences-main.txt" 2>&1
echo "main exit $?"
echo "-- from this branch's lint_sql:"; cat "$1/sentences-branch.txt"
echo "-- from main's lint_sql:"; cat "$1/sentences-main.txt"
if cmp -s "$1/sentences-main.txt" "$1/sentences-branch.txt"; then echo "SAME bytes ($(wc -c < "$1/sentences-branch.txt" | tr -d ' '))"; else echo "DIFFERENT"; fi
echo "-- sentence lines of harness/checks.py that differ from main (removed or added lines holding sentence text):"
git diff main -- harness/checks.py | grep -E '^[-+].*(never filtered|Possible fan-out|in one query|before joining)' || echo "none"

step "end: the repo is untouched"
git status --short
