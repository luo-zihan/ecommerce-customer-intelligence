-- AN-T02 KPI-12 / KPI-13 / KPI-14 (DELIVERED). Grouped by the order's valid-review count (n_rev_ok)
-- so that the exact mean of per-order means can be rebuilt with Fraction (P-08). n_rev_ok = 0 rows = EX-NO-REVIEW.
-- low_orders: exact order mean <= 2  <=>  rev_sum <= 2 * n_rev_ok (integer test, no rounding).
, dl AS (
  SELECT month, state, n_rev_ok, rev_sum,
         CASE WHEN deliv_days IS NOT NULL AND deliv_days >= 0 AND on_time IS NOT NULL
              THEN CASE WHEN on_time = 1 THEN 'ON_TIME' ELSE 'LATE' END END AS ontime_group
  FROM order_base
  WHERE status = 'delivered'
),
dimmed AS (
  SELECT 'total' AS dim_name, 'ALL' AS dim_key, n_rev_ok, rev_sum FROM dl
  UNION ALL SELECT 'month', month, n_rev_ok, rev_sum FROM dl
  UNION ALL SELECT 'state', state, n_rev_ok, rev_sum FROM dl
  UNION ALL SELECT 'ontime_group', ontime_group, n_rev_ok, rev_sum FROM dl WHERE ontime_group IS NOT NULL
)
SELECT
  dim_name, dim_key, n_rev_ok,
  COUNT(*)                                                                    AS orders,
  SUM(rev_sum)                                                                AS rev_sum,
  SUM(CASE WHEN n_rev_ok > 0 AND rev_sum <= 2 * n_rev_ok THEN 1 ELSE 0 END)   AS low_orders
FROM dimmed
GROUP BY dim_name, dim_key, n_rev_ok
