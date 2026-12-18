# Prompt: monitor

> Drafted in `spec`; refined in `design` and `security`. The prompt(s) the feature sends at runtime.

The monitor adds no prompt of its own to the agent. It builds one question per row and sends it down the existing `ask` path (spec R-005, N-1). What is new is the question.

## AI Surface Profile

| Field | Value |
|---|---|
| **AI Surface Kind** | agent (the existing data analyst agent), and consumer-of-AI-output (the dashboard page) |
| **Provider** | The chosen profile in `harness.toml`: Anthropic, or an OpenAI-compatible server |
| **Model (planned)** | TBD — design phase |
| **Mode** | single-shot per row |
| **Token / cost class** | One `ask` run per row; five rows per monitor run. Size: TBD — measure in design |
| **Untrusted-content sources** | Tool results from the lake; the slice value in the question |
| **Tool calling** | The existing six tools |
| **Destructive actions** | None |
| **Data classification in prompts** | internal: generated sample data |

## System Prompt

```text
Unchanged: the system prompt built by harness/loop.py (system_prompt), with the metrics list and the as-of date.
The monitor must not edit it (spec N-1).
```

## User Prompt Template

```text
Why did {{metric_title}}{{where_phrase}} {{direction}} from {{previous_value}} in {{previous_period}} to {{value}} in {{period}}?
Name what gave most of the change, with its size: the value of another slice, or for a rate the amount it is made of.
If no single thing gives more than half of the change, say so.
```

| Placeholder | Filled from | Example |
|---|---|---|
| `{{metric_title}}` | The metric's name as the tile shows it | net revenue |
| `{{where_phrase}}` | Empty for a whole metric; otherwise the slice and its value, quoted as data | ` for country "DE"` |
| `{{direction}}` | "rise" or "fall" | fall |
| `{{previous_value}}`, `{{value}}` | The row's two values, formatted by the metric's unit | 345,398.92, 76,369.29 |
| `{{previous_period}}`, `{{period}}` | The two months | February 2026, March 2026 |

## Untrusted-Content Wrapping

The slice value comes from the data. It is put in double quotes after the slice's name and nowhere else; a value that is not plain text of a reasonable length is not sent (design sets the rule). The agent already treats tool results as data, and its answer must still pass the figure checks. Open: whether quoting is enough against a value that holds instructions (GD-307).

## Tool / Function Definitions

Unchanged: `TOOL_SPECS` in `harness/tools.py`.

## Few-shot Examples

None.

## Refusal & Safety Instructions

Unchanged from the agent's system prompt: it declines with `cannot_answer` when the data cannot answer, never reports 0 or an estimate for missing data, and quotes only figures its cited queries returned. The monitor adds nothing.

## Output Contract

The existing one: `submit_answer` (answer, headline_value, evidence_query_ids, caveats) or `cannot_answer` (reason_category, explanation). The monitor reads:

| Outcome | What the row's "why" becomes |
|---|---|
| Accepted `submit_answer` | The answer text, with the as-of date the harness adds |
| Accepted `cannot_answer` | "The agent could not tell", with its explanation |
| The run failed | "Explanation failed", with the reason |

Open (spec O-6): which number is the headline for a "why" question. Proposed: the size of the driver's change.

## Open Questions

- [ ] Token and spend per monitor run; whether to print the planned number of runs first
- [ ] Whether a hosted provider's terms matter for generated sample data (expected: no)
- [ ] Which actions need a person's approval (expected: none; nothing is changed or sent)
- [ ] Hardening against instructions hidden in a slice value or a data row
