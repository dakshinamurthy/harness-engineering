# 0005: the query_metric tool text leaves out rules the model needs, and comparisons add noisy warnings

- **Status:** fixed on branch `fix/sample-run-issues` (2026-12-17): the `query_metric` description says `compare` requires `every` and that `from` and `to` are inclusive; prompt step 8 says amounts are in the data's single currency and are reported without a symbol; a period with no previous period no longer warns about its null comparison columns.
- **Found:** 2026-12-16, sample-question run with a Claude subagent as the model (traces `runs/20261216-162931-*-q1.jsonl` to `-q5.jsonl`).
- **Severity:** Low. Each gap cost wasted calls or a guess; no answer was wrong.
- **Decision:** the user asked for tickets on 2026-12-16 ("Yes, write them up as tickets"). These smaller findings are grouped here by the orchestrator; nothing is built.

## Findings

| # | Gap | What happened | Where |
|---|---|---|---|
| 1 | The tool text does not say `compare` needs `every` | Four `query_metric` calls with `compare: "previous"` and no `every` were refused in one turn (question 4). The refusal was clear and the agent recovered | Schema: `harness/tools.py:49-50`; refusal: `harness/metric_query.py:217` |
| 2 | The tool text does not say whether `to` is inclusive | Two subagents had to assume it; both assumed correctly (it is inclusive) | `harness/tools.py:45` |
| 3 | Currency metrics carry no currency | Answers report figures with no unit; one subagent flagged it | `metrics.toml` (`unit = "currency"`) |
| 4 | The first period of a comparison warns three times | `previous_value`, `change` and `percent_change` are null for the first period by design, and each gets a "null value(s)" warning. Question 2 collected 9 warnings, none useful | `harness/checks.py` (`check_result`), applied to `query_metric` at `harness/tools.py:178` |

## Proposed fixes

1. Say in the `query_metric` description that `compare` requires `every`, or express it in the schema.
2. Say that `from` and `to` are both inclusive.
3. Either name the currency in the metric descriptions, or have the prompt tell the agent to report figures without a currency symbol. A product decision.
4. Do not warn about nulls in comparison columns for a period that has no previous period; or replace the three warnings with one line that says why.

Items 1 to 3 change text the model reads. The prompt and tool descriptions are pinned by tests, and scorecards from before and after such a change are not directly comparable, so they are best done together in one change.

## Tests to add with the fixes

- A `compare` request without `every` is still refused, and the tool text names the rule.
- A comparison over the first period of the data returns no null warning for the comparison columns, while a null in `value` still warns.
