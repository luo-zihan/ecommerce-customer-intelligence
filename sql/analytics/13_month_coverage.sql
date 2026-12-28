-- AN-T02 GR-07: purchase-day coverage per month (scope ALL, valid purchase dates only).
SELECT substr(p_ts, 1, 7) AS month, COUNT(DISTINCT substr(p_ts, 1, 10)) AS days_with_orders
FROM order_base
WHERE p_ok = 1
GROUP BY substr(p_ts, 1, 7)
