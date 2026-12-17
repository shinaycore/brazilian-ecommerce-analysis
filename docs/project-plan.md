# Project Plan: Olist E-Commerce Analytics

The end-to-end build plan. Work through the phases in order and tick the boxes as each item is finished and committed.

**Central question:** about 97% of Olist customers never place a second order. What drives poor customer experience,
and what should the business fix first?

**Supporting questions**
1. How has the business grown (revenue, orders, average order value), and where does revenue come from (categories, states, sellers)?
2. How bad is retention, and does it differ by cohort, state, category or payment type?
3. How much does late delivery hurt review scores, and is the effect statistically significant after controlling for other factors?
4. What makes a delivery late (seller-to-customer distance, freight, product weight, seller state, time of year)?
5. Which sellers drive most revenue, and which drive most of the bad reviews?
6. Which lead channels in the marketing funnel bring in sellers who actually sell?
7. Can we predict a bad review (1–2 stars) or a late delivery early enough to act on it, and what would acting be worth?

---

## Phase 0: Setup (Windows)

- [x] Install **Python 3.11+**, then create a virtual environment and install the requirements:
  ```
  python -m venv .venv
  .venv\Scripts\activate
  pip install -r requirements.txt
  ```
- [x] Install **MySQL 8** (Server + Workbench) and create the database: `CREATE DATABASE olist CHARACTER SET utf8mb4;`
- [x] Copy `.env.example` to `.env` and fill in the MySQL login details (`.env` is git-ignored)
- [x] Download both Kaggle datasets and unzip every CSV into `data/raw/`:
  - https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (9 CSVs)
  - https://www.kaggle.com/datasets/olistbr/marketing-funnel-olist (2 CSVs)
- [ ] Install **Power BI Desktop** and **MySQL Connector/NET** (Power BI needs it to connect to MySQL)

## Phase 1: MySQL (the base everything reads from)

### 1.1 Schema: `sql/01_schema.sql`
Write explicit `CREATE TABLE` statements with proper data types, primary keys, foreign keys and indexes on join columns.

| Table | Primary key | Notes |
|---|---|---|
| `customers` | `customer_id` | `customer_id` is **one per order**; `customer_unique_id` is the real person. Always count people with `customer_unique_id`. |
| `orders` | `order_id` | 8 statuses; 5 timestamps (purchase, approved, carrier, delivered, estimated) |
| `order_items` | (`order_id`, `order_item_id`) | One row per item; `price` and `freight_value` are per item |
| `order_payments` | (`order_id`, `payment_sequential`) | An order can have several payments (vouchers + card) |
| `order_reviews` | surrogate key | `review_id` is **not unique**, and some orders have more than one review. Keep the latest review per order in a view. |
| `products` | `product_id` | Source columns are misspelled (`product_name_lenght`): rename them to `..._length` |
| `sellers` | `seller_id` | |
| `geolocation` | none (raw) | Many rows per zip prefix. Build `geo_zip` (average lat/lng per zip prefix) for joins. |
| `category_translation` | `product_category_name` | The CSV header may start with a BOM. Two categories have no translation, so fill them in by hand. |
| `mkt_leads` | `mql_id` | Marketing funnel: about 8k leads |
| `mkt_closed_deals` | `mql_id` | 842 deals; joins to `sellers` on `seller_id` |

### 1.2 Load: `src/load_to_mysql.py`
- Load the CSVs with pandas + SQLAlchemy (`pymysql`). This is more reliable on Windows than `LOAD DATA LOCAL INFILE`.
- Parse timestamps, convert empty strings to NULL, and print row counts per table so they can be checked against the CSVs.
- Make it idempotent: truncate and reload, so it can be re-run safely.

### 1.3 Cleaning and data quality: `sql/02_data_quality.sql`
- Row counts, orphan keys, duplicate checks, NULL profile per column, impossible timestamps (delivered before purchase)
- **Date range:** data before 2017-01 and after 2018-08 is very sparse. Use **2017-01-01 to 2018-08-31** for trend analysis and document why.
- Clean views: `v_orders_clean` (delivered orders + derived fields), `v_reviews_latest`, `v_products_en` (English category names)

### 1.4 Analysis views: `sql/03_analysis_views.sql`
Each view must show real SQL skill (CTEs, window functions, CASE, date maths). These views also feed Python, Dash and Power BI.

| View | What it shows | SQL techniques |
|---|---|---|
| `v_order_facts` | One row per order: customer, revenue, freight, items, payment type, instalments, review score, purchase→delivery days, **days late** (delivered − estimated), seller–customer distance (km) | Multi-table joins, aggregation before joining, haversine formula |
| `v_monthly_kpis` | Monthly revenue, orders, average order value, new customers, MoM % growth, running total | `LAG`, `SUM() OVER` |
| `v_cohort_retention` | Customers by first-purchase month × months since first purchase | CTE + `MIN() OVER (PARTITION BY ...)`, `TIMESTAMPDIFF` |
| `v_rfm` | Recency, frequency and monetary value per customer, with 1–5 scores (`CUME_DIST`, so ties share a score) and segment labels | `CUME_DIST`, CASE |
| `v_delivery_sla` | On-time %, average days late and average review score, by state / month / category | Conditional aggregation |
| `v_category_perf` | Revenue, orders, average review and share of bad reviews per category, with a revenue rank and a Pareto cumulative % | `RANK`, `SUM() OVER (ORDER BY ...)` |
| `v_seller_perf` | Per seller: revenue, orders, average review, late %, rank, revenue decile | `DENSE_RANK`, `NTILE(10)` |
| `v_funnel` | Leads → closed deals by origin channel, conversion %, days to close, and whether the seller went on to sell | LEFT JOIN funnel → sellers → items |

- [x] Optional: a stored procedure `sp_kpis_between(start_date, end_date)` that returns headline KPIs for any period

## Phase 2: Python analysis (`notebooks/`)

Every notebook reads from MySQL through a shared helper `src/db.py` (`get_engine()`, `read_sql(query)`), not from the CSVs.
End each notebook with a **"Key findings"** markdown cell of 3–5 bullet points with numbers.

| Notebook | Content |
|---|---|
| `01_data_quality.ipynb` | Missing values, duplicates, outliers (price, freight, delivery days), the reasoning behind the date-range choice |
| `02_eda_business_overview.ipynb` | Growth trends, seasonality (Black Friday 2017), category and state Pareto, payment behaviour |
| `03_customers_retention.ipynb` | Repeat rate, cohort heatmap, RFM segments, time between orders for the repeat buyers |
| `04_delivery_vs_satisfaction.ipynb` | **The statistics notebook:** review score on-time vs late (Mann-Whitney U + effect size), late % by state (chi-square), ordinal/logistic regression of a bad review on days late, controlling for freight, price, category and number of items (statsmodels), with confidence intervals |
| `05_sellers_and_funnel.ipynb` | Seller concentration (Lorenz curve / Gini), the sellers behind most bad reviews, funnel conversion by channel |
| `06_model_bad_review.ipynb` | Classification model (see below) |

### Model: predict a bad review (score 1–2)
- **Avoid leakage:** use only information known **when the review request goes out** (the earlier of delivery and the estimated date; see `docs/decisions.md`). Never use review text or review dates.
- Features: days late, delivery days, estimated delivery days, distance, freight ratio (freight ÷ price), number of items, number of sellers in the order, category, customer state, seller's historical late rate (computed from **past orders only**), payment type, instalments
- Use a **time-based split** (train on earlier months, test on later months), not a random split.
- Compare models: logistic regression baseline → Random Forest → gradient boosting (sklearn `HistGradientBoostingClassifier`).
- Metrics: PR-AUC, recall at a fixed precision, and calibration. Accuracy alone is misleading because the classes are imbalanced.
- **SHAP** for global and per-order explanations.
- **Business translation:** "Contacting the top 10% highest-risk orders before delivery would reach X% of bad reviews." Estimate the value under clearly stated assumptions, which the Excel model then explores.
- Save the trained model to `models/` with `joblib`, plus the test-set predictions for the dashboard.

## Phase 3: Export for the dashboard: `src/export_views.py`
- Query each analysis view from MySQL and save it as **Parquet** in `data/processed/`.
- Commit the Parquet files (they're small aggregates), so the deployed dashboard needs no database.

## Phase 4: Python web dashboard (Plotly Dash): `dashboard/`

Structure: `dashboard/app.py` (Dash `use_pages=True`), `dashboard/pages/*.py`, `dashboard/data.py` (cached Parquet loaders),
`dashboard/theme.py` (colours, Mantine theme, Plotly templates), `dashboard/components.py`, `dashboard/assets/style.css`.

**Look and feel** (decided 2026-12-10, see `docs/decisions.md`):
- **Dash Mantine Components** (app shell, built-in light/dark toggle without a flash on load), **dash-iconify** with
  **Tabler** icons, **dash-ag-grid** for tables
- **Gruvbox** theme in light and dark mode, switchable by the user; chart colours are Gruvbox hues tuned to pass a
  colour-blind check in both modes
- Fonts: **Inter** (text, tabular figures) and **JetBrains Mono** (KPI numbers)
- Motion: short (150–200 ms) ease-out transitions, KPI count-up, skeleton loaders, all switched off for users who
  prefer reduced motion

**Global filters** (in a sidebar, stored in `dcc.Store` and applied on every page): date range, customer state, product category.

| Page | Contents | Interaction / animation |
|---|---|---|
| **Executive Summary** (landing page) | 6 headline findings, each with a number and a recommendation, linking to the page that proves it | Cards fade in |
| **Overview** | KPI cards (revenue, orders, average order value, customers, average review, on-time %) with MoM change; revenue trend; top categories | KPI numbers count up on load; trend line has a range slider |
| **Customers** | Cohort retention heatmap; RFM segment treemap; repeat-purchase funnel | Click a segment to filter the customer table |
| **Delivery & Satisfaction** | Days late vs average review score; review distribution on-time vs late; statistical test results shown as cards | Slider for the lateness threshold updates every chart |
| **Geography** | Brazil map of orders/revenue by state and city; seller → customer flows | **Animated monthly map** (`animation_frame`) with play/pause; click a state to cross-filter |
| **Sellers & Funnel** | Seller Pareto, seller scatter (revenue vs review), lead funnel by channel | Animated bar-chart race of top categories over time |
| **Model & What-if** | Model performance (PR curve), SHAP importance, risk score distribution | **What-if sliders** (contact the riskiest X% of orders; make X% of late deliveries on time) → projected impact |
| **Methodology** | Architecture (MySQL → Python → Parquet → Dash), data caveats, statistical tests, "data as of" date | – |

- Every chart carries a one-line insight; trend charts mark events (Black Friday 2017, the Feb–Mar 2018 delivery crisis)
- Filters are kept in the URL, so a link opens the same view; filtered data downloads as CSV, charts as PNG
- Smooth transitions on bar/scatter charts and skeleton loaders while data loads
- Tests: pytest loads every page and runs the main callbacks; GitHub Actions runs them on every push; Lighthouse score in
  the README
- Deploy to **Render** (free web service, `gunicorn dashboard.app:server`), then put the live link in the README

## Phase 5: Power BI: `powerbi/olist_executive.pbix`

Connect to **MySQL** (not CSVs), so the report shows the database connection.

- **Star schema:** `fact_order_items` (grain: one row per item) plus `fact_orders`, with `dim_date` (built in DAX or Power Query), `dim_customer`, `dim_seller`, `dim_product`, `dim_geo`
- **DAX measures:** Total Revenue, Orders, AOV, Revenue MoM %, Revenue YTD, On-time %, Avg Review, % Bad Reviews, Repeat Customer %, Revenue Pareto %
- **Report pages:**
  1. Executive summary (KPI cards, trend, map)
  2. Sales deep-dive (category / state drill-down, decomposition tree)
  3. Delivery & customer experience
  4. Seller performance (drill-through page per seller)
- Use bookmarks and a navigation bar, slicers synced across pages, tooltip pages, and conditional formatting.
- Save screenshots in `powerbi/screenshots/` and record a short GIF for the README. "Publish to web" needs a work account, so share the .pbix file instead.

## Phase 6: Excel what-if model (optional): `excel/olist_whatif_model.xlsx`
- An **Inputs** sheet: baseline orders, AOV, bad-review rate, repeat rate, late %, and assumptions (e.g. how much a bad review lowers repurchase probability)
- A **Model** sheet that uses formulas only, no hard-coded numbers
- **Scenarios:** Scenario Manager or a data table for "late deliveries −10% / −25% / −50%"; Goal Seek for "what reduction in late deliveries reaches X extra revenue?"
- Pivot table + pivot chart from an exported summary table; named ranges; data validation on inputs

## Phase 7: Findings and polish
- [ ] `reports/findings.md`: a one-page executive memo with 3–5 findings, each with a number and a recommendation
- [ ] README: screenshots/GIFs, live dashboard link, key findings, how to run, architecture diagram (MySQL → Python → Parquet → Dash; MySQL → Power BI)
- [ ] Resume bullet points (with numbers) and a LinkedIn post draft

---

## Progress log
Add a line here after each work session: date, what was done, what's next.

- 2026-12-10: Dataset and stack chosen, repo scaffolded, plan written. **Next:** Phase 0 setup on the Windows PC.
- 2026-12-10: Downloaded both Kaggle datasets (11 CSVs) into `data/raw/` (git-ignored). Added `reports/STEPS.md` as a
  step-by-step checklist. **Next:** install Python 3.11+ and create `.venv`, install MySQL 8, then create `.env`.
- 2026-12-10: Created `.venv` with Python 3.12.10 and installed `requirements.txt` (all imports checked). MySQL 8 and
  Power BI will be installed on a different laptop later. **Next:** decide how to continue before MySQL is available.
- 2026-12-10: MySQL 8.4.9 (LTS) was already installed on this laptop as the `MySQL84` service; created the `olist`
  database (utf8mb4). `.env` created from the template. **Next:** fill in the MySQL password in `.env` and test the connection.
- 2026-12-10: `.env` filled in; Python connects to MySQL (`olist`, utf8mb4) through SQLAlchemy + PyMySQL. Phase 0 is done
  except Power BI, which is deferred to the other laptop (needed only in Phase 5). **Next:** Phase 1.1, `sql/01_schema.sql`.
- 2026-12-10: Phase 1.1 done: profiled the CSVs and wrote `sql/01_schema.sql` (11 tables, 8 foreign keys, 4 CHECK
  constraints); it runs cleanly twice. Schema decisions added to `docs/decisions.md`. **Next:** 1.2 `src/db.py`.
- 2026-12-10: Phase 1.2 done: `src/db.py` with `get_engine()` (one cached engine, `.env` found from any folder) and
  `read_sql()` (parameterised queries). Test with `python -m src.db`. **Next:** 1.3 `src/load_to_mysql.py`.
- 2026-12-10: Phase 1.3 done: `src/load_to_mysql.py` loads all 11 tables (~1.46M rows, ~50s); row counts match every
  CSV and a second run gives the same counts. **Next:** 1.4 `sql/02_data_quality.sql`.
- 2026-12-10: Phase 1.4 done: `sql/02_data_quality.sql` (read-only checks A–G, with findings at the bottom). Headlines:
  carrier dates are unreliable (1,359 handed to the carrier before approval); reviews written before delivery average
  1.99 stars vs 4.28 after; 2017-01 to 2018-08 holds 99.65% of orders. **Next:** 1.5 `geo_zip`, then 1.6 clean views.
- 2026-12-10: Phases 1.5–1.6 done (section H of `sql/02_data_quality.sql`): `geo_zip` (19,010 prefixes, points outside
  Brazil dropped), `v_orders_clean` (96,470 delivered orders, 6.8% late), `v_reviews_latest` (one review per order,
  98,673), `v_products_en` (unknown category kept). First signal: late orders average 2.27★ and 62.4% bad reviews, vs
  4.29★ and 9.2% on time. **Next:** 1.7 analysis views in `sql/03_analysis_views.sql`.
- 2026-12-10: Phase 1.7 done: 8 analysis views in `sql/03_analysis_views.sql`, each checked for grain and reconciled to
  `order_items`. Headlines: repeat buyers 3.0%; month-1 retention under 0.6% in every cohort checked; late orders 6.8%;
  18 of 74 categories = 81% of revenue; top 10% of sellers = 67% of revenue and 62% of bad reviews; 55% of signed sellers
  never sold. **Next:** optional `sp_kpis_between`, or Phase 2 notebooks.
- 2026-12-10: Phase 1.8 done: `sql/04_procedures.sql` with `sp_kpis_between(start, end)`: headline KPIs for any date
  range plus the previous period of the same length, with input validation (SIGNAL). Matches `v_monthly_kpis`; callable
  from Python. **Phase 1 complete.** **Next:** Phase 2, notebook `01_data_quality.ipynb`.
- 2026-12-10: Phase 2 started. `notebooks/01_data_quality.ipynb` done (missing values, duplicates, skew/outliers,
  timestamp order, date coverage; 3 figures in `reports/figures/`). Added `src/viz.py`, a shared chart style.
  **Next:** `02_eda_business_overview.ipynb`.
- 2026-12-10: `02_eda_business_overview.ipynb` done (growth, Black Friday, weekday × hour, category Pareto, states and
  freight burden, payments and instalments; 6 figures). Answers question 1. **Next:** `03_customers_retention.ipynb`.
- 2026-12-10: `03_customers_retention.ipynb` done (repeat rate, cohort heatmap, time to 2nd order, RFM, return rate by
  first-order experience with z-tests, by state/category/payment; 5 figures). Answers question 2. Key result: a bad first
  order lowers the 180-day return rate only slightly (1.60% vs 1.95%, p = 0.039; late 1.51% vs 1.92%, p = 0.077), so low
  retention looks structural; late delivery mainly hurts satisfaction. **Next:** `04_delivery_vs_satisfaction.ipynb`.
- 2026-12-10: `04_delivery_vs_satisfaction.ipynb` done (Mann-Whitney + Cliff's delta, chi-square + Cramér's V, logistic
  regression with controls + average marginal effects, ordinal robustness check, lateness drivers model; 5 figures).
  Answers questions 3 and 4: bad-review odds 5.1× at 1–3 days late, 44.5× at 8–14 days after controls; distance (10.3×
  beyond 2,000 km) and tight promises drive lateness. **Next:** `05_sellers_and_funnel.ipynb`.
- 2026-12-10: `05_sellers_and_funnel.ipynb` done (Lorenz/Gini, excess bad reviews per seller, Spearman late vs bad,
  funnel with a timing-bias check, channel chi-square + Wilson CIs, business/lead types; 4 figures). Answers questions
  5 and 6: Gini 0.79, top 10% of sellers = 67% of revenue; 10 highest-excess sellers cause more excess bad reviews than
  all 39 high-rate sellers; paid search and direct traffic convert best (~6.3% of leads sell), email/social worst.
  **Next:** `06_model_bad_review.ipynb`.
- 2026-12-10: `06_model_bad_review.ipynb` done (prediction moment = review request, found in the data; seller late
  history via an as-of join; time-based split; LR vs RF vs HistGradientBoosting; PR-AUC, recall at 50% precision,
  calibration; at-dispatch comparison; SHAP; targeting vs the "contact every late order" rule; value under stated
  assumptions; model saved to `models/`). Answers question 7: PR-AUC 0.31 vs 0.10 baseline; top 10% of orders hold 37%
  of bad reviews. **Phase 2 complete. Next:** Phase 3, `src/export_views.py`.
- 2026-12-10: Phase 3 done: `src/export_views.py` (`python -m src.export_views`, ~2 min) writes 13 Parquet files plus
  `manifest.json` to `data/processed/` (5.2 MB): a slim filterable `orders` table, the 7 analysis views, city/state
  coordinates and the model outputs. Checked: revenue, order counts and rates match the database; all keys join.
  Notebook 06 now also saves the model metrics and SHAP importance. **Next:** Phase 4, the Dash dashboard.
- 2026-12-10: Phase 4 stage 1: Dash app shell (Mantine 9 / React 19), Gruvbox light/dark theme following the OS with a
  toggle, Tabler icons, Inter + JetBrains Mono, sidebar filters kept in the URL (shareable links), count-up KPIs,
  skeleton loaders, reduced-motion support. Pages: Executive summary, Overview, Methodology. **Next:** Customers,
  Delivery & Satisfaction, Geography, Sellers & Funnel, Model & What-if.
- 2026-12-10: Phase 4 stage 2: the five remaining pages. Customers (cohorts, RFM treemap that filters an AG Grid
  table), Delivery & Satisfaction (lateness-threshold slider; live Mann-Whitney and chi-square tests), Geography
  (animated monthly state map, click a state to filter, seller → customer routes), Sellers & Funnel (Lorenz/Gini,
  excess-bad-review scatter, lead funnel, category bar-chart race), Model & What-if (PR curves, SHAP, two what-ifs).
  Every page checked against notebooks 03–06 and in both themes. Fixed a silent int8 overflow in the data loader.
  **Next:** 4.4 polish, 4.5 tests and CI.
- 2026-12-10: Phase 4.4 polish: CSV download on every chart (in the browser, from the chart's own data) and PNG on
  every chart, Plotly transitions disabled for reduced-motion users, phone layout checked at 390 px on every page
  (map and race heights, scrolling tables, a legend that wraps). **Next:** 4.5 tests and CI.
- 2026-12-17: Set up a second PC (Git, Python 3.12.10, MySQL 8.4.9) and rebuilt the whole pipeline from the Kaggle
  CSVs: all row counts match, and 9 of the 10 exported Parquet files came out identical (the 3 model files come from
  notebook 06 and were not rebuilt). The exception exposed a bug: `v_rfm`
  scored recency and spend with `NTILE(5)`, which splits tied values at a boundary in arbitrary row order, so about 300
  people landed in different segments. Switched to `CEIL(5 * CUME_DIST())` (ties share a score, results are
  reproducible), sorted the RFM export, and re-ran notebook 03 (shares moved by at most 0.4 points; conclusions
  unchanged). See `docs/decisions.md`. **Next:** 4.5 tests and CI.
- 2026-12-18: Phase 4.5 done. `tests/`: 295 pytest tests that run every callback over HTTP like the browser (page
  load, 5 filter cases down to no orders, slider ends, toggle options, both themes, clicks, downloads, notebook
  statistics). Checked by breaking the app on purpose, which led to one more test. GitHub Actions runs them on every
  push. Lighthouse on every page (mobile median of 3, desktop, both themes) led to: compressed responses
  (flask-compress), a feedback loop fixed in `countup.js`, per-page meta descriptions, robots.txt, `lang`, screen-reader
  names on the menu and slider thumbs, and computed contrast fixes in both themes. Accessibility, best practices and SEO
  are 100 (95 on the two AG Grid pages); chart-page performance is limited by Plotly's bundle. Scores in the README.
  **Next:** 4.6 deploy to Render.
- 2026-12-18: Phase 4.6 done: live at https://olist-dashboard-3fx4.onrender.com/ (Render Blueprint `render.yaml`,
  free plan, gunicorn 1 worker × 4 threads, dashboard-only requirements, deploys only after CI passes). Checked live:
  all 8 pages, 102 callback runs over 3 filter cases with 0 failures (median 0.32 s), statistics match the notebooks,
  Brotli compression works through Render's proxy; Lighthouse matches the local scores. One brief outage (two 502s
  during the first Lighthouse run) could not be reproduced: memory peaks at 357 MB with 8 callbacks at once and
  compression is fast, so it was most likely a Render-side restart. **Next:** Phase 5, Power BI.
