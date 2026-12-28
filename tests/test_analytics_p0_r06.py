"""DEV-R06 regression tests (DAY01-WP07-R05) for AN1-F04-B / IQA-R04 AN1-R04-EVIDENCE-PUBLISH (GD-1217-30/32).

A P0 batch may become visible at <out-root>/<run_id>/ (spec §8.1) only when its seven CSVs are complete AND its
PASS evidence (AR-12, AC-A16) has been written. Every injected pre-publication fault must give a non-zero exit, no
discoverable batch, no change to an earlier successful batch, no raw text in any channel, and must not rely on
cleanup succeeding (a residue that cannot be removed keeps a hidden `.tmp-*.partial` name).

"Discoverable batch" is checked two ways: (a) naive - a run-id-named directory holding the seven CSVs;
(b) strict - (a) plus evidence/runs/analytics_<run_id>.json with status PASS. No downstream importer exists in the
project, so none is exercised. Synthetic Raw-shaped SQLite in temporary directories only. Developer self-test,
not independent QA.
"""
from __future__ import annotations

import builtins
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import common
from src.analytics import run
from tests.test_analytics_p0 import build_db

RUN_ID = re.compile(r"^\d{8}T\d{12}-p\d+-[0-9a-f]{8}$")
CANARY = "DEVR06_CANARY_X9P2"
FAULT = OSError(f"synthetic storage fault {CANARY}")


def naive_batches(out: Path) -> list[str]:
    if not out.exists():
        return []
    return sorted(p.name for p in out.iterdir() if p.is_dir() and RUN_ID.match(p.name)
                  and sorted(q.name for q in p.iterdir()) == sorted(run.OUTPUT_FILES))


def evidence(ev: Path) -> dict[str, dict]:
    runs = ev / "runs"
    if not runs.is_dir():
        return {}
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(runs.glob("analytics_*.json"))}


def strict_batches(out: Path, ev: Path) -> list[str]:
    evs = evidence(ev)
    return [b for b in naive_batches(out) if evs.get(f"analytics_{b}.json", {}).get("status") == "PASS"]


def tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()} \
        if root.exists() else {}


class FailingWriteFile:
    """Real file opened for exclusive create whose write() fails (evidence write fault)."""

    def __init__(self, real):
        self._real = real

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._real.close()
        return False

    def write(self, _data):
        raise FAULT

    def __getattr__(self, name):
        return getattr(self._real, name)


class R06Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="an_r06_")
        self.t = Path(self._tmp.name)
        self.db = build_db(self.t / "raw.sqlite3")
        self.out, self.ev = self.t / "out", self.t / "ev"
        self.expected = run.compute(self.db)["files"]

    def tearDown(self):
        self._tmp.cleanup()

    def args(self):
        return ["--db", str(self.db), "--out-root", str(self.out), "--evidence-dir", str(self.ev)]

    def main(self):
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            rc = run.main(self.args())
        return rc, so.getvalue(), se.getvalue()

    def prior_success(self):
        self._n = getattr(self, "_n", 0) + 1  # fresh out-root / evidence dir per sub-case
        self.out, self.ev = self.t / f"out{self._n}", self.t / f"ev{self._n}"
        rc, so, _ = self.main()
        self.assertEqual(rc, 0)
        (prior,) = naive_batches(self.out)
        return prior, tree(self.out / prior), dict(evidence(self.ev))

    def assert_failed_safely(self, rc, so, se, prior=None, residue_ok=False):
        self.assertEqual(rc, 1)
        self.assertTrue(so.startswith("status=FAIL "), so)
        self.assertNotIn("output_dir=", so)
        self.assertRegex(se, r"error_code=AN-E-[A-Z-]+ ")
        allowed = {prior[0]} if prior else set()
        self.assertEqual(set(naive_batches(self.out)), allowed)  # (a) no new run-id directory with the CSVs
        self.assertEqual(set(strict_batches(self.out, self.ev)), allowed)  # (b)
        if self.out.exists():
            for p in self.out.iterdir():  # anything else in out-root is only a hidden staging residue
                if p.name not in allowed:
                    self.assertTrue(residue_ok, f"unexpected entry {p.name}")
                    self.assertTrue(p.name.startswith(".tmp-") and p.name.endswith(".partial"), p.name)
                    self.assertIsNone(RUN_ID.match(p.name))
        if prior:  # the earlier successful batch and its evidence are untouched
            self.assertEqual(tree(self.out / prior[0]), prior[1])
            for name, rec in prior[2].items():
                self.assertEqual(evidence(self.ev)[name], rec)
        superseded = {r.get("publication_failed_for_run_id") for r in evidence(self.ev).values()}
        for rec in evidence(self.ev).values():  # a PASS evidence points at an existing complete batch, or (rename
            if rec["status"] == "PASS" and rec["run_id"] not in superseded:  # failed) is superseded by a FAIL record
                self.assertIn(Path(rec["output_dir"]).name, naive_batches(self.out))
        channels = {"stdout": so, "stderr": se, **{n: json.dumps(r, ensure_ascii=False)
                                                   for n, r in evidence(self.ev).items()}}
        for name, text in channels.items():
            self.assertNotIn(CANARY, text, name)
            self.assertNotIn("Traceback (most recent call last)", text, name)


class TestEvidenceFaults(R06Base):
    def test_evidence_cannot_be_created_cli(self):
        """IQA-R04 counter-example 1 via the formal CLI: evidence/runs is a plain file."""
        self.ev.mkdir()
        (self.ev / "runs").write_bytes(b"not a directory")
        r = subprocess.run([sys.executable, "-B", "-m", "src.analytics.run", *self.args()], cwd=common.PROJECT_ROOT,
                           capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assert_failed_safely(r.returncode, r.stdout, r.stderr)
        self.assertIn("evidence=NOT_WRITTEN", r.stdout + r.stderr)
        self.assertFalse(self.out.exists() and any(self.out.iterdir()))

    def test_evidence_fsync_failure_cli(self):
        """IQA-R04 counter-example 2 via the formal entry with common._fsync failing (as in IQA-R04)."""
        code = ("from unittest import mock; import sys; from src import common; from src.analytics import run\n"
                f"with mock.patch.object(common, '_fsync', side_effect=OSError('flush failed {CANARY}')):\n"
                "    sys.exit(run.main(sys.argv[1:]))")
        r = subprocess.run([sys.executable, "-B", "-c", code, *self.args()], cwd=common.PROJECT_ROOT,
                           capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assert_failed_safely(r.returncode, r.stdout, r.stderr)
        self.assertEqual(evidence(self.ev), {})
        self.assertEqual(list((self.ev / "runs").glob(".tmp-*")), [])

    def test_evidence_write_failure_persistent_and_transient(self):
        real_open = builtins.open
        for transient in (False, True):
            with self.subTest(transient=transient):
                prior = self.prior_success()
                calls = {"n": 0}

                def fake_open(path, mode="r", *a, **k):
                    f = real_open(path, mode, *a, **k)
                    if mode == "x":
                        calls["n"] += 1
                        if not transient or calls["n"] == 1:
                            return FailingWriteFile(f)
                    return f

                with mock.patch.object(common, "open", fake_open, create=True):
                    rc, so, se = self.main()
                self.assert_failed_safely(rc, so, se, prior)
                new = {n: r for n, r in evidence(self.ev).items() if n not in prior[2]}
                if transient:  # the retry records the failure; the batch is still not published
                    (rec,) = new.values()
                    self.assertEqual(rec["status"], "FAIL")
                    self.assertEqual(rec["error_code"], "AN-E-UNEXPECTED")
                    self.assertIn("EvidenceWriteError", rec["error"])
                    self.assertNotIn("output_dir", rec)
                else:
                    self.assertEqual(new, {})
                    self.assertIn("evidence=NOT_WRITTEN", so)

    def test_evidence_fsync_failure_in_process_with_prior_batch(self):
        prior = self.prior_success()
        with mock.patch.object(common, "_fsync", side_effect=FAULT):
            rc, so, se = self.main()
        self.assert_failed_safely(rc, so, se, prior)
        self.assertEqual(set(evidence(self.ev)), set(prior[2]))


class TestOutputAndPublishFaults(R06Base):
    def test_csv_write_and_fsync_failures(self):
        real_open = builtins.open
        for fault in ("write_4th_csv", "fsync_csv"):
            with self.subTest(fault=fault):
                prior = self.prior_success()
                seen = {"n": 0}

                def fake_open(path, mode="r", *a, **k):
                    f = real_open(path, mode, *a, **k)
                    if mode == "xb":
                        seen["n"] += 1
                        if seen["n"] == 4:
                            return FailingWriteFile(f)
                    return f

                patch = (mock.patch.object(run, "open", fake_open, create=True) if fault == "write_4th_csv"
                         else mock.patch.object(run.os, "fsync", side_effect=FAULT))
                with patch:
                    rc, so, se = self.main()
                self.assert_failed_safely(rc, so, se, prior)
                (rec,) = [r for n, r in evidence(self.ev).items() if n not in prior[2]]
                self.assertEqual((rec["status"], rec["error_code"]), ("FAIL", "AN-E-UNEXPECTED"))
                self.assertIn("OSError", rec["error"])
                self.assertFalse({"outputs", "output_dir"} & set(rec))
                self.assertEqual(sorted(p.name for p in self.out.iterdir()), [prior[0]])  # staging removed

    def test_publication_rename_failure(self):
        prior = self.prior_success()
        with mock.patch.object(run.os, "rename", side_effect=FAULT):
            rc, so, se = self.main()
        self.assert_failed_safely(rc, so, se, prior)
        new = [r for n, r in evidence(self.ev).items() if n not in prior[2]]
        self.assertEqual(sorted(r["status"] for r in new), ["FAIL", "PASS"])
        passed = next(r for r in new if r["status"] == "PASS")
        failed = next(r for r in new if r["status"] == "FAIL")
        self.assertEqual(failed["publication_failed_for_run_id"], passed["run_id"])
        self.assertEqual(failed["error_code"], "AN-E-UNEXPECTED")
        self.assertFalse((self.out / passed["run_id"]).exists())  # the PASS record's batch never became visible
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), [prior[0]])

    def test_staging_cleanup_failure_leaves_only_hidden_residue(self):
        for fault in ("evidence_runs_is_file", "rename"):
            with self.subTest(fault=fault):
                prior = self.prior_success()
                ctx = contextlib.ExitStack()
                ctx.enter_context(mock.patch.object(run.shutil, "rmtree", side_effect=FAULT))
                if fault == "rename":
                    ctx.enter_context(mock.patch.object(run.os, "rename", side_effect=FAULT))
                else:
                    held = self.ev / "runs"
                    moved = self.ev / "runs_moved"
                    held.rename(moved)
                    held.write_bytes(b"not a directory")
                with ctx:
                    rc, so, se = self.main()
                self.assertIn("staging=RESIDUE_HIDDEN:.tmp-", se)
                residue = [p for p in self.out.iterdir() if p.name != prior[0]]
                self.assertEqual(len(residue), 1)
                if fault != "rename":
                    held.unlink()
                    moved.rename(held)
                self.assert_failed_safely(rc, so, se, prior, residue_ok=True)
                for p in residue:  # remove for the next sub-case (test cleanup, not product behaviour)
                    import shutil
                    shutil.rmtree(p)


class TestSuccess(R06Base):
    def test_success_publishes_complete_batch_with_pass_evidence(self):
        rcs = [self.main()[0] for _ in range(2)]
        self.assertEqual(rcs, [0, 0])
        batches = strict_batches(self.out, self.ev)
        self.assertEqual(len(batches), 2)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), batches)  # no staging residue
        for b in batches:
            rec = evidence(self.ev)[f"analytics_{b}.json"]
            self.assertEqual(Path(rec["output_dir"]), self.out / b)
            files = tree(self.out / b)
            self.assertEqual(files, self.expected)  # byte-identical, deterministic
            for name, meta in rec["outputs"].items():
                self.assertEqual(meta["sha256"], common.sha256_file(self.out / b / name))
                self.assertEqual(meta["data_rows"], files[name].count(b"\n") - 1)
            self.assertNotIn("error_code", rec)

    def test_compute_failure_still_records_fail_without_output(self):
        db = build_db(self.t / "dup.sqlite3", products=[("p1", "cat_a"), ("p1", "cat_b"), ("p2", "cat_b")])
        so, se = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(so), contextlib.redirect_stderr(se):
            rc = run.main(["--db", str(db), "--out-root", str(self.out), "--evidence-dir", str(self.ev)])
        self.assert_failed_safely(rc, so.getvalue(), se.getvalue())
        self.assertFalse(self.out.exists())
        (rec,) = evidence(self.ev).values()
        self.assertEqual((rec["status"], rec["error_code"]), ("FAIL", "AN-E-STOP"))


if __name__ == "__main__":
    unittest.main()
