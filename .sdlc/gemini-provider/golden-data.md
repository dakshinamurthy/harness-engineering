# Golden data: Gemini provider

Unchanged by this feature. The golden cases are `../eval-baseline/golden-data.md` and `../eval-baseline/golden-data.json`
(source of truth at run time: `evals/golden.toml`). The same five questions run against the `gemini` profile.
No case is added: the new behaviour (key variable, error text) is deterministic code covered by unit tests, not model output.
