"""Generic dataset profiling (V0.2, DA-P01-SPEC-UI-001 §2, §5, §11.5).

Isolated from the Olist project: uploads live only in memory (never written to disk), no Olist KPI
is applied, nothing is exported, and nothing in the data is executed. Excel is read with
openpyxl `data_only=True`: formula cells give their cached value; a formula with no cached value
is shown as missing (never recomputed).
"""
from __future__ import annotations

import io

import pandas as pd

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 200_000
MAX_COLS = 300
MAX_SHEETS = 50

# No export of imported data (spec §5, §11.5; IQA-UI-01 F03): imported tables are rendered with
# the static st.table (the interactive grid has a built-in CSV export and no option to disable it),
# and Plotly charts hide the mode bar (which holds the image export button).
NO_EXPORT = {"displayModeBar": False}


class ImportRejected(Exception):
    """A data-free reason the upload was not accepted."""


def read_csv(data: bytes) -> pd.DataFrame:
    if len(data) > MAX_BYTES:
        raise ImportRejected("檔案超過 50 MB 上限")
    for enc in ("utf-8-sig", "cp950"):
        try:
            df = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False, encoding=enc,
                             nrows=MAX_ROWS + 1)
            break
        except UnicodeDecodeError:
            continue
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as e:
            raise ImportRejected(f"CSV 無法解析（{type(e).__name__}）") from None
    else:
        raise ImportRejected("無法辨識的文字編碼（支援 UTF-8、Big5/CP950）")
    return _limit(df)


def excel_sheets(data: bytes) -> list[str]:
    from openpyxl import load_workbook
    if len(data) > MAX_BYTES:
        raise ImportRejected("檔案超過 50 MB 上限")
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:  # corrupt / unsupported workbook
        raise ImportRejected(f"Excel 無法開啟（{type(e).__name__}）") from None
    names = wb.sheetnames
    wb.close()
    if len(names) > MAX_SHEETS:
        raise ImportRejected(f"工作表超過 {MAX_SHEETS} 個")
    return names


def read_excel(data: bytes, sheet: str) -> pd.DataFrame:
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb[sheet]
        it = ws.iter_rows(values_only=True)
        header = next(it, None)
        if header is None:
            return pd.DataFrame()
        if len(header) > MAX_COLS:
            raise ImportRejected(f"欄位超過 {MAX_COLS} 個")
        names = [str(h) if h not in (None, "") else f"欄{i + 1}" for i, h in enumerate(header)]
        body = []
        for i, r in enumerate(it):
            if i >= MAX_ROWS:
                raise ImportRejected(f"資料列超過 {MAX_ROWS:,} 列")
            body.append(["" if v is None else str(v) for v in r])
    finally:
        wb.close()
    return _limit(pd.DataFrame(body, columns=_dedupe(names)))


def _dedupe(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        seen[n] = seen.get(n, 0) + 1
        out.append(n if seen[n] == 1 else f"{n}.{seen[n] - 1}")
    return out


def _limit(df: pd.DataFrame) -> pd.DataFrame:
    if len(df) > MAX_ROWS:
        raise ImportRejected(f"資料列超過 {MAX_ROWS:,} 列")
    if df.shape[1] > MAX_COLS:
        raise ImportRejected(f"欄位超過 {MAX_COLS} 個")
    return df


def infer_type(s: pd.Series) -> str:
    v = s[s.str.strip() != ""]
    if v.empty:
        return "空白"
    if pd.to_numeric(v, errors="coerce").notna().all():
        return "數值"
    if pd.to_datetime(v, errors="coerce", format="ISO8601").notna().all():
        return "日期時間"
    return "文字"


def profile(df: pd.DataFrame) -> dict:
    missing = (df.apply(lambda c: (c.str.strip() == "").sum())).astype(int)
    columns = pd.DataFrame({
        "欄位": df.columns,
        "型態": [infer_type(df[c]) for c in df.columns],
        "缺值數": missing.values,
        "缺值比例": (missing / len(df)).round(4).values if len(df) else 0.0,
        "不重複值": [df[c].nunique() for c in df.columns],
    })
    return {"rows": len(df), "cols": df.shape[1], "duplicates": int(df.duplicated().sum()),
            "columns": columns}


def numeric_frame(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    return df[cols].apply(lambda c: pd.to_numeric(c.where(c.str.strip() != ""), errors="coerce"))


def describe(df: pd.DataFrame, types: pd.DataFrame) -> pd.DataFrame:
    cols = list(types.loc[types["型態"] == "數值", "欄位"])
    if not cols:
        return pd.DataFrame()
    d = numeric_frame(df, cols).describe().T
    return d.rename(columns={"count": "有效筆數", "mean": "平均", "std": "標準差", "min": "最小",
                             "25%": "Q1", "50%": "中位數", "75%": "Q3", "max": "最大"})


def page():
    import plotly.express as px
    import streamlit as st

    st.subheader("通用資料剖析（V0.2・未驗收資料）")
    st.caption("上傳檔只在記憶體中處理，不寫入磁碟、不傳送到外部服務、不提供下載；"
               "不套用任何 Olist KPI；不執行檔案中的公式或指令（Excel 只讀公式快取值）。上限 50 MB、"
               f"{MAX_ROWS:,} 列、{MAX_COLS} 欄。")
    up = st.file_uploader("上傳 CSV 或 Excel（.xlsx）", type=["csv", "xlsx"], key="upload")
    if up is None:
        st.info("尚未上傳資料。")
        return
    data = up.getvalue()
    try:
        if up.name.lower().endswith(".xlsx"):
            sheet = st.selectbox("工作表", excel_sheets(data))
            df = read_excel(data, sheet)
        else:
            df = read_csv(data)
    except ImportRejected as e:
        st.error(f"未匯入：{e}")
        return
    p = profile(df)
    c = st.columns(3)
    c[0].metric("資料筆數", f"{p['rows']:,}")
    c[1].metric("欄位數", f"{p['cols']:,}")
    c[2].metric("完整列重複筆數", f"{p['duplicates']:,}")
    st.markdown("**資料預覽（前 100 列）**")
    st.table(df.head(100))
    st.markdown("**欄位型態與缺值**")
    st.table(p["columns"])
    st.markdown("**數值欄位描述性統計**")
    d = describe(df, p["columns"])
    if d.empty:
        st.write("沒有數值欄位。")
    else:
        st.table(d)
    st.markdown("**基礎自訂圖表**")
    types = p["columns"].set_index("欄位")["型態"]
    nums = [k for k, v in types.items() if v == "數值"]
    kind = st.selectbox("圖表類型", ["直方圖", "散佈圖", "類別計數長條圖"])
    if kind == "直方圖" and nums:
        x = st.selectbox("數值欄位", nums)
        st.plotly_chart(px.histogram(numeric_frame(df, [x]), x=x), width="stretch", config=NO_EXPORT)
    elif kind == "散佈圖" and len(nums) >= 2:
        x = st.selectbox("X", nums)
        y = st.selectbox("Y", nums, index=1)
        nf = numeric_frame(df, [x, y]) if x != y else numeric_frame(df, [x])
        st.plotly_chart(px.scatter(nf.head(20_000), x=x, y=y), width="stretch", config=NO_EXPORT)
    elif kind == "類別計數長條圖":
        x = st.selectbox("欄位", list(df.columns))
        vc = df[x].replace("", "(空白)").value_counts().head(30).rename_axis(x).reset_index(name="筆數")
        st.plotly_chart(px.bar(vc, x=x, y="筆數"), width="stretch", config=NO_EXPORT)
        st.caption("只顯示前 30 個值。")
    else:
        st.write("此圖表類型需要的數值欄位不足。")
