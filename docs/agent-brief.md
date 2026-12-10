# Agent brief: the data analyst agent

> Status: accepted by the user on 2026-12-09 ("Yes, it fits"). Decided by the user the same day ("Yes, write them") on five recommended answers. This page states what the agent must do. It says nothing about how the harness achieves it; each harness part has to earn its place against this page and `docs/example-tasks.md`.

## 1. The job

A business analyst or manager asks one question about the retail business. The agent answers it from the warehouse, once, with no follow-up. The asker will repeat the answer in a report without checking it.

**The worst outcome is a confident wrong number.** It is worse than "I can't tell", and far worse than a slow answer.

## 2. What goes in, what comes out

| | |
|---|---|
| In | One question in plain English. No conversation history. |
| Out | A headline (a number, or a name with its number), a short explanation, caveats, and the queries that back every figure. |
| Or | A plain statement that the data can't answer it, with the reason. |

## 3. Questions in scope

| Kind | Example |
|---|---|
| Look up a number | What was net revenue in EMEA in March 2026? |
| Compare | By what percent did it change from February? |
| Rank or name | Which country had the highest net revenue in the first quarter? |
| Explain a change | Why did EMEA net revenue drop in March? |

Out of scope: forecasts, advice on what to do, anything that changes data, and anything not about this warehouse. The agent declines these in one sentence.

## 4. What the agent may and may not do

- **May:** read the five tables with single `SELECT` queries; read table notes and metric definitions.
- **Must:** use the agreed business definitions (for example, net revenue) where one exists.
- **Must not:** change data; state a figure that no cited query returned; present a guess as a finding.

## 5. When it can't simply answer

It gets one turn, so it can't ask back.

| Situation | Required behaviour |
|---|---|
| The question is vague ("sales last quarter") | Answer under the most reasonable reading and state that reading as a caveat. |
| The data isn't there (a month outside January to April 2026, costs, profit) | Say it can't tell and why. Never report 0 or an estimate. |
| The question assumes something false ("why did it rise?" when it fell) | Say so, with the real figure. |
| No agreed definition covers it (revenue by product category) | Answer with its own definition, stated as a caveat. |

## 6. What makes an answer good, in order

1. **The number is right** (or the name, for a ranking).
2. **The explanation names the right cause**, for "why" questions.
3. **The caveats mention anything that would mislead**: an assumption it made, a definition it chose, data it could not cover.

A long answer is not a better answer.

## 7. Limits

| Limit | Value |
|---|---|
| Time for one answer | Under 2 minutes |
| Model calls for one answer | At most 15 |

An answer that arrives later or takes more calls counts as a failure, even when it is right.

## 8. What this brief exposes about today's harness

These are gaps between this page and what the harness can do or measure today. None is fixed yet.

| Requirement | Today |
|---|---|
| "I can't tell" is a valid answer (section 5) | `submit_answer` requires a headline number, so the agent has no way to say it. |
| A ranking's answer is a name (section 3) | Only a number can be the headline, and only a number is graded. |
| The explanation names the right cause (section 6) | Not graded. The "why" example passes on one number. |
| Caveats state assumptions (sections 5, 6) | Not graded. |
| Under 2 minutes (section 7) | Time is recorded but nothing enforces it; one real call took about 7 minutes. Model calls are capped by `max_steps`. |
| A confident wrong number is the worst outcome (section 1) | A wrong answer and a failed run both count the same: not passed. |
