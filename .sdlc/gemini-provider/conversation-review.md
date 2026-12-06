# Review phase log: gemini-provider

## 2026-12-06: independent review (Opus 5.5 sandbox)

- I read the bob-review skill, its checklists and template. The shared `templates/` folder is missing, so I followed the skill's own text. The inputs were the spec, design (D1-D7), user flows, test plan, tasks, goal contract, progress and verify run 1. Security review and eval plan were skipped by the user.
- The diff is `main...feature/gemini-provider` (3 commits, 12 files). The suite passed: 114 tests.
- Offline probes, with no network, no server and no model call: an SDK request through a mock transport with bad key characters, h11 header validation, and the SDK's logging calls in `_base_client.py`. I read no environment variables and nothing under `evals/results/` or `runs/`, and I did not grep for a real key.
- Verdict: **Approve with comments**. Critical 0 · Major 0 · Minor 3 · Nit 2. The report is in `review-code.md`.
- Main points: `repr(ModelProfile)` includes the key (no caller prints it today). A key with surrounding whitespace or non-ASCII characters gives a misleading "Can't reach" message or a traceback, and the h11 error in its exception chain holds the key. `api_key_env` on an anthropic profile is enforced but then ignored.
