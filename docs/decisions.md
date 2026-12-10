# Project decisions

## Dataset: Olist Brazilian E-Commerce, plus the Olist Marketing Funnel
- 9 linked tables, so the data can be modelled properly in MySQL and as a star schema in Power BI
- Full order timeline (purchase → approval → carrier → delivered, plus the estimated date), so lateness can be measured
- About 99k reviews with star scores, and geolocation data for maps
- The Marketing Funnel joins through `seller_id` and adds seller acquisition (B2B)
- Known limitation: only about 3% of customers buy again, so this becomes the central question, and the model predicts
  bad reviews or late deliveries instead of churn

Other options considered: UCI Online Retail II (one table only), Dunnhumby Complete Journey (dates stored as day numbers),
Maven Fuzzy Factory (a course dataset that many people use).

## Tool roles (each tool does a different job)
- MySQL: the base everything reads from
- Python notebooks: statistics and the predictive model
- Plotly Dash: interactive analysis app (animations, multiple pages, cross-filtering); chosen over Streamlit
- Power BI: executive KPI report
- Excel (optional): what-if impact model

## Deployment
- The Dash app runs on Render and reads Parquet files exported from the MySQL views
- Power BI is shared as the .pbix file, screenshots and a GIF ("Publish to web" needs a work account)

## MySQL schema (`sql/01_schema.sql`)
Based on profiling the raw CSVs:
- IDs are `CHAR(32)`; zip prefixes are `CHAR(5)` because they have leading zeros; money is `DECIMAL(10,2)`, which is exact,
  unlike `FLOAT`; timestamps are `DATETIME`, because `TIMESTAMP` would convert them by time zone.
- `order_reviews`: `review_id` is not unique, and some orders have several reviews, but the (`review_id`, `order_id`)
  pair is unique. So the table has a surrogate key plus `UNIQUE (review_id, order_id)`.
- `mkt_closed_deals.seller_id` has **no foreign key** to `sellers`: 462 of the 842 signed sellers never made a sale, so
  they are not in `sellers`. That gap is a funnel finding, not a data error.
- `products.product_category_name` keeps its foreign key to `category_translation`; the loader adds the 2 categories
  that have no translation.
- `geolocation` has no foreign keys: 157 customer and 7 seller zip prefixes are missing from it, and it has many rows per prefix.
- `CHECK` constraints (enforced since MySQL 8.0.16) on order status, payment type, review score 1–5 and non-negative amounts.

## Loading (`src/load_to_mysql.py`)
- pandas + SQLAlchemy instead of `LOAD DATA LOCAL INFILE`: it works on any Windows setup without server flags, and
  the type fixes are written in Python next to the load.
- Tables load parents first, with foreign key checks **on**, so a broken reference fails the load. The checks are switched
  off only while the tables are truncated, because MySQL refuses to truncate a table that a foreign key points to.
- Hand-added translations: `pc_gamer` → `pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos` →
  `portable_kitchen_food_preparers`.
