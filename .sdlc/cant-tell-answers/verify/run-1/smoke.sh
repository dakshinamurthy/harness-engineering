#!/bin/bash
# Smoke flow for cant-tell-answers, verify run-1. Run from the worktree root: bash <this file> SCRATCH_FOLDER
# No model is called: the local profile points at a closed port, and the scripted steps use the tests' fake model.
# Everything is written under SCRATCH_FOLDER; nothing under the repo's evals/results/, runs/ or data/.
set -u
PY=/Users/dakshinamurthybm/harness-engineering/data-agent-harness/.venv/bin/python
MAIN=/Users/dakshinamurthybm/harness-engineering/data-agent-harness
HERE=.sdlc/cant-tell-answers/verify/run-1
P="$1/project"
unset ANTHROPIC_API_KEY GEMINI_API_KEY GOOGLE_API_KEY OPENAI_API_KEY
mkdir -p "$P/evals"
cp metrics.toml "$P/metrics.toml"
cp evals/golden.toml "$P/evals/golden.toml"
# A scratch config: no key of the user's, and a port nothing listens on, so no model can answer.
cat > "$P/harness.toml" <<'EOF'
default_model = "local"
[limits]
max_model_retries = 0
[models.local]
provider = "openai_compatible"
base_url = "http://127.0.0.1:9/v1"
model = "no-model"
api_key = "not-a-key"
EOF
D="env PYTHONPATH=. $PY $HERE/smoke_driver.py"
H="$PY -m harness --config $P/harness.toml --model local"
results() { ls "$P/evals/results" 2>/dev/null | wc -l | tr -d ' '; }
step() { echo; echo "=== STEP $1"; }

step "0 (setup): build the lake for both golden dates; no model call"
$H init-lake --as-of 2026-04-30; echo "exit $?"
$H init-lake --as-of 2026-05-14; echo "exit $?"

step "1: the golden questions load, two marked unanswerable, and the six expected values are unchanged from main"
$D questions "$P"; echo "exit $?"
$D expected "$P" evals/golden.toml > "$1/expected-branch.txt"; echo "branch exit $?"
(cd "$MAIN" && git rev-parse --short HEAD && env PYTHONPATH=. $PY "$OLDPWD/$HERE/smoke_driver.py" expected "$P" evals/golden.toml) > "$1/expected-main.txt" 2>&1
echo "main exit $?"
cat "$1/expected-branch.txt"
echo "-- main checkout (first line is its commit):"; cat "$1/expected-main.txt"
tail -n +2 "$1/expected-main.txt" > "$1/expected-main-values.txt"
if diff "$1/expected-main-values.txt" "$1/expected-branch.txt" > /dev/null; then echo "SAME six values"; else echo "DIFFERENT"; fi

step "2: ask a question the data cannot answer (scripted model declines)"
$D scripted decline "$P" --config "$P/harness.toml" --model local ask "What was profit in EMEA in March 2026?" --as-of 2026-05-14
echo "exit $?"

step "3: harness eval with --model local and no model server: a complete scorecard, the run failed"
$H eval --only emea-profit-march; echo "exit $?"
echo "scorecards so far: $(results)"

step "4: scripted eval over the eight golden questions, twice (scorecards A and B)"
$D scripted all-right "$P" --config "$P/harness.toml" --model local eval --questions evals/golden.toml
echo "exit $?"
sleep 1
$D scripted all-right "$P" --config "$P/harness.toml" --model local eval --questions evals/golden.toml | tail -3
echo "exit $?"

step "5: scripted eval holding all five outcomes (two questions x 3)"
$PY -c 'import sys; blocks = open("evals/golden.toml").read().split("[[question]]")[1:]; open(sys.argv[1], "w").write("".join("[[question]]" + b for b in blocks if "id = \"emea-march\"" in b or "id = \"emea-profit-march\"" in b))' "$1/two.toml"
sleep 1
$D scripted mixed "$P" --config "$P/harness.toml" --model local eval --questions "$1/two.toml" --repeat 3
echo "exit $?"

step "6: what the scorecards hold"
$PY - "$P/evals/results" <<'EOF'
import json, sys
from pathlib import Path
for path in sorted(Path(sys.argv[1]).iterdir()):
    card = json.loads(path.read_text())
    text = path.read_text()
    print(path.name)
    print("  status:", card.get("status"), " schema_version:", card.get("schema_version"), " graded_on:", card["setup"]["graded_on"], " runs:", len(card["runs"]))
    print("  overall outcomes:", card["summary"]["overall"]["outcomes"])
    print("  per question:", {k: v["outcomes"] for k, v in card["summary"]["per_question"].items()})
    print("  reason categories:", sorted({row["reason_category"] for row in card["runs"]}))
    print("  holds 'explanation':", "explanation" in text, " holds the model's sentence:",
          "The data does not hold this." in text or "There is no cost data" in text)
EOF
echo "exit $?"

step "7: compare two new scorecards, then a pre-feature one against a new one"
CARDS=("$P"/evals/results/*)
A="${CARDS[1]}"; B="${CARDS[2]}"
$PY -m harness compare "$A" "$B"; echo "exit $?"
$D old-copy "$A" "$1/pre-feature.json"
$PY -m harness compare "$1/pre-feature.json" "$A"; echo "exit $?"

step "8: a golden file whose question has both a mark and an expected value"
awk '{print} /^id = "emea-march"$/ {print "unanswerable = true"}' evals/golden.toml > "$1/both.toml"
before=$(results)
$H eval --questions "$1/both.toml" > "$1/both.out" 2> "$1/both.err"; echo "exit $?"
echo "stdout lines: $(wc -l < "$1/both.out" | tr -d ' ')  stderr lines: $(wc -l < "$1/both.err" | tr -d ' ')"
cat "$1/both.err"
echo "scorecards before: $before  after: $(results)"

step "end: the repo is untouched"
git status --short
