"""Regression for UI-IQA-R01-F-A-TABLE (WP09-UI-R02, GD-1217-60).

Page B table "標記" must be the union of the flags of the *selected* measures only, for all months.
Expected values come from kpi_monthly.csv via the stdlib csv module.
Run: python -B -m unittest tests.test_studio_ui_r02 -v
"""
from __future__ import annotations

import unittest

from tests.test_studio_ui import HAS_P0_FIXTURES, PAGES, app, goto, manifest_ok
from tests.test_studio_ui_r01 import cells, expected_flags, flag_set

OPTIONS = {"已送達訂單數": ("DELIVERED", "orders"), "全部訂單數": ("ALL", "orders"),
           "GMV": ("DELIVERED", "gmv"), "已送達商品件數": ("DELIVERED", "items"),
           "客單價": ("DELIVERED", "aov")}


@unittest.skipUnless(HAS_P0_FIXTURES, "original Olist closure artifacts not supplied")
class MonthlyTableFlags(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert manifest_ok()
        cls.at = app()
        cls.rows = {(r["scope"], r["measure"], r["dim_key"]): r["flags"]
                    for r in cells("kpi_monthly.csv") if r["kpi_id"] == "KPI-07"}
        cls.months = sorted({k[2] for k in cls.rows})

    def _check(self, pick):
        at = goto(self.at, PAGES[1])
        at.checkbox[0].uncheck().run()  # all months, including boundary months
        at.multiselect[0].set_value(pick).run()
        table = at.dataframe[0].value.set_index("月份")
        self.assertEqual(sorted(table.index), self.months)  # all 26 months checked
        for m in self.months:
            exp = set().union(*(expected_flags(self.rows[(*OPTIONS[p], m)]) for p in pick))
            self.assertEqual(flag_set(table.loc[m, "標記"]), exp, (pick, m))
        return table

    def test_all_orders_only(self):
        t = self._check(["全部訂單數"])
        self.assertNotIn("期末在途風險", t.loc["2018-08", "標記"])
        self.assertNotIn("零分母", t.loc["2018-09", "標記"])

    def test_delivered_orders_only(self):
        t = self._check(["已送達訂單數"])
        self.assertIn("期末在途風險", t.loc["2018-08", "標記"])

    def test_all_and_delivered(self):
        self._check(["全部訂單數", "已送達訂單數"])

    def test_non_order_measures(self):
        t = self._check(["客單價"])
        self.assertIn("零分母", t.loc["2018-09", "標記"])  # aov ZERO_DEN applies when aov is selected
        self._check(["GMV", "已送達商品件數"])

    def test_baseline(self):
        self.assertTrue(manifest_ok())


if __name__ == "__main__":
    unittest.main()
