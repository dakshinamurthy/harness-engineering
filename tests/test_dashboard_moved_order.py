"""Moved tiles come first with their mark; a row shows its tile and a tile shows its rows (monitor T-005).

E2E-207, TC-241 to TC-245, TC-247 (R-009, R-010; D-19, D-20, D-21; SA-2; plan P-6, P-7). Expected numbers come
from the page built with no saved file and from the saved file's own rows, never from dashboard code; the
order and ranks are written out here. The script's text is read by tests/test_dashboard_moved_script.py.
"""

import re
from dataclasses import replace
from html.parser import HTMLParser

import pytest

from harness import dashboard_moved
from harness.dashboard import NO_ROWS, OK, Dashboard, TileResult, rank_results
from harness.dashboard_moved import Moved, moved_first
from harness.dashboard_page import render_page
from harness.dashboard_tiles import Tile, automatic_tile
from tests.dashboard_support import METRICS, REPO, built_page, read_page
from tests.monitor_support import APRIL_15, april_15_lake, monitor_project  # noqa: F401
from tests.test_dashboard_moved import MARCH, april_project, dashboard, monitor, refused  # noqa: F401
from tests.test_monitor_file import row, saved

LARGEST = "largest change"


# --- Reading the marks of a page ---

class Marks(HTMLParser):
    """Each card's id, classes, tabindex, hidden, mark texts, rows buttons and rank; each row's icons; all ids."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards, self.rows, self.ids, self.tabindex = [], {}, [], []
        self._sink = None
        self._row = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if attributes.get("tabindex") == "-1":
            self.tabindex.append(attributes.get("id"))
        if tag == "section" and "card" in classes:
            self.cards.append({"id": attributes["id"], "classes": classes, "hidden": "hidden" in attributes,
                               "marks": [], "buttons": [], "rank": None})
        if tag == "tr" and attributes.get("id"):
            self._row = self.rows[attributes["id"]] = {"icons": [], "svg": []}
        self._start_part(tag, attributes, classes)

    def _start_part(self, tag, attributes, classes):
        card = self.cards[-1] if self.cards else None
        if "moved-mark" in classes:
            card["marks"].append("")
            self._sink = lambda data: card["marks"].__setitem__(-1, card["marks"][-1] + data)
        elif tag == "button" and "rows" in classes:
            button = {"text": "", "rows": attributes.get("data-rows")}
            card["buttons"].append(button)
            self._sink = lambda data: button.__setitem__("text", button["text"] + data)
        elif "rank" in classes and card is not None:
            card["rank"] = ""
        elif tag == "button" and "show-tile" in classes:
            self._row["icons"].append(attributes)
        elif tag == "svg" and self._row is not None and self._row["icons"]:
            self._row["svg"].append(attributes)

    def handle_endtag(self, tag):
        if tag in ("span", "button"):
            self._sink = None
        if tag == "tr":
            self._row = None

    def handle_data(self, data):
        if self._sink is not None:
            self._sink(data)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def marks_of(html: str) -> Marks:
    marks = Marks()
    marks.feed(html)
    marks.close()
    return marks


def says_largest(html: str) -> bool:
    """Whether any card says "largest change"; the script's own copy of the words is not a card."""
    return any(LARGEST in "".join(tile.get(part) or "" for part in ("rank", "title")) for tile in read_page(html).tiles)


def tiles_by_id(html: str) -> dict:
    return {tile["id"]: tile for tile in read_page(html).tiles}


# --- TC-241, TC-242: hand-built results ---

def result(key: str, metric: str, percent=None, enabled=True, status=OK) -> TileResult:
    tile = Tile(key=key, title=f"Tile {key}", metric=metric, enabled=enabled)
    if percent is None:
        return TileResult(tile=tile, period=MARCH, status=status)
    return TileResult(tile=tile, period=MARCH, status=status, value=100 + percent, change=percent,
                      percent_change=percent)


# net revenue moved by 0.7% with a row; units sold by -5.1% with none; two gross revenue tiles; a switched-off
# refund tile with a row; a completed-orders tile with no number and the heaviest row.
HAND = [result("units", "units_sold", -5.1), result("net", "net_revenue", 0.7),
        result("gross-a", "gross_revenue", 3.0), result("gross-b", "gross_revenue", -2.0),
        result("refund", "refund_amount", 8.0, enabled=False), result("orders", "completed_orders", status=NO_ROWS),
        result("aov", "average_order_value", 1.5)]
HAND_ROWS = [row("completed_orders", weight=40.0), row("gross_revenue", weight=30.0),
             row("refund_amount", weight=20.0), row("net_revenue", weight=10.0),
             row("gross_revenue", slice_name="country", value_of_slice="DE", weight=5.0)]


def hand_dashboard() -> Dashboard:
    return Dashboard(as_of=APRIL_15, last_arrival=APRIL_15, curated_name="as_of=2026-04-15.duckdb",
                     results=rank_results(HAND, METRICS))


def with_rows(rows, state=dashboard_moved.ROWS) -> Moved:
    return Moved(state=state, saved=saved(rows=list(rows)), period=MARCH)


# TC-241 (R-009, D-19, D-20, P-7)
def test_tc241_moved_tiles_come_first_by_heaviest_row_and_ranks_are_counted_again():
    ordered = moved_first(hand_dashboard(), with_rows(HAND_ROWS))
    assert [(item.tile.key, item.rank) for item in ordered.results] == [
        ("orders", None), ("gross-a", 1), ("gross-b", 2), ("refund", None), ("net", 3), ("units", 4), ("aov", 5)]
    # Nothing but the order and the numbers changes.
    before = {item.tile.key: item for item in hand_dashboard().results}
    assert all(replace(item, rank=before[item.tile.key].rank) == before[item.tile.key] for item in ordered.results)
    assert ordered.as_of == APRIL_15 and ordered.curated_name == "as_of=2026-04-15.duckdb"


@pytest.mark.parametrize("moved", [dashboard_moved.NO_FILE, Moved(dashboard_moved.UNREADABLE, reason="x"),
                                   with_rows([], state=dashboard_moved.EMPTY)])
def test_tc241_with_no_rows_the_order_and_ranks_are_rank_results_own(moved):
    assert moved_first(hand_dashboard(), moved) == hand_dashboard()


def test_tc241_stale_rows_still_put_their_tiles_first():
    ordered = moved_first(hand_dashboard(), with_rows([row("net_revenue")], state=dashboard_moved.STALE))
    assert [item.tile.key for item in ordered.results][:1] == ["net"]


# TC-242 (P-7)
def test_tc242_with_a_moved_tile_first_no_card_says_largest_change():
    moved = with_rows(HAND_ROWS)
    html = render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved)
    ranks = [tile.get("rank") for tile in read_page(html).tiles]
    # The switched-off refund tile keeps an empty rank for the script; the orders tile has no number.
    assert ranks == [None, "#1", "#2", None, "#3", "#4", "#5"]
    assert not says_largest(html)


def test_tc242_a_page_with_no_moved_tile_reads_as_today():
    html = render_page(hand_dashboard(), METRICS, "pydantic_agent")
    ranks = [tile.get("rank") for tile in read_page(html).tiles]
    assert ranks == [None, "#1 · largest change", "#2", "#3", "#4", "#5", None]
    marks = marks_of(html)
    assert all(card["classes"] == ["card"] and not card["marks"] and not card["buttons"] for card in marks.cards)
    assert 'class="rows"' not in html and not marks.tabindex


def test_tc242_a_moved_tile_first_with_a_number_has_no_largest_change_words():
    moved = with_rows([row("net_revenue")])
    html = render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved)
    assert read_page(html).tiles[0]["rank"] == "#1" and not says_largest(html)


def test_tc242_renumber_gives_the_first_rank_words_only_to_a_card_that_is_not_moved():
    script = (REPO / "harness" / "dashboard_page.js").read_text(encoding="utf-8")
    body = script.split("function renumber() {", 1)[1].split("\n}\n", 1)[0]
    assert 'number === 1 && !card.classList.contains("moved-tile") ? "#1" + FIRST_RANK : "#" + number' in body


# TC-243, TC-244, TC-245 on hand-built pages

def test_tc243_hand_built_marks_and_the_singular_button():
    moved = with_rows(HAND_ROWS)
    marks = marks_of(render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved))
    by_title = {card["id"]: card for card in marks.cards}
    moved_cards = [card for card in marks.cards if "moved-tile" in card["classes"]]
    assert [card["id"] for card in moved_cards] == ["t1", "t2", "t3", "t4", "t5"]
    assert [card["buttons"] for card in moved_cards] == [
        [{"text": "1 row in What moved", "rows": "m1"}], [{"text": "2 rows in What moved", "rows": "m2 m5"}],
        [{"text": "2 rows in What moved", "rows": "m2 m5"}], [{"text": "1 row in What moved", "rows": "m3"}],
        [{"text": "1 row in What moved", "rows": "m4"}]]
    assert all(card["marks"] == ["moved"] for card in moved_cards)
    assert all(not card["marks"] and not card["buttons"] for card in marks.cards if card not in moved_cards)
    assert by_title["t6"]["classes"] == ["card"]


def test_tc244_hand_built_icons_point_at_the_first_shown_tile_and_none_for_a_switched_off_metric():
    moved = with_rows(HAND_ROWS)
    marks = marks_of(render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved))
    pointed = {name: [icon.get("data-tile") for icon in cells["icons"]] for name, cells in marks.rows.items()}
    # completed_orders t1, gross_revenue t2 (its first), refund_amount switched off: no icon, net_revenue t5.
    assert pointed == {"m1": ["t1"], "m2": ["t2"], "m3": [], "m4": ["t5"], "m5": ["t2"]}
    labels = [icon["aria-label"] for icon in marks.rows["m2"]["icons"]]
    assert labels == ["Show tile: Tile gross-a"]
    # Review CR-7: each rows button's first row takes focus, not the card.
    assert sorted(marks.tabindex) == ["m1", "m2", "m3", "m4", "t1", "t2", "t5"]


def test_tc244_a_card_no_rows_button_points_at_has_no_tabindex():
    # Arbiter, T-005: a row whose metric has no tile on the page gets no rows button, so nothing points at the card.
    moved = with_rows([row("cancelled_orders", weight=50.0)])
    marks = marks_of(render_page(moved_first(hand_dashboard(), moved), METRICS, "pydantic_agent", moved))
    assert all(not card["buttons"] for card in marks.cards)
    assert "moved" not in marks.tabindex and marks.tabindex == []


# --- E2E-207, TC-243 to TC-245 on the built page ---

@pytest.fixture
def pages(april_project, refused, monkeypatch, capsys):  # noqa: F811
    """(the page with no saved file, the saved record, the page with rows), each built by the command."""
    before, _, _ = dashboard(monkeypatch, april_project, capsys)
    record = monitor(monkeypatch, april_project, capsys)
    after, out, err = dashboard(monkeypatch, april_project, capsys)
    assert refused == [] and err == "" and len(out) == 1
    return before, record, after


def title_metric() -> dict:
    return {automatic_tile(name).title: name for name in METRICS}


def heaviest(record: dict) -> dict:
    found = {}
    for saved_row in record["rows"]:
        found[saved_row["metric"]] = max(found.get(saved_row["metric"], 0), saved_row["weight"])
    return found


def ids_of_rows(record: dict, metric: str) -> str:
    return " ".join(f"m{number}" for number, saved_row in enumerate(record["rows"], start=1)
                    if saved_row["metric"] == metric)


# E2E-207 (R-009, D-20, UF-214)
def test_e2e207_moved_tiles_come_first_by_their_heaviest_saved_row(pages):
    before, record, after = pages
    metric_of, weights = title_metric(), heaviest(record)
    assert record["rows"], "the mid-April lake has rows"
    titles = [tile["title"] for tile in read_page(before).tiles]
    moved = sorted((title for title in titles if metric_of[title] in weights), key=lambda t: -weights[metric_of[t]])
    rest = [title for title in titles if metric_of[title] not in weights]
    assert [tile["title"] for tile in read_page(after).tiles] == moved + rest
    # P-7: the tiles numbered before are numbered now, counted again in the final order, with no first-rank words.
    numbered = {tile["title"] for tile in read_page(before).tiles if tile.get("rank")}
    ranks = [tile.get("rank") for tile in read_page(after).tiles if tile["title"] in numbered]
    assert ranks == [f"#{number}" for number in range(1, len(numbered) + 1)]
    assert not says_largest(after)


# TC-243 (R-009, D-19, SA-2)
def test_tc243_each_moved_tile_has_the_class_the_mark_and_one_rows_button(pages):
    before, record, after = pages
    metric_of, by_id = title_metric(), tiles_by_id(after)
    before_tiles = {tile["title"]: tile for tile in read_page(before).tiles}
    rows_of = {saved_row["metric"] for saved_row in record["rows"]}
    for card in marks_of(after).cards:
        metric = metric_of[by_id[card["id"]]["title"]]
        if metric not in rows_of:
            assert "moved-tile" not in card["classes"] and not card["marks"] and not card["buttons"], card
            continue
        count = ids_of_rows(record, metric).count("m")
        words = f"{count} row in What moved" if count == 1 else f"{count} rows in What moved"
        assert "moved-tile" in card["classes"] and card["marks"] == ["moved"]
        assert card["buttons"] == [{"text": words, "rows": ids_of_rows(record, metric)}]
    for tile in read_page(after).tiles:
        for part in ("value", "change", "period", "versus", "note"):
            assert tile.get(part) == before_tiles[tile["title"]].get(part), (tile["title"], part)


# TC-244 (R-010, D-19, SA-2, UF-219, UF-221)
def test_tc244_each_row_has_an_icon_naming_and_pointing_at_the_first_shown_tile(pages):
    _, record, after = pages
    marks, metric_of, by_id = marks_of(after), title_metric(), tiles_by_id(after)
    first_shown = {}
    for card in marks.cards:
        if not card["hidden"]:
            first_shown.setdefault(metric_of[by_id[card["id"]]["title"]], card["id"])
    for number, saved_row in enumerate(record["rows"], start=1):
        (icon,) = marks.rows[f"m{number}"]["icons"]
        target = first_shown[saved_row["metric"]]
        assert icon["data-tile"] == target and icon["type"] == "button"
        assert icon["aria-label"] == f"Show tile: {by_id[target]['title']}" and "title" not in icon
        assert [svg.get("aria-hidden") for svg in marks.rows[f"m{number}"]["svg"]] == ["true"]
    first_rows = {}
    for number, saved_row in enumerate(record["rows"], start=1):
        first_rows.setdefault(saved_row["metric"], f"m{number}")
    # Review CR-7: each rows button's first row takes focus, not the card.
    assert sorted(marks.tabindex) == sorted({*first_rows.values(), *(first_shown[r["metric"]] for r in record["rows"])})


def test_tc244_a_metric_whose_only_tile_is_switched_off_has_no_icon(tmp_path, april_15_lake, refused,  # noqa: F811
                                                                     monkeypatch, capsys):
    folder = (tmp_path / "project").resolve()
    config_file = monitor_project(folder, april_15_lake.parent.parent)
    monkeypatch.chdir(folder)
    record = monitor(monkeypatch, config_file, capsys)
    switched_off = record["rows"][0]["metric"]
    (folder / "dashboard.toml").write_text(f'[[tile]]\nmetric = "{switched_off}"\nenabled = false\n', encoding="utf-8")
    html, _, err = dashboard(monkeypatch, config_file, capsys)
    assert err == "" and refused == []
    marks = marks_of(html)
    for number, saved_row in enumerate(record["rows"], start=1):
        icons = marks.rows[f"m{number}"]["icons"]
        assert (icons == []) == (saved_row["metric"] == switched_off), number
    hidden = [card["id"] for card in marks.cards if card["hidden"]]
    assert len(hidden) == 1 and hidden[0] not in marks.tabindex
    assert "moved-tile" in [card for card in marks.cards if card["hidden"]][0]["classes"]


# TC-245 (SA-2)
def test_tc245_row_ids_come_from_position_and_every_pointer_names_an_element(pages):
    _, record, after = pages
    marks = marks_of(after)
    assert list(marks.rows) == [f"m{number}" for number in range(1, len(record["rows"]) + 1)]
    cards = {card["id"] for card in marks.cards}
    for cells in marks.rows.values():
        for icon in cells["icons"]:
            assert re.fullmatch(r"t\d+", icon["data-tile"]) and icon["data-tile"] in cards
    for card in marks.cards:
        for button in card["buttons"]:
            assert re.fullmatch(r"m\d+( m\d+)*", button["rows"])
            assert set(button["rows"].split()) <= set(marks.rows)
    assert len(marks.ids) == len(set(marks.ids))


def test_tc245_the_built_page_is_where_the_command_says(pages, april_project):  # noqa: F811
    assert built_page(april_project.parent, APRIL_15).read_text(encoding="utf-8") == pages[2]


# TC-247 (UF-222)
def test_tc247_the_styles_have_the_rules_for_the_marks_the_highlight_and_the_icon():
    styles = (REPO / "harness" / "dashboard_page.css").read_text(encoding="utf-8")
    selectors = " ".join(re.findall(r"([^{}]+)\{", styles))
    for needed in (".moved ", ".moved-tile", ".card.highlight", "tr.highlight", "button.show-tile", ".moved-mark",
                   "button.rows"):
        assert needed in selectors, needed
    assert re.search(r"\.moved-table \{[^}]*overflow-x: auto", styles)
    assert "url(" not in styles

