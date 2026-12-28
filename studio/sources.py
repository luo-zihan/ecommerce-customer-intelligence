"""Data sources for Data Analytics Studio (DA-P01-SPEC-UI-001 V1.0).

Olist P0 source: the closed, independently accepted P0 run, verified at load time against the
trusted closure baseline (spec §11.2). Files are read once as bytes; the same bytes are hashed
and parsed, so what is displayed is exactly what was verified. Nothing is ever written.

Extension point (documentation only, spec §4): a future SQLite / MySQL source adds a loader
here that returns the same `Source` shape; it must not reuse the Olist P0 trust anchor.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

# Trust anchor: SHA-256 of the archived P0 closure manifest (GD-1217-36/45). Not a KPI value.
CLOSURE_MANIFEST = "reports/DA-P01-ANALYTICS-P0-CLOSURE-BASELINE/MANIFEST.sha256"
CLOSURE_MANIFEST_SHA256 = "BE5F8E8A4D837BAB297982527E4AED6DEEEE97525B7099ED858BDC4AD092DFA5"
P0_RUN_ID = "20261217T155241860977-p13340-4f606883"
P0_RUN_DIR = f"data/analytics/{P0_RUN_ID}"
P0_EVIDENCE = f"evidence/runs/analytics_{P0_RUN_ID}.json"
P0_FILES = (
    "kpi_overall.csv", "kpi_monthly.csv", "kpi_category.csv", "kpi_state.csv",
    "kpi_delivery_review.csv", "exclusion_ledger.csv", "data_dictionary.csv",
)


def project_root() -> Path:
    env = os.environ.get("STUDIO_PROJECT_ROOT")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[1]


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest().upper()


@dataclass
class P0Source:
    ok: bool
    problems: list[str] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    run_id: str = P0_RUN_ID
    label: str = "Olist P0 正式輸出（已獨立驗收）"


def _read(root: Path, rel: str, problems: list[str]) -> bytes | None:
    try:
        return (root / rel).read_bytes()
    except OSError as e:
        problems.append(f"無法讀取 {rel}（{type(e).__name__}）")
        return None


def load_p0(root: Path | None = None) -> P0Source:
    """Verify the trust chain (spec §11.2) and parse the 7 CSVs as text. Fail closed."""
    root = root or project_root()
    problems: list[str] = []
    man = _read(root, CLOSURE_MANIFEST, problems)
    if man is None:
        return P0Source(False, problems)
    if _sha(man) != CLOSURE_MANIFEST_SHA256:
        return P0Source(False, ["結案清冊 SHA-256 與可信基準不符"])
    expected: dict[str, str] = {}
    for line in man.decode("utf-8").splitlines():
        if line.strip():
            sha, _, path = line.partition("  ")
            expected[path.strip()] = sha.strip().upper()

    blobs: dict[str, bytes] = {}
    for rel in [f"{P0_RUN_DIR}/{f}" for f in P0_FILES] + [P0_EVIDENCE]:
        if rel not in expected:
            problems.append(f"{rel} 不在結案清冊中")
            continue
        b = _read(root, rel, problems)
        if b is None:
            continue
        if _sha(b) != expected[rel]:
            problems.append(f"{rel} SHA-256 與結案清冊不符")
            continue
        blobs[rel] = b
    if problems:
        return P0Source(False, problems)

    ev = json.loads(blobs[P0_EVIDENCE].decode("utf-8"))
    if ev.get("status") != "PASS" or ev.get("run_id") != P0_RUN_ID:
        problems.append("P0 evidence 狀態不是 PASS 或 run_id 不符")
    outputs = ev.get("outputs") or {}
    tables: dict[str, pd.DataFrame] = {}
    for f in P0_FILES:
        b = blobs[f"{P0_RUN_DIR}/{f}"]
        if (outputs.get(f) or {}).get("sha256", "").upper() != _sha(b):
            problems.append(f"{f} SHA-256 與 P0 evidence 記錄不符")
            continue
        tables[f] = pd.read_csv(io.BytesIO(b), dtype=str, keep_default_na=False, encoding="utf-8")
    if problems:
        return P0Source(False, problems)
    return P0Source(True, [], tables)
