"""dashboard.toml adds, changes and switches off tiles; an invalid entry is ignored and reported (dashboard-tile T-003).

E2E-007 to E2E-009, TC-040 to TC-049, TC-SEC-05, TC-SEC-06. The metric layer's sentences are taken from
check_request and value_problem called here directly; the dashboard's own words are written out from the
spec (A-4) and the design (PA-1, SA-5).
"""

import tomllib

import pytest

import harness.dashboard
from harness import metric_data
from harness.config import ConfigError, Limits
from harness.dashboard import BuildContext, build_dashboard
from harness.dashboard_page import render_page
from harness.dashboard_tiles import changes_automatic_tile, load_tiles, stands_in_for_automatic_tile
from harness.metric_query import check_request
from harness.sql_runner import connect
from tests.dashboard_support import (MAY_14, METRICS, UNSET_KEY, built_page, dashboard_project, direct_row,
                                     read_page, run_command)

EMEA = '[[tile]]\nmetric = "net_revenue"\ntitle = "Net revenue, EMEA"\nwhere = { region = "EMEA" }\n'
QUARTER = '[[tile]]\nmetric = "average_order_value"\nperiod = "last_complete_quarter"\n'
TYPO = '[[tile]]\nmetric = "unit_sold"\n'
DAY = MAY_14.isoformat()
ESCAPE, RIGHT_TO_LEFT = "\x1b", "‮"


@pytest.fixture
def project(tmp_path, curated_lake, monkeypatch):
    """A project folder the command runs in, with no key set."""
    folder = (tmp_path / "project").resolve()
    dashboard_project(folder, curated_lake)
    monkeypatch.delenv(UNSET_KEY, raising=False)
    monkeypatch.chdir(folder)
    return folder


@pytest.fixture
def curated(curated_lake):
    """Opens the curated file as of 2026-05-14 when first called: after the command has closed its own connection."""
    opened = []

    def open_once():
        if not opened:
            opened.append(connect(curated_lake[MAY_14]))
        return opened[0]

    yield open_once
    for connection in opened:
        connection.close()


def entry(body: str) -> str:
    return f"[[tile]]\n{body}\n"


def tiles_from(tmp_path, text: str) -> list:
    path = tmp_path / "dashboard.toml"
    path.write_text(text, encoding="utf-8")
    return load_tiles(path, METRICS)


def built(con, tiles):
    return build_dashboard(con, list(tiles), METRICS, BuildContext(MAY_14, Limits(), "as_of=2026-05-14.duckdb"))


def run(monkeypatch, capsys, project, text: str):
    """Build as of 2026-05-14 with this dashboard.toml; returns (exit code, stdout lines, stderr lines)."""
    (project / "dashboard.toml").write_text(text, encoding="utf-8")
    code = run_command(monkeypatch, "dashboard", "--as-of", DAY)
    printed = capsys.readouterr()
    return code, printed.out.splitlines(), printed.err.splitlines()


def page_of(project):
    return read_page(built_page(project, MAY_14).read_text(encoding="utf-8"))


def ignored_line(position: int, reason: str) -> str:
    return f"pydantic_agent: dashboard.toml entry {position} ignored: {reason}"


def refusal(**request) -> str:
    """The metric layer's own sentence for a request it does not accept."""
    sentence = check_request({"from": DAY, "to": DAY, **request}, METRICS, MAY_14)
    assert sentence
    return sentence


def titles(page) -> list:
    return [tile["title"].strip() for tile in page.tiles]


# E2E-007
def test_an_invalid_entry_is_ignored_and_reported_and_the_rest_is_built(monkeypatch, capsys, project):
    code, out, err = run(monkeypatch, capsys, project, EMEA + TYPO)
    assert code == 0
    assert err == [ignored_line(2, refusal(metric="unit_sold"))] and "No metric 'unit_sold'" in err[0]
    assert out == [str(built_page(project, MAY_14))]
    page = page_of(project)
    assert len(page.tiles) == 12 and "Net revenue, EMEA" in titles(page)
    assert all(tile.get("value", "").strip() for tile in page.tiles)
    assert page.texts["ignored"].strip() == "1 entry in dashboard.toml was ignored"
    assert "unit_sold" not in built_page(project, MAY_14).read_text(encoding="utf-8")


# E2E-008
def test_a_file_that_is_not_toml_stops_the_build_and_keeps_the_earlier_page(monkeypatch, capsys, project):
    assert run(monkeypatch, capsys, project, EMEA)[0] == 0
    earlier = built_page(project, MAY_14).read_bytes()
    code, out, err = run(monkeypatch, capsys, project, EMEA + "this is not toml\n")
    assert code == 2 and out == [] and len(err) == 1
    assert err[0].startswith("pydantic_agent: error:") and "dashboard.toml" in err[0] and "line 5" in err[0]
    assert built_page(project, MAY_14).read_bytes() == earlier


# E2E-009
def test_a_switched_off_tile_is_in_the_page_hidden_and_counted_out(monkeypatch, capsys, project, curated):
    code, out, err = run(monkeypatch, capsys, project, entry('metric = "gross_revenue"\nenabled = false'))
    assert code == 0 and out == [str(built_page(project, MAY_14))] and err == []
    page = page_of(project)
    assert "10 of 11 tiles shown" in page.texts["built"]
    (gross,) = [tile for tile in page.tiles if tile["title"].strip() == "Gross revenue"]
    april = {"metric": "gross_revenue", "from": "2026-04-01", "to": "2026-04-30"}
    assert gross["hidden"] and gross["value"].strip() == f"{direct_row(curated(), april, MAY_14)['value']:,.2f}"
    assert [tile["hidden"] for tile in page.tiles].count(True) == 1


# TC-040
def test_an_entry_with_a_title_is_an_extra_tile_after_the_automatic_ones(tmp_path, curated):
    tiles = tiles_from(tmp_path, EMEA)
    assert [tile.metric for tile in tiles] == [*METRICS, "net_revenue"] and len(tiles) == 12
    extra = tiles[-1]
    assert (extra.title, extra.source, extra.where) == ("Net revenue, EMEA", "dashboard.toml", {"region": "EMEA"})
    assert [tile.source for tile in tiles[:11]] == ["automatic"] * 11
    assert len({tile.key for tile in tiles}) == 12
    dashboard = built(curated(), tiles)
    (result,) = [result for result in dashboard.results if result.tile.title == "Net revenue, EMEA"]
    april = {"metric": "net_revenue", "from": "2026-04-01", "to": "2026-04-30"}
    assert result.value == direct_row(curated(), {**april, "where": {"region": "EMEA"}}, MAY_14)["value"]
    (whole,) = [result for result in dashboard.results if result.tile.title == "Net revenue"]
    assert whole.value == direct_row(curated(), april, MAY_14)["value"] and whole.value != result.value
    assert dashboard.ignored == ()


# TC-041
def test_an_entry_without_a_title_changes_its_metrics_automatic_tile_in_place(tmp_path):
    tiles = tiles_from(tmp_path, QUARTER)
    assert [tile.metric for tile in tiles] == list(METRICS)
    changed = tiles[list(METRICS).index("average_order_value")]
    assert (changed.title, changed.period, changed.source) == (
        "Average order value", "last_complete_quarter", "dashboard.toml")
    assert [tile.source for tile in tiles].count("automatic") == 10 and all(not tile.problem for tile in tiles)


# TC-042
def test_fixed_dates_other_tables_and_an_empty_file(tmp_path):
    tiles = tiles_from(tmp_path, entry('metric = "net_revenue"\ntitle = "March"\nfrom = "2026-03-01"\n'
                                       'to = "2026-03-31"'))
    assert (tiles[-1].start, tiles[-1].end, tiles[-1].problem) == ("2026-03-01", "2026-03-31", "")
    automatic = load_tiles(tmp_path / "no-such-file", METRICS)
    assert tiles_from(tmp_path, '[monitor]\nthreshold = 5\n\n[other]\nname = "x"\n') == automatic
    assert tiles_from(tmp_path, "") == automatic


def extras(count: int, body: str = 'metric = "net_revenue"\ntitle = "Extra {number}"') -> str:
    return "".join(entry(body.format(number=number)) for number in range(count))


# TC-043
@pytest.mark.parametrize("text, words", [
    ("this is not toml\n", "line 1"),
    ('tile = "x"\n', "list of tables"),
    ("tile = [1]\n", "list of tables"),
    (extras(40), "50"),
    # Plan decision P-9: an entry counts towards the cap whether or not it is valid.
    (extras(40, 'title = "No metric {number}"'), "50"),
])
def test_a_file_that_is_bad_as_a_whole_is_one_config_error_naming_it(tmp_path, text, words):
    with pytest.raises(ConfigError) as raised:
        tiles_from(tmp_path, text)
    message = str(raised.value)
    assert "dashboard.toml" in message and words in message and "\n" not in message


# TC-043
def test_fifty_tiles_load_and_a_folder_or_a_large_file_is_refused(tmp_path, monkeypatch):
    assert len(tiles_from(tmp_path, extras(39))) == 50
    edge = tmp_path / "dashboard.toml"
    edge.write_bytes(b"#" * (256 * 1024))
    assert len(load_tiles(edge, METRICS)) == 11
    folder = tmp_path / "as_folder" / "dashboard.toml"
    folder.mkdir(parents=True)
    with pytest.raises(ConfigError, match="dashboard.toml"):
        load_tiles(folder, METRICS)
    parsed = []
    monkeypatch.setattr(tomllib, "loads", lambda text: parsed.append(text) or {})
    edge.write_bytes(b"#" * (256 * 1024 + 1))
    with pytest.raises(ConfigError, match="256 KB") as raised:
        load_tiles(edge, METRICS)
    assert parsed == [] and "dashboard.toml" in str(raised.value)


# TC-043
def test_over_fifty_tiles_stops_the_command_before_any_query(monkeypatch, capsys, project):
    asked = []
    monkeypatch.setattr(harness.dashboard, "run_metric", lambda *arguments: asked.append(arguments))
    code, out, err = run(monkeypatch, capsys, project, extras(40))
    assert code == 2 and out == [] and len(err) == 1 and asked == []
    assert err[0].startswith("pydantic_agent: error:") and "dashboard.toml" in err[0] and "51" in err[0]
    assert not (project / "dashboards").exists()


# TC-044
@pytest.mark.parametrize("body, reason", [
    ('metric = "net_revenue"\ntitle = "X"\ncolour = "red"', "Unknown key 'colour'"),
    ('title = "X"', "metric is missing"),
    ('metric = "unit_sold"\ntitle = "X"', refusal(metric="unit_sold")),
    ('metric = "net_revenue"\ntitle = "X"\nperiod = "last_week"', "got 'last_week'"),
    ('metric = "net_revenue"\ntitle = "X"\nperiod = "month_to_date"\nfrom = "2026-03-01"\nto = "2026-03-31"',
     "period cannot be used together with from and to"),
    ('metric = "net_revenue"\ntitle = "X"\nfrom = "2026-03-01"', "from and to must be given together"),
    ('metric = "average_order_value"', "average_order_value already has an entry without a title"),
    ('metric = "net_revenue"\ntitle = "  "', "title is empty"),
])
def test_each_kind_of_invalid_entry_is_ignored_with_its_position_and_reason(monkeypatch, capsys, project, body,
                                                                            reason):
    code, out, err = run(monkeypatch, capsys, project, EMEA + QUARTER + entry(body))
    assert code == 0 and out == [str(built_page(project, MAY_14))]
    assert len(err) == 1 and err[0].startswith(ignored_line(3, "")) and reason in err[0]
    page = page_of(project)
    assert sorted(titles(page)) == sorted([*(tile.title for tile in load_tiles(project / "none", METRICS)),
                                           "Net revenue, EMEA"])
    assert all(tile.get("value", "").strip() for tile in page.tiles)
    text = built_page(project, MAY_14).read_text(encoding="utf-8")
    assert "could not be built" not in text.lower() and "bad_entry" not in text
    assert page.texts["ignored"].strip() == "1 entry in dashboard.toml was ignored"
    assert "12 of 12 tiles shown" in page.texts["built"]


# TC-045
def test_what_the_metric_layers_checks_refuse_is_ignored_and_what_run_metric_refuses_is_a_tile(monkeypatch, capsys,
                                                                                              project, curated):
    late = {"from": "2026-05-01", "to": "2026-05-20"}
    text = (entry('metric = "net_revenue"\ntitle = "Atlantis"\nwhere = { region = "Atlantis" }')
            + entry('metric = "net_revenue"\ntitle = "By category"\nwhere = { category = "x" }')
            + entry('metric = "net_revenue"\ntitle = "Too late"\nfrom = "2026-05-01"\nto = "2026-05-20"')
            + entry('metric = "net_revenue"\ntitle = "May so far"\nfrom = "2026-05-01"\nto = "2026-05-14"'))
    code, out, err = run(monkeypatch, capsys, project, text)
    assert code == 0 and out == [str(built_page(project, MAY_14)), "1 tile has a problem"]
    assert err == [ignored_line(1, metric_data.value_problem(curated(), {"region": "Atlantis"})),
                   ignored_line(2, refusal(metric="net_revenue", where={"category": "x"})),
                   ignored_line(3, refusal(metric="net_revenue", **late))]
    assert "region has no value 'Atlantis'" in err[0] and "cannot be sliced by 'category'" in err[1]
    assert "after the as-of date" in err[2]
    page = page_of(project)
    assert len(page.tiles) == 12
    (may,) = [tile for tile in page.tiles if tile["title"].strip() == "May so far"]
    assert may["status"] == "refused" and may["note"].strip().startswith("No data for this period")
    assert page.texts["ignored"].strip() == "3 entries in dashboard.toml were ignored"


# TC-046
def test_switched_off_tiles_are_computed_hidden_and_left_out_of_the_ranks(monkeypatch, capsys, project):
    text = entry('metric = "gross_revenue"\nenabled = false') + EMEA + "enabled = false\n"
    code, out, err = run(monkeypatch, capsys, project, text)
    assert code == 0 and err == []
    page = page_of(project)
    assert "10 of 12 tiles shown" in page.texts["built"] and len(page.tiles) == 12
    hidden = [tile for tile in page.tiles if tile["hidden"]]
    assert sorted(tile["title"].strip() for tile in hidden) == ["Gross revenue", "Net revenue, EMEA"]
    assert all(tile["value"].strip() and "rank" not in tile for tile in hidden)
    ranks = [tile["rank"].strip() for tile in page.tiles if "rank" in tile]
    assert ranks == ["#1 · largest change"] + [f"#{number}" for number in range(2, 11)]
    raw = built_page(project, MAY_14).read_text(encoding="utf-8")
    assert raw.count(" hidden>") == 2


# TC-047
def test_a_title_is_trimmed_and_holds_at_most_80_characters(tmp_path):
    def titled(title: str):
        return tiles_from(tmp_path, entry(f'metric = "net_revenue"\ntitle = "{title}"'))[-1]

    assert titled("x" * 80).title == "x" * 80 and not titled("x" * 80).problem
    assert "longer than 80" in titled("x" * 81).problem
    assert titled("  Net revenue, EMEA  ").title == "Net revenue, EMEA"
    assert not titled(" " + "x" * 80 + " ").problem


# TC-048
def test_a_where_value_holding_a_quote_or_sql_reaches_no_query(monkeypatch, capsys, project, curated):
    quote, statement = "x' OR '1'='1", "region; DROP"
    ran, real = [], harness.dashboard.run_metric

    def spy(con, request, *others):
        result = real(con, request, *others)
        ran.append((request, result))
        return result

    monkeypatch.setattr(harness.dashboard, "run_metric", spy)
    text = (entry(f'metric = "net_revenue"\ntitle = "Quote"\nwhere = {{ region = "{quote}" }}')
            + entry(f'metric = "net_revenue"\ntitle = "Statement"\nwhere = {{ "{statement}" = "x" }}'))
    code, out, err = run(monkeypatch, capsys, project, text)
    assert code == 0 and out == [str(built_page(project, MAY_14))]
    assert err == [ignored_line(1, metric_data.value_problem(curated(), {"region": quote})),
                   ignored_line(2, refusal(metric="net_revenue", where={statement: "x"}))]
    assert len(ran) == 11 and all("where" not in request for request, _ in ran)
    # The parameters a query ran with are recorded from T-004 on; until then the request holds every value sent.
    recorded = " ".join(f"{request} {result.sql}" for request, result in ran)
    raw = built_page(project, MAY_14).read_text(encoding="utf-8")
    for hostile in (quote, statement, "DROP", "OR '1'"):
        assert hostile not in recorded and hostile not in raw
    page = page_of(project)
    assert len(page.tiles) == 11 and all(tile.get("value", "").strip() for tile in page.tiles)


# TC-049
def test_ignored_entries_are_reported_in_file_order_and_counted_on_the_page(monkeypatch, capsys, project):
    text = (entry('metric = "net_revenue"\nenabled = "no"') + EMEA + entry('metric = "unit_sold"\ntitle = "Typo"')
            + entry('metric = "net_revenue"\ntitle = "Week"\nperiod = "last_week"') + QUARTER)
    code, out, err = run(monkeypatch, capsys, project, text)
    assert code == 0 and out == [str(built_page(project, MAY_14))]
    assert [line.split(" ignored: ")[0] for line in err] == [
        f"pydantic_agent: dashboard.toml entry {position}" for position in (1, 3, 4)]
    assert "enabled must be true or false" in err[0]
    (net,) = [tile for tile in load_tiles(project / "dashboard.toml", METRICS) if tile.key == "net_revenue"]
    assert (net.source, net.enabled, net.period, net.problem) == ("automatic", True, "last_complete_month", "")
    page = page_of(project)
    assert page.texts["ignored"].strip() == "3 entries in dashboard.toml were ignored"
    assert "12 of 12 tiles shown" in page.texts["built"] and len(page.tiles) == 12
    (shown,) = [tile for tile in page.tiles if tile["title"].strip() == "Net revenue"]
    assert not shown["hidden"]

    code, out, err = run(monkeypatch, capsys, project, EMEA + TYPO)
    assert page_of(project).texts["ignored"].strip() == "1 entry in dashboard.toml was ignored" and len(err) == 1

    code, out, err = run(monkeypatch, capsys, project, EMEA + QUARTER)
    page = page_of(project)
    assert code == 0 and err == [] and "ignored" not in page.texts
    assert "ignored" not in built_page(project, MAY_14).read_text(encoding="utf-8")


# TC-049, plan decision P-8
def test_an_untitled_entry_found_invalid_at_build_leaves_the_automatic_tile_as_it_was(tmp_path, curated):
    tiles = tiles_from(tmp_path, entry('metric = "net_revenue"\nenabled = false\nwhere = { region = "Atlantis" }')
                       + EMEA)
    dashboard = built(curated(), tiles)
    assert [(item.position, item.reason) for item in dashboard.ignored] == [
        (1, metric_data.value_problem(curated(), {"region": "Atlantis"}))]
    (net,) = [result for result in dashboard.results if result.tile.key == "net_revenue"]
    assert (net.tile.source, net.tile.enabled, net.tile.where) == ("automatic", True, {})
    assert net.status == "ok" and len(dashboard.results) == 12


# TC-SEC-05: F-4 (CWE-20, CWE-843), SA-4, SA-5, PA-1
def test_a_wrong_type_is_an_ignored_entry_and_value_problem_never_sees_an_unchecked_where(monkeypatch, capsys,
                                                                                         project):
    asked, real = [], metric_data.value_problem

    def spy(con, where):
        asked.append(where)
        return real(con, where)

    monkeypatch.setattr(metric_data, "value_problem", spy)
    bodies = ['metric = "net_revenue"\ntitle = 5',
              'metric = "net_revenue"\ntitle = "A"\nenabled = "no"',
              'metric = "net_revenue"\ntitle = "B"\nfrom = 2026-04-01\nto = "2026-04-30"',
              'metric = "net_revenue"\ntitle = "C"\nfrom = 2026-04-01T00:00:00\nto = "2026-04-30"',
              'metric = "net_revenue"\ntitle = "D"\nwhere = "x"',
              'metric = "net_revenue"\ntitle = "E"\nwhere = { region = 5 }',
              'metric = "net_revenue"\ntitle = "F"\nwhere = { "region; DROP" = "x" }',
              'metric = 7\ntitle = "G"']
    code, out, err = run(monkeypatch, capsys, project, "".join(entry(body) for body in bodies))
    assert code == 0 and out == [str(built_page(project, MAY_14))]
    assert [line.split(" ignored: ")[0] for line in err] == [
        f"pydantic_agent: dashboard.toml entry {position}" for position in range(1, 9)]
    for line, words in zip(err, ["title must be a string", "enabled must be true or false",
                                 "from must be a quoted date", "from must be a quoted date",
                                 refusal(metric="net_revenue", where="x"),
                                 refusal(metric="net_revenue", where={"region": 5}),
                                 refusal(metric="net_revenue", where={"region; DROP": "x"}),
                                 "metric must be a string"]):
        assert words in line
    # Only the eleven automatic tiles, which have no `where`, reached the data's own check.
    assert asked and all(where == {} for where in asked)
    page = page_of(project)
    assert len(page.tiles) == 11 and all(tile.get("value", "").strip() for tile in page.tiles)
    assert page.texts["ignored"].strip() == "8 entries in dashboard.toml were ignored"


# TC-SEC-05: SA-4's order, seen from the build
def test_an_entry_the_metric_layer_accepts_is_checked_against_the_data_before_it_runs(monkeypatch, tmp_path, curated):
    asked, real = [], metric_data.value_problem

    def spy(con, where):
        asked.append(where)
        return real(con, where)

    monkeypatch.setattr(metric_data, "value_problem", spy)
    monkeypatch.setattr(harness.dashboard, "run_metric", lambda *arguments: pytest.fail("a query ran"))
    tiles = [tile for tile in tiles_from(tmp_path, entry(
        'metric = "net_revenue"\ntitle = "Atlantis"\nwhere = { region = "Atlantis" }')) if tile.position]
    dashboard = built(curated(), tiles)
    assert asked == [{"region": "Atlantis"}] and dashboard.results == () and len(dashboard.ignored) == 1


# TC-SEC-06: F-4 (CWE-117), SA-5, PA-1
def test_no_control_character_from_the_file_reaches_the_terminal_or_the_page(monkeypatch, capsys, project):
    bodies = ['metric = "net_revenue"\ntitle = "red\\u001b[31m"',
              f'metric = "net_revenue"\ntitle = "abc{RIGHT_TO_LEFT}def"',
              f'metric = "net_revenue"\ntitle = "{"x" * 81}"',
              'metric = "net_revenue"\ntitle = "K"\n"key\\u001b[2J" = 1']
    (project / "dashboard.toml").write_text("".join(entry(body) for body in bodies), encoding="utf-8")
    code = run_command(monkeypatch, "dashboard", "--as-of", DAY)
    printed = capsys.readouterr()
    raw = built_page(project, MAY_14).read_text(encoding="utf-8")
    assert code == 0 and len(printed.err.splitlines()) == 4 and printed.err.count("\n") == 4
    for text in (printed.err, printed.out, raw):
        assert ESCAPE not in text and RIGHT_TO_LEFT not in text
    assert "title must hold printable characters only" in printed.err.splitlines()[0]
    assert "title must hold printable characters only" in printed.err.splitlines()[1]
    assert "longer than 80" in printed.err.splitlines()[2]
    assert "Unknown key 'key\\x1b[2J'" in printed.err.splitlines()[3]
    page = read_page(raw)
    assert len(page.tiles) == 11 and page.texts["ignored"].strip() == "4 entries in dashboard.toml were ignored"


# TC-SEC-06: F-4 (CWE-117), SA-5
@pytest.mark.parametrize("content", [
    b'[[tile]]\nmetric = "net_revenue"\ntitle = "caf\xe9"\n',
    b'[[tile]]\nmetric = "net_revenue"\ntitle = "a\x00b"\n',
])
def test_a_file_that_is_not_utf8_or_holds_a_nul_stops_the_build_with_one_clean_line(monkeypatch, capsys, project,
                                                                                    content):
    (project / "dashboard.toml").write_bytes(content)
    code = run_command(monkeypatch, "dashboard", "--as-of", DAY)
    printed = capsys.readouterr()
    assert code == 2 and printed.out == "" and printed.err.count("\n") == 1
    assert printed.err.startswith("pydantic_agent: error:") and "dashboard.toml" in printed.err
    assert all(character.isprintable() for character in printed.err.rstrip("\n"))
    assert not (project / "dashboards").exists()


# Review CR-6: one rule says which tile stands in the place of its metric's automatic tile
def test_a_tile_without_a_title_of_its_own_stands_in_for_its_metrics_automatic_tile(tmp_path):
    tiles = tiles_from(tmp_path, QUARTER + EMEA)
    by_title = {tile.title: tile for tile in tiles}
    untouched, changed, extra = (by_title[title] for title in ("Net revenue", "Average order value",
                                                              "Net revenue, EMEA"))
    assert [stands_in_for_automatic_tile(tile) for tile in (untouched, changed, extra)] == [True, True, False]
    # Only an entry of the file changes an automatic tile; a tile no entry touched is the automatic tile itself.
    assert [changes_automatic_tile(tile) for tile in (untouched, changed, extra)] == [False, True, False]


# Review CR-15: a dashboard.toml that is a link to nothing is an error, not "no file"
def test_a_dashboard_toml_that_is_a_broken_link_stops_the_build(monkeypatch, capsys, project):
    (project / "dashboard.toml").symlink_to(project / "no-such-file.toml")
    with pytest.raises(ConfigError, match="dashboard.toml") as raised:
        load_tiles(project / "dashboard.toml", METRICS)
    assert "cannot be read" in str(raised.value) and "\n" not in str(raised.value)
    assert run_command(monkeypatch, "dashboard", "--as-of", DAY) == 2
    printed = capsys.readouterr()
    assert printed.out == "" and printed.err.count("\n") == 1
    assert printed.err.startswith("pydantic_agent: error: dashboard.toml")
    assert not (project / "dashboards").exists()
