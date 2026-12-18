"""The Configure panel, the lines to paste, the info icon and the full page at both dates (dashboard-tile T-005).

E2E-010, TC-080 to TC-085, TC-088, TC-SEC-02b, TC-SEC-09. Expected numbers come from a direct run_metric call
(tests.dashboard_support.direct); expected words are written out here from the spec (R-007, A-3) and the design
(D-4, D-11, SA-8, PA-1). What the script does on the open page is checked by hand at verify (M-05, M-07, M-08).
"""

import json
import re
import tomllib
from pathlib import Path

import pytest

import harness.dashboard_panel
from harness.dashboard import Dashboard, TileResult
from harness.dashboard_page import render_page
from harness.dashboard_tiles import Tile, load_tiles
from harness.metrics import load_metrics
from harness.sql_runner import connect
from tests.dashboard_support import (APRIL_30, HOSTILE, MAY_14, METRICS, PROJECT_METRICS, REPO, UNSET_KEY, built_page,
                                     dashboard_project, direct_row, read_controls, read_dialogs, read_page,
                                     run_command)
from tests.test_dashboard_security import assert_only_the_templates_markup

SCRIPT = (REPO / "harness" / "dashboard_page.js").read_text(encoding="utf-8")
EMEA = '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\nwhere = { region = "EMEA" }\n'
QUARTER = '[[tile]]\nmetric = "average_order_value"\nperiod = "last_complete_quarter"\n'
MONTH_TO_DATE = ('[[tile]]\nmetric = "completed_orders"\ntitle = "Completed orders, month to date"\n'
                 'period = "month_to_date"\n')
QUARTER_TO_DATE = ('[[tile]]\nmetric = "active_customers"\ntitle = "Active customers, quarter to date"\n'
                   'period = "quarter_to_date"\n')
TYPO = '[[tile]]\nmetric = "unit_sold"\n'
GROSS_OFF = '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n'
# E2E-010: the sample file that mirrors the prototype, typo entry included.
SAMPLE = EMEA + QUARTER + MONTH_TO_DATE + QUARTER_TO_DATE + TYPO
HIDDEN_NOTE = "Hidden tiles are still in this file"
PASTE_NOTE = "The lines below leave ignored entries out"
MONTHLY = {"from": "2026-04-01", "to": "2026-04-30", "every": "month", "compare": "previous"}
# The request behind each tile of SAMPLE that is not a plain automatic one, by title and as-of date.
OWN_REQUESTS = {
    "Net revenue, EMEA": lambda day: {"metric": "net_revenue", "where": {"region": "EMEA"}, **MONTHLY},
    "Average order value": lambda day: {"metric": "average_order_value", "from": "2026-01-01", "to": "2026-03-31",
                                        "every": "quarter", "compare": "previous"},
    "Completed orders, month to date": lambda day: {"metric": "completed_orders", "from": day.replace(day=1).isoformat(),
                                                    "to": day.isoformat()},
    "Active customers, quarter to date": lambda day: {"metric": "active_customers", "from": "2026-04-01",
                                                      "to": day.isoformat()},
}


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


def build(monkeypatch, capsys, project, tiles_text: str = "", day=MAY_14):
    """Build the page; returns (its text, stdout's lines, stderr's lines)."""
    if tiles_text:
        (project / "dashboard.toml").write_text(tiles_text, encoding="utf-8")
    assert run_command(monkeypatch, "dashboard", "--as-of", day.isoformat()) == 0
    printed = capsys.readouterr()
    return built_page(project, day).read_text(encoding="utf-8"), printed.out.splitlines(), printed.err.splitlines()


def switches(html: str) -> list:
    """Every Show switch of the panel, in the panel's order: its attributes plus `title` and `source`."""
    controls = read_controls(html)
    found = [box for box in controls.inputs if box.get("type") == "checkbox"]
    for box in found:
        assert controls.labels[box["id"]].startswith("Show "), box
        box["title"] = controls.labels[box["id"]].removeprefix("Show ")
        box["source"] = controls.sources[box["id"]].strip()
    return found


def lines_as_built(html: str) -> str:
    """What the paste block must hold for the switches as they stand: each switch's prepared lines, joined."""
    chosen = [box["data-lines-on" if "checked" in box else "data-lines-off"] for box in switches(html)]
    return "\n\n".join(lines for lines in chosen if lines)


def formatted(value, unit: str) -> str:
    """R-005, written out here: currency two decimals, percent one decimal and "%", count whole."""
    return {"currency": f"{value:,.2f}", "percent": f"{value:.1f}%"}.get(unit, f"{value:,.0f}")


def tile_fields(tile: Tile) -> tuple:
    return (tile.title, tile.metric, tile.where, tile.period, tile.start, tile.end, tile.enabled)


# E2E-010
@pytest.mark.parametrize("day, problem_lines", [(MAY_14, ["1 tile has a problem"]), (APRIL_30, [])])
def test_the_sample_file_builds_at_both_dates(monkeypatch, capsys, project, day, problem_lines):
    html, out, err = build(monkeypatch, capsys, project, SAMPLE, day)
    assert out == [str(built_page(project, day)), *problem_lines]
    assert len(err) == 1 and err[0].startswith("pydantic_agent: dashboard.toml entry 5 ignored: ")
    page = read_page(html)
    assert len(page.tiles) == 14 and not any(tile["hidden"] for tile in page.tiles)
    assert page.texts["ignored"] == "1 entry in dashboard.toml was ignored"
    assert "ignored" in read_controls(html).inside_config
    by_title = {tile["title"]: tile for tile in page.tiles}
    assert "no comparison" in by_title["Average order value"]["change"] and "rank" not in by_title["Average order value"]
    month, quarter = by_title["Completed orders, month to date"], by_title["Active customers, quarter to date"]
    if day == MAY_14:
        assert month["status"] == "refused" and "value" not in month
        assert quarter["status"] == "incomplete" and "rank" not in quarter and quarter["value"].strip()
    else:
        assert month["status"] == "ok" and month["value"].strip() and month["rank"].startswith("#")


# TC-088
@pytest.mark.parametrize("day", [MAY_14, APRIL_30])
def test_every_tile_of_the_sample_page_shows_the_metric_layers_number(monkeypatch, capsys, project, curated_lake, day):
    html, _, _ = build(monkeypatch, capsys, project, SAMPLE, day)
    page, dialogs = read_page(html), read_dialogs(html)
    assert f"As of {day.isoformat()}" in page.texts["built"]
    con = connect(curated_lake[day])
    try:
        with_value = [tile for tile in page.tiles if "value" in tile]
        assert len(with_value) == (13 if day == MAY_14 else 14)
        for tile in with_value:
            title = tile["title"]
            request = (OWN_REQUESTS[title](day) if title in OWN_REQUESTS
                       else {"metric": title.lower().replace(" ", "_"), **MONTHLY})
            value = direct_row(con, request, day)["value"]
            assert tile["value"] == formatted(value, METRICS[request["metric"]].unit), title
            # BA-10: the pop-up's rows show a decimal value rounded to 2 places.
            row = dialogs[f"{tile['id']}-query"]["tables"][0]["rows"][0]
            assert (str(round(value, 2)) if type(value) is float else str(value)) in row, title
    finally:
        con.close()


# TC-080
def test_the_panel_has_a_switch_for_every_tile_and_says_what_was_ignored(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, EMEA + GROSS_OFF + TYPO)
    page, controls = read_page(html), read_controls(html)
    assert len(page.tiles) == 12
    (toggle,) = [button for button in controls.buttons if button.get("id") == "configure"]
    assert toggle["aria-expanded"] == "false" and toggle["text"] == "Configure tiles" and toggle["type"] == "button"
    (panel,) = [attributes for tag, attributes in page.elements if attributes.get("id") == "config"]
    assert "hidden" in panel
    found = switches(html)
    assert sorted(box["id"] for box in found) == sorted(f"{tile['id']}-show" for tile in page.tiles)
    by_id = {tile["id"]: tile for tile in page.tiles}
    for box in found:
        tile = by_id[box["aria-controls"]]
        assert box["id"] == f"{tile['id']}-show" and box["title"] == tile["title"]
        assert ("checked" in box) == (not tile["hidden"])
        assert box["source"] == ("automatic" if box["title"] not in ("Net revenue, EMEA", "Gross revenue")
                                 else "dashboard.toml")
    # The panel lists the tiles as configured: metrics.toml order, then the file's extra tiles.
    assert [box["title"] for box in found] == [name.replace("_", " ").capitalize() for name in METRICS] + [
        "Net revenue, EMEA"]
    assert [box["title"] for box in found if "checked" not in box] == ["Gross revenue"]
    # PA-1: the ignored entry is counted inside the panel and has no switch.
    assert "ignored" in controls.inside_config and "paste" in controls.inside_config
    assert page.texts["ignored"] == "1 entry in dashboard.toml was ignored"
    assert PASTE_NOTE in page.texts["config"] and "unit_sold" not in html
    assert "10 of 11 tiles shown" not in page.texts["built"] and "11 of 12 tiles shown" in page.texts["built"]


# TC-080: with nothing ignored the panel says nothing about ignored entries
def test_the_panel_of_a_page_without_ignored_entries(monkeypatch, capsys, project):
    html, _, err = build(monkeypatch, capsys, project)
    page = read_page(html)
    assert err == [] and "ignored" not in html and len(switches(html)) == 11
    assert all("checked" in box and box["source"] == "automatic" for box in switches(html))
    assert HIDDEN_NOTE in page.texts["config"]


# TC-SEC-09
def test_the_panel_says_hidden_tiles_are_still_in_the_file(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, GROSS_OFF)
    page = read_page(html)
    assert HIDDEN_NOTE in page.texts["config"]
    (gross,) = [tile for tile in page.tiles if tile["hidden"]]
    assert gross["title"] == "Gross revenue" and gross["value"].strip(), "the hidden tile's number is in the file"


# TC-081
def test_the_paste_block_is_empty_of_entries_when_no_tile_is_changed(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project)
    page = read_page(html)
    assert "[[tile]]" not in page.texts["paste"]
    assert tomllib.loads(page.texts["paste"]) == {}, "what is shown instead is a TOML comment"
    (paste,) = [attributes for tag, attributes in page.elements if attributes.get("id") == "paste"]
    assert page.texts["paste"] == paste["data-empty"] and lines_as_built(html) == ""
    (net,) = [box for box in switches(html) if box["title"] == "Net revenue"]
    assert net["data-lines-on"] == ""
    assert net["data-lines-off"] == '[[tile]]\nmetric = "net_revenue"\nenabled = false'


# TC-081
def test_the_paste_block_holds_the_entry_of_a_tile_that_is_off_and_of_an_extra_tile(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, GROSS_OFF + EMEA)
    page = read_page(html)
    assert page.texts["paste"] == lines_as_built(html) == (
        '[[tile]]\nmetric = "gross_revenue"\nenabled = false\n\n'
        '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\nwhere = { region = "EMEA" }')
    by_title = {box["title"]: box for box in switches(html)}
    # Switched back on, gross revenue needs no entry: it is the automatic tile again.
    assert by_title["Gross revenue"]["data-lines-on"] == ""
    emea = by_title["Net revenue, EMEA"]
    assert emea["data-lines-on"] == ('[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\n'
                                     'where = { region = "EMEA" }')
    assert emea["data-lines-off"] == emea["data-lines-on"] + "\nenabled = false"


# TC-081, PA-1: the paste lines leave an ignored entry out
def test_the_paste_block_leaves_an_ignored_entry_out(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, TYPO + EMEA + '[[tile]]\nmetric = "net_revenue"\nbogus = 1\n')
    paste = read_page(html).texts["paste"]
    assert paste.count("[[tile]]") == 1 and "unit_sold" not in paste and "bogus" not in paste


# TC-082
def test_the_prepared_lines_load_back_to_the_same_tiles(monkeypatch, capsys, project, tmp_path):
    awkward = 'Quote " and \\ slash, <b>'
    text = (EMEA + QUARTER + GROSS_OFF
            + '[[tile]]\nmetric = "net_revenue"\ntitle = "March"\nfrom = "2026-03-01"\nto = "2026-03-31"\n'
            + f'[[tile]]\nmetric = "completed_orders"\ntitle = {json.dumps(awkward)}\n'
              'where = { region = ["EMEA"], channel = "wholesale" }\nperiod = "last_complete_quarter"\nenabled = false\n')
    html, _, err = build(monkeypatch, capsys, project, text)
    assert err == []
    built_tiles = load_tiles(project / "dashboard.toml", METRICS)
    assert len(built_tiles) == 14 and awkward in [tile.title for tile in built_tiles]
    pasted = tmp_path / "pasted.toml"
    pasted.write_text(lines_as_built(html), encoding="utf-8")
    assert len(tomllib.loads(pasted.read_text(encoding="utf-8"))["tile"]) == 5
    assert [tile_fields(tile) for tile in load_tiles(pasted, METRICS)] == [tile_fields(tile) for tile in built_tiles]
    assert read_page(html).texts["paste"] == lines_as_built(html)
    # Every switch off: every tile is in the file, disabled.
    pasted.write_text("\n\n".join(box["data-lines-off"] for box in switches(html)), encoding="utf-8")
    off = load_tiles(pasted, METRICS)
    assert len(tomllib.loads(pasted.read_text(encoding="utf-8"))["tile"]) == 14
    assert [tile.title for tile in off] == [tile.title for tile in built_tiles]
    assert not any(tile.enabled or tile.problem for tile in off)
    # Every switch on: only the entries that change or add a tile are left.
    pasted.write_text("\n\n".join(box["data-lines-on"] for box in switches(html) if box["data-lines-on"]),
                      encoding="utf-8")
    assert all(tile.enabled for tile in load_tiles(pasted, METRICS))
    assert len(tomllib.loads(pasted.read_text(encoding="utf-8"))["tile"]) == 4


# TC-083
def test_every_tile_has_an_info_button_with_its_metrics_description(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, SAMPLE)
    page, controls = read_page(html), read_controls(html)
    info = [button for button in controls.buttons if "info" in button.get("class", "").split()]
    assert len(info) == len(page.tiles) == 14
    metric_of = {"Net revenue, EMEA": "net_revenue", "Completed orders, month to date": "completed_orders",
                 "Active customers, quarter to date": "active_customers"}
    for tile, button in zip(page.tiles, info):
        title = tile["title"]
        metric = METRICS[metric_of.get(title, title.lower().replace(" ", "_"))]
        assert button["aria-label"] == f"Definition of {title}" and button["type"] == "button"
        assert button["aria-describedby"] == "definition" and button["data-definition"] == metric.description
        assert button["text"] == "", "the icon is a drawing; the button's name is its aria-label"
    tooltips = [attributes for _, attributes in page.elements if attributes.get("role") == "tooltip"]
    assert len(tooltips) == 1 and tooltips[0]["id"] == "definition" and "hidden" in tooltips[0]
    assert page.texts.get("definition", "") == ""
    # The button sits in the title band, beside the heading and outside it.
    assert re.search(r'<div class="band"><h2 class="title" id="t1-title">[^<]*</h2><button class="info"', html)
    # chart-output E-3: a chart is an SVG too and is not an icon; the count of 14 icons stays.
    icons = [attributes for tag, attributes in page.elements
             if tag == "svg" and "chart" not in (attributes.get("class") or "").split()]
    assert len(icons) == 14 and all(icon.get("aria-hidden") == "true" for icon in icons)


# TC-SEC-02b
def test_hostile_descriptions_and_titles_stay_text_in_the_tooltip_and_the_prepared_lines(monkeypatch, capsys, project):
    metrics_text = PROJECT_METRICS.read_text(encoding="utf-8")
    descriptions = re.findall(r'^description = "(.*)"$', metrics_text, flags=re.MULTILINE)
    assert len(descriptions) == 11
    for description, hostile in zip(descriptions, HOSTILE):
        metrics_text = metrics_text.replace(f'description = "{description}"', f"description = {json.dumps(hostile)}")
    (project / "metrics.toml").write_text(metrics_text, encoding="utf-8")
    hostile_metrics = load_metrics(project / "metrics.toml")
    assert [metric.description for metric in hostile_metrics.values()][:len(HOSTILE)] == HOSTILE
    entries = "".join(f'[[tile]]\nmetric = "net_revenue"\ntitle = {json.dumps(title)}\nenabled = false\n'
                      for title in HOSTILE)
    html, _, err = build(monkeypatch, capsys, project, entries)
    assert err == []
    assert_only_the_templates_markup(html)
    controls = read_controls(html)
    definitions = [button["data-definition"] for button in controls.buttons if "info" in button.get("class", "").split()]
    assert len(definitions) == 11 + len(HOSTILE) and set(HOSTILE) <= set(definitions)
    labels = [button.get("aria-label") for button in controls.buttons]
    hostile_switches = [box for box in switches(html) if box["title"] in HOSTILE]
    assert [box["title"] for box in hostile_switches] == HOSTILE
    for box in hostile_switches:
        assert f"Definition of {box['title']}" in labels
        for lines in (box["data-lines-on"], box["data-lines-off"]):
            (entry,) = tomllib.loads(lines)["tile"]
            assert entry["title"] == box["title"] and entry["metric"] == "net_revenue"
    assert [entry["title"] for entry in tomllib.loads(read_page(html).texts["paste"])["tile"]] == HOSTILE


# TC-SEC-02b: a where value is written as a TOML string too
def test_a_where_value_and_a_title_with_awkward_characters_are_written_as_toml_strings():
    title = 'A "quoted" \\ title with a tab\there'
    tile = Tile(key="entry 1", title=title, metric="net_revenue", where={"region": 'E"M\\EA', "channel": ["a", "b\n"]},
                source="dashboard.toml", position=1)
    dashboard = Dashboard(as_of=MAY_14, last_arrival=APRIL_30, curated_name="as_of=2026-05-14.duckdb",
                          results=(TileResult(tile=tile, period=None, status="failed", message="ValueError"),))
    html = render_page(dashboard, METRICS, "pydantic_agent")
    (box,) = switches(html)
    assert tomllib.loads(box["data-lines-on"]) == {"tile": [{
        "metric": "net_revenue", "title": title, "where": {"region": 'E"M\\EA', "channel": ["a", "b\n"]}}]}
    assert tomllib.loads(box["data-lines-off"])["tile"][0]["enabled"] is False


# TC-084
def test_every_control_has_a_name_and_better_and_worse_are_words(monkeypatch, capsys, project):
    html, _, _ = build(monkeypatch, capsys, project, SAMPLE + GROSS_OFF)
    page, controls = read_page(html), read_controls(html)
    assert ("html", {"lang": "en"}) in page.elements
    assert ("meta", {"name": "viewport", "content": "width=device-width, initial-scale=1"}) in page.elements
    # chart-output E-3: each drawn trend adds Trend, Copy query and Close. 13 of the 14 tiles have a line: the
    # month-to-date tile is refused as of 2026-05-14 (nothing arrived after 2026-04-30), so it has no number.
    assert len(controls.buttons) == 1 + 14 * 4 + 13 * 3, (
        "Configure, then Query, the info icon, Copy query and Close per tile, and three more per drawn trend")
    for button in controls.buttons:
        assert button["text"].strip() or button.get("aria-label", "").strip(), button
    for box in controls.inputs:
        assert controls.labels[box["id"]].strip(), box
    for tag, attributes in page.elements:
        assert attributes.get("tabindex") != "-1", (tag, attributes)
        if tag == "section" and "card" in attributes.get("class", "").split():
            assert attributes["aria-labelledby"] == f"{attributes['id']}-title"
            assert page.texts[f"{attributes['id']}-title"].strip()
    arrows = [tile["change"] for tile in page.tiles if "change" in tile and tile["change"][0] in "▲▼"]
    assert len(arrows) >= 11 and all(change.endswith(("· better", "· worse")) for change in arrows)


# TC-085
def test_the_script_copies_listens_for_keys_and_returns_focus():
    for needed in ('"Copied"', '"Could not copy; the query is selected, press Ctrl or Cmd+C"', "showModal",
                   '"keydown"', '"click"', ".focus()", '"Escape"'):
        assert needed in SCRIPT, needed


# D-11, D-17, SA-1: the switches and the tooltip set text and visibility; nothing is stored or built
def test_the_script_works_the_switches_and_the_tooltip_without_building_markup():
    for needed in ('"change"', "hidden", "textContent", '"data-lines-on"', '"data-lines-off"', '"data-definition"',
                   'getElementById("paste")', 'getElementById("definition")', 'getElementById("config")',
                   '"aria-expanded"', "style.setProperty", '"scroll"', '"focusin"', '"mouseover"'):
        assert needed in SCRIPT, needed
    for banned in ("innerHTML", "createElement", "localStorage", "sessionStorage", "querySelector", "`",
                   "enabled = false", "[[tile]]", "cssText"):
        assert banned not in SCRIPT, banned
    assert len(SCRIPT.splitlines()) <= 300
    # Only the two places the tooltip is put at are ever set as a style, and only by name.
    assert sorted(re.findall(r'style\.setProperty\("([a-z]+)"', SCRIPT)) == ["left", "top"]
    assert SCRIPT.count("style.") == 2 and "setAttribute(\"style" not in SCRIPT


# V-2 (review CR-5): the definition is put above its card, or under the card's bottom edge, never on the card
def test_the_script_never_puts_the_definition_on_its_own_card():
    assert "const above = box.top - tip.offsetHeight - TIP_GAP;" in SCRIPT
    assert "const top = above >= EDGE ? above : box.bottom + TIP_GAP;" in SCRIPT
    # The old rule held the line inside the window even when that put it on the card.
    assert "Math.max(EDGE, box.top" not in SCRIPT


# Review CR-16: both places that ask an event's target for an element first make sure it can answer
def test_the_script_guards_every_use_of_closest_on_an_events_target():
    assert SCRIPT.count("event.target.closest(") == 2
    assert SCRIPT.count("if (!event.target.closest) return") == 2


# Review CR-8: the panel module offers the panel and nothing else
def test_the_panel_module_has_one_public_function():
    public = [name for name, value in vars(harness.dashboard_panel).items()
              if callable(value) and getattr(value, "__module__", "") == "harness.dashboard_panel"
              and not name.startswith("_")]
    assert public == ["panel_lines"]


# P-4: a tile that is off but would be ranked has an empty place for its number
def test_a_switched_off_tile_that_would_be_ranked_has_an_empty_rank_for_the_script_to_fill(monkeypatch, capsys,
                                                                                         project):
    html, _, _ = build(monkeypatch, capsys, project, GROSS_OFF + MONTH_TO_DATE)
    card = re.search(r'<section class="card" id="(t\d+)"[^>]* hidden>\n<div class="band">.*?</div>', html)
    assert card and '<span class="rank"></span>' in card.group(0)
    page = read_page(html)
    assert [tile["rank"] for tile in page.tiles if "rank" in tile] == ["#1 · largest change"] + [
        f"#{number}" for number in range(2, 11)]
    refused = [tile for tile in page.tiles if tile["status"] == "refused"]
    assert len(refused) == 1 and html.count('<span class="rank"></span>') == 1
    # The count the script rewrites is its own element inside the header.
    assert '<span class="shown">11</span> of 12 tiles shown' in html
