"""The GA4 queries run by BigQuery itself on the self-made fixture.

The fixture is passed as a query parameter and turned into the nested event table with
`unnest`, so no table is read and nothing is billed. The answers must equal those in
`expected.json`, as they do for the DuckDB translation in `test_ga4_sql.py`.
"""

import pytest
from test_ga4_sql import (
    EVENTS,
    EXPECTED,
    FIXTURE_MAIN,
    FIXTURES,
    FULL_RANGE,
    QUERIES,
    answers,  # noqa: F401 - reused fixture, built on the `results` fixture below
    as_counter,
    as_tuples,
    metrics,
    python_daily_users,
    python_step_user_ratio,
    read_sql,
)

from explab.ga4 import client, queries

pytestmark = pytest.mark.cloud

# `_table_suffix` is a reserved name outside wildcard tables.
SUFFIX = "fixture_suffix"
TABLE = f"""(
  select
    json_value(line, '$.event_date') as event_date,
    cast(json_value(line, '$.event_timestamp') as int64) as event_timestamp,
    json_value(line, '$.event_name') as event_name,
    json_value(line, '$.user_pseudo_id') as user_pseudo_id,
    array(
      select as struct
        json_value(p, '$.key') as key,
        struct(
          json_value(p, '$.value.string_value') as string_value,
          cast(json_value(p, '$.value.int_value') as int64) as int_value
        ) as value
      from unnest(json_query_array(line, '$.event_params')) as p
    ) as event_params,
    struct(json_value(line, '$.device.category') as category) as device,
    struct(
      json_value(line, '$.traffic_source.source') as source,
      json_value(line, '$.traffic_source.medium') as medium
    ) as traffic_source,
    struct(
      json_value(line, '$.ecommerce.transaction_id') as transaction_id,
      cast(json_value(line, '$.ecommerce.purchase_revenue') as float64) as purchase_revenue
    ) as ecommerce,
    json_value(line, '$.event_date') as {SUFFIX}
  from unnest(@events) as line
)"""


def on_fixture(sql: str) -> str:
    source = f"`{queries.SOURCE_TABLE}`"
    assert source in sql and "_table_suffix" in sql
    return sql.replace(source, TABLE).replace("_table_suffix", SUFFIX)


@pytest.fixture(scope="module")
def results():
    from google.cloud import bigquery

    lines = (FIXTURES / EXPECTED["file"]).read_text(encoding="utf-8")
    params = queries.date_params(FULL_RANGE["start_suffix"], FULL_RANGE["end_suffix"])
    params.append(bigquery.ArrayQueryParameter("events", "STRING", lines.splitlines()))
    main = [bigquery.ScalarQueryParameter(k, "STRING", v) for k, v in FIXTURE_MAIN.items()]
    connection = client.connect()
    return {
        name: list(
            connection.run_query(
                on_fixture(read_sql(name)),
                params=params + main if name in queries.PERIOD_NAMES else params,
            ).rows
        )
        for name in QUERIES
    }


def test_step_user_ratio(results):
    expected = python_step_user_ratio(EVENTS, *FIXTURE_MAIN.values())
    assert as_counter(results["step_user_ratio"]) == expected


def test_daily_users(results):
    expected = python_daily_users(EVENTS, *FIXTURE_MAIN.values(), FULL_RANGE["end_suffix"])
    assert as_tuples(results["daily_users"]) == expected


@pytest.mark.parametrize("key", [key for key in EXPECTED if key != "file"])
def test_answer_matches_expected(answers, key):  # noqa: F811
    assert answers[key] == EXPECTED[key]


def test_crosscheck_agrees_with_overview(results):
    overview = metrics(results["overview"])
    for metric, rows in metrics(results["crosscheck"]).items():
        assert rows == overview[metric], metric


def test_trap_measurements(results):
    traps = {(r["metric"], r["dimension"]): (r["n"], r["amount"]) for r in results["traps"]}

    assert traps[("sessions", "")][0] == EXPECTED["sessions"]
    assert traps[("sessions_if_keyed_by_ga_session_id_only", "")][0] == 16
    assert traps[("duplicate_events", "")] == (2, 65.0)
    assert traps[("distinct_valid_transaction_ids", "")] == (6, 225.0)
    assert traps[("events_without_valid_transaction_id", "")] == (4, 65.0)
    identifiers = {e["user_pseudo_id"] for e in EVENTS} - {None}
    assert not identifiers & {str(v) for rows in results.values() for r in rows for v in r.values()}
