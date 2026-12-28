-- DA-P01-SPEC-ANALYTICS-001 V1.0 | AN-T01 shared CTEs (prepended to every sql/analytics query).
-- Read-only over Raw. No TEMP objects, no indexes, no writes.
-- GR-02: every detail table is aggregated to order_id BEFORE it is joined to the order grain.
-- GR-03: missing = NULL or TRIM(x) = ''.
-- GR-04: a timestamp is valid only if (1) GLOB shape, (2) strftime round-trip, (3) hour <= 23, (4) year >= 0001.
-- GR-05: money must fully match ^[0-9]+(\.[0-9]{1,2})?$ (whole string, ASCII) and becomes exact integer cents
--        in Python (run.parse_money); SQL only SUMs integers. Cents beyond SQLite INTEGER (int64) stop the run
--        (GD-1217-23); a SUM overflow raises and stops the run. No REAL anywhere in money.
WITH
ov AS (
  SELECT
    order_id,
    customer_id,
    CASE WHEN order_status IS NULL OR TRIM(order_status) = '' THEN '(unknown)' ELSE order_status END AS status,  -- GR-06: exact value
    order_purchase_timestamp       AS p_ts,
    order_delivered_customer_date  AS d_ts,
    order_estimated_delivery_date  AS e_ts,
    order_delivered_carrier_date   AS c_ts,
    CASE WHEN order_purchase_timestamp GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
          AND strftime('%Y-%m-%d %H:%M:%S', order_purchase_timestamp) = order_purchase_timestamp
          AND substr(order_purchase_timestamp, 12, 2) <= '23'
          AND substr(order_purchase_timestamp, 1, 4) >= '0001'
         THEN 1 ELSE 0 END AS p_ok,
    CASE WHEN order_delivered_customer_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
          AND strftime('%Y-%m-%d %H:%M:%S', order_delivered_customer_date) = order_delivered_customer_date
          AND substr(order_delivered_customer_date, 12, 2) <= '23'
          AND substr(order_delivered_customer_date, 1, 4) >= '0001'
         THEN 1 ELSE 0 END AS d_ok,
    CASE WHEN order_estimated_delivery_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
          AND strftime('%Y-%m-%d %H:%M:%S', order_estimated_delivery_date) = order_estimated_delivery_date
          AND substr(order_estimated_delivery_date, 12, 2) <= '23'
          AND substr(order_estimated_delivery_date, 1, 4) >= '0001'
         THEN 1 ELSE 0 END AS e_ok,
    CASE WHEN order_delivered_carrier_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
          AND strftime('%Y-%m-%d %H:%M:%S', order_delivered_carrier_date) = order_delivered_carrier_date
          AND substr(order_delivered_carrier_date, 12, 2) <= '23'
          AND substr(order_delivered_carrier_date, 1, 4) >= '0001'
         THEN 1 ELSE 0 END AS c_ok
  FROM raw_orders
),
iv AS (  -- item grain (one row per raw_order_items row)
  -- GR-05 (WP07-R03): format and exact cents come from the single Python parser registered by run.connect_ro
  -- (an_money_ok / an_money_cents): whole-string ASCII fullmatch, integer-only conversion, no SQL CAST arithmetic.
  SELECT
    order_id,
    product_id,
    an_money_ok(price)            AS price_ok,
    an_money_ok(freight_value)    AS freight_ok,
    an_money_cents(price)         AS price_cents,     -- NULL: invalid format, or valid but beyond int64
    an_money_cents(freight_value) AS freight_cents
  FROM raw_order_items
),
ic AS (  -- item grain with integer cents (NULL when the value is not valid or not representable)
  SELECT
    order_id,
    product_id,
    price_ok,
    freight_ok,
    price_cents,
    freight_cents,
    -- AN1-F03: format-valid value whose exact cents exceed SQLite INTEGER (int64). Never converted to a number,
    -- so it cannot enter any SUM; run.py stops right after 01_integrity (GD-1217-23).
    CASE WHEN price_ok = 1 AND price_cents IS NULL THEN 1 ELSE 0 END       AS price_overlong,
    CASE WHEN freight_ok = 1 AND freight_cents IS NULL THEN 1 ELSE 0 END   AS freight_overlong,
    CASE WHEN (price_ok = 1 AND price_cents IS NULL) OR (freight_ok = 1 AND freight_cents IS NULL)
         THEN 1 ELSE 0 END                                                  AS overlong
  FROM iv
),
item_o AS (  -- GR-02: items aggregated to order grain
  SELECT
    order_id,
    COUNT(*)                                                   AS n_items,
    SUM(price_ok)                                              AS n_price_ok,
    SUM(CASE WHEN price_ok = 1 THEN price_cents ELSE 0 END)    AS gmv_cents,
    SUM(freight_ok)                                            AS n_freight_ok,
    SUM(CASE WHEN freight_ok = 1 THEN freight_cents ELSE 0 END) AS freight_cents
  FROM ic
  GROUP BY order_id
),
pv AS (  -- payment-row grain with integer cents per row (same parser as iv)
  SELECT
    order_id,
    pay_ok,
    pay_row_cents,
    CASE WHEN pay_ok = 1 AND pay_row_cents IS NULL THEN 1 ELSE 0 END AS pay_overlong  -- AN1-F03, see ic
  FROM (
    SELECT
      order_id,
      an_money_ok(payment_value)    AS pay_ok,
      an_money_cents(payment_value) AS pay_row_cents
    FROM raw_order_payments
  )
),
pay_o AS (  -- GR-02: payments aggregated to order grain
  SELECT
    order_id,
    COUNT(*)     AS n_pay,
    SUM(pay_ok)  AS n_pay_ok,
    SUM(CASE WHEN pay_ok = 1 THEN pay_row_cents ELSE 0 END) AS pay_cents,
    SUM(pay_overlong) AS pay_overlong
  FROM pv
  GROUP BY order_id
),
rv AS (  -- review-row grain; valid score = exactly one of '1'..'5'
  SELECT
    order_id,
    review_creation_date AS rc_ts,
    CASE WHEN review_score IN ('1', '2', '3', '4', '5') THEN CAST(review_score AS INTEGER) END AS score,
    CASE WHEN review_creation_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9] [0-9][0-9]:[0-9][0-9]:[0-9][0-9]'
          AND strftime('%Y-%m-%d %H:%M:%S', review_creation_date) = review_creation_date
          AND substr(review_creation_date, 12, 2) <= '23'
          AND substr(review_creation_date, 1, 4) >= '0001'
         THEN 1 ELSE 0 END AS rc_ok
  FROM raw_order_reviews
),
rev_o AS (  -- GR-02 / P-08: reviews aggregated to order grain (no global review_id de-duplication)
  SELECT
    order_id,
    COUNT(*)              AS n_rev_rows,
    COUNT(score)          AS n_rev_ok,
    COALESCE(SUM(score), 0) AS rev_sum
  FROM rv
  GROUP BY order_id
),
cust AS (
  SELECT customer_id, customer_unique_id, customer_state FROM raw_customers
),
order_base AS (  -- GR-02: exactly one row per raw_orders row
  SELECT
    ov.order_id,
    ov.status,
    ov.p_ok, ov.d_ok, ov.e_ok, ov.c_ok,
    ov.p_ts,
    CASE WHEN ov.p_ok = 1 THEN substr(ov.p_ts, 1, 7) END                 AS month,
    COALESCE(NULLIF(TRIM(cust.customer_state), ''), '(unknown)')         AS state,
    NULLIF(TRIM(cust.customer_unique_id), '')                            AS cu_id,
    COALESCE(item_o.n_items, 0)        AS n_items,
    COALESCE(item_o.n_price_ok, 0)     AS n_price_ok,
    COALESCE(item_o.gmv_cents, 0)      AS gmv_cents,
    COALESCE(item_o.n_freight_ok, 0)   AS n_freight_ok,
    COALESCE(item_o.freight_cents, 0)  AS freight_cents,
    COALESCE(pay_o.n_pay, 0)           AS n_pay,
    COALESCE(pay_o.n_pay_ok, 0)        AS n_pay_ok,
    COALESCE(pay_o.pay_cents, 0)       AS pay_cents,
    CASE WHEN ov.p_ok = 1 AND ov.d_ok = 1
         THEN CAST(julianday(substr(ov.d_ts, 1, 10)) - julianday(substr(ov.p_ts, 1, 10)) AS INTEGER) END AS deliv_days,
    CASE WHEN ov.d_ok = 1 AND ov.e_ok = 1
         THEN CASE WHEN substr(ov.d_ts, 1, 10) <= substr(ov.e_ts, 1, 10) THEN 1 ELSE 0 END END AS on_time,
    CASE WHEN ov.d_ok = 1 AND ov.c_ok = 1 AND ov.d_ts < ov.c_ts THEN 1 ELSE 0 END AS fl_deliv_before_carrier,
    COALESCE(rev_o.n_rev_rows, 0)      AS n_rev_rows,
    COALESCE(rev_o.n_rev_ok, 0)        AS n_rev_ok,
    COALESCE(rev_o.rev_sum, 0)         AS rev_sum
  FROM ov
  LEFT JOIN cust   ON cust.customer_id = ov.customer_id
  LEFT JOIN item_o ON item_o.order_id = ov.order_id
  LEFT JOIN pay_o  ON pay_o.order_id = ov.order_id
  LEFT JOIN rev_o  ON rev_o.order_id = ov.order_id
),
prod AS (
  SELECT product_id, NULLIF(TRIM(product_category_name), '') AS cat FROM raw_products
),
tr AS (
  SELECT NULLIF(TRIM(product_category_name), '') AS cat,
         NULLIF(TRIM(product_category_name_english), '') AS en
  FROM raw_category_translation
),
item_cat AS (  -- item grain, DELIVERED orders only (KPI-08, KPI-12 category)
  SELECT
    ic.order_id,
    ic.price_ok,
    ic.price_cents,
    CASE WHEN prod.cat IS NULL THEN '(uncategorized)'
         WHEN tr.en IS NOT NULL THEN tr.en
         ELSE prod.cat END                                           AS cat_key,
    prod.cat                                                           AS src_cat,  -- AN1-F02: source category of the output key
    CASE WHEN prod.cat IS NOT NULL AND tr.en IS NULL THEN 1 ELSE 0 END AS tr_missing,
    CASE WHEN prod.cat IS NULL THEN 1 ELSE 0 END                       AS uncategorized
  FROM ic
  LEFT JOIN prod ON prod.product_id = ic.product_id
  LEFT JOIN tr   ON tr.cat = prod.cat
  WHERE ic.order_id IN (SELECT order_id FROM ov WHERE status = 'delivered')
)
