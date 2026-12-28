"""Shared helpers for DA-P01 raw layer: config resolution, schema contract, hashing.

Standard library only. Data directory is resolved (highest priority first):
  1. explicit --data-dir CLI argument
  2. environment variable DA_P01_DATA_DIR
  3. config/data_sources.local.json  (git-ignored, per machine)
  4. config/data_sources.example.json (committed template)
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
RAW_DB_PATH = PROJECT_ROOT / "data" / "raw" / "olist_raw.sqlite3"
EVIDENCE_DIR = PROJECT_ROOT / "evidence"
REPORTS_DIR = PROJECT_ROOT / "reports"
SQL_DIR = PROJECT_ROOT / "sql"

# Schema contract: table -> (source file, ordered original columns, expected row count)
RAW_TABLES: dict[str, tuple[str, list[str], int]] = {
    "raw_customers": ("olist_customers_dataset.csv", [
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state"], 99441),
    "raw_geolocation": ("olist_geolocation_dataset.csv", [
        "geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng",
        "geolocation_city", "geolocation_state"], 1000163),
    "raw_orders": ("olist_orders_dataset.csv", [
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date"], 99441),
    "raw_order_items": ("olist_order_items_dataset.csv", [
        "order_id", "order_item_id", "product_id", "seller_id",
        "shipping_limit_date", "price", "freight_value"], 112650),
    "raw_order_payments": ("olist_order_payments_dataset.csv", [
        "order_id", "payment_sequential", "payment_type",
        "payment_installments", "payment_value"], 103886),
    "raw_order_reviews": ("olist_order_reviews_dataset.csv", [
        "review_id", "order_id", "review_score", "review_comment_title",
        "review_comment_message", "review_creation_date",
        "review_answer_timestamp"], 99224),
    "raw_products": ("olist_products_dataset.csv", [
        "product_id", "product_category_name", "product_name_lenght",
        "product_description_lenght", "product_photos_qty", "product_weight_g",
        "product_length_cm", "product_height_cm", "product_width_cm"], 32951),
    "raw_sellers": ("olist_sellers_dataset.csv", [
        "seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"], 3095),
    "raw_category_translation": ("product_category_name_translation.csv", [
        "product_category_name", "product_category_name_english"], 71),
}
EXPECTED_TOTAL_ROWS = 1550922
EXPECTED_TOTAL_COLUMNS = 52
EXPECTED_ZIP_SHA256 = "967E41E04FC306FE604E2A693F488995A8B41E5047418F8A5C8E4ABD6DECA784"


def new_run_id() -> str:
    """Unique run id: local timestamp + pid + random suffix (IQA-F01)."""
    import uuid
    from datetime import datetime
    return f"{datetime.now().strftime('%Y%m%dT%H%M%S%f')}-p{os.getpid()}-{uuid.uuid4().hex[:8]}"


class EvidenceWriteError(RuntimeError):
    """Evidence was NOT published. `temp_cleanup` describes this call's temp file."""

    def __init__(self, message: str, temp_cleanup: dict | None = None):
        super().__init__(message)
        self.temp_cleanup = temp_cleanup or {"status": "NOT_CREATED", "residual": []}


class EvidenceResult:
    """Evidence WAS published at `path` (complete, verified JSON)."""

    def __init__(self, path: Path, temp_cleanup: dict):
        self.path = path
        self.temp_cleanup = temp_cleanup

    @property
    def fully_clean(self) -> bool:
        return self.temp_cleanup["status"] == "CLEANED"

    def __str__(self) -> str:
        return str(self.path)

    def __fspath__(self) -> str:
        return str(self.path)


EVIDENCE_REQUIRED_FIELDS = ("run_id", "operation", "status")
TEMP_PREFIX = ".tmp-"
TEMP_SUFFIX = ".partial"   # never matches the official '<operation>_<run_id>.json' pattern

# Indirections so tests can inject faults at each step (IQA2-F01-G).
_fsync = os.fsync
_link = os.link


def _unlink(path: Path) -> None:
    path.unlink()


def _verify_evidence(path: Path, payload: dict) -> None:
    """Re-read the closed temp file: must parse, equal the payload and carry required fields."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    expected = json.loads(json.dumps(payload, ensure_ascii=False))
    if data != expected:
        raise ValueError("evidence re-read does not match payload")
    missing = [k for k in EVIDENCE_REQUIRED_FIELDS if not data.get(k)]
    if missing:
        raise ValueError(f"evidence missing required fields: {missing}")


def write_evidence(evidence_dir: Path, operation: str, run_id: str, payload: dict) -> EvidenceResult:
    """Atomically publish one run's evidence as evidence/runs/<operation>_<run_id>.json.

    1. exclusive-create a unique temp file `.tmp-<operation>_<run_id>-<rand>.partial` in the
       same directory (does not match the official *.json listing pattern);
    2. write full JSON, flush, fsync, close;
    3. re-parse and verify content + required fields;
    4. publish with os.link(temp, final) - atomic and fails if final exists (never overwrites);
    5. remove only this call's temp name; report residue explicitly.

    On any failure before publish, the official name is never created; EvidenceWriteError
    carries the original error and this call's temp cleanup status. If publish succeeded but
    temp cleanup failed, an EvidenceResult with temp_cleanup.status == 'FAILED' is returned
    (the official evidence is valid and is never deleted). (IQA-F01, IQA2-F01-G)
    """
    import uuid
    runs = Path(evidence_dir) / "runs"
    final = runs / f"{operation}_{run_id}.json"
    tmp = runs / f"{TEMP_PREFIX}{operation}_{run_id}-{uuid.uuid4().hex}{TEMP_SUFFIX}"
    created = False
    published = False
    error: BaseException | None = None
    message = ""
    try:
        runs.mkdir(parents=True, exist_ok=True)
        with open(tmp, "x", encoding="utf-8") as f:
            created = True
            f.write(json.dumps(payload, indent=2, ensure_ascii=False))
            f.flush()
            _fsync(f.fileno())
        _verify_evidence(tmp, payload)
        try:
            _link(tmp, final)
        except FileExistsError as e:
            error, message = e, f"evidence collision, not overwritten: {final}"
        else:
            published = True
    except Exception as e:  # write / flush / fsync / close / verify / link
        error, message = e, f"evidence write failed before publish: {final}: {type(e).__name__}: {e}"

    cleanup = {"status": "NOT_CREATED", "temp": str(tmp), "residual": []}
    if created and tmp.exists():
        try:
            _unlink(tmp)
            cleanup["status"] = "CLEANED"
        except OSError as ce:
            cleanup["status"] = "FAILED"
            cleanup["residual"].append({"path": str(tmp), "error": f"{type(ce).__name__}: {ce}"})
    elif created:
        cleanup["status"] = "CLEANED"

    if published:
        return EvidenceResult(final, cleanup)
    raise EvidenceWriteError(message, cleanup) from error


def resolve_data_dir(cli_value: str | None = None) -> Path:
    if cli_value:
        return Path(cli_value)
    env = os.environ.get("DA_P01_DATA_DIR")
    if env:
        return Path(env)
    for name in ("data_sources.local.json", "data_sources.example.json"):
        p = CONFIG_DIR / name
        if p.exists():
            cfg = json.loads(p.read_text(encoding="utf-8"))
            if cfg.get("data_dir"):
                return Path(cfg["data_dir"])
    raise SystemExit("Data directory not configured: set DA_P01_DATA_DIR or config/data_sources.local.json")


def csv_dir(data_dir: Path) -> Path:
    return data_dir / "archive"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def load_manifest(data_dir: Path) -> dict[str, str]:
    """Read baseline CSV hashes from <data_dir>/evidence/csv_manifest.csv (read-only)."""
    path = data_dir / "evidence" / "csv_manifest.csv"
    with open(path, encoding="utf-8-sig", newline="") as f:
        return {r["FileName"]: r["CSV_SHA256"].upper() for r in csv.DictReader(f)}


def hash_sources(data_dir: Path) -> dict:
    """Hash ZIP + 9 CSVs and compare to baselines. Returns aggregate-only result."""
    manifest = load_manifest(data_dir)
    out = {"zip": {}, "csv": {}}
    zip_path = data_dir / "archive.zip"
    z = sha256_file(zip_path)
    out["zip"] = {"file": zip_path.name, "sha256": z, "expected": EXPECTED_ZIP_SHA256,
                  "match": z == EXPECTED_ZIP_SHA256}
    for _, (fname, _, _) in RAW_TABLES.items():
        actual = sha256_file(csv_dir(data_dir) / fname)
        out["csv"][fname] = {"sha256": actual, "expected": manifest.get(fname),
                             "match": actual == manifest.get(fname)}
    out["all_match"] = out["zip"]["match"] and all(v["match"] for v in out["csv"].values())
    return out
