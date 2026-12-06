# Verify run 1 — gemini-provider

Date: 2026-12-06 · Commit: 636b60f · Verified: **no** (see gates)

## TL;DR

The offline checks all passed from the command line. The real-model path was exercised once by the user, before T-002 and T-003 were committed, and passed 1/1. There is no CI. The build is not verified in BoB's sense until the user accepts the gaps or reruns one question from this commit.

| Gate | Result | Evidence |
|---|---|---|
| CI green | None exists. Local suite: 114 passed. | session output |
| App starts | Not applicable: a command-line tool. | offline-output.txt |
| Smoke flow, offline | Passed, 7 of 7 checks | offline-output.txt |
| Smoke flow, real model | Passed 1/1 in the user's own run at commit fba7756 with uncommitted edits (`dirty: true`); not rerun at 636b60f | the user's scorecard, untracked |

## Offline checks (no key set, no model call)

| # | Check | Result |
|---|---|---|
| 1 | `--model gemini` with the variable unset: `eval`, `ask`, `init-data` | one line `harness: error: Profile 'gemini' reads its API key from GEMINI_API_KEY, which is not set…`, exit 2, no trace or scorecard file added (14 traces and 1 scorecard before and after) |
| 2 | Variable set to spaces | same message, exit 2 |
| 3 | A profile with both `api_key` and `api_key_env` | `…sets both api_key and api_key_env; keep one.`, exit 2 |
| 4 | An `openai_compatible` profile with neither | `…has no api_key or api_key_env…`, exit 2 |
| 5 | `init-data` with the default profile and no variable | works, exit 0 |
| 6 | Unknown profile | still a `ValueError` traceback, now listing `gemini` among the profiles |
| 7 | No key value in any message | the fake key used in check 3 does not appear in the output |

The first attempt at check 1 for `eval` and `ask` passed their arguments as one word (a mistake in the check script, visible in offline-output.txt); it was rerun correctly as "1b".

## Real-model run (by the user)

`harness --model gemini eval --only emea-march`: PASS, headline 399970.56, 4 steps, 8 tool calls, 0 rejected answers, 0 tool errors, 8,655 input and 936 output tokens, 464 seconds. One model call took 414 seconds. Confirms the endpoint, key, model id `gemini-4-hydrogen`, tool schemas, tool-result replay and usage fields (assumptions A1–A5, A7).

## Not covered

- A real error from Google (bad key, quota): the cleaned error text is covered only by the patched-adapter test (A8 unconfirmed).
- A run from a clean commit.
- Why one call took about seven minutes. The user decided against a request timeout for now.
