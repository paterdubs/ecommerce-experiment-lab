"""The GA4 query texts and their parameters, shared by the commands that run them."""

from typing import Any

from explab import config

SQL_DIR = config.ROOT / "sql" / "ga4"
NAMES = (
    "overview",
    "crosscheck",
    "funnel",
    "user_ratio",
    "traps",
    "step_user_ratio",
    "daily_users",
)
# Queries that also take `@main_start` and `@main_end`.
PERIOD_NAMES = frozenset(("step_user_ratio", "daily_users"))

# First and last daily table of the public sample (inclusive).
START_SUFFIX = "20201101"
END_SUFFIX = "20210131"

# Main analysis period, by session start date: add_to_cart is barely recorded before it.
MAIN_START = "20201126"
MAIN_END = END_SUFFIX

SOURCE_TABLE = "bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*"

# A second way to count days, from the table names instead of the `event_date` column.
DAYS_SQL = f"""
select count(distinct _table_suffix) as n
from `{SOURCE_TABLE}`
where _table_suffix between @start_suffix and @end_suffix
"""


def read_sql(name: str) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")


def date_params(start: str = START_SUFFIX, end: str = END_SUFFIX) -> list[Any]:
    """`@start_suffix` and `@end_suffix`, which every query filters on."""
    from google.cloud import bigquery

    return [
        bigquery.ScalarQueryParameter("start_suffix", "STRING", start),
        bigquery.ScalarQueryParameter("end_suffix", "STRING", end),
    ]


def params_for(name: str) -> list[Any]:
    """The parameters the query file `name` refers to."""
    params = date_params()
    if name in PERIOD_NAMES:
        from google.cloud import bigquery

        params.append(bigquery.ScalarQueryParameter("main_start", "STRING", MAIN_START))
        params.append(bigquery.ScalarQueryParameter("main_end", "STRING", MAIN_END))
    return params
