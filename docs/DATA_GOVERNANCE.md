# Data Governance

## Source
- Dataset: Brazilian E-Commerce Public Dataset by Olist — https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
- Publisher: Olist · License: **CC BY-NC-SA 4.0** (https://creativecommons.org/licenses/by-nc-sa/4.0/)
- Version: candidate **Version 2** (Kaggle indexed page); local version evidence LIMITED; official last-updated date **NOT VERIFIED**.
- ZIP SHA-256: `967E41E04FC306FE604E2A693F488995A8B41E5047418F8A5C8E4ABD6DECA784`; CSV baseline: `<data_dir>/evidence/csv_manifest.csv`.

## Usage rules (CR03, CR08)
- Local non-commercial research and learning only. Commercial use of Olist data: **NOT AUTHORISED** unless separately licensed.
- Raw data is not published or redistributed (project policy). Any job-portfolio publication requires prior review
  (attribution, NC, ShareAlike, no raw review text / row-level data).
- Job-showcase work is kept separate from any commercialisation track.

## Layer isolation (CR02)
| Layer | Location | Git | Content |
|---|---|---|---|
| Source (read-only) | `DA_P01_DATA_DIR` | never | ZIP + CSV |
| Raw | `data/raw/olist_raw.sqlite3` | ignored | verbatim TEXT copy, duplicates kept |
| Staging | `data/staging/` | ignored | typed/standardised (future stage) |
| Analytics | `data/analytics/` | ignored | modelled data (future stage) |
| Public outputs | TBD after review | review required | aggregates only |

## Handling rules
- Source files are hashed before and after each import; mismatch aborts.
- Anomalous records are never auto-fixed or deleted in raw; they are registered in `DATA_QUALITY_REGISTER.md`.
- Raw review text and row-level data are not sent to LLMs or external services; only local aggregates are shared.
- SQLite first (CR04); DuckDB/Parquet out of scope.
