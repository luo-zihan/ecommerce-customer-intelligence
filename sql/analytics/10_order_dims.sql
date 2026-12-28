-- AN-T02 KPI-01, 03, 04, 05, 06, 07, 09: order-grain aggregates by scope x dimension.
-- month = NULL marks orders with an invalid purchase date (EX-PURCHASE-DATE); they belong to no month row.
, sc AS (
  SELECT 'ALL' AS scope, ob.* FROM order_base ob
  UNION ALL
  SELECT 'DELIVERED' AS scope, ob.* FROM order_base ob WHERE ob.status = 'delivered'
),
dimmed AS (
  SELECT scope, 'total' AS dim_name, 'ALL' AS dim_key, cu_id, n_items, n_price_ok, gmv_cents FROM sc
  UNION ALL
  SELECT scope, 'month', month, cu_id, n_items, n_price_ok, gmv_cents FROM sc
  UNION ALL
  SELECT scope, 'state', state, cu_id, n_items, n_price_ok, gmv_cents FROM sc
)
SELECT
  scope,
  dim_name,
  dim_key,
  COUNT(*)                                          AS orders,
  SUM(CASE WHEN n_price_ok > 0 THEN 1 ELSE 0 END)   AS orders_valid_price,
  SUM(gmv_cents)                                    AS gmv_cents,
  SUM(n_items)                                      AS items,
  SUM(n_items - n_price_ok)                         AS bad_price_items,
  COUNT(DISTINCT cu_id)                             AS customers
FROM dimmed
GROUP BY scope, dim_name, dim_key
