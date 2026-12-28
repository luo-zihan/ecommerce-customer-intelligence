"""Olist P0 project analysis: selection and display rules (DA-P01-SPEC-UI-001 §2.2, §11.3).

Every value comes from the verified P0 CSVs as text; nothing here recomputes a KPI. The only
arithmetic allowed is an exact Decimal subtotal of class-A (additive) values over a filtered
subset, which is labelled as such. N / R / S classes never get a subset total (N/A).
"""
from __future__ import annotations

from decimal import Decimal

import pandas as pd

NA = "N/A"
ADDITIVE_CLASS = "A"

MEASURE_LABELS = {
    "orders": "訂單數", "share": "占比", "gmv": "GMV（商品交易額）", "aov": "客單價",
    "items": "商品件數", "gmv_share": "GMV 占比", "orders_containing": "含此類別的訂單數",
    "customers": "不重複顧客數", "days_mean": "平均配送日數", "days_p50": "配送日數 P50",
    "days_p90": "配送日數 P90", "on_time_rate": "準時率", "score_mean": "平均評分",
    "low_score_rate": "低分訂單率", "freight": "運費", "payment": "付款紀錄金額",
    "price": "商品價格", "price_plus_freight": "價格＋運費",
    "payment_minus_price_plus_freight": "付款 −（價格＋運費）",
}

FLAG_LABELS = {
    "BOUNDARY": "邊界月份", "PARTIAL": "部分月份", "IN_TRANSIT_RISK": "期末在途風險",
    "LOW_N": "小樣本(<30)", "ZERO_DEN": "零分母", "MISSING": "無資料", "NUM_ROUNDED": "分子為顯示值",
    "TRANSLATION_MISSING": "無英文翻譯", "FULL": "完整月份",
}


def fmt(value: str) -> str:
    """Display a CSV value exactly (thousands separators only); empty -> N/A."""
    if value is None or value == "":
        return NA
    d = Decimal(value)
    places = len(value.split(".")[1]) if "." in value else 0
    return f"{d:,.{places}f}"


def num(value: str):
    """Plot value: empty -> None (gap, never 0)."""
    return None if value in ("", None) else float(Decimal(value))


def flags_text(flags: str) -> str:
    return "、".join(FLAG_LABELS.get(f, f) for f in flags.split("|") if f) if flags else ""


def rows(df: pd.DataFrame, kpi: str | None = None, scope: str | None = None,
         dim: str | None = None, measure: str | None = None) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    for col, v in (("kpi_id", kpi), ("scope", scope), ("dim_name", dim), ("measure", measure)):
        if v is not None:
            m &= df[col] == v
    return df[m]


def one(df: pd.DataFrame, **kw) -> pd.Series | None:
    r = rows(df, **kw)
    if len(r) != 1:
        return None
    return r.iloc[0]


def wide(df: pd.DataFrame, kpi_measures: list[tuple[str, str, str]], dim: str) -> pd.DataFrame:
    """One row per dim_key; columns = measure values (text) + flags (union)."""
    parts = []
    for kpi, scope, measure in kpi_measures:
        r = rows(df, kpi=kpi, scope=scope, dim=dim, measure=measure)[["dim_key", "value", "flags"]]
        r = r.rename(columns={"value": f"{scope}:{measure}", "flags": f"flags:{scope}:{measure}"})
        parts.append(r.set_index("dim_key"))
    out = pd.concat(parts, axis=1).fillna("")
    fcols = [c for c in out.columns if c.startswith("flags:")]
    # Row-level union for table summaries only; charts use the per-measure `flags:<scope>:<measure>`
    # columns, which are kept (IQA-UI-01 F01).
    out["flags"] = out[fcols].apply(
        lambda s: "|".join(sorted({f for v in s for f in v.split("|") if f})), axis=1)
    return out.reset_index().rename(columns={"index": "dim_key"})


def measure_class(df: pd.DataFrame, kpi: str, measure: str) -> str:
    c = rows(df, kpi=kpi, measure=measure)["class"].unique()
    return c[0] if len(c) == 1 else ""


def subset_total(values: pd.Series, klass: str) -> str:
    """Exact subtotal for class A only; any other class -> N/A (spec §11.3)."""
    if klass != ADDITIVE_CLASS:
        return NA
    vals = [v for v in values if v != ""]
    if not vals:
        return NA
    places = max((len(v.split(".")[1]) if "." in v else 0) for v in vals)
    total = sum((Decimal(v) for v in vals), Decimal(0))
    return f"{total:,.{places}f}"
