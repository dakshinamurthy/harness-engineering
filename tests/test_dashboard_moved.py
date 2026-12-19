"""The dashboard shows the "What moved" card in its five states, without a model (monitor T-004).

E2E-205, E2E-206, TC-231 to TC-237, TC-SEC-206, TC-SEC-207 (R-008, R-011, SR-2, N-2; D-10, D-11, D-21; SA-2,
SA-3, SA-11; plan P-2, P-5, P-6, P-8). Expected numbers come from `direct` (the metric layer's own answer) and
expected words are written out here, never taken from dashboard code. Hand-built saved files judge form only.
"""

import ast
import json
import os
import socket
from dataclasses import replace
from datetime import date
from html.parser import HTMLParser

import pytest

from harness import dashboard_moved
from harness.dashboard import OK, Dashboard, TileResult
from harness.dashboard_moved import Moved, read_moved
from harness.dashboard_page import render_page
from harness.dashboard_periods import Period
from harness.dashboard_tiles import Tile
from harness.lake import build_lake
from harness.monitor_file import save, saved_path
from harness.monitor_shape import Why
from harness.sql_runner import connect
from tests.dashboard_support import HOSTILE, MAY_14, METRICS, REPO, built_page, read_page, run_command, run_harness
from tests.monitor_support import APRIL_15, april_15_lake, month_values, monitor_project  # noqa: F401
from tests import test_dashboard_security as security
from tests.test_dashboard_security import assert_only_the_templates_markup
from tests.test_monitor_file import EXPECTED, row, saved

MARCH = Period(date(2026, 3, 1), date(2026, 3, 31), "last complete month", "March 2026", "month",
               date(2026, 2, 1), date(2026, 2, 28), "February 2026")
COMMAND = "python -m pydantic_agent monitor --as-of 2026-04-15"
NOT_FROM_THE_FILE = "Tile title of "
UNREADABLE_WORDS = "The saved rows could not be read. Run the monitor again."
STALE_WORDS = "The lake was rebuilt after these rows were saved"
LABEL = "Written by the agent"


# --- Reading the card ---

class Card(HTMLParser):
    """The card's parts by class: `parts[class]` is a list of texts, one per element; `rows[id]` the same per row."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.attributes, self.parts, self.rows, self.heads = None, {}, {}, []
        self._open = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "section" and attributes.get("id") == "moved":
            self.attributes = attributes
        if tag == "tr" and attributes.get("id"):
            self.rows[attributes["id"]] = {}
        buckets = []
        names = (attributes.get("class") or "").split() + ([tag] if tag in ("li", "code", "strong") else [])
        target = self._row() if self._row() is not None else self.parts
        for name in names:
            target.setdefault(name, []).append("")
            buckets.append((target[name], len(target[name]) - 1))
        if tag == "th" and any(opened == "thead" for opened, _ in self._open):
            self.heads.append("")
            buckets.append((self.heads, len(self.heads) - 1))
        self._open.append((tag, buckets))

    def handle_endtag(self, tag):
        while self._open:
            closed, _ = self._open.pop()
            if closed == tag:
                break

    def handle_data(self, data):
        for _, buckets in self._open:
            for bucket, index in buckets:
                bucket[index] += data

    def _row(self):
        for tag, _ in reversed(self._open):
            if tag == "tr" and self.rows:
                return self.rows[list(self.rows)[-1]]
        return None


def card_of(html: str) -> Card:
    start = html.index('<section class="moved"')
    card = Card()
    card.feed(html[start:html.index("</section>", start) + len("</section>")])
    return card


def text_of(html: str) -> str:
    return read_page(html).texts["moved"]


# --- Hand-built pages ---

def tile_result(metric: str, value=120.0, previous=100.0) -> TileResult:
    tile = Tile(key=metric, title=NOT_FROM_THE_FILE + metric, metric=metric)
    return TileResult(tile=tile, period=MARCH, status=OK, value=value, change=value - previous,
                      percent_change=100 * (value - previous) / previous)


DASHBOARD = Dashboard(as_of=APRIL_15, last_arrival=APRIL_15, curated_name="as_of=2026-04-15.duckdb",
                      results=tuple(tile_result(metric) for metric in METRICS))


def page(moved: Moved | None = None) -> str:
    if moved is None:
        return render_page(DASHBOARD, METRICS, "pydantic_agent")
    return render_page(DASHBOARD, METRICS, "pydantic_agent", moved)


def with_rows(*rows, state=dashboard_moved.ROWS, **fields) -> Moved:
    return Moved(state=state, saved=saved(rows=list(rows), **fields), period=MARCH)


def why_cell(why: Why) -> dict:
    (only,) = card_of(page(with_rows(row(why=why)))).rows.values()
    return only


def plant_file(root, record) -> None:
    path = saved_path(root, APRIL_15)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record), encoding="utf-8")


# --- The command line ---

def refusing(called: list, name: str):
    def refuse(*arguments, **named):
        called.append(name)
        raise AssertionError(f"{name} was called by dashboard")
    return refuse


@pytest.fixture
def refused(monkeypatch):
    """load_config, the model, the session and sockets refuse; returns what was called.

    No patch of `ask`: the AgentVersion objects hold the original functions, so a patch of the module's name
    would guard nothing (monitor T-005, A-4). Any `ask` reaches open_session or open_model, which refuse.
    """
    called = []
    for target in ("harness.__main__.load_config", "harness.config.load_config", "harness.app.open_session",
                   "pydantic_agent.app.open_model"):
        monkeypatch.setattr(target, refusing(called, target))
    monkeypatch.setattr("harness.monitor_why.load_config", refusing(called, "monitor load_config"))
    monkeypatch.setattr(socket, "socket", refusing(called, "socket.socket"))
    return called


@pytest.fixture
def april_project(tmp_path, april_15_lake, monkeypatch):  # noqa: F811
    folder = (tmp_path / "project").resolve()
    config_file = monitor_project(folder, april_15_lake.parent.parent)
    monkeypatch.chdir(folder)
    return config_file


def monitor(monkeypatch, config_file, capsys) -> dict:
    assert run_command(monkeypatch, "--config", config_file, "monitor", "--no-explain", "--as-of", "2026-04-15") == 0
    capsys.readouterr()
    return json.loads(saved_path(config_file.parent, APRIL_15).read_text(encoding="utf-8"))


def dashboard(monkeypatch, config_file, capsys) -> tuple:
    """Build as of 2026-04-15; returns (the page, stdout's lines, stderr)."""
    assert run_command(monkeypatch, "--config", config_file, "dashboard", "--as-of", "2026-04-15") == 0
    printed = capsys.readouterr()
    return built_page(config_file.parent, APRIL_15).read_text(encoding="utf-8"), printed.out.splitlines(), printed.err


def amount_words(value, unit: str) -> str:
    """The test's own format of an amount: currency two decimals, a rate one decimal and %, a count whole."""
    if value is None:
        return "No rows"
    if unit == "currency":
        return f"{round(value, 2):,.2f}"
    if unit == "percent":
        return f"{round(value, 1):.1f}%"
    return f"{round(value):,.0f}"


def change_words(value, previous, metric) -> tuple:
    """The test's own badge for two amounts: a rate in points, anything else in percent; better or worse."""
    change = (value or 0) - previous
    size = round(abs(change if metric.unit == "percent" else 100 * change / previous), 1)
    arrow = "▲" if change > 0 else "▼"
    unit = " points" if metric.unit == "percent" else "%"
    better = (change > 0) == (metric.good_when == "up")
    return f"{arrow} {size:.1f}{unit} · {'better' if better else 'worse'}", "good" if better else "bad"


# E2E-205 (R-008, R-011, N-2, UF-214)
def test_e2e205_the_card_shows_the_saved_rows_with_the_metric_layers_amounts(april_project, april_15_lake,
                                                                            refused, monkeypatch, capsys):
    record = monitor(monkeypatch, april_project, capsys)
    html, out, err = dashboard(monkeypatch, april_project, capsys)
    assert refused == [] and err == ""
    assert out == [str(built_page(april_project.parent, APRIL_15))]
    card = card_of(html)
    assert card.attributes["data-status"] == "rows"
    assert list(card.rows) == [f"m{number}" for number in range(1, 11)]
    con = connect(april_15_lake)
    try:
        for (row_id, cells), saved_row in zip(card.rows.items(), record["rows"]):
            metric = METRICS[saved_row["metric"]]
            months = month_values(con, APRIL_15, metric.name, saved_row["slice"])[saved_row["value_of_slice"]]
            previous, value = months["previous"]["value"], (months.get("value") or {}).get("value")
            assert cells["amount"] == [amount_words(previous, metric.unit), amount_words(value, metric.unit)], row_id
            words, tone = change_words(value, previous, metric)
            assert cells["change"] == [words] and cells["moved-change"] == [words], row_id
            assert cells[tone] == [words], row_id
            where = f"{saved_row['slice']} = {saved_row['value_of_slice']}" if saved_row["slice"] else "whole metric"
            assert cells["where"] == [where] and cells["why"] == ["Not explained yet"]
    finally:
        con.close()
    assert card.heads == ["Metric", "Where", "February 2026", "March 2026", "Change", "Why", "Tile"]


# E2E-206 (R-008, P-6, UF-215)
def test_e2e206_with_no_monitor_run_the_card_names_the_command_from_both_command_lines(tmp_path, curated_lake,
                                                                                      refused, monkeypatch, capsys):
    folder = (tmp_path / "project").resolve()
    monitor_project(folder, curated_lake[MAY_14].parent.parent)
    monkeypatch.chdir(folder)
    pages = []
    for run in (run_harness, run_command):
        assert run(monkeypatch, "dashboard", "--as-of", "2026-05-14") == 0
        assert capsys.readouterr().out.splitlines() == [str(built_page(folder, MAY_14))]
        pages.append(built_page(folder, MAY_14).read_text(encoding="utf-8"))
    assert refused == []
    for html in pages:
        card = card_of(html)
        assert card.attributes["data-status"] == "none"
        assert card.parts["code"] == ["python -m pydantic_agent monitor --as-of 2026-05-14"]
        assert card.parts["strong"] == ["No monitor run for 2026-05-14."]
        assert "moved-note" not in card.parts and not card.rows
    assert pages[0].replace("python -m harness dashboard", "python -m pydantic_agent dashboard") == pages[1]


# TC-231 (R-008, D-10, D-11)
FIVE_STATES = {
    "rows": (with_rows(row()), ["Not explained yet"]),
    "empty": (with_rows(state=dashboard_moved.EMPTY), ["Nothing moved by the threshold"]),
    "none": (Moved(), ["No monitor run for 2026-04-15.", COMMAND]),
    "unreadable": (Moved(state=dashboard_moved.UNREADABLE, reason="not JSON", period=MARCH),
                   [UNREADABLE_WORDS, COMMAND]),
    "stale": (with_rows(row(), state=dashboard_moved.STALE), [STALE_WORDS, COMMAND, "Not explained yet"]),
}


@pytest.mark.parametrize("status", FIVE_STATES)
def test_tc231_each_state_has_its_words_and_leaves_every_tile_as_it_was(status):
    moved, words = FIVE_STATES[status]
    html = page(moved)
    card = card_of(html)
    # Review CR-7: a rows button moves focus to its first row, not to the card, so the card has no tabindex.
    assert card.attributes == {"class": "moved", "id": "moved", "data-status": status, "aria-label": "What moved"}
    assert card.parts["moved-title"] == ["What moved"]
    whole = " ".join(text_of(html).split())
    for word in words:
        assert word in whole, word
    assert ("moved-table" in card.parts) == (status in ("rows", "stale"))
    assert ("moved-warning" in card.parts) == (status == "stale")
    assert read_page(html).tiles == read_page(page()).tiles


def test_tc231_the_default_is_no_file_and_the_unreadable_card_names_no_reason():
    assert card_of(page()).attributes["data-status"] == "none"
    assert "not JSON" not in text_of(page(FIVE_STATES["unreadable"][0]))


# TC-232 (R-006, SR-2, SA-11, D-21)
def test_tc232_an_explained_row_shows_its_text_its_caveats_and_the_label():
    cell = why_cell(Why(state="explained", text="Germany fell.", caveats=("Own SQL was used.", "Partial week.")))
    assert cell["why-text"] == ["Germany fell."]
    assert cell["li"] == ["Own SQL was used.", "Partial week."]
    assert cell["by"] == [LABEL]


def test_tc232_a_declined_row_says_the_agent_could_not_tell_with_the_label():
    cell = why_cell(Why(state="declined", text="No data for that.", reason_category="not_in_data"))
    assert cell["why-status"] == ["The agent could not tell. No data for that."]
    assert cell["strong"] == ["The agent could not tell."] and cell["by"] == [LABEL]


def test_tc232_a_failed_row_says_so_without_the_label():
    cell = why_cell(Why(state="failed", text="TimeoutError"))
    # Review CR-3: a fixed phrase by kind of failure; a reason the harness did not word is an unexpected error.
    assert cell["why-status"] == ["Explanation failed. Unexpected error."] and "by" not in cell


@pytest.mark.parametrize("reason, words", [("", "Not explained yet"),
                                            ("not sent", "Not explained yet: not sent")])
def test_tc232_a_row_not_explained_says_so_with_its_reason(reason, words):
    cell = why_cell(Why(text=reason))
    assert cell["why-status"] == [words] and "by" not in cell


@pytest.mark.parametrize("length, shown", [(600, "x" * 600), (601, "x" * 599 + "…")])
def test_tc232_a_text_over_600_characters_is_cut_and_marked(length, shown):
    assert why_cell(Why(state="explained", text="x" * length))["why-text"] == [shown]


def test_tc232_the_label_is_nowhere_but_under_an_explained_or_declined_text():
    rows = [row(why=Why(state=state, text="t")) for state in ("explained", "declined", "failed", "not_explained")]
    card = card_of(page(with_rows(*rows)))
    assert [cells.get("by", []) for cells in card.rows.values()] == [[LABEL], [LABEL], [], []]
    assert text_of(page(with_rows(*rows))).count(LABEL) == 2


# TC-233 (R-011, D-21, SA-3, P-5)
def badge_of_a_tile(value, previous, metric_name) -> str:
    result = replace(tile_result(metric_name, value, previous))
    html = render_page(replace(DASHBOARD, results=(result,)), METRICS, "pydantic_agent")
    (tile,) = read_page(html).tiles
    return tile["change"]


def test_tc233_change_words_come_from_the_two_amounts_not_the_files_fields(april_15_lake):
    con = connect(april_15_lake)
    try:
        rate = month_values(con, APRIL_15, "refund_rate")[""]
        germany = month_values(con, APRIL_15, "net_revenue", "country")["DE"]
    finally:
        con.close()
    false = {"change": 999.0, "percent_change": -55.5}
    cases = [("refund_rate", "", "", rate["previous"]["value"], rate["value"]["value"]),
             ("net_revenue", "country", "DE", germany["previous"]["value"], germany["value"]["value"]),
             ("net_revenue", "country", "DE", germany["previous"]["value"], None)]
    for metric_name, slice_name, value_of_slice, previous, value in cases:
        saved_row = replace(row(metric=metric_name, slice_name=slice_name, value_of_slice=value_of_slice,
                                value=value, previous_value=previous, **false), unit="count")
        cells = card_of(page(with_rows(saved_row))).rows["m1"]
        words, tone = change_words(value, previous, METRICS[metric_name])
        assert cells["change"] == [words]
        assert cells["amount"] == [amount_words(previous, METRICS[metric_name].unit),
                                   amount_words(value, METRICS[metric_name].unit)]
        assert cells["metric"] == [NOT_FROM_THE_FILE + metric_name]
        if value is not None:
            assert badge_of_a_tile(value, previous, metric_name) == words
    rate_words, _ = change_words(rate["value"]["value"], rate["previous"]["value"], METRICS["refund_rate"])
    assert rate_words.endswith(" points · worse") or rate_words.endswith(" points · better")
    assert change_words(None, 5.0, METRICS["net_revenue"])[0] == "▼ 100.0% · worse"


def test_tc233_the_tile_badge_and_the_row_badge_share_change_words():
    source = (REPO / "harness" / "dashboard_page.py").read_text(encoding="utf-8")
    card_source = (REPO / "harness" / "dashboard_moved_card.py").read_text(encoding="utf-8")
    assert "change_words(" in source and "change_words(" in card_source
    assert "better' if" not in source and "'better'" not in source


# TC-234 (D-11, P-8, UF-218)
@pytest.mark.parametrize("damage", ["time", "size"])
def test_tc234_a_rebuilt_lake_keeps_the_rows_with_a_warning_and_one_printed_line(tmp_path, monkeypatch, capsys,
                                                                               damage):
    # A lake of this test's own, so the session's lake keeps its stamp.
    curated = build_lake(tmp_path / "lake", APRIL_15)
    config_file = monitor_project((tmp_path / "project").resolve(), curated.parent.parent)
    monkeypatch.chdir(config_file.parent)
    record = monitor(monkeypatch, config_file, capsys)
    if damage == "time":
        later = record["lake"]["modified_ns"] + 10 ** 9
        os.utime(curated, ns=(later, later))
    else:
        # The size the file had when saved is not the size it has now: as the comparison sees a rebuilt file.
        record["lake"]["size"] += 1
        saved_path(config_file.parent, APRIL_15).write_text(json.dumps(record), encoding="utf-8")
    html, out, err = dashboard(monkeypatch, config_file, capsys)
    card = card_of(html)
    assert card.attributes["data-status"] == "stale" and len(card.rows) == 10 and err == ""
    assert STALE_WORDS in card.parts["moved-warning"][0] and COMMAND in card.parts["moved-warning"][0]
    assert out == [str(built_page(config_file.parent, APRIL_15)), "The saved monitor rows are older than the lake"]


def test_tc234_the_same_lake_is_not_stale(april_project, monkeypatch, capsys):
    monitor(monkeypatch, april_project, capsys)
    html, out, _ = dashboard(monkeypatch, april_project, capsys)
    assert card_of(html).attributes["data-status"] == "rows" and len(out) == 1


def test_tc234_an_unreadable_file_prints_its_reason_and_no_file_prints_only_the_path(april_project, monkeypatch,
                                                                                   capsys):
    html, out, err = dashboard(monkeypatch, april_project, capsys)
    assert card_of(html).attributes["data-status"] == "none" and out == [str(built_page(april_project.parent,
                                                                                        APRIL_15))]
    path = saved_path(april_project.parent, APRIL_15)
    path.parent.mkdir()
    path.write_text("{not json", encoding="utf-8")
    html, out, err = dashboard(monkeypatch, april_project, capsys)
    assert card_of(html).attributes["data-status"] == "unreadable" and err == ""
    assert out == [str(built_page(april_project.parent, APRIL_15)), "The saved monitor rows could not be read: not JSON"]


# TC-235 (R-008, SR-2, SA-11, D-6)
def notes(moved: Moved) -> list:
    return [" ".join(note.split()) for note in card_of(page(moved)).parts["moved-note"]]


def test_tc235_the_rule_note_uses_the_saved_settings_and_counts():
    settings = {"threshold_percent": 12.5, "threshold_points": 2, "min_share_percent": 7, "rows_per_metric": 2,
                "max_rows": 9, "explain_rows": 4}
    rule, _, _ = notes(with_rows(row(), row(), settings=settings, candidates=37))
    for words in ("12.5%", "2 points", "7%", "at most 2 rows per metric", "2 of 37 that passed are shown",
                  "February 2026", "March 2026"):
        assert words in rule, words
    assert "new value" not in rule


# Review CR-9: the words say what the count holds.
@pytest.mark.parametrize("count, words", [(1, "1 value with nothing, or zero, the month before was left out"),
                                          (2, "2 values with nothing, or zero, the month before were left out")])
def test_tc235_new_values_left_out_are_counted_in_the_singular_and_plural(count, words):
    rule = notes(with_rows(row(), new_values_left_out=count))[0]
    assert words in rule


def test_tc235_with_rows_explained_the_note_names_the_agent_profile_and_model_and_what_was_checked():
    rows = [row(why=Why(state="explained", text="t")) for _ in range(5)]
    _, who, when = notes(with_rows(*rows, model={"name": "claude", "model": "claude-opus-5-5"}))
    for words in ("pydantic_agent", "claude", "claude-opus-5-5", "figures were checked against the queries",
                  "reasoning was not", "whole in the saved file"):
        assert words in who, words
    assert "2026-12-19 10:15:00" in when and COMMAND in when


def test_tc235_with_nothing_explained_the_note_says_no_row_was_sent():
    _, who, _ = notes(with_rows(row()))
    assert "No row was sent to the agent" in who and "claude" not in who


# TC-236 (P-6, UF-215)
@pytest.mark.parametrize("moved", [None, FIVE_STATES["rows"][0]])
def test_tc236_the_card_sits_between_the_panel_and_the_grid_and_is_no_tile(moved):
    html = page(moved)
    assert html.index('id="configure"') < html.index('<section class="moved"') < html.index('<div class="grid">')
    # The design's rejected `class="card moved"`; a moved tile's own "card moved-tile" (T-005) is a tile.
    assert 'class="card moved"' not in html
    # P-6: tabindex="-1" only where a control points (T-005); with no rows button on the page there is none.
    if 'class="rows"' not in html:
        assert 'tabindex="-1"' not in html
    built = read_page(html)
    assert built.tiles == read_page(page()).tiles
    assert built.texts["built"] == read_page(page()).texts["built"]


# TC-237 (design "Architecture changes", P-4)
def test_tc237_the_architecture_map_has_both_new_modules_and_the_page_row_names_them():
    rows = (REPO / "docs" / "architecture.md").read_text(encoding="utf-8").splitlines()
    names = [line.split("|")[1].strip() for line in rows if line.startswith("| `harness/dashboard")]
    page_row = "`harness/dashboard_page.py` (with `dashboard_page.css`, `dashboard_page.js`)"
    assert names.index("`harness/dashboard_moved.py`") < names.index(page_row)
    assert names.index("`harness/dashboard_moved_card.py`") < names.index(page_row)
    for module in ("dashboard_moved", "dashboard_moved_card"):
        (line,) = [line for line in rows if line.startswith(f"| `harness/{module}.py`")]
        imported = imports_of(module)
        assert [name.strip() for name in line.rstrip("|").rsplit("|", 1)[1].split(",")] == imported, module


def imports_of(module: str) -> list:
    tree = ast.parse((REPO / "harness" / f"{module}.py").read_text(encoding="utf-8"))
    found = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module.startswith("harness."):
            found.append(node.module.split(".", 1)[1])
    return found


# TC-SEC-206 (F-2, F-3, SA-2, SA-3; GD-311)
def hostile_record(text: str) -> dict:
    why = Why(state="explained", text=text, caveats=(text,))
    rows = [row(slice_name="country", value_of_slice=text[:80], why=why),
            row(why=Why(state="declined", text=text)), row(why=Why(state="failed", text=text)),
            row(why=Why(text=text))]
    return json.loads(json.dumps(dashboard_moved_record(rows)))


def dashboard_moved_record(rows) -> dict:
    from harness.monitor_shape import as_record
    return as_record(saved(rows=rows))


@pytest.mark.parametrize("text", HOSTILE)
def test_tc_sec206_hostile_text_in_a_saved_file_is_shown_as_text(tmp_path, text, monkeypatch):
    plant_file(tmp_path, hostile_record(text))
    moved = read_moved(tmp_path, tmp_path / "missing.duckdb", APRIL_15, METRICS)
    html = page(moved)
    assert moved.state in (dashboard_moved.ROWS, dashboard_moved.STALE)
    # test-plan TC-SEC-206: the allow-list plus the two pointers of T-005 and the headers' scope (review CR-7).
    monkeypatch.setattr(security, "ALLOWED_ATTRIBUTES",
                        security.ALLOWED_ATTRIBUTES | {"data-tile", "data-rows", "scope"})
    assert_only_the_templates_markup(html)
    card = card_of(html)
    assert card.rows["m1"]["where"] == [f"country = {text[:80]}"]
    assert card.rows["m1"]["why-text"] == [text] and card.rows["m1"]["li"] == [text]
    assert card.rows["m4"]["why-status"] == [f"Not explained yet: {text}"]
    assert_no_link_or_style(html)


@pytest.mark.parametrize("text", HOSTILE)
def test_tc_sec206_a_hostile_model_name_makes_the_file_unreadable_and_is_not_shown(tmp_path, text):
    record = dashboard_moved_record([row()])
    record["model"] = {"name": text, "model": text}
    plant_file(tmp_path, record)
    moved = read_moved(tmp_path, tmp_path / "missing.duckdb", APRIL_15, METRICS)
    html = page(moved)
    assert moved.state == dashboard_moved.UNREADABLE and text not in html
    assert_only_the_templates_markup(html)


def assert_no_link_or_style(html: str) -> None:
    built = read_page(html)
    assert "a" not in built.tags
    assert not {"href", "title", "style"} & built.attribute_names
    assert not [name for name in built.attribute_names if name.startswith("on")]


# TC-SEC-207 (N-2, SA-3; LLM08)
def test_tc_sec207_a_file_with_five_explained_rows_is_shown_with_nothing_refused_called(april_project, refused,
                                                                                       monkeypatch, capsys):
    record = monitor(monkeypatch, april_project, capsys)
    for saved_row in record["rows"][:5]:
        saved_row["why"] = {"state": "explained", "text": "Because.", "reason_category": "",
                            "trace": "runs/x.jsonl", "caveats": []}
    record["model"] = {"name": "claude", "model": "claude-opus-5-5"}
    saved_path(april_project.parent, APRIL_15).write_text(json.dumps(record), encoding="utf-8")
    html, out, err = dashboard(monkeypatch, april_project, capsys)
    assert refused == [] and err == "" and len(out) == 1
    card = card_of(html)
    assert [cells["why-text"] for cells in list(card.rows.values())[:5]] == [["Because."]] * 5
    assert "runs/x.jsonl" not in html


@pytest.mark.parametrize("module", ["dashboard_moved", "dashboard_moved_card", "monitor_file", "monitor_shape"])
def test_tc_sec207_the_card_and_its_reader_import_nothing_of_the_agent(module):
    tree = ast.parse((REPO / "harness" / f"{module}.py").read_text(encoding="utf-8"))
    imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
    imported |= {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
    for name in imported:
        parts = (name or "").split(".")
        assert not (parts[0] == "harness" and len(parts) > 1 and parts[1] in ("app", "loop", "tools", "models")), name
        assert parts[0] not in ("pydantic_agent", "pydantic_ai", "socket", "urllib", "http"), name


def test_saving_through_monitor_file_reads_back_into_the_card(tmp_path):
    save(tmp_path, saved(), EXPECTED)
    moved = read_moved(tmp_path, tmp_path / "missing.duckdb", APRIL_15, METRICS)
    assert moved.state in (dashboard_moved.ROWS, dashboard_moved.STALE) and len(moved.saved.rows) == 2
