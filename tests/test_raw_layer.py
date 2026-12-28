"""B02-04-04 unittest suite for the raw SQLite layer.

Run:  python -m unittest discover -s tests -v
Tests needing the database are skipped (not passed) when it is absent.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from common import (EXPECTED_TOTAL_COLUMNS, EXPECTED_TOTAL_ROWS, RAW_DB_PATH,  # noqa: E402
                    RAW_TABLES, hash_sources, resolve_data_dir)
import validate_raw as v  # noqa: E402

BASE = json.loads((ROOT / "tests" / "baselines.json").read_text(encoding="utf-8"))
HAS_DB = RAW_DB_PATH.exists()


CORE_RELATIONS = (
    "orders.customer_id -> customers", "order_items.order_id -> orders",
    "order_items.product_id -> products", "order_items.seller_id -> sellers",
    "order_payments.order_id -> orders", "order_reviews.order_id -> orders")
CATEGORY_ROWS = "products.product_category_name -> translation (product rows)"
CATEGORY_DISTINCT = "products.product_category_name -> translation (distinct categories)"


def assert_orphans_match_baseline(tc, rows):
    """Shared assertion for C_orphans (also reused by F02-T07). Looks up relations by name."""
    r = {x["relation"]: x for x in rows}
    tc.assertEqual(len(r), 8)
    for k in CORE_RELATIONS:
        tc.assertEqual(r[k]["orphan_rows"], 0, k)
    tc.assertEqual(sum(r[k]["orphan_rows"] for k in CORE_RELATIONS), BASE["core_fk_orphans_total"])
    tc.assertEqual(r[CATEGORY_ROWS]["orphan_rows"], BASE["category_translation_orphan_product_rows"])
    tc.assertEqual(r[CATEGORY_ROWS]["missing_fk_rows"], BASE["product_category_missing"])
    tc.assertEqual(r[CATEGORY_DISTINCT]["orphan_rows"], BASE["category_translation_orphan_distinct"])


def rows_by(rows, key, val):
    return {r[key]: r[val] for r in rows}


class TestSourceIntegrity(unittest.TestCase):
    def test_zip_and_csv_hashes_match_baseline(self):
        try:
            data_dir = resolve_data_dir()
        except SystemExit as e:
            self.skipTest(str(e))
        if not data_dir.exists():
            self.skipTest(f"data dir not found: {data_dir}")
        h = hash_sources(data_dir)
        self.assertTrue(h["zip"]["match"], h["zip"])
        for f, r in h["csv"].items():
            self.assertTrue(r["match"], f)


@unittest.skipUnless(HAS_DB, "raw database not built; run src/import_raw.py")
class TestRawLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = v.connect_ro()

    @classmethod
    def tearDownClass(cls):
        cls.con.close()

    def q(self, name):
        return v.run_sql_file(self.con, name)

    # DEV-03/04/05
    def test_A_tables_rows_columns(self):
        names = {r[0] for r in self.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(names, set(RAW_TABLES))
        counts = rows_by(self.q("A_row_counts.sql"), "table_name", "n")
        total_cols = 0
        for t, (_, cols, expected) in RAW_TABLES.items():
            self.assertEqual(counts[t], expected, t)
            info = self.con.execute(f'PRAGMA table_info("{t}")').fetchall()
            self.assertEqual([c[1] for c in info], cols, t)
            self.assertTrue(all(c[2] == "TEXT" and c[5] == 0 for c in info), f"{t}: TEXT, no PK")
            total_cols += len(info)
        self.assertEqual(sum(counts.values()), EXPECTED_TOTAL_ROWS)
        self.assertEqual(total_cols, EXPECTED_TOTAL_COLUMNS)

    # DEV-06
    def test_integrity_check(self):
        self.assertEqual(self.con.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def test_raw_text_preserved(self):
        # leading zeros in zip prefixes must survive (no numeric affinity)
        n = self.con.execute("SELECT COUNT(*) FROM raw_customers WHERE customer_zip_code_prefix GLOB '0*'").fetchone()[0]
        self.assertGreater(n, 0)
        n = self.con.execute("SELECT COUNT(*) FROM raw_customers WHERE length(customer_zip_code_prefix) <> 5").fetchone()[0]
        self.assertEqual(n, 0)

    def test_B_candidate_keys(self):
        r = {x["key_name"]: x for x in self.q("B_candidate_keys.sql")}
        self.assertEqual(r["raw_order_reviews.review_id"]["excess_dup"], BASE["review_id_excess_dup_rows"])
        self.assertEqual(r["raw_products.product_category_name (missing category)"]["missing"],
                         BASE["product_category_missing"])
        for k in ("raw_customers.customer_id", "raw_orders.order_id",
                  "raw_order_items.(order_id,order_item_id)",
                  "raw_order_payments.(order_id,payment_sequential)",
                  "raw_products.product_id", "raw_sellers.seller_id",
                  "raw_category_translation.product_category_name"):
            self.assertEqual(r[k]["excess_dup"], 0, k)
            self.assertEqual(r[k]["missing"], 0, k)

    def test_C_orphans(self):
        assert_orphans_match_baseline(self, self.q("C_orphans.sql"))

    def test_D_geolocation_full_duplicates(self):
        r = self.q("D_geolocation_duplicates.sql")[0]
        self.assertEqual(r["excess_full_dup_rows"], BASE["geolocation_excess_full_dup_rows"])
        self.assertLess(r["distinct_zip_prefixes"], r["total_rows"])  # prefix is not unique

    def test_E_review_id_duplicates(self):
        r = self.q("E_review_id_duplicates.sql")[0]
        self.assertEqual(r["excess_dup_rows"], BASE["review_id_excess_dup_rows"])
        self.assertEqual(r["total_rows"], BASE["reviews_total"])  # duplicates retained

    def test_F_review_coverage(self):
        r = self.q("F_review_coverage.sql")[0]
        self.assertEqual(r["total_reviews"], BASE["reviews_total"])
        for s, n in BASE["score_counts"].items():
            self.assertEqual(r[f"score_{s}"], n, s)
        self.assertEqual(r["score_other"], 0)
        self.assertEqual(r["message_present_nonblank"], BASE["message_present_nonblank"])
        self.assertEqual(r["title_or_message_present_nonblank"], BASE["title_or_message_present_nonblank"])

    def test_G_join_inflation(self):
        r = self.q("G_join_inflation.sql")[0]
        for k in ("common_orders", "common_item_rows", "theoretical_direct_join_rows", "inflated_orders"):
            self.assertEqual(r[k], BASE[k], k)
        # cross-check by a real direct join count (row count only, no amount summing)
        direct = self.con.execute("""
            SELECT COUNT(*) FROM raw_order_items i
            JOIN raw_order_payments p ON p.order_id = i.order_id
            JOIN raw_order_reviews r ON r.order_id = i.order_id""").fetchone()[0]
        self.assertEqual(direct, BASE["theoretical_direct_join_rows"])

    def test_H_money_exact(self):
        fmt = self.q("H_amount_format.sql")
        self.assertTrue(all(x["bad_format"] == 0 and x["empty_vals"] == 0 for x in fmt), fmt)
        m = v.money_totals(self.con)
        for k in ("items_price_total", "items_freight_total", "payments_total", "payments_minus_items"):
            self.assertEqual(Decimal(m[k]), Decimal(BASE[k]), k)

    def test_I_date_scan_includes_order_approved_at(self):
        r = {(x["tbl"], x["col"]): x for x in self.q("I_date_scan.sql")}
        self.assertIn(("raw_orders", "order_approved_at"), r)
        self.assertEqual(len(r), 8)
        for k, x in r.items():
            self.assertEqual(x["malformed"], 0, k)
        self.assertEqual(r[("raw_orders", "order_approved_at")]["empty_vals"],
                         self.q("I2_order_event_sequence.sql")[0]["approved_missing"])


class TestGitHygiene(unittest.TestCase):
    def test_no_restricted_files_tracked(self):
        try:
            out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError) as e:
            self.skipTest(f"git unavailable: {e}")
        bad_ext = (".csv", ".zip", ".sqlite3", ".sqlite", ".db", ".parquet", ".xlsx")
        for f in out.splitlines():
            self.assertFalse(f.lower().endswith(bad_ext), f)
            self.assertFalse(f.startswith("evidence/") and not f.endswith(".gitkeep"), f)
            self.assertNotIn("data_sources.local", f)


if __name__ == "__main__":
    unittest.main()
