-- Overview and control numbers.
--
-- One output row: one (metric, dimension) pair. n is a count; revenue is filled only for the
-- order metrics. A combination that never occurs has no row (read it as 0).
--   events, users, events_without_ga_session_id, events_without_user_pseudo_id   dimension ''
--   events_by_date        dimension = event_date
--   events_by_name        dimension = event_name
--   sessions, users_with_a_session, sessions_if_keyed_by_ga_session_id_only      dimension ''
--   sessions_by_start_date   dimension = date of the first event of the session
--   closed_funnel, open_funnel   dimension = step name, n = sessions
--   purchase_events (revenue = all purchase events), valid_orders (n = distinct
--   transaction_id, revenue = once per order, at its earliest event),
--   events_with_valid_transaction_id, duplicate_events (later events of a counted order)
--   events_without_valid_transaction_id   dimension = null, empty, <Other>, (not set) or (data deleted)
-- A tie on the earliest timestamp of an order takes the largest revenue.
-- Parameters: @start_suffix, @end_suffix (STRING 'YYYYMMDD', inclusive). The full range of the
-- dataset is 20201101 to 20210131 according to Google's dataset page
-- (developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset); not measured here.
-- >>> shared: session building (identical in every file that has these markers)
-- A session is (user_pseudo_id, ga_session_id); ga_session_id alone is only unique per user.
-- Events missing either key belong to no session (overview.sql and traps.sql count them).
-- Closed funnel: t1 is the first session_start, t(k) the earliest event of step k at or
-- after t(k-1); equal timestamps count as in order. Open funnel (has_k): the session has the
-- event at all. Day, device and first acquisition channel come from the first event. Events
-- tied on the first timestamp are ordered: session_start first, then event_name,
-- event_date, device, source, medium, so the choice never depends on storage order.
-- traffic_source is the FIRST acquisition of the user, not the source of the session.
with base_events as (
  select
    event_date,
    event_timestamp,
    event_name,
    user_pseudo_id,
    (
      select max(p.value.int_value) from unnest(event_params) as p where p.key = 'ga_session_id'
    ) as ga_session_id,
    device.category as device_raw,
    traffic_source.source as source_raw,
    traffic_source.medium as medium_raw,
    ecommerce.transaction_id as transaction_id,
    ecommerce.purchase_revenue as purchase_revenue
  from `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  where _table_suffix between @start_suffix and @end_suffix
),
keyed_events as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw,
    row_number() over (
      partition by user_pseudo_id, ga_session_id
      order by
        event_timestamp, if(event_name = 'session_start', 0, 1), event_name, event_date,
        device_raw, source_raw, medium_raw
    ) as event_order
  from base_events
  where user_pseudo_id is not null and ga_session_id is not null
),
step_1 as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw, event_order,
    min(if(event_name = 'session_start', event_timestamp, null))
      over (partition by user_pseudo_id, ga_session_id) as t1
  from keyed_events
),
step_2 as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw, event_order, t1,
    min(if(event_name = 'view_item' and event_timestamp >= t1, event_timestamp, null))
      over (partition by user_pseudo_id, ga_session_id) as t2
  from step_1
),
step_3 as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw, event_order, t1, t2,
    min(if(event_name = 'add_to_cart' and event_timestamp >= t2, event_timestamp, null))
      over (partition by user_pseudo_id, ga_session_id) as t3
  from step_2
),
step_4 as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw, event_order, t1, t2, t3,
    min(if(event_name = 'begin_checkout' and event_timestamp >= t3, event_timestamp, null))
      over (partition by user_pseudo_id, ga_session_id) as t4
  from step_3
),
step_5 as (
  select
    user_pseudo_id, ga_session_id, event_date, event_timestamp, event_name,
    device_raw, source_raw, medium_raw, event_order, t1, t2, t3, t4,
    min(if(event_name = 'purchase' and event_timestamp >= t4, event_timestamp, null))
      over (partition by user_pseudo_id, ga_session_id) as t5
  from step_4
),
session_rows as (
  select
    user_pseudo_id,
    ga_session_id,
    max(if(event_order = 1, event_date, null)) as session_date,
    max(if(event_order = 1, device_raw, null)) as device_raw,
    max(if(event_order = 1, source_raw, null)) as source_raw,
    max(if(event_order = 1, medium_raw, null)) as medium_raw,
    max(t1) as t1,
    max(t2) as t2,
    max(t3) as t3,
    max(t4) as t4,
    max(t5) as t5,
    countif(event_name = 'session_start') > 0 as has_1,
    countif(event_name = 'view_item') > 0 as has_2,
    countif(event_name = 'add_to_cart') > 0 as has_3,
    countif(event_name = 'begin_checkout') > 0 as has_4,
    countif(event_name = 'purchase') > 0 as has_5
  from step_5
  group by user_pseudo_id, ga_session_id
),
sessions as (
  select
    user_pseudo_id,
    ga_session_id,
    session_date,
    device_raw,
    source_raw,
    medium_raw,
    case
      when device_raw is null or device_raw in ('', '<Other>', '(not set)', '(data deleted)')
        then 'unknown'
      else device_raw
    end as device_category,
    case
      when source_raw is null or source_raw in ('', '<Other>', '(not set)', '(data deleted)')
        then 'unknown'
      when medium_raw is null or medium_raw in ('', '<Other>', '(not set)', '(data deleted)')
        then 'unknown'
      else concat(source_raw, ' / ', medium_raw)
    end as first_acquisition_channel,
    t1, t2, t3, t4, t5,
    has_1, has_2, has_3, has_4, has_5,
    if(t1 is null, 0, 1) + if(t2 is null, 0, 1) + if(t3 is null, 0, 1)
      + if(t4 is null, 0, 1) + if(t5 is null, 0, 1) as closed_depth
  from session_rows
)
-- <<< shared
, event_counts as (
  select
    m.metric,
    m.dimension,
    sum(m.n) as n
  from base_events
  cross join
    unnest([
      struct('events' as metric, '' as dimension, 1 as n),
      struct('events_by_date', event_date, 1),
      struct('events_by_name', event_name, 1),
      struct('events_without_ga_session_id', '', if(ga_session_id is null, 1, 0)),
      struct('events_without_user_pseudo_id', '', if(user_pseudo_id is null, 1, 0))
    ]) as m
  group by m.metric, m.dimension
),
user_count as (
  select count(distinct user_pseudo_id) as n from base_events
),
session_counts as (
  select
    m.metric,
    m.dimension,
    sum(m.n) as n
  from sessions
  cross join
    unnest([
      struct('sessions' as metric, '' as dimension, 1 as n),
      struct('sessions_by_start_date', session_date, 1),
      struct('closed_funnel', 'session_start', if(closed_depth >= 1, 1, 0)),
      struct('closed_funnel', 'view_item', if(closed_depth >= 2, 1, 0)),
      struct('closed_funnel', 'add_to_cart', if(closed_depth >= 3, 1, 0)),
      struct('closed_funnel', 'begin_checkout', if(closed_depth >= 4, 1, 0)),
      struct('closed_funnel', 'purchase', if(closed_depth >= 5, 1, 0)),
      struct('open_funnel', 'session_start', if(has_1, 1, 0)),
      struct('open_funnel', 'view_item', if(has_2, 1, 0)),
      struct('open_funnel', 'add_to_cart', if(has_3, 1, 0)),
      struct('open_funnel', 'begin_checkout', if(has_4, 1, 0)),
      struct('open_funnel', 'purchase', if(has_5, 1, 0))
    ]) as m
  group by m.metric, m.dimension
),
session_distinct as (
  select
    count(distinct user_pseudo_id) as users_with_a_session,
    count(distinct ga_session_id) as session_numbers
  from sessions
),
purchases as (
  select
    purchase_revenue,
    case
      when transaction_id is null then 'null'
      when transaction_id = '' then 'empty'
      when transaction_id in ('<Other>', '(not set)', '(data deleted)') then transaction_id
      else 'valid'
    end as id_status,
    row_number() over (
      partition by transaction_id order by event_timestamp, purchase_revenue desc
    ) as id_rank
  from base_events
  where event_name = 'purchase'
),
order_counts as (
  select
    m.metric,
    m.dimension,
    sum(m.n) as n,
    sum(m.revenue) as revenue
  from purchases
  cross join
    unnest([
      struct('purchase_events' as metric, '' as dimension, 1 as n, purchase_revenue as revenue),
      struct(
        'valid_orders', '',
        if(id_status = 'valid' and id_rank = 1, 1, 0),
        if(id_status = 'valid' and id_rank = 1, purchase_revenue, 0)
      ),
      struct(
        'events_with_valid_transaction_id', '',
        if(id_status = 'valid', 1, 0),
        if(id_status = 'valid', purchase_revenue, 0)
      ),
      struct(
        'duplicate_events', '',
        if(id_status = 'valid' and id_rank > 1, 1, 0),
        if(id_status = 'valid' and id_rank > 1, purchase_revenue, 0)
      ),
      struct(
        'events_without_valid_transaction_id', if(id_status = 'valid', '', id_status),
        if(id_status = 'valid', 0, 1),
        if(id_status = 'valid', 0, purchase_revenue)
      )
    ]) as m
  where m.metric != 'events_without_valid_transaction_id' or m.dimension != ''
  group by m.metric, m.dimension
)
select metric, dimension, n, cast(null as float64) as revenue from event_counts
union all
select 'users', '', n, cast(null as float64) from user_count
union all
select metric, dimension, n, cast(null as float64) from session_counts
union all
select 'users_with_a_session', '', users_with_a_session, cast(null as float64)
from session_distinct
union all
select 'sessions_if_keyed_by_ga_session_id_only', '', session_numbers, cast(null as float64)
from session_distinct
union all
select metric, dimension, n, revenue from order_counts
order by metric, dimension
