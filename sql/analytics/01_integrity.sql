-- AN-T01 integrity: GR-02 grain and lookup-key uniqueness (GD-1217-13), money exact-capacity guard, Raw price baseline.
SELECT
  (SELECT COUNT(*) FROM raw_orders)                                              AS raw_orders_n,
  (SELECT COUNT(*) FROM order_base)                                              AS order_base_n,
  (SELECT COUNT(DISTINCT order_id) FROM order_base)                              AS order_base_distinct,
  (SELECT COUNT(*) - COUNT(DISTINCT customer_id) FROM raw_customers)             AS dup_customer_id,
  (SELECT COUNT(*) - COUNT(DISTINCT product_id) FROM raw_products)               AS dup_product_id,
  (SELECT COUNT(*) - COUNT(DISTINCT cat) FROM tr)                                AS dup_translation_key,
  -- AN1-F02: derived category keys are checked only where they are actually output (DELIVERED item_cat).
  -- A collision = one output key fed by more than one source category (missing category counts as its own source),
  -- or the reserved '(uncategorized)' key produced by a non-missing source category.
  -- Raw lookup-key uniqueness (GR-02) stays checked above on the full tables.
  (SELECT COUNT(*) FROM (SELECT cat_key FROM item_cat GROUP BY cat_key
                         HAVING COUNT(DISTINCT src_cat) + MAX(src_cat IS NULL) > 1
                             OR (cat_key = '(uncategorized)' AND COUNT(src_cat) > 0)))  AS category_key_collision,
  -- DA-P01-AN-P0-SPEC-ADD-01: traceable conflict evidence = each colliding output key with its source categories
  -- (aggregate category labels only; NULL = missing source category). '[]' when there is no collision.
  (SELECT json_group_array(json_array(cat_key, src_cat)) FROM (
     SELECT DISTINCT cat_key, src_cat FROM item_cat
     WHERE cat_key IN (SELECT cat_key FROM item_cat GROUP BY cat_key
                       HAVING COUNT(DISTINCT src_cat) + MAX(src_cat IS NULL) > 1
                           OR (cat_key = '(uncategorized)' AND COUNT(src_cat) > 0))))  AS category_key_collision_detail,
  (SELECT COUNT(*) FROM raw_order_items)                                         AS raw_items_n,
  (SELECT COALESCE(SUM(n_items), 0) FROM order_base)                             AS order_base_items_n,
  (SELECT COALESCE(SUM(price_cents), 0) FROM ic)                                 AS all_status_price_cents,
  (SELECT COUNT(*) FROM ic WHERE price_ok = 0)                                   AS all_status_price_invalid,
  (SELECT COALESCE(SUM(overlong), 0) FROM ic)
    + (SELECT COALESCE(SUM(pay_overlong), 0) FROM pay_o)                         AS money_overlong,
  -- WP07-R03: per-path counts of format-valid values beyond int64 cents (traceable stop reason, no row data)
  (SELECT COALESCE(SUM(price_overlong), 0) FROM ic)                              AS money_overlong_price,
  (SELECT COALESCE(SUM(freight_overlong), 0) FROM ic)                            AS money_overlong_freight,
  (SELECT COALESCE(SUM(pay_overlong), 0) FROM pv)                                AS money_overlong_payment
