"""Developer tests for Data Analytics Studio V0.1/V0.2 (DA-P01-SPEC-UI-001 V1.0, UI-AC01..10).

Run with the spec-approved interpreter (UD-01), from the project root:
  python -B -m unittest tests.test_studio_ui -v

Expected values are read from the P0 CSVs with the stdlib csv module and formatted here,
independently of studio/olist_p0.py.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "data/analytics/20261217T155241860977-p13340-4f606883"
EVID = "evidence/runs/analytics_20261217T155241860977-p13340-4f606883.json"
MANIFEST = "reports/DA-P01-ANALYTICS-P0-CLOSURE-BASELINE/MANIFEST.sha256"
HAS_P0_FIXTURES = (ROOT / MANIFEST).is_file()
APP = str(ROOT / "studio" / "app.py")
PAGES = ["A 營運總覽", "B 月度趨勢", "C 商品類別", "D 顧客州", "E 配送與滿意度"]


def csv_rows(name):
    with open(ROOT / RUN / name, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def expect_fmt(v):
    if v == "":
        return "N/A"
    places = len(v.split(".")[1]) if "." in v else 0
    return f"{Decimal(v):,.{places}f}"


def manifest_ok():
    for line in (ROOT / MANIFEST).read_text(encoding="utf-8").splitlines():
        sha, _, p = line.partition("  ")
        if hashlib.sha256((ROOT / p.strip()).read_bytes()).hexdigest().upper() != sha.upper():
            return False
    return hashlib.sha256((ROOT / MANIFEST).read_bytes()).hexdigest().upper() == \
        "BE5F8E8A4D837BAB297982527E4AED6DEEEE97525B7099ED858BDC4AD092DFA5"


def app(root=None):
    from streamlit.testing.v1 import AppTest
    if root:
        os.environ["STUDIO_PROJECT_ROOT"] = str(root)
    else:
        os.environ.pop("STUDIO_PROJECT_ROOT", None)
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def goto(at, page):
    at.sidebar.radio(key="page").set_value(page).run()
    return at


def charts(at):
    return [json.loads(c.proto.spec) for c in at.get("plotly_chart")]


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class StudioP0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert manifest_ok(), "P0 closure baseline changed before tests"
        cls.at = app()

    @classmethod
    def tearDownClass(cls):
        os.environ.pop("STUDIO_PROJECT_ROOT", None)
        assert manifest_ok(), "P0 closure baseline changed by tests"

    def test_ac01_five_pages_load_and_navigate(self):
        for p in PAGES:
            at = goto(self.at, p)
            self.assertFalse(at.exception, p)
            self.assertFalse(at.error, p)
            self.assertTrue(any(p in s.value for s in at.subheader), p)

    def test_ac02_overview_metrics_equal_csv(self):
        at = goto(self.at, PAGES[0])
        ov = {(r["kpi_id"], r["dim_name"], r["measure"]): r["value"] for r in csv_rows("kpi_overall.csv")}
        dr = {(r["kpi_id"], r["dim_name"], r["measure"]): r["value"] for r in csv_rows("kpi_delivery_review.csv")}
        exp = {"全部訂單": ov[("KPI-01", "total", "orders")], "已送達訂單": ov[("KPI-03", "total", "orders")],
               "GMV（商品交易額）": ov[("KPI-04", "total", "gmv")], "客單價": ov[("KPI-05", "total", "aov")],
               "已送達商品件數": ov[("KPI-06", "total", "items")],
               "平均配送日數": dr[("KPI-10", "total", "days_mean")], "準時率": dr[("KPI-11", "total", "on_time_rate")],
               "平均評分": dr[("KPI-12", "total", "score_mean")], "低分訂單率": dr[("KPI-13", "total", "low_score_rate")]}
        got = {m.label: m.value for m in at.metric}
        self.assertEqual(got, {k: expect_fmt(v) for k, v in exp.items()})

    def test_ac02_status_chart_equals_csv(self):
        at = goto(self.at, PAGES[0])
        bar = charts(at)[0]["data"][0]
        exp = {r["dim_key"]: Decimal(r["value"]) for r in csv_rows("kpi_overall.csv")
               if r["kpi_id"] == "KPI-02" and r["measure"] == "orders"}
        self.assertEqual({k: Decimal(str(v)) for k, v in zip(bar["x"], bar["y"])}, exp)

    def test_ac02_monthly_chart_equals_csv_and_boundary_toggle(self):
        at = goto(self.at, PAGES[1])
        at.checkbox[0].uncheck().run()
        rows = [r for r in csv_rows("kpi_monthly.csv") if r["kpi_id"] == "KPI-07" and r["measure"] == "orders"]
        traces = {t["name"]: t for t in charts(at)[0]["data"]}
        for name, scope in (("已送達訂單數", "DELIVERED"), ("全部訂單數", "ALL")):
            exp = {r["dim_key"]: Decimal(r["value"]) for r in rows if r["scope"] == scope}
            got = {k: Decimal(str(v)) for k, v in zip(traces[name]["x"], traces[name]["y"])}
            self.assertEqual(got, exp, name)
        at.checkbox[0].check().run()
        x = charts(at)[0]["data"][0]["x"]
        boundary = {r["dim_key"] for r in rows if "BOUNDARY" in r["flags"].split("|")}
        self.assertTrue(boundary and not (set(x) & boundary))

    def test_ac04_category_subtotals_only_additive(self):
        at = goto(self.at, PAGES[2])
        sub = at.dataframe[-1].value.iloc[0].to_dict()
        for label in ("含此類別的訂單數", "GMV 占比", "平均評分"):
            self.assertEqual(sub[label], "N/A", label)
        shown = at.dataframe[0].value["類別"].tolist()
        gmv = {r["dim_key"]: r["value"] for r in csv_rows("kpi_category.csv")
               if r["kpi_id"] == "KPI-08" and r["measure"] == "gmv"}
        self.assertEqual(sub["GMV"], f"{sum(Decimal(gmv[k]) for k in shown):,.2f}")
        self.assertLess(len(shown), len(gmv))  # top-N subset, so it must not equal KPI-04 by accident

    def test_ac04_state_subtotals_only_additive(self):
        at = goto(self.at, PAGES[3])
        sub = at.dataframe[-1].value.iloc[0].to_dict()
        for label in ("客單價", "不重複顧客", "平均配送日數", "配送 P50", "配送 P90", "準時率", "平均評分", "低分率"):
            self.assertEqual(sub[label], "N/A", label)
        st = [r for r in csv_rows("kpi_state.csv") if r["kpi_id"] == "KPI-09" and r["dim_name"] == "state"]
        exp = sum(Decimal(r["value"]) for r in st if r["scope"] == "DELIVERED" and r["measure"] == "orders")
        self.assertEqual(sub["已送達訂單"], f"{exp:,.0f}")

    def test_ac05_na_and_flags_for_zero_den(self):
        at = goto(self.at, PAGES[4])
        at.checkbox(key="e_hide").uncheck().run()
        table = at.dataframe[-1].value.set_index("月份")
        zero = [r["dim_key"] for r in csv_rows("kpi_delivery_review.csv")
                if r["kpi_id"] == "KPI-10" and r["measure"] == "days_mean" and "ZERO_DEN" in r["flags"]]
        self.assertTrue(zero)
        for m in zero:
            self.assertEqual(table.loc[m, "平均配送日數"], "N/A")
            self.assertIn("零分母", table.loc[m, "標記"])
        line = charts(at)[-1]["data"][0]
        self.assertTrue(all(y is None for x, y in zip(line["x"], line["y"]) if x in zero))

    def test_ac05_disclosures_present(self):
        for p in PAGES:
            text = " ".join(c.value for c in goto(self.at, p).caption)
            for s in ("幣別未確認", "不是企業營收", "不代表因果", "CC BY-NC-SA 4.0", "邊界月份"):
                self.assertIn(s, text, (p, s))

    def test_ac03_no_kpi_literals_in_source(self):
        src = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "studio").glob("*.py"))
        values = set()
        for f in ("kpi_overall.csv", "kpi_monthly.csv", "kpi_category.csv", "kpi_state.csv", "kpi_delivery_review.csv"):
            for r in csv_rows(f):
                for c in ("value", "numerator", "denominator", "n"):
                    v = r[c]
                    if len(v.replace(".", "")) >= 4:
                        values.add(v)
        found = [v for v in values if re.search(rf"(?<![\w.]){re.escape(v)}(?![\d.])", src)]
        self.assertEqual(found, [])


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class StudioIntegrity(unittest.TestCase):
    """UI-AC06: any break in the trust chain -> no official numbers shown."""

    def _copy(self):
        d = Path(tempfile.mkdtemp(prefix="studio-ac06-"))
        self.addCleanup(shutil.rmtree, d, True)
        for rel in [MANIFEST, EVID] + [f"{RUN}/{p.name}" for p in (ROOT / RUN).glob("*.csv")]:
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, d / rel)
        return d

    def _assert_blocked(self, root, needle):
        at = app(root)
        self.addCleanup(os.environ.pop, "STUDIO_PROJECT_ROOT", None)
        self.assertTrue(at.error)
        self.assertEqual(len(at.metric), 0)
        self.assertEqual(len(at.get("plotly_chart")), 0)
        self.assertIn(needle, " ".join(m.value for m in at.markdown))

    def test_good_copy_renders(self):
        at = app(self._copy())
        os.environ.pop("STUDIO_PROJECT_ROOT", None)
        self.assertFalse(at.error)
        self.assertTrue(at.metric)

    def test_tampered_csv(self):
        d = self._copy()
        p = d / RUN / "kpi_overall.csv"
        p.write_bytes(p.read_bytes().replace(b"KPI-01,ALL,total,ALL,orders,count,A,", b"KPI-01,ALL,total,ALL,orders,count,A,1", 1))
        self._assert_blocked(d, "kpi_overall.csv SHA-256 與結案清冊不符")

    def test_tampered_manifest(self):
        d = self._copy()
        with open(d / MANIFEST, "ab") as f:
            f.write(b"\n")
        self._assert_blocked(d, "結案清冊 SHA-256 與可信基準不符")

    def test_missing_csv(self):
        d = self._copy()
        (d / RUN / "kpi_state.csv").unlink()
        self._assert_blocked(d, "無法讀取")

    def test_missing_evidence(self):
        d = self._copy()
        (d / EVID).unlink()
        self._assert_blocked(d, "無法讀取")


class StudioGeneric(unittest.TestCase):
    """UI-AC09 with isolated synthetic data (in memory only)."""

    def setUp(self):
        from studio import generic
        self.g = generic

    def test_csv_profile_matches_independent_counts(self):
        data = ("a,b,c\n1,x,2020-01-01\n2,,2020-01-02\n1,x,2020-01-01\n,y,\n3.5,z,2020-02-01\n").encode()
        df = self.g.read_csv(data)
        p = self.g.profile(df)
        self.assertEqual((p["rows"], p["cols"], p["duplicates"]), (5, 3, 1))
        cols = p["columns"].set_index("欄位")
        self.assertEqual(cols["型態"].to_dict(), {"a": "數值", "b": "文字", "c": "日期時間"})
        self.assertEqual(cols["缺值數"].to_dict(), {"a": 1, "b": 1, "c": 1})
        d = self.g.describe(df, p["columns"])
        vals = [Decimal(v) for v in ("1", "2", "1", "3.5")]
        self.assertEqual(int(d.loc["a", "有效筆數"]), 4)
        self.assertAlmostEqual(d.loc["a", "平均"], float(sum(vals) / 4))
        self.assertEqual((d.loc["a", "最小"], d.loc["a", "最大"]), (1.0, 3.5))

    def test_formula_text_not_executed(self):
        df = self.g.read_csv(b"x,y\n=1+1,=cmd|' /C calc'!A0\n")
        self.assertEqual(df.iloc[0].tolist(), ["=1+1", "=cmd|' /C calc'!A0"])
        self.assertEqual(self.g.infer_type(df["x"]), "文字")

    def test_excel_cached_values_only(self):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "S1"
        ws.append(["n", "f"])
        ws.append([1, "=A2*10"])  # formula without cached value
        wb.create_sheet("S2").append(["only"])
        buf = io.BytesIO()
        wb.save(buf)
        data = buf.getvalue()
        self.assertEqual(self.g.excel_sheets(data), ["S1", "S2"])
        df = self.g.read_excel(data, "S1")
        self.assertEqual(df.to_dict("records"), [{"n": "1", "f": ""}])  # not computed to 10

    def test_limits_and_bad_input(self):
        with self.assertRaises(self.g.ImportRejected):
            self.g.read_csv(b" " * (self.g.MAX_BYTES + 1))
        with self.assertRaises(self.g.ImportRejected):
            self.g.read_csv(("," * self.g.MAX_COLS + "\n").encode())
        with self.assertRaises(self.g.ImportRejected):
            self.g.excel_sheets(b"not an xlsx")

    @unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
    def test_import_source_isolated_from_olist(self):
        at = app()
        at.sidebar.radio(key="source").set_value("匯入資料（未驗收・V0.2）").run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.metric), 0)
        self.assertTrue(any("通用資料剖析" in s.value for s in at.subheader))
        at.sidebar.radio(key="source").set_value("Olist 電商 P0（已驗收）").run()
        self.assertTrue(at.metric)


if __name__ == "__main__":
    unittest.main()
