"""KPI assembly for DA-P01-SPEC-ANALYTICS-001 V1.0, P0 scope (KPI-01..14, REF-01).

Input: the aggregate result sets of sql/analytics/*.sql (integer counts, integer cents, integer day/score sums).
Output: CSV row dicts per §8. All arithmetic is exact (int / Fraction); rounding happens only when a value
is formatted (P-10, ROUND_HALF_UP). Standard library only.
"""
from __future__ import annotations

import calendar
from fractions import Fraction

SPEC_VERSION = "V1.0"
CORE_FIRST, CORE_LAST = "2017-01", "2018-08"   # GR-07 fixed core period
LOW_N = 30                                     # P-16
P50, P90 = Fraction(1, 2), Fraction(9, 10)

KPI_COLUMNS = ["kpi_id", "scope", "dim_name", "dim_key", "measure", "unit", "class",
               "value", "numerator", "denominator", "n", "excluded_n", "flags"]
LEDGER_COLUMNS = ["kpi_id", "scope", "reason_code", "action", "grain", "count"]
DICT_COLUMNS = ["kpi_id", "measure", "unit", "class", "population", "excluded_grain",
                "definition_ref", "spec_version"]


# ---------------------------------------------------------------- formatting (P-10)
def round_half_up(x: Fraction | int, places: int) -> str:
    """Exact decimal string of x rounded half away from zero to `places` decimals."""
    x = Fraction(x)
    neg = x < 0
    a = abs(x) * (10 ** places)
    q = (2 * a.numerator + a.denominator) // (2 * a.denominator)   # floor(a + 1/2)
    digits = str(q).rjust(places + 1, "0")
    text = digits if places == 0 else f"{digits[:-places]}.{digits[-places:]}"
    return ("-" + text) if neg and q != 0 else text


def money(cents: int | Fraction) -> str:
    return round_half_up(Fraction(cents) / 100, 2)


def nearest_rank(hist: dict[int, int], p: Fraction) -> tuple[int | None, int]:
    """S class: p-th percentile by nearest rank (ceil(p*n)-th smallest value) from a value->count histogram."""
    n = sum(hist.values())
    if n == 0:
        return None, 0
    k = -((-p.numerator * n) // p.denominator)  # ceil(p*n)
    seen = 0
    for v in sorted(hist):
        seen += hist[v]
        if seen >= k:
            return v, n
    raise AssertionError("rank beyond histogram")


def _flags(*parts) -> str:
    out: set[str] = set()
    for p in parts:
        if p:
            out |= set(p) if not isinstance(p, str) else {p}
    return "|".join(sorted(out))


def row(kpi, scope, dim_name, dim_key, measure, unit, cls, value="", numerator="", denominator="",
        n="", excluded_n="", flags=()):
    return {"kpi_id": kpi, "scope": scope, "dim_name": dim_name, "dim_key": dim_key, "measure": measure,
            "unit": unit, "class": cls, "value": value, "numerator": numerator, "denominator": denominator,
            "n": n, "excluded_n": "" if excluded_n is None else str(excluded_n), "flags": _flags(*flags)}


def _small(den: int) -> set[str]:
    s = set()
    if den == 0:
        s.add("ZERO_DEN")
    if den < LOW_N:
        s.add("LOW_N")
    return s


def r_count(kpi, scope, dn, dk, measure, num: int, den: int, excluded=None, flags=()):
    """R class, count / count -> ratio 4 dp."""
    val = round_half_up(Fraction(num, den), 4) if den else ""
    return row(kpi, scope, dn, dk, measure, "ratio", "R", val, str(num), str(den), "", excluded,
               (_small(den), *flags))


def r_aov(kpi, scope, dn, dk, gmv_cents: int, orders: int, excluded=None, flags=()):
    """R class, money / orders -> src_ccy 2 dp (D25)."""
    val = money(Fraction(gmv_cents, orders)) if orders else ""
    return row(kpi, scope, dn, dk, "aov", "src_ccy", "R", val, money(gmv_cents), str(orders), "", excluded,
               (_small(orders), *flags))


def r_share(kpi, scope, dn, dk, measure, num_cents: int, den_cents: int, excluded=None, flags=()):
    val = round_half_up(Fraction(num_cents, den_cents), 4) if den_cents else ""
    return row(kpi, scope, dn, dk, measure, "ratio", "R", val, money(num_cents), money(den_cents), "", excluded,
               ({"ZERO_DEN"} if den_cents == 0 else set(), *flags))


def r_days(kpi, scope, dn, dk, days_sum: int, n: int, excluded=None, flags=()):
    val = round_half_up(Fraction(days_sum, n), 2) if n else ""
    return row(kpi, scope, dn, dk, "days_mean", "days", "R", val, str(days_sum), str(n), "", excluded,
               (_small(n), *flags))


def r_score(kpi, scope, dn, dk, score_sum: Fraction, n: int, excluded=None, flags=()):
    """KPI-12/14 score_mean: exact Fraction; numerator is a 6-dp display value.

    P-10 / §8.3: every score_mean numerator is the 6-dp display value and carries NUM_ROUNDED,
    whether or not rounding lost precision and also when the denominator is 0 (AN1-F01).
    """
    val = round_half_up(score_sum / n, 4) if n else ""
    num = round_half_up(score_sum, 6)
    return row(kpi, scope, dn, dk, "score_mean", "score", "R", val, num, str(n), "", excluded,
               (_small(n), {"NUM_ROUNDED"}, *flags))


def s_pct(kpi, scope, dn, dk, measure, hist, p, excluded=None, flags=()):
    v, n = nearest_rank(hist, p)
    return row(kpi, scope, dn, dk, measure, "days", "S", "" if v is None else str(v), "", "", str(n), excluded,
               (_small(n), *flags))


def a_row(kpi, scope, dn, dk, measure, unit, value, excluded=None, flags=(), cls="A"):
    return row(kpi, scope, dn, dk, measure, unit, cls, value, "", "", "", excluded, flags)


# ---------------------------------------------------------------- months (GR-07)
def month_range(first: str, last: str) -> list[str]:
    y, m = int(first[:4]), int(first[5:7])
    out = []
    while f"{y:04d}-{m:02d}" <= last:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def month_flags(month: str, all_orders: int, days_with_orders: int, scope: str) -> set[str]:
    f: set[str] = set()
    if month < CORE_FIRST or month > CORE_LAST:
        f.add("BOUNDARY")
    else:
        dim = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
        f.add("PARTIAL" if days_with_orders < dim else "FULL")
    if all_orders == 0:
        f.add("MISSING")
    if scope == "DELIVERED" and month == CORE_LAST:
        f.add("IN_TRANSIT_RISK")
    return f


# ---------------------------------------------------------------- review helper (P-08)
def score_parts(rows) -> tuple[Fraction, int, int, int]:
    """rows: dicts with n_rev_ok, orders, rev_sum, low_orders. Returns (Σ order means, eligible, low, population)."""
    total, eligible, low, population = Fraction(0), 0, 0, 0
    for r in rows:
        population += r["orders"]
        if r["n_rev_ok"] > 0:
            total += Fraction(r["rev_sum"], r["n_rev_ok"])
            eligible += r["orders"]
            low += r["low_orders"]
    return total, eligible, low, population


# ---------------------------------------------------------------- assembly
def build(res: dict) -> dict:
    """Return {'kpi_overall.csv': rows, ...} plus 'checks' (reconciliation facts for evidence)."""
    dims = {(r["scope"], r["dim_name"], r["dim_key"]): r for r in res["10_order_dims"]}
    ref = res["12_ref01"][0]
    ex = res["33_exclusions"][0]
    cover = {r["month"]: r["days_with_orders"] for r in res["13_month_coverage"]}
    zero = {"orders": 0, "orders_valid_price": 0, "gmv_cents": 0, "items": 0, "bad_price_items": 0, "customers": 0}

    def d(scope, dn, dk):
        return dims.get((scope, dn, dk), zero)

    tot_all, tot_dl = d("ALL", "total", "ALL"), d("DELIVERED", "total", "ALL")
    valid_months = sorted(k for (s, dn, k) in dims if s == "ALL" and dn == "month" and k is not None)
    months = month_range(valid_months[0], valid_months[-1]) if valid_months else []
    all_month_orders = {m: d("ALL", "month", m)["orders"] for m in months}
    mflags = {(m, s): month_flags(m, all_month_orders[m], cover.get(m, 0), s)
              for m in months for s in ("ALL", "DELIVERED")}

    overall, monthly, category, state, deliv = [], [], [], [], []

    # KPI-01..06 (overall)
    overall.append(a_row("KPI-01", "ALL", "total", "ALL", "orders", "count", str(tot_all["orders"])))
    for r in sorted(res["11_status"], key=lambda r: r["status"]):
        overall.append(a_row("KPI-02", "ALL", "status", r["status"], "orders", "count", str(r["orders"])))
        overall.append(r_count("KPI-02", "ALL", "status", r["status"], "share", r["orders"], tot_all["orders"]))
    overall.append(a_row("KPI-03", "DELIVERED", "total", "ALL", "orders", "count", str(tot_dl["orders"])))
    overall.append(a_row("KPI-04", "DELIVERED", "total", "ALL", "gmv", "src_ccy", money(tot_dl["gmv_cents"]),
                         excluded=tot_dl["bad_price_items"]))
    overall.append(r_aov("KPI-05", "DELIVERED", "total", "ALL", tot_dl["gmv_cents"], tot_dl["orders_valid_price"],
                         excluded=tot_dl["orders"] - tot_dl["orders_valid_price"]))
    overall.append(a_row("KPI-06", "DELIVERED", "total", "ALL", "items", "count", str(tot_dl["items"])))
    # REF-01 (reference, not a KPI)
    ppf = ref["price_cents"] + ref["freight_cents"]
    overall += [
        a_row("REF-01", "DELIVERED", "total", "ALL", "price", "src_ccy", money(ref["price_cents"]),
              excluded=ref["bad_price_items"]),
        a_row("REF-01", "DELIVERED", "total", "ALL", "freight", "src_ccy", money(ref["freight_cents"]),
              excluded=ref["bad_freight_items"]),
        a_row("REF-01", "DELIVERED", "total", "ALL", "price_plus_freight", "src_ccy", money(ppf)),
        a_row("REF-01", "DELIVERED", "total", "ALL", "payment", "src_ccy", money(ref["pay_cents"]),
              excluded=ref["bad_pay_rows"]),
        a_row("REF-01", "DELIVERED", "total", "ALL", "payment_minus_price_plus_freight", "src_ccy",
              money(ref["pay_cents"] - ppf)),
    ]

    # KPI-07 monthly (every calendar month in range, both scopes)
    for m in months:
        a, dl = d("ALL", "month", m), d("DELIVERED", "month", m)
        fa, fd = mflags[(m, "ALL")], mflags[(m, "DELIVERED")]
        monthly.append(a_row("KPI-07", "ALL", "month", m, "orders", "count", str(a["orders"]), flags=(fa,)))
        monthly.append(a_row("KPI-07", "DELIVERED", "month", m, "orders", "count", str(dl["orders"]), flags=(fd,)))
        monthly.append(a_row("KPI-07", "DELIVERED", "month", m, "gmv", "src_ccy", money(dl["gmv_cents"]),
                             excluded=dl["bad_price_items"], flags=(fd,)))
        monthly.append(r_aov("KPI-07", "DELIVERED", "month", m, dl["gmv_cents"], dl["orders_valid_price"],
                             excluded=dl["orders"] - dl["orders_valid_price"], flags=(fd,)))
        monthly.append(a_row("KPI-07", "DELIVERED", "month", m, "items", "count", str(dl["items"]), flags=(fd,)))

    # KPI-08 category + KPI-12 category (FR-04)
    total_gmv = tot_dl["gmv_cents"]
    cat_rev: dict[str, list] = {}
    for r in res["21_category_review"]:
        cat_rev.setdefault(r["cat_key"], []).append(r)
    for r in sorted(res["20_category"], key=lambda r: r["cat_key"].encode("utf-8")):
        k = r["cat_key"]
        tf = {"TRANSLATION_MISSING"} if r["tr_missing"] else set()
        category.append(a_row("KPI-08", "DELIVERED", "category", k, "gmv", "src_ccy", money(r["gmv_cents"]),
                              excluded=r["bad_price_items"], flags=(tf,)))
        category.append(a_row("KPI-08", "DELIVERED", "category", k, "items", "count", str(r["items"]), flags=(tf,)))
        category.append(a_row("KPI-08", "DELIVERED", "category", k, "orders_containing", "count",
                              str(r["orders_containing"]), flags=(tf,), cls="N"))
        category.append(r_share("KPI-08", "DELIVERED", "category", k, "gmv_share", r["gmv_cents"], total_gmv,
                                flags=(tf,)))
        s, n, _low, pop = score_parts(cat_rev.get(k, []))
        category.append(r_score("KPI-12", "DELIVERED", "category", k, s, n, excluded=pop - n, flags=(tf,)))
    category.append(a_row("KPI-08", "DELIVERED", "total", "ALL", "orders_containing", "count",
                          str(ex["dl_orders_with_items"]), cls="N"))

    # KPI-09 state (A measures per scope; customers N, DELIVERED)
    for (s, dn, k), r in sorted(dims.items(), key=lambda kv: (kv[0][0], (kv[0][2] or "").encode("utf-8"))):
        if dn != "state":
            continue
        state.append(a_row("KPI-09", s, "state", k, "orders", "count", str(r["orders"])))
        if s == "DELIVERED":
            state.append(a_row("KPI-09", s, "state", k, "gmv", "src_ccy", money(r["gmv_cents"]),
                               excluded=r["bad_price_items"]))
            state.append(a_row("KPI-09", s, "state", k, "items", "count", str(r["items"])))
            state.append(r_aov("KPI-09", s, "state", k, r["gmv_cents"], r["orders_valid_price"],
                               excluded=r["orders"] - r["orders_valid_price"]))
            state.append(a_row("KPI-09", s, "state", k, "customers", "count", str(r["customers"]), cls="N"))
    state.append(a_row("KPI-09", "DELIVERED", "total", "ALL", "customers", "count", str(tot_dl["customers"]), cls="N"))

    # KPI-10..14 (DELIVERED)
    hist: dict[tuple, dict[int, int]] = {}
    for r in res["30_delivery_days"]:
        hist.setdefault((r["dim_name"], r["dim_key"]), {})[r["deliv_days"]] = r["orders"]
    ont = {(r["dim_name"], r["dim_key"]): r for r in res["31_delivery_ontime"]}
    rev: dict[tuple, list] = {}
    for r in res["32_review"]:
        rev.setdefault((r["dim_name"], r["dim_key"]), []).append(r)
    zero_ont = {"population": 0, "k10_n": 0, "k10_days_sum": 0, "k11_n": 0, "on_time_n": 0}

    def delivery_rows(dn, dk, flags, sink):
        o = ont.get((dn, dk), zero_ont)
        h = hist.get((dn, dk), {})
        ex10, ex11 = o["population"] - o["k10_n"], o["population"] - o["k11_n"]
        sink.append(r_days("KPI-10", "DELIVERED", dn, dk, o["k10_days_sum"], o["k10_n"], ex10, (flags,)))
        sink.append(s_pct("KPI-10", "DELIVERED", dn, dk, "days_p50", h, P50, ex10, (flags,)))
        sink.append(s_pct("KPI-10", "DELIVERED", dn, dk, "days_p90", h, P90, ex10, (flags,)))
        sink.append(r_count("KPI-11", "DELIVERED", dn, dk, "on_time_rate", o["on_time_n"], o["k11_n"], ex11, (flags,)))
        s, n, low, pop = score_parts(rev.get((dn, dk), []))
        sink.append(r_score("KPI-12", "DELIVERED", dn, dk, s, n, pop - n, (flags,)))
        sink.append(r_count("KPI-13", "DELIVERED", dn, dk, "low_score_rate", low, n, pop - n, (flags,)))
        if sum(h.values()) != o["k10_n"]:
            raise AssertionError(f"KPI-10 histogram/population mismatch at {dn}={dk}")

    delivery_rows("total", "ALL", set(), deliv)
    for m in months:
        delivery_rows("month", m, mflags[(m, "DELIVERED")], deliv)
    for (dn, dk) in sorted((k for k in ont if k[0] == "state"), key=lambda k: k[1].encode("utf-8")):
        delivery_rows(dn, dk, set(), state)
    for g in ("ON_TIME", "LATE"):
        s, n, low, pop = score_parts(rev.get(("ontime_group", g), []))
        deliv.append(r_score("KPI-14", "DELIVERED", "ontime_group", g, s, n, pop - n))
        deliv.append(r_count("KPI-14", "DELIVERED", "ontime_group", g, "low_score_rate", low, n, pop - n))

    ledger = build_ledger(res, tot_all, tot_dl)
    checks = reconciliation(res, dims, months, tot_dl, ex)
    return {"kpi_overall.csv": overall, "kpi_monthly.csv": monthly, "kpi_category.csv": category,
            "kpi_state.csv": state, "kpi_delivery_review.csv": deliv,
            "exclusion_ledger.csv": ledger, "data_dictionary.csv": DATA_DICTIONARY, "checks": checks}


def build_ledger(res, tot_all, tot_dl) -> list[dict]:
    ex, ref = res["33_exclusions"][0], res["12_ref01"][0]

    def L(kpi, scope, code, action, grain, count):
        return {"kpi_id": kpi, "scope": scope, "reason_code": code, "action": action, "grain": grain,
                "count": str(count)}

    bad_price, no_price = tot_dl["bad_price_items"], tot_dl["orders"] - tot_dl["orders_valid_price"]
    dl = ex["dl_n"]
    date_codes = [("EX-PURCHASE-DATE", ex["dl_ex_purchase_date"]), ("EX-DELIV-DATE", ex["dl_ex_deliv_date"])]
    rv_codes = [L(None, None, "EX-REVIEW-SCORE", "EXCLUDE", "review_row", ex["dl_ex_review_score_rows"]),
                L(None, None, "EX-NO-REVIEW", "EXCLUDE", "order", ex["dl_ex_no_review"]),
                L(None, None, "FL-REVIEW-BEFORE-PURCHASE", "FLAG", "review_row", ex["dl_fl_review_before_purchase"])]
    out = [
        L("KPI-01", "ALL", "EXCL_DISTINCT", "EXCLUDE", "order", 0),
        L("KPI-02", "ALL", "EXCL_DISTINCT", "EXCLUDE", "order", 0),
        L("KPI-03", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", 0),
        L("KPI-04", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", bad_price),
        L("KPI-04", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "item", bad_price),
        L("KPI-05", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", bad_price),
        L("KPI-05", "DELIVERED", "EX-NO-VALID-PRICE", "EXCLUDE", "order", no_price),
        L("KPI-05", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", no_price),
        L("KPI-06", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "item", 0),
        L("KPI-07", "ALL", "EX-PURCHASE-DATE", "EXCLUDE", "order", ex["all_ex_purchase_date"]),
        L("KPI-07", "ALL", "EXCL_DISTINCT", "EXCLUDE", "order", ex["all_ex_purchase_date"]),
        L("KPI-07", "DELIVERED", "EX-PURCHASE-DATE", "EXCLUDE", "order", ex["dl_ex_purchase_date"]),
        L("KPI-07", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", bad_price),
        L("KPI-07", "DELIVERED", "EX-NO-VALID-PRICE", "EXCLUDE", "order", no_price),
        L("KPI-07", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order",
          no_price + ex["dl_ex_purchase_date_with_price"]),
        L("KPI-08", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", bad_price),
        L("KPI-08", "DELIVERED", "FL-UNCATEGORIZED", "BUCKET", "item", ex["dl_fl_uncategorized"]),
        L("KPI-08", "DELIVERED", "FL-TRANSLATION-MISSING", "FLAG", "item", ex["dl_fl_translation_missing"]),
        L("KPI-08", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "item", bad_price),
        L("KPI-09", "ALL", "EXCL_DISTINCT", "EXCLUDE", "order", 0),
        L("KPI-09", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", bad_price),
        L("KPI-09", "DELIVERED", "EX-NO-VALID-PRICE", "EXCLUDE", "order", no_price),
        L("KPI-09", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", no_price),
    ]
    for code, c in date_codes:
        out.append(L("KPI-10", "DELIVERED", code, "EXCLUDE", "order", c))
    out += [L("KPI-10", "DELIVERED", "EX-NEG-DAYS", "EXCLUDE", "order", ex["dl_ex_neg_days"]),
            L("KPI-10", "DELIVERED", "FL-DELIV-BEFORE-CARRIER", "FLAG", "order", ex["dl_fl_deliv_before_carrier"]),
            L("KPI-10", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", dl - ex["dl_k10_n"])]
    for code, c in date_codes + [("EX-EST-DATE", ex["dl_ex_est_date"]), ("EX-NEG-DAYS", ex["dl_ex_neg_days"])]:
        out.append(L("KPI-11", "DELIVERED", code, "EXCLUDE", "order", c))
    out += [L("KPI-11", "DELIVERED", "FL-DELIV-BEFORE-CARRIER", "FLAG", "order", ex["dl_fl_deliv_before_carrier"]),
            L("KPI-11", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", dl - ex["dl_k11_n"])]
    for kpi in ("KPI-12", "KPI-13"):
        out += [dict(r, kpi_id=kpi, scope="DELIVERED") for r in rv_codes]
        out.append(L(kpi, "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", ex["dl_ex_no_review"]))
    for code, c in date_codes + [("EX-EST-DATE", ex["dl_ex_est_date"]), ("EX-NEG-DAYS", ex["dl_ex_neg_days"])]:
        out.append(L("KPI-14", "DELIVERED", code, "EXCLUDE", "order", c))
    out += [dict(r, kpi_id="KPI-14", scope="DELIVERED") for r in rv_codes]
    out += [L("KPI-14", "DELIVERED", "EXCL_DISTINCT", "EXCLUDE", "order", dl - ex["dl_k14_n"]),
            L("REF-01", "DELIVERED", "EX-PRICE-FMT", "EXCLUDE", "item", ref["bad_price_items"]),
            L("REF-01", "DELIVERED", "EX-FREIGHT-FMT", "EXCLUDE", "item", ref["bad_freight_items"]),
            L("REF-01", "DELIVERED", "EX-PAY-FMT", "EXCLUDE", "payment_row", ref["bad_pay_rows"])]
    # REF-01 is a reference, not a KPI (§5.1); its measures mix item and payment_row grains, so no single
    # population exists for an EXCL_DISTINCT row (§8.3 requires EXCL_DISTINCT per KPI). Disclosed in the report.
    return out


def reconciliation(res, dims, months, tot_dl, ex) -> dict:
    """Developer-side same-unit reconciliation facts (FR-01). Not an independent check."""
    def s(scope, dn, field):
        return sum(r[field] for (sc, d, k), r in dims.items() if sc == scope and d == dn and k is not None)

    def inv(scope, field):
        r = dims.get((scope, "month", None))
        return r[field] if r else 0

    out = {}
    for scope in ("ALL", "DELIVERED"):
        t = dims[(scope, "total", "ALL")]
        for f in ("orders", "gmv_cents", "items"):
            out[f"{scope}.month.{f}"] = {"months_sum": s(scope, "month", f), "invalid_purchase_date": inv(scope, f),
                                          "total": t[f], "ok": s(scope, "month", f) + inv(scope, f) == t[f]}
            out[f"{scope}.state.{f}"] = {"states_sum": s(scope, "state", f), "total": t[f],
                                          "ok": s(scope, "state", f) == t[f]}
    cat = res["20_category"]
    out["DELIVERED.category.gmv_cents"] = {"sum": sum(r["gmv_cents"] for r in cat), "total": tot_dl["gmv_cents"],
                                           "ok": sum(r["gmv_cents"] for r in cat) == tot_dl["gmv_cents"]}
    out["DELIVERED.category.items"] = {"sum": sum(r["items"] for r in cat), "total": tot_dl["items"],
                                       "ok": sum(r["items"] for r in cat) == tot_dl["items"]}
    oc = sum(r["orders_containing"] for r in cat)
    out["DELIVERED.category.orders_containing"] = {"sum_over_categories": oc,
                                                   "distinct_orders_with_items": ex["dl_orders_with_items"],
                                                   "multi_category_overcount": oc - ex["dl_orders_with_items"]}
    status_sum = sum(r["orders"] for r in res["11_status"])
    out["KPI-02.status_sum"] = {"sum": status_sum, "total": dims[("ALL", "total", "ALL")]["orders"],
                                "ok": status_sum == dims[("ALL", "total", "ALL")]["orders"]}
    return out


def _dd(kpi, measure, unit, cls, population, grain, ref):
    return {"kpi_id": kpi, "measure": measure, "unit": unit, "class": cls, "population": population,
            "excluded_grain": grain, "definition_ref": ref, "spec_version": SPEC_VERSION}


DL = "DELIVERED orders"
DATA_DICTIONARY = [
    _dd("KPI-01", "orders", "count", "A", "all orders (raw_orders rows)", "", "§5.1 KPI-01"),
    _dd("KPI-02", "orders", "count", "A", "all orders by order_status", "", "§5.1 KPI-02"),
    _dd("KPI-02", "share", "ratio", "R", "status orders / KPI-01", "", "§5.1 KPI-02"),
    _dd("KPI-03", "orders", "count", "A", DL, "", "§5.1 KPI-03"),
    _dd("KPI-04", "gmv", "src_ccy", "A", "valid-price items of DELIVERED orders; merchandise value, not company revenue",
        "item", "§5.1 KPI-04, P-14"),
    _dd("KPI-05", "aov", "src_ccy", "R", "DELIVERED orders with >=1 valid-price item", "order", "§5.1 KPI-05, D25"),
    _dd("KPI-06", "items", "count", "A", "all item rows of DELIVERED orders (not distinct products; price validity "
        "not applied)", "", "§5.1 KPI-06, P-18"),
    _dd("KPI-07", "orders", "count", "A", "orders by valid purchase month (ALL / DELIVERED); invalid purchase dates "
        "belong to no month (ledger EX-PURCHASE-DATE)", "order", "§5.1 KPI-07, GR-07"),
    _dd("KPI-07", "gmv", "src_ccy", "A", "KPI-04 by purchase month", "item", "§5.1 KPI-07"),
    _dd("KPI-07", "aov", "src_ccy", "R", "KPI-05 by purchase month", "order", "§5.1 KPI-07"),
    _dd("KPI-07", "items", "count", "A", "KPI-06 by purchase month", "", "§5.1 KPI-07"),
    _dd("KPI-08", "gmv", "src_ccy", "A", "valid-price items of DELIVERED orders by category", "item", "§5.1 KPI-08"),
    _dd("KPI-08", "items", "count", "A", "item rows of DELIVERED orders by category", "", "§5.1 KPI-08"),
    _dd("KPI-08", "orders_containing", "count", "N", "DELIVERED orders containing the category; multi-category orders "
        "count in each category; not additive (total row computed independently)", "", "§5.1 KPI-08, P-13"),
    _dd("KPI-08", "gmv_share", "ratio", "R", "category gmv / KPI-04", "item", "§5.1 KPI-08"),
    _dd("KPI-09", "orders", "count", "A", "orders by customer_state (ALL / DELIVERED); unmatched -> (unknown)", "",
        "§5.1 KPI-09"),
    _dd("KPI-09", "gmv", "src_ccy", "A", "KPI-04 by customer_state", "item", "§5.1 KPI-09"),
    _dd("KPI-09", "items", "count", "A", "KPI-06 by customer_state", "", "§5.1 KPI-09"),
    _dd("KPI-09", "aov", "src_ccy", "R", "KPI-05 by customer_state", "order", "§5.1 KPI-09"),
    _dd("KPI-09", "customers", "count", "N", "distinct customer_unique_id of DELIVERED orders; not additive across "
        "states (total row computed independently)", "", "§5.1 KPI-09, D27"),
    _dd("KPI-10", "days_mean", "days", "R", "DELIVERED orders with valid purchase and delivered dates and days >= 0 "
        "(estimated date not required)", "order", "§5.1 KPI-10, FR-03"),
    _dd("KPI-10", "days_p50", "days", "S", "same as days_mean; nearest rank", "order", "§5.1 KPI-10, GR-09"),
    _dd("KPI-10", "days_p90", "days", "S", "same as days_mean; nearest rank", "order", "§5.1 KPI-10, GR-09"),
    _dd("KPI-11", "on_time_rate", "ratio", "R", "KPI-10 population that also has a valid estimated date (P-06)",
        "order", "§5.1 KPI-11, P-06"),
    _dd("KPI-12", "score_mean", "score", "R", "DELIVERED orders with >=1 valid score; per-order mean, weight 1; "
        "category rows: orders containing the category, multi-category orders count in each, not additive or "
        "averageable across categories", "order", "§5.1 KPI-12, P-08, FR-04"),
    _dd("KPI-13", "low_score_rate", "ratio", "R", "same as KPI-12; exact order mean <= 2", "order", "§5.1 KPI-13, P-17"),
    _dd("KPI-14", "score_mean", "score", "R", "KPI-11 and KPI-12 eligible orders by ON_TIME / LATE", "order",
        "§5.1 KPI-14"),
    _dd("KPI-14", "low_score_rate", "ratio", "R", "same as KPI-14 score_mean", "order", "§5.1 KPI-14"),
    _dd("REF-01", "price", "src_ccy", "A", "valid-price items of DELIVERED orders (reference, not a KPI)", "item",
        "§5.1 REF-01, P-14"),
    _dd("REF-01", "freight", "src_ccy", "A", "valid freight of DELIVERED order items", "item", "§5.1 REF-01"),
    _dd("REF-01", "price_plus_freight", "src_ccy", "A", "price + freight", "", "§5.1 REF-01"),
    _dd("REF-01", "payment", "src_ccy", "A", "valid Raw payment_value records of DELIVERED orders; business "
        "composition not inferred", "payment_row", "§5.1 REF-01, P-14"),
    _dd("REF-01", "payment_minus_price_plus_freight", "src_ccy", "A", "payment - (price + freight)", "",
        "§5.1 REF-01"),
]
