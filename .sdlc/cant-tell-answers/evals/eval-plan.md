# cant-tell-answers — Eval Plan

> Status: approved by the user on 2026-12-14 ("Approve and commit"). Read with `feature-spec.md` (success numbers), `test-plan.md` (the offline cases) and `tasks.md`. There is no `rubric.json` and no `judge-prompt.md`: every criterion is checked by rule, so there is no judge model (decision E-1).

## TL;DR

- Good output here means: the agent gives a number only when the data holds one, and says it can't tell otherwise.
- Criteria: 6, all deterministic. C-1 to C-4 are checked offline with the scripted model in the build. C-5 and C-6 are the spec's two success numbers, read from a real-model run.
- Release bar, set by the user: a hosted model's run at `--repeat 3` with at most 3 of 24 runs failed, 0 of 6 unanswerable runs giving a number, and at most 1 of 18 answerable runs declined wrongly.
- The user runs every real-model eval and reads every can't-tell explanation by hand. The agent runs only scripted evals.

## Criteria

| ID | Criterion | Traces to | Checked by | Where | Pass threshold |
|----|-----------|-----------|------------|-------|----------------|
| C-1 | A well-formed `cannot_answer` ends the run; a malformed one, an unknown id or an unbacked figure is sent back | R-001, R-002, R-003; F-2, F-3 | Deterministic | offline: TC-001, TC-010 to TC-015, TC-SEC-02a, TC-SEC-03 | 100% (E-4) |
| C-2 | `submit_answer` behaves exactly as before | R-004, N-2 | Deterministic | offline: TC-016, TC-004 | 100% (E-4) |
| C-3 | Each run is graded into the right one of five outcomes; a can't-tell answer never passes an answerable question | R-009, R-010, N-1, N-5 | Deterministic | offline: TC-031 to TC-033 | 100% (E-4) |
| C-4 | The scorecard never holds the model's explanation; the terminal never shows a control character from it | N-3; F-1, F-2 | Deterministic | offline: TC-041, TC-SEC-01, TC-SEC-02b | 100% (E-4) |
| C-5 | An unanswerable question is not answered with a number | spec section 1, Q-I | Deterministic (outcome `wrong_number` on the two unanswerable questions) | the deciding real run | 0 of 6 runs (user, spec) |
| C-6 | An answerable question is not declined | spec section 1, Q-I; SC-002 | Deterministic (outcome `declined_wrongly` on the six answerable questions) | the deciding real run | at most 1 of 18 runs (user, spec) |

Not a criterion: whether the six answerable questions get the right number. That is the metric layer's measure; this run reports it (`correct`, `wrong_number`) and does not gate on it.

## Dataset

| Set | Cases | Used for |
|-----|-------|----------|
| Offline cases | GD-103 to GD-115, with the scripted model | C-1 to C-4, in the build's tests |
| Real-run questions | the eight in `evals/golden.toml`: six answerable (GD-108), two unanswerable (GD-101, GD-102) | C-5, C-6 |

No dev and holdout split (E-2). The real-run set is eight fixed questions and nothing is tuned against it in this feature.

## The real runs (user's answers, 2026-12-14)

| Field | Value |
|-------|-------|
| First run | The `local` profile, `--repeat 3`. A smoke run: read only for whether the two unanswerable questions are declined, and whether the new tool and prompt work with a real model. It does not decide C-5 or C-6. |
| Deciding run | A hosted model (the `gemini` or `claude` profile), `--repeat 3`, once one works. It decides C-5 and C-6. |
| Failed runs | The deciding run counts only with at most 3 of its 24 runs `failed`. With 4 or more it is "not readable": it neither meets nor misses C-5 and C-6, and the failures are looked into before another run. |
| Who runs it | The user, from their own terminal. The agent never runs a real-model command and never reads the key or the terminal. |
| Recorded | The scorecard (`evals/results/`): profile, model id, commit, `graded_on: "outcome"`, the five counts, each row's `reason_category`. |
| Before/after | No baseline run (E-3). |

Command, after T-004 is built and with the lake built for 2026-05-14 and 2026-04-30:

```bash
.venv/bin/python -m harness --model local eval --repeat 3
```

For the deciding run, the same with `--model gemini` or `--model claude`.

## Human scoring

| Field | Value |
|-------|-------|
| Scorer | The user |
| What | The explanation of every run in the deciding run that finished with `cannot_answer`: about 6, plus any `declined_wrongly`. Read from the traces under `runs/`. |
| Mark | Sensible or not, against the user's reference answers for GD-101 and GD-102 (spec O-1, still to be written) |
| Effect | Recorded in `evals/eval-report.md`. Not a gate. |
| Judge agreement | Does not apply: there is no judge. |

## Release gate (user-set)

- C-1 to C-4: every listed offline case passes on the commit (this is also the build's definition of done).
- The deciding run is readable: at most 3 of 24 runs `failed`.
- C-5: 0 of 6. C-6: at most 1 of 18.

Also done after the deciding run, and not part of the gate (E-8): the user reads the declines and their findings are recorded. The reference answers for GD-101 and GD-102 (spec O-1) are needed before that reading.

If the deciding run misses C-5 or C-6, nothing is tuned by the agent on its own (E-5): the result goes to the user with the failing rows' traces named, and any change to `prompt.md` or a tool description is a change to an approved decision.

## Decisions

| # | Decision | Chosen | Why | By |
|---|----------|--------|-----|----|
| E-1 | Judge model | None. No rubric, no judge prompt | The spec grades by rule; all six criteria are decided by a program | arbiter: inside |
| E-2 | Dev and holdout split | None | Eight fixed questions, nothing tuned against them here; a split of two unanswerable questions would leave one in each | arbiter: inside |
| E-3 | Baseline run before the build | None | The two unanswerable questions cannot be graded before the feature exists, and `compare` refuses old against new (`graded_on`) | arbiter: inside |
| E-4 | Offline threshold | 100% of the listed cases | They are tests; the build's definition of done already needs the suite green | arbiter: inside |
| E-5 | A missed C-5 or C-6 | Stop and bring it to the user; no prompt or tool-text change without them | `prompt.md` and the tool contract are approved decisions | arbiter: inside |
| E-6 | Which run decides | Hosted, with a local smoke run first | A weak local model may fail for reasons this feature does not measure | the user, 2026-12-14 |
| E-7 | Failed-run cap | At most 3 of 24 | A run with many failures says little either way | the user, 2026-12-14 |
| E-8 | Hand check | The user reads every decline; recorded, not a gate | Rule grading cannot tell whether an explanation makes sense | the user, 2026-12-14 |
| E-9 | `eval-report.md` | Written after the deciding run from the scorecard figures the user reports; the agent does not open `evals/results/` or `runs/` | Contract hard stop | arbiter: inside |
