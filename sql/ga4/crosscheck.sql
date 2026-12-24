-- Second, independently written computation of the main control numbers, to compare with
-- overview.sql. It deliberately shares no code with the other files: closed funnel by joins
-- (not window functions), orders by min(timestamp) and a join back (not row_number).
--
-- One output row: one (metric, dimension) pair with the same names as in overview.sql:
-- events, users, sessions, closed_funnel and open_funnel (dimension = step name),
-- valid_orders (n = orders, revenue = once per order at its earliest event).
-- Parameters: @start_suffix, @end_suffix (STRING 'YYYYMMDD', inclusive). The full range of the
-- dataset is 20201101 to 20210131 according to Google's dataset page
-- (developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset); not measured here.
with raw_events as (
  select
    user_pseudo_id,
    event_name,
    event_timestamp,
    (
      select p.value.int_value
      from unnest(event_params) as p
      where p.key = 'ga_session_id' and p.value.int_value is not null
      order by p.value.int_value desc
      limit 1
    ) as session_number,
    ecommerce.transaction_id as order_id,
    ecommerce.purchase_revenue as amount
  from `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  where _table_suffix >= @start_suffix and _table_suffix <= @end_suffix
),
session_events as (
  select user_pseudo_id, session_number, event_name, event_timestamp
  from raw_events
  where user_pseudo_id is not null and session_number is not null
),
reach_1 as (
  select user_pseudo_id, session_number, min(event_timestamp) as reached_at
  from session_events
  where event_name = 'session_start'
  group by user_pseudo_id, session_number
),
reach_2 as (
  select
    r.user_pseudo_id,
    r.session_number,
    min(e.event_timestamp) as reached_at
  from reach_1 as r
  inner join session_events as e
    on e.user_pseudo_id = r.user_pseudo_id and e.session_number = r.session_number
  where e.event_name = 'view_item' and e.event_timestamp >= r.reached_at
  group by r.user_pseudo_id, r.session_number
),
reach_3 as (
  select
    r.user_pseudo_id,
    r.session_number,
    min(e.event_timestamp) as reached_at
  from reach_2 as r
  inner join session_events as e
    on e.user_pseudo_id = r.user_pseudo_id and e.session_number = r.session_number
  where e.event_name = 'add_to_cart' and e.event_timestamp >= r.reached_at
  group by r.user_pseudo_id, r.session_number
),
reach_4 as (
  select
    r.user_pseudo_id,
    r.session_number,
    min(e.event_timestamp) as reached_at
  from reach_3 as r
  inner join session_events as e
    on e.user_pseudo_id = r.user_pseudo_id and e.session_number = r.session_number
  where e.event_name = 'begin_checkout' and e.event_timestamp >= r.reached_at
  group by r.user_pseudo_id, r.session_number
),
reach_5 as (
  select
    r.user_pseudo_id,
    r.session_number,
    min(e.event_timestamp) as reached_at
  from reach_4 as r
  inner join session_events as e
    on e.user_pseudo_id = r.user_pseudo_id and e.session_number = r.session_number
  where e.event_name = 'purchase' and e.event_timestamp >= r.reached_at
  group by r.user_pseudo_id, r.session_number
),
open_sessions as (
  select
    logical_or(event_name = 'session_start') as did_1,
    logical_or(event_name = 'view_item') as did_2,
    logical_or(event_name = 'add_to_cart') as did_3,
    logical_or(event_name = 'begin_checkout') as did_4,
    logical_or(event_name = 'purchase') as did_5
  from session_events
  group by user_pseudo_id, session_number
),
people as (
  select user_pseudo_id
  from raw_events
  where user_pseudo_id is not null
  group by user_pseudo_id
),
order_events as (
  select order_id, event_timestamp, amount
  from raw_events
  where event_name = 'purchase'
    and coalesce(order_id, '') not in ('', '<Other>', '(not set)', '(data deleted)')
),
first_seen as (
  select order_id, min(event_timestamp) as first_at
  from order_events
  group by order_id
),
order_amounts as (
  select max(o.amount) as amount
  from order_events as o
  inner join first_seen as f
    on o.order_id = f.order_id and o.event_timestamp = f.first_at
  group by o.order_id
)
select 'events' as metric, '' as dimension, count(*) as n, cast(null as float64) as revenue
from raw_events
union all
select 'users', '', count(*), cast(null as float64) from people
union all
select 'sessions', '', count(*), cast(null as float64) from open_sessions
union all
select 'closed_funnel', 'session_start', count(*), cast(null as float64) from reach_1
union all
select 'closed_funnel', 'view_item', count(*), cast(null as float64) from reach_2
union all
select 'closed_funnel', 'add_to_cart', count(*), cast(null as float64) from reach_3
union all
select 'closed_funnel', 'begin_checkout', count(*), cast(null as float64) from reach_4
union all
select 'closed_funnel', 'purchase', count(*), cast(null as float64) from reach_5
union all
select 'open_funnel', 'session_start', countif(did_1), cast(null as float64) from open_sessions
union all
select 'open_funnel', 'view_item', countif(did_2), cast(null as float64) from open_sessions
union all
select 'open_funnel', 'add_to_cart', countif(did_3), cast(null as float64) from open_sessions
union all
select 'open_funnel', 'begin_checkout', countif(did_4), cast(null as float64) from open_sessions
union all
select 'open_funnel', 'purchase', countif(did_5), cast(null as float64) from open_sessions
union all
select 'valid_orders', '', count(*), sum(amount) from order_amounts
order by metric, dimension
