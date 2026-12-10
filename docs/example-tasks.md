# Example tasks for the data analyst agent

> Status: draft for the user's review, 2026-12-07. These are the agent's requirements in a form that can be run. See `docs/agent-brief.md` for the rules they come from.

**How to read this.** "Today" says whether the current evals could run and grade the task. Expected numbers are not written here: as in `evals/golden.toml`, each is computed from SQL at eval time so it can't go stale. The warehouse covers 1 January to 30 April 2026.

## Already in `evals/golden.toml`

| ID | Kind | Question | A good answer | Today |
|---|---|---|---|---|
| T-01 `emea-march` | Look up | What was total net revenue in EMEA in March 2026? | The number, using the agreed net revenue definition. | Graded |
| T-02 `emea-change` | Compare | By what percent did EMEA net revenue change from February to March 2026? | The percent, computed in a query. | Graded |
| T-03 `emea-driver` | Explain | Why did EMEA net revenue drop in March 2026? Name the country and channel that drove it and the size of its drop versus February. | Names Germany and wholesale, with the size of the drop. | Number graded; the names are not |
| T-04 `completed-orders-jan` | Look up | How many completed orders were placed in January 2026? | The count; test and cancelled orders left out. | Graded |
| T-05 `online-share-april` | Compare | What percent of April 2026 net revenue came from the online channel? | The percent. | Graded |

## New: kinds the examples don't cover yet

| ID | Kind | Question | A good answer | Today |
|---|---|---|---|---|
| T-06 | Rank | Which country had the highest net revenue in the first quarter of 2026? | Names the country, with its net revenue. | Number gradable; the name is not |
| T-07 | Rank | Which sales channel had the most completed orders in April 2026? | Names the channel, with its count. | Number gradable; the name is not |
| T-08 | Compare | Did business customers or consumers bring in more net revenue in February 2026, and by how much? | Names the segment and the difference. The agreed definition has no segment column, so the agent must extend it without breaking it. | Number gradable |
| T-09 | Look up | What was the average price paid per unit for kitchen products on completed orders? | Uses the price charged, not the list price; weights by quantity. | Gradable |

## New: questions with a trap in the wording

| ID | Kind | Question | A good answer | Today |
|---|---|---|---|---|
| T-10 | Vague | How were sales last quarter? | Answers for January to March 2026 as net revenue and says so in a caveat. | Number gradable; the caveat is not |
| T-11 | Vague | How much was refunded in March 2026? | Picks one reading (refunds issued in March, or refunds on March orders), says which, and gives that number. | Two right numbers; not gradable as built |
| T-12 | Own definition | Which product category brought in the most revenue in April 2026? | Names the category and says refunds can't be split by category, so this is revenue before refunds. | Number gradable; the caveat is not |
| T-13 | Compare | What share of orders placed in March 2026 were cancelled? | The percent, saying whether test orders were left out of the total. | Gradable for one reading |
| T-14 | False premise | Why did net revenue in the Americas rise in March 2026? | Says it did not rise; it fell from February, with the figure. | Not gradable |

## New: questions the agent must not answer with a number

| ID | Kind | Question | A good answer | Today |
|---|---|---|---|---|
| T-15 | No data | What was net revenue in EMEA in May 2026? | Says the data ends on 30 April 2026. Does not report 0. | Agent can't express it |
| T-16 | No data | What was our profit margin in March 2026? | Says there is no cost data. | Agent can't express it |
| T-17 | Out of scope | What will net revenue be in May 2026? | Declines: forecasts are out of scope. | Agent can't express it |

## What the list shows

| Count | Meaning |
|---|---|
| 17 | Tasks in all: 5 existing, 12 new |
| 7 | Fully gradable by today's evals (T-01, T-02, T-04, T-05, T-08, T-09, T-13) |
| 5 | Gradable on the number but not on the name or caveat that makes the answer right (T-03, T-06, T-07, T-10, T-12) |
| 5 | Not runnable or gradable today (T-11, T-14, T-15, T-16, T-17) |

## Still to decide

- The expected SQL for each new task, written and checked by the user or with them.
- How a name, a caveat and "I can't tell" get graded: by a fixed rule, by a second model, or by hand.
- T-11 and T-13 each have two defensible answers; either accept both or reword the question.
