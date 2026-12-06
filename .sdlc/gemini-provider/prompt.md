# Prompt: Gemini provider

Unchanged by this feature. The system prompt, the user prompt (the golden question as written), the five tool
definitions and the output contract are the ones in `../eval-baseline/prompt.md`, built at run time by
`harness/loop.py` (`system_prompt`) and `harness/tools.py` (`TOOL_SPECS`). This feature only sends them to another
provider (Google's OpenAI-compatible endpoint); see `feature-spec.md` §10 for the AI Surface Profile.

One thing design should know: the tool definitions may need a different schema shape for Google's endpoint
(`feature-spec.md` §9a, A3). That would change how they are sent, not what they say.
