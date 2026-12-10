-- =====================================================================================
-- 01_schema.sql: tables for the Olist e-commerce + marketing funnel data
--
-- Safe to re-run: drops every table (children before parents, so foreign keys never
-- block a drop) and creates them again. Data is loaded by src/load_to_mysql.py.
--
-- Type choices, backed by profiling the raw CSVs:
--   * IDs are 32-character hex strings          -> CHAR(32)
--   * Zip prefixes have leading zeros ('01003') -> CHAR(5), never INT
--   * Money                                      -> DECIMAL(10,2): exact, unlike FLOAT
--   * Timestamps                                 -> DATETIME (TIMESTAMP would shift by time zone)
--   * Lat/lng are used in trig (haversine)       -> DOUBLE
-- =====================================================================================

USE olist;

DROP TABLE IF EXISTS mkt_closed_deals;
DROP TABLE IF EXISTS mkt_leads;
DROP TABLE IF EXISTS order_reviews;
DROP TABLE IF EXISTS order_payments;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS category_translation;
DROP TABLE IF EXISTS sellers;
DROP TABLE IF EXISTS geolocation;


-- -------------------------------------------------------------------------------------
-- Lookup and master tables
-- -------------------------------------------------------------------------------------

CREATE TABLE category_translation (
    product_category_name          VARCHAR(60) NOT NULL,
    product_category_name_english  VARCHAR(60) NOT NULL,
    PRIMARY KEY (product_category_name)
) ENGINE = InnoDB;

-- customer_id is created fresh for every order (one per order).
-- customer_unique_id is the real person: always count people with it.
CREATE TABLE customers (
    customer_id               CHAR(32)    NOT NULL,
    customer_unique_id        CHAR(32)    NOT NULL,
    customer_zip_code_prefix  CHAR(5)     NOT NULL,
    customer_city             VARCHAR(50) NOT NULL,
    customer_state            CHAR(2)     NOT NULL,
    PRIMARY KEY (customer_id),
    INDEX idx_customers_unique_id (customer_unique_id),
    INDEX idx_customers_zip (customer_zip_code_prefix)
) ENGINE = InnoDB;

CREATE TABLE sellers (
    seller_id               CHAR(32)    NOT NULL,
    seller_zip_code_prefix  CHAR(5)     NOT NULL,
    seller_city             VARCHAR(50) NOT NULL,
    seller_state            CHAR(2)     NOT NULL,
    PRIMARY KEY (seller_id),
    INDEX idx_sellers_zip (seller_zip_code_prefix)
) ENGINE = InnoDB;

-- Source columns are misspelled ("..._lenght"); renamed to "..._length" here.
-- 610 products have no category, so the category columns are nullable.
CREATE TABLE products (
    product_id                  CHAR(32)     NOT NULL,
    product_category_name       VARCHAR(60)  NULL,
    product_name_length         SMALLINT     NULL,
    product_description_length  SMALLINT     NULL,
    product_photos_qty          TINYINT      NULL,
    product_weight_g            INT          NULL,
    product_length_cm           SMALLINT     NULL,
    product_height_cm           SMALLINT     NULL,
    product_width_cm            SMALLINT     NULL,
    PRIMARY KEY (product_id),
    CONSTRAINT fk_products_category
        FOREIGN KEY (product_category_name) REFERENCES category_translation (product_category_name)
) ENGINE = InnoDB;

-- Raw geolocation: many rows per zip prefix (and 261k exact duplicates), so no primary key.
-- The geo_zip table (one averaged point per zip prefix) is built from it later.
CREATE TABLE geolocation (
    geolocation_zip_code_prefix  CHAR(5)     NOT NULL,
    geolocation_lat              DOUBLE      NOT NULL,
    geolocation_lng              DOUBLE      NOT NULL,
    geolocation_city             VARCHAR(50) NOT NULL,
    geolocation_state            CHAR(2)     NOT NULL,
    INDEX idx_geolocation_zip (geolocation_zip_code_prefix)
) ENGINE = InnoDB;


-- -------------------------------------------------------------------------------------
-- Order tables
-- -------------------------------------------------------------------------------------

CREATE TABLE orders (
    order_id                       CHAR(32)    NOT NULL,
    customer_id                    CHAR(32)    NOT NULL,
    order_status                   VARCHAR(20) NOT NULL,
    order_purchase_timestamp       DATETIME    NOT NULL,
    order_approved_at              DATETIME    NULL,
    order_delivered_carrier_date   DATETIME    NULL,
    order_delivered_customer_date  DATETIME    NULL,
    order_estimated_delivery_date  DATETIME    NOT NULL,
    PRIMARY KEY (order_id),
    UNIQUE KEY uq_orders_customer (customer_id),   -- one customer_id per order
    INDEX idx_orders_purchase_ts (order_purchase_timestamp),
    INDEX idx_orders_status (order_status),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id),
    CONSTRAINT chk_orders_status CHECK (order_status IN
        ('created', 'approved', 'invoiced', 'processing', 'shipped', 'delivered', 'canceled', 'unavailable'))
) ENGINE = InnoDB;

-- One row per item; price and freight_value are per item, so order revenue = SUM over items.
CREATE TABLE order_items (
    order_id             CHAR(32)      NOT NULL,
    order_item_id        TINYINT       NOT NULL,
    product_id           CHAR(32)      NOT NULL,
    seller_id            CHAR(32)      NOT NULL,
    shipping_limit_date  DATETIME      NOT NULL,
    price                DECIMAL(10,2) NOT NULL,
    freight_value        DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id),
    CONSTRAINT fk_items_order   FOREIGN KEY (order_id)   REFERENCES orders (order_id),
    CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES products (product_id),
    CONSTRAINT fk_items_seller  FOREIGN KEY (seller_id)  REFERENCES sellers (seller_id),
    CONSTRAINT chk_items_amounts CHECK (price >= 0 AND freight_value >= 0)
) ENGINE = InnoDB;

-- An order can be paid in several parts (e.g. vouchers + card), one row per part.
CREATE TABLE order_payments (
    order_id              CHAR(32)      NOT NULL,
    payment_sequential    TINYINT       NOT NULL,
    payment_type          VARCHAR(20)   NOT NULL,
    payment_installments  TINYINT       NOT NULL,
    payment_value         DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, payment_sequential),
    CONSTRAINT fk_payments_order FOREIGN KEY (order_id) REFERENCES orders (order_id),
    CONSTRAINT chk_payments_type CHECK (payment_type IN
        ('credit_card', 'boleto', 'voucher', 'debit_card', 'not_defined'))
) ENGINE = InnoDB;

-- review_id is NOT unique (one review can cover several orders) and an order can have
-- several reviews, but the (review_id, order_id) pair is unique. A surrogate key gives
-- each row a simple identity; the UNIQUE constraint still enforces the real rule.
-- v_reviews_latest (02_data_quality.sql) keeps the latest review per order.
CREATE TABLE order_reviews (
    review_pk                INT UNSIGNED NOT NULL AUTO_INCREMENT,
    review_id                CHAR(32)     NOT NULL,
    order_id                 CHAR(32)     NOT NULL,
    review_score             TINYINT      NOT NULL,
    review_comment_title     VARCHAR(100) NULL,
    review_comment_message   TEXT         NULL,
    review_creation_date     DATETIME     NOT NULL,
    review_answer_timestamp  DATETIME     NOT NULL,
    PRIMARY KEY (review_pk),
    UNIQUE KEY uq_reviews_review_order (review_id, order_id),
    INDEX idx_reviews_order (order_id),
    CONSTRAINT fk_reviews_order FOREIGN KEY (order_id) REFERENCES orders (order_id),
    CONSTRAINT chk_reviews_score CHECK (review_score BETWEEN 1 AND 5)
) ENGINE = InnoDB;


-- -------------------------------------------------------------------------------------
-- Marketing funnel tables
-- -------------------------------------------------------------------------------------

-- Marketing-qualified leads: sellers who showed interest via a landing page.
CREATE TABLE mkt_leads (
    mql_id              CHAR(32)    NOT NULL,
    first_contact_date  DATE        NOT NULL,
    landing_page_id     CHAR(32)    NOT NULL,
    origin              VARCHAR(30) NULL,
    PRIMARY KEY (mql_id),
    INDEX idx_leads_origin (origin)
) ENGINE = InnoDB;

-- Leads that signed up as sellers. No foreign key from seller_id to sellers: 462 of the
-- 842 signed sellers never made a sale, so they are not in the sellers table. That gap
-- is a finding for the funnel analysis, not a data error.
CREATE TABLE mkt_closed_deals (
    mql_id                         CHAR(32)      NOT NULL,
    seller_id                      CHAR(32)      NOT NULL,
    sdr_id                         CHAR(32)      NOT NULL,
    sr_id                          CHAR(32)      NOT NULL,
    won_date                       DATETIME      NOT NULL,
    business_segment               VARCHAR(50)   NULL,
    lead_type                      VARCHAR(30)   NULL,
    lead_behaviour_profile         VARCHAR(30)   NULL,
    has_company                    BOOLEAN       NULL,
    has_gtin                       BOOLEAN       NULL,
    average_stock                  VARCHAR(20)   NULL,
    business_type                  VARCHAR(30)   NULL,
    declared_product_catalog_size  INT           NULL,
    declared_monthly_revenue       DECIMAL(14,2) NULL,
    PRIMARY KEY (mql_id),
    UNIQUE KEY uq_deals_seller (seller_id),
    CONSTRAINT fk_deals_lead FOREIGN KEY (mql_id) REFERENCES mkt_leads (mql_id)
) ENGINE = InnoDB;
