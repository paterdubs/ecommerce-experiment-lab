-- Measurements for the data traps K14 to K18.
--
-- One output row: one (trap, metric, dimension). n is a count; amount is revenue where it
-- applies, else NULL. Most rows that would be 0 are still returned; a kind of unknown value
-- that never occurs has no row. No identifier and no transaction_id value is returned.
--
-- K14 (traffic_source is the first acquisition of the user)
--   sessions_with_param_source, sessions_param_source_differs: sessions with an event
--   parameter 'source', and those where it differs from traffic_source.source
--   users_with_several_first_acquisitions: should be 0 if the field is consistent
-- K15 (obfuscated values)
--   event_values, session_values: dimension = 'field: kind'. kind is null, empty, <Other>,
--   (not set), (data deleted) or 'other: <value>' (a value in brackets or with outer
--   spaces, except the normal '(direct)' and '(none)'; a device other than desktop, mobile,
--   tablet). For transaction_id (purchase events only) the value is never shown.
--   sessions_partly_unknown_channel: only one of source and medium is unknown
--   sessions_with_several_devices
-- K16 (session key)
--   events_without_ga_session_id, events_without_user_pseudo_id   dimension = event_name
--   events_with_empty_user_pseudo_id, events_with_several_ga_session_id_params
--   purchase_events_without_session_key (amount = their revenue)
--   sessions, sessions_if_keyed_by_ga_session_id_only, ga_session_ids_shared_by_users
--   sessions_without_session_start, sessions_with_several_session_starts
--   sessions_spanning_several_dates (not split; dated by their first event)
--   sessions_with_ambiguous_first_event: events tied on the first timestamp disagree on date,
--   device or first acquisition, so the tie rule above decided
-- K17 (open and closed funnel)
--   closed_funnel, open_funnel   dimension = step name, n = sessions
--   sessions_with_purchase_outside_closed_funnel
--   sessions_with_equal_step_timestamps: two adjacent closed steps at the same timestamp
-- K18 (orders logged more than once; amount = revenue of the events counted in n)
--   purchase_events, distinct_valid_transaction_ids (amount once per order),
--   duplicate_events, events_without_valid_transaction_id, purchase_events_without_revenue,
--   transaction_ids_in_several_sessions, transaction_ids_of_several_users,
--   transaction_ids_with_differing_revenue
--   A valid id is as in overview.sql: not NULL, empty, '<Other>', '(not set)' or
--   '(data deleted)'. The K15 rows count each of these separately.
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
, param_events as (
  select
    user_pseudo_id,
    (
      select max(p.value.int_value) from unnest(event_params) as p where p.key = 'ga_session_id'
    ) as ga_session_id,
    (
      select max(p.value.string_value) from unnest(event_params) as p where p.key = 'source'
    ) as param_source,
    (
      select count(*) from unnest(event_params) as p where p.key = 'ga_session_id'
    ) as session_id_params
  from `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  where _table_suffix between @start_suffix and @end_suffix
),
param_sessions as (
  select
    countif(e.param_source is not null) > 0 as has_param,
    countif(e.param_source != coalesce(s.source_raw, '')) > 0 as differs
  from param_events as e
  inner join sessions as s
    on e.user_pseudo_id = s.user_pseudo_id and e.ga_session_id = s.ga_session_id
  group by s.user_pseudo_id, s.ga_session_id
),
user_acquisitions as (
  select
    count(
      distinct concat(coalesce(source_raw, '(null)'), ' / ', coalesce(medium_raw, '(null)'))
    ) as acquisitions
  from base_events
  where user_pseudo_id is not null
  group by user_pseudo_id
),
session_moments as (
  select
    user_pseudo_id,
    ga_session_id,
    event_timestamp,
    count(
      distinct concat(
        event_date, '|', coalesce(device_raw, '(null)'), '|',
        coalesce(source_raw, '(null)'), '|', coalesce(medium_raw, '(null)')
      )
    ) as variants
  from base_events
  where user_pseudo_id is not null and ga_session_id is not null
  group by user_pseudo_id, ga_session_id, event_timestamp
),
first_moments as (
  select variants
  from session_moments
  where true
  qualify row_number() over (
    partition by user_pseudo_id, ga_session_id order by event_timestamp
  ) = 1
),
session_spread as (
  select
    count(distinct event_date) as dates,
    count(distinct device_raw) as devices,
    countif(event_name = 'session_start') as session_starts
  from base_events
  where user_pseudo_id is not null and ga_session_id is not null
  group by user_pseudo_id, ga_session_id
),
shared_session_numbers as (
  select count(*) as users_of_number
  from sessions
  group by ga_session_id
),
field_values as (
  select
    l.level,
    f.field,
    case
      when f.value is null then 'null'
      when f.value = '' then 'empty'
      when f.value in ('<Other>', '(not set)', '(data deleted)') then f.value
      when f.field = 'device_category' and f.value not in ('desktop', 'mobile', 'tablet')
        then concat('other: ', f.value)
      when f.field != 'device_category'
        and (substr(f.value, 1, 1) in ('(', '<') or trim(f.value) != f.value)
        and f.value not in ('(direct)', '(none)')
        then if(f.field = 'transaction_id', 'other', concat('other: ', f.value))
    end as kind
  from (
    select 'event_values' as level, event_name, device_raw, source_raw, medium_raw, transaction_id
    from base_events
    union all
    select 'session_values', cast(null as string), device_raw, source_raw, medium_raw,
      cast(null as string)
    from sessions
  ) as l
  cross join
    unnest([
      struct('device_category' as field, l.device_raw as value, true as applies),
      struct('source', l.source_raw, true),
      struct('medium', l.medium_raw, true),
      struct('transaction_id', l.transaction_id, coalesce(l.event_name = 'purchase', false))
    ]) as f
  where f.applies
),
purchases as (
  select
    user_pseudo_id,
    ga_session_id,
    transaction_id,
    purchase_revenue,
    coalesce(transaction_id, '') not in ('', '<Other>', '(not set)', '(data deleted)') as has_id,
    row_number() over (
      partition by transaction_id order by event_timestamp, purchase_revenue desc
    ) as id_rank
  from base_events
  where event_name = 'purchase'
),
orders as (
  select
    count(distinct user_pseudo_id) as users,
    count(distinct concat(user_pseudo_id, '|', cast(ga_session_id as string))) as sessions,
    count(distinct purchase_revenue) as revenue_values
  from purchases
  where has_id
  group by transaction_id
),
measures as (
  select m.trap, m.metric, m.dimension, m.n, cast(null as float64) as amount
  from param_sessions
  cross join
    unnest([
      struct(
        'K14' as trap, 'sessions_with_param_source' as metric, '' as dimension,
        if(has_param, 1, 0) as n
      ),
      struct('K14', 'sessions_param_source_differs', '', if(differs, 1, 0))
    ]) as m
  union all
  select 'K14', 'users_with_several_first_acquisitions', '',
    if(acquisitions > 1, 1, 0), cast(null as float64)
  from user_acquisitions
  union all
  select 'K15', level, concat(field, ': ', kind), 1, cast(null as float64)
  from field_values
  where kind is not null
  union all
  select m.trap, m.metric, m.dimension, m.n, cast(null as float64)
  from sessions
  cross join
    unnest([
      struct(
        'K15' as trap, 'sessions_partly_unknown_channel' as metric, 'source' as dimension,
        if(
          coalesce(source_raw, '') in ('', '<Other>', '(not set)', '(data deleted)')
            and coalesce(medium_raw, '') not in ('', '<Other>', '(not set)', '(data deleted)'), 1, 0
        ) as n
      ),
      struct(
        'K15', 'sessions_partly_unknown_channel', 'medium',
        if(
          coalesce(medium_raw, '') in ('', '<Other>', '(not set)', '(data deleted)')
            and coalesce(source_raw, '') not in ('', '<Other>', '(not set)', '(data deleted)'), 1, 0
        )
      ),
      struct('K16', 'sessions', '', 1),
      struct('K16', 'sessions_without_session_start', '', if(has_1, 0, 1)),
      struct('K17', 'closed_funnel', 'session_start', if(closed_depth >= 1, 1, 0)),
      struct('K17', 'open_funnel', 'session_start', if(has_1, 1, 0)),
      struct('K17', 'closed_funnel', 'view_item', if(closed_depth >= 2, 1, 0)),
      struct('K17', 'open_funnel', 'view_item', if(has_2, 1, 0)),
      struct('K17', 'closed_funnel', 'add_to_cart', if(closed_depth >= 3, 1, 0)),
      struct('K17', 'open_funnel', 'add_to_cart', if(has_3, 1, 0)),
      struct('K17', 'closed_funnel', 'begin_checkout', if(closed_depth >= 4, 1, 0)),
      struct('K17', 'open_funnel', 'begin_checkout', if(has_4, 1, 0)),
      struct('K17', 'closed_funnel', 'purchase', if(closed_depth >= 5, 1, 0)),
      struct('K17', 'open_funnel', 'purchase', if(has_5, 1, 0)),
      struct(
        'K17', 'sessions_with_purchase_outside_closed_funnel', '',
        if(has_5 and closed_depth < 5, 1, 0)
      ),
      struct(
        'K17', 'sessions_with_equal_step_timestamps', '',
        if(
          coalesce(t2 = t1, false) or coalesce(t3 = t2, false)
            or coalesce(t4 = t3, false) or coalesce(t5 = t4, false), 1, 0
        )
      )
    ]) as m
  union all
  select m.trap, m.metric, m.dimension, m.n, m.amount
  from base_events
  cross join
    unnest([
      struct(
        'K16' as trap, 'events_without_ga_session_id' as metric, event_name as dimension,
        if(ga_session_id is null, 1, 0) as n, cast(null as float64) as amount
      ),
      struct(
        'K16', 'events_without_user_pseudo_id', event_name,
        if(user_pseudo_id is null, 1, 0), cast(null as float64)
      ),
      struct(
        'K16', 'events_with_empty_user_pseudo_id', '',
        if(user_pseudo_id = '', 1, 0), cast(null as float64)
      ),
      struct(
        'K16', 'purchase_events_without_session_key', '',
        if(event_name = 'purchase' and (user_pseudo_id is null or ga_session_id is null), 1, 0),
        if(
          event_name = 'purchase' and (user_pseudo_id is null or ga_session_id is null),
          purchase_revenue, 0
        )
      )
    ]) as m
  union all
  select 'K16', 'events_with_several_ga_session_id_params', '',
    if(session_id_params > 1, 1, 0), cast(null as float64)
  from param_events
  union all
  select 'K16', 'sessions_if_keyed_by_ga_session_id_only', '', 1, cast(null as float64)
  from shared_session_numbers
  union all
  select 'K16', 'ga_session_ids_shared_by_users', '',
    if(users_of_number > 1, 1, 0), cast(null as float64)
  from shared_session_numbers
  union all
  select 'K16', 'sessions_with_ambiguous_first_event', '',
    if(variants > 1, 1, 0), cast(null as float64)
  from first_moments
  union all
  select m.trap, m.metric, m.dimension, m.n, cast(null as float64)
  from session_spread
  cross join
    unnest([
      struct(
        'K15' as trap, 'sessions_with_several_devices' as metric, '' as dimension,
        if(devices > 1, 1, 0) as n
      ),
      struct('K16', 'sessions_spanning_several_dates', '', if(dates > 1, 1, 0)),
      struct('K16', 'sessions_with_several_session_starts', '', if(session_starts > 1, 1, 0))
    ]) as m
  union all
  select m.trap, m.metric, m.dimension, m.n, m.amount
  from purchases
  cross join
    unnest([
      struct(
        'K18' as trap, 'purchase_events' as metric, '' as dimension, 1 as n,
        purchase_revenue as amount
      ),
      struct(
        'K18', 'distinct_valid_transaction_ids', '',
        if(has_id and id_rank = 1, 1, 0), if(has_id and id_rank = 1, purchase_revenue, 0)
      ),
      struct(
        'K18', 'duplicate_events', '',
        if(has_id and id_rank > 1, 1, 0), if(has_id and id_rank > 1, purchase_revenue, 0)
      ),
      struct(
        'K18', 'events_without_valid_transaction_id', '',
        if(has_id, 0, 1), if(has_id, 0, purchase_revenue)
      ),
      struct(
        'K18', 'purchase_events_without_revenue', '',
        if(purchase_revenue is null, 1, 0), cast(null as float64)
      )
    ]) as m
  union all
  select m.trap, m.metric, m.dimension, m.n, cast(null as float64)
  from orders
  cross join
    unnest([
      struct(
        'K18' as trap, 'transaction_ids_in_several_sessions' as metric, '' as dimension,
        if(sessions > 1, 1, 0) as n
      ),
      struct('K18', 'transaction_ids_of_several_users', '', if(users > 1, 1, 0)),
      struct(
        'K18', 'transaction_ids_with_differing_revenue', '', if(revenue_values > 1, 1, 0)
      )
    ]) as m
)
select
  trap,
  metric,
  dimension,
  sum(n) as n,
  sum(amount) as amount
from measures
group by trap, metric, dimension
order by trap, metric, dimension
