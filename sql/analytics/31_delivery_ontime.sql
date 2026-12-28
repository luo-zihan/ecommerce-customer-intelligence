-- AN-T02 KPI-10 / KPI-11 populations per dimension (DELIVERED).
-- k10 = valid purchase + valid delivered + days >= 0; k11 = k10 + valid estimated date (P-06).
, dl AS (
  SELECT
    month, state,
    CASE WHEN deliv_days IS NOT NULL AND deliv_days >= 0 THEN 1 ELSE 0 END                     AS k10,
    CASE WHEN deliv_days IS NOT NULL AND deliv_days >= 0 AND on_time IS NOT NULL THEN 1 ELSE 0 END AS k11,
    CASE WHEN deliv_days IS NOT NULL AND deliv_days >= 0 AND on_time = 1 THEN 1 ELSE 0 END     AS on_time_ok,
    CASE WHEN deliv_days IS NOT NULL AND deliv_days >= 0 THEN deliv_days ELSE 0 END            AS days_k10
  FROM order_base
  WHERE status = 'delivered'
),
dimmed AS (
  SELECT 'total' AS dim_name, 'ALL' AS dim_key, k10, k11, on_time_ok, days_k10 FROM dl
  UNION ALL SELECT 'month', month, k10, k11, on_time_ok, days_k10 FROM dl
  UNION ALL SELECT 'state', state, k10, k11, on_time_ok, days_k10 FROM dl
)
SELECT
  dim_name, dim_key,
  COUNT(*)         AS population,
  SUM(k10)         AS k10_n,
  SUM(days_k10)    AS k10_days_sum,
  SUM(k11)         AS k11_n,
  SUM(on_time_ok)  AS on_time_n
FROM dimmed
GROUP BY dim_name, dim_key
