WITH snapshot_meta AS (
    SELECT TIMESTAMP '2026-11-15 00:00:00' AS scoring_cutoff
),
filtered_events AS (
    SELECT
        e.lead_id,
        e.event_timestamp,
        e.platform,
        e.event_name,
        e.session_duration_sec,
        EXTRACT(EPOCH FROM (s.scoring_cutoff - e.event_timestamp)) / 86400.0 AS days_since_event
    FROM read_parquet('data/raw/web_app_events.parquet') e
    CROSS JOIN snapshot_meta s
    WHERE e.event_timestamp <= s.scoring_cutoff
      AND e.event_timestamp >= s.scoring_cutoff - INTERVAL '14 days'
),
lead_aggregations AS (
    SELECT
        lead_id,
        COUNT(*) AS total_events,
        COUNT(DISTINCT DATE_TRUNC('day', event_timestamp)) AS active_days,
        COUNT(DISTINCT platform) AS distinct_platforms,
        MIN(days_since_event) AS recency_days,
        SUM(session_duration_sec) AS total_dwell_sec,
        
        -- High-intent funnel signals (Pricing/Fare check, Cart/Plan add, Checkout start)
        SUM(CASE WHEN event_name = 'fare_or_price_check' THEN 1 ELSE 0 END) AS price_check_cnt,
        SUM(CASE WHEN event_name = 'add_to_cart_or_plan' THEN 1 ELSE 0 END) AS cart_add_cnt,
        SUM(CASE WHEN event_name = 'start_checkout_or_booking' THEN 1 ELSE 0 END) AS checkout_start_cnt,
        SUM(CASE WHEN event_name = 'promo_code_applied' THEN 1 ELSE 0 END) AS promo_applied_cnt,
        
        -- Velocity: activity in the last 48 hours vs prior 12 days
        SUM(CASE WHEN days_since_event <= 2.0 THEN 1 ELSE 0 END) AS events_last_48h
    FROM filtered_events
    GROUP BY lead_id
)
SELECT
    c.lead_id,
    c.acquisition_channel,
    c.converted_within_7d,
    c.order_value_usd,
    COALESCE(a.total_events, 0) AS total_events,
    COALESCE(a.active_days, 0) AS active_days,
    COALESCE(a.distinct_platforms, 0) AS distinct_platforms,
    COALESCE(a.recency_days, 14.0) AS recency_days,
    COALESCE(a.total_dwell_sec, 0) AS total_dwell_sec,
    COALESCE(a.price_check_cnt, 0) AS price_check_cnt,
    COALESCE(a.cart_add_cnt, 0) AS cart_add_cnt,
    COALESCE(a.checkout_start_cnt, 0) AS checkout_start_cnt,
    COALESCE(a.promo_applied_cnt, 0) AS promo_applied_cnt,
    COALESCE(a.events_last_48h, 0) AS events_last_48h
FROM read_parquet('data/raw/crm_conversions.parquet') c
LEFT JOIN lead_aggregations a
    ON c.lead_id = a.lead_id;
