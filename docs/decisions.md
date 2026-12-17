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
- **Render setup lives in `render.yaml`** (a Blueprint), so it is versioned with the code instead of typed into a form:
  free plan, gunicorn with **1 worker and 4 threads**. Each worker loads the app and the data separately; the whole
  test suite (every page, ~300 callback runs) peaks at 336 MB in one process, so one worker fits the free plan's
  512 MB, and threads let a page's ~6 callbacks run side by side. Health check: `/robots.txt`.
- **Render installs `requirements-dashboard.txt`**, not the full `requirements.txt` (no Jupyter, SHAP, statsmodels or
  MySQL drivers): a faster build and a smaller service. `requirements.txt` includes it, so each version is pinned in
  one place. CI installs the same file, so a passing CI run shows the deploy has every package it needs.
- **Deploys wait for CI** (`autoDeployTrigger: checksPass`): a push that fails the tests never reaches the live site.
- The free plan sleeps after 15 minutes without visitors; the first visit after that takes about a minute to wake it.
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

## Analysis views (`sql/03_analysis_views.sql`)
- **Revenue = item prices** (product sales). Freight is a separate column, because it pays the carrier; `order_total` = revenue + freight.
  Money comes from `order_items`, not `order_payments`, which include instalment interest.
- Orders = delivered orders only; trend views use the 2017-01 to 2018-08 window.
- An order's **main seller and category** come from its most expensive item (1.3% of orders have several sellers); its
  **payment type** comes from its largest payment.
- RFM: recency and monetary are scored 1–5 with `CEIL(5 * CUME_DIST())`; **frequency uses fixed bands** (1 order / 2 / 3+),
  because 97% of people have one order. Recency is measured from 2018-09-01.
  - *Changed 2026-12-17 (was `NTILE(5)`).* `NTILE` makes exactly equal groups, so where many people share a value at a
    boundary (spend of R$ 39.90 / 69.90 / 109.90 / 179.90, four purchase dates: about 4,100 people) it split them between
    two scores in whatever order MySQL read the rows. A rebuild on a second PC moved about 300 people between segments.
    `CUME_DIST` gives tied values the same rank, so equal people always get the same score and every run matches. The cost:
    groups are roughly, not exactly, a fifth each (19.6–20.3%). Segment shares moved by at most 0.4 points (e.g. Lost big
    spenders 14.7% → 14.9% of people); the conclusions in notebook 03 are unchanged.
  - The export sorts `rfm.parquet` by customer, so re-exporting gives a byte-identical file.
- Distance uses the haversine formula, written out so it can be explained; it matches MySQL's `ST_Distance_Sphere`
  (São Paulo → Rio: 360.5 km both ways).
- The views are nested (for example `v_monthly_kpis` reads `v_order_facts`), so heavy ones take 10–25 s. That's fine for
  notebooks; the dashboard reads Parquet exports instead (Phase 3).

## Statistics and model (notebooks 04–06)
- Review scores are compared with **rank-based tests** (Mann-Whitney U, Cliff's delta), because stars are ordered
  categories. With ~96k orders almost everything is significant, so every test reports an **effect size**.
- Chi-square by state combines AC, AP and RR (under 100 orders each) so every expected count is at least 5.
- Channel comparisons in the funnel use only **sellers signed before July 2018**: deals run until November 2018 but sales
  data ends in August, so later signings never had time to sell.
- **The model predicts at the review request, not at delivery** (a change from the plan's "at or before delivery").
  The data shows the request goes out at the earlier of delivery and the estimated date: 74% of late orders are reviewed
  before the parcel arrives. Features are limited to what is known then: `is_late`, days early, days in transit up to
  the request; never the final days late or total delivery time. The 263 reviews written before the request are excluded.
- **Seller history uses past orders only**: an as-of join (`merge_asof`) on deliveries completed before the order was
  placed, shrunk towards the training-period late rate with a weight of 20 orders.
- Tree models get categories through **`TargetEncoder`** (cross-fitted), not the booster's native categorical support,
  because SHAP's TreeExplainer gives non-additive explanations for native categorical splits (checked: gap 10.4 vs 0.0).
- Train on purchases from January 2017 to March 2018, test on April to August 2018; gradient boosting settings are tuned
  on January to March 2018 inside the training period. The three models tie (PR-AUC 0.31–0.32); gradient boosting is
  kept, and logistic regression would be an equally valid production choice.

## Dashboard data (`src/export_views.py`)
- Besides one Parquet file per analysis view, the export writes a **slim order-level table** (`orders.parquet`, 96k
  rows): pre-aggregated views can't be re-filtered by state or category, and the dashboard's global filters need that.
  pandas aggregates 96k rows in milliseconds.
- Customer and seller IDs are replaced by **integer keys** (sorted, so stable between runs): smaller files, and the keys
  still join orders to RFM and to sellers.
- Map coordinates: customer zip coordinates (`geo_zip`) averaged per city and per state, so a state's point sits where
  its customers are. 50 small cities (56 orders) have no coordinates.
- Model outputs (predictions, metrics, SHAP importance) are written to `models/` by notebook 06 and copied without order
  IDs; the model itself stays out of git. All Parquet files are committed (5.2 MB in total, zstd-compressed).

## Dashboard design (Phase 4)
- **Dash Mantine Components instead of dash-bootstrap-components** (changed 2026-12-10, agreed with the owner): a
  modern app shell, and a built-in light/dark toggle that remembers the choice and doesn't flash the wrong theme on load.
  Chart callbacks listen to the toggle's `computedColorScheme` and restyle their figures.
- **Gruvbox theme** in both modes. Gruvbox's own accents fail a colour-blind/legibility check for chart marks (too light
  in dark mode, blue and aqua too grey), so chart colours keep the Gruvbox hues but adjust lightness and chroma in OKLCH
  until they pass. Validated with the dataviz palette checker on both surfaces:
  - dark (surface `#32302f`): `#009298` blue, `#d65d0e` orange, `#649e67` aqua, `#b16286` purple, `#c88b05` yellow
  - light (surface `#f9f5d7`): `#01889f`, `#af3a03`, `#327e52`, `#8f3f71`, `#af7107`
  - Colour-blind separation is in the 6–8 "floor" band, so charts with several series always carry direct labels.
  - Sequential (heatmaps): light `#7ab8b3 → #0b5f66`, dark `#2f7a78 → #a6dccf`. Red is reserved for "bad/late".
- **Tabler icons** (via dash-iconify), **Inter** + **JetBrains Mono** fonts, **dash-ag-grid** tables.
- Extras agreed beyond the original plan: an Executive Summary landing page, a Methodology page, insight lines and event
  markers on charts, filters in the URL, CSV/PNG export, tests with GitHub Actions, and a Lighthouse score.
- Dash Mantine Components 3 runs on Mantine 9 and needs **React 19**; Dash 4.5 defaults to React 18, so `app.py` sets
  the React version before creating the app.
- The theme **follows the operating system's light/dark setting** until the user toggles it; the choice is then kept
  in the browser (localStorage).
- The filter controls, the filter store and the URL are synchronised by **one callback** (Dash rejects two callbacks
  that feed each other); `ctx.triggered_id` tells whether the URL or a control changed.
- Month-over-month KPIs flag that **August 2018 is incomplete**: orders placed late in August were often still in
  transit when the data ends, which makes August look worse than it was, most of all for distant states.
- **Which charts follow the filters.** Pages rebuild their numbers from `orders.parquet` with the filters applied
  (cohorts, sellers, geography, delivery). Two things are fixed and carry a lock badge: the model results (notebook
  06's test months) and the lead funnel (the marketing data has no order dates or customer states). RFM segments are
  scored on each customer's whole history; the filters choose which customers are shown.
- **Live statistics on the Delivery page.** Mann-Whitney U with Cliff's delta and chi-square with Cramér's V are run
  on the filtered orders at the chosen lateness threshold; at 1 day they reproduce notebook 04. The adjusted odds
  ratios need the full regression, so they are shown as a fixed table from the notebook.
- **Map borders.** Plotly has no Brazilian state borders, so the map uses IBGE borders from
  `codeforamerica/click_that_hood`, simplified from 3.4 MB to 79 KB with Douglas-Peucker (`src/simplify_geojson.py`,
  tolerance ~3 km). Animation frames reuse the first frame's borders. Orders and revenue are coloured on a log scale;
  on a linear one São Paulo (40,399 orders vs 40 in Roraima) makes every other state the same colour.
- **Small integer types are widened on load.** The exports store counts as int8/int16; NumPy arithmetic on them
  overflows silently (it turned paid search's 6.3% conversion into 0.01%), so `dashboard/data.py` converts them to
  int64 when it reads a file.
- **What-ifs instead of a retention slider.** The plan listed "late-delivery reduction" and "retention uplift"
  sliders. Retention is ~0.5% in every cohort (notebook 03), so a retention slider would mostly show its own
  assumption. The Model page has instead (1) contacting the riskiest X% of orders, with cost and prevention rate as
  sliders (defaults from notebook 06), and (2) making X% of late deliveries on time, labelled as an association.
- **Treemap clicks select, not zoom** (`assets/treemap.js`): Plotly zooms into a clicked tile unless a handler
  cancels it, which also cancels the click event, so the script passes the click to Dash itself.
- **CSV export runs in the browser** (`assets/export.js`). Every chart has a download button that turns the traces
  the user is looking at into CSV (columns named after the axis titles), instead of one server callback per chart.
  It reads Plotly's decoded `_fullData` (Plotly for Python 6 sends number arrays base64-encoded) and skips helper
  layers (anything drawn without hover). Maps export the real values, not the log10 values used for colour. Two
  exports stay on the server because they carry more than the chart shows: the monthly KPIs and the full cohort table.
- **Reduced motion covers the charts too.** The CSS fades and the count-up already stop for users who ask for less
  motion; `export.js` also wraps `Plotly.react`/`newPlot` to set chart transitions to 0 ms for them. Play buttons
  (map, race) still animate, because the user asks for that motion explicitly.
- **Phone layout** checked with Chrome's device emulation at 390 px (a real 390 px window isn't possible: Chrome's
  minimum window width is ~500 px). No page scrolls sideways; wide tables scroll inside their card; tall maps and the
  race get shorter heights below 600 px.

## Tests and quality (Phase 4.5)
- **Tests call callbacks over HTTP, the way the browser does** (`tests/helpers.py`): read `/_dash-dependencies`, POST
  the inputs to `/_dash-update-component`. That covers Dash's routing, `ctx.triggered_id` and the JSON the browser gets,
  with no browser and no database, so CI only needs Python and the committed Parquet files. Inputs a test doesn't set
  take their starting value from the page layouts. Not covered: the browser-only scripts in `assets/` (CSV export,
  treemap clicks, count-up), which were checked by hand in Phase 4.4.
- **What the 295 tests check:** every page renders its whole layout; every callback runs on page load, under five
  filter cases (all data, a typical filter, one month, 4 orders, no orders), at both ends of every slider, for every
  toggle option and in both themes; no text shows NaN/inf; with no matching orders every insight says so; URL ↔
  filters, reset, map and treemap clicks, CSV downloads; and the statistics that must equal notebooks 04–06.
- **The suite was tested by breaking the app on purpose** (flipped the sign of Cliff's δ, stopped the URL sync, removed
  an empty-data guard). The first two failed the right tests; the third didn't, because without the guard the chart
  showed "1 of 0 categories make 80%" rather than crashing. That led to the "every insight says so" test.
- **The map ignores the state filter on purpose** (every state stays visible and clickable; selected ones are outlined),
  so it is the one chart exempt from "no data when no orders match". A test pins that behaviour instead.
- **Lighthouse** is run locally on a production-mode server (`debug=False`): every page, mobile (median of 3 runs, the
  mobile score varies between runs) and desktop, and accessibility in both themes (headless Chrome renders dark mode;
  the light run forces `prefers-color-scheme: light`). Scores are in the README.
- **Fixes from Lighthouse:**
  - Responses are compressed (`Dash(compress=True)`, which uses the small `flask-compress` package, added to
    `requirements.txt`): the summary page went from 3.9 MB to 1.1 MB. gunicorn on Render does not compress by itself.
  - `assets/countup.js` set itself off: each animation frame's text update triggered its own observer, which then
    searched the whole page. It now reacts only to new elements or a changed value.
  - Each page has its own meta description (`register_page(description=...)`, which also fills the link-preview tags);
    `/robots.txt` is a real file instead of the app's HTML; `<html lang="en">` is added by an index hook that runs after
    Mantine's, which rewrites the bare `<html>` tag (a test checks both survive).
  - Screen-reader names on the menu button and on the slider thumbs (`thumbLabel`: an `aria-label` on the slider only
    reached the wrapper, not the focusable thumb).
  - Contrast, all computed rather than picked by eye: the summary page's accent colours have text-only variants
    (`--gb-*-text`, mixed towards the text colour until 4.6:1 on every background they sit on, in both themes); the light
    theme's muted grey is `#685e56` instead of Gruvbox's `#7c6f64` (3.5:1); the KPI change badges are slightly darker in
    light mode (Mantine's teal-on-teal was 4.33:1). Badge contrast was also measured in a real browser.
- **Not fixed, by choice:**
  - Chart pages score lower on performance than the text pages: they need Plotly's full library (about 1 MB
    compressed). Plotly's smaller partial bundles leave out either the treemap or the maps, which the pages use.
  - AG Grid's header markup fails `aria-required-children` (accessibility 95 on the two pages with a table); it is the
    library's own markup.
  - Lighthouse's new "agentic browsing" category (llms.txt and similar) is not targeted.
