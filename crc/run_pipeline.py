import duckdb
import numpy as np
import polars as pl
import yaml
from pathlib import Path

def robust_minmax(series: pl.Series, upper_quantile: float = 0.99) -> pl.Series:
    """Caps extreme bot/outlier behavior at the 99th percentile before scaling to [0, 100]."""
    cap = float(series.quantile(upper_quantile))
    min_val = float(series.min())
    if cap <= min_val:
        return pl.Series(np.zeros(len(series)))
    clipped = series.clip(min_val, cap)
    return ((clipped - min_val) / (cap - min_val)) * 100.0

def run_scoring_pipeline() -> None:
    with open("config/scoring_weights.yaml", "r") as f:
        cfg = yaml.safe_load(f)

    weights = cfg["feature_weights"]
    params = cfg["scoring_parameters"]
    thresholds = cfg["tier_thresholds"]

    # 1. Execute DuckDB SQL Feature Engineering
    with open("sql/01_feature_engineering.sql", "r") as f:
        feature_sql = f.read()

    con = duckdb.connect()
    df = con.execute(feature_sql).pl()

    # 2. Construct Statistical Sub-Scores (0 to 100 scale)
    # A. High-Intent Funnel Score (weighted internal step hierarchy + log1p damping)
    raw_intent = (
        df["price_check_cnt"] * 1.5
        + df["cart_add_cnt"] * 3.0
        + df["checkout_start_cnt"] * 5.0
        + df["promo_applied_cnt"] * 2.5
    )
    intent_score = robust_minmax(np.log1p(raw_intent))

    # B. Exponential Recency Decay Score: Score = 100 * exp(-lambda * days_since_event)
    decay_lambda = np.log(2) / params["recency_half_life_days"]
    recency_score = pl.Series(100.0 * np.exp(-decay_lambda * df["recency_days"].to_numpy()))

    # C. Engagement Frequency & Depth Score
    raw_frequency = (df["active_days"] * 2.0) + np.log1p(df["total_dwell_sec"] / 60.0)
    frequency_score = robust_minmax(raw_frequency)

    # D. Cross-Platform & Recent Velocity Score
    raw_stickiness = (df["distinct_platforms"] * 1.5) + np.log1p(df["events_last_48h"])
    stickiness_score = robust_minmax(raw_stickiness)

    # 3. Composite Weighted Lead Score (0 - 100)
    composite_score = (
        intent_score * weights["high_intent_action_score"]
        + recency_score * weights["recency_decay_score"]
        + frequency_score * weights["engagement_frequency_score"]
        + stickiness_score * weights["platform_stickiness_score"]
    ).round(2)

    df = df.with_columns([
        intent_score.round(1).alias("subscore_intent"),
        recency_score.round(1).alias("subscore_recency"),
        frequency_score.round(1).alias("subscore_frequency"),
        stickiness_score.round(1).alias("subscore_stickiness"),
        composite_score.alias("lead_score")
    ])

    # 4. Quantile Bucketing into Hot / Warm / Cold
    hot_cutoff = float(df["lead_score"].quantile(thresholds["hot_min_percentile"]))
    warm_cutoff = float(df["lead_score"].quantile(thresholds["warm_min_percentile"]))

    df = df.with_columns(
        pl.when(pl.col("lead_score") >= hot_cutoff)
        .then(pl.lit("Hot"))
        .when(pl.col("lead_score") >= warm_cutoff)
        .then(pl.lit("Warm"))
        .otherwise(pl.lit("Cold"))
        .alias("lead_bucket")
    )

    Path("data/processed").mkdir(parents=True, exist_ok=True)
    df.write_parquet("data/processed/scored_leads.parquet")
    print(f"Scoring complete. Cutoffs -> Hot: >= {hot_cutoff:.1f} | Warm: >= {warm_cutoff:.1f}")

if __name__ == "__main__":
    run_scoring_pipeline()
