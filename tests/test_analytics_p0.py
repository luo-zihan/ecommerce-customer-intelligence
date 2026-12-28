"""AN-T04 developer tests for DA-P01-SPEC-ANALYTICS-001 V1.0 P0 (KPI-01..14, REF-01).

Synthetic Raw-shaped SQLite fixtures in temporary directories only; the formal Raw / Staging
databases are never opened. Expected values are hand-derived from the fixture rows below
(not produced by the code under test). Developer self-test, not independent QA.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import tempfile
import unittest
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from src import common
from src.analytics import kpi, run

D = "delivered"


def _o(oid, cid, status, p, d="", e="", c=""):
    return {"order_id": oid, "customer_id": cid, "order_status": status, "order_purchase_timestamp": p,
            "order_delivered_carrier_date": c, "order_delivered_customer_date": d,
            "order_estimated_delivery_date": e}


ORDERS = [
    _o("o1", "c1", D, "2017-03-10 10:00:00", "2017-03-15 09:00:00", "2017-03-20 00:00:00", "2017-03-16 00:00:00"),
    _o("o2", "c2", D, "2017-03-20 23:59:59", "2017-04-02 00:00:01", "2017-03-30 00:00:00"),
    _o("o3", "c3", D, "2017-04-05 00:00:00", "", "2017-04-20 00:00:00"),
    _o("o4", "c4", D, "2017-04-10 12:00:00", "2017-04-09 12:00:00", "2017-04-30 00:00:00"),
    _o("o5", "c5", "canceled", "2017-04-11 00:00:00"),
    _o("o6", "c6", D, "2017-02-30 10:00:00", "2017-03-05 00:00:00", "2017-03-10 00:00:00"),
    _o("o7", "c7", D, "2017-03-01 00:00:00", "2017-03-02 24:00:00", "2017-03-05 00:00:00"),
    _o("o8", "c1", D, "2017-05-01 10:00:00", "2017-05-02 10:00:00", "2017-05-02 00:00:00"),
    _o("o9", "c2", D, "2017-05-03 00:00:00", "2017-05-05 00:00:00", ""),
    _o("o10", "c5", "canceled", "2017-07-15 00:00:00"),
    _o("o11", "c7", D, "2018-09-02 10:00:00", "2018-09-05 00:00:00", "2018-09-10 00:00:00"),
]
CUSTOMERS = [("c1", "u1", "SP"), ("c2", "u2", "RJ"), ("c3", "u1", "SP"), ("c4", "u3", ""), ("c5", "u4", "MG"),
             ("c6", "u5", "SP"), ("c7", "u6", "RJ")]
PRODUCTS = [("p1", "cat_a"), ("p2", "cat_b"), ("p3", "")]
TRANSLATION = [("cat_a", "Cat A"), ("cat_z", "Cat Z")]
ITEMS = [  # order_id, item_id, product_id, price, freight
    ("o1", "1", "p1", "10.50", "1.00"), ("o1", "2", "p1", "10.50", "1.00"),
    ("o2", "1", "p1", "0.10", "0"), ("o2", "2", "p2", "0.20", "0"),
    ("o3", "1", "p3", "100", "x"),
    ("o4", "1", "p1", "5.05", "0.95"),
    ("o5", "1", "p1", "7.00", "1.00"),
    ("o6", "1", "p2", "3.33", "0.67"),
    ("o7", "1", "p1", "abc", "1"),
    ("o8", "1", "p1", "1.00", "0.5"),
    ("o9", "1", "p1", "2.00", "0.00"),
    ("o11", "1", "p1", "1.00", "0.10"),
]
PAYMENTS = [("o1", "1", "12.00"), ("o1", "2", "10.00"), ("o2", "1", "0.30"), ("o3", "1", "100"), ("o4", "1", "5.05"),
            ("o6", "1", "4.00"), ("o7", "1", "1,00"), ("o8", "1", "1.50"), ("o9", "1", "2.00"), ("o11", "1", "1.10")]
LATE = "2018-12-01 00:00:00"
REVIEWS = [  # review_id, order_id, score, creation
    ("r1a", "o1", "5", LATE), ("rshared", "o1", "2", LATE),
    ("r2a", "o2", "1", LATE), ("r2b", "o2", "1", LATE), ("r2c", "o2", "2", LATE),
    ("r3", "o3", "4", LATE), ("r5", "o5", "1", LATE), ("r6", "o6", "3", LATE), ("r7", "o7", "2", LATE),
    ("rshared", "o8", "5", "2017-04-30 00:00:00"),
    ("r9", "o9", "", LATE),
]


def build_db(path: Path, products=PRODUCTS, translation=TRANSLATION, orders=ORDERS, items=None) -> Path:
    items = ITEMS if items is None else items
    con = sqlite3.connect(path)
    for table, (_src, cols, _n) in common.RAW_TABLES.items():
        con.execute(f"CREATE TABLE {table} ({', '.join(c + ' TEXT' for c in cols)})")

    def put(table, rows):
        cols = common.RAW_TABLES[table][1]
        for r in rows:
            full = {c: "" for c in cols}
            full.update(r)
            con.execute(f"INSERT INTO {table} VALUES ({','.join('?' * len(cols))})", [full[c] for c in cols])

    put("raw_orders", orders)
    put("raw_customers", [{"customer_id": a, "customer_unique_id": b, "customer_state": s} for a, b, s in CUSTOMERS])
    put("raw_products", [{"product_id": a, "product_category_name": b} for a, b in products])
    put("raw_category_translation", [{"product_category_name": a, "product_category_name_english": b}
                                     for a, b in translation])
    put("raw_order_items", [{"order_id": o, "order_item_id": i, "product_id": p, "seller_id": "s1",
                             "price": pr, "freight_value": f} for o, i, p, pr, f in items])
    put("raw_order_payments", [{"order_id": o, "payment_sequential": s, "payment_type": "credit_card",
                                "payment_installments": "1", "payment_value": v} for o, s, v in PAYMENTS])
    put("raw_order_reviews", [{"review_id": r, "order_id": o, "review_score": s, "review_creation_date": c}
                              for r, o, s, c in REVIEWS])
    con.commit()
    con.close()
    return path


def parse(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def index(data: bytes) -> dict:
    return {(r["kpi_id"], r["scope"], r["dim_name"], r["dim_key"], r["measure"]): r for r in parse(data)}


class FixtureCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="an_p0_")
        cls.tmp = Path(cls._tmp.name)
        cls.db = build_db(cls.tmp / "raw_fixture.sqlite3")
        cls.result = run.compute(cls.db)
        f = cls.result["files"]
        cls.overall, cls.monthly = index(f["kpi_overall.csv"]), index(f["kpi_monthly.csv"])
        cls.category, cls.state = index(f["kpi_category.csv"]), index(f["kpi_state.csv"])
        cls.deliv = index(f["kpi_delivery_review.csv"])
        cls.ledger = {(r["kpi_id"], r["scope"], r["reason_code"]): r for r in parse(f["exclusion_ledger.csv"])}

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def v(self, table, *key):
        return table[key]["value"]


class TestGrainAndMoney(FixtureCase):
    def test_order_grain_and_no_join_inflation(self):
        i = self.result["integrity"]
        self.assertEqual((i["raw_orders_n"], i["order_base_n"], i["order_base_distinct"]), (11, 11, 11))
        self.assertEqual((i["raw_items_n"], i["order_base_items_n"]), (12, 12))
        # o1 has 2 items x 2 payments x 2 reviews: a direct join would give 4x / 2x values.
        self.assertEqual(self.v(self.overall, "KPI-04", D.upper(), "total", "ALL", "gmv"), "133.68")
        self.assertEqual(self.v(self.overall, "REF-01", "DELIVERED", "total", "ALL", "payment"), "135.95")

    def test_kpi01_to_06(self):
        o = self.overall
        self.assertEqual(self.v(o, "KPI-01", "ALL", "total", "ALL", "orders"), "11")
        self.assertEqual(self.v(o, "KPI-02", "ALL", "status", "delivered", "orders"), "9")
        self.assertEqual(self.v(o, "KPI-02", "ALL", "status", "canceled", "orders"), "2")
        self.assertEqual(self.v(o, "KPI-02", "ALL", "status", "delivered", "share"), "0.8182")
        self.assertEqual(self.v(o, "KPI-03", "DELIVERED", "total", "ALL", "orders"), "9")
        self.assertEqual(o[("KPI-04", "DELIVERED", "total", "ALL", "gmv")]["excluded_n"], "1")
        aov = o[("KPI-05", "DELIVERED", "total", "ALL", "aov")]
        self.assertEqual((aov["value"], aov["numerator"], aov["denominator"], aov["excluded_n"]),
                         ("16.71", "133.68", "8", "1"))

    def test_items_are_rows_not_distinct_products(self):
        # 11 delivered item rows from only 3 distinct products; invalid price still counted (P-18).
        self.assertEqual(self.v(self.overall, "KPI-06", "DELIVERED", "total", "ALL", "items"), "11")

    def test_ref01_money_exact(self):
        o = self.overall
        k = ("REF-01", "DELIVERED", "total", "ALL")
        self.assertEqual(self.v(o, *k, "price"), "133.68")
        self.assertEqual(self.v(o, *k, "freight"), "5.22")
        self.assertEqual(o[(*k, "freight")]["excluded_n"], "1")
        self.assertEqual(self.v(o, *k, "price_plus_freight"), "138.90")
        self.assertEqual(o[(*k, "payment")]["excluded_n"], "1")
        self.assertEqual(self.v(o, *k, "payment_minus_price_plus_freight"), "-2.95")
        self.assertEqual(self.result["integrity"]["all_status_price_cents"], 14068)

    def test_round_half_up_and_money(self):
        self.assertEqual(kpi.round_half_up(Fraction(52525, 1000), 2), "52.53")
        self.assertEqual(kpi.round_half_up(Fraction(-295, 100), 2), "-2.95")
        self.assertEqual(kpi.round_half_up(Fraction(-1, 1000), 2), "0.00")
        self.assertEqual(kpi.round_half_up(Fraction(1, 3), 4), "0.3333")
        self.assertEqual(kpi.round_half_up(Fraction(2, 3), 4), "0.6667")
        self.assertEqual(kpi.money(5), "0.05")


class TestMonthly(FixtureCase):
    def test_delivered_months(self):
        m = self.monthly
        for month, orders, gmv, items, aov in [("2017-03", "3", "21.30", "5", "10.65"),
                                               ("2017-04", "2", "105.05", "2", "52.53"),
                                               ("2017-05", "2", "3.00", "2", "1.50"),
                                               ("2018-09", "1", "1.00", "1", "1.00")]:
            with self.subTest(month=month):
                self.assertEqual(self.v(m, "KPI-07", "DELIVERED", "month", month, "orders"), orders)
                self.assertEqual(self.v(m, "KPI-07", "DELIVERED", "month", month, "gmv"), gmv)
                self.assertEqual(self.v(m, "KPI-07", "DELIVERED", "month", month, "items"), items)
                self.assertEqual(self.v(m, "KPI-07", "DELIVERED", "month", month, "aov"), aov)

    def test_every_month_generated_and_flags(self):
        months = sorted({k[3] for k in self.monthly})
        self.assertEqual(months[0], "2017-03")
        self.assertEqual(months[-1], "2018-09")
        self.assertEqual(len(months), 19)
        f = lambda s, mo: self.monthly[("KPI-07", s, "month", mo, "orders")]["flags"]
        self.assertEqual(f("ALL", "2017-06"), "MISSING|PARTIAL")
        self.assertEqual(f("ALL", "2017-03"), "PARTIAL")
        self.assertEqual(f("DELIVERED", "2018-08"), "IN_TRANSIT_RISK|MISSING|PARTIAL")
        self.assertEqual(f("ALL", "2018-09"), "BOUNDARY")
        self.assertEqual(self.v(self.monthly, "KPI-07", "ALL", "month", "2017-07", "orders"), "1")
        self.assertEqual(self.v(self.monthly, "KPI-07", "DELIVERED", "month", "2017-07", "orders"), "0")

    def test_zero_denominator(self):
        r = self.monthly[("KPI-07", "DELIVERED", "month", "2017-06", "aov")]
        self.assertEqual(r["value"], "")
        self.assertIn("ZERO_DEN", r["flags"].split("|"))
        s = self.deliv[("KPI-10", "DELIVERED", "month", "2017-06", "days_p90")]
        self.assertEqual((s["value"], s["n"]), ("", "0"))
        self.assertIn("ZERO_DEN", s["flags"].split("|"))

    def test_fr01_same_unit_reconciliation(self):
        c = self.result["checks"]
        self.assertEqual(c["DELIVERED.month.orders"], {"months_sum": 8, "invalid_purchase_date": 1, "total": 9,
                                                       "ok": True})
        self.assertEqual(c["DELIVERED.month.gmv_cents"]["invalid_purchase_date"], 333)
        self.assertEqual(c["DELIVERED.month.items"]["invalid_purchase_date"], 1)
        self.assertTrue(all(v.get("ok", True) for v in c.values()))
        self.assertEqual(self.ledger[("KPI-07", "DELIVERED", "EX-PURCHASE-DATE")]["count"], "1")
        self.assertEqual(self.ledger[("KPI-07", "DELIVERED", "EXCL_DISTINCT")]["count"], "2")


class TestCategoryState(FixtureCase):
    def test_category_values_and_keys(self):
        c = self.category
        for key, gmv, items, oc, flags in [("Cat A", "30.15", "8", "7", ""),
                                           ("cat_b", "3.53", "2", "2", "TRANSLATION_MISSING"),
                                           ("(uncategorized)", "100.00", "1", "1", "")]:
            with self.subTest(cat=key):
                self.assertEqual(self.v(c, "KPI-08", "DELIVERED", "category", key, "gmv"), gmv)
                self.assertEqual(self.v(c, "KPI-08", "DELIVERED", "category", key, "items"), items)
                self.assertEqual(self.v(c, "KPI-08", "DELIVERED", "category", key, "orders_containing"), oc)
                self.assertEqual(c[("KPI-08", "DELIVERED", "category", key, "gmv")]["flags"], flags)

    def test_cross_category_non_additivity(self):
        oc = [r for k, r in self.category.items() if k[0] == "KPI-08" and k[4] == "orders_containing"
              and k[2] == "category"]
        self.assertEqual(sum(int(r["value"]) for r in oc), 10)
        self.assertEqual(self.v(self.category, "KPI-08", "DELIVERED", "total", "ALL", "orders_containing"), "9")
        self.assertTrue(all(r["class"] == "N" for r in oc))

    def test_category_score_fr04(self):
        c = self.category
        self.assertEqual(self.v(c, "KPI-12", "DELIVERED", "category", "Cat A", "score_mean"), "2.9583")
        self.assertEqual(c[("KPI-12", "DELIVERED", "category", "Cat A", "score_mean")]["numerator"], "11.833333")
        self.assertEqual(self.v(c, "KPI-12", "DELIVERED", "category", "cat_b", "score_mean"), "2.1667")
        self.assertEqual(self.v(c, "KPI-12", "DELIVERED", "category", "(uncategorized)", "score_mean"), "4.0000")

    def test_state(self):
        s = self.state
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "state", "SP", "gmv"), "125.33")
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "state", "SP", "customers"), "2")
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "state", "RJ", "orders"), "4")
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "state", "RJ", "aov"), "1.10")
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "state", "(unknown)", "gmv"), "5.05")
        self.assertEqual(self.v(s, "KPI-09", "DELIVERED", "total", "ALL", "customers"), "5")
        self.assertEqual(self.v(s, "KPI-09", "ALL", "state", "MG", "orders"), "2")


class TestDeliveryReview(FixtureCase):
    def test_kpi10_fr03(self):
        d = self.deliv
        m = d[("KPI-10", "DELIVERED", "total", "ALL", "days_mean")]
        self.assertEqual((m["value"], m["numerator"], m["denominator"], m["excluded_n"]), ("4.80", "24", "5", "4"))
        self.assertEqual(self.v(d, "KPI-10", "DELIVERED", "total", "ALL", "days_p50"), "3")
        self.assertEqual(self.v(d, "KPI-10", "DELIVERED", "total", "ALL", "days_p90"), "13")
        self.assertEqual(self.v(d, "KPI-10", "DELIVERED", "month", "2017-03", "days_mean"), "9.00")
        self.assertEqual(self.v(d, "KPI-10", "DELIVERED", "month", "2017-03", "days_p50"), "5")
        L = self.ledger
        self.assertEqual([L[("KPI-10", "DELIVERED", c)]["count"] for c in
                          ("EX-PURCHASE-DATE", "EX-DELIV-DATE", "EX-NEG-DAYS", "EXCL_DISTINCT",
                           "FL-DELIV-BEFORE-CARRIER")], ["1", "2", "1", "4", "1"])
        self.assertNotIn(("KPI-10", "DELIVERED", "EX-EST-DATE"), L)

    def test_kpi11(self):
        r = self.deliv[("KPI-11", "DELIVERED", "total", "ALL", "on_time_rate")]
        self.assertEqual((r["value"], r["numerator"], r["denominator"], r["excluded_n"]), ("0.7500", "3", "4", "5"))
        self.assertEqual(self.ledger[("KPI-11", "DELIVERED", "EX-EST-DATE")]["count"], "1")

    def test_kpi12_exact_mean(self):
        r = self.deliv[("KPI-12", "DELIVERED", "total", "ALL", "score_mean")]
        self.assertEqual((r["value"], r["numerator"], r["denominator"], r["excluded_n"]),
                         ("3.1389", "18.833333", "6", "3"))
        self.assertIn("NUM_ROUNDED", r["flags"].split("|"))
        L = self.ledger
        self.assertEqual(L[("KPI-12", "DELIVERED", "EX-REVIEW-SCORE")]["count"], "1")
        self.assertEqual(L[("KPI-12", "DELIVERED", "FL-REVIEW-BEFORE-PURCHASE")]["count"], "1")

    def test_kpi13_threshold_inclusive(self):
        r = self.deliv[("KPI-13", "DELIVERED", "total", "ALL", "low_score_rate")]
        self.assertEqual((r["value"], r["numerator"], r["denominator"]), ("0.3333", "2", "6"))

    def test_kpi14(self):
        d = self.deliv
        on = d[("KPI-14", "DELIVERED", "ontime_group", "ON_TIME", "score_mean")]
        self.assertEqual((on["value"], on["denominator"], on["excluded_n"]), ("4.2500", "2", "1"))
        self.assertIn("NUM_ROUNDED", on["flags"].split("|"))  # DEV-R02: corrected per AN1-F01 (P-10, §8.3)
        self.assertEqual(self.v(d, "KPI-14", "DELIVERED", "ontime_group", "ON_TIME", "low_score_rate"), "0.0000")
        self.assertEqual(self.v(d, "KPI-14", "DELIVERED", "ontime_group", "LATE", "score_mean"), "1.3333")
        self.assertEqual(self.v(d, "KPI-14", "DELIVERED", "ontime_group", "LATE", "low_score_rate"), "1.0000")
        self.assertEqual(self.ledger[("KPI-14", "DELIVERED", "EXCL_DISTINCT")]["count"], "6")

    def test_nearest_rank(self):
        self.assertEqual(kpi.nearest_rank({1: 1, 2: 1, 3: 1, 5: 1, 13: 1}, Fraction(1, 2)), (3, 5))
        self.assertEqual(kpi.nearest_rank({7: 10}, Fraction(9, 10)), (7, 10))
        self.assertEqual(kpi.nearest_rank({1: 9, 50: 1}, Fraction(9, 10)), (1, 10))
        self.assertEqual(kpi.nearest_rank({}, Fraction(1, 2)), (None, 0))


class TestDates(unittest.TestCase):
    CASES = ["2017-02-30 10:00:00", "2017-02-29 00:00:00", "2017-04-31 00:00:00", "2017-03-02 24:00:00",
             "2017-03-02 23:60:00", "0000-01-01 00:00:00", "2016-02-29 00:00:00", "2017-03-02", "",
             "2017-3-02 00:00:00", "2018-12-31 23:59:59", " 2017-01-01 00:00:00"]

    def test_sql_matches_python_authority(self):
        def py_ok(x):
            try:
                return datetime.strptime(x, "%Y-%m-%d %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S") == x
            except ValueError:
                return False
        orders = [_o(f"d{i}", "c1", D, x) for i, x in enumerate(self.CASES)]
        with tempfile.TemporaryDirectory(prefix="an_p0_dates_") as t:
            db = build_db(Path(t) / "dates.sqlite3", orders=orders)
            con = run.connect_ro(db)
            base = (run.ANALYTICS_SQL_DIR / "00_base.sql").read_text(encoding="utf-8")
            got = dict(con.execute(base + "\nSELECT order_id, p_ok FROM ov").fetchall())
            con.close()
        for i, x in enumerate(self.CASES):
            with self.subTest(value=x):
                self.assertEqual(bool(got[f"d{i}"]), py_ok(x))
        self.assertEqual([py_ok(x) for x in self.CASES[:7]], [False] * 6 + [True])


class TestFailuresAndContract(unittest.TestCase):
    def test_duplicate_lookup_key_fails(self):
        for kw in ({"products": PRODUCTS + [("p1", "cat_b")]},
                   {"translation": TRANSLATION + [("cat_a", "Cat A2")]}):
            with self.subTest(kw=list(kw)), tempfile.TemporaryDirectory(prefix="an_p0_dup_") as t:
                db = build_db(Path(t) / "dup.sqlite3", **kw)
                with self.assertRaisesRegex(run.AnalyticsError, "lookup key duplicate"):
                    run.compute(db)

    def test_category_key_collision_fails(self):
        with tempfile.TemporaryDirectory(prefix="an_p0_col_") as t:
            # DEV-R02 (AN1-F02): p9 is now used by a DELIVERED item, so the collision reaches the output.
            db = build_db(Path(t) / "col.sqlite3", products=PRODUCTS + [("p9", "Cat A")],
                          items=ITEMS + [("o8", "2", "p9", "1.00", "0.10")])
            with self.assertRaisesRegex(run.AnalyticsError, "category dim_key collision"):
                run.compute(db)

    def test_main_outputs_deterministic_and_well_formed(self):
        with tempfile.TemporaryDirectory(prefix="an_p0_main_") as t:
            t = Path(t)
            db = build_db(t / "raw.sqlite3")
            outs = []
            for _ in range(2):
                self.assertEqual(run.main(["--db", str(db), "--out-root", str(t / "out"),
                                           "--evidence-dir", str(t / "ev")]), 0)
            dirs = sorted((t / "out").iterdir())
            self.assertEqual(len(dirs), 2)
            for d in dirs:
                outs.append({p.name: p.read_bytes() for p in d.iterdir()})
            self.assertEqual(sorted(outs[0]), sorted(run.OUTPUT_FILES))
            self.assertEqual(outs[0], outs[1])
            evid = sorted((t / "ev" / "runs").glob("analytics_*.json"))
            self.assertEqual(len(evid), 2)
            ev = evid[0].read_text(encoding="utf-8")
            self.assertIn('"status": "PASS"', ev)
            self.assertIn(run.SPEC_SHA256, ev)
            for name, data in outs[0].items():
                with self.subTest(file=name):
                    self.assertFalse(data.startswith(b"\xef\xbb\xbf"))
                    self.assertTrue(data.endswith(b"\n"))
                    self.assertNotIn(b"\r", data)
                    text = data.decode("utf-8")
                    for ident in ("o1", "c1", "u1", "p1", "rshared", "r1a"):
                        self.assertIsNone(re.search(rf"(^|,){ident}(,|$)", text, re.M), ident)

    def test_existing_output_dir_and_failure_evidence(self):
        with tempfile.TemporaryDirectory(prefix="an_p0_fail_") as t:
            t = Path(t)
            db = build_db(t / "raw.sqlite3", products=PRODUCTS + [("p1", "cat_b")])
            self.assertEqual(run.main(["--db", str(db), "--out-root", str(t / "out"),
                                       "--evidence-dir", str(t / "ev")]), 1)
            self.assertFalse((t / "out").exists())
            ev = next((t / "ev" / "runs").glob("analytics_*.json")).read_text(encoding="utf-8")
            self.assertIn('"status": "FAIL"', ev)

    def test_csv_quoting_and_sort_and_unique(self):
        self.assertEqual(run._field('a,b'), '"a,b"')
        self.assertEqual(run._field('say "x"'), '"say ""x"""')
        self.assertEqual(run._field("plain"), "plain")
        rows = [kpi.row("KPI-08", "DELIVERED", "category", k, "items", "count", "A", "1")
                for k in ("b", "a,x", "B")]
        data = run.render_csv(kpi.KPI_COLUMNS, rows, ("kpi_id", "scope", "dim_name", "dim_key", "measure"), "t")
        self.assertEqual([r["dim_key"] for r in parse(data)], ["B", "a,x", "b"])
        with self.assertRaisesRegex(run.AnalyticsError, "duplicate key"):
            run.render_csv(kpi.KPI_COLUMNS, rows + rows[:1], ("kpi_id", "scope", "dim_name", "dim_key", "measure"),
                           "t")

    def test_no_staging_reference(self):
        pat = re.compile(r"src[./\\]staging|data[/\\]staging|olist_staging|import\s+staging|from\s+\.\.?staging",
                         re.I)
        root = common.PROJECT_ROOT
        files = list((root / "src" / "analytics").glob("*.py")) + list((root / "sql" / "analytics").glob("*.sql"))
        self.assertGreaterEqual(len(files), 14)
        for p in files:
            with self.subTest(file=p.name):
                self.assertIsNone(pat.search(p.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
