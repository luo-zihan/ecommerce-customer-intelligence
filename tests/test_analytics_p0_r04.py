"""DEV-R04 regression tests (DAY01-WP07-R03) for IQA-AN1-R02 counter-examples of AN1-F03.

* AN1-R02-F03-A: a format-valid amount beyond SQLite INTEGER (int64) cents must never become REAL or enter any
  money arithmetic; the run stops (GD-1217-23). Aggregate and derived (price + freight) overflow also stop.
* AN1-R02-F03-B: an amount containing NUL (or any other non-GR-05 content) is invalid as a WHOLE string:
  excluded under its EX-*-FMT reason, never read as a numeric prefix; item count (KPI-06) unaffected.

Oracle is independent of run.parse_money: a GR-05 pattern written as an explicit character walk, and exact cents
via Decimal.scaleb in a high-precision context; capacity = 2**63 - 1 (SQLite INTEGER).
Synthetic Raw-shaped SQLite in temporary directories only. Developer self-test, not independent QA.
"""
from __future__ import annotations

import csv
import decimal
import io
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.analytics import run
from tests.test_analytics_p0 import build_db
from tests.test_analytics_p0_r03 import OLD, make_db

INT64_MAX = 2**63 - 1
PATHS = ("price", "freight", "payment")
FMT_CODE = {"price": "EX-PRICE-FMT", "freight": "EX-FREIGHT-FMT", "payment": "EX-PAY-FMT"}
ASCII_DIGITS = "0123456789"


def oracle(s):
    """(GR-05 whole-string format ok, exact cents or None) without regex/partition: explicit walk + Decimal."""
    if not isinstance(s, str) or not s:
        return False, None
    head, dot, tail = s, "", ""
    if s.count(".") == 1:
        head, tail = s.split(".")
        dot = "."
    elif s.count(".") > 1:
        return False, None
    if not head or any(c not in ASCII_DIGITS for c in head):
        return False, None
    if dot and (not 1 <= len(tail) <= 2 or any(c not in ASCII_DIGITS for c in tail)):
        return False, None
    with decimal.localcontext() as ctx:
        ctx.prec = len(s) + 10
        return True, int(Decimal(s).scaleb(2))


MAX = "92233720368547758.07"
CASES = [
    "0", "0.0", "0.00", "0.01", "0.10", "1", "1.2", "1.23", "0000000000000.01", "007.5",
    "1\x00x", "1.2\x00x", "1\x00", "1.23\x00", "\x001", "\x00", "0.01\x009", "1\x001", "\x00\x00",  # NUL
    "１", "١", "²", "1.٥",                                    # non-ASCII digits
    "1.", ".5", "1.234", "1.2.3", "-1", "+1", " 1", "1 ", "1e3", "", None,  # invalid formats / missing
    "92233720368547758.06", MAX, "92233720368547758.08", "92233720368547758.09",       # int64 -1 / max / +1 / +2
    "92233720368547758.1", "99999999999999999999", "9" * 5000, "0" * 5000 + "1.50",   # beyond; long but legal
]


def table(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"), newline="")))


def overall(files) -> dict:
    return {(r["kpi_id"], r["measure"]): r["value"] for r in table(files["kpi_overall.csv"])}


def ledger(files) -> dict:
    return {(r["kpi_id"], r["reason_code"]): int(r["count"]) for r in table(files["exclusion_ledger.csv"])}


def cents_str(c: int) -> str:
    return f"{Decimal(c).scaleb(-2):.2f}"


class R04Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(prefix="an_r04_base_") as t:
            cls.base = run.compute(build_db(Path(t) / "raw.sqlite3"))
        cls.base_ov = overall(cls.base["files"])
        cls.base_led = ledger(cls.base["files"])


class TestRowLevelThreePaths(unittest.TestCase):
    def test_whole_string_format_and_exact_cents(self):
        with tempfile.TemporaryDirectory(prefix="an_r04_row_") as t:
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
                       "typeof(freight_cents), price_overlong, freight_overlong FROM ic")}
            pv = {r[0]: r[1:] for r in con.execute(
                base + "\nSELECT order_id, pay_ok, pay_row_cents, typeof(pay_row_cents), pay_overlong FROM pv")}
            con.close()
        for i, s in enumerate(CASES):
            ok, cents = oracle(s)
            beyond = ok and cents > INT64_MAX
            with self.subTest(value=repr(s)[:40]):
                p_ok, p_c, p_t, f_ok, f_c, f_t, p_over, f_over = ic[f"m{i}"]
                y_ok, y_c, y_t, y_over = pv[f"m{i}"]
                self.assertEqual((p_ok, f_ok, y_ok), (int(ok),) * 3)
                self.assertEqual((p_over, f_over, y_over), (int(beyond),) * 3)
                if ok and not beyond:
                    self.assertEqual((p_c, f_c, y_c), (cents,) * 3)
                    self.assertEqual((p_t, f_t, y_t), ("integer",) * 3)
                else:  # invalid or beyond capacity: never a number in SQL (no prefix, no REAL)
                    self.assertEqual((p_t, f_t, y_t), ("null",) * 3)

    def test_oracle_anchors(self):
        self.assertEqual(oracle("1\x00x"), (False, None))
        self.assertEqual(oracle("1.23\x00"), (False, None))
        self.assertEqual(oracle(MAX), (True, INT64_MAX))
        self.assertEqual(oracle("92233720368547758.08"), (True, INT64_MAX + 1))
        self.assertEqual(oracle("0" * 5000 + "1.50"), (True, 150))


class TestInvalidFormatExcludedEndToEnd(R04Base):
    """AN1-R02-F03-B: NUL / non-ASCII / malformed amounts are EX-*-FMT exclusions, never a prefix value."""

    def test_nul_and_malformed_excluded_three_paths(self):
        for value in ("1\x00x", "1.2\x00x", "1\x00", "1.23\x00", "0.01\x009", "\x001", "１", "1.234"):
            for path in PATHS:
                with self.subTest(path=path, value=repr(value)), tempfile.TemporaryDirectory(prefix="an_r04_b_") as t:
                    res = run.compute(make_db(t, path, value))
                    ov, led = overall(res["files"]), ledger(res["files"])
                    ref = "payment" if path == "payment" else path
                    expect = Decimal(self.base_ov[("REF-01", ref)]) - OLD[path]  # invalid contributes 0.00
                    self.assertEqual(ov[("REF-01", ref)], f"{expect:.2f}")
                    self.assertEqual(led[("REF-01", FMT_CODE[path])], self.base_led[("REF-01", FMT_CODE[path])] + 1)
                    self.assertEqual(ov[("KPI-06", "items")], self.base_ov[("KPI-06", "items")])  # count unaffected
                    if path == "price":
                        self.assertEqual(ov[("KPI-04", "gmv")], f"{Decimal(self.base_ov[('KPI-04', 'gmv')]) - 1:.2f}")
                        self.assertEqual(led[("KPI-04", "EX-PRICE-FMT")], self.base_led[("KPI-04", "EX-PRICE-FMT")] + 1)
                    # the whole published result equals the one for an ordinary invalid value on the same path
                    self.assertEqual(res["files"], self.reference(path)["files"])

    _ref: dict = {}

    def reference(self, path):
        if path not in self._ref:
            with tempfile.TemporaryDirectory(prefix="an_r04_ref_") as t:
                self._ref[path] = run.compute(make_db(t, path, "abc"))
        return self._ref[path]


class TestCapacityThreePaths(R04Base):
    """AN1-R02-F03-A and GD-1217-23: beyond-capacity values stop before any money arithmetic; no REAL anywhere."""

    def test_beyond_int64_stops_at_integrity_with_path(self):
        for value in ("92233720368547758.08", "92233720368547758.09", "99999999999999999999", "9" * 5000):
            for path in PATHS:
                with self.subTest(path=path, value=value[:25]), tempfile.TemporaryDirectory(prefix="an_r04_a_") as t:
                    with self.assertRaises(run.AnalyticsError) as cm:
                        run.compute(make_db(t, path, value))
                    msg = str(cm.exception)
                    self.assertIn("money value beyond exact integer-cent capacity", msg)
                    self.assertIn(f"{path}=1", msg)
                    self.assertNotIn(value[:12], msg)  # stop reason is traceable without echoing row data

    def test_no_real_in_any_query_result(self):
        """Every analytics query, run directly on a DB holding one beyond-capacity amount per path, yields no float:
        the value never becomes a number (the formal runner stops at 01_integrity before these run)."""
        for path in PATHS:
            for value in ("92233720368547758.08", "92233720368547758.09"):
                with self.subTest(path=path, value=value), tempfile.TemporaryDirectory(prefix="an_r04_real_") as t:
                    db = make_db(t, path, value)
                    texts, _ = run.load_sql(run.ANALYTICS_SQL_DIR)
                    con = run.connect_ro(db)
                    floats = [(q, c) for q in run.QUERIES
                              for row in con.execute(texts[run.BASE_SQL] + "\n" + texts[q]).fetchall()
                              for c in row if isinstance(c, float)]
                    con.close()
                    self.assertEqual(floats, [])

    def test_int64_edges_end_to_end(self):
        """max-1 / max accepted exactly as the only amount of the path; max+1 stops."""
        for path in ("price", "freight"):
            for value in ("92233720368547758.06", MAX):
                items = [("o8", "1", "p1", value if path == "price" else "0", value if path == "freight" else "0")]
                with self.subTest(path=path, value=value), tempfile.TemporaryDirectory(prefix="an_r04_e_") as t:
                    res = run.compute(build_db(Path(t) / "raw.sqlite3", items=items))
                    ov = overall(res["files"])
                    self.assertEqual(ov[("REF-01", path)], value)
                    self.assertEqual(ov[("REF-01", "price_plus_freight")], value)
                    pay = Decimal(ov[("REF-01", "payment")])
                    self.assertEqual(Decimal(ov[("REF-01", "payment_minus_price_plus_freight")]), pay - Decimal(value))
        other_pay = int(Decimal(self.base_ov[("REF-01", "payment")]).scaleb(2)) - int(OLD["payment"].scaleb(2))
        for target in (INT64_MAX - 1, INT64_MAX):
            v = cents_str(target - other_pay)  # payment total becomes exactly target
            with self.subTest(path="payment", total=target), tempfile.TemporaryDirectory(prefix="an_r04_e_") as t:
                ov = overall(run.compute(make_db(t, "payment", v))["files"])
                self.assertEqual(ov[("REF-01", "payment")], cents_str(target))
                ppf = int(Decimal(ov[("REF-01", "price_plus_freight")]).scaleb(2))
                self.assertEqual(ov[("REF-01", "payment_minus_price_plus_freight")], cents_str(target - ppf))
        with tempfile.TemporaryDirectory(prefix="an_r04_e_") as t:  # payment total max + 1
            with self.assertRaisesRegex(run.AnalyticsError, "aggregate beyond exact integer-cent capacity"):
                run.compute(make_db(t, "payment", cents_str(INT64_MAX + 1 - other_pay)))

    def test_aggregate_overflow_of_legal_rows_stops(self):
        for path in PATHS:
            with self.subTest(path=path), tempfile.TemporaryDirectory(prefix="an_r04_sum_") as t:
                with self.assertRaisesRegex(run.AnalyticsError, "aggregate beyond exact integer-cent capacity"):
                    run.compute(make_db(t, path, MAX, n=2))

    def test_price_plus_freight_overflow_stops(self):
        """price and freight totals each fit int64, their REF-01 sum does not: stop, no output."""
        items = [("o8", "1", "p1", MAX, "0.01")]
        with tempfile.TemporaryDirectory(prefix="an_r04_ppf_") as t:
            db = build_db(Path(t) / "raw.sqlite3", items=items)
            with self.assertRaisesRegex(run.AnalyticsError, "derived money price_plus_freight beyond exact"):
                run.compute(db)
            out, ev = Path(t) / "out", Path(t) / "ev"
            self.assertEqual(run.main(["--db", str(db), "--out-root", str(out), "--evidence-dir", str(ev)]), 1)
            self.assertFalse(out.exists() and any(out.iterdir()))

    def test_ref01_exact_difference(self):
        items = [("o8", "1", "p1", "12345678901234567.89", "0.11")]
        with tempfile.TemporaryDirectory(prefix="an_r04_diff_") as t:
            ov = overall(run.compute(build_db(Path(t) / "raw.sqlite3", items=items))["files"])
        price, freight, pay = (Decimal(ov[("REF-01", k)]) for k in ("price", "freight", "payment"))
        self.assertEqual(price, Decimal("12345678901234567.89"))
        self.assertEqual(Decimal(ov[("REF-01", "price_plus_freight")]), price + freight)
        self.assertEqual(Decimal(ov[("REF-01", "payment_minus_price_plus_freight")]), pay - (price + freight))


if __name__ == "__main__":
    unittest.main()
