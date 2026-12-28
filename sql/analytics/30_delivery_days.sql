-- AN-T02 KPI-10 (FR-03): delivery-day histogram of eligible DELIVERED orders
-- (valid purchase + valid delivered date + days >= 0; the estimated date is NOT required).
, el AS (
  SELECT * FROM order_base
  WHERE status = 'delivered' AND deliv_days IS NOT NULL AND deliv_days >= 0
)
SELECT 'total' AS dim_name, 'ALL' AS dim_key, deliv_days, COUNT(*) AS orders FROM el GROUP BY deliv_days
UNION ALL
SELECT 'month', month, deliv_days, COUNT(*) FROM el GROUP BY month, deliv_days
UNION ALL
SELECT 'state', state, deliv_days, COUNT(*) FROM el GROUP BY state, deliv_days
