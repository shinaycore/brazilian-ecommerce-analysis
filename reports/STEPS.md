# Project Steps: Olist E-Commerce Analytics

Every step to finish this project, in order. It is the step-by-step version of
[`docs/project-plan.md`](../docs/project-plan.md), which remains the source of truth. If this file and the plan ever
disagree, follow the plan and update this file.

**Central question:** about 97% of Olist customers never place a second order. What drives poor customer experience,
and what should the business fix first?

**How to use this file**
- Work top to bottom. Each step names what to build and how to know it is done.
- After each step: tick it here and in the plan, add a line to the plan's **Progress log**, and commit.
- Ground rules that apply throughout:
  - Count people with `customer_unique_id`; `customer_id` is one per order.
  - Use 2017-01-01 to 2018-08-31 for trend analysis.
  - All analysis reads from MySQL through `src/db.py`, never straight from the CSVs.
  - Never commit `.env`, raw CSVs or large files.

---

## Phase 0: Setup (Windows)

- [x] **0.1 Install Python 3.11+** and set up the environment:
  ```
  python -m venv .venv
  .venv\Scripts\activate
  pip install -r requirements.txt
  ```
  *Done when:* `pip list` inside `.venv` shows pandas, SQLAlchemy and the other requirements.
- [x] **0.2 Install MySQL 8** (Server + Workbench) and create the database:
  `CREATE DATABASE olist CHARACTER SET utf8mb4;`
- [x] **0.3 Configure credentials:** copy `.env.example` to `.env` and fill in the MySQL login details.
  *Done when:* `git status` does not list `.env`.
- [x] **0.4 Download the data:** unzip all 11 CSVs into `data/raw/`
  - [Brazilian E-Commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (9 CSVs)
  - [Marketing Funnel](https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist) (2 CSVs)
- [ ] **0.5 Install Power BI Desktop** and **MySQL Connector/NET** (Power BI needs it to connect to MySQL).

## Phase 1: MySQL (the base everything reads from)

- [x] **1.1 Write the schema** in `sql/01_schema.sql`: explicit `CREATE TABLE` statements for all 11 tables, with
  data types, primary keys, foreign keys and indexes on join columns. Points to watch:
  - `order_reviews` needs a surrogate key, because `review_id` is not unique
  - in `products`, rename the misspelled `..._lenght` columns to `..._length`
  - `geolocation` has no key, because it holds many rows per zip prefix
  - the script must be safe to re-run
- [x] **1.2 Write the DB helper** `src/db.py` with `get_engine()` and `read_sql(query)`, reading credentials from `.env`.
- [x] **1.3 Write the loader** `src/load_to_mysql.py`: pandas + SQLAlchemy (`pymysql`); parse timestamps, convert
  empty strings to NULL, strip the BOM from the category translation header; truncate and reload, so it can be re-run safely.
  *Done when:* the printed row counts match the CSV row counts for every table.
- [x] **1.4 Run the data-quality checks** in `sql/02_data_quality.sql`: row counts, orphan keys, duplicates, a NULL profile
  per column, and impossible timestamps (delivered before purchase). Record what you find.
- [x] **1.5 Fix the reference data:** build `geo_zip` (average lat/lng per zip prefix) and fill in the 2 untranslated categories by hand.
- [x] **1.6 Create the clean views:** `v_orders_clean` (delivered orders + derived fields), `v_reviews_latest`
  (latest review per order), `v_products_en` (English category names).
- [x] **1.7 Create the analysis views** in `sql/03_analysis_views.sql`, one at a time, checking each result:
  - [x] `v_order_facts`: one row per order, with days late and seller–customer distance (haversine)
  - [x] `v_monthly_kpis`: revenue, orders, AOV, new customers, MoM % (`LAG`), running total (`SUM() OVER`)
  - [x] `v_cohort_retention`: first-purchase month × months since first purchase
  - [x] `v_rfm`: recency, frequency, monetary with 1–5 scores (`CUME_DIST`, ties share a score) and segment labels
  - [x] `v_delivery_sla`: on-time %, average days late and average review score by state / month / category
  - [x] `v_category_perf`: revenue rank and Pareto cumulative %, share of bad reviews
  - [x] `v_seller_perf`: revenue, late %, `DENSE_RANK`, `NTILE(10)` decile
  - [x] `v_funnel`: leads → closed deals → sellers who went on to sell, by channel
- [x] **1.8 (Optional)** Stored procedure `sp_kpis_between(start_date, end_date)` that returns headline KPIs for any period.

## Phase 2: Python analysis (`notebooks/`)

Each notebook ends with a **Key findings** cell: 3–5 bullet points, each with a number.

- [x] **2.1 `01_data_quality.ipynb`:** missing values, duplicates, outliers (price, freight, delivery days), the reasoning behind the date range.
- [x] **2.2 `02_eda_business_overview.ipynb`:** growth trends, seasonality (Black Friday 2017), category and state Pareto, payment behaviour.
  *Answers question 1.*
- [x] **2.3 `03_customers_retention.ipynb`:** repeat rate, cohort heatmap, RFM segments, time between orders.
  *Answers question 2.*
- [x] **2.4 `04_delivery_vs_satisfaction.ipynb`** (the statistics notebook). *Answers questions 3 and 4.*
  - [x] Mann-Whitney U test with an effect size: review score on-time vs late
  - [x] Chi-square test: late % by state
  - [x] Logistic/ordinal regression (statsmodels): bad review ~ days late + freight + price + category + items, with confidence intervals
  - [x] Drivers of lateness: distance, freight, weight, seller state, time of year
- [x] **2.5 `05_sellers_and_funnel.ipynb`:** seller concentration (Lorenz curve / Gini), the sellers behind most bad reviews,
  funnel conversion by channel. *Answers questions 5 and 6.*
- [x] **2.6 `06_model_bad_review.ipynb`:** predict a bad review (1–2 stars). *Answers question 7.*
  - [x] Build features from information known **at the review request** only (earlier of delivery and estimate) (no review text or dates); compute the
    seller's historical late rate from **past orders only**
  - [x] Time-based train/test split (earlier months → later months)
  - [x] Logistic regression baseline → Random Forest → `HistGradientBoostingClassifier`
  - [x] Evaluate with PR-AUC, recall at a fixed precision and calibration (not accuracy)
  - [x] SHAP: global importance and per-order explanations
  - [x] Business translation: "Contacting the top 10% riskiest orders reaches X% of bad reviews", worth Y under stated assumptions
  - [x] Save the model to `models/` with `joblib`, plus the test-set predictions

## Phase 3: Export for the dashboard

- [x] **3.1 Write `src/export_views.py`:** query each analysis view and save it as Parquet in `data/processed/`.
- [x] **3.2 Commit the Parquet files** (they are small aggregates), so the deployed dashboard needs no database.

## Phase 4: Plotly Dash web dashboard (`dashboard/`)

- [x] **4.1 Scaffold the app:** `app.py` (`use_pages=True`), `pages/`, `data.py` (cached Parquet loaders), `theme.py`
  (Gruvbox light/dark: Mantine theme + Plotly templates), `components.py`, `assets/style.css`; Dash Mantine
  Components app shell, Tabler icons, Inter + JetBrains Mono, light/dark toggle.
- [x] **4.2 Add global filters** in the sidebar (date range, state, category), kept in the URL and applied on every page.
- [ ] **4.3 Build the pages:**
  - [x] Executive Summary (landing page): 6 findings with numbers and recommendations, linked to their pages
  - [x] Overview: KPI cards with MoM change (count-up animation), revenue trend with a range slider and event markers, top categories
  - [x] Customers: cohort heatmap, RFM treemap (click a segment to filter the table), repeat-purchase funnel
  - [x] Delivery & Satisfaction: days late vs review score, review distribution, stats test cards, a lateness-threshold slider
  - [x] Geography: animated monthly Brazil map (play/pause), seller → customer flows, click a state to cross-filter
  - [x] Sellers & Funnel: seller Pareto, revenue-vs-review scatter, lead funnel, bar-chart race of categories
  - [x] Model & What-if: PR curve, SHAP importance, risk distribution, what-if sliders (targeting; fewer late deliveries) → projected impact
  - [x] Methodology: architecture, data caveats, tests used, "data as of" date
- [x] **4.4 Polish:** an insight line on every chart, CSV/PNG export, transitions and skeleton loaders, reduced-motion
  support, phone layout.
- [x] **4.5 Tests and CI:** pytest (every page loads, main callbacks run), GitHub Actions on every push, Lighthouse score.
- [x] **4.6 Deploy to Render** (`gunicorn dashboard.app:server`) and put the live link in the README.

## Phase 5: Power BI report (`powerbi/olist_executive.pbix`)

- [ ] **5.1 Connect to MySQL** (not the CSVs).
- [ ] **5.2 Build the star schema:** `fact_order_items`, `fact_orders`, `dim_date`, `dim_customer`, `dim_seller`, `dim_product`, `dim_geo`.
- [ ] **5.3 Write the DAX measures:** Total Revenue, Orders, AOV, Revenue MoM %, Revenue YTD, On-time %, Avg Review,
  % Bad Reviews, Repeat Customer %, Revenue Pareto %.
- [ ] **5.4 Build the report pages:** Executive summary, Sales deep-dive (decomposition tree), Delivery & customer experience,
  Seller performance (drill-through per seller).
- [ ] **5.5 Polish:** bookmarks + navigation bar, slicers synced across pages, tooltip pages, conditional formatting.
- [ ] **5.6 Save screenshots** to `powerbi/screenshots/` and record a short GIF for the README.

## Phase 6: Excel what-if model (optional, `excel/olist_whatif_model.xlsx`)

- [ ] **6.1 Inputs sheet:** baseline orders, AOV, bad-review rate, repeat rate, late %, plus stated assumptions.
- [ ] **6.2 Model sheet:** formulas only, no hard-coded numbers; named ranges; data validation on the inputs.
- [ ] **6.3 Scenarios:** late deliveries −10% / −25% / −50% (Scenario Manager or a data table), plus Goal Seek for a revenue target.
- [ ] **6.4 Pivot table + pivot chart** from an exported summary table.

## Phase 7: Findings and polish

- [ ] **7.1 Write `reports/findings.md`:** a one-page executive memo with 3–5 findings, each with a number and a recommendation.
- [ ] **7.2 Update the README:** screenshots/GIFs, live dashboard link, key findings, how to run, architecture diagram
  (MySQL → Python → Parquet → Dash; MySQL → Power BI).
- [ ] **7.3 Write resume bullet points** (with numbers) and a LinkedIn post draft.
- [ ] **7.4 Final check:** everything runs from a fresh clone (following the README), no secrets or raw data committed, and everything pushed.
