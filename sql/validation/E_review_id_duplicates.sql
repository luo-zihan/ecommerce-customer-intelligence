-- E. review_id excess duplicate rows and their shape
SELECT
  COUNT(*) AS total_rows,
  COUNT(DISTINCT review_id) AS distinct_review_id,
  COUNT(*) - COUNT(DISTINCT review_id) AS excess_dup_rows,
  (SELECT COUNT(*) FROM (SELECT review_id FROM raw_order_reviews GROUP BY review_id HAVING COUNT(*) > 1)) AS review_ids_repeated,
  (SELECT COUNT(*) FROM (SELECT review_id FROM raw_order_reviews GROUP BY review_id HAVING COUNT(DISTINCT order_id) > 1)) AS review_ids_spanning_orders,
  (SELECT COUNT(*) FROM (SELECT order_id FROM raw_order_reviews GROUP BY order_id HAVING COUNT(*) > 1)) AS orders_with_multiple_reviews
FROM raw_order_reviews;
