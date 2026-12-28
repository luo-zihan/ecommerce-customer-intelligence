"""Regression tests for IQA-UI-01 defects (WP09-UI-R01, GD-1217-52).

F-A (UI-IQA-F01): chart hover flags must come from the plotted measure's own CSV cell.
F-B (UI-IQA-F02): money tooltips show the CSV value with exactly 2 decimals; points unchanged.
F-C (UI-IQA-F03): imported data must not be rendered with a downloadable grid / image export.

Run: python -B -m unittest tests.test_studio_ui_r01 -v
Expected values come from the P0 CSVs via the stdlib csv module.
"""
from __future__ import annotations

import csv
import json
import unittest
from decimal import Decimal
from pathlib import Path

from tests.test_studio_ui import APP, HAS_P0_FIXTURES, PAGES, RUN, ROOT, app, goto, manifest_ok

MONEY = {"gmv", "aov"}


def cells(name):
    with open(ROOT / RUN / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def flag_set(text):
    return {f for f in text.split("、") if f}


LABEL = {"BOUNDARY": "邊界月份", "PARTIAL": "部分月份", "IN_TRANSIT_RISK": "期末在途風險",
         "LOW_N": "小樣本(<30)", "ZERO_DEN": "零分母", "MISSING": "無資料", "NUM_ROUNDED": "分子為顯示值",
         "TRANSLATION_MISSING": "無英文翻譯", "FULL": "完整月份"}


def expected_flags(raw):
    return {LABEL[f] for f in raw.split("|") if f}


def traces(at):
    return [t for c in at.get("plotly_chart") for t in json.loads(c.proto.spec)["data"]]


def hover_parts(trace):
    """customdata rows are [display_text, flags_text]."""
    return [(row[0], row[1]) for row in trace["customdata"]]


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class FA_SeriesFlags(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert manifest_ok()
        cls.at = app()

    def test_monthly_all_vs_delivered_flags_separate(self):
        at = goto(self.at, PAGES[1])
        at.checkbox[0].uncheck().run()
        rows = {(r["scope"], r["measure"], r["dim_key"]): r for r in cells("kpi_monthly.csv") if r["kpi_id"] == "KPI-07"}
        by = {t["name"]: t for t in traces(at)}
        for name, scope in (("全部訂單數", "ALL"), ("已送達訂單數", "DELIVERED")):
            t = by[name]
            for x, (_, fl) in zip(t["x"], hover_parts(t)):
                self.assertEqual(flag_set(fl), expected_flags(rows[(scope, "orders", x)]["flags"]), (name, x))
        # the defect case: ALL 2018-08 must not carry DELIVERED-only IN_TRANSIT_RISK
        all_0818 = dict(zip(by["全部訂單數"]["x"], hover_parts(by["全部訂單數"])))["2018-08"][1]
        self.assertNotIn("期末在途風險", all_0818)

    def test_category_bar_flags_per_measure(self):
        at = goto(self.at, PAGES[2])
        rows = {(r["kpi_id"], r["measure"], r["dim_key"]): r for r in cells("kpi_category.csv")}
        t = traces(at)[0]
        for y, (_, fl) in zip(t["y"], hover_parts(t)):
            self.assertEqual(flag_set(fl), expected_flags(rows[("KPI-08", "gmv", y)]["flags"]), y)
            self.assertNotIn("分子為顯示值", fl)  # NUM_ROUNDED belongs to score_mean only

    def test_state_and_delivery_flags_per_measure(self):
        at = goto(self.at, PAGES[3])
        rows = {(r["kpi_id"], r["scope"], r["measure"], r["dim_key"]): r for r in cells("kpi_state.csv")}
        t = traces(at)[0]  # default: KPI-09 DELIVERED gmv
        for x, (_, fl) in zip(t["x"], hover_parts(t)):
            self.assertEqual(flag_set(fl), expected_flags(rows[("KPI-09", "DELIVERED", "gmv", x)]["flags"]), x)
        at = goto(self.at, PAGES[4])
        at.checkbox(key="e_hide").uncheck().run()
        rows = {(r["kpi_id"], r["measure"], r["dim_name"], r["dim_key"]): r for r in cells("kpi_delivery_review.csv")}
        line = traces(at)[-1]  # monthly days_mean
        for x, (_, fl) in zip(line["x"], hover_parts(line)):
            self.assertEqual(flag_set(fl), expected_flags(rows[("KPI-10", "days_mean", "month", x)]["flags"]), x)


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class FB_MoneyTooltip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.at = app()

    def _check(self, t, values, money):
        for (disp, _), y, v in zip(hover_parts(t), t["y"] if "y" in t else [], values):
            if v == "":
                self.assertEqual(disp, "N/A")
                self.assertIsNone(y)
                continue
            self.assertEqual(Decimal(str(y)), Decimal(v))  # point unchanged
            if money:
                self.assertRegex(disp, r"^-?[\d,]+\.\d{2}$")
            self.assertEqual(Decimal(disp.replace(",", "")), Decimal(v))
            self.assertIn("customdata[0]", t["hovertemplate"])

    def test_category_gmv_tooltip_two_decimals(self):
        at = goto(self.at, PAGES[2])
        t = traces(at)[0]
        gmv = {r["dim_key"]: r["value"] for r in cells("kpi_category.csv") if r["kpi_id"] == "KPI-08" and r["measure"] == "gmv"}
        disp = dict(zip(t["y"], hover_parts(t)))
        self.assertEqual(disp["cool_stuff"][0], "610,204.10")
        for k, (d, _) in disp.items():
            self.assertEqual(d, f"{Decimal(gmv[k]):,.2f}")
        self.assertEqual([Decimal(str(v)) for v in t["x"]], [Decimal(gmv[k]) for k in t["y"]])

    def test_monthly_money_and_count_tooltips(self):
        at = goto(self.at, PAGES[1])
        at.multiselect[0].set_value(["GMV", "客單價", "已送達訂單數"]).run()
        rows = {(r["measure"], r["dim_key"]): r["value"] for r in cells("kpi_monthly.csv")
                if r["kpi_id"] == "KPI-07" and r["scope"] == "DELIVERED"}
        by = {t["name"]: t for t in traces(at)}
        for name, m in (("GMV", "gmv"), ("客單價", "aov"), ("已送達訂單數", "orders")):
            t = by[name]
            self._check(t, [rows[(m, x)] for x in t["x"]], m in MONEY)
        # counts are not forced to 2 decimals
        self.assertTrue(all("." not in d for d, _ in hover_parts(by["已送達訂單數"]) if d != "N/A"))

    def test_state_money_tooltip(self):
        at = goto(self.at, PAGES[3])
        t = traces(at)[0]
        rows = {r["dim_key"]: r["value"] for r in cells("kpi_state.csv")
                if r["kpi_id"] == "KPI-09" and r["scope"] == "DELIVERED" and r["measure"] == "gmv"}
        self._check(t, [rows[x] for x in t["x"]], True)


class FC_NoImportExport(unittest.TestCase):
    def test_generic_page_uses_no_downloadable_grid(self):
        src = (ROOT / "studio" / "generic.py").read_text(encoding="utf-8")
        self.assertNotIn("st.dataframe", src)
        self.assertNotIn("download", src.lower().replace("不提供下載", ""))
        self.assertIn('"displayModeBar": False', src)

    def test_import_page_renders_static_tables(self):
        """Render the generic page with a synthetic upload stub and check element types."""
        from streamlit.testing.v1 import AppTest
        script = f'''
import sys, io
sys.path.insert(0, {str(ROOT)!r})
import streamlit as st
class _Up:
    name = "synthetic.csv"
    def getvalue(self):
        return b"a,b\\n1,x\\n2,y\\n2,y\\n,=7+13\\n"
st.file_uploader = lambda *a, **k: _Up()
from studio import generic
generic.page()
'''
        at = AppTest.from_string(script, default_timeout=60).run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.dataframe), 0)  # no interactive grid (has built-in CSV download)
        self.assertGreaterEqual(len(at.table), 3)  # preview, columns, describe
        preview = at.table[0].value
        self.assertEqual(len(preview), 4)
        self.assertIn("=7+13", preview.astype(str).values.ravel().tolist())
        for c in at.get("plotly_chart"):
            self.assertFalse(json.loads(c.proto.config or "{}").get("displayModeBar", True))

    def test_excel_sheet_switch_static(self):
        import io as _io
        from openpyxl import Workbook
        from streamlit.testing.v1 import AppTest
        wb = Workbook(); ws = wb.active; ws.title = "S1"; ws.append(["n"]); ws.append([1]); ws.append([2])
        wb.create_sheet("S2").append(["m", "k"]); wb["S2"].append([5, "z"])
        buf = _io.BytesIO(); wb.save(buf)
        data = buf.getvalue()
        script = f'''
import sys
sys.path.insert(0, {str(ROOT)!r})
import streamlit as st
DATA = {data!r}
class _Up:
    name = "synthetic.xlsx"
    def getvalue(self):
        return DATA
st.file_uploader = lambda *a, **k: _Up()
from studio import generic
generic.page()
'''
        at = AppTest.from_string(script, default_timeout=60).run()
        self.assertEqual(at.table[0].value.shape, (2, 1))
        at.selectbox[0].set_value("S2").run()
        self.assertFalse(at.exception)
        self.assertEqual(at.table[0].value.shape, (1, 2))
        self.assertEqual(len(at.dataframe), 0)


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class P0Baseline(unittest.TestCase):
    def test_manifest_58(self):
        self.assertTrue(manifest_ok())


if __name__ == "__main__":
    unittest.main()
