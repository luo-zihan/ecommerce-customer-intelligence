"""AN-T03 read-only P0 analytics runner (DA-P01-SPEC-ANALYTICS-001 V1.0).

    python -B -m src.analytics.run [--db PATH] [--out-root DIR] [--evidence-dir DIR]

* Opens the Raw SQLite with file:...?mode=ro&immutable=1 and PRAGMA query_only=ON (GR-01);
  creates no objects (no TEMP); never touches Staging.
* Runs sql/analytics/00_base.sql + each query file; all aggregation happens in SQL (set-based),
  Python only divides exactly (Fraction), rounds (ROUND_HALF_UP) and formats (§8).
* Writes the 7 P0 CSVs to <out-root>/<run_id>/ (directory must not exist; files exclusive-create)
  and one evidence JSON through src.common.write_evidence (never overwrites).
Standard library only.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import uuid
from pathlib import Path

from src import common
from src.analytics import kpi

SPEC_PATH = common.PROJECT_ROOT / "specs" / "DA-P01-SPEC-ANALYTICS-001.md"
SPEC_ID = "DA-P01-SPEC-ANALYTICS-001"
SPEC_SHA256 = "CBE65B403468A46E994FEB7AE42C0A879339836672477261713E97DEED96BE99"
RAW_SHA256 = "09E0DBFD6E7CB7B9C2C1923A4704295A787B3F3A7A4B81019D7E2CEB6A6BE032"
ANALYTICS_SQL_DIR = common.SQL_DIR / "analytics"
OUT_ROOT = common.PROJECT_ROOT / "data" / "analytics"
BASE_SQL = "00_base"
QUERIES = ["01_integrity", "10_order_dims", "11_status", "12_ref01", "13_month_coverage", "20_category",
           "21_category_review", "30_delivery_days", "31_delivery_ontime", "32_review", "33_exclusions"]
KPI_FILES = ["kpi_overall.csv", "kpi_monthly.csv", "kpi_category.csv", "kpi_state.csv", "kpi_delivery_review.csv"]
OUTPUT_FILES = KPI_FILES + ["exclusion_ledger.csv", "data_dictionary.csv"]


# ---------------------------------------------------------------- error channel (AN1-F04, WP07-R04, GD-1217-26/27)
# Every failure leaves through ONE boundary (safe_error) as a fixed code plus a message built only from text this
# module owns (query names, SQL aliases, exception type names, SQLite error names, counts, hashes, paths and the
# approved SPEC-ADD-01 category labels). Exception text from SQLite or from Python is never copied: it can echo
# Raw values (e.g. "Could not decode to UTF-8 column 'x' with text '...'"). Nothing is replaced or ignored: the run
# still fails (rc 1, FAIL evidence, no output); only the copy of the raw text into stdout/stderr/evidence is withheld.
ERROR_CODES = {
    "AN-E-STOP": "spec stop condition raised by this module (GR-01/02/05, ADD-01, reconciliation)",
    "AN-E-SQLITE-DECODE": "a Raw TEXT value read by a query is not valid UTF-8; value withheld",
    "AN-E-SQLITE": "SQLite error while reading Raw; SQLite message withheld",
    "AN-E-UNEXPECTED": "unexpected exception; message withheld, type and code location kept",
}
_DECODE_MARK = "Could not decode to UTF-8"
_IDENT_RE = re.compile(r"column '([A-Za-z_][A-Za-z0-9_]{0,63})'", re.ASCII)


class AnalyticsError(RuntimeError):
    code = "AN-E-STOP"


class SafeStopError(AnalyticsError):
    """A stop whose message is a fixed, data-free diagnostic (raised in place of a raw library exception)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _sqlite_stop(e: sqlite3.Error, where: str) -> SafeStopError:
    name = type(e).__name__
    if _DECODE_MARK in str(e):  # classification only; the text itself is never copied
        m = _IDENT_RE.search(str(e))  # result alias from our own SQL (status / dim_key / cat_key ...)
        col = f" (result column {m.group(1)})" if m else ""
        return SafeStopError("AN-E-SQLITE-DECODE", f"{name}: Raw TEXT value is not valid UTF-8 in query {where}{col}; "
                                                   "value withheld (GD-1217-26); run stopped, no output (fail-closed)")
    err = getattr(e, "sqlite_errorname", None) or "unknown"
    return SafeStopError("AN-E-SQLITE", f"{name} ({err}) in {where}; SQLite message withheld (may echo Raw values, "
                                        "GD-1217-26); run stopped, no output (fail-closed)")


def safe_error(e: BaseException) -> tuple[str, str]:
    """(fixed code, data-free message) for any exception reaching the CLI boundary."""
    if isinstance(e, AnalyticsError):  # messages composed by this module (see header)
        return getattr(e, "code", "AN-E-STOP"), f"{type(e).__name__}: {e}"
    import traceback
    frames = traceback.extract_tb(e.__traceback__)
    where = f"{Path(frames[-1].filename).name}:{frames[-1].lineno} in {frames[-1].name}" if frames else "unknown"
    if isinstance(e, sqlite3.Error):
        stop = _sqlite_stop(e, where)
        return stop.code, str(stop)
    return "AN-E-UNEXPECTED", (f"{type(e).__name__} at {where}; exception message withheld (may contain data values, "
                               "GD-1217-26); run stopped, no output (fail-closed)")


# ---------------------------------------------------------------- money (GR-05, WP07-R03)
# One exact parser shared by price, freight_value and payment_value, called from SQL before any money arithmetic.
# The WHOLE Python string is matched (re.fullmatch, ASCII digits): SQLite GLOB/length/instr stop at an embedded
# NUL, so '1\x00x' used to pass as '1' (AN1-R02-F03-B). Conversion is integer-only (no REAL, no Decimal context).
MONEY_RE = re.compile(r"[0-9]+(?:\.[0-9]{1,2})?", re.ASCII)
INT64_MAX = 2**63 - 1  # SQLite INTEGER range; beyond it the run stops (GD-1217-23), never REAL


@functools.lru_cache(maxsize=None)
def parse_money(value) -> tuple[bool, int | None]:
    """(GR-05 format ok, exact integer cents or None). Cents is None when the format is invalid, or when the
    value is valid but its cents exceed SQLite INTEGER (int64): the caller must stop, not exclude."""
    if not isinstance(value, str) or MONEY_RE.fullmatch(value) is None:
        return False, None
    whole, _, frac = value.partition(".")
    sig = whole.lstrip("0")  # leading zeros carry no value (and could exceed Python's int() digit limit)
    if len(sig) > 17:  # >= 10**17 units = >= 10**19 cents > INT64_MAX
        return True, None
    cents = int(sig or "0") * 100 + int((frac + "00")[:2])
    return True, (cents if cents <= INT64_MAX else None)


def _money_ok(value) -> int:
    return 1 if parse_money(value)[0] else 0


def _money_cents(value):
    return parse_money(value)[1]


# ---------------------------------------------------------------- database
def connect_ro(db: Path) -> sqlite3.Connection:
    if not db.is_file():
        raise AnalyticsError(f"database not found: {db}")
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    con.execute("PRAGMA query_only=ON")
    if con.execute("PRAGMA query_only").fetchone()[0] != 1:
        raise AnalyticsError("query_only could not be enabled")
    con.create_function("an_money_ok", 1, _money_ok, deterministic=True)
    con.create_function("an_money_cents", 1, _money_cents, deterministic=True)
    return con


def schema_snapshot(con: sqlite3.Connection) -> list:
    return [list(r) for r in con.execute(
        "SELECT type, name, tbl_name, COALESCE(sql, '') FROM sqlite_master ORDER BY type, name")]


def load_sql(sql_dir: Path) -> tuple[dict[str, str], dict[str, str]]:
    texts, hashes = {}, {}
    for name in [BASE_SQL] + QUERIES:
        p = sql_dir / f"{name}.sql"
        texts[name] = p.read_text(encoding="utf-8")
        hashes[f"sql/analytics/{p.name}"] = common.sha256_file(p)
    return texts, hashes


def run_queries(con: sqlite3.Connection, texts: dict[str, str]) -> tuple[dict, dict]:
    res, timing = {}, {}
    for q in QUERIES:
        t0 = time.perf_counter()
        try:
            cur = con.execute(texts[BASE_SQL] + "\n" + texts[q])
            cols = [c[0] for c in cur.description]
            res[q] = [dict(zip(cols, r)) for r in cur.fetchall()]
        except sqlite3.Error as e:
            if not (isinstance(e, sqlite3.OperationalError) and str(e) == "integer overflow"):
                raise _sqlite_stop(e, q) from None  # AN1-F04: raw SQLite text (may echo Raw values) not chained
            # AN1-F03 (WP07-R02): a SUM of exact integer cents beyond SQLite INTEGER (int64) stops the run explicitly
            raise AnalyticsError(f"aggregate beyond exact integer-cent capacity in {q} (SQLite INTEGER int64 SUM: {e}); "
                                 "run stopped, no output (fail-closed)") from e
        timing[q] = round(time.perf_counter() - t0, 3)
        if q == "01_integrity":
            check_integrity(res)  # WP07-R03: stop before any later query aggregates money (AN1-R02-F03-A)
    return res, timing


def check_integrity(res: dict) -> dict:
    """GR-02 / GD-1217-13 stop conditions. Raises AnalyticsError on any violation."""
    i = res["01_integrity"][0]
    problems = []
    if not (i["raw_orders_n"] == i["order_base_n"] == i["order_base_distinct"]):
        problems.append("order_base grain != raw_orders (GR-02)")
    for k in ("dup_customer_id", "dup_product_id", "dup_translation_key"):
        if i[k]:
            problems.append(f"lookup key duplicate: {k}={i[k]} (GR-02, GD-1217-13)")
    if i["category_key_collision"]:
        detail = sorted(json.loads(i["category_key_collision_detail"] or "[]"), key=json.dumps)
        problems.append(f"category dim_key collision: {i['category_key_collision']} (DA-P01-AN-P0-SPEC-ADD-01; "
                        f"[output key, source category]: {json.dumps(detail, ensure_ascii=False)})")
    if i["raw_items_n"] != i["order_base_items_n"]:
        problems.append("item rows lost or inflated by order_base aggregation (GR-02)")
    if i["money_overlong"]:
        problems.append("money value beyond exact integer-cent capacity (GR-05 format valid, cents > SQLite INTEGER "
                        f"int64; GD-1217-23): {i['money_overlong']} (price={i['money_overlong_price']}, "
                        f"freight={i['money_overlong_freight']}, payment={i['money_overlong_payment']})")
    if problems:
        raise AnalyticsError("; ".join(problems))
    return i


def check_derived_money(res: dict) -> None:
    """REF-01 derived amounts (Python exact ints) must stay within the same int64 integer-cent capacity as every
    SQL amount (GD-1217-23, WP07-R03 §5 C); beyond it the run stops instead of publishing."""
    r = res["12_ref01"][0]
    ppf = (r["price_cents"] or 0) + (r["freight_cents"] or 0)
    for name, v in (("price_plus_freight", ppf), ("payment_minus_price_plus_freight", (r["pay_cents"] or 0) - ppf)):
        if not -INT64_MAX - 1 <= v <= INT64_MAX:
            raise AnalyticsError(f"derived money {name} beyond exact integer-cent capacity (SQLite INTEGER int64, "
                                 "GD-1217-23); run stopped, no output (fail-closed)")


# ---------------------------------------------------------------- CSV (§8.2)
def _field(v) -> str:
    s = "" if v is None else str(v)
    if any(c in s for c in ',"\r\n'):
        s = '"' + s.replace('"', '""') + '"'
    return s


def render_csv(columns: list[str], rows: list[dict], key: tuple[str, ...], name: str) -> bytes:
    keyed = sorted(rows, key=lambda r: tuple((r[k] or "").encode("utf-8") for k in key))
    seen, dups = set(), 0
    for r in keyed:
        kv = tuple(r[k] for k in key)
        dups += kv in seen
        seen.add(kv)
    if dups:  # AN1-F04: key values (dimension labels) are not copied into the error channel
        raise AnalyticsError(f"duplicate key in {name}: {dups} duplicate row(s) on {'/'.join(key)}")
    lines = [",".join(columns)] + [",".join(_field(r[c]) for c in columns) for r in keyed]
    return ("\n".join(lines) + "\n").encode("utf-8")


def render_all(built: dict) -> dict[str, bytes]:
    out = {}
    for f in KPI_FILES:
        out[f] = render_csv(kpi.KPI_COLUMNS, built[f], ("kpi_id", "scope", "dim_name", "dim_key", "measure"), f)
    out["exclusion_ledger.csv"] = render_csv(kpi.LEDGER_COLUMNS, built["exclusion_ledger.csv"],
                                             ("kpi_id", "scope", "reason_code"), "exclusion_ledger.csv")
    out["data_dictionary.csv"] = render_csv(kpi.DICT_COLUMNS, built["data_dictionary.csv"],
                                            ("kpi_id", "measure"), "data_dictionary.csv")
    return out


def compute(db: Path, sql_dir: Path = ANALYTICS_SQL_DIR) -> dict:
    """Full read-only computation; returns rendered CSV bytes plus provenance. No writes."""
    texts, sql_hashes = load_sql(sql_dir)
    db_sha_before = common.sha256_file(db)
    con = connect_ro(db)
    try:
        schema_before = schema_snapshot(con)
        t0 = time.perf_counter()
        res, timing = run_queries(con, texts)
        query_seconds = round(time.perf_counter() - t0, 3)
        schema_after = schema_snapshot(con)
    finally:
        con.close()
    db_sha_after = common.sha256_file(db)
    if db_sha_before != db_sha_after:
        raise AnalyticsError("database SHA-256 changed during the run (GR-01)")
    if schema_before != schema_after:
        raise AnalyticsError("sqlite_master changed during the run (AC-A01)")
    integrity = check_integrity(res)
    check_derived_money(res)
    built = kpi.build(res)
    failed = [k for k, v in built["checks"].items() if v.get("ok") is False]
    if failed:
        raise AnalyticsError(f"reconciliation failed: {failed}")
    return {"files": render_all(built), "checks": built["checks"], "integrity": integrity, "sql_sha256": sql_hashes,
            "db_sha256_before": db_sha_before, "db_sha256_after": db_sha_after,
            "schema_objects": len(schema_before), "query_seconds": timing, "query_seconds_total": query_seconds}


# ---------------------------------------------------------------- publication (AN1-F04-B, WP07-R05, GD-1217-30/32)
# A batch becomes visible at <out-root>/<run_id>/ (§8.1) only by ONE atomic directory rename, and only after its
# seven CSVs are written, fsynced and re-verified in a hidden staging directory AND its PASS evidence has been
# published by common.write_evidence (AR-12, called only). Any earlier failure leaves no <run_id> directory.
# The staging name `.tmp-<run_id>-<rand>.partial` follows common.TEMP_PREFIX/TEMP_SUFFIX: it never matches the
# run-id directory pattern, so a residue whose cleanup failed is never a discoverable batch.
STAGE_PREFIX, STAGE_SUFFIX = common.TEMP_PREFIX, common.TEMP_SUFFIX


def make_stage(out_root: Path, run_id: str) -> Path:
    """Create the new hidden staging directory (the caller owns it from here on, also on failure)."""
    out_root.mkdir(parents=True, exist_ok=True)
    stage = out_root / f"{STAGE_PREFIX}{run_id}-{uuid.uuid4().hex}{STAGE_SUFFIX}"
    stage.mkdir(exist_ok=False)
    return stage


def stage_outputs(stage: Path, files: dict[str, bytes]) -> dict:
    """Write the CSVs into the staging directory; fsync and re-verify each. Returns the evidence `outputs`."""
    outputs = {}
    for name in OUTPUT_FILES:
        data = files[name]
        with open(stage / name, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        sha = common.sha256_file(stage / name)
        if sha != hashlib.sha256(data).hexdigest().upper():
            raise AnalyticsError(f"staged output {name} does not re-read as written; not published")
        outputs[name] = {"sha256": sha, "bytes": len(data), "data_rows": data.count(b"\n") - 1}
    if sorted(p.name for p in stage.iterdir()) != sorted(OUTPUT_FILES):
        raise AnalyticsError("staged output set is not exactly the 7 P0 files; not published")
    return outputs


def publish(stage: Path, final: Path) -> None:
    """Atomic same-directory rename. Never replaces an existing directory (§8.1, AC-A16)."""
    if final.exists():
        raise AnalyticsError(f"output directory already exists, not overwritten: {final.name}")
    os.rename(stage, final)  # Windows: fails if final exists; same volume, so atomic


def discard_stage(stage: Path | None) -> str:
    """Best-effort removal of an unpublished staging directory. Failure is reported, never relied upon."""
    if stage is None or not stage.exists():
        return "NONE"
    try:
        shutil.rmtree(stage)
        return "REMOVED"
    except OSError:
        return f"RESIDUE_HIDDEN:{stage.name}"


# ---------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", type=Path, default=common.RAW_DB_PATH)
    ap.add_argument("--out-root", type=Path, default=OUT_ROOT)
    ap.add_argument("--evidence-dir", type=Path, default=common.EVIDENCE_DIR)
    ap.add_argument("--expect-raw-sha256", default=None,
                    help="required Raw SHA-256 (default: the frozen Raw SHA when --db is the formal Raw database)")
    args = ap.parse_args(argv)

    run_id = common.new_run_id()
    started = time.time()
    t0 = time.perf_counter()
    expect_raw = args.expect_raw_sha256
    if expect_raw is None and args.db.resolve() == common.RAW_DB_PATH.resolve():
        expect_raw = RAW_SHA256
    payload: dict = {"run_id": run_id, "operation": "analytics", "status": "FAIL", "spec_id": SPEC_ID,
                     "spec_version": kpi.SPEC_VERSION, "scope": "P0: KPI-01..14, REF-01",
                     "db_path": str(args.db), "started_epoch": round(started, 3)}
    rc = 1
    stage = ev = None
    notes: list[str] = []  # data-free stderr lines about evidence / staging after a failure
    try:
        spec_sha = common.sha256_file(SPEC_PATH)
        payload["spec_sha256"] = spec_sha
        if spec_sha != SPEC_SHA256:
            raise AnalyticsError(f"spec SHA-256 {spec_sha} != frozen {SPEC_SHA256}")
        if expect_raw is not None:
            payload["expected_db_sha256"] = expect_raw
        result = compute(args.db)
        if expect_raw is not None and result["db_sha256_before"] != expect_raw:
            raise AnalyticsError(f"database SHA-256 {result['db_sha256_before']} != expected {expect_raw}")
        out_dir = args.out_root / run_id
        if out_dir.exists():
            raise AnalyticsError(f"output directory already exists, not overwritten: {run_id}")
        stage = make_stage(args.out_root, run_id)
        outputs = stage_outputs(stage, result["files"])  # 1. hidden, fsynced, re-verified
        payload.update({k: result[k] for k in ("sql_sha256", "db_sha256_before", "db_sha256_after", "schema_objects",
                                               "integrity", "checks", "query_seconds", "query_seconds_total")})
        payload.update({"output_dir": str(out_dir), "outputs": outputs, "status": "PASS"})
        payload["elapsed_seconds"] = round(time.perf_counter() - t0, 3)
        ev = common.write_evidence(args.evidence_dir, "analytics", run_id, payload)  # 2. PASS evidence first
        publish(stage, out_dir)  # 3. the batch becomes visible only now
        stage = None
        rc = 0
    except Exception as e:  # the run fails (AN1-F04: fixed code + data-free message only)
        code, msg = safe_error(e)
        staged = discard_stage(stage)
        if staged != "NONE":
            notes.append(f"staging={staged}")
        if ev is None:  # no evidence yet (computation, staging or the PASS evidence itself failed): record FAIL
            for k in ("output_dir", "outputs"):
                payload.pop(k, None)
            payload.update({"status": "FAIL", "error_code": code, "error": msg,
                            "elapsed_seconds": round(time.perf_counter() - t0, 3)})
            try:
                ev = common.write_evidence(args.evidence_dir, "analytics", run_id, payload)
            except Exception as e2:
                notes.append("evidence=NOT_WRITTEN ({1})".format(*safe_error(e2)))
        else:  # PASS evidence exists but publication failed: the batch is NOT visible; record a FAIL evidence
            payload = {"run_id": common.new_run_id(), "operation": "analytics", "status": "FAIL", "spec_id": SPEC_ID,
                       "spec_version": kpi.SPEC_VERSION, "publication_failed_for_run_id": run_id,
                       "error_code": code, "error": msg, "elapsed_seconds": round(time.perf_counter() - t0, 3)}
            try:
                ev = common.write_evidence(args.evidence_dir, "analytics", payload["run_id"], payload)
            except Exception as e2:
                ev = None
                notes.append("failure_evidence=NOT_WRITTEN ({1})".format(*safe_error(e2)))
        payload.setdefault("error_code", code)
        payload.setdefault("error", msg)
        payload["status"] = "FAIL"
    print(f"status={'PASS' if rc == 0 else 'FAIL'} run_id={payload['run_id']} "
          f"evidence={ev.path if ev is not None else 'NOT_WRITTEN'}")
    if rc == 0:
        print(f"output_dir={payload['output_dir']}")
    else:
        print(f"error_code={payload['error_code']} error={payload['error']}", file=sys.stderr)
        for n in notes:
            print(n, file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
