import duckdb
import polars as pl
import yaml

def evaluate_business_impact() -> None:
    with open("config/scoring_weights.yaml", "r") as f:
        cfg = yaml.safe_load(f)

    call_cost = cfg["unit_economics"]["cost_per_sales_call_usd"]
    df = pl.read_parquet("data/processed/scored_leads.parquet")

    total_leads = len(df)
    total_conversions = df["converted_within_7d"].sum()
    baseline_conv_rate = total_conversions / total_leads

    summary = (
        df.group_by("lead_bucket")
        .agg([
            pl.len().alias("leads"),
            pl.col("lead_score").mean().round(1).alias("avg_score"),
            pl.col("converted_within_7d").sum().alias("conversions"),
            (pl.col("converted_within_7d").mean() * 100).round(2).alias("conv_rate_pct"),
        ])
        .with_columns([
            ((pl.col("leads") / total_leads) * 100).round(1).alias("pct_of_leads"),
            ((pl.col("conversions") / total_conversions) * 100).round(1).alias("pct_of_conversions_captured"),
            ((pl.col("conv_rate_pct") / 100.0) / baseline_conv_rate).round(2).alias("lift_vs_baseline")
        ])
        .sort("avg_score", descending=True)
    )

    # Calculate savings from NOT calling Cold leads
    cold_leads = summary.filter(pl.col("lead_bucket") == "Cold")["leads"][0]
    monthly_call_savings = cold_leads * call_cost

    print("\n=== LEAD BUCKET PERFORMANCE SUMMARY ===")
    print(summary)
    print(f"\nBaseline Conversion Rate: {baseline_conv_rate * 100:.2f}%")
    print(f"Outbound Call Cost Saved (Suppressing Cold Tier): ${monthly_call_savings:,.2f}")

    # Run Lift Validation SQL
    con = duckdb.connect()
    with open("sql/02_lift_analysis.sql", "r") as f:
        print("\n=== HISTORICAL FUNNEL LIFT VALIDATION ===")
        print(con.execute(f.read()).pl())

if __name__ == "__main__":
    evaluate_business_impact()
