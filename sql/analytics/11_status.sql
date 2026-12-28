-- AN-T02 KPI-02: order status distribution (scope ALL).
SELECT status, COUNT(*) AS orders
FROM order_base
GROUP BY status
