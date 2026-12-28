"""B02-04-R08/R09: atomic evidence publication regression tests (IQA2-F01-G).

Fault injection is real: the writer's actual open('x') file object is wrapped so that
the first 23 characters are really written and flushed before the OSError is raised.
All files live in an isolated temp directory under reports/ (git-ignored).

Run:  python -B -m unittest discover -s tests -v
"""
from __future__ import annotations

import builtins
import hashlib
import json
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import common  # noqa: E402
from test_repair_regression import Isolated  # noqa: E402

_real_open = builtins.open
PAYLOAD = {"run_id": "R1", "operation": "unit", "status": "PASS", "n": 1, "text": "ção"}


def sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class _Faulty:
    """Wraps the real file object returned by open(..., 'x')."""

    def __init__(self, f, mode):
        self.f, self.mode = f, mode

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.f.close()
        return False

    def write(self, text):
        if self.mode == "partial":       # real partial write + flush, then crash
            self.f.write(text[:23])
            self.f.flush()
            raise OSError("simulated disk error after partial write (23 chars flushed)")
        if self.mode == "truncate":      # silent truncation, no exception: verification must catch it
            return self.f.write(text[:23])
        return self.f.write(text)

    def flush(self):
        if self.mode == "flush":
            raise OSError("simulated flush failure")
        return self.f.flush()

    def __getattr__(self, name):
        return getattr(self.f, name)


def faulty_open(mode):
    def _open(path, m="r", *a, **k):
        f = _real_open(path, m, *a, **k)
        return _Faulty(f, mode) if "x" in m else f
    return _open


class AtomicBase(Isolated):
    @property
    def runs(self):
        return self.ev / "runs"

    def official(self):
        return sorted(self.runs.glob("*.json")) if self.runs.exists() else []

    def temps(self):
        return sorted(self.runs.glob(common.TEMP_PREFIX + "*")) if self.runs.exists() else []

    def write(self, payload=PAYLOAD, run_id="R1", op="unit"):
        return common.write_evidence(self.ev, op, run_id, payload)

    def assert_nothing_published(self, err):
        self.assertEqual(self.official(), [])
        self.assertEqual(self.temps(), [])
        self.assertEqual(err.temp_cleanup["status"], "CLEANED")


class TestAtomicEvidence(AtomicBase):
    def test_AT01_normal_write_parses(self):
        res = self.write()
        self.assertTrue(res.fully_clean)
        self.assertEqual(json.loads(res.path.read_text(encoding="utf-8")), PAYLOAD)
        self.assertEqual(self.temps(), [])
        rc, rep = self.run_validate(self.make_empty_raw_db())
        self.assertEqual((rc, rep["evidence_status"]), (0, "SAVED"))
        self.assertEqual(json.loads(Path(rep["evidence_path"]).read_text(encoding="utf-8"))["run_id"], rep["run_id"])

    def test_AT02_partial_write_then_oserror(self):
        with mock.patch("common.open", faulty_open("partial"), create=True):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
        self.assertIn("simulated disk error", str(cm.exception))
        self.assertIsInstance(cm.exception.__cause__, OSError)
        self.assert_nothing_published(cm.exception)

    def test_AT03_import_main_partial_write(self):
        with mock.patch("common.open", faulty_open("partial"), create=True):
            rc, rep = self.run_import()
        self.assertEqual(rc, 3)
        self.assertEqual(rep["evidence_status"], "FAILED")
        self.assertTrue(rep["published"])  # DB publish status reported separately
        self.assertIn("simulated disk error", rep["evidence_error"])
        self.assertEqual(rep["evidence_temp_cleanup"]["status"], "CLEANED")
        self.assertEqual(self.official(), [])
        self.assertEqual(self.temps(), [])
        self.assert_sentinels_intact()

    def test_AT04_validate_main_partial_write(self):
        with mock.patch("common.open", faulty_open("partial"), create=True):
            rc, rep = self.run_validate(self.make_empty_raw_db())
        self.assertEqual(rc, 3)
        self.assertEqual(rep["evidence_status"], "FAILED")
        self.assertIn("simulated disk error", rep["evidence_error"])
        self.assertEqual(self.official(), [])
        self.assertEqual(self.temps(), [])
        self.assert_sentinels_intact()

    def test_AT05_collision_keeps_existing(self):
        self.runs.mkdir()
        existing = self.runs / "unit_R1.json"
        existing.write_text('{"existing": true}', encoding="utf-8")
        h = sha(existing)
        with self.assertRaises(common.EvidenceWriteError) as cm:
            self.write()
        self.assertIn("collision", str(cm.exception))
        self.assertEqual(sha(existing), h)
        self.assertEqual(self.temps(), [])
        # via CLI
        pre = self.runs / "validate_raw_FIXED.json"
        pre.write_text("PRE", encoding="utf-8")
        hp = sha(pre)
        rc, rep = self.run_validate(self.make_empty_raw_db(), {"new_run_id": lambda: "FIXED"})
        self.assertEqual(rc, 3)
        self.assertEqual(sha(pre), hp)
        self.assertEqual(self.temps(), [])

    def test_AT06_two_threads_same_path(self):
        barrier = threading.Barrier(2)
        real_link = common._link

        def synced_link(src, dst):
            barrier.wait(timeout=10)
            return real_link(src, dst)
        results = {}

        def worker(i):
            try:
                results[i] = ("ok", self.write({**PAYLOAD, "writer": i}))
            except common.EvidenceWriteError as e:
                results[i] = ("err", e)
        with mock.patch.object(common, "_link", synced_link):
            ts = [threading.Thread(target=worker, args=(i,)) for i in (1, 2)]
            for t in ts:
                t.start()
            for t in ts:
                t.join(20)
        oks = [i for i, r in results.items() if r[0] == "ok"]
        errs = [r[1] for r in results.values() if r[0] == "err"]
        self.assertEqual(len(oks), 1, results)
        self.assertEqual(len(errs), 1)
        self.assertIn("collision", str(errs[0]))
        data = json.loads((self.runs / "unit_R1.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {**PAYLOAD, "writer": oks[0]})
        self.assertEqual(len(self.official()), 1)
        self.assertEqual(self.temps(), [])

    def test_AT07_flush_or_fsync_failure(self):
        with mock.patch("common.open", faulty_open("flush"), create=True):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
        self.assertIn("flush", str(cm.exception))
        self.assert_nothing_published(cm.exception)

        def bad_fsync(fd):
            raise OSError("simulated fsync failure")
        with mock.patch.object(common, "_fsync", bad_fsync):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
        self.assertIn("fsync", str(cm.exception))
        self.assert_nothing_published(cm.exception)

    def test_AT08_verification_failure(self):
        # silent truncation (no exception): real re-parse must reject it
        with mock.patch("common.open", faulty_open("truncate"), create=True):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
        self.assertIn("JSONDecodeError", str(cm.exception))
        self.assert_nothing_published(cm.exception)
        # missing required field
        with self.assertRaises(common.EvidenceWriteError) as cm:
            self.write({"operation": "unit", "status": "PASS"})
        self.assertIn("required", str(cm.exception))
        self.assert_nothing_published(cm.exception)

    def test_AT09_publish_failure_keeps_existing(self):
        self.runs.mkdir()
        other = self.runs / "unit_OTHER.json"
        other.write_text('{"other": 1}', encoding="utf-8")
        h = sha(other)

        def bad_link(src, dst):
            raise OSError("simulated link failure")
        with mock.patch.object(common, "_link", bad_link):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
        self.assertIn("link failure", str(cm.exception))
        self.assertFalse((self.runs / "unit_R1.json").exists())
        self.assertEqual(sha(other), h)
        self.assertEqual(self.temps(), [])

    def test_AT10_temp_cleanup_failure_after_failed_write(self):
        def deny(p):
            raise PermissionError("simulated: cannot delete temp")
        with mock.patch("common.open", faulty_open("partial"), create=True), \
                mock.patch.object(common, "_unlink", deny):
            with self.assertRaises(common.EvidenceWriteError) as cm:
                self.write()
            rc, rep = self.run_validate(self.make_empty_raw_db())
        tc = cm.exception.temp_cleanup
        self.assertEqual(tc["status"], "FAILED")
        self.assertTrue(Path(tc["residual"][0]["path"]).exists())
        self.assertIn("PermissionError", tc["residual"][0]["error"])
        self.assertIn("simulated disk error", str(cm.exception))  # original error kept
        self.assertEqual(self.official(), [])
        self.assertEqual(rc, 3)
        self.assertEqual(rep["evidence_temp_cleanup"]["status"], "FAILED")

    def test_AT11_published_but_temp_cleanup_failed(self):
        def deny(p):
            raise PermissionError("simulated: cannot delete temp")
        with mock.patch.object(common, "_unlink", deny):
            res = self.write()
            rc, rep = self.run_validate(self.make_empty_raw_db())
        self.assertFalse(res.fully_clean)
        self.assertEqual(json.loads(res.path.read_text(encoding="utf-8")), PAYLOAD)
        self.assertEqual(rc, 4)
        self.assertEqual(rep["status"], "PASS")
        self.assertEqual(rep["evidence_status"], "SAVED_TEMP_RESIDUE")
        self.assertEqual(json.loads(Path(rep["evidence_path"]).read_text(encoding="utf-8"))["run_id"], rep["run_id"])
        self.assertEqual(len(self.official()), 2)  # residual temp names never match *.json

    def test_AT12_retry_same_run_id_after_failure(self):
        with mock.patch("common.open", faulty_open("partial"), create=True):
            with self.assertRaises(common.EvidenceWriteError):
                self.write()
        res = self.write()
        self.assertEqual(json.loads(res.path.read_text(encoding="utf-8")), PAYLOAD)
        self.assertEqual(self.temps(), [])

    def test_AT13_other_runs_temp_sentinels_untouched(self):
        self.runs.mkdir()
        s1 = self.runs / f"{common.TEMP_PREFIX}unit_OTHER-abc{common.TEMP_SUFFIX}"
        s2 = self.runs / f"{common.TEMP_PREFIX}unit_R1-foreign{common.TEMP_SUFFIX}"  # same run id, other writer
        for s in (s1, s2):
            s.write_text("SENTINEL", encoding="utf-8")
        with mock.patch("common.open", faulty_open("partial"), create=True):
            with self.assertRaises(common.EvidenceWriteError):
                self.write()
        self.write()
        self.assertEqual(sorted(self.temps()), sorted([s1, s2]))
        for s in (s1, s2):
            self.assertEqual(s.read_text(encoding="utf-8"), "SENTINEL")


if __name__ == "__main__":
    unittest.main()
