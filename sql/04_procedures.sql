-- =====================================================================================
-- 04_procedures.sql: stored procedures
--
-- Safe to re-run: DROP PROCEDURE IF EXISTS, then CREATE.
-- DELIMITER changes the statement terminator to // while the procedure is defined, so
-- the semicolons inside its body don't end the CREATE statement early. (DELIMITER is a
-- command of the mysql client and Workbench, not of SQL itself.)
-- =====================================================================================

USE olist;

DROP PROCEDURE IF EXISTS sp_kpis_between;

DELIMITER //

-- sp_kpis_between: headline KPIs for any date range, next to the previous period of the
-- same length, e.g. CALL sp_kpis_between('2017-11-01', '2017-11-30') compares November
-- 2017 with the 30 days before it. Both dates are inclusive (purchase date).
-- Returns 2 rows: 'current' and 'previous'.
CREATE PROCEDURE sp_kpis_between(IN p_start DATE, IN p_end DATE)
BEGIN
    DECLARE v_days       INT;
    DECLARE v_prev_start DATE;
    DECLARE v_prev_end   DATE;

    -- Reject bad input with a clear error instead of silently returning nothing.
    -- SQLSTATE '45000' is the standard code for a user-defined error.
    IF p_start IS NULL OR p_end IS NULL OR p_start > p_end THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'sp_kpis_between: p_start and p_end are required, and p_start must be on or before p_end';
    END IF;

    SET v_days       = DATEDIFF(p_end, p_start) + 1;
    SET v_prev_end   = DATE_SUB(p_start, INTERVAL 1 DAY);
    SET v_prev_start = DATE_SUB(p_start, INTERVAL v_days DAY);

    WITH first_purchase AS (
        -- First delivered order of each person, over all time, to tell new customers apart.
        SELECT customer_unique_id, MIN(purchase_date) AS first_date
        FROM v_orders_clean
        GROUP BY customer_unique_id
    ),
    in_range AS (
        SELECT f.*,
               fp.first_date,
               CASE WHEN f.purchase_date >= p_start THEN 'current'  ELSE 'previous'   END AS period,
               CASE WHEN f.purchase_date >= p_start THEN p_start    ELSE v_prev_start END AS period_start,
               CASE WHEN f.purchase_date >= p_start THEN p_end      ELSE v_prev_end   END AS period_end
        FROM v_order_facts f
        JOIN first_purchase fp ON fp.customer_unique_id = f.customer_unique_id
        WHERE f.purchase_date BETWEEN v_prev_start AND p_end
    )
    SELECT
        period,
        period_start,
        period_end,
        COUNT(*)                                                           AS orders,
        SUM(revenue)                                                       AS revenue,
        ROUND(SUM(revenue) / COUNT(*), 2)                                  AS aov,
        COUNT(DISTINCT customer_unique_id)                                 AS customers,
        -- a person is "new" in the period if their first ever order falls inside it
        COUNT(DISTINCT CASE WHEN first_date >= period_start THEN customer_unique_id END) AS new_customers,
        ROUND(AVG(review_score), 2)                                        AS avg_review,
        ROUND(100 * AVG(is_bad_review), 1)                                 AS pct_bad_review,
        ROUND(100 * AVG(NOT is_late), 1)                                   AS pct_on_time,
        ROUND(AVG(delivery_days), 1)                                       AS avg_delivery_days
    FROM in_range
    GROUP BY period, period_start, period_end
    ORDER BY period_start DESC;
END //

DELIMITER ;
