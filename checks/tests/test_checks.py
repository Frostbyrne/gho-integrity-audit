"""Synthetic sanity tests: each check must fire on a planted error and stay silent on the
matching legitimate case. Run: python checks/tests/test_checks.py"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lib  # noqa: E402
import units  # noqa: E402

_id = [1000]


def rec(code="IND", loc="AAA", year=2010, value=None, nv=None, low=None, high=None, sex=None,
        dims=(), ds=None, comments=None, sdt="COUNTRY", begin=None, end=None):
    _id[0] += 1
    d = dict(Id=_id[0], IndicatorCode=code, SpatialDimType=sdt, SpatialDim=loc, TimeDimType="YEAR",
             TimeDim=str(year), TimeDimInt=year, Value=value, NumericValue=nv, Low=low, High=high,
             DataSourceDimType="DATASOURCE" if ds else None, DataSourceDim=ds, Comments=comments,
             TimeDimensionBegin=begin or f"{year}-01-01", TimeDimensionEnd=end or f"{year}-12-31",
             Dim1Type=None, Dim1=None, Dim2Type=None, Dim2=None, Dim3Type=None, Dim3=None)
    alld = ([("SEX", {"B": "SEX_BTSX", "M": "SEX_MLE", "F": "SEX_FMLE"}[sex])] if sex else []) + list(dims)
    for k, (t, v) in enumerate(alld, 1):
        d[f"Dim{k}Type"] = t; d[f"Dim{k}"] = v
    return d


def frame(rows):
    df = pd.DataFrame(rows)
    for c in ["NumericValue", "Low", "High"]:
        df[c] = df[c].astype(float)
    return lib.prep(df)


def ids(flags):
    return set(",".join(flags["Ids"]).split(",")) if len(flags) else set()


FAILS = []


def expect(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def test_parsing():
    p = lib.parse_value("58 000 [ 28 000- 100 000]")
    expect("parse thousands-space", p["p"][0] == 58000 and p["l"][0] == 28000 and p["h"][0] == 100000 and p["u"] == 1000)
    p = lib.parse_value("9.9 [-0.5 - 1.2]")
    expect("parse negative CI", p["l"][0] == -0.5 and p["h"][0] == 1.2 and abs(p["u"] - 0.1) < 1e-12)
    p = lib.parse_value("17,453")
    expect("parse comma ambiguous", p["p"][0] == 17453 and p["p"][2] == 17.453)
    p = lib.parse_value("<0.1 [<0.1 - <0.1]")
    expect("parse censored", p["p"][4] is True)
    p = lib.parse_value("… [27-42]")
    expect("parse missing marker", p["missing"] and p["l"][0] == 27)
    p = lib.parse_value("592,361")
    expect("parse thousands comma", p["p"][0] == 592361 and p["u"] == 1)


def test_units():
    c = units.classify
    expect("unit pct", c("Stunting prevalence among children under 5 years of age (% height-for-age <-2 SD)")[0] == "percent")
    expect("unit threshold % not unit", c("Population with spending greater than 25% of total budget")[0] != "percent")
    expect("unit per_n", c("Age-standardized suicide rates (per 100 000 population)")[0] == "per_n")
    expect("unit per_n quote", c("Lead attributable DALYs per 100'000 children")[0] == "per_n")
    expect("unit count", c("Number of maternal deaths")[0] == "count")
    expect("unit change excluded", c("Annual change in X (%)")[0] == "signed_or_change")
    expect("unit currency", c("Most sold brand of cigarettes - price in US$ at official exchange rates")[0] == "currency")
    expect("unit tax pct", c("Taxes as a % of price: import duties")[0] == "percent")
    expect("unit unclassified", c("Existence of a national plan")[0] == "unclassified")


def test_A():
    rows = [
        rec(value="5.0 [6.0-4.0]", nv=5.0, low=6.0, high=4.0),            # A1 fire (and A2)
        rec(value="5.0 [4.0-6.0]", nv=5.0, low=4.0, high=6.0),            # clean
        rec(value="24.09 [23.94-23.97]", nv=24.09, low=23.94, high=23.97),  # A2 fire
        rec(value="50.0 [48.5 - 51.5]", nv=50.023067, low=48.456345, high=51.45492),  # display rounding: no A2/A4
        rec(value="23.98 [23.94-23.97]", nv=23.98, low=23.94, high=23.97),  # within 1 unit: no A2
        rec(value="101.3", nv=101.3),                                      # A3 pct fire
        rec(value="100", nv=100.004),                                      # A3 pct: display rounding, no fire
        rec(value="-2", nv=-2.0),                                          # A3 pct fire
        rec(value="24", nv=0.24),                                          # A4 fire (scaling)
        rec(value="17,453", nv=17.453),                                    # A4 ANOMALY decimal comma
        rec(value="91.90938245", nv=91.90939),                             # A4 no fire (NumericValue truncated)
        rec(value="… [27-42]", nv=0.0, low=27.0, high=42.0),              # A4 missing marker + A2
        rec(value="7.2 [5.8-.09]", nv=7.2, low=0.09, high=5.8),           # A4: high display .09? -> mismatch on high
        rec(value="58 000 [28 000-100 000]", nv=58123.0, low=28000.0, high=100000.0),  # no A4 (sig-fig rounding)
        rec(value="…", nv=5.0),                                            # A4 missing marker with nonzero value
        rec(value=" -", nv=0.0),                                           # '-' for zero: convention, silent
    ]
    df = frame(rows)
    I = df.Id.astype(str).tolist()
    a1 = lib.check_A1(df); a2 = lib.check_A2(df); a3 = lib.check_A3(df, "pct"); a4 = lib.check_A4(df)
    expect("A1 fires on Low>High", ids(a1) == {I[0]})
    expect("A2 fires on CI exclusion", I[2] in ids(a2) and I[11] in ids(a2))
    expect("A2 silent on display rounding / 1-unit", not ({I[1], I[3], I[4], I[13]} & ids(a2)))
    expect("A3 fires >100 and <0", {I[5], I[7]} <= ids(a3))
    expect("A3 silent on rounding to 100", I[6] not in ids(a3))
    e = a4[a4.cls == "ERROR"]; an = a4[a4.cls == "ANOMALY"]
    expect("A4 fires on 100x display", I[8] in ids(e) and "10^" in e[e.Ids == I[8]].evidence.iloc[0])
    expect("A4 decimal comma -> ANOMALY", I[9] in ids(an) and I[9] not in ids(e))
    expect("A4 silent on truncated NumericValue", I[10] not in ids(a4))
    mm = ids(e[e.subtype == "missing_marker"])
    expect("A4 missing marker (nonzero) fires, '-'/0 silent", I[14] in mm and I[15] not in mm and I[11] not in mm)
    expect("A4 silent on clean/sig-fig", not ({I[1], I[3], I[13]} & ids(a4)))
    expect("A3 nonneg", len(lib.check_A3(frame([rec(value="-1", nv=-1.0), rec(value="3", nv=3.0)]), "nonneg")) == 1)
    expect("A3 prob", len(lib.check_A3(frame([rec(value="1.2", nv=1.2), rec(value="0.3", nv=0.3)]), "prob")) == 1)


def test_B1():
    rows = [rec(loc="AAA", value="5", nv=5.0), rec(loc="AAA", value="6", nv=6.0),          # fire
            rec(loc="BBB", value="5", nv=5.0), rec(loc="BBB", value="5.0", nv=5.0),        # same value: silent
            rec(loc="CCC", value="5", nv=5.0, ds="S1"), rec(loc="CCC", value="6", nv=6.0, ds="S2"),  # different ds: silent
            rec(loc="DDD", value="5", nv=5.0, comments="Survey A"), rec(loc="DDD", value="7", nv=7.0, comments="Survey B")]
    df = frame(rows)
    f = lib.check_B1(df)
    expect("B1 fires on conflicting duplicate", len(f) == 2 and set(f.SpatialDim) == {"AAA", "DDD"})
    expect("B1 subtype comments_differ", f[f.SpatialDim == "DDD"].subtype.iloc[0] == "comments_differ")


def test_B2_B3():
    rows = [
        rec(loc="AAA", sex="B", value="12.0", nv=12.0), rec(loc="AAA", sex="M", value="10.0", nv=10.0), rec(loc="AAA", sex="F", value="11.0", nv=11.0),  # fire
        rec(loc="BBB", sex="B", value="10.5", nv=10.5), rec(loc="BBB", sex="M", value="10.0", nv=10.0), rec(loc="BBB", sex="F", value="11.0", nv=11.0),  # ok
        rec(loc="CCC", sex="B", value="11.1", nv=11.1), rec(loc="CCC", sex="M", value="10.0", nv=10.0), rec(loc="CCC", sex="F", value="11.0", nv=11.0),  # 1 unit: ok
        rec(loc="DDD", sex="B", value="5", nv=5.0, dims=[("AGEGROUP", "A1")]), rec(loc="DDD", sex="M", value="1", nv=1.0, dims=[("AGEGROUP", "A2")]),
        rec(loc="DDD", sex="F", value="1", nv=1.0, dims=[("AGEGROUP", "A2")]),  # dims differ: no triple
    ]
    df = frame(rows)
    f = lib.check_B2(df)
    expect("B2 fires only on AAA", list(f.SpatialDim) == ["AAA"])
    rows = [
        rec(loc="AAA", sex="B", value="1000", nv=1000.0), rec(loc="AAA", sex="M", value="400", nv=400.0), rec(loc="AAA", sex="F", value="500", nv=500.0),  # fire
        rec(loc="BBB", sex="B", value="1000", nv=1000.0), rec(loc="BBB", sex="M", value="497", nv=497.0), rec(loc="BBB", sex="F", value="500", nv=500.0),  # 0.3%: ok
        rec(loc="CCC", sex="B", value="3", nv=3.0), rec(loc="CCC", sex="M", value="1", nv=1.0), rec(loc="CCC", sex="F", value="1", nv=1.0),  # 1 < 2 units: ok
        rec(loc="EEE", sex="B", value="58 000 [50 000-60 000]", nv=58000.0), rec(loc="EEE", sex="M", value="28 000 [20 000-30 000]", nv=28000.0),
        rec(loc="EEE", sex="F", value="29 000 [20 000-30 000]", nv=29000.0),  # rounded to thousands: ok
    ]
    f = lib.check_B3(frame(rows))
    expect("B3 fires only on AAA", list(f.SpatialDim) == ["AAA"] and (f.cls == "LIKELY ERROR").all())


def test_pairs():
    sub = frame([rec(code="SEV", loc="AAA", value="6.0", nv=6.0), rec(code="SEV", loc="BBB", value="2.0", nv=2.0),
                 rec(code="SEV", loc="CCC", value="5.1", nv=5.1)])
    sup = frame([rec(code="ANY", loc="AAA", value="5.0", nv=5.0), rec(code="ANY", loc="BBB", value="9.0", nv=9.0),
                 rec(code="ANY", loc="CCC", value="5.0", nv=5.0)])
    pair = dict(check="B5", pair_id="t", kind="indicator", scale_sub=1, sub_label="severe", sup_label="any", rationale="test")
    f, n = lib.check_pair(sub, sup, pair)
    expect("B5 fires only on AAA (CCC within 1 unit)", list(f.SpatialDim) == ["AAA"] and n == 3)
    # survey disambiguation via Comments
    sub = frame([rec(code="SEV", loc="AAA", value="6.0", nv=6.0, comments="S1"), rec(code="SEV", loc="AAA", value="1.0", nv=1.0, comments="S2")])
    sup = frame([rec(code="ANY", loc="AAA", value="8.0", nv=8.0, comments="S1"), rec(code="ANY", loc="AAA", value="4.0", nv=4.0, comments="S2")])
    f, n = lib.check_pair(sub, sup, pair)
    expect("B5 joins same survey via Comments (no cross-survey FP)", len(f) == 0 and n == 2)


def test_dim_pair():
    rows = [rec(code="G", loc="AAA", value="100", nv=100.0, dims=[("GHECAUSES", "ALL")]),
            rec(code="G", loc="AAA", value="40", nv=40.0, dims=[("GHECAUSES", "C1")]),
            rec(code="G", loc="AAA", value="120", nv=120.0, dims=[("GHECAUSES", "C2")]),   # fire
            rec(code="G", loc="BBB", value="10", nv=10.0, dims=[("GHECAUSES", "ALL")]),
            rec(code="G", loc="BBB", value="9", nv=9.0, dims=[("GHECAUSES", "C2")])]
    df = frame(rows)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from run_checks import with_dims_other
    d2 = with_dims_other(df, "GHECAUSES")
    pair = dict(check="B4", pair_id="t", kind="dim", scale_sub=1, sub_label="cause", sup_label="all", rationale="t")
    f, n = lib.check_pair(d2[d2._dimval != "ALL"], d2[d2._dimval == "ALL"], pair)
    expect("B4 dim pair fires on cause > all causes only", n == 3 and len(f) == 1 and "120" in f["values"].iloc[0])


def test_B6():
    rows = [rec(loc=c, value=f"{v:.1f}", nv=v) for c, v in zip("ABCDEFGHIJ", [10, 11, 12, 13, 14, 15, 16, 17, 18, 19.0])]
    rows += [rec(loc="R1", sdt="REGION", value="25.0", nv=25.0), rec(loc="R2", sdt="REGION", value="15.0", nv=15.0),
             rec(loc="R3", sdt="REGION", value="30.0", nv=30.0)]
    df = frame(rows)
    mem = {"R1": set("ABCDEFGHIJ"), "R2": set("ABCDEFGHIJ"), "R3": set("ABCDEFGHIJKLMNOPQRST")}  # R3: 50% coverage
    f = lib.check_B6(df, mem)
    expect("B6 fires on R1 only (R3 coverage < 90%)", list(f.SpatialDim) == ["R1"] and (f.cls == "ANOMALY").all())


def test_C1():
    rows = []
    for y, v in zip(range(2000, 2006), [12.0, 13.0, 130.0, 14.0, 15.0, 16.0]):   # fire at 2002
        rows.append(rec(loc="AAA", year=y, value=f"{v:.1f}", nv=v))
    for y, v in zip(range(2000, 2006), [12.0, 13.0, 30.0, 14.0, 15.0, 16.0]):    # x2.3: silent
        rows.append(rec(loc="BBB", year=y, value=f"{v:.1f}", nv=v))
    for y, v in zip(range(2000, 2006), [12.0, 13.0, 130.0, 140.0, 150.0, 160.0]):  # level shift no revert: silent
        rows.append(rec(loc="CCC", year=y, value=f"{v:.1f}", nv=v))
    for y, v in zip(range(2000, 2004), [1.0, 10.0, 1.0, 1.0]):                   # small integers: guard
        rows.append(rec(loc="DDD", year=y, value=f"{v:.0f}", nv=v))
    for y, v in zip([2000, 2002, 2004], [12.0, 130.0, 14.0]):                    # gaps (not t+-1): silent
        rows.append(rec(loc="EEE", year=y, value=f"{v:.1f}", nv=v))
    df = frame(rows)
    f = lib.check_C1(df, typical=(0, 100))
    expect("C1 fires only on AAA 2002", list(zip(f.SpatialDim, f.TimeDim)) == [("AAA", 2002)])
    expect("C1 upgraded to LIKELY ERROR when outside typical range", f.cls.iloc[0] == "LIKELY ERROR")
    f2 = lib.check_C1(df, typical=(0, 1000))
    expect("C1 ANOMALY when inside typical range", f2.cls.iloc[0] == "ANOMALY")


def test_C2():
    rng = np.random.default_rng(0)
    rows = []
    vals = rng.uniform(40, 90, 120)
    for i, v in enumerate(vals):
        rows.append(rec(loc=f"C{i:03d}", year=2010, value=f"{v:.1f}", nv=round(v, 1)))
    for i in range(6):   # planted copy-paste: 6 countries with 63.47
        rows.append(rec(loc=f"X{i}", year=2010, value="63.47", nv=63.47))
    for i in range(6):   # 6 countries with "5" (1 significant digit): silent
        rows.append(rec(loc=f"Y{i}", year=2010, value="5", nv=5.0))
    f = lib.check_C2(frame(rows))
    expect("C2 fires on the planted 63.47 cluster only", len(f) == 1 and "63.47" in f["values"].iloc[0])


if __name__ == "__main__":
    for t in [test_parsing, test_units, test_A, test_B1, test_B2_B3, test_pairs, test_dim_pair, test_B6, test_C1, test_C2]:
        t()
    print(f"\n{len(FAILS)} failures")
    sys.exit(1 if FAILS else 0)
