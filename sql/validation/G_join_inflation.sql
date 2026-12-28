-- G. JOIN inflation: per-order cardinalities aggregated first (never joining detail rows then summing)
WITH i AS (SELECT order_id, COUNT(*) AS ni FROM raw_order_items GROUP BY order_id),
     p AS (SELECT order_id, COUNT(*) AS np FROM raw_order_payments GROUP BY order_id),
     r AS (SELECT order_id, COUNT(*) AS nr FROM raw_order_reviews GROUP BY order_id),
     common AS (SELECT i.order_id, ni, np, nr FROM i JOIN p USING (order_id) JOIN r USING (order_id))
SELECT
  COUNT(*) AS common_orders,
  SUM(ni) AS common_item_rows,
  SUM(ni * np * nr) AS theoretical_direct_join_rows,
  SUM(ni * np * nr > ni) AS inflated_orders,
  SUM(np > 1) AS orders_multi_payment,
  SUM(nr > 1) AS orders_multi_review
FROM common;
