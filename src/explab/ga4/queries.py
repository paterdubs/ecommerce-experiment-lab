"""The GA4 query texts and their parameters, shared by the commands that run them."""

from typing import Any

from explab import config

SQL_DIR = config.ROOT / "sql" / "ga4"
NAMES = ("overview", "crosscheck", "funnel", "user_ratio", "traps")

# First and last daily table of the public sample (inclusive).
START_SUFFIX = "20201101"
END_SUFFIX = "20210131"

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
