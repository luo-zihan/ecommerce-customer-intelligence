-- I2/DQ-005. Fulfilment event ordering anomalies (only rows where both timestamps present)
SELECT
  SUM(order_approved_at <> '' AND order_approved_at < order_purchase_timestamp) AS approved_before_purchase,
  SUM(order_approved_at <> '' AND order_delivered_carrier_date <> '' AND order_delivered_carrier_date < order_approved_at) AS carrier_before_approved,
  SUM(order_delivered_carrier_date <> '' AND order_delivered_customer_date <> '' AND order_delivered_customer_date < order_delivered_carrier_date) AS customer_before_carrier,
  SUM(order_approved_at = '') AS approved_missing,
  SUM(order_approved_at = '' AND order_status IN ('delivered','shipped','invoiced')) AS approved_missing_but_progressed,
  SUM(order_status = 'delivered' AND order_delivered_customer_date = '') AS delivered_without_customer_date
FROM raw_orders;
