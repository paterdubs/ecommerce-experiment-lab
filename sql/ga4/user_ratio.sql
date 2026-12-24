-- Distribution of sessions and sessions with a purchase per person, for the delta method
-- (explab.stats.ratio.ratio_from_table).
--
-- One output row: one combination (sessions, converting_sessions) and the number of people
-- (users) who have it. All three are integers. A converting session is one with a purchase
-- event; it does not need to have gone through the closed funnel. People without any session
-- are not included. No identifier leaves the query.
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
, per_user as (
  select
    count(*) as sessions,
    countif(has_5) as converting_sessions
  from sessions
  group by user_pseudo_id
)
select
  sessions,
  converting_sessions,
  count(*) as users
from per_user
group by sessions, converting_sessions
order by sessions, converting_sessions
