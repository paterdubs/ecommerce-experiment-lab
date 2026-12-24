-- Distribution of sessions per person for the delta method (explab.stats.ratio.ratio_from_table),
-- for two periods and, for the funnel steps, by device and by recorded traffic source.
--
-- period  'full' = every session in the queried range; 'main' = sessions whose start date
--         (date of the first event) is between @main_start and @main_end. Sessions are built
--         on the whole range first, so a session that runs past midnight is never cut.
-- One output row: one (period, dimension, value, step_from, step_to, funnel, sessions_from,
-- sessions_to) and the number of people (users) who have it.
--   funnel 'closed'        step_from -> step_to of the closed funnel (steps 1 to 5).
--                          sessions_from / sessions_to: the person's sessions of the group
--                          that reached step_from / step_to. Only people with sessions_from > 0.
--   funnel 'open'          step_from 'all_sessions', step_to 1 to 5: sessions_from = all
--                          sessions of the person in the group, sessions_to = those with the
--                          event of step_to, whatever happened before it (the open funnel).
--   funnel 'any_purchase'  step_from 'all_sessions', step_to 5, dimension 'all': the numbers
--                          behind the table of sessions with a purchase event.
-- step_from is text: '1' to '4', or 'all_sessions'.
-- A person with sessions on several devices or channels appears in each of those groups.
-- No identifier leaves the query.
-- Parameters: @start_suffix, @end_suffix, @main_start, @main_end (STRING 'YYYYMMDD', inclusive).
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
, period_sessions as (
  select
    per.period,
    user_pseudo_id,
    device_category,
    first_acquisition_channel,
    closed_depth,
    has_1,
    has_2,
    has_3,
    has_4,
    has_5
  from sessions
  cross join
    unnest([
      struct('full' as period, true as in_period),
      struct('main' as period, session_date between @main_start and @main_end as in_period)
    ]) as per
  where per.in_period
),
grouped_sessions as (
  select
    period,
    d.dimension,
    d.value,
    user_pseudo_id,
    closed_depth,
    has_1,
    has_2,
    has_3,
    has_4,
    has_5
  from period_sessions
  cross join
    unnest([
      struct('all' as dimension, 'all' as value),
      struct('device' as dimension, device_category as value),
      struct('channel' as dimension, first_acquisition_channel as value)
    ]) as d
),
step_per_user as (
  select
    period,
    dimension,
    value,
    st.step_from,
    st.step_to,
    countif(closed_depth >= st.step_from) as sessions_from,
    countif(closed_depth >= st.step_to) as sessions_to
  from grouped_sessions
  cross join
    unnest([
      struct(1 as step_from, 2 as step_to),
      struct(2 as step_from, 3 as step_to),
      struct(3 as step_from, 4 as step_to),
      struct(4 as step_from, 5 as step_to),
      struct(1 as step_from, 5 as step_to)
    ]) as st
  group by period, dimension, value, st.step_from, st.step_to, user_pseudo_id
),
open_per_user as (
  select
    period,
    dimension,
    value,
    o.step_to,
    count(*) as sessions_from,
    countif(o.reached) as sessions_to
  from grouped_sessions
  cross join
    unnest([
      struct(1 as step_to, has_1 as reached),
      struct(2 as step_to, has_2 as reached),
      struct(3 as step_to, has_3 as reached),
      struct(4 as step_to, has_4 as reached),
      struct(5 as step_to, has_5 as reached)
    ]) as o
  group by period, dimension, value, o.step_to, user_pseudo_id
),
purchase_per_user as (
  select
    period,
    count(*) as sessions_from,
    countif(has_5) as sessions_to
  from period_sessions
  group by period, user_pseudo_id
),
per_user as (
  select
    period, dimension, value, cast(step_from as string) as step_from, step_to,
    'closed' as funnel, sessions_from, sessions_to
  from step_per_user
  where sessions_from > 0
  union all
  select
    period, dimension, value, 'all_sessions' as step_from, step_to,
    'open' as funnel, sessions_from, sessions_to
  from open_per_user
  union all
  select
    period, 'all' as dimension, 'all' as value, 'all_sessions' as step_from, 5 as step_to,
    'any_purchase' as funnel, sessions_from, sessions_to
  from purchase_per_user
)
select
  period,
  dimension,
  value,
  step_from,
  step_to,
  funnel,
  sessions_from,
  sessions_to,
  count(*) as users
from per_user
group by period, dimension, value, step_from, step_to, funnel, sessions_from, sessions_to
order by period, dimension, value, step_from, step_to, funnel, sessions_from, sessions_to
