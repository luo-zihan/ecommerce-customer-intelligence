"""DEV-R03 regression tests (DAY01-WP07-R02) for IQA-AN1-R01 findings.

* AN1-F03: GR-05 money parsing with no digit limit. Oracle is independent of the implementation formula:
  GR-05 regex (re.fullmatch, ASCII digits) + Decimal cents, and the documented SQLite INTEGER range
  (signed 64-bit, max 9223372036854775807). Approved technical limit (user decision, WP07-R02): a value or a
  SUM whose exact cents do not fit that range stops the run explicitly (fail-closed), never REAL / truncation.
* AN1-F02: DA-P01-AN-P0-SPEC-ADD-01 V1.0 (many-to-one category key in DELIVERED scope = stop, with traceable
  conflict evidence; out-of-scope categories never block).

Synthetic Raw-shaped SQLite in temporary directories only. Developer self-test, not independent QA.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.analytics import run
from tests.test_analytics_p0 import ITEMS, PRODUCTS, TRANSLATION, build_db

INT64_MAX = 2**63 - 1  # SQLite INTEGER: signed 64-bit (sqlite.org/datatype3.html)
KPI_FILES = ("kpi_overall.csv", "kpi_monthly.csv", "kpi_category.csv", "kpi_state.csv", "kpi_delivery_review.csv")
R02_29 = ["0", "0.0", "0.00", "0.01", "0.10", "1", "1.2", "1.23", "0000000000000.01", "00000000000000000000001.50",
          "999999999999999.99", "123456789012345", "", None, "1.", ".5", "1.234", "-1.00", "-0.01", "abc", "1e3",
          " 1", "1 ", "1,00", "+1", "1.2.3", "１", "1.00\n", "1000000000000000"]
BOUNDARY = [
    "999999999999999", "999999999999999.99",            # 15 significant integer digits
    "1000000000000000", "9999999999999999.99",          # 16 (Codex AN1-F03 counter-example first)
    "10000000000000000", "99999999999999999.99",        # 17: .99 > int64 after *100 -> beyond capacity
    "92233720368547758", "92233720368547758.07",        # int64 max cents exactly at .07
    "000000000000000000000092233720368547758.07",       # leading zeros do not count
    "92233720368547758.08", "92233720368547758.1", "92233720368547759",  # first values beyond int64
    "9223372036854775807", "99999999999999999999",      # CAST clamp territory
    "0000", "00.00", "0.1", "007",
]
CASES = R02_29 + BOUNDARY
BIG = "999999999999999.99"   # 99999999999999999 cents; 92 rows fit int64, 93 rows do not


def gr05(s):
    """Independent oracle: (format_ok, exact cents or None, fits SQLite INTEGER)."""
    if s is None or not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", s, flags=re.ASCII):
        return False, None, False
    cents = int(Decimal(s) * 100)
    return True, cents, cents <= INT64_MAX


def rows(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def ref01(files: dict) -> dict:
    return {r["measure"]: r for r in rows(files["kpi_overall.csv"]) if r["kpi_id"] == "REF-01"}


def make_db(t: str, path: str, value: str, n: int = 1, name: str = "raw.sqlite3") -> Path:
    """Replace order o8's money on one path with n rows of `value` (o8 is DELIVERED)."""
    items = [tuple(x) for x in ITEMS if not (x[0] == "o8" and x[1] == "1")]
    if path in ("price", "freight"):
        for k in range(n):
            items.append(("o8", str(k + 1), "p1", value if path == "price" else "1.00",
                          value if path == "freight" else "0.5"))
    else:
        items.append(("o8", "1", "p1", "1.00", "0.5"))
    db = build_db(Path(t) / name, items=items)
    if path == "payment":
        con = sqlite3.connect(db)
        con.execute("DELETE FROM raw_order_payments WHERE order_id = 'o8'")
        con.executemany("INSERT INTO raw_order_payments (order_id, payment_sequential, payment_type, "
                        "payment_installments, payment_value) VALUES ('o8', ?, 'x', '1', ?)",
                        [(str(k + 1), value) for k in range(n)])
        con.commit()
        con.close()
    return db


OLD = {"price": Decimal("1.00"), "freight": Decimal("0.5"), "payment": Decimal("1.50")}  # o8 in the base fixture


class R03Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="an_r03_base_") as t:
            cls.base = run.compute(build_db(Path(t) / "raw.sqlite3"))
        cls.base_ref = {k: Decimal(v["value"]) for k, v in ref01(cls.base["files"]).items()}


class TestAN1F03Parsing(unittest.TestCase):
    """Row level, all three paths: format verdict, exact INTEGER cents, capacity flag."""

    def test_row_level_exact_cents_price_freight_payment(self):
        with tempfile.TemporaryDirectory(prefix="an_r03_parse_") as t:
            items = [(f"m{i}", "1", "p1", s, s) for i, s in enumerate(CASES)]
            db = build_db(Path(t) / "m.sqlite3", items=items)
            con = sqlite3.connect(db)
            con.execute("DELETE FROM raw_order_payments")
            con.executemany("INSERT INTO raw_order_payments (order_id, payment_sequential, payment_type, "
                            "payment_installments, payment_value) VALUES (?, '1', 'x', '1', ?)",
                            [(f"m{i}", s) for i, s in enumerate(CASES)])
            con.commit()
            con.close()
            base = (run.ANALYTICS_SQL_DIR / "00_base.sql").read_text(encoding="utf-8")
            con = run.connect_ro(db)
            ic = {r[0]: r[1:] for r in con.execute(
                base + "\nSELECT order_id, price_ok, price_cents, typeof(price_cents), freight_ok, freight_cents, "
                       "typeof(freight_cents), overlong FROM ic")}
            pay = {r[0]: r[1:] for r in con.execute(
                base + "\nSELECT order_id, n_pay_ok, pay_cents, typeof(pay_cents), pay_overlong FROM pay_o")}
            con.close()
        for i, s in enumerate(CASES):
            ok, cents, fits = gr05(s)
            with self.subTest(value=s):
                p_ok, p_c, p_t, f_ok, f_c, f_t, over = ic[f"m{i}"]
                n_ok, pay_c, pay_t, pay_over = pay[f"m{i}"]
                self.assertEqual((bool(p_ok), bool(f_ok), bool(n_ok)), (ok, ok, ok))
                self.assertEqual((bool(over), bool(pay_over)), (ok and not fits, ok and not fits))
                if ok and fits:  # exact, still INTEGER, no REAL / truncation, in every path
                    self.assertEqual((p_t, f_t, pay_t), ("integer", "integer", "integer"))
                    self.assertEqual((p_c, f_c, pay_c), (cents, cents, cents))
                    self.assertTrue(all(type(v) is int for v in (p_c, f_c, pay_c)))

    def test_oracle_anchors(self):
        self.assertEqual(gr05("1000000000000000"), (True, 100000000000000000, True))
        self.assertEqual(gr05("0000000000000.01"), (True, 1, True))
        self.assertEqual(gr05("92233720368547758.07"), (True, INT64_MAX, True))
        self.assertEqual(gr05("92233720368547758.08"), (True, INT64_MAX + 1, False))
        self.assertEqual(gr05("-0.01")[0], False)


class TestAN1F03EndToEnd(R03Base):
    """Real run.compute on synthetic Raw: large legal amounts flow exactly into REF-01 / KPI-04."""

    def expect(self, path, value, n=1):
        return self.base_ref[path] - OLD[path] + Decimal(value) * n

    def test_large_legal_amounts_exact_end_to_end(self):
        for value in ("1000000000000000", "9999999999999999.99", "0000000000000.01", "123456789012345.67"):
            for path in ("price", "freight", "payment"):
                with self.subTest(path=path, value=value), tempfile.TemporaryDirectory(prefix="an_r03_e2e_") as t:
                    res = run.compute(make_db(t, path, value))
                    ref = ref01(res["files"])
                    self.assertEqual(Decimal(ref[path]["value"]), self.expect(path, value))
                    self.assertEqual(ref[path]["value"], f"{self.expect(path, value):.2f}")
                    if path == "price":
                        o = {(r["kpi_id"], r["measure"]): r["value"] for r in rows(res["files"]["kpi_overall.csv"])}
                        self.assertEqual(o[("KPI-04", "gmv")], ref["price"]["value"])
                        base_o = {(r["kpi_id"], r["measure"]): r["value"]
                                  for r in rows(self.base["files"]["kpi_overall.csv"])}
                        self.assertEqual(o[("KPI-06", "items")], base_o[("KPI-06", "items")])
                    for f in KPI_FILES:  # no float / exponent text anywhere
                        self.assertNotRegex(res["files"][f].decode("utf-8"), r"\d[eE][+-]?\d")

    def test_sum_within_int64_exact_92_rows(self):
        for path in ("price", "freight", "payment"):
            with self.subTest(path=path), tempfile.TemporaryDirectory(prefix="an_r03_s92_") as t:
                res = run.compute(make_db(t, path, BIG, n=92))
                self.assertEqual(Decimal(ref01(res["files"])[path]["value"]), self.expect(path, BIG, 92))

    def test_sum_beyond_int64_stops_explicitly(self):
        cases = [(BIG, 93), ("92233720368547758.07", 1)]  # row exact; order/overall SUM exceeds int64
        for value, n in cases:
            for path in ("price", "freight", "payment"):
                ok, cents, fits = gr05(value)
                self.assertTrue(ok and fits)
                with self.subTest(path=path, value=value, rows=n), \
                        tempfile.TemporaryDirectory(prefix="an_r03_s93_") as t:
                    with self.assertRaisesRegex(run.AnalyticsError, "aggregate beyond exact integer-cent capacity"):
                        run.compute(make_db(t, path, value, n=n))

    def test_single_value_beyond_int64_stops_explicitly(self):
        for value in ("92233720368547758.08", "99999999999999999999"):
            for path in ("price", "freight", "payment"):
                with self.subTest(path=path, value=value), tempfile.TemporaryDirectory(prefix="an_r03_cap_") as t:
                    with self.assertRaisesRegex(run.AnalyticsError, "beyond exact integer-cent capacity"):
                        run.compute(make_db(t, path, value))

    def test_capacity_stop_publishes_nothing(self):
        for path, value, n in (("price", "92233720368547758.08", 1), ("payment", BIG, 93)):
            with self.subTest(path=path, value=value), tempfile.TemporaryDirectory(prefix="an_r03_main_") as t:
                db = make_db(t, path, value, n=n)
                out, ev = Path(t) / "out", Path(t) / "ev"
                rc = run.main(["--db", str(db), "--out-root", str(out), "--evidence-dir", str(ev)])
                self.assertEqual(rc, 1)
                self.assertFalse(out.exists() and any(out.iterdir()))
                (evf,) = list(ev.rglob("*.json"))
                payload = json.loads(evf.read_text(encoding="utf-8"))
                self.assertEqual(payload["status"], "FAIL")
                self.assertIn("integer-cent capacity", payload["error"])
                self.assertNotIn("output_dir", payload)


class TestSpecAdd01(R03Base):
    """DA-P01-AN-P0-SPEC-ADD-01 V1.0 acceptance points ADD-01-A..D (developer self-test)."""

    def test_add01_a_b_many_to_one_in_delivered_stops_with_traceable_evidence(self):
        with tempfile.TemporaryDirectory(prefix="an_r03_add01_") as t:
            db = build_db(Path(t) / "raw.sqlite3", translation=[("cat_a", "Cat A"), ("cat_b", "Cat A")])
            out, ev = Path(t) / "out", Path(t) / "ev"
            rc = run.main(["--db", str(db), "--out-root", str(out), "--evidence-dir", str(ev)])
            self.assertEqual(rc, 1)
            self.assertFalse(out.exists() and any(out.iterdir()))
            (evf,) = list(ev.rglob("*.json"))
            err = json.loads(evf.read_text(encoding="utf-8"))["error"]
        self.assertIn("category dim_key collision: 1", err)
        self.assertIn("DA-P01-AN-P0-SPEC-ADD-01", err)
        self.assertIn('["Cat A", "cat_a"]', err)
        self.assertIn('["Cat A", "cat_b"]', err)
        self.assertNotRegex(err, r"\b[ocupr]\d+[a-z]?\b|rshared")  # aggregate labels only, no fixture identifiers

    def test_add01_c_out_of_scope_sources_do_not_block(self):
        cases = {
            "second source only on a non-delivered order": dict(
                products=PRODUCTS + [("p9", "cat_c")], translation=TRANSLATION + [("cat_c", "Cat A")],
                items=ITEMS + [("o5", "2", "p9", "1.00", "0.10")]),
            "second source never used by any item": dict(translation=TRANSLATION + [("cat_q", "Cat A")]),
        }
        for name, kw in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory(prefix="an_r03_add01c_") as t:
                res = run.compute(build_db(Path(t) / "raw.sqlite3", **kw))
                self.assertEqual(res["integrity"]["category_key_collision"], 0)
                self.assertEqual(json.loads(res["integrity"]["category_key_collision_detail"]), [])
                for f in KPI_FILES:
                    self.assertEqual(res["files"][f], self.base["files"][f])

    def test_add01_d_raw_lookup_uniqueness_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="an_r03_add01d_") as t:
            with self.assertRaisesRegex(run.AnalyticsError, "lookup key duplicate: dup_translation_key"):
                run.compute(build_db(Path(t) / "raw.sqlite3", translation=TRANSLATION + [("cat_z", "Cat Z2")]))


if __name__ == "__main__":
    unittest.main()
