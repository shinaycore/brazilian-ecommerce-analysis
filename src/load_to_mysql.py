"""Load the raw Olist CSVs from data/raw/ into the MySQL tables created by sql/01_schema.sql.

Safe to re-run: every table is emptied first, then reloaded.
Run from the repo root:  python -m src.load_to_mysql
"""
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from src.db import REPO_ROOT, get_engine

RAW_DIR = REPO_ROOT / "data" / "raw"

# Parents come before children, so every foreign key already has its target row.
TABLES = {
    "category_translation": {"file": "product_category_name_translation.csv"},
    "customers":   {"file": "olist_customers_dataset.csv"},
    "sellers":     {"file": "olist_sellers_dataset.csv"},
    "geolocation": {"file": "olist_geolocation_dataset.csv"},
    "products": {
        "file": "olist_products_dataset.csv",
        # Fix the misspelled source column names.
        "rename": {"product_name_lenght": "product_name_length",
                   "product_description_lenght": "product_description_length"},
    },
    "orders": {
        "file": "olist_orders_dataset.csv",
        "datetimes": ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
                      "order_delivered_customer_date", "order_estimated_delivery_date"],
    },
    "order_items": {"file": "olist_order_items_dataset.csv", "datetimes": ["shipping_limit_date"]},
    "order_payments": {"file": "olist_order_payments_dataset.csv"},
    "order_reviews": {
        "file": "olist_order_reviews_dataset.csv",
        "datetimes": ["review_creation_date", "review_answer_timestamp"],
    },
    "mkt_leads": {"file": "olist_marketing_qualified_leads_dataset.csv", "dates": ["first_contact_date"]},
    "mkt_closed_deals": {
        "file": "olist_closed_deals_dataset.csv",
        "datetimes": ["won_date"],
        "booleans": ["has_company", "has_gtin"],
    },
}

# Two categories in products have no English name in the translation file.
MISSING_TRANSLATIONS = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "portable_kitchen_food_preparers",
}


def read_csv(spec: dict) -> pd.DataFrame:
    path = RAW_DIR / spec["file"]
    header = pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns
    # IDs and zip prefixes must stay text: read as numbers, '01003' would become 1003.
    # Boolean columns are also read as text and converted below, in one explicit step.
    text_cols = {c: str for c in header
                 if c.endswith("_id") or c.endswith("zip_code_prefix") or c in spec.get("booleans", [])}
    df = pd.read_csv(
        path,
        encoding="utf-8-sig",      # strips the BOM some files start with
        dtype=text_cols,
        keep_default_na=False,     # only a truly empty field is NULL; the text "NA" stays text
        na_values=[""],
    )
    df = df.rename(columns=spec.get("rename", {}))
    for col in spec.get("datetimes", []):
        df[col] = pd.to_datetime(df[col], format="%Y-%m-%d %H:%M:%S")
    for col in spec.get("dates", []):
        df[col] = pd.to_datetime(df[col], format="%Y-%m-%d").dt.date
    for col in spec.get("booleans", []):
        df[col] = df[col].map({"True": True, "False": False}).astype("boolean")
    return df


def main() -> None:
    engine = get_engine()
    started = time.perf_counter()

    with engine.connect() as conn:
        # TRUNCATE is refused on a table that a foreign key points to, even an empty one,
        # so switch the check off just while emptying the tables, then straight back on.
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in TABLES:
            conn.execute(text(f"TRUNCATE TABLE {table}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
        conn.commit()

        results = []
        for table, spec in TABLES.items():
            t0 = time.perf_counter()
            df = read_csv(spec)
            csv_rows = len(df)
            if table == "category_translation":
                extra = pd.DataFrame(list(MISSING_TRANSLATIONS.items()), columns=df.columns)
                df = pd.concat([df, extra], ignore_index=True)

            # Foreign key checks stay ON here, so a row with a broken reference fails the load.
            df.to_sql(table, conn, if_exists="append", index=False, chunksize=10_000)
            conn.commit()

            db_rows = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            results.append((table, csv_rows, len(df) - csv_rows, db_rows, len(df) == db_rows))
            print(f"  loaded {table:<22} {db_rows:>10,} rows  ({time.perf_counter() - t0:5.1f}s)")

    print(f"\n{'table':<22} {'csv rows':>10} {'added':>6} {'mysql rows':>11}  check")
    for table, csv_rows, added, db_rows, ok in results:
        print(f"{table:<22} {csv_rows:>10,} {added:>6} {db_rows:>11,}  {'OK' if ok else 'MISMATCH'}")
    print(f"\nDone in {time.perf_counter() - started:.0f}s")
    if not all(r[-1] for r in results):
        raise SystemExit("Row counts do not match: see the table above.")


if __name__ == "__main__":
    main()
