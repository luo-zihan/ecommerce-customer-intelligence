-- AN-T02 P-12 exclusion ledger inputs (total level). Individual reason counts may overlap;
-- distinct exclusions are derived as population - eligible, never by adding reason counts.
SELECT
  (SELECT COUNT(*) FROM order_base WHERE p_ok = 0)                                              AS all_ex_purchase_date,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered')                                  AS dl_n,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND p_ok = 0)                     AS dl_ex_purchase_date,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND d_ok = 0)                     AS dl_ex_deliv_date,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND e_ok = 0)                     AS dl_ex_est_date,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND deliv_days < 0)               AS dl_ex_neg_days,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND n_price_ok = 0)               AS dl_ex_no_valid_price,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND p_ok = 0 AND n_price_ok > 0)  AS dl_ex_purchase_date_with_price,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND n_rev_ok = 0)                 AS dl_ex_no_review,
  (SELECT COALESCE(SUM(n_rev_rows - n_rev_ok), 0) FROM order_base WHERE status = 'delivered')   AS dl_ex_review_score_rows,
  (SELECT COALESCE(SUM(fl_deliv_before_carrier), 0) FROM order_base WHERE status = 'delivered') AS dl_fl_deliv_before_carrier,
  (SELECT COUNT(*) FROM rv JOIN ov ON ov.order_id = rv.order_id
     WHERE ov.status = 'delivered' AND rv.score IS NOT NULL AND rv.rc_ok = 1 AND ov.p_ok = 1
       AND substr(rv.rc_ts, 1, 10) < substr(ov.p_ts, 1, 10))                                    AS dl_fl_review_before_purchase,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered'
     AND deliv_days IS NOT NULL AND deliv_days >= 0)                                            AS dl_k10_n,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered'
     AND deliv_days IS NOT NULL AND deliv_days >= 0 AND on_time IS NOT NULL)                    AS dl_k11_n,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered'
     AND deliv_days IS NOT NULL AND deliv_days >= 0 AND on_time IS NOT NULL AND n_rev_ok > 0)   AS dl_k14_n,
  (SELECT COUNT(*) FROM order_base WHERE status = 'delivered' AND n_items > 0)                  AS dl_orders_with_items,
  (SELECT COUNT(*) FROM item_cat WHERE uncategorized = 1)                                       AS dl_fl_uncategorized,
  (SELECT COUNT(*) FROM item_cat WHERE tr_missing = 1)                                          AS dl_fl_translation_missing
