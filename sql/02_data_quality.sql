-- =====================================================================================
-- 02_data_quality.sql: data-quality checks, then the cleaned tables and views built on them
--
-- Sections A-G are read-only checks (SELECTs only):
--   A row counts, B keys and orphans, C duplicates, D missing values,
--   E impossible timestamps, F suspicious values, G date coverage.
-- Section H builds what the rest of the project reads from:
--   geo_zip (table), v_orders_clean, v_reviews_latest, v_products_en (views).
-- The whole file is safe to re-run: H drops and recreates its objects.
-- Findings from the checks are summarised at the bottom of this file.
-- =====================================================================================

USE olist;


-- -------------------------------------------------------------------------------------
-- A. Row counts (should match the CSVs; the loader already checks this)
-- -------------------------------------------------------------------------------------
SELECT 'customers' AS table_name, COUNT(*) AS n_rows FROM customers
UNION ALL SELECT 'orders',               COUNT(*) FROM orders
UNION ALL SELECT 'order_items',          COUNT(*) FROM order_items
UNION ALL SELECT 'order_payments',       COUNT(*) FROM order_payments
UNION ALL SELECT 'order_reviews',        COUNT(*) FROM order_reviews
UNION ALL SELECT 'products',             COUNT(*) FROM products
UNION ALL SELECT 'sellers',              COUNT(*) FROM sellers
UNION ALL SELECT 'geolocation',          COUNT(*) FROM geolocation
UNION ALL SELECT 'category_translation', COUNT(*) FROM category_translation
UNION ALL SELECT 'mkt_leads',            COUNT(*) FROM mkt_leads
UNION ALL SELECT 'mkt_closed_deals',     COUNT(*) FROM mkt_closed_deals;


-- -------------------------------------------------------------------------------------
-- B. Keys and orphans
-- Foreign keys already guarantee every child row has a parent. These checks cover the
-- other direction (parents with no children) and the relationships without a foreign key.
-- -------------------------------------------------------------------------------------

-- B1. Orders with no items, no payment or no review, by status.
--     NOT EXISTS is used instead of LEFT JOIN ... IS NULL: it states the question directly
--     and stops at the first match.
SELECT
    o.order_status,
    COUNT(*)                                                                                AS orders,
    SUM(NOT EXISTS (SELECT 1 FROM order_items    i WHERE i.order_id = o.order_id))          AS no_items,
    SUM(NOT EXISTS (SELECT 1 FROM order_payments p WHERE p.order_id = o.order_id))          AS no_payment,
    SUM(NOT EXISTS (SELECT 1 FROM order_reviews  r WHERE r.order_id = o.order_id))          AS no_review
FROM orders o
GROUP BY o.order_status
ORDER BY orders DESC;

-- B2. Closed deals whose seller never made a sale (no foreign key, by design).
SELECT
    COUNT(*)                                                                         AS closed_deals,
    SUM(NOT EXISTS (SELECT 1 FROM sellers s WHERE s.seller_id = d.seller_id))        AS seller_never_sold,
    ROUND(100 * AVG(NOT EXISTS (SELECT 1 FROM sellers s WHERE s.seller_id = d.seller_id)), 1) AS pct_never_sold
FROM mkt_closed_deals d;

-- B3. Customer and seller zip prefixes missing from geolocation (these can't be put on a map).
SELECT 'customers' AS who,
       COUNT(*) AS n_rows,
       SUM(NOT EXISTS (SELECT 1 FROM geolocation g
                       WHERE g.geolocation_zip_code_prefix = c.customer_zip_code_prefix)) AS zip_not_in_geolocation
FROM customers c
UNION ALL
SELECT 'sellers', COUNT(*),
       SUM(NOT EXISTS (SELECT 1 FROM geolocation g
                       WHERE g.geolocation_zip_code_prefix = s.seller_zip_code_prefix))
FROM sellers s;


-- -------------------------------------------------------------------------------------
-- C. Duplicates
-- -------------------------------------------------------------------------------------

-- C1. People vs customer_id: customer_id is one per order, customer_unique_id is the person.
SELECT
    COUNT(*)                                       AS customer_ids,
    COUNT(DISTINCT customer_unique_id)             AS unique_people,
    COUNT(*) - COUNT(DISTINCT customer_unique_id)  AS extra_ids_from_repeat_orders
FROM customers;

-- C2. Orders with more than one review, and reviews shared by more than one order.
SELECT 'orders with >1 review' AS check_name, COUNT(*) AS n
FROM (SELECT order_id FROM order_reviews GROUP BY order_id HAVING COUNT(*) > 1) t
UNION ALL
SELECT 'review_ids used by >1 order', COUNT(*)
FROM (SELECT review_id FROM order_reviews GROUP BY review_id HAVING COUNT(*) > 1) t;

-- C3. Exact duplicate rows in geolocation, and how many points each zip prefix has.
SELECT
    COUNT(*)                                                    AS geo_rows,
    COUNT(DISTINCT geolocation_zip_code_prefix, geolocation_lat,
                   geolocation_lng, geolocation_city, geolocation_state) AS distinct_rows,
    COUNT(DISTINCT geolocation_zip_code_prefix)                 AS zip_prefixes,
    ROUND(COUNT(*) / COUNT(DISTINCT geolocation_zip_code_prefix), 1) AS avg_rows_per_prefix
FROM geolocation;


-- -------------------------------------------------------------------------------------
-- D. Missing values (NULL profile)
-- -------------------------------------------------------------------------------------

-- D1. Order timestamps: which are missing, broken down by status.
--     SUM(condition) counts rows where the condition is true (MySQL treats TRUE as 1).
SELECT
    order_status,
    COUNT(*)                                     AS orders,
    SUM(order_approved_at IS NULL)               AS no_approved_at,
    SUM(order_delivered_carrier_date IS NULL)    AS no_carrier_date,
    SUM(order_delivered_customer_date IS NULL)   AS no_delivered_date
FROM orders
GROUP BY order_status
ORDER BY orders DESC;

-- D2. Products with missing attributes.
SELECT
    COUNT(*)                                   AS products,
    SUM(product_category_name IS NULL)         AS no_category,
    SUM(product_name_length IS NULL)           AS no_name_length,
    SUM(product_photos_qty IS NULL)            AS no_photos_qty,
    SUM(product_weight_g IS NULL)              AS no_weight,
    SUM(product_length_cm IS NULL)             AS no_dimensions
FROM products;

-- D3. How many reviews come with a written comment.
SELECT
    COUNT(*)                                             AS reviews,
    SUM(review_comment_title IS NOT NULL)                AS with_title,
    SUM(review_comment_message IS NOT NULL)              AS with_message,
    ROUND(100 * AVG(review_comment_message IS NOT NULL), 1) AS pct_with_message
FROM order_reviews;

-- D4. Missing values in the marketing funnel.
SELECT
    (SELECT SUM(origin IS NULL) FROM mkt_leads)                    AS leads_no_origin,
    (SELECT SUM(business_segment IS NULL) FROM mkt_closed_deals)   AS deals_no_segment,
    (SELECT SUM(lead_type IS NULL) FROM mkt_closed_deals)          AS deals_no_lead_type,
    (SELECT SUM(has_company IS NULL) FROM mkt_closed_deals)        AS deals_no_has_company;


-- -------------------------------------------------------------------------------------
-- E. Impossible or inconsistent timestamps
-- -------------------------------------------------------------------------------------

-- E1. Events out of order. The normal sequence is
--     purchase -> approved -> handed to carrier -> delivered to customer.
SELECT 'approved before purchase'         AS check_name, COUNT(*) AS n FROM orders WHERE order_approved_at < order_purchase_timestamp
UNION ALL SELECT 'carrier before purchase',      COUNT(*) FROM orders WHERE order_delivered_carrier_date < order_purchase_timestamp
UNION ALL SELECT 'carrier before approval',      COUNT(*) FROM orders WHERE order_delivered_carrier_date < order_approved_at
UNION ALL SELECT 'delivered before purchase',    COUNT(*) FROM orders WHERE order_delivered_customer_date < order_purchase_timestamp
UNION ALL SELECT 'delivered before carrier',     COUNT(*) FROM orders WHERE order_delivered_customer_date < order_delivered_carrier_date
UNION ALL SELECT 'estimated date before purchase', COUNT(*) FROM orders WHERE order_estimated_delivery_date < order_purchase_timestamp
UNION ALL SELECT 'review answered before created', COUNT(*) FROM order_reviews WHERE review_answer_timestamp < review_creation_date;

-- E2. Status and dates that disagree.
SELECT 'delivered status, no delivered date' AS check_name, COUNT(*) AS n
FROM orders WHERE order_status = 'delivered' AND order_delivered_customer_date IS NULL
UNION ALL
SELECT 'not delivered status, has delivered date', COUNT(*)
FROM orders WHERE order_status <> 'delivered' AND order_delivered_customer_date IS NOT NULL;

-- E3. Reviews written before the order was delivered (customers reviewing a late order).
SELECT
    COUNT(*)                                                         AS reviews_on_delivered_orders,
    SUM(r.review_creation_date < DATE(o.order_delivered_customer_date)) AS review_before_delivery,
    ROUND(AVG(CASE WHEN r.review_creation_date < DATE(o.order_delivered_customer_date)
                   THEN r.review_score END), 2)                       AS avg_score_before_delivery,
    ROUND(AVG(CASE WHEN r.review_creation_date >= DATE(o.order_delivered_customer_date)
                   THEN r.review_score END), 2)                       AS avg_score_after_delivery
FROM order_reviews r
JOIN orders o ON o.order_id = r.order_id
WHERE o.order_delivered_customer_date IS NOT NULL;


-- -------------------------------------------------------------------------------------
-- F. Suspicious values
-- -------------------------------------------------------------------------------------

-- F1. Prices, freight and delivery times: ranges and outliers.
SELECT
    MIN(price) AS min_price, MAX(price) AS max_price, ROUND(AVG(price), 2) AS avg_price,
    SUM(freight_value = 0)          AS items_free_freight,
    SUM(freight_value > price)      AS items_freight_above_price
FROM order_items;

SELECT
    MIN(DATEDIFF(order_delivered_customer_date, order_purchase_timestamp)) AS min_delivery_days,
    MAX(DATEDIFF(order_delivered_customer_date, order_purchase_timestamp)) AS max_delivery_days,
    ROUND(AVG(DATEDIFF(order_delivered_customer_date, order_purchase_timestamp)), 1) AS avg_delivery_days,
    SUM(DATEDIFF(order_delivered_customer_date, order_purchase_timestamp) > 60) AS orders_over_60_days
FROM orders
WHERE order_status = 'delivered' AND order_delivered_customer_date IS NOT NULL;

-- F2. Payments: zero values, zero instalments, unknown type.
SELECT
    SUM(payment_value = 0)             AS zero_value_payments,
    SUM(payment_installments = 0)      AS zero_installments,
    SUM(payment_type = 'not_defined')  AS type_not_defined
FROM order_payments;

-- F3. Does what the customer paid match item prices + freight? (CTEs aggregate each side
--     to one row per order first, so the join can't multiply rows.)
WITH item_totals AS (
    SELECT order_id, SUM(price + freight_value) AS items_total
    FROM order_items GROUP BY order_id
),
payment_totals AS (
    SELECT order_id, SUM(payment_value) AS paid_total
    FROM order_payments GROUP BY order_id
)
SELECT
    COUNT(*)                                              AS orders_compared,
    SUM(ABS(p.paid_total - i.items_total) <= 1)           AS match_within_1_brl,
    SUM(p.paid_total - i.items_total > 1)                 AS paid_more,
    SUM(i.items_total - p.paid_total > 1)                 AS paid_less
FROM item_totals i
JOIN payment_totals p ON p.order_id = i.order_id;

-- F4. Products with zero weight.
SELECT SUM(product_weight_g = 0) AS products_zero_weight FROM products;

-- F5. Geolocation points outside Brazil's bounding box (about lat -34..+6, lng -74..-34).
SELECT
    SUM(NOT (geolocation_lat BETWEEN -34 AND 6 AND geolocation_lng BETWEEN -74 AND -34)) AS points_outside_brazil,
    COUNT(DISTINCT CASE WHEN NOT (geolocation_lat BETWEEN -34 AND 6 AND geolocation_lng BETWEEN -74 AND -34)
                        THEN geolocation_zip_code_prefix END)                            AS zip_prefixes_affected
FROM geolocation;


-- -------------------------------------------------------------------------------------
-- G. Date coverage: the evidence for the 2017-01 to 2018-08 analysis window
-- -------------------------------------------------------------------------------------
SELECT
    DATE_FORMAT(order_purchase_timestamp, '%Y-%m') AS month,
    COUNT(*)                                       AS orders,
    SUM(order_status = 'delivered')                AS delivered,
    CASE WHEN order_purchase_timestamp >= '2017-01-01'
          AND order_purchase_timestamp <  '2018-09-01' THEN 'in window' ELSE 'excluded' END AS analysis_window
FROM orders
GROUP BY month, analysis_window
ORDER BY month;


-- -------------------------------------------------------------------------------------
-- H. Cleaned table and views (they apply the decisions in the findings below)
-- -------------------------------------------------------------------------------------

-- H1. geo_zip: one map point per zip prefix.
--     The raw table has ~53 rows per prefix and 42 points outside Brazil (F5). Drop
--     those, then average the rest. City and state come from the most common value
--     for the prefix: ROW_NUMBER() ranks each prefix's city/state pairs by frequency
--     and keeps rank 1 (a "mode" in SQL).
DROP TABLE IF EXISTS geo_zip;

CREATE TABLE geo_zip (
    zip_code_prefix  CHAR(5)     NOT NULL,
    lat              DOUBLE      NOT NULL,
    lng              DOUBLE      NOT NULL,
    city             VARCHAR(50) NOT NULL,
    state            CHAR(2)     NOT NULL,
    n_points         INT         NOT NULL,
    PRIMARY KEY (zip_code_prefix)
) ENGINE = InnoDB;

INSERT INTO geo_zip (zip_code_prefix, lat, lng, city, state, n_points)
WITH inside_brazil AS (
    SELECT *
    FROM geolocation
    WHERE geolocation_lat BETWEEN -34 AND 6
      AND geolocation_lng BETWEEN -74 AND -34
),
point_avg AS (
    SELECT geolocation_zip_code_prefix AS zip_code_prefix,
           AVG(geolocation_lat)        AS lat,
           AVG(geolocation_lng)        AS lng,
           COUNT(*)                    AS n_points
    FROM inside_brazil
    GROUP BY geolocation_zip_code_prefix
),
place_ranked AS (
    SELECT geolocation_zip_code_prefix AS zip_code_prefix,
           geolocation_city            AS city,
           geolocation_state           AS state,
           ROW_NUMBER() OVER (PARTITION BY geolocation_zip_code_prefix
                              ORDER BY COUNT(*) DESC, geolocation_city) AS rn
    FROM inside_brazil
    GROUP BY geolocation_zip_code_prefix, geolocation_city, geolocation_state
)
SELECT p.zip_code_prefix, p.lat, p.lng, r.city, r.state, p.n_points
FROM point_avg p
JOIN place_ranked r ON r.zip_code_prefix = p.zip_code_prefix AND r.rn = 1;


-- H2. v_orders_clean: delivered orders only, one row per order, with derived fields.
--     Excludes the 8 'delivered' orders without a delivered date (D1/E2).
--     Delivery time is purchase -> customer, because carrier dates are unreliable (E1).
--     Day counts compare calendar dates: the estimated date is always midnight, so
--     comparing full timestamps would call a parcel delivered at 09:00 on its due
--     day "late".
CREATE OR REPLACE VIEW v_orders_clean AS
SELECT
    o.order_id,
    o.customer_id,
    c.customer_unique_id,
    c.customer_zip_code_prefix,
    c.customer_city,
    c.customer_state,
    o.order_purchase_timestamp,
    DATE(o.order_purchase_timestamp)                                          AS purchase_date,
    CAST(DATE_FORMAT(o.order_purchase_timestamp, '%Y-%m-01') AS DATE)         AS purchase_month,
    o.order_approved_at,
    o.order_delivered_carrier_date,
    o.order_delivered_customer_date,
    o.order_estimated_delivery_date,
    DATEDIFF(o.order_delivered_customer_date, o.order_purchase_timestamp)    AS delivery_days,
    DATEDIFF(o.order_estimated_delivery_date, o.order_purchase_timestamp)    AS estimated_days,
    -- positive = late by that many days, 0 = on the due date, negative = early
    DATEDIFF(o.order_delivered_customer_date, o.order_estimated_delivery_date) AS days_late,
    DATE(o.order_delivered_customer_date) > DATE(o.order_estimated_delivery_date) AS is_late,
    o.order_purchase_timestamp >= '2017-01-01'
        AND o.order_purchase_timestamp < '2018-09-01'                         AS in_analysis_window
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.order_status = 'delivered'
  AND o.order_delivered_customer_date IS NOT NULL;


-- H3. v_reviews_latest: exactly one review per order (C2).
--     ROW_NUMBER() numbers each order's reviews from newest to oldest; keeping row 1
--     keeps the latest. review_pk breaks any remaining tie, so the result is stable.
CREATE OR REPLACE VIEW v_reviews_latest AS
WITH ranked AS (
    SELECT r.*,
           ROW_NUMBER() OVER (PARTITION BY r.order_id
                              ORDER BY r.review_creation_date DESC,
                                       r.review_answer_timestamp DESC,
                                       r.review_pk DESC) AS rn
    FROM order_reviews r
)
SELECT
    order_id,
    review_id,
    review_score,
    review_score <= 2                      AS is_bad_review,   -- 1-2 stars: the model's target
    review_comment_message IS NOT NULL     AS has_comment,
    review_comment_title,
    review_comment_message,
    review_creation_date,
    review_answer_timestamp
FROM ranked
WHERE rn = 1;


-- H4. v_products_en: products with English category names (D2, F4).
--     The 610 products with no category get 'unknown' instead of being dropped, so
--     their sales still count. A weight of 0 g is impossible, so NULLIF makes it NULL.
CREATE OR REPLACE VIEW v_products_en AS
SELECT
    p.product_id,
    COALESCE(p.product_category_name, 'unknown')            AS category_pt,
    COALESCE(t.product_category_name_english, 'unknown')    AS category,
    p.product_name_length,
    p.product_description_length,
    p.product_photos_qty,
    NULLIF(p.product_weight_g, 0)                           AS weight_g,
    p.product_length_cm,
    p.product_height_cm,
    p.product_width_cm,
    p.product_length_cm * p.product_height_cm * p.product_width_cm AS volume_cm3
FROM products p
LEFT JOIN category_translation t ON t.product_category_name = p.product_category_name;


-- =====================================================================================
-- FINDINGS (run on 2026-12-10) and what each one means for the analysis
-- =====================================================================================
-- A  All 11 tables match their CSVs (category_translation = 71 + 2 added by hand).
--
-- B1 Orders with no items: 603 of 609 'unavailable' and 164 of 625 'canceled' orders.
--    768 orders have no review (646 of them delivered); 1 delivered order has no payment.
--    -> Revenue and delivery analysis use delivered orders only (v_orders_clean).
-- B2 462 of 842 closed deals (54.9%) never made a sale: a key funnel finding.
-- B3 278 customers and 7 sellers have a zip prefix missing from geolocation
--    -> their distance is NULL in v_order_facts (0.3% of customers).
--
-- C1 99,441 customer_ids but 96,096 people: the 3,345 extra IDs are repeat orders.
--    -> Always count people with customer_unique_id.
-- C2 547 orders have more than one review; 789 review_ids cover more than one order.
--    -> v_reviews_latest keeps one review per order (the latest).
-- C3 Geolocation: 1,000,163 rows, only 720,496 distinct; about 53 points per zip prefix.
--    -> geo_zip averages them to one point per prefix.
--
-- D1 Missing timestamps mostly match the status (e.g. shipped orders have no delivery
--    date yet), so they are not errors. Exception: 8 'delivered' orders have no
--    delivered date -> excluded from delivery-time analysis.
-- D2 610 products have no category (and no name/description length or photo count)
--    -> labelled 'unknown' in v_products_en, not dropped.
-- D3 Only 41.3% of reviews have a written comment; the score is always present.
-- D4 Funnel: 60 leads with no origin -> grouped as 'unknown'. has_company and similar
--    fields are 92% empty -> not usable for analysis.
--
-- E1 No order is delivered before it was bought. But 1,359 orders were handed to the
--    carrier before payment approval, 166 before purchase, and 23 were delivered before
--    the carrier pickup: carrier dates are unreliable, so delivery time is measured
--    purchase -> delivered to customer, and carrier dates are not used on their own.
-- E2 8 'delivered' orders without a delivered date; 6 cancelled orders with one. Small,
--    excluded from delivery analysis.
-- E3 5,127 reviews were written BEFORE the order arrived. Their average score is 1.99,
--    against 4.28 after delivery: an early, strong sign that late delivery drives bad
--    reviews (question 3, tested properly in notebook 04).
--
-- F1 Prices 0.85 to 6,735 BRL (mean 120.65). Freight is higher than the item price for
--    4,124 items (cheap, heavy items). Delivery takes 0 to 210 days (mean 12.5);
--    298 orders took over 60 days: real outliers, kept but capped in charts.
-- F2 9 zero-value payments (vouchers), 2 with 0 instalments, 3 'not_defined': negligible.
-- F3 99.7% of orders: amount paid = items + freight (within 1 BRL). 232 paid more,
--    most likely instalment interest. -> Money comes from order_items, not payments:
--    revenue = item prices, with freight kept separate (see 03_analysis_views.sql).
-- F4 4 products weigh 0 g -> treated as missing weight.
-- F5 42 geolocation points (21 zip prefixes) fall outside Brazil -> dropped before
--    averaging in geo_zip.
--
-- G  Orders by month: 2016 has 329 orders over 3 months, with November 2016 missing
--    entirely; Sept-Oct 2018 have 20 orders and none delivered. 2017-01 to 2018-08 is
--    complete and covers 99.6% of orders.
--    -> Trend analysis uses 2017-01-01 to 2018-08-31.
-- =====================================================================================
