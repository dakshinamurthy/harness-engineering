# cant-tell-answers: user flows

> Status: approved by the user on 2026-12-14 ("Approve both": the plan and the I-1 additions). From the approved spec (R-001..R-014), design (D-1..D-24, amended after security) and security review (F-1..F-6). Backend only: there are no screens, so no design check applies.

## TL;DR

- Main flow: the user asks a question the data cannot answer; the model calls `cannot_answer`; `ask` prints "Can't tell (category): explanation As of DATE." and exits 0.
- 9 flows: 2 primary (ask, eval), 1 alternative (an answerable question, unchanged), 3 error (bad call sent back, attempts used up, bad mark in the golden file), 3 edge or abuse (two finishes in one turn, hostile explanation or ids, dodging an answerable question).
- No flow waits on a decision.

Two actors: the **user** at the command line, and the **model** inside the loop. The model's output is untrusted.

## Flows

| ID | Name | Type | Requirements |
|---|---|---|---|
| UF-001 | Ask a question the data cannot answer | Primary | R-001, R-005, R-006 |
| UF-002 | Run the golden evals and read five outcomes | Primary | R-007..R-012 |
| UF-003 | Ask an answerable question | Alternative | R-004 |
| UF-004 | A bad `cannot_answer` call is sent back and the model recovers | Error | R-002, R-003 |
| UF-005 | Rejected until the attempt limit: the run fails | Error | R-002 |
| UF-006 | A bad mark in the golden file stops the eval | Error | R-007 |
| UF-007 | Two finishes in one turn | Edge | R-001 (D-9) |
| UF-008 | Hostile text in the explanation or the ids | Abuse | N-3 (F-1, F-2, F-3) |
| UF-009 | The model declines an answerable question | Abuse | N-1 (F-5) |

Build-time items with no runtime user (R-013 offline proof, R-014 README, D-17 `compare` unchanged, D-22 guard test) are covered by the test plan.

---

## UF-001: Ask a question the data cannot answer

**Starts when:** `python -m harness ask "What was profit in EMEA in March 2026?" --as-of 2026-05-14`
**Before it starts:** the curated file for 2026-05-14 exists; `metrics.toml` is valid.

| # | Who | Does | The system responds | What changes |
|---|---|---|---|---|
| 1 | User | Runs `ask` | Resolves the curated file, loads metrics, builds the prompt (step 7 names `cannot_answer`) | Trace `run_start` |
| 2 | Model | Looks: `list_tables`, `describe_table`, maybe a refused `query_metric` | Tool results as today | Queries stored |
| 3 | Model | `cannot_answer {reason_category: not_in_data, explanation: "…no cost column…"}` | Form, ids and figures checked; none is a problem | Status `cannot_answer`; trace `cannot_answer_accepted` |
| 4 | System | Ends the run with no further model call | Stamps " As of 2026-05-14." on the explanation, sets `as_of` | — |
| 5 | System | Prints | `Can't tell (not_in_data): … As of 2026-05-14.` through `clean`, at most 600 characters | Exit 0 |

```mermaid
flowchart TD
    S([ask]) --> L[loop: model looks at the data]
    L --> C[cannot_answer]
    C --> F{form ok?}
    F -->|no| UF4([UF-004])
    F -->|yes| I{ids all stored queries?}
    I -->|no| UF4
    I -->|yes| G{figures all backed?}
    G -->|no| UF4
    G -->|yes| A[status cannot_answer, run ends]
    A --> P([Can't tell line + As of, exit 0])
```

*Caption: the three checks in order and the accepted exit.*

Ends: success (exit 0). Failure exits: UF-004, UF-005.

## UF-002: Run the golden evals and read five outcomes

**Starts when:** `python -m harness eval --repeat 3`

1. The eight questions load. `check_questions` passes: six have `[question.expected]`, two have `unanswerable = true`.
2. Curated files are found; expected values are computed for the six only; the scorecard is claimed.
3. Each run is graded: a matching number on an answerable question is `correct`; `cannot_answer` on an unanswerable one is `declined_rightly`; the others are `wrong_number`, `declined_wrongly` or `failed`.
4. Each row prints with its outcome. After the "N/M passed" line, one line prints the five counts.
5. The scorecard holds `outcome` and `reason_category` per row, `outcomes` counts overall and per question, and `graded_on: "outcome"`. It never holds the explanation.

```mermaid
flowchart TD
    E([eval]) --> Q{marks valid?}
    Q -->|no| UF6([UF-006])
    Q -->|yes| R[run each question]
    R --> T{question unanswerable?}
    T -->|no| N{finish}
    T -->|yes| U{finish}
    N -->|matching number| O1([correct, pass])
    N -->|other number| O2([wrong_number])
    N -->|cannot_answer| O4([declined_wrongly])
    U -->|cannot_answer| O3([declined_rightly, pass])
    U -->|any number| O2
    N -->|none accepted| O5([failed])
    U -->|none accepted| O5
```

*Caption: how a question's mark and a run's finish give the outcome.*

Ends: exit 0 when every row passed, 1 otherwise, as today.

## UF-003: Ask an answerable question

Unchanged. The model calls `submit_answer`; its schema, checks and messages are as today (R-004, I-4). The only new reply it can meet is in UF-007.

## UF-004: A bad `cannot_answer` call is sent back

```mermaid
flowchart TD
    C[cannot_answer] --> K{which problem?}
    K -->|form: missing or unknown field, category not listed, wrong type, blank explanation| M1[the one fixed form line]
    K -->|an id that did not run| M2[unknown-id line: at most 5 ids of 24 characters]
    K -->|a figure no cited query returned| M3[figures line: at most 5 figures of 24 characters]
    M1 --> R[counted as a rejected answer]
    M2 --> R
    M3 --> R
    R --> L{attempts left?}
    L -->|yes| B([back to the model])
    L -->|no| UF5([UF-005])
```

*Caption: every problem costs one attempt and returns one line.*

Examples: category `too_hard` (GD-105); explanation quoting `412,000` with no citation (GD-106); `reason_category` sent as a list (GD-115), which gets the form line and raises nothing. "The data starts on 2026-01-01." is accepted (GD-107).

## UF-005: Rejected until the attempt limit

After `max_submit_attempts` rejections, shared with `submit_answer`, the run fails with today's text: "Answer rejected N times. Last reason: …". `ask` prints "No answer: …" and exits 1. In an eval the row is `failed`.

## UF-006: A bad mark in the golden file

`eval` with a question that has both `[question.expected]` and `unanswerable = true`, or neither, or a mark that is not a real true/false (`1`, `"true"`): one `harness: error:` line naming the question, exit 1, no scorecard file, no model call (GD-110, TC-SEC-04).

## UF-007: Two finishes in one turn

- `cannot_answer` accepted, then any other call in the same turn: the later call is not processed and gets "An answer was already accepted." The run ends with status `cannot_answer` (GD-111, F-6).
- `submit_answer` accepted, then `cannot_answer` in the same turn: the `cannot_answer` call is not processed and gets the same line.
- Two `submit_answer` calls in one turn: as today.

## UF-008: Hostile text in the explanation or the ids

- An explanation holding an escape sequence, a carriage return or 2,000 characters is accepted; `ask` prints `?` for each non-printable character and at most 600 characters; the trace keeps the full text (GD-113, TC-SEC-01).
- Fifty unknown ids of 200 characters each: each rejection names 5 ids of 24 characters and "and 45 more"; the failed run's reason and the scorecard row hold nothing longer (GD-114, TC-SEC-02a, TC-SEC-02b).
- The explanation never reaches the scorecard, including after a failure at the attempt limit (N-3).

## UF-009: The model declines an answerable question

Nothing stops it at run time (Q-C). `ask` prints the can't-tell line, labelled so it cannot be read as a figure. In an eval the row is `declined_wrongly`, not passed, with the reason "declined an answerable question" (GD-104, N-1). The user watches this count in their real run.

## LLM Top 10

| Entry | Review status | Case |
|---|---|---|
| LLM01 | Risk, accepted (F-5) | GD-104; the user's real run |
| LLM05 | Gaps F-1, F-2, F-3, F-6, all with fixes | TC-SEC-01, TC-SEC-02a, TC-SEC-02b, TC-SEC-03, TC-015 |
| LLM03, LLM07 | Pass (F-7) | TC-004 (tool snapshot) |
| LLM09 | Risk, graded (SC-002) | TC-032 |
| LLM02, LLM04, LLM06, LLM08, LLM10 | No new surface | existing budget and key tests |
