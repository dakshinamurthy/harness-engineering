# Prompt — Explanation check

> Generated during `spec`. Refined during `design` and `security`.
> The feature changes one line of the system prompt, three tool-description strings and adds one rejection message. Everything else the model sees is unchanged.

## AI Surface Profile

| Field | Value |
|---|---|
| AI surface kind | agent (tool-calling loop); this feature changes the gate on its final tool call |
| Provider | whichever profile is selected in `harness.toml` (Anthropic, OpenAI-compatible local server, Gemini); the change is provider-neutral |
| Model (planned) | unchanged: the profile's model |
| Mode | single-shot question, multi-step tool loop |
| Token / cost class | about 90 more input tokens per model turn (system prompt and tool description are resent every turn); one more turn for each rejected answer, at most `max_submit_attempts` |
| Untrusted-content sources | the model's own `answer` and `caveats` text is now parsed by the harness; query results as before |
| Tool calling | yes; same five tools (`list_tables`, `describe_table`, `get_metric_definition`, `run_sql`, `submit_answer`) |
| Destructive actions | none (read-only warehouse) |
| Data classification in prompts | synthetic warehouse data; no personal data, no secrets |

## System Prompt

Current text: `harness/loop.py:18-27`. Lines 1 to 4 and the catalog are unchanged. Line 5 is replaced by lines 5 and 6:

```text
You are a data analyst agent working in a DuckDB warehouse.

How to work:
1. Use the business definitions below. For revenue, start from get_metric_definition('net_revenue') and wrap its SQL.
2. Look before you query: describe_table shows columns, grain and pitfalls.
3. Do aggregation and arithmetic (sums, differences, percent changes) in SQL, not in your head.
4. Read the warnings on every run_sql result and fix the query if one applies.
5. Finish by calling submit_answer. headline_value must be copied from a result of a query you cite.
6. Every other figure you write in answer or caveats must also come from a result of a query you cite. You may round it to within 5% (399,970.56 as about 400,000 or 400k; -35.75 as a drop of 36%). If you need a figure no query returned (a difference, a share, a percent change), compute it with run_sql and cite that query. Dates, years, query ids and whole numbers up to 100 are not checked.

{catalog}
```

Effect, stated because it applies to every question and every provider: the model is told the rule before its first answer, so a rule-following model pays for it with an extra `run_sql` step when it wants a derived figure, not with a rejected answer. Answers may become shorter or quote fewer figures. A scorecard from before this change and one from after differ in the prompt as well as in the gate; the two effects cannot be told apart from scorecards.

## User Prompt Template

Unchanged: the user's question, as today.

```text
{{question}}
```

## Untrusted-Content Wrapping

Not applicable to the prompt. The harness now reads the model's `answer` and `caveats` as data: it extracts figures from them and never follows text in them. Figures echoed in the rejection message are the matched number text only (digits, separators, a unit), never free text from the answer (SC-001).

## Tool / Function Definitions

Current text: `harness/tools.py:40-48`. Schema, required fields and types are unchanged; three description strings change (marked).

```json
[{
  "name": "submit_answer",
  "description": "Finish with the answer. headline_value must be a number copied from a result of one of evidence_query_ids. Every other figure in answer and caveats must come from those results too; rounding is fine. The harness re-checks both and may send the answer back.",
  "input_schema": {
    "type": "object",
    "properties": {
      "answer": {"type": "string", "description": "Plain-language answer, two to five sentences. Quote only figures the cited queries returned."},
      "headline_value": {"type": "number", "description": "The single most important number in the answer."},
      "evidence_query_ids": {"type": "array", "items": {"type": "string"}, "description": "Every query whose results the answer or caveats quote."},
      "caveats": {"type": "array", "items": {"type": "string"}}
    },
    "required": ["answer", "headline_value", "evidence_query_ids", "caveats"],
    "additionalProperties": false
  }
}]
```

Changed: the tool `description`, the `answer` description, and a new description on `evidence_query_ids`. `run_sql` (`tools.py:34-39`) is unchanged; it already says to do arithmetic in SQL.

## Rejection message (tool result, `is_error` true)

Sent as the result of the rejected `submit_answer` call, after the existing prefix `Answer rejected: ` (`loop.py:138`).

Figures only:

```text
Answer rejected: these figures in answer or caveats are not in the results of ['q1', 'q2']: 87%, 222,576.86. Copy figures from the cited results (rounding to within 5% is fine) and cite every query you quote. Compute any new figure with run_sql and cite that query, or leave the figure out.
```

Headline and figures in one message (the headline sentence is today's text, `loop.py:147-148`):

```text
Answer rejected: headline_value 412000.0 does not appear in the results of ['q1']. Compute it in SQL and cite that query. Also, these figures in answer or caveats are not in the results of ['q1']: 412,000.00, 12.4%. Copy figures from the cited results (rounding to within 5% is fine) and cite every query you quote. Compute any new figure with run_sql and cite that query, or leave the figure out.
```

At most 5 figures are listed, each as written and cut to 24 characters; when more failed, the list ends with `and N more`.

## Few-shot Examples

None. The two rounding examples inside line 6 are the only examples; more would lengthen every turn.

## Refusal & Safety Instructions

Unchanged. A model refusal still ends the run (`loop.py:66-67`).

## Output Contract

The model's final output is the `submit_answer` call above. The harness decides:

| Decision | When | What the model receives |
|---|---|---|
| accept | arguments valid, `headline_value` a number found in a cited result, and every checked figure in `answer` and `caveats` matches a cited result (feature-spec R-001 to R-003) | `Answer accepted.` |
| reject | any of those fails | `Answer rejected: <reason>` as above; counts toward `max_submit_attempts` |

`golden-data.json` gives 24 inputs with the decision each must reach and the figures the rejection must name.

## Open Questions (forwarded to design + security review)

- [ ] Exact wording of line 6 and of the rejection message may be tightened in design, as long as the golden cases and R-006, R-007 hold.
- [ ] Whether the exemption sentence in line 6 ("Dates, years, query ids and whole numbers up to 100 are not checked") helps or invites padding; the real-model run in verify shows it.
- [ ] No spend cap changes: a rejection is bounded by the existing submit and step budgets.
