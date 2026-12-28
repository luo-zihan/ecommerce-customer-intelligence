-- B. Candidate key duplicates (excess rows = total - distinct key) and missing ('' ) keys
SELECT 'raw_customers.customer_id' AS key_name, COUNT(*) - COUNT(DISTINCT customer_id) AS excess_dup, SUM(customer_id = '') AS missing FROM raw_customers UNION ALL
SELECT 'raw_orders.order_id', COUNT(*) - COUNT(DISTINCT order_id), SUM(order_id = '') FROM raw_orders UNION ALL
SELECT 'raw_order_items.(order_id,order_item_id)', COUNT(*) - (SELECT COUNT(*) FROM (SELECT 1 FROM raw_order_items GROUP BY order_id, order_item_id)), SUM(order_id = '' OR order_item_id = '') FROM raw_order_items UNION ALL
SELECT 'raw_order_payments.(order_id,payment_sequential)', COUNT(*) - (SELECT COUNT(*) FROM (SELECT 1 FROM raw_order_payments GROUP BY order_id, payment_sequential)), SUM(order_id = '' OR payment_sequential = '') FROM raw_order_payments UNION ALL
SELECT 'raw_order_reviews.review_id', COUNT(*) - COUNT(DISTINCT review_id), SUM(review_id = '') FROM raw_order_reviews UNION ALL
SELECT 'raw_order_reviews.(review_id,order_id)', COUNT(*) - (SELECT COUNT(*) FROM (SELECT 1 FROM raw_order_reviews GROUP BY review_id, order_id)), SUM(review_id = '' OR order_id = '') FROM raw_order_reviews UNION ALL
SELECT 'raw_products.product_id', COUNT(*) - COUNT(DISTINCT product_id), SUM(product_id = '') FROM raw_products UNION ALL
SELECT 'raw_sellers.seller_id', COUNT(*) - COUNT(DISTINCT seller_id), SUM(seller_id = '') FROM raw_sellers UNION ALL
SELECT 'raw_category_translation.product_category_name', COUNT(*) - COUNT(DISTINCT product_category_name), SUM(product_category_name = '') FROM raw_category_translation UNION ALL
SELECT 'raw_products.product_category_name (missing category)', NULL, SUM(product_category_name = '') FROM raw_products;
