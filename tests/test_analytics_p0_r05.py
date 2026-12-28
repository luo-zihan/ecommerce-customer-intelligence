"""DEV-R05 regression tests (DAY01-WP07-R04) for AN1-F04 / IQA-R03 AN1-R03-F03-UTF8 (GD-1217-26, GD-1217-27).

A Raw TEXT value that is not valid UTF-8 must stop the run safely: non-zero exit, FAIL evidence, no CSV and no
success fields, and NO channel (stdout, stderr, evidence JSON, any other file the run writes) may carry the raw
value or a representation of it. The error is reported with a fixed code from run.ERROR_CODES and a diagnostic
built only from code-owned text (query name, SQL alias, exception type, SQLite error name).

The invalid bytes are injected with CAST(? AS TEXT) exactly as in the IQA-R03 counter-example (utf8_cli.py), at
several positions around a canary that occurs nowhere else. The formal CLI entry `python -B -m src.analytics.run`
is used for the field cases; representative shared error paths are exercised through run.main in-process.
Synthetic Raw-shaped SQLite in temporary directories only; no real rows. Developer self-test, not independent QA.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import common
from src.analytics import kpi, run
from tests.test_analytics_p0 import ITEMS, PRODUCTS, build_db

CANARY = b"DEVR05_CANARY_7Q4K"
BAD = b"\xff\xc0\x80"  # IQA-R03 invalid UTF-8 sequence (0xFF never valid; C0 80 overlong NUL)
POSITIONS = {  # position of the invalid bytes relative to the canary
    "suffix": CANARY + BAD,
    "prefix": BAD + CANARY,
    "middle": CANARY[:8] + BAD + CANARY[8:],
    "truncated_multibyte_tail": CANARY + b"\xe2\x82",  # cut 3-byte sequence at the end
    "encoded_surrogate": CANARY + b"\xed\xa0\x80",       # UTF-8-encoded surrogate (invalid in UTF-8)
}
TEXT_FIELDS = {  # IQA-R03 leaking fields: (table, column, first-row update)
    "order_status": ("raw_orders", "order_status"),
    "customer_state": ("raw_customers", "customer_state"),
    "category_english": ("raw_category_translation", "product_category_name_english"),
}
MONEY_FIELDS = {
    "price": ("raw_order_items", "price"),
    "freight": ("raw_order_items", "freight_value"),
    "payment": ("raw_order_payments", "payment_value"),
}
CODES = {"AN-E-STOP", "AN-E-SQLITE-DECODE", "AN-E-SQLITE", "AN-E-UNEXPECTED"}


def leak_forms(raw: bytes) -> list[bytes]:
    """Byte patterns that would reveal the raw value (or the canary) in any channel."""
    forms = [CANARY, CANARY.lower(), CANARY.hex().encode(), CANARY.hex().upper().encode(),
             base64.b64encode(CANARY), raw.hex().encode(), raw.hex().upper().encode(),
             "�".encode("utf-8"), b"\\ufffd", b"\\xff", b"\\xc0", b"\\xed", b"\\xe2",
             ascii(raw).encode(), repr(raw).encode()]
    return [f for f in forms if f]


def inject(db: Path, table: str, col: str, raw: bytes) -> None:
    with contextlib.closing(sqlite3.connect(db)) as con, con:
        con.execute(f"UPDATE {table} SET {col}=CAST(? AS TEXT) WHERE rowid=(SELECT MIN(rowid) FROM {table})",
                    (sqlite3.Binary(raw),))
        typ, hx = con.execute(f"SELECT typeof({col}), hex({col}) FROM {table} "
                              f"WHERE rowid=(SELECT MIN(rowid) FROM {table})").fetchone()
    assert typ == "text" and bytes.fromhex(hx) == raw, (typ, hx)  # stored as TEXT, bytes not replaced


class R05Base(unittest.TestCase):
    def assert_safe_failure(self, t: Path, stdout: bytes, stderr: bytes, raw: bytes, rc: int, codes=CODES):
        out, ev = t / "out", t / "ev"
        self.assertEqual(rc, 1)
        evs = list((ev / "runs").glob("analytics_*.json"))
        self.assertEqual(len(evs), 1)
        ev_bytes = evs[0].read_bytes()
        payload = json.loads(ev_bytes)
        self.assertEqual(payload["status"], "FAIL")
        self.assertFalse({"outputs", "output_dir"} & set(payload))
        self.assertFalse(out.exists() and any(out.rglob("*")))  # failed batch publishes nothing
        channels = {"stdout": stdout, "stderr": stderr, "evidence_json": ev_bytes}
        for p in t.rglob("*"):  # every other file the run wrote (the input DB itself is excluded)
            if p.is_file() and p.suffix != ".sqlite3" and p != evs[0]:
                channels[str(p.relative_to(t))] = p.read_bytes()
        for name, data in channels.items():  # leak checks first: the primary AN1-F04 assertion
            for form in leak_forms(raw):
                self.assertNotIn(form, data, f"LEAK {name} carries {form!r}")
            self.assertNotIn(b"Traceback (most recent call last)", data, name)
        self.assertIn(payload.get("error_code"), codes)
        self.assertTrue(payload.get("error"))
        self.assertIn(f"error_code={payload['error_code']}".encode(), stderr)
        return payload


class TestCliInvalidUtf8TextFields(R05Base):
    """IQA-R03 counter-example through the formal CLI entry: three leaking text fields x five byte positions."""

    def run_cli(self, t: Path, db: Path):
        r = subprocess.run([sys.executable, "-B", "-m", "src.analytics.run", "--db", str(db),
                            "--out-root", str(t / "out"), "--evidence-dir", str(t / "ev")],
                           cwd=common.PROJECT_ROOT, capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return r.returncode, r.stdout, r.stderr

    def test_text_fields_stop_safely_without_leak(self):
        for field, (table, col) in TEXT_FIELDS.items():
            for pos, raw in POSITIONS.items():
                with self.subTest(field=field, position=pos), tempfile.TemporaryDirectory(prefix="an_r05_") as t:
                    t = Path(t)
                    db = build_db(t / "raw.sqlite3")
                    inject(db, table, col, raw)
                    before = hashlib.sha256(db.read_bytes()).hexdigest()
                    rc, so, se = self.run_cli(t, db)
                    payload = self.assert_safe_failure(t, so, se, raw, rc, {"AN-E-SQLITE-DECODE"})
                    self.assertRegex(payload["error"], r"not valid UTF-8 in query \d\d_[a-z_0-9]+")
                    self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)  # input untouched

    def test_money_fields_non_regression_via_cli(self):
        for field, (table, col) in MONEY_FIELDS.items():
            for pos in ("suffix", "prefix", "middle"):
                raw = POSITIONS[pos]
                with self.subTest(field=field, position=pos), tempfile.TemporaryDirectory(prefix="an_r05_m_") as t:
                    t = Path(t)
                    db = build_db(t / "raw.sqlite3")
                    inject(db, table, col, raw)
                    rc, so, se = self.run_cli(t, db)
                    payload = self.assert_safe_failure(t, so, se, raw, rc, {"AN-E-SQLITE"})
                    self.assertIn("01_integrity", payload["error"])


class TestSharedErrorPaths(R05Base):
    """Representative cases of the shared boundary in run.main (in-process, stdout/stderr captured)."""

    def main_captured(self, t: Path, db: Path):
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            rc = run.main(["--db", str(db), "--out-root", str(t / "out"), "--evidence-dir", str(t / "ev")])
        return rc, so.getvalue().encode("utf-8"), se.getvalue().encode("utf-8")

    def test_other_read_text_columns_never_leak(self):
        others = [("raw_orders", "order_purchase_timestamp"), ("raw_orders", "order_delivered_customer_date"),
                  ("raw_orders", "order_estimated_delivery_date"), ("raw_customers", "customer_unique_id"),
                  ("raw_products", "product_category_name"), ("raw_order_reviews", "review_score"),
                  ("raw_order_reviews", "review_creation_date"), ("raw_category_translation", "product_category_name")]
        for table, col in others:
            raw = POSITIONS["suffix"]
            with self.subTest(column=f"{table}.{col}"), tempfile.TemporaryDirectory(prefix="an_r05_o_") as t:
                t = Path(t)
                db = build_db(t / "raw.sqlite3")
                inject(db, table, col, raw)
                rc, so, se = self.main_captured(t, db)
                if rc == 1:  # stops safely ...
                    self.assert_safe_failure(t, so, se, raw, rc)
                else:  # ... or the value is excluded / not output: then nothing may carry it either
                    self.assertEqual(rc, 0)
                    for p in t.rglob("*"):
                        if p.is_file() and p.suffix != ".sqlite3":
                            for form in leak_forms(raw):
                                self.assertNotIn(form, p.read_bytes(), str(p))
                    for form in leak_forms(raw):
                        self.assertNotIn(form, so + se)

    def test_category_collision_detail_with_invalid_utf8_label(self):
        # SPEC-ADD-01 path: the collision detail JSON itself carries the invalid label -> decode stop, no leak
        with tempfile.TemporaryDirectory(prefix="an_r05_c_") as t:
            t = Path(t)
            db = build_db(t / "raw.sqlite3", translation=[("cat_a", "Cat A"), ("cat_b", "Cat B")])
            with contextlib.closing(sqlite3.connect(db)) as con, con:
                con.execute("UPDATE raw_category_translation SET product_category_name_english=CAST(? AS TEXT)",
                            (sqlite3.Binary(POSITIONS["suffix"]),))
            rc, so, se = self.main_captured(t, db)
            payload = self.assert_safe_failure(t, so, se, POSITIONS["suffix"], rc, {"AN-E-SQLITE-DECODE"})
            self.assertIn("01_integrity", payload["error"])

    def test_sqlite_error_message_withheld(self):
        texts, hashes = run.load_sql(run.ANALYTICS_SQL_DIR)
        texts = dict(texts)
        texts["11_status"] = f"SELECT * FROM {CANARY.decode()}"  # SQLite message would echo the canary
        with tempfile.TemporaryDirectory(prefix="an_r05_s_") as t, \
                mock.patch.object(run, "load_sql", return_value=(texts, hashes)):
            t = Path(t)
            rc, so, se = self.main_captured(t, build_db(t / "raw.sqlite3"))
            payload = self.assert_safe_failure(t, so, se, CANARY, rc, {"AN-E-SQLITE"})
            self.assertIn("OperationalError", payload["error"])
            self.assertIn("11_status", payload["error"])
            self.assertIn("SQLITE_ERROR", payload["error"])

    def test_unexpected_exception_message_withheld_but_failure_kept(self):
        for exc in (ValueError(f"invalid literal: {CANARY.decode()}"),
                    AssertionError(f"KPI-10 mismatch at state={CANARY.decode()}"), KeyError(CANARY.decode())):
            with self.subTest(exc=type(exc).__name__), tempfile.TemporaryDirectory(prefix="an_r05_u_") as t, \
                    mock.patch.object(kpi, "build", side_effect=exc):
                t = Path(t)
                rc, so, se = self.main_captured(t, build_db(t / "raw.sqlite3"))
                payload = self.assert_safe_failure(t, so, se, CANARY, rc, {"AN-E-UNEXPECTED"})
                self.assertIn(type(exc).__name__, payload["error"])  # the real failure is still identified

    def test_render_duplicate_key_stop_without_key_values(self):
        rows = [kpi.row("KPI-08", "DELIVERED", "category", CANARY.decode(), "items", "count", "A", "1")] * 2
        with self.assertRaises(run.AnalyticsError) as cm:
            run.render_csv(kpi.KPI_COLUMNS, rows, ("kpi_id", "scope", "dim_name", "dim_key", "measure"), "t.csv")
        self.assertIn("duplicate key in t.csv", str(cm.exception))
        self.assertNotIn(CANARY.decode(), str(cm.exception))

    def test_spec_stop_messages_and_codes_unchanged(self):
        with tempfile.TemporaryDirectory(prefix="an_r05_k_") as t:
            t = Path(t)
            db = build_db(t / "raw.sqlite3", products=PRODUCTS + [("p9", "Cat A")],
                          items=ITEMS + [("o8", "2", "p9", "1.00", "0.10")])
            rc, so, se = self.main_captured(t, db)
            payload = self.assert_safe_failure(t, so, se, CANARY, rc, {"AN-E-STOP"})
            self.assertIn("category dim_key collision: 1", payload["error"])
            self.assertIn('["Cat A", "Cat A"]', payload["error"])  # approved ADD-01 traceable evidence kept


class TestSuccessUnaffected(R05Base):
    def test_success_run_and_prior_batch_untouched(self):
        with tempfile.TemporaryDirectory(prefix="an_r05_ok_") as t:
            t = Path(t)
            good = build_db(t / "good.sqlite3")
            self.assertEqual(run.main(["--db", str(good), "--out-root", str(t / "out"),
                                       "--evidence-dir", str(t / "ev")]), 0)
            (prior,) = list((t / "out").iterdir())
            snap = {p.name: p.read_bytes() for p in prior.iterdir()}
            self.assertEqual(snap, run.compute(good)["files"])
            ok_ev = json.loads(next((t / "ev" / "runs").glob("analytics_*.json")).read_text(encoding="utf-8"))
            self.assertEqual(ok_ev["status"], "PASS")
            self.assertNotIn("error_code", ok_ev)
            bad = build_db(t / "bad.sqlite3")
            inject(bad, "raw_orders", "order_status", POSITIONS["suffix"])
            se = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(se):
                rc = run.main(["--db", str(bad), "--out-root", str(t / "out"), "--evidence-dir", str(t / "ev")])
            self.assertEqual(rc, 1)
            self.assertEqual(list((t / "out").iterdir()), [prior])  # no new batch directory
            self.assertEqual({p.name: p.read_bytes() for p in prior.iterdir()}, snap)  # prior batch unchanged
            self.assertEqual(len(list((t / "ev" / "runs").glob("analytics_*.json"))), 2)

    def test_error_codes_are_fixed_and_documented(self):
        self.assertEqual(set(run.ERROR_CODES), CODES)
        for code, meaning in run.ERROR_CODES.items():
            self.assertRegex(code, r"^AN-E-[A-Z-]+$")
            self.assertTrue(meaning)


if __name__ == "__main__":
    unittest.main()
