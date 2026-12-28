-- AN-T02 KPI-12 by category (FR-04): each order has weight 1 inside every category it contains.
-- Grouped by the order's valid-review count so the exact per-order mean can be rebuilt with Fraction.
, oc AS (
  SELECT DISTINCT order_id, cat_key FROM item_cat
)
SELECT
  oc.cat_key,
  ob.n_rev_ok,
  COUNT(*)                                                                  AS orders,
  SUM(ob.rev_sum)                                                           AS rev_sum,
  SUM(CASE WHEN ob.n_rev_ok > 0 AND ob.rev_sum <= 2 * ob.n_rev_ok THEN 1 ELSE 0 END) AS low_orders
FROM oc
JOIN order_base ob ON ob.order_id = oc.order_id
GROUP BY oc.cat_key, ob.n_rev_ok
