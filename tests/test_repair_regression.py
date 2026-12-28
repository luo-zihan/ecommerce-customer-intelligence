"""B02-04-REPAIR regression tests for IQA-F01 / F02 / F03.

All fault injection runs on synthetic data inside an isolated temporary directory
under reports/ (git-ignored) or in-memory SQLite. The formal database, source data
and existing evidence are never written. The import/validate *main entry points*
are exercised (module globals redirected to the isolated directory).

Run:  python -B -m unittest discover -s tests -v
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import common  # noqa: E402
import import_raw  # noqa: E402
import validate_raw  # noqa: E402
from test_raw_layer import assert_orphans_match_baseline  # noqa: E402

OK_HASH = {"all_match": True, "zip": {"match": True}, "csv": {}}
BAD_HASH = {"all_match": False, "zip": {"match": True}, "csv": {}}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Isolated(unittest.TestCase):
    """Isolated workspace with a tiny 2-table synthetic source."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory(dir=ROOT / "reports", prefix="repair-isolated-")
        self.td = Path(self._td.name)
        self.ev = self.td / "evidence"
        self.ev.mkdir()
        self.data = self.td / "data"
        (self.data / "archive").mkdir(parents=True)
        self.write_csv("a.csv", "k,v\n1,x\n1,x\n01,\n")   # duplicate row, leading zero, empty string
        self.write_csv("b.csv", "id\n9\n")
        self.tables = {"raw_a": ("a.csv", ["k", "v"], 3), "raw_b": ("b.csv", ["id"], 1)}
        self.target = self.td / "raw" / "olist_raw.sqlite3"
        self.target.parent.mkdir()
        # existing-evidence sentinels (F01): same names as the pre-repair evidence files
        self.s_imp = self.ev / "b02_04_03_import_report.json"
        self.s_val = self.ev / "b02_04_04_validation_results.json"
        self.s_imp.write_text('{"sentinel": "import"}', encoding="utf-8")
        self.s_val.write_text('{"sentinel": "validate"}', encoding="utf-8")
        self.sentinel_hashes = {p: sha(p) for p in (self.s_imp, self.s_val)}

    def tearDown(self):
        self._td.cleanup()

    def write_csv(self, name, text):
        (self.data / "archive" / name).write_text(text, encoding="utf-8")

    def run_import(self, hash_fn=None, extra=None):
        patches = dict(RAW_TABLES=self.tables, EXPECTED_TOTAL_ROWS=4, EXPECTED_TOTAL_COLUMNS=3,
                       EVIDENCE_DIR=self.ev, RAW_DB_PATH=self.target,
                       hash_sources=hash_fn or (lambda d: OK_HASH))
        patches.update(extra or {})
        out = io.StringIO()
        with mock.patch.multiple(import_raw, **patches), contextlib.redirect_stdout(out):
            rc = import_raw.main(["--data-dir", str(self.data)])
        return rc, json.loads(out.getvalue())

    def run_validate(self, db, extra=None):
        out = io.StringIO()
        patches = dict(EVIDENCE_DIR=self.ev, RAW_DB_PATH=db)
        patches.update(extra or {})
        with mock.patch.multiple(validate_raw, **patches), contextlib.redirect_stdout(out):
            rc = validate_raw.main([])
        return rc, json.loads(out.getvalue())

    def make_empty_raw_db(self) -> Path:
        db = self.td / "validate_fixture.sqlite3"
        con = sqlite3.connect(db)
        for t, (_, cols, _) in common.RAW_TABLES.items():
            con.execute(f'CREATE TABLE "{t}" (' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
        con.commit()
        con.close()
        return db

    def candidates(self):
        return sorted(p.name for p in self.target.parent.glob("*.candidate-*"))

    def run_evidence(self, op):
        return sorted((self.ev / "runs").glob(f"{op}_*.json")) if (self.ev / "runs").exists() else []

    def assert_sentinels_intact(self):
        for p, h in self.sentinel_hashes.items():
            self.assertEqual(sha(p), h, f"{p.name} was modified")


# ---------------------------------------------------------------- IQA-F01
class TestF01EvidenceNoOverwrite(Isolated):
    def test_F01_T01_import_keeps_existing_import_evidence(self):
        rc, rep = self.run_import()
        self.assertEqual(rc, 0, rep)
        self.assert_sentinels_intact()
        self.assertEqual(len(self.run_evidence("import_raw")), 1)

    def test_F01_T02_validate_keeps_existing_validation_evidence(self):
        rc, rep = self.run_validate(self.make_empty_raw_db())
        self.assertEqual(rc, 0, rep)
        self.assertEqual(rep["evidence_status"], "SAVED")
        self.assert_sentinels_intact()

    def test_F01_T03_two_runs_produce_distinct_evidence(self):
        db = self.make_empty_raw_db()
        r1 = self.run_validate(db)[1]
        r2 = self.run_validate(db)[1]
        self.assertNotEqual(r1["run_id"], r2["run_id"])
        files = self.run_evidence("validate_raw")
        self.assertEqual(len(files), 2)
        h1 = sha(Path(r1["evidence_path"]))
        self.run_import()
        self.run_import()  # second import is refused (target exists) -> own evidence
        self.assertEqual(sha(Path(r1["evidence_path"])), h1)
        self.assertEqual(len(self.run_evidence("import_raw")), 2)

    def test_F01_T04_refusal_keeps_evidence_and_db(self):
        self.target.write_bytes(b"SENTINEL-DB")
        h_db = sha(self.target)
        rc, rep = self.run_import()
        self.assertEqual(rc, 2)
        self.assertEqual(rep["status"], "REFUSED")
        self.assertEqual(sha(self.target), h_db)
        self.assert_sentinels_intact()
        ev = json.loads(Path(rep["evidence_path"]).read_text(encoding="utf-8"))
        for k in ("run_id", "operation", "status", "started_at", "error"):
            self.assertIn(k, ev)
        self.assertEqual(ev["status"], "REFUSED")

    def test_F01_T05_evidence_collision_is_not_overwritten(self):
        fixed = "FIXED-RUN-ID"
        runs = self.ev / "runs"
        runs.mkdir()
        pre_v = runs / f"validate_raw_{fixed}.json"
        pre_i = runs / f"import_raw_{fixed}.json"
        pre_v.write_text("PRE-V", encoding="utf-8")
        pre_i.write_text("PRE-I", encoding="utf-8")
        rc, rep = self.run_validate(self.make_empty_raw_db(), {"new_run_id": lambda: fixed})
        self.assertEqual(rc, 3)
        self.assertEqual(rep["evidence_status"], "FAILED")
        self.assertIn("collision", rep["evidence_error"])
        self.assertEqual(pre_v.read_text(encoding="utf-8"), "PRE-V")
        rc, rep = self.run_import(extra={"new_run_id": lambda: fixed})
        self.assertEqual(rc, 3)  # import itself succeeded, but no full-success code without evidence
        self.assertTrue(rep["published"])
        self.assertEqual(rep["status"], "PASS")
        self.assertEqual(rep["evidence_status"], "FAILED")
        self.assertEqual(pre_i.read_text(encoding="utf-8"), "PRE-I")
        self.assert_sentinels_intact()

    def test_F01_T05b_evidence_write_oserror(self):
        def boom(*a, **k):
            raise common.EvidenceWriteError("evidence write failed: simulated")
        rc, rep = self.run_validate(self.make_empty_raw_db(), {"write_evidence": boom})
        self.assertEqual(rc, 3)
        self.assertEqual(rep["evidence_status"], "FAILED")


# ---------------------------------------------------------------- IQA-F02
def mem_db():
    con = sqlite3.connect(":memory:")
    for t, (_, cols, _) in common.RAW_TABLES.items():
        con.execute(f'CREATE TABLE "{t}" (' + ",".join(f'"{c}" TEXT' for c in cols) + ")")
    return con


def orphans(con):
    return {r["relation"]: r for r in validate_raw.run_sql_file(con, "C_orphans.sql")}


REL = "orders.customer_id -> customers"


class TestF02NullSafeOrphans(unittest.TestCase):
    def setUp(self):
        self.con = mem_db()

    def tearDown(self):
        self.con.close()

    def ins(self, table, col, values):
        self.con.executemany(f'INSERT INTO "{table}"("{col}") VALUES (?)', [(v,) for v in values])

    def ins_orders(self, cust_ids):
        self.con.executemany("INSERT INTO raw_orders(order_id, customer_id) VALUES (?, ?)",
                             [(f"o{i}", c) for i, c in enumerate(cust_ids)])

    def test_F02_T01_parent_null_child_orphan(self):
        self.ins("raw_customers", "customer_id", ["c1", None])
        self.ins_orders(["c1", "cX"])
        self.assertEqual(orphans(self.con)[REL]["orphan_rows"], 1)

    def test_F02_T02_parent_no_null_child_orphan(self):
        self.ins("raw_customers", "customer_id", ["c1"])
        self.ins_orders(["c1", "cX"])
        self.assertEqual(orphans(self.con)[REL]["orphan_rows"], 1)

    def test_F02_T03_all_valid(self):
        self.ins("raw_customers", "customer_id", ["c1", "c2", None])
        self.ins_orders(["c1", "c2"])
        self.assertEqual(orphans(self.con)[REL]["orphan_rows"], 0)

    def test_F02_T04_missing_child_keys_not_orphans(self):
        self.ins("raw_customers", "customer_id", ["c1"])
        self.ins_orders([None, "", "   ", "\t", "c1", "cX"])
        r = orphans(self.con)[REL]
        self.assertEqual(r["missing_fk_rows"], 4)
        self.assertEqual(r["orphan_rows"], 1)
        self.assertEqual(r["child_rows"], 6)

    def test_F02_T05_empty_parent(self):
        self.ins_orders(["c1", "c2", ""])
        r = orphans(self.con)[REL]
        self.assertEqual(r["orphan_rows"], 2)
        self.assertEqual(r["missing_fk_rows"], 1)

    def test_F02_T06_duplicate_parent_keys(self):
        self.ins("raw_customers", "customer_id", ["c1", "c1", "c1", None, None])
        self.ins_orders(["c1", "c1", "cX"])
        self.assertEqual(orphans(self.con)[REL]["orphan_rows"], 1)

    def test_F02_T06b_all_relations_null_safe(self):
        # every relation: parent contains NULL + one valid key; child has one valid + one orphan
        self.ins("raw_customers", "customer_id", ["p", None])
        self.ins("raw_products", "product_category_name", ["cat", "cat2"])
        self.ins("raw_category_translation", "product_category_name", ["cat", None])
        self.ins("raw_products", "product_id", [None])
        self.ins("raw_sellers", "seller_id", ["p", None])
        self.con.executemany("INSERT INTO raw_orders(order_id, customer_id) VALUES (?,?)",
                             [("p", "p"), (None, "zz")])
        self.con.execute("UPDATE raw_products SET product_id='p' WHERE product_category_name='cat'")
        for t in ("raw_order_payments", "raw_order_reviews"):
            self.ins(t, "order_id", ["p", "zz"])
        self.con.executemany("INSERT INTO raw_order_items(order_id, product_id, seller_id) VALUES (?,?,?)",
                             [("p", "p", "p"), ("zz", "zz", "zz")])
        r = orphans(self.con)
        for k in ("orders.customer_id -> customers", "order_items.order_id -> orders",
                  "order_items.product_id -> products", "order_items.seller_id -> sellers",
                  "order_payments.order_id -> orders", "order_reviews.order_id -> orders",
                  "products.product_category_name -> translation (product rows)",
                  "products.product_category_name -> translation (distinct categories)"):
            self.assertEqual(r[k]["orphan_rows"], 1, k)

    def test_F02_T07_old_false_pass_scenario_now_detected(self):
        """IQA T08 scenario: data matching baseline 13/2/610, plus parent NULL and one core orphan.
        The pre-repair SQL returned 0 core orphans so test_C_orphans passed; now it must fail."""
        con = self.con
        self.ins("raw_category_translation", "product_category_name", ["known", None])
        rows = [("",)] * 610 + [("unk_a",)] * 7 + [("unk_b",)] * 6
        con.executemany("INSERT INTO raw_products(product_category_name) VALUES (?)", rows)
        self.ins("raw_customers", "customer_id", ["c1", None])
        self.ins_orders(["c1", "cX"])
        rows_c = validate_raw.run_sql_file(con, "C_orphans.sql")
        with self.assertRaises(AssertionError):
            assert_orphans_match_baseline(self, rows_c)
        # sanity: without the injected orphan the same assertion passes (fixture is otherwise valid)
        con.execute("DELETE FROM raw_orders WHERE customer_id='cX'")
        assert_orphans_match_baseline(self, validate_raw.run_sql_file(con, "C_orphans.sql"))


@unittest.skipUnless(common.RAW_DB_PATH.exists(), "formal raw DB absent")
class TestF02FormalBaseline(unittest.TestCase):
    def test_F02_T08_formal_data_seven_relations(self):
        con = validate_raw.connect_ro()
        try:
            assert_orphans_match_baseline(self, validate_raw.run_sql_file(con, "C_orphans.sql"))
        finally:
            con.close()


# ---------------------------------------------------------------- IQA-F03
class TestF03CandidateCleanup(Isolated):
    def assert_failed_clean(self, rc, rep, expect_rc=1):
        self.assertEqual(rc, expect_rc, rep)
        self.assertFalse(self.target.exists(), "formal target must not be published")
        self.assertEqual(self.candidates(), [])
        self.assertEqual(rep["cleanup"]["status"], "CLEANED")
        self.assertEqual(rep["evidence_status"], "SAVED")
        self.assertFalse(json.loads(Path(rep["evidence_path"]).read_text(encoding="utf-8"))["published"])

    def test_F03_T01_bad_header(self):
        self.write_csv("b.csv", "WRONG\n9\n")
        rc, rep = self.run_import()
        self.assert_failed_clean(rc, rep)
        self.assertIn("header mismatch", rep["error"])

    def test_F03_T02_short_row(self):
        self.write_csv("b.csv", "id\n9\n")
        self.write_csv("a.csv", "k,v\n1,x\n2\n")
        rc, rep = self.run_import()
        self.assert_failed_clean(rc, rep)
        self.assertIn("fields", rep["error"])

    def test_F03_T03_post_commit_hash_filenotfound(self):
        calls = {"n": 0}

        def hs(_):
            calls["n"] += 1
            if calls["n"] == 2:
                raise FileNotFoundError("simulated: source vanished after commit")
            return OK_HASH
        rc, rep = self.run_import(hs)
        self.assert_failed_clean(rc, rep)
        self.assertIn("FileNotFoundError", rep["error"])
        self.assertEqual(calls["n"], 2)

    def test_F03_T04_post_hash_mismatch(self):
        seq = iter([OK_HASH, BAD_HASH])
        rc, rep = self.run_import(lambda _: next(seq))
        self.assert_failed_clean(rc, rep)
        self.assertIn("hash_after", rep["error"])

    def test_F03_T05_integrity_failure(self):
        rc, rep = self.run_import(extra={"integrity_check": lambda con: ["*** corrupt (simulated)"]})
        self.assert_failed_clean(rc, rep)
        self.assertIn("integrity_check", rep["error"])

    def test_F03_T06_target_appears_before_publish(self):
        calls = {"n": 0}

        def hs(_):
            calls["n"] += 1
            if calls["n"] == 2:
                self.target.write_bytes(b"RACE-SENTINEL")
            return OK_HASH
        rc, rep = self.run_import(hs)
        self.assertEqual(rc, 2, rep)
        self.assertEqual(rep["status"], "REFUSED")
        self.assertEqual(self.target.read_bytes(), b"RACE-SENTINEL")
        self.assertEqual(self.candidates(), [])

    def test_F03_T07_foreign_candidates_untouched(self):
        other = self.target.with_name(self.target.name + ".candidate-OTHER-RUN")
        other_j = Path(str(other) + "-journal")
        other.write_bytes(b"OTHER")
        other_j.write_bytes(b"OTHERJ")
        self.write_csv("b.csv", "WRONG\n9\n")
        self.run_import()
        self.run_import(extra={})  # second failure, same rule
        self.write_csv("b.csv", "id\n9\n")
        rc, _ = self.run_import()  # success path also must not touch others
        self.assertEqual(rc, 0)
        self.assertEqual(other.read_bytes(), b"OTHER")
        self.assertEqual(other_j.read_bytes(), b"OTHERJ")
        self.assertEqual(self.candidates(), sorted([other.name, other_j.name]))

    def test_F03_T08_cleanup_failure_reported(self):
        def deny(p):
            raise PermissionError("simulated: cannot delete")
        self.write_csv("b.csv", "WRONG\n9\n")
        rc, rep = self.run_import(extra={"_unlink": deny})
        self.assertEqual(rc, 1)
        self.assertEqual(rep["status"], "FAILED")
        self.assertIn("header mismatch", rep["error"])  # original error not swallowed
        self.assertEqual(rep["cleanup"]["status"], "FAILED")
        self.assertTrue(rep["cleanup"]["residual"])
        self.assertTrue(all(Path(x["path"]).exists() for x in rep["cleanup"]["residual"]))
        self.assertFalse(self.target.exists())


# ---------------------------------------------------------------- IQA T01-T07 re-run
class TestIQAScenarios(Isolated):
    def test_IQA_T01_refuse_existing_target(self):
        self.target.write_bytes(b"S")
        rc, _ = self.run_import()
        self.assertEqual((rc, self.target.read_bytes()), (2, b"S"))

    def test_IQA_T02_T05_failure_mid_import_not_published(self):
        for bad in ("WRONG\n9\n", "id\n9,extra\n"):
            self.write_csv("b.csv", bad)
            rc, rep = self.run_import()
            self.assertEqual(rc, 1)
            ev = json.loads(Path(rep["evidence_path"]).read_text(encoding="utf-8"))
            self.assertIn("raw_a", ev["tables"])  # first table processed: failure was mid-import
            self.assertNotIn("raw_b", ev["tables"])
            self.assertFalse(self.target.exists())

    def test_IQA_T06_duplicates_leading_zero_empty_preserved(self):
        rc, _ = self.run_import()
        self.assertEqual(rc, 0)
        con = sqlite3.connect(f"file:{self.target.as_posix()}?mode=ro", uri=True)
        rows = con.execute("SELECT k, v FROM raw_a ORDER BY rowid").fetchall()
        con.close()
        self.assertEqual(rows, [("1", "x"), ("1", "x"), ("01", "")])

    def test_IQA_T07_data_dir_reassignment(self):
        with mock.patch.dict("os.environ", {"DA_P01_DATA_DIR": str(self.td / "decoy")}):
            self.assertEqual(common.resolve_data_dir(str(self.data)), self.data)
            self.assertEqual(common.resolve_data_dir(), self.td / "decoy")


if __name__ == "__main__":
    unittest.main()
