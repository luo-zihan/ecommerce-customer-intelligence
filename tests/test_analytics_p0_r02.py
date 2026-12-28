"""DEV-R02 regression tests for IQA-AN1 defects AN1-F01, AN1-F02, AN1-F03
(DA-P01-SPEC-ANALYTICS-001 V1.0, P-10 / §8.3, GR-02 + GD-1217-18, GR-05).

Synthetic Raw-shaped SQLite in temporary directories only. Developer self-test, not independent QA.
"""
from __future__ import annotations

import csv
import io
import re
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.analytics import run
from tests.test_analytics_p0 import ITEMS, PRODUCTS, TRANSLATION, build_db

KPI_FILES = ("kpi_overall.csv", "kpi_monthly.csv", "kpi_category.csv", "kpi_state.csv", "kpi_delivery_review.csv")


def rows(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def compute(tmp: str, **kw) -> dict:
    return run.compute(build_db(Path(tmp) / "raw.sqlite3", **kw))


class R02Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="an_r02_base_") as t:
            cls.base = compute(t)


class TestAN1F01NumRounded(R02Base):
    def test_every_score_mean_numerator_flagged(self):
        seen_dims, n = set(), 0
        for f in ("kpi_category.csv", "kpi_state.csv", "kpi_delivery_review.csv"):
            for r in rows(self.base["files"][f]):
                if r["measure"] != "score_mean":
                    continue
                n += 1
                seen_dims.add((r["kpi_id"], r["dim_name"]))
                with self.subTest(file=f, kpi=r["kpi_id"], dim=r["dim_key"]):
                    self.assertIn("NUM_ROUNDED", r["flags"].split("|"))
                    self.assertRegex(r["numerator"], r"^[0-9]+\.[0-9]{6}$")
        self.assertEqual(n, 28)
        self.assertEqual(seen_dims, {("KPI-12", "category"), ("KPI-12", "state"), ("KPI-12", "total"),
                                     ("KPI-12", "month"), ("KPI-14", "ontime_group")})

    def test_exact_and_zero_denominator_numerators_flagged(self):
        d = {(r["kpi_id"], r["dim_name"], r["dim_key"], r["measure"]): r
             for f in ("kpi_state.csv", "kpi_delivery_review.csv") for r in rows(self.base["files"][f])}
        on = d[("KPI-14", "ontime_group", "ON_TIME", "score_mean")]       # exact numerator 8.5
        self.assertEqual((on["value"], on["numerator"], on["denominator"]), ("4.2500", "8.500000", "2"))
        self.assertIn("NUM_ROUNDED", on["flags"].split("|"))
        z = d[("KPI-12", "month", "2017-06", "score_mean")]              # zero denominator
        self.assertEqual((z["value"], z["numerator"], z["denominator"]), ("", "0.000000", "0"))
        self.assertEqual(set(z["flags"].split("|")) >= {"NUM_ROUNDED", "ZERO_DEN"}, True)

    def test_flag_not_applied_to_other_measures(self):
        for f in KPI_FILES:
            for r in rows(self.base["files"][f]):
                if r["measure"] != "score_mean":
                    with self.subTest(file=f, key=(r["kpi_id"], r["dim_key"], r["measure"])):
                        self.assertNotIn("NUM_ROUNDED", r["flags"].split("|"))


class TestAN1F02CategoryKeyScope(R02Base):
    def assert_same_outputs(self, res):
        for f in run.OUTPUT_FILES:
            with self.subTest(file=f):
                self.assertEqual(res["files"][f], self.base["files"][f])

    def test_same_name_key_only_on_non_delivered_order_passes(self):
        with tempfile.TemporaryDirectory(prefix="an_r02_f02a_") as t:
            res = compute(t, products=PRODUCTS + [("p9", "Cat A")], items=ITEMS + [("o5", "2", "p9", "1.00", "0.10")])
        self.assertEqual(res["integrity"]["category_key_collision"], 0)
        self.assertEqual(res["integrity"]["all_status_price_cents"], 14068 + 100)
        self.assert_same_outputs(res)  # DELIVERED outputs, uncategorized and TRANSLATION_MISSING rows unchanged

    def test_unused_reserved_translation_passes(self):
        with tempfile.TemporaryDirectory(prefix="an_r02_f02b_") as t:
            res = compute(t, translation=TRANSLATION + [("cat_unused", "(uncategorized)")])
        self.assert_same_outputs(res)

    def test_output_collisions_still_stop(self):
        cases = {
            "untranslated name equals English key": dict(products=PRODUCTS + [("p9", "Cat A")],
                                                         items=ITEMS + [("o8", "2", "p9", "1.00", "0.10")]),
            "two sources translate to one key": dict(translation=[("cat_a", "Cat A"), ("cat_b", "Cat A")]),
            "translated to reserved key": dict(translation=TRANSLATION + [("cat_b", "(uncategorized)")]),
            "raw name equals reserved key": dict(products=PRODUCTS + [("p9", "(uncategorized)")],
                                                 items=ITEMS + [("o8", "2", "p9", "1.00", "0.10")]),
        }
        for name, kw in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory(prefix="an_r02_f02c_") as t:
                with self.assertRaisesRegex(run.AnalyticsError, "category dim_key collision"):
                    compute(t, **kw)

    def test_raw_lookup_key_uniqueness_still_checked_on_full_tables(self):
        # GR-02: duplicates stop the run even when the duplicated key is never used by any item.
        for name, kw in {"product": dict(products=PRODUCTS + [("p_unused", "x"), ("p_unused", "y")]),
                         "translation": dict(translation=TRANSLATION + [("cat_z", "Cat Z2")]),
                         }.items():
            with self.subTest(key=name), tempfile.TemporaryDirectory(prefix="an_r02_gr02_") as t:
                with self.assertRaisesRegex(run.AnalyticsError, "lookup key duplicate"):
                    compute(t, **kw)


MONEY_CASES = ["0", "0.0", "0.00", "0.01", "0.10", "1", "1.2", "1.23", "0000000000000.01", "00000000000000000000001.50",
               "999999999999999.99", "123456789012345", "", None, "1.", ".5", "1.234", "-1.00", "-0.01", "abc", "1e3",
               " 1", "1 ", "1,00", "+1", "1.2.3", "１", "1.00\n", "1000000000000000"]


def py_money(s):
    """GR-05 authority: full match of ^[0-9]+(\\.[0-9]{1,2})?$ (ASCII digits), exact cents via Decimal."""
    if s is None or not re.fullmatch(r"[0-9]+(\.[0-9]{1,2})?", s, flags=re.ASCII):
        return False, None
    return True, int(Decimal(s) * 100)


class TestAN1F03Money(unittest.TestCase):
    def test_sql_money_parsing_matches_gr05_for_price_freight_payment(self):
        items = [(f"m{i}", "1", "p1", s, s) for i, s in enumerate(MONEY_CASES)]
        with tempfile.TemporaryDirectory(prefix="an_r02_money_") as t:
            db = build_db(Path(t) / "m.sqlite3", items=items)
            con = run.connect_ro(db)
            base = (run.ANALYTICS_SQL_DIR / "00_base.sql").read_text(encoding="utf-8")
            ic = {r[0]: r[1:] for r in con.execute(
                base + "\nSELECT order_id, price_ok, price_cents, freight_ok, freight_cents, overlong FROM ic")}
            con.close()
            # payment path: one payment row per order, read through pay_o
            con2 = run.connect_ro(self._payments_db(Path(t)))
            pay = {r[0]: r[1:] for r in con2.execute(
                base + "\nSELECT order_id, n_pay_ok, pay_cents, pay_overlong FROM pay_o")}
            con2.close()
        for i, s in enumerate(MONEY_CASES):
            ok, cents = py_money(s)
            big = ok and cents > 2**63 - 1  # WP07-R02: exact SQLite INTEGER (int64) capacity, no digit limit
            with self.subTest(value=s):
                p_ok, p_c, f_ok, f_c, over = ic[f"m{i}"]
                self.assertEqual((bool(p_ok), bool(f_ok)), (ok, ok))
                self.assertEqual(bool(over), big)
                n_ok, pay_c, pay_over = pay[f"m{i}"]
                self.assertEqual(bool(n_ok), ok)
                self.assertEqual(bool(pay_over), big)
                if ok and not big:
                    self.assertEqual((p_c, f_c, pay_c), (cents, cents, cents))
        self.assertEqual(py_money("0.01"), (True, 1))
        self.assertEqual(ic[f"m{MONEY_CASES.index('0000000000000.01')}"][1], 1)

    def _payments_db(self, t: Path) -> Path:
        import sqlite3
        db = build_db(t / "p.sqlite3")
        con = sqlite3.connect(db)
        con.execute("DELETE FROM raw_order_payments")
        for i, s in enumerate(MONEY_CASES):
            con.execute("INSERT INTO raw_order_payments (order_id, payment_sequential, payment_type, "
                        "payment_installments, payment_value) VALUES (?, '1', 'x', '1', ?)", (f"m{i}", s))
        con.commit()
        con.close()
        return db

    def test_leading_zero_cent_end_to_end(self):
        items = [("o8", "1", "p1", "0000000000000.01", "0000000000000.50") if (o, i) == ("o8", "1") else (o, i, p, pr, f)
                 for o, i, p, pr, f in ITEMS]
        with tempfile.TemporaryDirectory(prefix="an_r02_e2e_") as t:
            res = compute(t, items=items)
        o = {(r["kpi_id"], r["measure"]): r for r in rows(res["files"]["kpi_overall.csv"])}
        self.assertEqual(o[("KPI-04", "gmv")]["value"], "132.69")       # 133.68 - 1.00 + 0.01
        self.assertEqual(o[("KPI-06", "items")]["value"], "11")         # item count independent of price
        self.assertEqual((o[("KPI-05", "aov")]["value"], o[("KPI-05", "aov")]["denominator"]), ("16.59", "8"))
        self.assertEqual(o[("REF-01", "price")]["value"], "132.69")
        self.assertEqual(o[("REF-01", "freight")]["value"], "5.22")     # '0000000000000.50' == 0.50

    def test_beyond_capacity_stops_instead_of_silent_loss(self):
        # WP07-R02: first legal value beyond int64 cents (1000000000000000 is exact and must pass, IQA-AN1-R01)
        items = [("o8", "1", "p1", "92233720368547758.08", "0.5") if (o, i) == ("o8", "1") else (o, i, p, pr, f)
                 for o, i, p, pr, f in ITEMS]
        with tempfile.TemporaryDirectory(prefix="an_r02_cap_") as t:
            with self.assertRaisesRegex(run.AnalyticsError, "integer-cent capacity"):
                compute(t, items=items)


if __name__ == "__main__":
    unittest.main()
