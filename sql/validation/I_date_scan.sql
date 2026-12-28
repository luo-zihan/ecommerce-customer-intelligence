-- I. Date/time column scan incl. order_approved_at (previously missed): empty, malformed, min/max
-- Valid raw format: 'YYYY-MM-DD HH:MM:SS' and round-trips through SQLite datetime().
WITH cols(tbl, col, v) AS (
  SELECT 'raw_orders','order_purchase_timestamp', order_purchase_timestamp FROM raw_orders UNION ALL
  SELECT 'raw_orders','order_approved_at', order_approved_at FROM raw_orders UNION ALL
  SELECT 'raw_orders','order_delivered_carrier_date', order_delivered_carrier_date FROM raw_orders UNION ALL
  SELECT 'raw_orders','order_delivered_customer_date', order_delivered_customer_date FROM raw_orders UNION ALL
  SELECT 'raw_orders','order_estimated_delivery_date', order_estimated_delivery_date FROM raw_orders UNION ALL
  SELECT 'raw_order_items','shipping_limit_date', shipping_limit_date FROM raw_order_items UNION ALL
  SELECT 'raw_order_reviews','review_creation_date', review_creation_date FROM raw_order_reviews UNION ALL
  SELECT 'raw_order_reviews','review_answer_timestamp', review_answer_timestamp FROM raw_order_reviews)
SELECT tbl, col, COUNT(*) AS n, SUM(v = '') AS empty_vals,
       SUM(v <> '' AND (datetime(v) IS NULL OR datetime(v) <> v)) AS malformed,
       MIN(CASE WHEN v <> '' THEN v END) AS min_v, MAX(CASE WHEN v <> '' THEN v END) AS max_v
FROM cols GROUP BY tbl, col ORDER BY tbl, col;
