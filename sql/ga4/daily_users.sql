-- Daily traffic at each possible entry point of an experiment (closed funnel steps 1 to 4),
-- for sessions whose start date is between @main_start and @main_end.
--
-- A session "reaches" step k when the closed funnel gets to step k in it. The day of a session
-- is the date of its first event. One output row: one (session_date, step_number).
--   sessions                 sessions of that day that reached the step
--   users                    different people among them
--   new_users                people whose first day at this step, within the period, is this
--                            day. A running sum gives the different people so far.
--   new_users_purchasing_14d of new_users, those with a closed-funnel purchase in any session
--                            whose day is within 14 days (the first day included) and whose
--                            purchase is not earlier than the moment the step was first reached.
--                            Sessions after @main_end count, if the queried range has them.
--   follow_up_complete       the queried range (ending at @end_suffix) holds all 14 days
-- Days on which nobody reached the step have no row. No identifier leaves the query.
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
, entries as (
  select
    user_pseudo_id,
    session_date,
    k.step_number,
    k.step_name,
    k.step_ts
  from sessions
  cross join
    unnest([
      struct(1 as step_number, 'session_start' as step_name, t1 as step_ts),
      struct(2 as step_number, 'view_item' as step_name, t2 as step_ts),
      struct(3 as step_number, 'add_to_cart' as step_name, t3 as step_ts),
      struct(4 as step_number, 'begin_checkout' as step_name, t4 as step_ts)
    ]) as k
  where k.step_ts is not null and session_date between @main_start and @main_end
),
first_entries as (
  select
    user_pseudo_id,
    step_number,
    min(session_date) as first_date,
    min(step_ts) as first_ts
  from entries
  group by user_pseudo_id, step_number
),
purchases as (
  select user_pseudo_id, session_date, t5
  from sessions
  where t5 is not null
),
followed as (
  select
    f.step_number,
    f.first_date,
    countif(p.t5 is not null) > 0 as purchased
  from first_entries as f
  left join purchases as p
    on p.user_pseudo_id = f.user_pseudo_id
    and p.t5 >= f.first_ts
    and date_diff(
      parse_date('%Y%m%d', p.session_date), parse_date('%Y%m%d', f.first_date), day
    ) between 0 and 13
  group by f.user_pseudo_id, f.step_number, f.first_date
),
daily_new as (
  select
    first_date as session_date,
    step_number,
    count(*) as new_users,
    countif(purchased) as new_users_purchasing_14d
  from followed
  group by first_date, step_number
),
daily_all as (
  select
    session_date,
    step_number,
    step_name,
    count(*) as sessions,
    count(distinct user_pseudo_id) as users
  from entries
  group by session_date, step_number, step_name
)
select
  a.session_date,
  a.step_number,
  a.step_name,
  a.sessions,
  a.users,
  coalesce(n.new_users, 0) as new_users,
  coalesce(n.new_users_purchasing_14d, 0) as new_users_purchasing_14d,
  date_diff(
    parse_date('%Y%m%d', @end_suffix), parse_date('%Y%m%d', a.session_date), day
  ) >= 13 as follow_up_complete
from daily_all as a
left join daily_new as n
  on n.session_date = a.session_date and n.step_number = a.step_number
order by a.session_date, a.step_number
