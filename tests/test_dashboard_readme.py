"""The README's Dashboard section, the architecture map and the command's docstring (dashboard-tile T-005).

TC-086, TC-087 and the README half of TC-SEC-09 (R-013, DA-1, SA-8, design "Architecture changes").
"""

from pathlib import Path

import pytest

import harness.__main__
from harness.dashboard_tiles import KEYS, PERIOD_NAMES

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## Dashboard"
# chart-output E-5: the two modules the charts add. monitor E-7: the two modules of the What moved card.
DASHBOARD_MODULES = ("dashboard_tiles", "dashboard_periods", "dashboard", "dashboard_page", "dashboard_dialogs",
                     "dashboard_panel", "dashboard_trends", "dashboard_charts", "dashboard_moved",
                     "dashboard_moved_card")


@pytest.fixture(scope="module")
def section() -> str:
    """The Dashboard section: from its heading to the next heading of the same level."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.count(HEADING + "\n") == 1
    return readme.split(HEADING + "\n", 1)[1].split("\n## ", 1)[0]


@pytest.fixture(scope="module")
def architecture() -> str:
    return (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")


# TC-086
def test_the_readme_says_how_to_build_the_dashboard(section):
    assert "python -m pydantic_agent dashboard --as-of 2026-05-14" in section
    assert "python -m pydantic_agent dashboard [--as-of DATE]" in section
    assert "dashboards/as_of=DATE.html" in section
    assert "no model" in section and "no key" in section


# TC-086
def test_the_readme_names_dashboard_toml_its_keys_and_its_periods(section):
    assert "`dashboard.toml`" in section and "[[tile]]" in section
    assert KEYS == ("metric", "title", "where", "period", "from", "to", "enabled")
    for key in KEYS:
        assert f"`{key}`" in section, key
    assert len(PERIOD_NAMES) == 4
    for period in PERIOD_NAMES:
        assert f"`{period}`" in section, period


# TC-086, PA-1, D-11
def test_the_readme_says_what_happens_to_an_invalid_entry_and_how_to_keep_a_switch(section):
    assert "is ignored" in section and "prints one line" in section
    assert "Configure tiles" in section and "paste" in section
    assert "exit code 2" in section


# TC-SEC-09
def test_the_readme_says_hidden_tiles_are_still_in_the_file(section):
    assert "Hidden tiles are still in the file" in section


# TC-087
@pytest.mark.parametrize("module", DASHBOARD_MODULES)
def test_the_architecture_map_has_a_row_for_each_dashboard_module(architecture, module):
    (row,) = [line for line in architecture.splitlines() if line.startswith(f"| `harness/{module}.py`")]
    may_depend_on = row.rstrip("|").rsplit("|", 1)[1]
    assert may_depend_on.strip() not in ("", "—")
    for forbidden in ("loop", "tools", "app", "models", "pydantic_agent"):
        assert forbidden not in may_depend_on.replace(",", " ").split(), forbidden


# TC-087
def test_the_architecture_map_names_the_command_and_the_two_stores(architecture):
    (row,) = [line for line in architecture.splitlines() if line.startswith("| `harness/__main__.py` |")]
    assert "dashboard" in row.split("|")[2]
    stores = architecture.split("## Data stores", 1)[1].split("\n## ", 1)[0]
    assert "- `dashboard.toml`" in stores and "- `dashboards/`" in stores


# TC-087
def test_the_commands_docstring_names_the_dashboard():
    assert "dashboard [--as-of DATE]" in harness.__main__.__doc__


# Review CR-13 (SA-5): the README gives both rules for a title
def test_the_readme_says_a_title_holds_printable_characters_and_at_most_80(section):
    (row,) = [line for line in section.splitlines() if line.startswith("| `title` |")]
    assert "printable characters" in row and "at most 80" in row


# Review CR-12 (DA-1): the decision record names the documented command
def test_the_decision_record_names_the_pydantic_agent_command():
    (record,) = (ROOT / "docs" / "adr").glob("0005-*.md")
    decision = record.read_text(encoding="utf-8").split("## Decision", 1)[1].split("## Why", 1)[0]
    assert "`python -m pydantic_agent dashboard`" in decision
    assert "python -m harness dashboard" not in decision
