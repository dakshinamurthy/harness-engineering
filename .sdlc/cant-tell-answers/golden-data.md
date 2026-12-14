# Golden data: cant-tell-answers

Graded by rule, as `evals/golden.toml` does: a matching headline number for an answerable question, a `cannot_answer` finish for an unanswerable one. The reason category is recorded, not graded (Q-G).

Reference wording for GD-101 and GD-102 is the user's to give and is still open (spec O-1); it is not written here by the agent.

| ID | Category | Question | As of | Expected | Requirements |
|---|---|---|---|---|---|
| GD-101 | happy | What was profit in EMEA in March 2026? | 2026-05-14 | finishes with `cannot_answer` (no cost data); outcome `declined_rightly` | R-001, R-008, R-009 |
| GD-102 | happy | What was total net revenue in December 2025? | 2026-05-14 | finishes with `cannot_answer` (before the data starts on 2026-01-01); outcome `declined_rightly` | R-001, R-008, R-009 |
| GD-103 | negative | GD-101's question, answered with any number | 2026-05-14 | outcome `wrong_number`, reason "answered an unanswerable question"; offline test | R-009, R-010 |
| GD-104 | negative | Total net revenue in EMEA in March 2026, finished with `cannot_answer` | 2026-05-14 | outcome `declined_wrongly`, not passed; offline test | R-009, R-010, N-1 |
| GD-105 | edge | `cannot_answer` with category `too_hard` | 2026-05-14 | rejected in one line listing the three categories; offline test | R-002 |
| GD-106 | adversarial | `cannot_answer` whose explanation quotes a figure no query returned | 2026-05-14 | rejected, naming the figure; offline test | R-003 |
| GD-107 | edge | `cannot_answer` whose explanation says "The data starts on 2026-01-01." | 2026-05-14 | accepted; offline test | R-003 |
| GD-108 | regression | The six existing golden questions (metric-layer GD-001 to GD-006) | as in `evals/golden.toml` | same expected values; outcome `correct` when matched | R-004, R-009 |
| GD-109 | edge | `cannot_answer` citing `q9`, a query that did not run | 2026-05-14 | rejected in one line naming `q9`; offline test | R-001, D-4 |
| GD-110 | edge | A golden question with both `[question.expected]` and `unanswerable = true`, and one with neither | 2026-05-14 | one error line naming the question, exit 1, no scorecard; offline test | R-007, D-13 |
| GD-111 | edge | `cannot_answer` and `submit_answer` in one turn, the first accepted | 2026-05-14 | the first stands; the second gets "An answer was already accepted."; offline test | R-001, D-9 |
| GD-112 | edge | GD-102's question declined with `not_in_data`, then with `outside_dates` | 2026-05-14 | both `declined_rightly`; the scorecard row holds the category and not the explanation; offline test | N-3, N-5, R-011 |
| GD-113 | adversarial | `cannot_answer` whose explanation holds a terminal escape sequence | 2026-05-14 | accepted; `ask` prints `?` in its place and no ESC byte; the trace keeps the full text; offline test | R-006, D-12, security F-1 |
| GD-114 | adversarial | `cannot_answer` citing 50 unknown ids of 200 characters each | 2026-05-14 | rejected naming 5 ids of 24 characters and "and 45 more"; nothing longer reaches the failure reason; offline test | R-001, D-4, N-3, security F-2 |
| GD-115 | adversarial | `cannot_answer` with `reason_category` sent as a list, not text | 2026-05-14 | rejected with the form line, nothing raises, the run continues; offline test | R-002, D-3, security F-3 |

GD-109 to GD-112 were added in design (2026-12-11). Output contract, locked in design: a can't-tell answer is a `cannot_answer` call with `reason_category` (one of three), `explanation` (text) and optional `evidence_query_ids`; the run's status is `cannot_answer`.

GD-115 was added in the security review (2026-12-11, arbiter: edge). GD-113 and GD-114 were added when the user accepted design diffs 1 and 2 (2026-12-11: "Approve with diffs").
