"""Tests of the GA4 queries in `sql/ga4/`, without any network access.

Each query is parsed with sqlglot in the BigQuery dialect, translated to DuckDB and run on
the self-made fixture `ga4_events_mini.jsonl`; the answers are compared with `expected.json`.

What this proves: the logic of the queries (session key, funnel order, orders, unknown
values). What it does NOT prove: that BigQuery accepts them, what they cost to scan, or how
the real `events_*` tables behave. sqlglot is not the BigQuery parser and DuckDB is not the
BigQuery engine; only a dry run and a real run against BigQuery can show those.

Differences from BigQuery in this setup: the wildcard table is replaced by a fixture table
`events` whose `_table_suffix` column is filled from `event_date` (BigQuery takes it from the
table name). Everything else is translated by sqlglot alone.
"""

import json
import re
from collections import defaultdict
from pathlib import Path

import duckdb
import pytest
import sqlglot
from sqlglot import exp

from explab.stats.ratio import ratio_from_table

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql" / "ga4"
FIXTURES = ROOT / "tests" / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text(encoding="utf-8"))["ga4"]
EVENTS = [
    json.loads(line)
    for line in (FIXTURES / EXPECTED["file"]).read_text(encoding="utf-8").splitlines()
]

SOURCE_PREFIX = "events_"
SOURCE_TABLE = "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"
QUERIES = ("overview", "traps", "funnel", "user_ratio", "crosscheck")
SHARING_QUERIES = ("overview", "traps", "funnel", "user_ratio")
SHARED_START = "-- >>> shared:"
SHARED_END = "-- <<< shared"
FULL_RANGE = {"start_suffix": "20201101", "end_suffix": "20210131"}
PLACEHOLDERS = {"<Other>", "(not set)", "(data deleted)"}
UNKNOWN_KINDS = ("null", "empty", "<Other>", "(not set)", "(data deleted)")

# Every leaf read from the source table. `items` and other columns must not appear.
ALLOWED_SOURCE_COLUMNS = {
    "_table_suffix",
    "event_date",
    "event_timestamp",
    "event_name",
    "user_pseudo_id",
    "event_params",
    "p.key",
    "p.value.int_value",
    "p.value.string_value",
    "device.category",
    "traffic_source.source",
    "traffic_source.medium",
    "ecommerce.transaction_id",
    "ecommerce.purchase_revenue",
}

OUTPUT_COLUMNS = {
    "overview": ["metric", "dimension", "n", "revenue"],
    "traps": ["trap", "metric", "dimension", "n", "amount"],
    "funnel": [
        "session_date",
        "device_category",
        "first_acquisition_channel",
        "step_number",
        "step_name",
        "sessions_closed",
        "sessions_open",
        "n",
    ],
    "user_ratio": ["sessions", "converting_sessions", "users"],
    "crosscheck": ["metric", "dimension", "n", "revenue"],
}


def read_sql(name: str) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


def parse(sql: str) -> exp.Expression:
    statements = sqlglot.parse(sql, read="bigquery")
    assert len(statements) == 1
    return statements[0]


def to_duckdb(sql: str) -> str:
    tree = parse(sql)
    sources = [t for t in tree.find_all(exp.Table) if t.name.startswith(SOURCE_PREFIX)]
    assert sources, "the query reads no events table"
    for table in sources:
        table.replace(exp.table_("events"))
    return tree.sql(dialect="duckdb")


def load(events: list[dict], path: Path) -> duckdb.DuckDBPyConnection:
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    value = (
        "STRUCT(string_value VARCHAR, int_value BIGINT, float_value DOUBLE, double_value DOUBLE)"
    )
    columns = {
        "event_date": "VARCHAR",
        "event_timestamp": "BIGINT",
        "event_name": "VARCHAR",
        "user_pseudo_id": "VARCHAR",
        "event_params": f"STRUCT(key VARCHAR, value {value})[]",
        "device": "STRUCT(category VARCHAR)",
        "traffic_source": "STRUCT(source VARCHAR, medium VARCHAR, name VARCHAR)",
        "ecommerce": "STRUCT(transaction_id VARCHAR, purchase_revenue DOUBLE)",
    }
    spec = ", ".join(f"{name}: '{kind}'" for name, kind in columns.items())
    connection = duckdb.connect(config={"threads": 2})
    connection.execute(
        "create table events as select *, event_date as _table_suffix "
        f"from read_json('{path.as_posix()}', format='newline_delimited', columns={{{spec}}})"
    )
    return connection


def run(connection, sql: str, params: dict[str, str] = FULL_RANGE) -> list[dict]:
    cursor = connection.execute(to_duckdb(sql), params)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


@pytest.fixture(scope="module")
def connection(tmp_path_factory):
    return load(EVENTS, tmp_path_factory.mktemp("ga4") / "events.jsonl")


@pytest.fixture(scope="module")
def results(connection):
    return {name: run(connection, read_sql(name)) for name in QUERIES}


def metrics(rows: list[dict]) -> dict[str, dict[str, dict]]:
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for row in rows:
        out[row["metric"]][row["dimension"]] = row
    return out


def by_step(rows: dict[str, dict]) -> list[int]:
    return [rows[step]["n"] if step in rows else 0 for step in EXPECTED["steps"]]


def funnel_totals(rows: list[dict], key: str) -> dict[str, dict]:
    totals: dict[str, dict] = {}
    for row in rows:
        group = totals.setdefault(row[key], {"sessions": 0, "closed": [0] * 5, "open": [0] * 5})
        step = row["step_number"] - 1
        assert row["step_name"] == EXPECTED["steps"][step]
        group["closed"][step] += row["sessions_closed"]
        group["open"][step] += row["sessions_open"]
        if step == 0:
            group["sessions"] += row["n"]
    return totals


@pytest.fixture(scope="module")
def answers(results):
    """Everything `expected.json` states, read from the query results."""
    overview = metrics(results["overview"])

    def single(metric):
        return overview[metric][""]["n"]

    def per_dimension(metric):
        return {dimension: row["n"] for dimension, row in overview[metric].items()}

    session_values = {
        row["dimension"]: row["n"] for row in results["traps"] if row["metric"] == "session_values"
    }

    def unknown(field):
        return {
            kind: session_values[f"{field}: {kind}"]
            for kind in UNKNOWN_KINDS
            if f"{field}: {kind}" in session_values
        }

    funnel = results["funnel"]
    invalid = overview["events_without_valid_transaction_id"]
    by_date = funnel_totals(funnel, "session_date")
    total = funnel_totals([{**row, "all": "all"} for row in funnel], "all")["all"]
    assert total["closed"] == by_step(overview["closed_funnel"])
    assert total["open"] == by_step(overview["open_funnel"])
    return {
        "events": single("events"),
        "users": single("users"),
        "users_with_a_session": single("users_with_a_session"),
        "dates": sorted(overview["events_by_date"]),
        "events_by_date": per_dimension("events_by_date"),
        "events_by_name": per_dimension("events_by_name"),
        "events_without_ga_session_id": single("events_without_ga_session_id"),
        "sessions": single("sessions"),
        "sessions_if_keyed_by_ga_session_id_only": single(
            "sessions_if_keyed_by_ga_session_id_only"
        ),
        "sessions_by_start_date": per_dimension("sessions_by_start_date"),
        "steps": [r["step_name"] for r in funnel[:5]],
        "closed_funnel": total["closed"],
        "open_funnel": total["open"],
        "closed_funnel_by_start_date": {date: g["closed"] for date, g in by_date.items()},
        "by_device": funnel_totals(funnel, "device_category"),
        "unknown_device_sessions": unknown("device_category"),
        "by_first_acquisition": funnel_totals(funnel, "first_acquisition_channel"),
        "unknown_source_sessions": unknown("source"),
        "orders": {
            "purchase_events": single("purchase_events"),
            "distinct_valid_transaction_ids": single("valid_orders"),
            "events_with_valid_transaction_id": single("events_with_valid_transaction_id"),
            "duplicate_events": single("duplicate_events"),
            "events_without_valid_transaction_id": {k: row["n"] for k, row in invalid.items()},
            "revenue_valid_orders": overview["valid_orders"][""]["revenue"],
            "revenue_events_without_valid_id": sum(row["revenue"] for row in invalid.values()),
            "revenue_duplicate_events": overview["duplicate_events"][""]["revenue"],
            "revenue_all_purchase_events": overview["purchase_events"][""]["revenue"],
        },
        # The query names the column after the `ratio_from_table` argument.
        "user_ratio": [
            {
                "sessions": r["sessions"],
                "purchase_sessions": r["converting_sessions"],
                "users": r["users"],
            }
            for r in results["user_ratio"]
        ],
    }


@pytest.mark.parametrize("key", [key for key in EXPECTED if key != "file"])
def test_answer_matches_expected(answers, key):
    assert answers[key] == EXPECTED[key]


def test_every_expected_answer_is_checked(answers):
    assert set(answers) == set(EXPECTED) - {"file"}


def test_crosscheck_agrees_with_overview(results):
    overview = metrics(results["overview"])
    second = metrics(results["crosscheck"])
    assert set(second) == {
        "events",
        "users",
        "sessions",
        "closed_funnel",
        "open_funnel",
        "valid_orders",
    }
    for metric, rows in second.items():
        assert rows == overview[metric], metric


def test_trap_measurements(results):
    traps = {(r["metric"], r["dimension"]): (r["n"], r["amount"]) for r in results["traps"]}
    counts = {
        ("sessions_with_param_source", ""): 1,
        ("sessions_param_source_differs", ""): 1,
        ("users_with_several_first_acquisitions", ""): 0,
        ("sessions", ""): EXPECTED["sessions"],
        ("sessions_if_keyed_by_ga_session_id_only", ""): 16,
        ("ga_session_ids_shared_by_users", ""): 2,
        ("sessions_without_session_start", ""): 1,
        ("sessions_spanning_several_dates", ""): 1,
        ("sessions_with_equal_step_timestamps", ""): 1,  # s9
        ("sessions_with_purchase_outside_closed_funnel", ""): 3,  # s6, s12, s13
        ("events_without_ga_session_id", "add_to_cart"): 1,
        ("events_without_ga_session_id", "user_engagement"): 1,
        ("transaction_ids_in_several_sessions", ""): 1,  # T-005
        ("transaction_ids_of_several_users", ""): 0,
    }
    assert {key: traps[key][0] for key in counts} == counts
    assert traps[("duplicate_events", "")] == (2, 65.0)
    assert traps[("distinct_valid_transaction_ids", "")] == (6, 225.0)
    assert traps[("events_without_valid_transaction_id", "")] == (4, 65.0)


def test_user_ratio_feeds_the_delta_method(results):
    rows = results["user_ratio"]
    estimate = ratio_from_table(
        **{name: [r[name] for r in rows] for name in OUTPUT_COLUMNS["user_ratio"]}
    )
    assert (estimate.n_users, estimate.total_sessions) == (14, 18)
    assert estimate.ratio == pytest.approx(10 / 18)


def test_suffix_parameters_limit_the_dates(connection):
    day = {"start_suffix": "20201102", "end_suffix": "20201102"}
    for name in ("overview", "crosscheck"):
        rows = metrics(run(connection, read_sql(name), day))
        assert rows["events"][""]["n"] == EXPECTED["events_by_date"]["20201102"]


def test_row_order_does_not_change_the_results(results, tmp_path):
    reordered = load(EVENTS[::-1], tmp_path / "reversed.jsonl")
    for name in QUERIES:
        assert run(reordered, read_sql(name)) == results[name], name


def event(user, session, ts, name, device="mobile", source="google", medium="organic", order=None):
    int_value = {"string_value": None, "int_value": session}
    return {
        "event_date": "20201101",
        "event_timestamp": ts,
        "event_name": name,
        "user_pseudo_id": user,
        "event_params": [{"key": "ga_session_id", "value": int_value}],
        "device": {"category": device},
        "traffic_source": {"source": source, "medium": medium},
        "ecommerce": {"transaction_id": order, "purchase_revenue": 1.0 if order else None},
    }


def test_cases_the_fixture_does_not_have(tmp_path):
    events = [
        event("a", 1, 10, "page_view", device="desktop"),
        event("a", 1, 10, "session_start", device="tablet"),
        event(None, 1, 11, "view_item"),
        event("a", None, 12, "purchase", order="(data deleted)"),
        event("b", 1, 13, "session_start", source="(data deleted)"),
    ]
    connection = load(events, tmp_path / "edge.jsonl")
    funnel = run(connection, read_sql("funnel"))
    # Tie on the first timestamp: session_start decides the device.
    assert {r["device_category"] for r in funnel} == {"tablet", "mobile"}
    traps = {(r["metric"], r["dimension"]): r["n"] for r in run(connection, read_sql("traps"))}
    assert traps[("sessions_with_ambiguous_first_event", "")] == 1
    assert traps[("events_without_user_pseudo_id", "view_item")] == 1
    assert traps[("purchase_events_without_session_key", "")] == 1
    assert traps[("session_values", "source: (data deleted)")] == 1
    assert traps[("event_values", "transaction_id: (data deleted)")] == 1
    overview = metrics(run(connection, read_sql("overview")))
    assert overview["events_without_user_pseudo_id"][""]["n"] == 1
    assert overview["sessions"][""]["n"] == 2


def test_data_deleted_is_unknown(tmp_path):
    gone = "(data deleted)"
    events = [
        event("a", 1, 10, "session_start", device=gone),
        event("a", 1, 11, "purchase", device=gone, order=gone),
        event("b", 1, 12, "session_start", source=gone, medium=gone),
        event("b", 1, 13, "purchase", source=gone, medium=gone, order=gone),
        event("c", 1, 14, "session_start", medium=gone),
    ]
    connection = load(events, tmp_path / "deleted.jsonl")

    overview = metrics(run(connection, read_sql("overview")))
    assert overview["valid_orders"][""]["n"] == 0
    assert overview["valid_orders"][""]["revenue"] == 0
    assert overview["events_with_valid_transaction_id"][""]["n"] == 0
    invalid = overview["events_without_valid_transaction_id"]
    assert {kind: row["n"] for kind, row in invalid.items()} == {gone: 2}
    assert metrics(run(connection, read_sql("crosscheck")))["valid_orders"][""]["n"] == 0

    funnel = run(connection, read_sql("funnel"))
    devices = funnel_totals(funnel, "device_category")
    assert {name: g["sessions"] for name, g in devices.items()} == {"unknown": 1, "mobile": 2}
    channels = funnel_totals(funnel, "first_acquisition_channel")
    # "c" has a known source and only an unknown medium.
    assert {name: g["sessions"] for name, g in channels.items()} == {
        "google / organic": 1,
        "unknown": 2,
    }

    traps = {(r["metric"], r["dimension"]): r["n"] for r in run(connection, read_sql("traps"))}
    assert traps[("distinct_valid_transaction_ids", "")] == 0
    assert traps[("events_without_valid_transaction_id", "")] == 2
    assert traps[("sessions_partly_unknown_channel", "medium")] == 1
    assert traps[("sessions_partly_unknown_channel", "source")] == 0
    assert traps[("session_values", f"medium: {gone}")] == 2


# --- Mutations: a plausible mistake in the SQL must change the answers. ---


def mutate(sql: str, old: str, new: str) -> str:
    assert old in sql, f"mutation target not found: {old}"
    return sql.replace(old, new)


def closed_and_sessions(connection, sql):
    rows = metrics(run(connection, sql))
    return by_step(rows["closed_funnel"]), rows["sessions"][""]["n"]


def test_mutation_session_keyed_by_session_id_only(connection):
    sql = mutate(
        read_sql("overview"),
        "  from base_events\n  where user_pseudo_id is not null",
        "  from (select * replace ('one' as user_pseudo_id) from base_events) as b\n"
        "  where user_pseudo_id is not null",
    )
    assert closed_and_sessions(connection, sql) == ([15, 12, 10, 9, 8], 16)


def test_mutation_strictly_later_timestamps(connection):
    sql = mutate(read_sql("overview"), "event_timestamp >= t", "event_timestamp > t")
    assert closed_and_sessions(connection, sql) == ([17, 14, 9, 8, 7], 18)


def test_mutation_orders_not_deduplicated(connection):
    sql = mutate(read_sql("overview"), "id_status = 'valid' and id_rank = 1", "id_status = 'valid'")
    orders = metrics(run(connection, sql))["valid_orders"][""]
    assert (orders["n"], orders["revenue"]) == (8, 290.0)


# --- Static checks on the SQL text. ---


def test_all_query_files_are_covered():
    assert sorted(path.stem for path in SQL_DIR.glob("*.sql")) == sorted(QUERIES)


def source_selects(tree):
    for select in tree.find_all(exp.Select):
        source = select.args.get("from_") or select.args.get("from")
        table = source.this if source is not None else None
        if isinstance(table, exp.Table) and table.name.startswith(SOURCE_PREFIX):
            yield select


@pytest.mark.parametrize("name", QUERIES)
def test_query_is_a_single_read_only_select(name):
    tree = parse(read_sql(name))
    assert isinstance(tree, (exp.Select, exp.Union))
    writes = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter)
    assert not list(tree.find_all(*writes, exp.TruncateTable, exp.Command, exp.Into))


@pytest.mark.parametrize("name", QUERIES)
def test_source_is_filtered_by_parameters_and_only_allowed_columns(name):
    tree = parse(read_sql(name))
    selects = list(source_selects(tree))
    source_tables = [t for t in tree.find_all(exp.Table) if t.name.startswith(SOURCE_PREFIX)]
    assert selects and len(selects) == len(source_tables)
    for table in source_tables:
        assert ".".join(part.name for part in table.parts) == SOURCE_TABLE
    for select in selects:
        where = select.args["where"].sql(dialect="bigquery")
        assert "_table_suffix" in where.lower()
        assert "@start_suffix" in where and "@end_suffix" in where
        read = {".".join(part.name for part in c.parts) for c in select.find_all(exp.Column)}
        assert read <= ALLOWED_SOURCE_COLUMNS, read - ALLOWED_SOURCE_COLUMNS
    assert set(re.findall(r"@(\w+)", tree.sql(dialect="bigquery"))) == set(FULL_RANGE)


@pytest.mark.parametrize("name", QUERIES)
def test_no_select_star(name):
    for star in parse(read_sql(name)).find_all(exp.Star):
        assert isinstance(star.parent, exp.Count), star.parent.sql()


@pytest.mark.parametrize("name", QUERIES)
def test_output_has_aggregates_only(results, name):
    assert list(results[name][0]) == OUTPUT_COLUMNS[name]
    identifiers = {e["user_pseudo_id"] for e in EVENTS}
    identifiers |= {e["ecommerce"]["transaction_id"] for e in EVENTS}
    identifiers -= {None, ""} | PLACEHOLDERS
    values = [str(value) for row in results[name] for value in row.values()]
    assert not [v for v in values if any(identifier in v for identifier in identifiers)]


def test_shared_session_block_is_identical():
    blocks = set()
    for name in SHARING_QUERIES:
        sql = read_sql(name)
        assert sql.count(SHARED_START) == 1 and sql.count(SHARED_END) == 1
        blocks.add(sql[sql.index(SHARED_START) : sql.index(SHARED_END)])
    assert len(blocks) == 1
    # The second computation must not reuse the logic it is meant to check.
    assert SHARED_START not in read_sql("crosscheck")


@pytest.mark.parametrize("name", QUERIES)
def test_unknown_value_lists_are_the_same(name):
    lists = []
    for node in parse(read_sql(name)).find_all(exp.In):
        values = {e.this for e in node.expressions if isinstance(e, exp.Literal)}
        if values & PLACEHOLDERS:
            lists.append(values)
    assert lists
    for values in lists:
        # NULL and, in some places, the empty string are handled by their own branch.
        assert values - {""} == PLACEHOLDERS
