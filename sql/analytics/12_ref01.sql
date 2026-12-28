-- AN-T02 REF-01 (reference reconciliation, not a KPI): DELIVERED price, freight and Raw payment records.
SELECT
  COUNT(*)                          AS orders,
  SUM(gmv_cents)                    AS price_cents,
  SUM(freight_cents)                AS freight_cents,
  SUM(pay_cents)                    AS pay_cents,
  SUM(n_items - n_price_ok)         AS bad_price_items,
  SUM(n_items - n_freight_ok)       AS bad_freight_items,
  SUM(n_pay - n_pay_ok)             AS bad_pay_rows,
  SUM(n_items)                      AS items,
  SUM(n_pay)                        AS pay_rows
FROM order_base
WHERE status = 'delivered'
