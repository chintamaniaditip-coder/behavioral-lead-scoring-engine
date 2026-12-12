WITH base AS (
    SELECT
        AVG(converted_within_7d) AS baseline_conv_rate
    FROM read_parquet('data/processed/scored_leads.parquet')
)
SELECT
    CASE
        WHEN checkout_start_cnt > 0 THEN '1. Started Checkout / Booking'
        WHEN cart_add_cnt > 0 THEN '2. Added Plan / Item to Cart'
        WHEN price_check_cnt > 0 THEN '3. Checked Fare / Pricing'
        ELSE '4. Top-of-Funnel Browsing Only'
    END AS highest_funnel_step,
    COUNT(*) AS lead_count,
    ROUND(AVG(converted_within_7d) * 100, 2) AS conversion_rate_pct,
    ROUND(AVG(converted_within_7d) / MAX(b.baseline_conv_rate), 2) AS conversion_lift_x
FROM read_parquet('data/processed/scored_leads.parquet')
CROSS JOIN base b
GROUP BY 1
ORDER BY 1;
