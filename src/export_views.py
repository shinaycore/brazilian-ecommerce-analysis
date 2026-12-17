"""Export the analysis views (and the model outputs) from MySQL to Parquet files for the dashboard.

Run from the repo root:  python -m src.export_views

Writes to data/processed/:
- orders.parquet          one row per delivered order in the analysis window, with only the columns the dashboard
                          needs, so that every page can apply the global filters (date, state, category) itself
- <view>.parquet          one file per analysis view (monthly KPIs, cohorts, RFM, delivery SLA, categories, sellers,
                          funnel): results that would be slow or hard to recompute in the app
- geo_cities.parquet, geo_states.parquet    coordinates for the maps
- model_*.parquet         copied from models/ (written by notebooks/06) if it exists
- manifest.json           what was exported, when, and how many rows

The 32-character customer and seller IDs are replaced with small integer keys: the files get much smaller, and the
keys still join orders to RFM and to sellers. Re-running overwrites everything.
"""
import json
from datetime import datetime, timezone
from decimal import Decimal

import pandas as pd

from src.db import REPO_ROOT, read_sql

OUT_DIR = REPO_ROOT / "data" / "processed"
MODEL_DIR = REPO_ROOT / "models"

ORDERS_SQL = """
    SELECT order_purchase_timestamp AS purchase_ts, purchase_month, customer_unique_id, customer_city, customer_state,
           main_category, main_seller_id, seller_state, same_state, distance_km, n_items, n_sellers, revenue, freight,
           freight_ratio, total_weight_g, payment_type, installments, delivery_days, estimated_days, days_late,
           is_late, review_score, is_bad_review
    FROM v_order_facts
    WHERE in_analysis_window
"""

VIEWS = {
    "monthly_kpis": "SELECT * FROM v_monthly_kpis",
    "cohort_retention": "SELECT * FROM v_cohort_retention",
    "rfm": "SELECT * FROM v_rfm ORDER BY customer_unique_id",  # fixed row order, so re-exports match
    "delivery_sla": "SELECT * FROM v_delivery_sla",
    "category_perf": "SELECT * FROM v_category_perf",
    "seller_perf": "SELECT * FROM v_seller_perf",
    "funnel": "SELECT * FROM v_funnel",
}

# Customer locations: the average of their zip codes' coordinates (geo_zip, cleaned in sql/02).
# Grouped by city for the city map and by state for the state map (a state's "centre" is where its customers are).
GEO_SQL = """
    SELECT f.customer_state, f.customer_city, g.lat, g.lng, f.revenue, f.is_late, f.review_score
    FROM v_order_facts f
    JOIN orders o    ON o.order_id = f.order_id
    JOIN customers c ON c.customer_id = o.customer_id
    LEFT JOIN geo_zip g ON g.zip_code_prefix = c.customer_zip_code_prefix
    WHERE f.in_analysis_window
"""

MODEL_FILES = {
    "model_predictions": "test_predictions.parquet",
    "model_metrics": "model_metrics.parquet",
    "model_shap": "shap_importance.parquet",
}


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    """Make MySQL results compact and typed: DECIMAL -> float, repeated text -> category, small ints downcast."""
    df = df.copy()
    for col in df.columns:
        s = df[col]
        if s.dtype == object and s.dropna().map(lambda v: isinstance(v, Decimal)).any():
            df[col] = s.astype(float)
        elif s.dtype == object or str(s.dtype).startswith("str"):
            if s.nunique() < 0.5 * len(s):  # worth dictionary-encoding only when values repeat
                df[col] = s.astype("category")
        elif pd.api.types.is_integer_dtype(s):
            df[col] = pd.to_numeric(s, downcast="integer")
    return df


def make_key(ids: pd.Series) -> dict:
    """Map each ID to a small integer. Sorting first makes the keys the same on every run."""
    return {v: i for i, v in enumerate(sorted(ids.dropna().unique()), start=1)}


def write(df: pd.DataFrame, name: str, manifest: dict) -> None:
    path = OUT_DIR / f"{name}.parquet"
    df.to_parquet(path, index=False, compression="zstd")
    assert len(pd.read_parquet(path)) == len(df), f"{name}: row count changed on read-back"
    manifest["files"][f"{name}.parquet"] = {"rows": len(df), "columns": len(df.columns),
                                            "kb": round(path.stat().st_size / 1024, 1)}
    print(f"  {name + '.parquet':<28} {len(df):>8,} rows  {path.stat().st_size / 1024:>8,.0f} KB")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {"exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "source": "MySQL database 'olist' (views from sql/03_analysis_views.sql)", "files": {}}
    print(f"Exporting to {OUT_DIR}")

    orders = read_sql(ORDERS_SQL)
    rfm = read_sql(VIEWS["rfm"])
    sellers = read_sql(VIEWS["seller_perf"])
    customer_key = make_key(pd.concat([orders["customer_unique_id"], rfm["customer_unique_id"]]))
    seller_key = make_key(pd.concat([orders["main_seller_id"], sellers["seller_id"]]))

    orders.insert(2, "customer_key", orders.pop("customer_unique_id").map(customer_key))
    orders.insert(6, "seller_key", orders.pop("main_seller_id").map(seller_key))
    orders["purchase_ts"] = pd.to_datetime(orders["purchase_ts"])
    orders["purchase_month"] = pd.to_datetime(orders["purchase_month"])
    write(tidy(orders), "orders", manifest)

    for name, sql in VIEWS.items():
        if name == "rfm":
            df = rfm.copy()
            df.insert(0, "customer_key", df.pop("customer_unique_id").map(customer_key))
        elif name == "seller_perf":
            df = sellers.copy()
            df.insert(0, "seller_key", df.pop("seller_id").map(seller_key))
        else:
            df = read_sql(sql)
        write(tidy(df), name, manifest)

    geo = read_sql(GEO_SQL)
    geo[["lat", "lng", "revenue", "is_late", "review_score"]] = geo[["lat", "lng", "revenue", "is_late",
                                                                     "review_score"]].astype(float)
    agg = dict(lat=("lat", "mean"), lng=("lng", "mean"), orders=("revenue", "size"), revenue=("revenue", "sum"),
               pct_late=("is_late", "mean"), avg_review=("review_score", "mean"))
    cities = geo.groupby(["customer_state", "customer_city"], observed=True).agg(**agg).reset_index()
    states = geo.groupby("customer_state", observed=True).agg(**agg).reset_index()
    for df in (cities, states):
        df["pct_late"] *= 100
    write(tidy(cities), "geo_cities", manifest)
    write(tidy(states), "geo_states", manifest)

    for name, file in MODEL_FILES.items():
        src = MODEL_DIR / file
        if not src.exists():
            print(f"  {name}: skipped, {src.relative_to(REPO_ROOT)} not found (run notebooks/06 first)")
            continue
        df = pd.read_parquet(src)
        write(df.drop(columns=["order_id"], errors="ignore"), name, manifest)  # IDs are not needed for the charts

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    total = sum(f["kb"] for f in manifest["files"].values())
    print(f"Done: {len(manifest['files'])} files, {total / 1024:,.1f} MB in total; manifest.json written.")


if __name__ == "__main__":
    main()
