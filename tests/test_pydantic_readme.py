"""The README's section on the second version and the architecture map (pydantic-agent T-005, R-015).

TC-085. The parts and the named differences are pinned, not the line counts, which change with every
later edit of either version (plan P-10).
"""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HEADING = "## The second version: `pydantic_agent` on PydanticAI"
INSTALL = ('uv venv .venv && uv pip install --python .venv/bin/python duckdb anthropic openai pytest '
           '"pydantic-ai-slim[openai,anthropic]==2.81.0"')
DIFFERENCES = [
    "Please include your response in a tool call.",          # D-10: the fixed nudge text
    "`<system>` tags in a user turn",
    "`recover_text_tool_calls` is ignored",                  # D-15
    "`recovered_tool_calls` is always 0",
    "The `fallbacks` setting is ignored",
    "`setting_ignored`",
    "Strict tool schemas are not sent to Claude",
    "retry wins",                                            # security F-2
    "`answer_superseded`",
    "`max_tool_errors`",
    "`status_code: N, model_name: ..., body: ...`",
    "docs/issues/0006-wrong-typed-tool-arguments-crash-the-run.md",
    "A second finishing call in the same turn",
    "`init-data`, `init-lake` and `compare`",
    '`{"error":"<text>"}`',                                  # Q-1 (a)
    "`is_error: true`",
    "Unknown tools and arguments that are not JSON",
    '`tool_choice` is `"required"`',                         # found by the capture
    "A refusal that comes with text",
    "`max_completion_tokens`",
    "Finishing arguments that are JSON but not an object",   # amendment A-1; review finding 3
    "A run that ends on a model error reports one step fewer",  # review finding 4
]


def section(text: str) -> str:
    """The second version's section: from its heading to the next heading of the same level."""
    body = text.split(HEADING + "\n", 1)[1]
    return body.split("\n## ", 1)[0]


@pytest.fixture(scope="module")
def readme():
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_tc085_the_readme_says_how_to_run_the_second_version(readme):
    text = section(readme)
    assert "python -m pydantic_agent ask" in text and "python -m pydantic_agent --model local eval" in text


def test_tc085_the_readme_compares_the_lines_of_code_and_dates_the_count(readme):
    text = section(readme).split("### Lines of code", 1)[1].split("\n### ", 1)[0]
    for name in ("harness/loop.py", "harness/models/", "harness/model_retry.py", "pydantic_agent/run.py",
                 "pydantic_agent/tools.py", "pydantic_agent/models.py", "pydantic_agent/app.py"):
        assert name in text, name
    assert "`wc -l` on 2026-12-16" in text


def test_tc085_the_readme_says_what_the_framework_handles_and_what_it_hides(readme):
    text = section(readme)
    assert "### What the framework handles\n" in text and "### What it hides\n" in text
    assert "### What was captured on the wire\n" in text
    assert "The framework adds no text to the system prompt or to the question." in text


@pytest.mark.parametrize("words", DIFFERENCES)
def test_tc085_the_readme_names_each_difference(readme, words):
    assert words in section(readme)


def test_the_install_line_of_the_readme_is_unchanged(readme):
    assert readme.count(INSTALL) == 1 and readme.count("PydanticAI brought these 11 packages") == 1


def test_the_architecture_map_has_the_gate_the_second_version_and_the_one_way_rule():
    text = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| `")]
    assert len([row for row in rows if row.startswith("| `harness/answer_gate.py` |")]) == 1
    assert len([row for row in rows if row.startswith("| `pydantic_agent/` |")]) == 1
    assert "nothing in `harness/` imports `pydantic_agent`" in text


# Review finding 2: the framework reads arguments as JSON; the schema is not checked before a tool runs.
def test_the_readme_does_not_say_the_framework_checks_arguments_against_the_schema(readme):
    text = section(readme).split("### What the framework handles\n", 1)[1].split("\n### ", 1)[0]
    assert "Checking tool arguments against each tool's schema" not in text
    assert "It does not check them against the schema" in text


# Review finding 5: the gate moved out of the loop, so the loop's row must not claim it.
def test_the_architecture_map_row_of_the_loop_names_the_gate_it_calls():
    text = (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")
    [row] = [line for line in text.splitlines() if line.startswith("| `harness/loop.py` |")]
    assert "gates answers" not in row and "answer_gate" in row
    assert "checks" not in row.rsplit("|", 2)[1] and "answer_figures" not in row
