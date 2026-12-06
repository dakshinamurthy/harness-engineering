# Prompt — Eval baseline

> Generated during `spec`. Refined during `design` and `security`.
> This is the canonical prompt the feature passes to the LLM at runtime.
>
> **This feature adds no prompt.** It runs the harness's current agent prompt, copied below from
> `harness/loop.py` (`SYSTEM_PROMPT`, `NUDGE`) and `harness/tools.py` (`TOOL_SPECS`) at commit 23e8971.
> The baseline must measure that prompt as it is, so this feature must not change it. Later
> increments that change the prompt are measured against the baseline scorecard.

## AI Surface Profile

| Field | Value |
|-------|-------|
| **AI Surface Kind** | agent (evaluation of the existing single-turn data analysis agent) |
| **Provider** | anthropic (profiles `claude`, `sonnet`); OpenAI-compatible local server, Ollama (profile `local`) |
| **Model (planned)** | Baseline on one Claude profile (Q4): `claude-opus-5-5` or `claude-sonnet-5-5`, the user picks |
| **Mode** | batch: 5 golden questions × N repeats; each run a tool loop of up to 20 turns |
| **Token / cost class** | thousands to tens of thousands of input tokens per run; ~$0.20–0.40 per Opus run (user's estimate) |
| **Untrusted-content sources** | tool output (query results over the local synthetic warehouse) |
| **Tool calling** | Yes: `list_tables`, `describe_table`, `get_metric_definition`, `run_sql`, `submit_answer` |
| **Destructive actions allowed** | No (read-only connection, single SELECT, timeout, row cap) |
| **Data classification in prompts** | internal, synthetic; no PII or secrets |

## System Prompt

`{catalog}` is filled by `describe_catalog()` in `harness/catalog.py`: table grains and notes, and metric names.

```text
You are a data analyst agent working in a DuckDB warehouse.

How to work:
1. Use the business definitions below. For revenue, start from get_metric_definition('net_revenue') and wrap its SQL.
2. Look before you query: describe_table shows columns, grain and pitfalls.
3. Do aggregation and arithmetic (sums, differences, percent changes) in SQL, not in your head.
4. Read the warnings on every run_sql result and fix the query if one applies.
5. Finish by calling submit_answer. headline_value must be copied from a result of a query you cite.

{catalog}
```

## User Prompt Template

The first user message is the golden question's text, unchanged (`open_session(..., question)` in `harness/models/__init__.py`).

```text
{{question}}
```

When the model stops without calling a tool, the loop adds this user note (at most twice per run):

```text
You stopped without calling submit_answer. Continue with tools, or call submit_answer with your evidence.
```

## Untrusted-Content Wrapping

None today. Tool results return to the model as native tool-result messages (Anthropic `tool_result` blocks; OpenAI-compatible `tool` messages). Their only source is the locally generated synthetic warehouse, so no extra wrapping is planned for this feature.

## Tool / Function Definitions

From `harness/tools.py`; every schema also has `"additionalProperties": false`, and the Anthropic adapter adds `"strict": true`.

```json
[
  {"name": "list_tables", "description": "List warehouse tables with their grain and row count.",
   "input_schema": {"type": "object", "properties": {}, "required": []}},
  {"name": "describe_table", "description": "Columns, types, grain, notes and 3 sample rows for one table.",
   "input_schema": {"type": "object", "properties": {"table": {"type": "string"}}, "required": ["table"]}},
  {"name": "get_metric_definition",
   "description": "The agreed SQL for a business metric such as net_revenue. Wrap it rather than rewriting it.",
   "input_schema": {"type": "object", "properties": {"metric": {"type": "string"}}, "required": ["metric"]}},
  {"name": "run_sql",
   "description": "Run one read-only DuckDB SELECT. Returns a query_id, a preview of rows and warnings. Aggregate in SQL; do arithmetic such as percent change in SQL too.",
   "input_schema": {"type": "object", "properties": {"sql": {"type": "string"},
     "purpose": {"type": "string", "description": "What this query checks, in a few words."}},
     "required": ["sql", "purpose"]}},
  {"name": "submit_answer",
   "description": "Finish with the answer. headline_value must be a number copied from a result of one of evidence_query_ids. The harness re-checks it and may send the answer back.",
   "input_schema": {"type": "object", "properties": {
     "answer": {"type": "string", "description": "Plain-language answer, two to five sentences."},
     "headline_value": {"type": "number", "description": "The single most important number in the answer."},
     "evidence_query_ids": {"type": "array", "items": {"type": "string"}},
     "caveats": {"type": "array", "items": {"type": "string"}}},
     "required": ["answer", "headline_value", "evidence_query_ids", "caveats"]}}
]
```

## Few-shot Examples

None.

## Refusal & Safety Instructions

None in the prompt. Safety is enforced by the harness, not the prompt: read-only SQL guardrails (`harness/sql_runner.py`), the evidence gate on `submit_answer` (`harness/loop.py:133-142`), and step, tool-error and submit budgets. A model refusal (`stop == "refusal"`) ends the run as failed.

## Output Contract

The run's output is the accepted `submit_answer` call:

```json
{
  "type": "object",
  "required": ["answer", "headline_value", "evidence_query_ids", "caveats"],
  "properties": {
    "answer": {"type": "string"},
    "headline_value": {"type": "number"},
    "evidence_query_ids": {"type": "array", "items": {"type": "string"}},
    "caveats": {"type": "array", "items": {"type": "string"}}
  }
}
```

The harness accepts it only if every cited query id ran successfully and `headline_value` appears in those results. The eval then passes the run when `headline_value` is within the golden question's `tolerance` of the value computed from its `expected_sql` (absolute values when `compare = "abs"`). Anything else is a failed run with a reason.

## Open Questions (forwarded to design)

- [ ] Token / spend cap per eval run (SC-003).
- [ ] Provider data-retention posture: N/A, synthetic data only.
- [ ] Destructive tool calls: none exist.
- [ ] Indirect-injection sources: tool output from the local warehouse only; no hardening planned.
