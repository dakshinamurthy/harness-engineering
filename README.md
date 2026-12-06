# Data analysis agent harness

A small, readable harness for a data analysis agent over a DuckDB warehouse.
The model is swappable: Claude through the Anthropic SDK, or any local model
behind an OpenAI-compatible server (Ollama, LM Studio, llama.cpp, vLLM).

## Run it

```bash
uv venv .venv && uv pip install --python .venv/bin/python duckdb anthropic openai pytest
.venv/bin/python -m harness init-data
.venv/bin/python -m harness ask "Why did EMEA net revenue drop in March 2026?"
```

Claude needs credentials: `ant auth login` (or set `ANTHROPIC_API_KEY`).

Local model (Ollama):

```bash
ollama serve
ollama pull qwen2.5:14b
.venv/bin/python -m harness --model local ask "What was total net revenue in EMEA in March 2026?"
.venv/bin/python -m harness --model local --model-id llama3.2:3b eval
```

Evals and scorecards:

```bash
.venv/bin/python -m harness --model local eval --repeat 3
```

Each eval writes one scorecard to `evals/results/<date>-<time>-<profile>-<model>.json`:
the setup (profile, limits, repeat, commit, and `dirty`: whether any tracked file had uncommitted edits; untracked files don't count),
one row per run, and a summary (pass rates, averages, failure reasons). Scorecards hold
no API key, so the ones worth keeping are safe to commit. A file with
`"status": "incomplete"` is from an eval that was stopped before it finished.

Tests use a scripted fake model, so they need no API or server: `.venv/bin/python -m pytest`.

## Where each harness layer lives

| Layer | File | What it does |
|---|---|---|
| Context | `harness/catalog.py` | Table grains, pitfalls and the agreed `net_revenue` SQL |
| Tools | `harness/tools.py` | `list_tables`, `describe_table`, `get_metric_definition`, `run_sql`, `submit_answer` |
| Guardrails | `harness/sql_runner.py` | Read-only connection, single SELECT, timeout, row cap |
| Verification | `harness/checks.py` | SQL lints from the catalog, result checks, evidence check on answers |
| Loop and budgets | `harness/loop.py` | Step, error and submit budgets; nudges; the answer gate |
| Models | `harness/models/` | One adapter per provider, keeping native message history |
| Trace | `harness/trace.py` | One JSON line per event in `runs/` |
| Evals | `harness/evals.py`, `harness/scorecard.py`, `evals/golden.toml` | Golden questions graded on the headline number; one scorecard per eval in `evals/results/` |

## Traps planted in the sample data

- `orders.status` has `test` and `cancelled` rows. Only `completed` counts.
- `refunds` (per order) joined with `order_lines` (per line) double-counts refunds.
- March EMEA revenue drops about 36%, almost all from Germany's wholesale channel.

## Settings worth changing while you explore

- `harness.toml` `[limits]`: tighten budgets and watch runs fail early.
- `recover_text_tool_calls` on a local profile: `false` measures the raw model.
- `effort` on a Claude profile: compare `low` and `high` on the same eval.
- Delete the `get_metric_definition` tool from `TOOL_SPECS` and rerun the evals to see what the semantic layer is worth.
