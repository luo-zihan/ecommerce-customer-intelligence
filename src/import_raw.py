"""B02-04-03: Reproducible import of the 9 Olist CSVs into data/raw/olist_raw.sqlite3.

Rules: every column stored as TEXT exactly as in CSV (empty string kept as ''),
no primary keys, no INSERT OR IGNORE / REPLACE / DISTINCT, parameterised batched
inserts inside one transaction, header + field-count validation, source hashes
checked before and after, build into a per-run candidate file and publish only on
success. Never overwrites an existing target database.

Repairs (B02-04-REPAIR):
  IQA-F01  evidence is written per run to evidence/runs/import_raw_<run_id>.json
           with exclusive create; existing evidence is never overwritten.
  IQA-F03  the whole candidate lifecycle (build, re-hash, verify, publish) is
           guarded; on any failure the connection is closed and only this run's
           candidate (+ -journal/-wal/-shm) is removed; residue is reported.
           Publishing uses os.link (fails if target exists), never overwrite.

Exit codes: 0 PASS · 1 FAILED · 2 REFUSED (target exists) · 3 evidence not saved · 4 otherwise PASS, evidence saved but temp residue left
(the import/publish status is still reported separately on stdout).

Usage:  python src/import_raw.py [--data-dir PATH]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (EVIDENCE_DIR, EXPECTED_TOTAL_COLUMNS, EXPECTED_TOTAL_ROWS,  # noqa: E402
                    RAW_DB_PATH, RAW_TABLES, EvidenceWriteError, csv_dir, hash_sources,
                    new_run_id, resolve_data_dir, write_evidence)

BATCH = 50_000
csv.field_size_limit(10 * 1024 * 1024)
CANDIDATE_SUFFIXES = ("", "-journal", "-wal", "-shm")


class VerificationError(RuntimeError):
    pass


def import_table(con: sqlite3.Connection, table: str, path: Path, cols: list[str]) -> int:
    con.execute(f'CREATE TABLE "{table}" (' + ", ".join(f'"{c}" TEXT' for c in cols) + ")")
    sql = f'INSERT INTO "{table}" VALUES (' + ",".join("?" * len(cols)) + ")"
    n = 0
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if header != cols:
            raise ValueError(f"{table}: header mismatch {header} != {cols}")
        batch = []
        for row in reader:
            if len(row) != len(cols):
                raise ValueError(f"{table}: line {reader.line_num} has {len(row)} fields, expected {len(cols)}")
            batch.append(row)
            if len(batch) >= BATCH:
                con.executemany(sql, batch)
                n += len(batch)
                batch.clear()
        if batch:
            con.executemany(sql, batch)
            n += len(batch)
    return n


def integrity_check(con: sqlite3.Connection) -> list[str]:
    return [r[0] for r in con.execute("PRAGMA integrity_check").fetchall()]


def _unlink(path: Path) -> None:
    path.unlink()


def cleanup_candidate(candidate: Path) -> dict:
    """Remove only this run's candidate and its side files. Reports residue."""
    removed, residual = [], []
    for suffix in CANDIDATE_SUFFIXES:
        p = Path(str(candidate) + suffix)
        if not p.exists():
            continue
        try:
            _unlink(p)
            removed.append(p.name)
        except OSError as e:
            residual.append({"path": str(p), "error": f"{type(e).__name__}: {e}"})
    return {"status": "FAILED" if residual else "CLEANED", "removed": removed, "residual": residual}


def build_and_publish(report: dict, data_dir: Path, target: Path, run_id: str) -> int:
    if target.exists():
        report["status"] = "REFUSED"
        report["error"] = "target database already exists; refusing to overwrite"
        return 2

    report["hash_before"] = hash_sources(data_dir)
    if not report["hash_before"]["all_match"]:
        report["status"] = "FAILED"
        report["error"] = "source hash mismatch before import"
        return 1

    candidate = target.with_name(f"{target.name}.candidate-{run_id}")
    report["candidate"] = str(candidate)
    if any(Path(str(candidate) + s).exists() for s in CANDIDATE_SUFFIXES):
        report["status"] = "FAILED"
        report["error"] = "candidate path collision; not touching existing file"
        return 1
    tables: dict = {}
    report["tables"] = tables
    con = None
    published = False
    try:
        con = sqlite3.connect(candidate, isolation_level=None)
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("BEGIN")
        for table, (fname, cols, expected) in RAW_TABLES.items():
            n = import_table(con, table, csv_dir(data_dir) / fname, cols)
            tables[table] = {"source_file": fname, "expected_rows": expected, "imported_rows": n,
                             "columns": len(cols)}
        con.execute("COMMIT")
        for table, t in tables.items():
            t["db_rows"] = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            t["db_columns"] = len(con.execute(f'PRAGMA table_info("{table}")').fetchall())
            t["status"] = "PASS" if (t["db_rows"] == t["imported_rows"] == t["expected_rows"]
                                     and t["db_columns"] == t["columns"]) else "FAIL"
        report["integrity_check"] = integrity_check(con)
        con.close()
        con = None
        report["total_rows"] = sum(t["db_rows"] for t in tables.values())
        report["total_columns"] = sum(t["db_columns"] for t in tables.values())
        report["hash_after"] = hash_sources(data_dir)
        checks = {
            "tables": all(t["status"] == "PASS" for t in tables.values()),
            "total_rows": report["total_rows"] == EXPECTED_TOTAL_ROWS,
            "total_columns": report["total_columns"] == EXPECTED_TOTAL_COLUMNS,
            "integrity_check": report["integrity_check"] == ["ok"],
            "hash_after": bool(report["hash_after"].get("all_match")),
        }
        report["checks"] = checks
        if not all(checks.values()):
            raise VerificationError("post-import verification failed: "
                                    + ", ".join(k for k, v in checks.items() if not v))
        try:
            os.link(candidate, target)  # atomic, fails if target exists -> never overwrites
        except FileExistsError:
            report["status"] = "REFUSED"
            report["error"] = "target appeared before publish; not overwritten"
            return 2
        published = True
        report["published"] = True
        report["db_bytes"] = target.stat().st_size
        report["status"] = "PASS"
        return 0
    except Exception as e:
        report["status"] = "FAILED"
        report["error"] = f"{type(e).__name__}: {e}"
        return 1
    finally:
        if con is not None:
            try:
                con.close()
            except Exception as e:  # keep original error
                report["close_error"] = f"{type(e).__name__}: {e}"
        # After a successful publish the target is a hard link; removing the candidate name is safe.
        report["cleanup"] = cleanup_candidate(candidate)
        report.setdefault("published", published)
        if report["cleanup"]["status"] != "CLEANED" and report.get("status") == "PASS":
            report["status"] = "PASS_WITH_RESIDUE"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir")
    args = ap.parse_args(argv)
    run_id = new_run_id()
    t0 = time.time()
    report: dict = {"operation": "import_raw", "work_package": "B02-04-03", "run_id": run_id,
                    "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "target": str(RAW_DB_PATH), "status": "FAILED", "published": False}
    try:
        data_dir = resolve_data_dir(args.data_dir)
        report["data_dir"] = str(data_dir)
        rc = build_and_publish(report, data_dir, RAW_DB_PATH, run_id)
    except BaseException as e:  # e.g. config error, hash_before failure
        report["status"] = "FAILED"
        report["error"] = f"{type(e).__name__}: {e}"
        rc = 1
    report["elapsed_seconds"] = round(time.time() - t0, 2)
    report["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    if report["status"] == "PASS_WITH_RESIDUE":
        rc = 1
    try:
        ev = write_evidence(EVIDENCE_DIR, "import_raw", run_id, report)
        report["evidence_path"] = str(ev.path)
        report["evidence_temp_cleanup"] = ev.temp_cleanup
        if ev.fully_clean:
            report["evidence_status"] = "SAVED"
        else:  # evidence published and valid, but this run's temp name could not be removed
            report["evidence_status"] = "SAVED_TEMP_RESIDUE"
            if rc == 0:
                rc = 4
    except EvidenceWriteError as e:
        report["evidence_status"] = "FAILED"
        report["evidence_error"] = str(e)
        report["evidence_temp_cleanup"] = e.temp_cleanup
        rc = 3  # never a full-success code without saved evidence
    summary = {k: v for k, v in report.items() if k not in ("hash_before", "hash_after", "tables")}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main())
