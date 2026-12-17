"""metric-layer T-003: the agent works on the curated file as of a date (D-5, D-7, F-3)."""

import json
import os
from datetime import date
from pathlib import Path

import duckdb
import pytest

from harness import checks
from harness.__main__ import main
from harness.app import FREE_SQL_CAVEAT, stamped
from harness.catalog import TABLES
from harness.config import load_config
from harness.lake import LakeError, build_lake, curated_file
from harness.loop import run_agent
from harness.metrics import load_metrics
from harness.sql_runner import connect
from harness.tools import Toolbox
from harness.trace import Trace
from tests.legacy_metric_sql import PROJECT_METRICS
from tests.test_loop import ScriptedSession, call
from tests.golden_metric_data import GOLDEN

MAY_14, APRIL_30 = date(2026, 5, 14), date(2026, 4, 30)


def touch(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("")
    return folder / name


# TC-SEC-05 (F-3, D-5)
def test_curated_file_ignores_links_odd_names_and_folders_and_picks_the_newest_date(tmp_path):
    curated = tmp_path / "lake" / "curated"
    touch(curated, "as_of=2026-04-30.duckdb")
    newest = touch(curated, "as_of=2026-05-14.duckdb")
    touch(curated, "as_of=2026-13-01.duckdb")
    touch(curated, "as_of=2026-05-14.duckdb.bak")
    touch(curated, "as_of=2026-5-20.duckdb")
    (curated / "as_of=2026-06-01.duckdb").mkdir()
    outside = touch(tmp_path / "elsewhere", "secret.duckdb")
    os.symlink(outside, curated / "as_of=2099-01-01.duckdb")
    assert curated_file(tmp_path / "lake", None) == (newest, MAY_14)


def test_curated_file_for_a_date_is_that_exact_file(tmp_path):
    curated = tmp_path / "lake" / "curated"
    april = touch(curated, "as_of=2026-04-30.duckdb")
    touch(curated, "as_of=2026-05-14.duckdb")
    assert curated_file(tmp_path / "lake", APRIL_30) == (april, APRIL_30)


def test_curated_file_refuses_a_linked_file_for_a_date(tmp_path):
    curated = tmp_path / "lake" / "curated"
    outside = touch(tmp_path / "elsewhere", "secret.duckdb")
    curated.mkdir(parents=True)
    os.symlink(outside, curated / "as_of=2026-05-14.duckdb")
    with pytest.raises(LakeError, match="python -m harness init-lake --as-of 2026-05-14"):
        curated_file(tmp_path / "lake", MAY_14)


@pytest.mark.parametrize("as_of", [None, MAY_14])
def test_no_curated_file_names_init_lake(tmp_path, as_of):
    with pytest.raises(LakeError, match=r"python -m harness init-lake --as-of"):
        curated_file(tmp_path / "lake", as_of)


# TC-006 (D-5)
def test_lake_root_comes_from_the_lake_section_and_defaults_to_data_lake(tmp_path):
    base = 'default_model = "local"\n[models.local]\nprovider = "openai_compatible"\nmodel = "m"\napi_key = "k"\n'
    (tmp_path / "plain.toml").write_text(base)
    (tmp_path / "set.toml").write_text(base + '[lake]\nroot = "elsewhere/lake"\n')
    assert load_config(tmp_path / "plain.toml").lake_root == tmp_path.resolve() / "data" / "lake"
    assert load_config(tmp_path / "set.toml").lake_root == tmp_path.resolve() / "elsewhere" / "lake"


# ---- The agent on a curated file: tools, loop, stamp and command line (T-003) ----

GD_001_VALUE = GOLDEN["GD-001"]  # EMEA March 2026 net revenue as of 2026-05-14
EMEA_MARCH = {"metric": "net_revenue", "where": {"region": "EMEA"}, "from": "2026-03-01", "to": "2026-03-31"}
CATEGORY_SQL = ("SELECT p.category, SUM(l.line_revenue) AS revenue FROM fact_order_lines l "
                "JOIN dim_product p USING (product_id) WHERE l.status = 'completed' "
                "AND l.order_date BETWEEN DATE '2026-03-01' AND DATE '2026-03-31' GROUP BY p.category ORDER BY revenue DESC")


@pytest.fixture
def lake_con(curated_lake):
    connection = connect(curated_lake[MAY_14])
    yield connection
    connection.close()


@pytest.fixture
def toolbox(lake_con, limits):
    return Toolbox(lake_con, limits, load_metrics(PROJECT_METRICS), MAY_14)


def payload(outcome):
    assert not outcome.is_error, outcome.content
    return json.loads(outcome.content)


def answer_turn(value, ids, text="EMEA March net revenue was 399,970.56."):
    return call("submit_answer", answer=text, headline_value=value, evidence_query_ids=list(ids), caveats=[])


# TC-030 (R-005)
def test_query_metric_stores_a_citable_query_and_notes_its_id(toolbox, limits, tmp_path):
    body = payload(toolbox.call("query_metric", EMEA_MARCH))
    assert (body["query_id"], body["metric"], body["columns"]) == ("q1", "net_revenue", ["value"])
    assert body["preview"] == [[GD_001_VALUE]]
    assert toolbox.metric_query_ids == {"q1"}
    assert body["warnings"] == checks.check_result(toolbox.queries["q1"])
    result = run_agent(ScriptedSession([answer_turn(GD_001_VALUE, ["q1"])]), toolbox, limits,
                       Trace(tmp_path, "t", echo=False))
    assert result.status == "answered"


def test_query_metric_warnings_come_from_the_result_only(toolbox):
    # Issue 0002: an unknown value is now refused, so the empty result comes from two known values that never meet.
    nowhere = {**EMEA_MARCH, "where": {"region": "EMEA", "country": "US"}, "slice_by": ["region"]}
    body = payload(toolbox.call("query_metric", nowhere))
    assert body["warnings"] == [checks.check_result(toolbox.queries["q1"])[0]] and "no rows" in body["warnings"][0]


# TC-031 (R-006, R-012)
def test_table_tools_show_the_seven_curated_views(toolbox):
    tables = [row["table"] for row in payload(toolbox.call("list_tables", {}))["tables"]]
    assert tables == ["fact_orders", "fact_order_lines", "fact_refunds", "dim_customer", "dim_product",
                      "dim_date", "freshness"]
    columns = [column["name"] for column in payload(toolbox.call("describe_table", {"table": "fact_order_lines"}))["columns"]]
    assert {"order_date", "status", "channel", "customer_id"} <= set(columns)
    gone = toolbox.call("get_metric_definition", {"metric": "net_revenue"})
    assert gone.is_error and gone.content.startswith("Unknown tool 'get_metric_definition'")


# TC-032 (R-012, D-9)
def test_lints_read_curated_names():
    status = checks.lint_sql("SELECT SUM(net_amount) FROM fact_orders")
    assert status == [f"fact_orders.status is never filtered. {TABLES['fact_orders']['notes']}"]
    fan_out = checks.lint_sql("SELECT SUM(l.line_revenue) - SUM(r.amount) FROM fact_order_lines l "
                              "JOIN fact_refunds r USING (order_id)")
    assert len(fan_out) == 1 and fan_out[0].startswith("Possible fan-out: fact_order_lines")
    assert checks.lint_sql("SELECT SUM(net_amount) FROM fact_orders WHERE status = 'completed'") == []


# TC-033 (R-009, D-7)
@pytest.mark.parametrize("cited, caveat", [(["q1"], True), (["q2"], False), (["q1", "q2"], False)])
def test_free_sql_caveat_only_when_every_cited_query_is_run_sql(toolbox, cited, caveat):
    toolbox.call("run_sql", {"sql": "SELECT 1 AS one", "purpose": "own"})
    toolbox.call("query_metric", EMEA_MARCH)
    answer = {"answer": "Text.", "headline_value": 1, "evidence_query_ids": cited, "caveats": ["Mine."]}
    result = stamped(answer, toolbox)
    assert result["answer"] == "Text. As of 2026-05-14." and result["as_of"] == "2026-05-14"
    assert result["caveats"] == (["Mine.", FREE_SQL_CAVEAT] if caveat else ["Mine."])


# TC-034 (R-003, GD-008 through the loop)
def test_a_request_past_the_as_of_date_is_a_counted_tool_error_and_the_run_goes_on(toolbox, limits, tmp_path):
    june = {**EMEA_MARCH, "from": "2026-06-01", "to": "2026-06-30"}
    turns = [call("query_metric", **june), call("query_metric", **EMEA_MARCH), answer_turn(GD_001_VALUE, ["q1"])]
    session = ScriptedSession(turns)
    result = run_agent(session, toolbox, limits, Trace(tmp_path, "t", echo=False))
    (refusal,) = session.tool_results[0]
    assert refusal.is_error and refusal.content == "to 2026-06-30 is after the as-of date 2026-05-14; the data stops there."
    assert result.status == "answered" and result.tool_errors == 1


# TC-035 (N-3, I-6)
def test_the_curated_connection_is_read_only(lake_con):
    for statement in ("CREATE TABLE x (a INTEGER)", "INSERT INTO fact_refunds VALUES (0, 0, DATE '2026-01-01', 1)"):
        with pytest.raises(duckdb.Error):
            lake_con.execute(statement)
    assert lake_con.execute("SELECT COUNT(*) FROM fact_orders").fetchone()[0] > 0


# TC-SEC-04b (F-2)
@pytest.mark.parametrize("bad", [
    {**EMEA_MARCH, "where": {"region": {"nested": 1}}},
    {**EMEA_MARCH, "metric": 5},
    {**EMEA_MARCH, "slice_by": "region"},
    {**EMEA_MARCH, "share_of_total": "yes"},
    {"metric": "net_revenue"},
])
def test_a_bad_type_is_one_tool_error(toolbox, bad):
    outcome = toolbox.call("query_metric", bad)
    assert outcome.is_error and "\n" not in outcome.content and toolbox.queries == {}


def test_an_unexpected_failure_in_query_metric_is_a_traced_counted_tool_error(monkeypatch, toolbox, limits, tmp_path):
    def broken(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr("harness.tools.run_metric", broken)
    session = ScriptedSession([call("query_metric", **EMEA_MARCH), call("run_sql", sql="SELECT 1 AS one", purpose="x"),
                               answer_turn(1, ["q1"], "One.")])
    result = run_agent(session, toolbox, limits, Trace(tmp_path, "t", echo=False))
    assert session.tool_results[0][0].content == "query_metric failed: RuntimeError: boom"
    assert result.tool_errors == 1 and result.status == "answered"
    events = [json.loads(line) for line in next(tmp_path.glob("*.jsonl")).read_text().splitlines()]
    assert any(event["kind"] == "tool_result" and event["is_error"] and event["name"] == "query_metric"
               for event in events)


# TC-SEC-06 (F-4): the model obeys an instruction hidden in data; the metric tool still refuses.
def test_injected_slice_and_where_key_are_refused_before_any_sql(monkeypatch, toolbox):
    ran = []
    monkeypatch.setattr("harness.metric_query.run_query", lambda *args: ran.append(args))
    for injected in ({**EMEA_MARCH, "slice_by": ["name"]},
                     {**EMEA_MARCH, "where": {"region = 'EMEA' OR 1=1 --": "x"}},
                     {**EMEA_MARCH, "slice_by": ["region); DROP TABLE fact_orders; --"]}):
        outcome = toolbox.call("query_metric", injected)
        assert outcome.is_error and "cannot be sliced by" in outcome.content
    assert ran == [] and toolbox.queries == {}


# ---- Command line (E2E-001..005) ----

def project(tmp_path, curated_lake, days=(MAY_14,), metrics_text=None):
    """A project folder: harness.toml with a [lake] root, metrics.toml, and its own lake with the chosen curated files.

    Built, not copied: a curated file's views read its own lake's clean layer, and the
    connection may read nothing outside that lake (issue 0001).
    """
    (tmp_path / "lake" / "curated").mkdir(parents=True)
    for day in days:
        build_lake(tmp_path / "lake", day)
    (tmp_path / "metrics.toml").write_text(metrics_text or PROJECT_METRICS.read_text())
    config_file = tmp_path / "harness.toml"
    config_file.write_text('default_model = "local"\n[lake]\nroot = "lake"\n[models.local]\n'
                           'provider = "openai_compatible"\nmodel = "m"\napi_key = "sk-test-SECRET"\n')
    return config_file


def run_command(monkeypatch, config_file, turns, *arguments):
    """Run `harness ask` with a scripted model; returns (exit code, the prompts the sessions were opened with)."""
    prompts = []

    def open_scripted(profile, system, tools, question):
        prompts.append(system)
        return ScriptedSession(turns)

    monkeypatch.setattr("harness.app.open_session", open_scripted)
    monkeypatch.setattr("sys.argv", ["harness", "--config", str(config_file), "ask", "EMEA March?", *arguments])
    return main(), prompts


def trace_of(tmp_path):
    (path,) = (tmp_path / "runs").glob("*.jsonl")
    return {event["kind"]: event for event in map(json.loads, path.read_text().splitlines())}


# E2E-001 (R-007, R-008, GD-001 through the loop)
def test_ask_as_of_answers_through_query_metric_with_the_stamp(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    turns = [call("query_metric", **EMEA_MARCH), answer_turn(GD_001_VALUE, ["q1"])]
    code, _ = run_command(monkeypatch, config_file, turns, "--as-of", "2026-05-14")
    printed = capsys.readouterr().out
    assert code == 0
    assert "EMEA March net revenue was 399,970.56. As of 2026-05-14.\n" in printed
    assert FREE_SQL_CAVEAT not in printed
    events = trace_of(tmp_path)
    assert events["run_start"]["as_of"] == events["answer_accepted"]["as_of"] == "2026-05-14"


# E2E-002 (R-007)
@pytest.mark.parametrize("arguments", [(), ("--as-of", "2026-05-14")])
def test_ask_without_a_curated_file_names_init_lake_and_opens_no_session(monkeypatch, tmp_path, curated_lake,
                                                                         capsys, arguments):
    config_file = project(tmp_path, curated_lake, days=())
    code, prompts = run_command(monkeypatch, config_file, [], *arguments)
    printed = capsys.readouterr()
    assert code == 1 and prompts == [] and printed.out == ""
    assert printed.err.count("\n") == 1 and printed.err.startswith("harness: error: ")
    assert "python -m harness init-lake --as-of " in printed.err
    assert not (tmp_path / "runs").exists()


def test_ask_refuses_a_bad_as_of_before_any_path(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    code, prompts = run_command(monkeypatch, config_file, [], "--as-of", "2026-5-14")
    assert code == 1 and prompts == []
    assert "'2026-5-14' is not a date" in capsys.readouterr().err


# E2E-003 (R-009, GD-007)
def test_refused_slice_then_run_sql_gives_the_caveat_and_the_stamp(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake)
    category = {**EMEA_MARCH, "slice_by": ["category"]}
    con = connect(curated_lake[MAY_14])
    try:
        top = con.execute(CATEGORY_SQL).fetchone()[1]
    finally:
        con.close()
    turns = [call("query_metric", **category), call("run_sql", sql=CATEGORY_SQL, purpose="by category"),
             answer_turn(top, ["q1"], "The top category by line revenue led March.")]
    code, _ = run_command(monkeypatch, config_file, turns)
    printed = capsys.readouterr().out
    assert code == 0
    assert "led March. As of 2026-05-14.\n" in printed
    assert f"Caveat: {FREE_SQL_CAVEAT}\n" in printed


# E2E-004 (R-007)
def test_ask_without_as_of_uses_the_newest_curated_file(monkeypatch, tmp_path, curated_lake, capsys):
    config_file = project(tmp_path, curated_lake, days=(APRIL_30, MAY_14))
    turns = [call("query_metric", **EMEA_MARCH), answer_turn(GD_001_VALUE, ["q1"])]
    code, prompts = run_command(monkeypatch, config_file, turns)
    assert code == 0
    assert prompts[0].startswith("You are a data analyst agent. The data is the business as of 2026-05-14:")
    assert "As of 2026-05-14.\n" in capsys.readouterr().out


# E2E-005 (R-001)
def test_ask_with_a_bad_metrics_file_exits_2_naming_the_metric(monkeypatch, tmp_path, curated_lake, capsys):
    bad = PROJECT_METRICS.read_text().replace('measure = "SUM(net_amount)"', 'measure = "AVG(net_amount)"', 1)
    assert bad != PROJECT_METRICS.read_text()
    config_file = project(tmp_path, curated_lake, metrics_text=bad)
    code, prompts = run_command(monkeypatch, config_file, [])
    err = capsys.readouterr().err
    assert code == 2 and prompts == []
    assert err.startswith("harness: error: metrics.toml: metric 'net_revenue'")
