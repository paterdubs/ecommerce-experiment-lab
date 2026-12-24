"""Our own BigQuery SQL on the public GA4 sample, written from the definitions in the design.

Run with `--dry-run` first. Sessions come back with a surrogate user number (never the
identifier) and are kept in the work folder only; the raw rows are not committed.

    uv run --no-sync --env-file .env python reports/audit/ga4_bigquery.py --dry-run
    uv run --no-sync --env-file .env python reports/audit/ga4_bigquery.py
"""

from __future__ import annotations

import sys

import pandas as pd
from common import WORK, save

from explab.ga4.client import connect

TABLE = "`bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`"
SPAN = "_table_suffix between '20201101' and '20210131'"
STEPS = ("session_start", "view_item", "add_to_cart", "begin_checkout", "purchase")
UNKNOWN = "('', '<Other>', '(not set)', '(data deleted)')"

SESSIONS = f"""
with ev as (
  select
    user_pseudo_id as uid,
    (select value.int_value from unnest(event_params) where key = 'ga_session_id') as sid,
    event_timestamp as ts,
    event_date as day,
    event_name as name,
    device.category as device,
    traffic_source.source as source,
    traffic_source.medium as medium
  from {TABLE}
  where {SPAN}
),
s as (
  select
    uid, sid,
    array_agg(struct(day, device, source, medium) order by ts limit 1)[offset(0)] as head,
    array_agg(if(name = 'session_start', ts, null) ignore nulls) as a1,
    array_agg(if(name = 'view_item', ts, null) ignore nulls) as a2,
    array_agg(if(name = 'add_to_cart', ts, null) ignore nulls) as a3,
    array_agg(if(name = 'begin_checkout', ts, null) ignore nulls) as a4,
    array_agg(if(name = 'purchase', ts, null) ignore nulls) as a5
  from ev
  group by uid, sid
),
c1 as (select *, (select min(x) from unnest(a1) x) as t1 from s),
c2 as (select *, (select min(x) from unnest(a2) x where x >= t1) as t2 from c1),
c3 as (select *, (select min(x) from unnest(a3) x where x >= t2) as t3 from c2),
c4 as (select *, (select min(x) from unnest(a4) x where x >= t3) as t4 from c3),
c5 as (select *, (select min(x) from unnest(a5) x where x >= t4) as t5 from c4)
select
  dense_rank() over (order by uid) as u,
  cast(head.day as int64) as day,
  head.device as device,
  if(head.source is null or head.medium is null
     or head.source in {UNKNOWN} or head.medium in {UNKNOWN},
     'unknown', concat(head.source, ' / ', head.medium)) as channel,
  t1, t2, t3, t4, t5,
  array_length(a1) > 0 as o1, array_length(a2) > 0 as o2, array_length(a3) > 0 as o3,
  array_length(a4) > 0 as o4, array_length(a5) > 0 as o5
from c5
"""

TOTALS = f"""
with ev as (
  select
    user_pseudo_id as uid,
    (select value.int_value from unnest(event_params) where key = 'ga_session_id') as sid,
    event_timestamp as ts,
    event_date as day,
    event_name as name,
    traffic_source.source as source,
    traffic_source.medium as medium,
    ecommerce.transaction_id as tx,
    ecommerce.purchase_revenue_in_usd as revenue
  from {TABLE}
  where {SPAN}
),
marked as (
  select *,
    (tx is null or tx in {UNKNOWN}) as no_id,
    (source is null or medium is null or source in {UNKNOWN} or medium in {UNKNOWN}) as hidden
  from ev
),
per_user as (
  select
    uid,
    count(distinct concat(ifnull(source, '?'), ' / ', ifnull(medium, '?'))) as pairs,
    count(distinct if(hidden, null, concat(source, ' / ', medium))) as clear_pairs
  from marked group by uid
),
per_order as (
  select tx, count(*) as events, count(distinct uid) as users, sum(revenue) as total,
    array_agg(ifnull(revenue, 0) order by ts limit 1)[offset(0)] as first_revenue
  from marked where name = 'purchase' and not no_id group by tx
),
per_day as (
  select day, countif(name = 'view_item') as views, countif(name = 'add_to_cart') as carts
  from marked group by day
)
select 'events' as item, cast(count(*) as float64) as value from marked
union all select 'users', count(*) from per_user
union all select 'days', count(*) from per_day
union all select 'sessions', count(distinct concat(uid, ':', cast(sid as string))) from marked
union all select 'session_ids_alone', count(distinct sid) from marked
union all select 'events_without_key', countif(uid is null or sid is null) from marked
union all select 'users_multi_source', countif(pairs > 1) from per_user
union all select 'users_multi_clear_source', countif(clear_pairs > 1) from per_user
union all select 'orders', count(*) from per_order
union all select 'order_revenue', sum(first_revenue) from per_order
union all select 'order_events', sum(events) from per_order
union all select 'order_revenue_all_events', sum(total) from per_order
union all select 'orders_two_users', countif(users > 1) from per_order
union all select 'purchase_events', countif(name = 'purchase') from marked
union all select 'purchase_events_without_id', countif(name = 'purchase' and no_id) from marked
union all select 'revenue_without_id', sum(if(name = 'purchase' and no_id, revenue, 0)) from marked
union all select 'revenue_all_events', sum(if(name = 'purchase', revenue, 0)) from marked
union all select concat('views_', day), views from per_day
union all select concat('carts_', day), carts from per_day
"""


def main() -> None:
    dry = "--dry-run" in sys.argv
    client = connect()
    billed = {}
    for name, sql in (("sessions", SESSIONS), ("totals", TOTALS)):
        result = client.run_query(sql, dry_run_only=dry)
        billed[name] = {"estimated": result.estimated_bytes, "billed": result.billed_bytes}
        if dry:
            continue
        frame = pd.DataFrame(list(result.rows))
        if name == "sessions":
            WORK.mkdir(parents=True, exist_ok=True)
            frame.to_parquet(WORK / "sessions.parquet", index=False)
            print("session rows", len(frame))
        else:
            save("ga4_totals", dict(zip(frame["item"], frame["value"], strict=False)))
            print(frame[~frame["item"].str.match("views_|carts_")].to_string(index=False))
    if not dry:
        save("ga4_bytes", billed)


if __name__ == "__main__":
    main()
