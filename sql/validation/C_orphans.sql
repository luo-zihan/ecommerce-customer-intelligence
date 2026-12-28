-- C. Orphan records for seven known relationships (IQA-F02 repaired: NULL-safe).
-- Definitions (applied identically to every relation):
--   missing_fk_rows : child key IS NULL, '' or whitespace-only (TRIM over space/tab/CR/LF) -> NOT an orphan
--   orphan_rows     : child key non-missing AND no parent row with an exactly equal key
--   Parent keys that are NULL are excluded from the parent set (so NOT IN cannot collapse to NULL);
--   parent '' / whitespace keys are kept as-is (exact match only, no trimming / normalisation).
--   Duplicate parent keys cannot inflate counts (set membership, one result per child row).
-- Empty child tables yield 0 (COALESCE), not NULL.
-- NOT IN (subquery) is used so SQLite builds an ephemeral index (no index added to the raw DB).
SELECT 'orders.customer_id -> customers' AS relation,
       COUNT(*) AS child_rows,
       COALESCE(SUM(customer_id IS NULL OR TRIM(customer_id, ' ' || char(9,10,13)) = ''), 0) AS missing_fk_rows,
       COALESCE(SUM(customer_id IS NOT NULL AND TRIM(customer_id, ' ' || char(9,10,13)) <> '' AND customer_id NOT IN (SELECT customer_id FROM raw_customers WHERE customer_id IS NOT NULL)), 0) AS orphan_rows
FROM raw_orders UNION ALL
SELECT 'order_items.order_id -> orders', COUNT(*),
       COALESCE(SUM(order_id IS NULL OR TRIM(order_id, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(order_id IS NOT NULL AND TRIM(order_id, ' ' || char(9,10,13)) <> '' AND order_id NOT IN (SELECT order_id FROM raw_orders WHERE order_id IS NOT NULL)), 0)
FROM raw_order_items UNION ALL
SELECT 'order_items.product_id -> products', COUNT(*),
       COALESCE(SUM(product_id IS NULL OR TRIM(product_id, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(product_id IS NOT NULL AND TRIM(product_id, ' ' || char(9,10,13)) <> '' AND product_id NOT IN (SELECT product_id FROM raw_products WHERE product_id IS NOT NULL)), 0)
FROM raw_order_items UNION ALL
SELECT 'order_items.seller_id -> sellers', COUNT(*),
       COALESCE(SUM(seller_id IS NULL OR TRIM(seller_id, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(seller_id IS NOT NULL AND TRIM(seller_id, ' ' || char(9,10,13)) <> '' AND seller_id NOT IN (SELECT seller_id FROM raw_sellers WHERE seller_id IS NOT NULL)), 0)
FROM raw_order_items UNION ALL
SELECT 'order_payments.order_id -> orders', COUNT(*),
       COALESCE(SUM(order_id IS NULL OR TRIM(order_id, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(order_id IS NOT NULL AND TRIM(order_id, ' ' || char(9,10,13)) <> '' AND order_id NOT IN (SELECT order_id FROM raw_orders WHERE order_id IS NOT NULL)), 0)
FROM raw_order_payments UNION ALL
SELECT 'order_reviews.order_id -> orders', COUNT(*),
       COALESCE(SUM(order_id IS NULL OR TRIM(order_id, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(order_id IS NOT NULL AND TRIM(order_id, ' ' || char(9,10,13)) <> '' AND order_id NOT IN (SELECT order_id FROM raw_orders WHERE order_id IS NOT NULL)), 0)
FROM raw_order_reviews UNION ALL
SELECT 'products.product_category_name -> translation (product rows)', COUNT(*),
       COALESCE(SUM(product_category_name IS NULL OR TRIM(product_category_name, ' ' || char(9,10,13)) = ''), 0),
       COALESCE(SUM(product_category_name IS NOT NULL AND TRIM(product_category_name, ' ' || char(9,10,13)) <> '' AND product_category_name NOT IN (SELECT product_category_name FROM raw_category_translation WHERE product_category_name IS NOT NULL)), 0)
FROM raw_products UNION ALL
SELECT 'products.product_category_name -> translation (distinct categories)', COUNT(DISTINCT product_category_name),
       NULL,
       COUNT(DISTINCT CASE WHEN product_category_name IS NOT NULL AND TRIM(product_category_name, ' ' || char(9,10,13)) <> '' AND product_category_name NOT IN (SELECT product_category_name FROM raw_category_translation WHERE product_category_name IS NOT NULL) THEN product_category_name END)
FROM raw_products;
