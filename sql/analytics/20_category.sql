-- AN-T02 KPI-08: category performance (item grain, DELIVERED). orders_containing is non-additive (P-13).
SELECT
  cat_key,
  MAX(tr_missing)                                           AS tr_missing,
  MAX(uncategorized)                                        AS uncategorized,
  COUNT(*)                                                  AS items,
  SUM(CASE WHEN price_ok = 1 THEN price_cents ELSE 0 END)   AS gmv_cents,
  SUM(1 - price_ok)                                         AS bad_price_items,
  COUNT(DISTINCT order_id)                                  AS orders_containing
FROM item_cat
GROUP BY cat_key
