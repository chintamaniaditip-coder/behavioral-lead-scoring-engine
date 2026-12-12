import numpy as np
import polars as pl
from datetime import datetime, timedelta
from pathlib import Path

def generate_data(n_leads: int = 15000, seed: int = 42) -> None:
    rng = np.random.default_rng(seed)
    base_date = datetime(2026, 11, 1)
    
    lead_ids = [f"LD_{i:06d}" for i in range(1, n_leads + 1)]
    acquisition_channels = rng.choice(
        ["Organic_Search", "Meta_Ads", "Google_UAC", "Referral", "Direct"],
        size=n_leads,
        p=[0.30, 0.28, 0.22, 0.10, 0.10]
    )
    
    # Assign latent intent tier to simulate realistic behavioral separation
    latent_intent = rng.choice(["high", "medium", "low"], size=n_leads, p=[0.18, 0.37, 0.45])
    
    events = []
    conversions = []
    
    event_catalog = {
        "low": ["app_open", "page_view_home", "browse_catalog"],
        "medium": ["app_open", "browse_catalog", "search_query", "view_reviews", "faq_view"],
        "high": ["fare_or_price_check", "add_to_cart_or_plan", "start_checkout_or_booking", "promo_code_applied"]
    }
    
    for idx, lead_id in enumerate(lead_ids):
        intent = latent_intent[idx]
        n_events = (
            rng.integers(6, 22) if intent == "high"
            else rng.integers(3, 10) if intent == "medium"
            else rng.integers(1, 5)
        )
        
        # High-intent leads cluster closer to the scoring snapshot date (Day 14)
        days_offset = (
            rng.integers(8, 14, size=n_events) if intent == "high"
            else rng.integers(2, 14, size=n_events) if intent == "medium"
            else rng.integers(0, 12, size=n_events)
        )
        
        platforms = rng.choice(["Android_App", "iOS_App", "Mobile_Web", "Desktop_Web"], size=n_events)
        
        high_intent_hits = 0
        for e_idx in range(n_events):
            # Mix behavior types based on latent intent
            if intent == "high":
                pool = event_catalog["high"] if rng.random() < 0.55 else event_catalog["medium"]
            elif intent == "medium":
                pool = event_catalog["high"] if rng.random() < 0.15 else event_catalog["medium"]
            else:
                pool = event_catalog["medium"] if rng.random() < 0.15 else event_catalog["low"]
                
            ev_name = rng.choice(pool)
            if ev_name in event_catalog["high"]:
                high_intent_hits += 1
                
            ts = base_date + timedelta(days=int(days_offset[e_idx]), minutes=int(rng.integers(0, 1440)))
            events.append({
                "lead_id": lead_id,
                "event_timestamp": ts,
                "platform": platforms[e_idx],
                "event_name": ev_name,
                "session_duration_sec": int(rng.gamma(shape=2.5, scale=45 if intent == "high" else 20))
            })
            
        # Conversion probability driven by actual high-intent hits + channel quality
        conv_prob = min(0.85, 0.02 + (high_intent_hits * 0.085) + (0.05 if acquisition_channels[idx] == "Referral" else 0.0))
        converted = int(rng.random() < conv_prob)
        
        conversions.append({
            "lead_id": lead_id,
            "acquisition_channel": acquisition_channels[idx],
            "converted_within_7d": converted,
            "order_value_usd": round(float(rng.normal(72, 18)), 2) if converted else 0.0
        })

    Path("data/raw").mkdir(parents=True, exist_ok=True)
    pl.DataFrame(events).write_parquet("data/raw/web_app_events.parquet")
    pl.DataFrame(conversions).write_parquet("data/raw/crm_conversions.parquet")
    print(f"Generated {len(events):,} events across {n_leads:,} leads.")

if __name__ == "__main__":
    generate_data()
