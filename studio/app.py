"""Data Analytics Studio V0.1 — Streamlit entry (DA-P01-SPEC-UI-001 V1.0).

Run from the project root:
  python -m streamlit run studio\\app.py --server.address 127.0.0.1
      --server.port 8501 --server.headless true --browser.gatherUsageStats false
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from studio import generic, olist_p0 as op, sources, viz  # noqa: E402

SRC_OLIST = "Olist 電商 P0（已驗收）"
SRC_IMPORT = "匯入資料（未驗收・V0.2）"
PAGES = ["A 營運總覽", "B 月度趨勢", "C 商品類別", "D 顧客州", "E 配送與滿意度"]
CORE = "2017-01～2018-08"  # spec-defined core period label (Analytics V1.0 GR-07), not a KPI

st.set_page_config(page_title="Data Analytics Studio", layout="wide")


def _load():
    # Verified on every rerun (no cache): small files, and a change after start is caught at once.
    return sources.load_p0()


def show_table(df: pd.DataFrame, cols: dict[str, str]):
    t = df[list(cols)].copy()
    for c in cols:
        if c not in ("dim_key", "flags"):
            t[c] = t[c].map(op.fmt)
    if "flags" in t:
        t["flags"] = t["flags"].map(op.flags_text)
    st.dataframe(t.rename(columns=cols), hide_index=True, width="stretch")


def disclosures(tables):
    months = op.rows(tables["kpi_monthly.csv"], kpi="KPI-07", scope="ALL", dim="month")["dim_key"]
    st.divider()
    st.caption(
        f"資料期間（下單月份）：{months.min()}～{months.max()}；核心期 {CORE}，期外為邊界月份，不與核心月份直接比較。"
        "金額幣別未確認，不加貨幣符號。GMV＝已送達訂單商品 price 加總（商品交易額），不是企業營收或利潤。"
        "只計 DELIVERED 的指標在期末受在途訂單影響，偏誤方向不一定。"
        "配送與評分的關聯只描述相關，不代表因果。資料授權 CC BY-NC-SA 4.0，未完成發布審查（D34），不得對外發布。"
        f"來源：P0 run {sources.P0_RUN_ID}（已通過結案基準驗證）。")


def page_overview(t):
    ov, dr = t["kpi_overall.csv"], t["kpi_delivery_review.csv"]
    st.subheader("A 營運總覽")
    cards = [("全部訂單", ov, "KPI-01", "orders"), ("已送達訂單", ov, "KPI-03", "orders"),
             ("GMV（商品交易額）", ov, "KPI-04", "gmv"), ("客單價", ov, "KPI-05", "aov"),
             ("已送達商品件數", ov, "KPI-06", "items"), ("平均配送日數", dr, "KPI-10", "days_mean"),
             ("準時率", dr, "KPI-11", "on_time_rate"), ("平均評分", dr, "KPI-12", "score_mean"),
             ("低分訂單率", dr, "KPI-13", "low_score_rate")]
    cols = st.columns(5)
    for i, (label, df, kpi, m) in enumerate(cards):
        r = op.one(df, kpi=kpi, dim="total", measure=m)
        cols[i % 5].metric(label, op.fmt(r["value"]) if r is not None else op.NA,
                           help=op.flags_text(r["flags"]) if r is not None and r["flags"] else None)
    st.markdown("**訂單狀態分布（KPI-02，全部訂單）**")
    w = op.wide(ov, [("KPI-02", "ALL", "orders"), ("KPI-02", "ALL", "share")], "status")
    w = w.sort_values("ALL:orders", key=lambda s: s.map(lambda v: op.num(v) or 0), ascending=False)
    c1, c2 = st.columns([3, 2])
    c1.plotly_chart(viz.bar(w["dim_key"], w["ALL:orders"], w["flags:ALL:orders"], "訂單數（依狀態）"), width="stretch")
    with c2:
        show_table(w, {"dim_key": "狀態", "ALL:orders": "訂單數", "ALL:share": "占比", "flags": "標記"})
    st.markdown("**REF-01 付款紀錄對帳（已送達訂單，僅供參考，不推論差額意義）**")
    ref = op.rows(ov, kpi="REF-01")
    show_table(ref.assign(dim_key=ref["measure"].map(op.MEASURE_LABELS)),
               {"dim_key": "項目", "value": "金額"})


def page_monthly(t):
    mo = t["kpi_monthly.csv"]
    st.subheader("B 月度趨勢（KPI-07，依下單月份）")
    options = {"已送達訂單數": ("DELIVERED", "orders"), "全部訂單數": ("ALL", "orders"),
               "GMV": ("DELIVERED", "gmv"), "已送達商品件數": ("DELIVERED", "items"),
               "客單價": ("DELIVERED", "aov")}
    c1, c2 = st.columns([2, 3])
    pick = c1.multiselect("指標", list(options), default=["已送達訂單數", "全部訂單數"])
    months = sorted(op.rows(mo, kpi="KPI-07", scope="ALL", dim="month")["dim_key"])
    lo, hi = c2.select_slider("月份範圍", options=months, value=(months[0], months[-1]))
    hide_b = st.checkbox("隱藏邊界月份（核心期外）", value=True)
    w = op.wide(mo, [("KPI-07", *v) for v in options.values()], "month")
    w = w[(w["dim_key"] >= lo) & (w["dim_key"] <= hi)]
    if hide_b:
        w = w[~w["flags"].str.split("|").map(lambda f: "BOUNDARY" in f)]
    if not pick:
        st.info("請至少選擇一個指標。")
        return
    money = [p for p in pick if options[p][1] in ("gmv", "aov")]
    counts = [p for p in pick if p not in money]
    for group, ytitle in ((counts, "數量"), (money, "金額（幣別未確認）")):
        if group:
            st.plotly_chart(viz.line(w["dim_key"], {p: (list(w[":".join(options[p])]),
                                                          list(w["flags:" + ":".join(options[p])]))
                                                      for p in group}, "、".join(group), ytitle), width="stretch")
    st.caption("月份標記：邊界月份、部分月份、期末在途風險會顯示在滑鼠提示與表格中；這些月份不得與完整月份無條件比較。")
    # Table flags = union of the selected measures' own flags only (IQA-UI-01-R01 F-A-TABLE).
    sel = ["flags:" + ":".join(options[p]) for p in pick]
    w = w.assign(flags=w[sel].apply(
        lambda s: "|".join(sorted({f for v in s for f in v.split("|") if f})), axis=1))
    cols = {"dim_key": "月份"} | {":".join(options[p]): p for p in pick} | {"flags": "標記"}
    show_table(w, cols)
    st.markdown("**篩選子集合小計**（只對可加總指標；比率與平均顯示 N/A）")
    sub = {p: op.subset_total(w[":".join(options[p])], op.measure_class(mo, "KPI-07", options[p][1]))
           for p in pick}
    st.dataframe(pd.DataFrame([sub]), hide_index=True)


def page_category(t):
    ca, ov = t["kpi_category.csv"], t["kpi_overall.csv"]
    st.subheader("C 商品類別（KPI-08、KPI-12 類別列，已送達）")
    meas = {"gmv": "GMV", "items": "商品件數", "gmv_share": "GMV 占比",
            "orders_containing": "含此類別的訂單數", "score_mean": "平均評分"}
    spec = [("KPI-08", "DELIVERED", m) for m in ("gmv", "items", "gmv_share", "orders_containing")] + \
           [("KPI-12", "DELIVERED", "score_mean")]
    w = op.wide(ca, spec, "category")
    c1, c2, c3 = st.columns(3)
    sort_by = c1.selectbox("排序指標", list(meas), format_func=meas.get)
    top = c2.slider("顯示前 N 名", 5, len(w), min(20, len(w)))
    q = c3.text_input("類別名稱篩選（部分文字）")
    col = f"DELIVERED:{sort_by}"
    w = w.sort_values(col, key=lambda s: s.map(lambda v: -1 if v == "" else op.num(v)), ascending=False)
    if q:
        w = w[w["dim_key"].str.contains(q, case=False, regex=False)]
    shown = w.head(top)
    st.plotly_chart(viz.bar(shown["dim_key"], shown[col], shown[f"flags:{col}"], meas[sort_by], horizontal=True),
                    width="stretch")
    show_table(shown, {"dim_key": "類別"} | {f"DELIVERED:{m}": l for m, l in meas.items()} | {"flags": "標記"})
    st.markdown("**篩選子集合小計**（GMV、件數可加總；含類別訂單數、占比、平均評分不可跨類別加總 → N/A）")
    kpi_of = {m: ("KPI-12" if m == "score_mean" else "KPI-08") for m in meas}
    st.dataframe(pd.DataFrame([{l: op.subset_total(shown[f"DELIVERED:{m}"], op.measure_class(ca, kpi_of[m], m))
                                for m, l in meas.items()}]), hide_index=True)
    gmv = op.one(ov, kpi="KPI-04", measure="gmv")
    oc = op.one(ca, kpi="KPI-08", dim="total", measure="orders_containing")
    st.caption(f"全體 GMV（KPI-04）：{op.fmt(gmv['value'])}；含任一類別的已送達訂單（KPI-08 total 列）："
               f"{op.fmt(oc['value'])}。同一訂單可含多個類別，類別訂單數加總會大於全體，不得加總。"
               "類別平均評分不得再平均為全體評分；全體平均評分見總覽頁（KPI-12 total）。"
               "(unclassified) 為缺類別商品；「無英文翻譯」者保留原文。")


def page_state(t):
    s = t["kpi_state.csv"]
    st.subheader("D 顧客州（KPI-09～13 州別列）")
    meas = {("KPI-09", "DELIVERED", "gmv"): "GMV", ("KPI-09", "DELIVERED", "orders"): "已送達訂單",
            ("KPI-09", "ALL", "orders"): "全部訂單", ("KPI-09", "DELIVERED", "items"): "商品件數",
            ("KPI-09", "DELIVERED", "aov"): "客單價", ("KPI-09", "DELIVERED", "customers"): "不重複顧客",
            ("KPI-10", "DELIVERED", "days_mean"): "平均配送日數", ("KPI-10", "DELIVERED", "days_p50"): "配送 P50",
            ("KPI-10", "DELIVERED", "days_p90"): "配送 P90", ("KPI-11", "DELIVERED", "on_time_rate"): "準時率",
            ("KPI-12", "DELIVERED", "score_mean"): "平均評分", ("KPI-13", "DELIVERED", "low_score_rate"): "低分率"}
    w = op.wide(s, list(meas), "state")
    c1, c2 = st.columns([1, 2])
    sort_key = c1.selectbox("排序／圖表指標", list(meas), format_func=meas.get)
    states = c2.multiselect("州（空白＝全部）", sorted(w["dim_key"]))
    col = f"{sort_key[1]}:{sort_key[2]}"
    if states:
        w = w[w["dim_key"].isin(states)]
    w = w.sort_values(col, key=lambda x: x.map(lambda v: -1 if v == "" else op.num(v)), ascending=False)
    st.plotly_chart(viz.bar(w["dim_key"], w[col], w[f"flags:{col}"], meas[sort_key]), width="stretch")
    show_table(w, {"dim_key": "州"} | {f"{k[1]}:{k[2]}": l for k, l in meas.items()} | {"flags": "標記"})
    st.markdown("**篩選子集合小計**（只對可加總指標；顧客數、比率、平均、百分位數 → N/A）")
    st.dataframe(pd.DataFrame([{l: op.subset_total(w[f"{k[1]}:{k[2]}"], op.measure_class(s, k[0], k[2]))
                                for k, l in meas.items()}]), hide_index=True)
    cu = op.one(s, kpi="KPI-09", dim="total", measure="customers")
    st.caption(f"全體已送達不重複顧客（KPI-09 total 列）：{op.fmt(cu['value'])}；州別顧客數不保證可加總為全體。"
               "(unknown) 為顧客州缺值。")


def page_delivery(t):
    dr = t["kpi_delivery_review.csv"]
    st.subheader("E 配送與滿意度（KPI-10～14）")
    tot = [("平均配送日數", "KPI-10", "days_mean"), ("配送日數 P50", "KPI-10", "days_p50"),
           ("配送日數 P90", "KPI-10", "days_p90"), ("準時率", "KPI-11", "on_time_rate"),
           ("平均評分", "KPI-12", "score_mean"), ("低分訂單率", "KPI-13", "low_score_rate")]
    cols = st.columns(6)
    for i, (label, kpi, m) in enumerate(tot):
        r = op.one(dr, kpi=kpi, dim="total", measure=m)
        cols[i].metric(label, op.fmt(r["value"]) if r is not None else op.NA)
    st.markdown("**準時 vs 延遲訂單評分（KPI-14）— 只描述相關，不代表因果**")
    g = op.wide(dr, [("KPI-14", "DELIVERED", "score_mean"), ("KPI-14", "DELIVERED", "low_score_rate")],
                "ontime_group")
    c1, c2 = st.columns(2)
    c1.plotly_chart(viz.bar(g["dim_key"], g["DELIVERED:score_mean"], g["flags:DELIVERED:score_mean"], "平均評分"), width="stretch")
    c2.plotly_chart(viz.bar(g["dim_key"], g["DELIVERED:low_score_rate"], g["flags:DELIVERED:low_score_rate"], "低分訂單率"),
                    width="stretch")
    show_table(g, {"dim_key": "組別", "DELIVERED:score_mean": "平均評分",
                   "DELIVERED:low_score_rate": "低分訂單率", "flags": "標記"})
    st.markdown("**月度變化**")
    meas = {"days_mean": ("KPI-10", "平均配送日數"), "days_p50": ("KPI-10", "配送 P50"),
            "days_p90": ("KPI-10", "配送 P90"), "on_time_rate": ("KPI-11", "準時率"),
            "score_mean": ("KPI-12", "平均評分"), "low_score_rate": ("KPI-13", "低分訂單率")}
    m = st.selectbox("月度指標", list(meas), format_func=lambda k: meas[k][1])
    hide_b = st.checkbox("隱藏邊界月份", value=True, key="e_hide")
    w = op.wide(dr, [(k, "DELIVERED", mm) for mm, (k, _) in meas.items()], "month")
    if hide_b:
        w = w[~w["flags"].str.split("|").map(lambda f: "BOUNDARY" in f)]
    st.plotly_chart(viz.line(w["dim_key"], {meas[m][1]: (list(w[f"DELIVERED:{m}"]), list(w[f"flags:DELIVERED:{m}"]))},
                             meas[m][1]), width="stretch")
    show_table(w, {"dim_key": "月份"} | {f"DELIVERED:{k}": v[1] for k, v in meas.items()} | {"flags": "標記"})
    st.caption("零分母月份顯示 N/A（圖上為斷點），不視為 0。月份或組別的平均不得再平均為全體值。")


def main():
    st.sidebar.title("Data Analytics Studio")
    st.sidebar.caption("V0.1・本機・唯讀")
    src = st.sidebar.radio("資料來源", [SRC_OLIST, SRC_IMPORT], key="source")
    if src == SRC_IMPORT:
        st.sidebar.info("目前來源：匯入資料（未驗收）。此處不套用任何 Olist KPI。")
        generic.page()
        return
    page = st.sidebar.radio("分析頁", PAGES, key="page")
    st.sidebar.info("目前來源：Olist P0 正式輸出（已獨立驗收）")
    p0 = _load()
    if not p0.ok:
        st.error("資料完整性驗證失敗，已停止呈現正式 KPI。")
        for p in p0.problems:
            st.write(f"- {p}")
        return
    {PAGES[0]: page_overview, PAGES[1]: page_monthly, PAGES[2]: page_category,
     PAGES[3]: page_state, PAGES[4]: page_delivery}[page](p0.tables)
    disclosures(p0.tables)


main()
