-- H. Amount text format guard: values must be plain non-negative decimals with <= 2 fraction digits
-- (exact totals are computed in Python with decimal.Decimal, never via SQLite REAL)
SELECT 'raw_order_items.price' AS col, COUNT(*) AS n, SUM(price = '') AS empty_vals,
       SUM(price <> '' AND NOT (price GLOB '[0-9]*' AND price NOT GLOB '*[^0-9.]*' AND price NOT GLOB '*.*.*' AND (instr(price,'.') = 0 OR length(price) - instr(price,'.') BETWEEN 1 AND 2))) AS bad_format FROM raw_order_items UNION ALL
SELECT 'raw_order_items.freight_value', COUNT(*), SUM(freight_value = ''),
       SUM(freight_value <> '' AND NOT (freight_value GLOB '[0-9]*' AND freight_value NOT GLOB '*[^0-9.]*' AND freight_value NOT GLOB '*.*.*' AND (instr(freight_value,'.') = 0 OR length(freight_value) - instr(freight_value,'.') BETWEEN 1 AND 2))) FROM raw_order_items UNION ALL
SELECT 'raw_order_payments.payment_value', COUNT(*), SUM(payment_value = ''),
       SUM(payment_value <> '' AND NOT (payment_value GLOB '[0-9]*' AND payment_value NOT GLOB '*[^0-9.]*' AND payment_value NOT GLOB '*.*.*' AND (instr(payment_value,'.') = 0 OR length(payment_value) - instr(payment_value,'.') BETWEEN 1 AND 2))) FROM raw_order_payments;
