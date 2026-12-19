"""The README's Monitor section, the architecture map and the boundary the monitor keeps (monitor T-007).

TC-265, TC-266, TC-267. What a module imports is read from its syntax tree, never typed from memory.
"""

import ast
from pathlib import Path

import pytest

from harness.monitor_settings import RANGES, MonitorSettings
from harness.monitor_golden import MOST_CASES

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## Monitor"
NEW_MODULES = ("monitor_settings", "monitor_shape", "monitor_rows", "monitor_file", "monitor_why", "monitor_golden",
               "monitor", "dashboard_moved", "dashboard_moved_card")
# N-1: the agent's own modules, which no monitor module may change.
AGENT_MODULES = ("loop", "tools", "answer_gate", "answer_figures", "checks")


@pytest.fixture(scope="module")
def readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def section(readme) -> str:
    assert readme.count(HEADING + "\n") == 1
    return readme.split(HEADING + "\n", 1)[1].split("\n## ", 1)[0]


@pytest.fixture(scope="module")
def architecture() -> str:
    return (ROOT / "docs" / "architecture.md").read_text(encoding="utf-8")


def imports_of(module: str) -> set:
    """The `harness` modules a file imports, from its syntax tree."""
    tree = ast.parse((ROOT / "harness" / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "harness":
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("harness."):
            found.add(node.module.split(".")[1])
    return found


# TC-265 (R-014, SC-004, SC-005)
def test_tc265_the_monitor_section_names_the_commands_the_file_and_the_cap(section):
    for command in ("python -m pydantic_agent monitor --as-of DATE", "--no-explain", "--golden FILE"):
        assert command in section, command
    assert "monitor/as_of=DATE.json" in section
    assert "five agent runs" in section and "most model calls" in section
    assert f"at most {MOST_CASES} cases" in section and "evals/results/" in section
    assert "python -m harness" in section and "explains no row" in section


def test_tc265_the_monitor_section_lists_every_setting_with_its_default_and_range(section):
    defaults = MonitorSettings()
    for key, (low, high) in RANGES.items():
        (line,) = [line for line in section.splitlines() if line.startswith(f"| `{key}` |")]
        assert f"| {getattr(defaults, key)} |" in line and f"| {low} to {high} |" in line, key


def test_tc265_the_monitor_section_says_what_leaves_the_machine_and_what_is_checked(section):
    assert "by weight" in section and "vanished" in section and "new" in section
    assert "hosted profile" in section and "questions and the query results leave the machine" in section
    assert "figures were checked" in section and "reasoning was not" in section


def test_tc265_the_dashboard_section_has_what_moved(readme):
    dashboard = readme.split("## Dashboard\n", 1)[1].split("\n## ", 1)[0]
    assert "### What moved" in dashboard


# TC-266 (design "Architecture changes")
@pytest.mark.parametrize("module", NEW_MODULES)
def test_tc266_each_new_module_has_a_row_naming_what_it_really_imports(architecture, module):
    (row,) = [line for line in architecture.splitlines() if line.startswith(f"| `harness/{module}.py`")]
    listed = row.rstrip("|").rsplit("|", 1)[1].strip()
    names = set() if listed == "—" else {name.strip() for name in listed.split(",")}
    assert names == imports_of(module), module


def test_tc266_the_map_names_the_command_the_script_the_stores_and_the_boundary(architecture):
    rows = architecture.splitlines()
    (main,) = [line for line in rows if line.startswith("| `harness/__main__.py` |")]
    assert "monitor" in main.split("|")[2]
    (moved,) = [line for line in rows if line.startswith("| `harness/dashboard_moved.py`")]
    assert "`dashboard_moved.js`" in moved
    (file_row,) = [line for line in rows if line.startswith("| `harness/monitor_file.py`")]
    assert "reads" in file_row.split("|")[2]
    stores = architecture.split("## Data stores", 1)[1].split("\n## ", 1)[0]
    assert "- `monitor/`" in stores and "`[monitor]`" in stores
    (results,) = [line for line in stores.splitlines() if line.startswith("- `evals/results/`")]
    assert "golden run" in results
    boundaries = architecture.split("## Boundaries", 1)[1]
    assert "only `monitor_why` and `monitor_golden` can reach a model" in boundaries
    assert "only through `monitor_file`" in boundaries
    for number in ("0007", "0008"):
        assert list((ROOT / "docs" / "adr").glob(f"{number}-*.md")), number


# TC-267 (N-1, MA-2)
@pytest.mark.parametrize("path", sorted((ROOT / "harness").glob("monitor*.py"))
                         + sorted((ROOT / "harness").glob("dashboard_moved*.py")), ids=lambda path: path.name)
def test_tc267_no_monitor_module_changes_the_agent(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in {f"harness.{name}" for name in AGENT_MODULES}:
            assert [alias.name for alias in node.names] == ["CANNOT_ANSWER"], path.name
        if isinstance(node, ast.ImportFrom) and node.module == "harness":
            assert not set(alias.name for alias in node.names) & set(AGENT_MODULES), path.name
        if isinstance(node, ast.Import):
            assert not any(alias.name.split(".")[-1] in AGENT_MODULES for alias in node.names), path.name
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            assert not any(isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                           and target.value.id in AGENT_MODULES for target in targets), path.name
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "setattr", path.name


def test_tc267_the_pydantic_agent_is_the_one_version_that_explains_rows():
    from harness.app import HARNESS
    from pydantic_agent import app
    assert app.PYDANTIC_AGENT.name == "pydantic_agent" and app.PYDANTIC_AGENT.ask is app.ask
    assert app.PYDANTIC_AGENT.explains_rows is True and HARNESS.explains_rows is False
