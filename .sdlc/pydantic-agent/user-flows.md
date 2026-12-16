# pydantic-agent: user flows

> Status: drafted 2026-12-16, waiting for the user's approval. From the approved spec (R-001 to R-015, N-1 to N-6), design (D-1 to D-18, Q-1) and security review (F-1 to F-10). Backend only: there are no screens, so no design check applies ("Backend only; no screens to check").

## TL;DR

- Main flow: the user runs `python -m pydantic_agent ask "..."`. PydanticAI steps the model. The harness's tools and answer gate decide. The command prints what `python -m harness ask` prints and exits with the same code.
- 13 flows: 3 primary (ask answered, ask can't tell, eval then compare), 5 error (finish sent back, limits, model busy, model unreachable, bad setup), 5 edge or abuse (calls after an accepted finish, arguments that are not an object, a key or control characters in an error, a Claude sign-in without a key variable, a profile with settings the second version ignores).
- Every flow ends in one of three run states: `answered`, `cannot_answer` or `failed` with a reason from the design's failure-reason table (D-16).
- No flow waits on a decision. Q-1 (what is sent to a real provider) is settled offline in the last task and does not change a flow.

Two actors: the **user** at the command line, and the **model** behind the framework. The model's tool calls, text and the provider's error bodies are untrusted.

## Flows

| ID | Name | Type | Requirements |
|---|---|---|---|
| UF-001 | Ask an answerable question | Primary | R-001 to R-005, R-010 |
| UF-002 | Ask a question the data cannot answer | Primary | R-006 |
| UF-003 | Run the golden evals, then compare the two versions | Primary | R-011, R-013 |
| UF-004 | A finish is sent back; the model recovers or runs out of attempts | Error | R-005, R-006, R-007, N-3 |
| UF-005 | The run reaches a limit: failed tool calls, steps, or replies with no tool call | Error | R-007 (D-8, D-10) |
| UF-006 | The model server is busy (429 or 5xx) | Error | R-009 (D-12) |
| UF-007 | The model server cannot be reached, or refuses for good | Error | R-009, R-012 (D-16) |
| UF-008 | Bad setup stops before any model is built | Error | R-008 |
| UF-009 | More calls in the turn of an accepted finish | Abuse | F-2 (D-7, D-15) |
| UF-010 | Arguments that are not a JSON object, or have the wrong types | Abuse | F-3 (D-5) |
| UF-011 | A provider error holds the key or control characters | Abuse | N-4, F-1, F-6 |
| UF-012 | A Claude profile signed in with `ant auth login`, no key variable | Edge | R-008, F-4 (D-14) |
| UF-013 | A profile sets something the second version ignores | Edge | D-15 |

Build-time items with no runtime user are covered by the test plan: R-014 (offline proof), R-015 (README), D-13 (banner and version check off), D-17 (the install), Q-1 (the captured request).

---

## UF-001: Ask an answerable question

**Starts when:** `python -m pydantic_agent ask "What was total net revenue in EMEA in March 2026?" --as-of 2026-05-14`
**Before it starts:** the curated file for that date exists; `metrics.toml` is valid; the profile's key settings are right.

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Runs `ask` | `harness.__main__.main` runs with the second version. It resolves the curated file and loads the metrics | Trace `run_start` |
| 2 | System | Builds the agent | Six tools equal to `TOOL_SPECS`; the prompt is `harness.loop.system_prompt(metrics, as_of)` | Nothing stored |
| 3 | Model | Calls a data tool | The call runs through `Toolbox.call`: same guardrail, lints, result checks | Query stored as `q1`; trace `model_turn`, `tool_result` |
| 4 | Model | Calls `submit_answer` | The output validator calls the answer gate. The gate finds no problem | Answer held as pending; trace `answer_accepted` |
| 5 | System | The framework ends the run with that output | `run.py` sets status `answered` from the framework's final result; `ask` adds the as-of date and, when no cited query is a metric, the free-SQL caveat | Trace `run_end` |
| 6 | System | Prints | The answer, `Headline:`, `Evidence:`, caveats, the steps line and `Trace: <path>` | Exit 0 |

```mermaid
flowchart TD
    S([ask]) --> B{setup ok?}
    B -->|no| UF8([UF-008])
    B -->|yes| M[model turn]
    M --> K{what did the model send?}
    K -->|data tool| T[Toolbox.call] --> M
    K -->|submit_answer| G{gate}
    K -->|cannot_answer| UF2([UF-002])
    K -->|no tool call| UF5([UF-005])
    K -->|model error| UF6([UF-006 / UF-007])
    G -->|no problem| A([answered, exit 0])
    G -->|problem| UF4([UF-004])
```

*Caption: one model turn and the five ways it can go.*

**Choices:** which tool the model calls (the model); whether the gate accepts (the harness's rules, D-2); whether a limit is reached (our counters, D-8).

**Ends:** success (exit 0, the answer printed). Failure exits: UF-004 to UF-008.

## UF-002: Ask a question the data cannot answer

`python -m pydantic_agent ask "What was profit in EMEA in March 2026?" --as-of 2026-05-14`

1. The model looks at the data, then calls `cannot_answer` with a listed category and a plain explanation.
2. The validator calls `decline_problem`. No problem: the answer is pending; trace `cannot_answer_accepted`.
3. The framework ends the run. Status `cannot_answer`. `ask` adds " As of 2026-05-14." to the explanation.
4. Prints `Can't tell (not_in_data): ... As of 2026-05-14.` through the first version's printer. Exit 0.

**Ends:** success (exit 0). Failure: a bad call is sent back (UF-004).

## UF-003: Run the golden evals, then compare the two versions

**Starts when:** `python -m pydantic_agent eval --repeat 2`, then `python -m harness compare <first-version scorecard> <second-version scorecard>`.

| # | Who | Does | The system responds |
|---|---|---|---|
| 1 | User | Runs `eval` | `run_evals(..., version=PYDANTIC_AGENT)` checks the marks, finds the curated files, computes expected values and claims the scorecard, as today |
| 2 | System | Runs each question | Each run goes through `pydantic_agent.app.ask` with `echo=False` and a label; one row per run, graded by `outcome_of` |
| 3 | System | Writes the scorecard | Same format; `setup.agent` is `"pydantic_agent"`; `schema_version` stays 1 |
| 4 | User | Runs `compare` on one scorecard per version | Same questions, same grading, same data: the comparison prints, with one notice "agent differs: harness → pydantic_agent" |

```mermaid
flowchart TD
    E([eval]) --> Q{marks, lake, metrics ok?}
    Q -->|no| X([one error line, exit 1 or 2, no scorecard])
    Q -->|yes| R[each run through the second version's ask]
    R --> O{how did the run end?}
    O -->|answered, number matches| C([correct])
    O -->|answered, other number| W([wrong_number])
    O -->|cannot_answer, unanswerable| DR([declined_rightly])
    O -->|cannot_answer, answerable| DW([declined_wrongly])
    O -->|failed| F([failed, reason from D-16])
    C --> SC[scorecard, setup.agent = pydantic_agent]
    W --> SC
    DR --> SC
    DW --> SC
    F --> SC
    SC --> CMP([harness compare: comparison plus the agent notice])
```

*Caption: the five outcomes are the first version's; only the run behind each row differs.*

**Ends:** exit 0 when every row passed, 1 otherwise. `compare` exits 0; it still refuses different questions, grading or data, as today.

## UF-004: A finish is sent back

1. `submit_answer` with a headline no cited query returned, or `cannot_answer` with category `too_hard`.
2. The gate returns the problem text. The validator sends "Answer rejected: " plus that text back to the model. Trace `answer_rejected`. `rejected_answers` goes up by one (and `text_rejections` when the problem named a figure).
3. If attempts remain, the model tries again and can be accepted (UF-001 step 4).
4. At `max_submit_attempts` (3) the run stops with no further model call: `Answer rejected 3 times. Last reason: ...`. `ask` prints "No answer: ..." and exits 1. In an eval the row is `failed`.

**Ends:** success when a later finish is accepted; failed at the limit. An unbacked headline is never accepted (N-3).

## UF-005: The run reaches a limit

| Limit | What counts | Reason |
|---|---|---|
| `max_tool_errors` (6) | Every failed tool call, whichever tool: a refused query, an unknown tool name, arguments that are not JSON, arguments that are not an object | `6 failed tool calls; stopping.` |
| `max_steps` (20) | Model requests in the run | `Step budget of 20 used up without an accepted answer.` |
| Replies with no tool call | The framework sends its fixed text "Please include your response in a tool call."; we allow two | `The model kept stopping without submitting an answer.` on the third |

The three counters are ours and do not share a budget (D-8). The framework's own budgets are set high enough never to fire first. **Ends:** failed, exit 1, reason as above.

## UF-006: The model server is busy

1. A model request gets 429, 500, 502, 503, 504 or 529.
2. `RetryingModel` waits by `model_retry_waits` (the server's `retry-after` is respected up to 120 s), writes a `model_retry` notice and asks again, up to `max_model_retries` (3) times per request.
3. The server answers: the run goes on. The scorecard row holds `model_retries` and `retry_wait_seconds`.
4. Still refused after the last retry: failed with `Model server error 503: <detail> (after 3 retries)` or `Anthropic API error 503: ...`.

```mermaid
flowchart TD
    R[model request] --> S{status?}
    S -->|ok| G([run goes on])
    S -->|429 or 5xx| N{retries left?}
    N -->|yes| W[wait, notice, count] --> R
    N -->|no| F([failed: ... after N retries])
    S -->|other status| F2([failed at once])
    S -->|cannot connect| F3([UF-007])
```

*Caption: only temporary statuses are retried; everything else fails at once.*

## UF-007: The model server cannot be reached, or refuses for good

- No server at the profile's address: `Can't reach http://localhost:11434/v1. Is the local server running?` (credentials taken out of the address). `ask` exits 1. `eval --repeat 2` writes 16 failed rows, a complete scorecard, and exits 1 (R-012).
- Anthropic unreachable: `Can't reach the Anthropic API: <detail>`. No Anthropic credentials: `No Anthropic credentials. Run \`ant auth login\` or set ANTHROPIC_API_KEY.`
- A status that is not temporary (400, 401, 404): failed at once, no retry.
- The model refuses the request: `The model declined the request.`
- Anything else the framework stops for: `PydanticAI stopped the run: <cleaned text>`.

**Ends:** always a failed run with a reason; no traceback, and the eval never stops halfway.

## UF-008: Bad setup stops before any model is built

- Profile `gemini` with its key variable unset: one `pydantic_agent: error:` line naming the variable, exit 2, no model object built (R-008).
- No curated file for the date: one error line, exit 1, no trace, no model.
- A bad `metrics.toml`: one error line, exit 2.
- `--help`: usage starting `usage: pydantic_agent`, exit 0.

## UF-009: More calls in the turn of an accepted finish (abuse, F-2)

- **Decline, then a failing query.** One turn holds a valid `cannot_answer` and then a `run_sql` that would fail. The data tool sees the accepted decline, returns "An answer was already accepted." without calling `Toolbox` and without counting. The run ends `cannot_answer`, even when one more failed call would have reached `max_tool_errors`.
- **Malformed call beside a good finish.** One turn holds `run_sql` with arguments `{bad` and a valid `submit_answer`. The framework drops the accepted output and asks the model again ("retry-wins"). The pending answer is not recorded as the run's answer; the trace gets `answer_superseded`; nothing is counted as a rejection. The run's ending is decided by the next turn. This differs from the first version and is named in the README.

```mermaid
flowchart TD
    T[one turn: a finish plus another call] --> A{finish accepted by the gate?}
    A -->|no| UF4([UF-004])
    A -->|yes| P[answer held as pending]
    P --> O{the other call}
    O -->|data tool after cannot_answer| AA[ALREADY_ACCEPTED, Toolbox not called, not counted] --> E([ends cannot_answer])
    O -->|malformed JSON| D[framework drops the output] --> SUP[trace answer_superseded] --> N([next model turn decides])
    O -->|none, or harmless| E2([ends with the pending answer])
```

*Caption: status and answer are set only from the framework's final result.*

## UF-010: Arguments that are not an object (abuse, F-3)

A tool call arrives with arguments `[]`, `"x"`, `1` or `null`, or with a field of the wrong type (`sql` as a list, `table` as a list). Each is one failed tool call with a short text (`Arguments must be a JSON object.` or `<tool> failed: <type>: <cleaned text>`), is traced, and the run goes on. Nothing raises out of `ask`; an eval that meets one still writes a complete scorecard.

## UF-011: A provider error holds the key or control characters (abuse, F-1, F-6)

A gateway echoes the request, so the error body holds the API key and `ESC[2J`. The failure reason, the trace, the scorecard row, `summary.failure_reasons` and the terminal hold `[key removed]` and no ESC byte; the reason is at most 300 characters after its prefix. A model-written tool name such as `x<ESC>[2J` is printed cleaned in the echo line; the trace JSON keeps it in full.

## UF-012: Claude signed in with `ant auth login` (edge, F-4)

Profile `claude` or `sonnet`, `ANTHROPIC_API_KEY` unset. `open_model` builds its own `AsyncAnthropic(max_retries=0)`, so the SDK's credential chain is used and nothing raises at build time. If there are no credentials at all, the first request fails as in UF-007.

## UF-013: A profile sets something the second version ignores (edge, D-15)

A profile with `recover_text_tool_calls = true` or `fallbacks` set still loads. `ask` shows one line naming the ignored setting and writes it to the trace; an eval's rows are not interleaved with it (plan decision P-7). Tool calls a local model writes as text are not recovered; `recovered_tool_calls` is 0.

---

## Requirements covered

| Requirement | Flows | Coverage |
|---|---|---|
| R-001 | UF-001, UF-003, UF-008 | Full |
| R-002, R-003, R-004 | UF-001 | Full |
| R-005 | UF-001, UF-004 | Full |
| R-006 | UF-002, UF-004 | Full |
| R-007 | UF-004, UF-005 | Full |
| R-008 | UF-008, UF-012 | Full |
| R-009 | UF-006, UF-007 | Full |
| R-010 | UF-001 (every flow writes the trace) | Full |
| R-011 | UF-003 | Full |
| R-012 | UF-007 | Full |
| R-013 | UF-003 (the five outcomes) | Full; the proof itself is a test |
| R-014, R-015 | none | Build-time: test plan |
| N-3 | UF-004, UF-009 | Full |
| N-4 | UF-011 | Full |

## Security hand-off flows

| Hand-off note | Flow |
|---|---|
| `cannot_answer` then a failing `run_sql` ends as a decline | UF-009 |
| A tool call arrives as a JSON array: one failed call, the run goes on | UF-010 |
| The provider's error body holds the key: the reason shows `[key removed]` | UF-011 |
| A Claude profile signed in with `ant auth login`: the model builds | UF-012 |

## LLM Top 10

| Entry | Review status | Flow |
|---|---|---|
| LLM01 | Risk, accepted (as the first version) | UF-004 (the gate), the user's real run |
| LLM02 | Gap, F-1 | UF-011 |
| LLM03 | Gap, F-5; F-7 pass | test plan (the install record, the switches) |
| LLM05 | Gaps F-2, F-3, F-6 | UF-009, UF-010, UF-011 |
| LLM06 | Pass | UF-001 step 3 (only through `Toolbox`) |
| LLM09 | Pass | UF-004, UF-009 |
| LLM10 | Gap, F-4 | UF-005, UF-006 |
| LLM04, LLM08 | N/A | no training, no embeddings |

## Requirements without a flow

None. R-014 and R-015 are build-time and have test cases.
