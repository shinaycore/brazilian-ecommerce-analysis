-- =====================================================================================
-- 03_analysis_views.sql: analysis views that feed Python, the Dash app and Power BI
--
-- Built on the clean objects from 02_data_quality.sql (v_orders_clean, v_reviews_latest,
-- v_products_en, geo_zip). Safe to re-run: CREATE OR REPLACE VIEW.
--
-- Definitions used throughout:
--   * revenue     = SUM(item price): product sales. Freight is kept separate, because it
--                   pays the carrier; order_total = revenue + freight.
--   * Orders      = delivered orders only (v_orders_clean).
--   * People      = customer_unique_id.
--   * Time-based views (KPIs, cohorts, RFM, SLA, categories, sellers) use the
--     2017-01-01 to 2018-08-31 analysis window (in_analysis_window).
-- =====================================================================================

USE olist;


-- -------------------------------------------------------------------------------------
-- 1. v_order_facts: one row per delivered order, everything the analysis needs about it
--    Technique: aggregate each child table to one row per order in a CTE BEFORE joining.
--    Joining order_items and order_payments directly would multiply rows (2 items x
--    2 payments = 4 rows) and double-count money.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_order_facts AS
WITH items AS (
    SELECT i.order_id,
           COUNT(*)                     AS n_items,
           COUNT(DISTINCT i.seller_id)  AS n_sellers,
           COUNT(DISTINCT i.product_id) AS n_products,
           SUM(i.price)                 AS revenue,
           SUM(i.freight_value)         AS freight,
           SUM(p.weight_g)              AS total_weight_g
    FROM order_items i
    JOIN v_products_en p ON p.product_id = i.product_id
    GROUP BY i.order_id
),
-- The most expensive item decides the order's main seller and category
-- (1.3% of orders have more than one seller).
main_item AS (
    SELECT i.order_id, i.seller_id, p.category,
           ROW_NUMBER() OVER (PARTITION BY i.order_id ORDER BY i.price DESC, i.order_item_id) AS rn
    FROM order_items i
    JOIN v_products_en p ON p.product_id = i.product_id
),
payments AS (
    SELECT order_id,
           COUNT(*)                  AS n_payments,
           SUM(payment_value)        AS amount_paid,
           MAX(payment_installments) AS installments
    FROM order_payments
    GROUP BY order_id
),
-- The largest payment decides the order's payment type (vouchers are often a small top-up).
main_payment AS (
    SELECT order_id, payment_type,
           ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY payment_value DESC, payment_sequential) AS rn
    FROM order_payments
)
SELECT
    o.order_id,
    o.customer_unique_id,
    o.customer_city,
    o.customer_state,
    o.order_purchase_timestamp,
    o.purchase_date,
    o.purchase_month,
    o.in_analysis_window,
    -- basket
    it.n_items,
    it.n_sellers,
    it.n_products,
    it.revenue,
    it.freight,
    it.revenue + it.freight                          AS order_total,
    ROUND(it.freight / NULLIF(it.revenue, 0), 4)     AS freight_ratio,
    it.total_weight_g,
    mi.category                                      AS main_category,
    -- seller
    mi.seller_id                                     AS main_seller_id,
    s.seller_state,
    o.customer_state = s.seller_state                AS same_state,
    -- great-circle distance between customer and seller (haversine formula, Earth radius
    -- 6,371 km). NULL when either zip prefix has no coordinates.
    ROUND(2 * 6371 * ASIN(SQRT(
          POW(SIN(RADIANS(gs.lat - gc.lat) / 2), 2)
        + COS(RADIANS(gc.lat)) * COS(RADIANS(gs.lat)) * POW(SIN(RADIANS(gs.lng - gc.lng) / 2), 2)
    )), 1)                                           AS distance_km,
    -- payment
    mp.payment_type,
    pay.installments,
    pay.n_payments,
    pay.amount_paid,
    -- delivery
    o.delivery_days,
    o.estimated_days,
    o.days_late,
    o.is_late,
    -- review (NULL for the 646 delivered orders without one)
    r.review_score,
    r.is_bad_review
FROM v_orders_clean o
JOIN items it            ON it.order_id = o.order_id
JOIN main_item mi        ON mi.order_id = o.order_id AND mi.rn = 1
JOIN sellers s           ON s.seller_id = mi.seller_id
LEFT JOIN payments pay   ON pay.order_id = o.order_id
LEFT JOIN main_payment mp ON mp.order_id = o.order_id AND mp.rn = 1
LEFT JOIN v_reviews_latest r ON r.order_id = o.order_id
LEFT JOIN geo_zip gc     ON gc.zip_code_prefix = o.customer_zip_code_prefix
LEFT JOIN geo_zip gs     ON gs.zip_code_prefix = s.seller_zip_code_prefix;


-- -------------------------------------------------------------------------------------
-- 2. v_monthly_kpis: the headline numbers per month
--    Technique: LAG() reads the previous month's value for month-on-month growth;
--    SUM() OVER (ORDER BY month) gives a running total. A customer is "new" in the
--    month of their first order, found over ALL delivered orders (so a 2016 buyer is
--    not counted as new in 2017).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_monthly_kpis AS
WITH first_month AS (
    SELECT customer_unique_id, MIN(purchase_month) AS first_month
    FROM v_order_facts
    GROUP BY customer_unique_id
),
monthly AS (
    SELECT
        f.purchase_month                                         AS month,
        SUM(f.revenue)                                           AS revenue,
        SUM(f.freight)                                           AS freight,
        COUNT(*)                                                 AS orders,
        COUNT(DISTINCT f.customer_unique_id)                     AS customers,
        COUNT(DISTINCT CASE WHEN fm.first_month = f.purchase_month
                            THEN f.customer_unique_id END)       AS new_customers,
        AVG(f.review_score)                                      AS avg_review,
        AVG(f.is_late)                                           AS late_share
    FROM v_order_facts f
    JOIN first_month fm ON fm.customer_unique_id = f.customer_unique_id
    WHERE f.in_analysis_window
    GROUP BY f.purchase_month
)
SELECT
    month,
    revenue,
    freight,
    orders,
    ROUND(revenue / orders, 2)                                              AS aov,
    customers,
    new_customers,
    customers - new_customers                                               AS returning_customers,
    ROUND(100 * (revenue - LAG(revenue) OVER w) / LAG(revenue) OVER w, 1)   AS revenue_mom_pct,
    ROUND(100 * (orders  - LAG(orders)  OVER w) / LAG(orders)  OVER w, 1)   AS orders_mom_pct,
    SUM(revenue) OVER w                                                     AS revenue_running_total,
    ROUND(avg_review, 2)                                                    AS avg_review,
    ROUND(100 * late_share, 1)                                              AS pct_late
FROM monthly
WINDOW w AS (ORDER BY month);


-- -------------------------------------------------------------------------------------
-- 3. v_cohort_retention: of the people who first bought in month X, how many bought
--    again 1, 2, 3 ... months later?
--    Technique: MIN() OVER (PARTITION BY person) attaches each person's first month
--    (their cohort) to every row without collapsing the rows; TIMESTAMPDIFF(MONTH ...)
--    counts months since then; FIRST_VALUE() fetches the cohort size (month 0).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_cohort_retention AS
WITH customer_months AS (
    SELECT DISTINCT customer_unique_id, purchase_month
    FROM v_order_facts
),
with_cohort AS (
    SELECT customer_unique_id,
           purchase_month,
           MIN(purchase_month) OVER (PARTITION BY customer_unique_id) AS cohort_month
    FROM customer_months
),
cohort_counts AS (
    SELECT cohort_month,
           TIMESTAMPDIFF(MONTH, cohort_month, purchase_month) AS month_number,
           COUNT(*)                                           AS active_customers
    FROM with_cohort
    GROUP BY cohort_month, month_number
)
SELECT
    cohort_month,
    month_number,
    active_customers,
    FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_month ORDER BY month_number) AS cohort_size,
    ROUND(100 * active_customers
          / FIRST_VALUE(active_customers) OVER (PARTITION BY cohort_month ORDER BY month_number), 2) AS retention_pct
FROM cohort_counts
WHERE cohort_month BETWEEN '2017-01-01' AND '2018-08-01';


-- -------------------------------------------------------------------------------------
-- 4. v_rfm: Recency, Frequency, Monetary value per person, scored 1-5, plus a segment
--    Technique: recency and spend are scored 1-5 with CEIL(5 * CUME_DIST()): roughly equal
--    fifths, but people with the same value always share a score. NTILE(5) makes exactly
--    equal groups and so splits a tie at a boundary (e.g. everyone who spent R$ 69.90) in
--    whatever order MySQL reads the rows, so two runs could give different segments.
--    Frequency is scored with CASE: about 97% of people have exactly one order.
--    Recency is measured from 2018-09-01, the day after the analysis window ends.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_rfm AS
WITH customer_stats AS (
    SELECT customer_unique_id,
           MIN(purchase_date) AS first_purchase,
           MAX(purchase_date) AS last_purchase,
           COUNT(*)           AS frequency,
           SUM(revenue)       AS monetary
    FROM v_order_facts
    WHERE in_analysis_window
    GROUP BY customer_unique_id
),
scored AS (
    SELECT c.*,
           DATEDIFF('2018-09-01', c.last_purchase)          AS recency_days,
           -- CEIL returns a DOUBLE here, so cast back to a whole number
           CAST(CEIL(5 * CUME_DIST() OVER (ORDER BY c.last_purchase)) AS SIGNED) AS r_score,  -- 5 = most recent
           CASE WHEN c.frequency = 1 THEN 1
                WHEN c.frequency = 2 THEN 3
                ELSE 5 END                                                       AS f_score,
           CAST(CEIL(5 * CUME_DIST() OVER (ORDER BY c.monetary)) AS SIGNED)      AS m_score   -- 5 = highest spend
    FROM customer_stats c
)
SELECT
    customer_unique_id,
    first_purchase,
    last_purchase,
    recency_days,
    frequency,
    monetary,
    r_score,
    f_score,
    m_score,
    CONCAT(r_score, f_score, m_score) AS rfm_code,
    CASE
        WHEN frequency >= 2 AND r_score >= 4 THEN 'Champions'
        WHEN frequency >= 2                  THEN 'Loyal'
        WHEN r_score >= 4 AND m_score >= 4   THEN 'New big spenders'
        WHEN r_score >= 4                    THEN 'New customers'
        WHEN r_score <= 2 AND m_score >= 4   THEN 'Lost big spenders'
        WHEN r_score <= 2                    THEN 'Lost'
        ELSE                                      'Needs attention'
    END AS segment
FROM scored;


-- -------------------------------------------------------------------------------------
-- 5. v_delivery_sla: delivery performance and satisfaction by state, month and category
--    Technique: conditional aggregation (AVG of a 0/1 flag = a percentage; AVG(CASE ...)
--    averages only the matching rows). The three breakdowns are stacked with UNION ALL
--    in one "long" table: filter on `dimension` to get the one you want.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_delivery_sla AS
WITH f AS (
    SELECT * FROM v_order_facts WHERE in_analysis_window
)
SELECT 'state' AS dimension, customer_state AS dimension_value,
       COUNT(*)                                              AS orders,
       ROUND(100 * AVG(NOT is_late), 1)                      AS pct_on_time,
       ROUND(AVG(delivery_days), 1)                          AS avg_delivery_days,
       ROUND(AVG(estimated_days), 1)                         AS avg_estimated_days,
       ROUND(AVG(CASE WHEN is_late THEN days_late END), 1)   AS avg_days_late_when_late,
       ROUND(AVG(review_score), 2)                           AS avg_review,
       ROUND(100 * AVG(is_bad_review), 1)                    AS pct_bad_review
FROM f GROUP BY customer_state
UNION ALL
SELECT 'month', DATE_FORMAT(purchase_month, '%Y-%m'),
       COUNT(*), ROUND(100 * AVG(NOT is_late), 1), ROUND(AVG(delivery_days), 1), ROUND(AVG(estimated_days), 1),
       ROUND(AVG(CASE WHEN is_late THEN days_late END), 1), ROUND(AVG(review_score), 2), ROUND(100 * AVG(is_bad_review), 1)
FROM f GROUP BY purchase_month
UNION ALL
SELECT 'category', main_category,
       COUNT(*), ROUND(100 * AVG(NOT is_late), 1), ROUND(AVG(delivery_days), 1), ROUND(AVG(estimated_days), 1),
       ROUND(AVG(CASE WHEN is_late THEN days_late END), 1), ROUND(AVG(review_score), 2), ROUND(100 * AVG(is_bad_review), 1)
FROM f GROUP BY main_category;


-- -------------------------------------------------------------------------------------
-- 6. v_category_perf: revenue and satisfaction per category, with a Pareto (ABC) split
--    Technique: RANK() for the revenue rank; SUM() OVER (ORDER BY revenue DESC ROWS
--    UNBOUNDED PRECEDING) for the cumulative share. Items are first grouped to one row
--    per (order, category), so an order with 3 items in one category counts its review
--    once, not three times.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_category_perf AS
WITH order_category AS (
    SELECT i.order_id, p.category, SUM(i.price) AS revenue, COUNT(*) AS items
    FROM order_items i
    JOIN v_products_en p  ON p.product_id = i.product_id
    JOIN v_orders_clean o ON o.order_id = i.order_id AND o.in_analysis_window
    GROUP BY i.order_id, p.category
),
category_totals AS (
    SELECT oc.category,
           SUM(oc.revenue)                     AS revenue,
           COUNT(*)                            AS orders,
           SUM(oc.items)                       AS items,
           ROUND(AVG(r.review_score), 2)       AS avg_review,
           ROUND(100 * AVG(r.is_bad_review), 1) AS pct_bad_review
    FROM order_category oc
    LEFT JOIN v_reviews_latest r ON r.order_id = oc.order_id
    GROUP BY oc.category
),
ranked AS (
    SELECT c.*,
           RANK() OVER (ORDER BY revenue DESC)                                   AS revenue_rank,
           100 * revenue / SUM(revenue) OVER ()                                  AS share,
           100 * SUM(revenue) OVER (ORDER BY revenue DESC ROWS UNBOUNDED PRECEDING)
               / SUM(revenue) OVER ()                                            AS cumulative_share
    FROM category_totals c
)
SELECT
    category,
    revenue,
    orders,
    items,
    ROUND(revenue / items, 2)         AS avg_item_price,
    avg_review,
    pct_bad_review,
    revenue_rank,
    ROUND(share, 2)                   AS revenue_share_pct,
    ROUND(cumulative_share, 2)        AS cumulative_share_pct,
    -- A = the categories that make up the first 80% of revenue, B = the next 15%, C = the rest
    CASE WHEN cumulative_share - share < 80 THEN 'A'
         WHEN cumulative_share - share < 95 THEN 'B'
         ELSE 'C' END                 AS pareto_class
FROM ranked;


-- -------------------------------------------------------------------------------------
-- 7. v_seller_perf: one row per seller (with at least one delivered sale in the window)
--    Technique: DENSE_RANK() ranks by revenue with no gaps after ties; NTILE(10) puts
--    sellers into revenue deciles (1 = top 10%). Shares of total revenue and of all bad
--    reviews show concentration. An order with two sellers counts for both of them.
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_seller_perf AS
WITH order_seller AS (
    SELECT i.order_id, i.seller_id, SUM(i.price) AS revenue, COUNT(*) AS items
    FROM order_items i
    JOIN v_orders_clean o ON o.order_id = i.order_id AND o.in_analysis_window
    GROUP BY i.order_id, i.seller_id
),
seller_totals AS (
    SELECT os.seller_id,
           SUM(os.revenue)                       AS revenue,
           COUNT(*)                              AS orders,
           SUM(os.items)                         AS items,
           ROUND(AVG(r.review_score), 2)         AS avg_review,
           COALESCE(SUM(r.is_bad_review), 0)     AS bad_reviews,
           ROUND(100 * AVG(r.is_bad_review), 1)  AS pct_bad_review,
           ROUND(100 * AVG(o.is_late), 1)        AS pct_late,
           MIN(o.purchase_date)                  AS first_sale,
           MAX(o.purchase_date)                  AS last_sale
    FROM order_seller os
    JOIN v_orders_clean o        ON o.order_id = os.order_id
    LEFT JOIN v_reviews_latest r ON r.order_id = os.order_id
    GROUP BY os.seller_id
)
SELECT
    t.seller_id,
    s.seller_city,
    s.seller_state,
    t.revenue,
    t.orders,
    t.items,
    t.avg_review,
    t.bad_reviews,
    t.pct_bad_review,
    t.pct_late,
    t.first_sale,
    t.last_sale,
    DENSE_RANK() OVER (ORDER BY t.revenue DESC)                     AS revenue_rank,
    NTILE(10)    OVER (ORDER BY t.revenue DESC)                     AS revenue_decile,
    ROUND(100 * t.revenue     / SUM(t.revenue)     OVER (), 3)      AS revenue_share_pct,
    ROUND(100 * t.bad_reviews / SUM(t.bad_reviews) OVER (), 3)      AS bad_review_share_pct
FROM seller_totals t
JOIN sellers s ON s.seller_id = t.seller_id;


-- -------------------------------------------------------------------------------------
-- 8. v_funnel: marketing funnel by lead channel: lead -> signed seller -> seller who sold
--    Technique: LEFT JOINs keep every lead, even those that never closed or never sold;
--    COUNT(column) counts only non-NULL values, so COUNT(seller_id) = closed deals.
--    Sales are aggregated per seller in a CTE first, so the join can't multiply leads.
--    Sales = delivered orders at any date (leads are from 2017-06 to 2018-05).
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_funnel AS
WITH seller_sales AS (
    SELECT i.seller_id,
           COUNT(DISTINCT i.order_id) AS orders,
           SUM(i.price)               AS revenue
    FROM order_items i
    JOIN v_orders_clean o ON o.order_id = i.order_id
    GROUP BY i.seller_id
),
lead_outcomes AS (
    SELECT COALESCE(l.origin, 'unknown')                AS origin,
           l.mql_id,
           d.seller_id,
           DATEDIFF(d.won_date, l.first_contact_date)   AS days_to_close,
           ss.orders                                    AS seller_orders,
           ss.revenue                                   AS seller_revenue
    FROM mkt_leads l
    LEFT JOIN mkt_closed_deals d ON d.mql_id = l.mql_id
    LEFT JOIN seller_sales ss    ON ss.seller_id = d.seller_id
)
SELECT
    origin,
    COUNT(*)                                                         AS leads,
    COUNT(seller_id)                                                 AS closed_deals,
    ROUND(100 * COUNT(seller_id) / COUNT(*), 1)                      AS lead_to_deal_pct,
    ROUND(AVG(days_to_close), 1)                                     AS avg_days_to_close,
    COUNT(seller_orders)                                             AS sellers_with_sales,
    ROUND(100 * COUNT(seller_orders) / NULLIF(COUNT(seller_id), 0), 1) AS deal_to_active_pct,
    ROUND(100 * COUNT(seller_orders) / COUNT(*), 2)                  AS lead_to_active_pct,
    COALESCE(SUM(seller_revenue), 0)                                 AS revenue_from_sellers,
    ROUND(COALESCE(SUM(seller_revenue), 0) / COUNT(*), 2)            AS revenue_per_lead
FROM lead_outcomes
GROUP BY origin;
