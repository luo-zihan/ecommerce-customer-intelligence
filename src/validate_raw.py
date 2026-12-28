"""B02-04-04: Run sql/validation/*.sql against the raw DB and compute exact money totals.

Outputs aggregate-only results (no review text, no row-level data) to a new
per-run file evidence/runs/validate_raw_<run_id>.json (exclusive create; existing
evidence is never overwritten - IQA-F01). Read-only on the database.
Exit codes: 0 PASS · 1 FAILED · 3 results computed but evidence not saved · 4 PASS, evidence saved but temp residue left.

Usage:  python src/validate_raw.py
"""
from __future__ import annotations

import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (EVIDENCE_DIR, RAW_DB_PATH, SQL_DIR, EvidenceWriteError,  # noqa: E402
                    new_run_id, write_evidence)


def connect_ro(path: Path | None = None) -> sqlite3.Connection:
    path = Path(path or RAW_DB_PATH)
    if not path.exists():
        raise FileNotFoundError(path)
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def run_sql_file(con: sqlite3.Connection, name: str) -> list[dict]:
    sql = (SQL_DIR / "validation" / name).read_text(encoding="utf-8")
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def dsum(con: sqlite3.Connection, sql: str) -> Decimal:
    """Exact Decimal sum of a TEXT amount column (never via SQLite REAL)."""
    total = Decimal("0")
    for (v,) in con.execute(sql):
        total += Decimal(v)
    return total


def money_totals(con: sqlite3.Connection) -> dict:
    price = dsum(con, "SELECT price FROM raw_order_items WHERE price <> ''")
    freight = dsum(con, "SELECT freight_value FROM raw_order_items WHERE freight_value <> ''")
    payment = dsum(con, "SELECT payment_value FROM raw_order_payments WHERE payment_value <> ''")
    return {
        "items_price_total": str(price),
        "items_freight_total": str(freight),
        "items_price_plus_freight": str(price + freight),
        "payments_total": str(payment),
        "payments_minus_items": str(payment - (price + freight)),
        "_note": "Raw cross-table totals; not revenue, profit or loss.",
    }


def run_all(con: sqlite3.Connection) -> dict:
    out = {}
    for f in sorted((SQL_DIR / "validation").glob("*.sql")):
        out[f.stem] = run_sql_file(con, f.name)
    out["H_money_totals_decimal"] = money_totals(con)
    return out


def main(argv: list[str] | None = None) -> int:
    from datetime import datetime
    run_id = new_run_id()
    report: dict = {"operation": "validate_raw", "work_package": "B02-04-04", "run_id": run_id,
                    "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "database": str(RAW_DB_PATH), "status": "FAILED"}
    rc = 1
    try:
        con = connect_ro()
        try:
            report["results"] = run_all(con)
        finally:
            con.close()
        report["status"] = "PASS"
        rc = 0
    except Exception as e:
        report["error"] = f"{type(e).__name__}: {e}"
    report["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    try:
        ev = write_evidence(EVIDENCE_DIR, "validate_raw", run_id, report)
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
        rc = 3
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return rc


if __name__ == "__main__":
    sys.exit(main())
