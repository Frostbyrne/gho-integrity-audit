"""Pre-registered internal-consistency checks A, B, C of CHECKS.md on GHO records.

Every check takes a pandas DataFrame of GHO records (one or more indicators, columns as
in data/gho_all.parquet) that has been passed through `prep()`, and returns a DataFrame
of flags with the columns in FLAG_COLS.

Display precision: the display unit `u` of a record is one unit in the last displayed
digit of the Value string's point estimate (e.g. "24.09" -> 0.01). For integer displays,
trailing zeros shared by all displayed numbers are treated as rounding when there are
>= 2 displayed numbers, or >= 3 trailing zeros in a space-grouped display ("58 000"),
e.g. "58 000 [28 000-100 000]" -> 1000, but "1000" -> 1.
When Value carries no number, u falls back to the precision of the numeric fields
(decimals of their shortest repr, nonzero fields only).
"""
import math
import re

import numpy as np
import pandas as pd

FLAG_COLS = ["check", "cls", "subtype", "IndicatorCode", "Ids", "SpatialDimType", "SpatialDim",
             "TimeDim", "dims", "values", "evidence", "score"]

# NumericValue is stored with float32 precision for some indicators (e.g. GHE_*: Value
# '166,421,303' vs NumericValue 166421296); one float32 ulp is ~1.2e-7 relative.
F32_EPS = 2.0 ** -23

SEX_CODES = {"SEX_BTSX": "B", "SEX_MLE": "M", "SEX_FMLE": "F"}
MISSING_MARKERS = {"…", "...", ". . .", ".", "-", "—", "–", "no data", "not available",
                   "data not available", "n/a", "na", ".."}

_WS = re.compile(r"[    ]")
_GROUP_SP = re.compile(r"(?<=\d) (?=\d{3}(?!\d))")
_NUM_THOU = re.compile(r"^-?(?:\d{1,3}(?:,\d{3})+|\d+|)(?:\.\d+)?$")
_NUM_DECCOMMA = re.compile(r"^(-?\d+),(\d+)$")
_BRACKET = re.compile(r"^(.*?)\s*\[(.*)\]\s*$")
_CI = re.compile(r"^\s*([<>≤≥]?\s*-?\s*\d[\d., ]*?)\s*-\s*([<>≤≥]?\s*-?\s*\d[\d., ]*?)\s*$")


# ----------------------------------------------------------------------------- parsing
def parse_num(tok):
    """-> (val, dec, alt, altdec, censored, sig, tz, space_grouped) or None.
    val: thousands-comma interpretation (None if impossible); alt: decimal-comma interpretation."""
    if tok is None:
        return None
    tok = tok.strip()
    cens = False
    if tok[:1] in "<>≤≥":
        cens = True
        tok = tok[1:].strip()
    tok = tok.replace("- ", "-") if tok.startswith("- ") else tok
    spaced = bool(_GROUP_SP.search(tok))
    tok = _GROUP_SP.sub("", tok)
    if not tok or not re.search(r"\d", tok):
        return None
    val = dec = alt = altdec = None
    if _NUM_THOU.match(tok):
        s = tok.replace(",", "")
        try:
            val = float(s)
        except ValueError:
            val = None
        dec = len(s.split(".")[1]) if "." in s else 0
    m = _NUM_DECCOMMA.match(tok)
    if m:
        alt = float(f"{m.group(1)}.{m.group(2)}")
        altdec = len(m.group(2))
    if val is None and alt is None:
        return None
    digits = re.sub(r"\D", "", tok.split(".")[0] if val is not None else tok)
    intpart = digits
    # informative digits: strip leading and trailing zeros ("100" -> 1, "1.00000" -> 1, "25.30" -> 3)
    sig = len(re.sub(r"\D", "", tok).strip("0"))
    tz = 0
    if val is not None and dec == 0 and val != 0:
        tz = len(intpart) - len(intpart.rstrip("0"))
    return (val, dec, alt, altdec, cens, sig, tz, spaced)


def parse_value(s):
    """Parse a GHO Value display string.
    -> dict with point/low/high tuples (or None), missing-marker flag, display unit."""
    out = {"p": None, "l": None, "h": None, "ci": False, "missing": False, "u": np.nan}
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return out
    s0 = _WS.sub(" ", str(s)).strip()
    main, ci = s0, None
    m = _BRACKET.match(s0)
    if m:
        main, ci = m.group(1), m.group(2)
        out["ci"] = True
    if main.strip().lower() in MISSING_MARKERS or main.strip() == "":
        out["missing"] = main.strip().lower() in MISSING_MARKERS
    else:
        out["p"] = parse_num(main)
    if ci is not None:
        mc = _CI.match(_WS.sub(" ", ci))
        if mc:
            out["l"] = parse_num(mc.group(1))
            out["h"] = parse_num(mc.group(2))
    out["u"] = display_unit(out["p"], out["l"], out["h"])
    return out


def display_unit(p, l, h):
    nums = [x for x in (p, l, h) if x is not None and x[0] is not None and not x[4]]
    if not nums:
        # decimal-comma-only displays
        nums2 = [x for x in (p, l, h) if x is not None and x[2] is not None]
        if nums2:
            return 10.0 ** -max(x[3] for x in nums2)
        return np.nan
    lead = p if (p is not None and p[0] is not None and not p[4]) else nums[0]
    if lead[1] > 0:
        return 10.0 ** -lead[1]
    nz = [x for x in nums if x[0] != 0]
    if not nz:
        return 1.0
    tzs = min(x[6] for x in nz)
    if tzs > 0 and (len(nums) >= 2 or (tzs >= 3 and lead[7])):
        return 10.0 ** tzs
    return 1.0


def num_unit(x):
    """Unit in the last digit of the shortest repr of float x."""
    if x is None or not np.isfinite(x):
        return np.nan
    s = np.format_float_positional(x, trim="-")
    if "." in s:
        return 10.0 ** -min(len(s.split(".")[1]), 12)
    return 1.0


# ----------------------------------------------------------------------------- prep
def _dims_strings(df):
    types = [df[f"Dim{k}Type"].astype(object).where(df[f"Dim{k}Type"].notna(), None).tolist() for k in (1, 2, 3)]
    vals = [df[f"Dim{k}"].astype(object).where(df[f"Dim{k}"].notna(), None).tolist() for k in (1, 2, 3)]
    allv, nosex, sex = [], [], []
    for t1, v1, t2, v2, t3, v3 in zip(types[0], vals[0], types[1], vals[1], types[2], vals[2]):
        parts, ps, sx = [], [], None
        for t, v in ((t1, v1), (t2, v2), (t3, v3)):
            if t is None:
                continue
            parts.append(f"{t}={v}")
            if t == "SEX":
                sx = SEX_CODES.get(v, v)
            else:
                ps.append(f"{t}={v}")
        parts.sort(); ps.sort()
        allv.append("; ".join(parts)); nosex.append("; ".join(ps)); sex.append(sx)
    return allv, nosex, sex


def prep(df):
    df = df.copy()
    for c in ["SpatialDimType", "SpatialDim", "DataSourceDim", "Comments", "Value",
              "TimeDimensionBegin", "TimeDimensionEnd"]:
        if c in df:
            df[c] = df[c].astype(object)
    df["ds"] = df["DataSourceDim"].fillna("")
    df["cm"] = df["Comments"].fillna("") if "Comments" in df else ""
    allv, nosex, sex = _dims_strings(df)
    df["dims"] = allv
    df["dims_nosex"] = nosex
    df["sex"] = sex
    # parse Value strings once per unique string
    uniq = pd.unique(df["Value"].fillna("\x00"))
    cache = {v: parse_value(None if v == "\x00" else v) for v in uniq}
    parsed = [cache[v] for v in df["Value"].fillna("\x00")]
    df["_p"] = [d["p"] for d in parsed]
    df["_l"] = [d["l"] for d in parsed]
    df["_h"] = [d["h"] for d in parsed]
    df["v_missing"] = [d["missing"] for d in parsed]
    u = np.array([d["u"] for d in parsed], dtype=float)
    # fallback unit from numeric fields (nonzero ones)
    need = np.isnan(u)
    if need.any():
        sub = df.loc[need, ["NumericValue", "Low", "High"]].to_numpy()
        fb = []
        for row in sub:
            us = [num_unit(x) for x in row if x is not None and np.isfinite(x) and x != 0]
            fb.append(max(us) if us else 1e-9)
        u[need] = fb
    df["u"] = u
    df["p_cens"] = [bool(p is not None and p[4]) for p in df["_p"]]
    df["p_sig"] = [p[5] if p is not None else 0 for p in df["_p"]]
    df["p_val"] = [p[0] if p is not None else np.nan for p in df["_p"]]
    df["nv"] = df["NumericValue"].astype(float)
    df["TimeDim"] = df["TimeDimInt"].astype("Int64") if "TimeDimInt" in df else df["TimeDim"]
    return df


def _empty():
    return pd.DataFrame(columns=FLAG_COLS)


def _fmt(x):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "NA"
    return f"{x:.10g}"


def _pow10_sig(r):
    """If r ~ 10^k (k != 0) within 2%, return k else None."""
    if r is None or not np.isfinite(r) or r <= 0:
        return None
    k = round(math.log10(r))
    if k != 0 and abs(r / 10 ** k - 1) <= 0.02:
        return k
    return None


def _rec_flags(df, mask, check, cls, subtype, values, evidence, score):
    s = df[mask]
    if s.empty:
        return _empty()
    return pd.DataFrame({
        "check": check, "cls": cls, "subtype": subtype if isinstance(subtype, str) else list(subtype),
        "IndicatorCode": s["IndicatorCode"].astype(str).to_numpy(),
        "Ids": s["Id"].astype(str).to_numpy(),
        "SpatialDimType": s["SpatialDimType"].to_numpy(), "SpatialDim": s["SpatialDim"].to_numpy(),
        "TimeDim": s["TimeDim"].to_numpy(), "dims": s["dims"].to_numpy(),
        "values": list(values), "evidence": list(evidence), "score": np.asarray(score, dtype=float),
    })


# ----------------------------------------------------------------------------- A
def check_A1(df):
    lo, hi = df["Low"].astype(float), df["High"].astype(float)
    m = lo.notna() & hi.notna() & (lo > hi + 1e-9 * np.maximum(1, hi.abs()))
    s = df[m]
    vals = [f"Low={_fmt(a)}; High={_fmt(b)}; Value='{v}'" for a, b, v in zip(s.Low, s.High, s.Value)]
    ev = [f"Low ({_fmt(a)}) > High ({_fmt(b)})" for a, b in zip(s.Low, s.High)]
    sc = (s.Low - s.High) / np.maximum(s.u, 1e-12)
    return _rec_flags(df, m, "A1", "ERROR", "low_gt_high", vals, ev, sc)


def check_A2(df):
    nv, lo, hi, u = df["nv"], df["Low"].astype(float), df["High"].astype(float), df["u"]
    below = nv.notna() & lo.notna() & (nv < lo - u * (1 + 1e-9))
    above = nv.notna() & hi.notna() & (nv > hi + u * (1 + 1e-9))
    m = below | above
    s = df[m]
    sb = below[m]
    vals = [f"NumericValue={_fmt(a)}; Low={_fmt(b)}; High={_fmt(c)}; Value='{v}'"
            for a, b, c, v in zip(s.nv, s.Low, s.High, s.Value)]
    ev, sc = [], []
    for a, b, c, uu, isb in zip(s.nv, s.Low, s.High, s.u, sb):
        if isb:
            ev.append(f"NumericValue {_fmt(a)} < Low {_fmt(b)} (tolerance 1 display unit = {_fmt(uu)})")
            sc.append((b - a) / max(uu, 1e-12))
        else:
            ev.append(f"NumericValue {_fmt(a)} > High {_fmt(c)} (tolerance 1 display unit = {_fmt(uu)})")
            sc.append((a - c) / max(uu, 1e-12))
    sub = np.where(sb, "below_low", "above_high")
    return _rec_flags(df, m, "A2", "ERROR", sub, vals, ev, sc)


def check_A3(df, domain):
    """domain in {'pct','nonneg','prob'}; checks NumericValue, Low, High."""
    if domain not in ("pct", "nonneg", "prob"):
        return _empty()
    lo_b, hi_b = {"pct": (0, 100), "nonneg": (0, np.inf), "prob": (0, 1)}[domain]
    tol = 0.5 * df["u"]
    out = []
    for fld in ("nv", "Low", "High"):
        x = df[fld].astype(float)
        m = x.notna() & ((x < lo_b - tol) | (x > hi_b + tol))
        if not m.any():
            continue
        s = df[m]
        xs = x[m]
        vals = [f"{'NumericValue' if fld == 'nv' else fld}={_fmt(a)}; Value='{v}'" for a, v in zip(xs, s.Value)]
        ev = [f"{'NumericValue' if fld == 'nv' else fld} {_fmt(a)} outside logical domain "
              f"[{lo_b}, {hi_b}] for unit class '{domain}'" for a in xs]
        sc = np.where(xs < lo_b, (lo_b - xs), (xs - hi_b)) / np.maximum(s.u, 1e-12)
        out.append(_rec_flags(df, m, "A3", "ERROR", f"{'NumericValue' if fld == 'nv' else fld}_outside_{domain}",
                              vals, ev, sc))
    return pd.concat(out, ignore_index=True) if out else _empty()


def _cmp_display(tok, numeric):
    """Compare a parsed display token with a numeric field.
    -> None (not comparable), 'ok', 'decimal_comma', 'mismatch'"""
    if tok is None or numeric is None or not np.isfinite(numeric) or tok[4]:
        return None
    val, dec, alt, altdec = tok[0], tok[1], tok[2], tok[3]
    un = num_unit(numeric)
    if val is not None:
        ud = 10.0 ** -dec if dec > 0 else 10.0 ** tok[6] if (tok[6] >= 3 and tok[7]) else 1.0
        tol = max(ud, un, F32_EPS * abs(numeric))
        if abs(val - numeric) <= tol * (1 + 1e-9) + 1e-12:
            return "ok"
    if alt is not None:
        tol = max(10.0 ** -altdec, un, F32_EPS * abs(numeric))
        if abs(alt - numeric) <= tol * (1 + 1e-9) + 1e-12:
            return "decimal_comma"
    return "mismatch"


def check_A4(df):
    rows = []
    cols = ["_p", "_l", "_h", "nv", "Low", "High", "v_missing", "Value"]
    idxs = []
    for i, (p, l, h, nv, lo, hi, miss, v) in enumerate(zip(*(df[c] for c in cols))):
        for name, tok, num in (("point", p, nv), ("low", l, lo), ("high", h, hi)):
            r = _cmp_display(tok, num)
            if r in (None, "ok"):
                continue
            shown = tok[0] if tok[0] is not None else tok[2]
            ratio = (num / shown) if shown not in (None, 0) else np.nan
            k = _pow10_sig(abs(ratio)) if np.isfinite(ratio) else None
            field = {"point": "NumericValue", "low": "Low", "high": "High"}[name]
            if r == "decimal_comma":
                cls, sub = "ANOMALY", f"{name}_decimal_comma"
                ev = (f"Value shows '{v}'; read with ',' as thousands separator = {_fmt(tok[0])}, "
                      f"but {field} = {_fmt(num)} matches only a decimal-comma reading ({_fmt(tok[2])})")
            else:
                cls, sub = "ERROR", f"{name}_mismatch"
                ev = (f"Value displays {_fmt(shown)} ('{v}') but {field} = {_fmt(num)}"
                      + (f"; ratio {field}/display = 10^{k} (scaling signature)" if k else ""))
            rows.append((i, cls, sub, f"{field}={_fmt(num)}; Value='{v}'", ev,
                         abs(num - shown) / max(abs(shown), 1e-12) if shown is not None else np.nan))
        if miss and nv is not None and np.isfinite(nv) and nv != 0:
            rows.append((i, "ERROR", "missing_marker", f"NumericValue={_fmt(nv)}; Value='{v}'",
                         f"Value displays a missing-data marker ('{v}') but NumericValue = {_fmt(nv)}",
                         1.0))
    if not rows:
        return _empty()
    ii = np.array([r[0] for r in rows])
    s = df.iloc[ii]
    return pd.DataFrame({
        "check": "A4", "cls": [r[1] for r in rows], "subtype": [r[2] for r in rows],
        "IndicatorCode": s["IndicatorCode"].astype(str).to_numpy(), "Ids": s["Id"].astype(str).to_numpy(),
        "SpatialDimType": s["SpatialDimType"].to_numpy(), "SpatialDim": s["SpatialDim"].to_numpy(),
        "TimeDim": s["TimeDim"].to_numpy(), "dims": s["dims"].to_numpy(),
        "values": [r[3] for r in rows], "evidence": [r[4] for r in rows],
        "score": np.array([r[5] for r in rows], dtype=float)})


# ----------------------------------------------------------------------------- B
B1_KEY = ["IndicatorCode", "SpatialDimType", "SpatialDim", "TimeDimType", "TimeDim", "Dim1", "Dim2", "Dim3", "DataSourceDim"]


def _value_identity(nv, val):
    if nv is not None and np.isfinite(nv):
        return f"n:{float(f'{nv:.9g}')!r}"
    return "s:" + re.sub(r"\s+", " ", str(val)).strip() if val is not None else "s:"


def _key(df, cols):
    out = None
    for c in cols:
        col = df[c].astype(object).where(df[c].notna(), "").astype(str)
        out = col if out is None else out + "|" + col
    return out


def check_B1(df):
    if df.empty:
        return _empty()
    key = _key(df, B1_KEY)
    dup = key.duplicated(keep=False)
    if not dup.any():
        return _empty()
    d = df[dup].copy()
    d["_key"] = key[dup]
    d["_vid"] = [_value_identity(a, b) for a, b in zip(d.nv, d.Value)]
    out = []
    for kk, g in d.groupby("_key", sort=False):
        if g["_vid"].nunique() < 2:
            continue
        period_diff = (g["TimeDimensionBegin"].astype(str).nunique() > 1) or (g["TimeDimensionEnd"].astype(str).nunique() > 1)
        cm_diff = g["cm"].nunique() > 1
        sub = "period_differs" if period_diff else ("comments_differ" if cm_diff else "same_metadata")
        vals = "; ".join(f"Id {i}: Value='{v}' NumericValue={_fmt(n)}" for i, v, n in zip(g.Id, g.Value, g.nv))
        ev = (f"{len(g)} records share the full key (indicator, location, year, Dim1-3, DataSourceDim) "
              f"with {g['_vid'].nunique()} different values")
        if cm_diff:
            ev += "; Comments differ: " + " | ".join(sorted(set(str(c)[:80] for c in g.cm)))
        if period_diff:
            ev += "; TimeDimensionBegin/End differ: " + " | ".join(
                sorted(set(f"{b}..{e}" for b, e in zip(g.TimeDimensionBegin, g.TimeDimensionEnd))))
        nvs = g.nv.dropna()
        sc = (nvs.max() - nvs.min()) / max(nvs.abs().max(), 1e-12) if len(nvs) > 1 else 1.0
        r = g.iloc[0]
        out.append(dict(check="B1", cls="ERROR", subtype=sub, IndicatorCode=str(r.IndicatorCode),
                        Ids=",".join(map(str, g.Id)), SpatialDimType=r.SpatialDimType, SpatialDim=r.SpatialDim,
                        TimeDim=r.TimeDim, dims=r.dims, values=vals, evidence=ev, score=sc))
    return pd.DataFrame(out, columns=FLAG_COLS) if out else _empty()


def _unique_join(a, b, base, extra="cm"):
    """Join a and b on base keys where each key is unique on both sides; for base keys
    duplicated on either side, retry with base+[extra] (e.g. Comments naming the survey).
    Non-key columns must already be disambiguated (suffixed) by the caller; `extra` is kept
    once (from a)."""
    ka = a.groupby(base, dropna=False).size()
    kb = b.groupby(base, dropna=False).size()
    ua = a.set_index(base).index.isin(ka[ka == 1].index)
    ub = b.set_index(base).index.isin(kb[kb == 1].index)
    j1 = a[ua].merge(b[ub].drop(columns=[extra]), on=base)
    a2, b2 = a[~ua], b[~ub]
    if len(a2) and len(b2):
        bb = base + [extra]
        ka2 = a2.groupby(bb, dropna=False).size(); kb2 = b2.groupby(bb, dropna=False).size()
        a2 = a2[a2.set_index(bb).index.isin(ka2[ka2 == 1].index)]
        b2 = b2[b2.set_index(bb).index.isin(kb2[kb2 == 1].index)]
        j2 = a2.merge(b2, on=bb)
        if len(j2):
            return pd.concat([j1, j2], ignore_index=True)
    return j1


def _sfx(df, cols, s):
    return df.rename(columns={c: c + s for c in cols})


VCOLS = ["Id", "nv", "u", "Value", "IndicatorCode"]


def _sex_triples(df):
    s = df[df["sex"].isin(["B", "M", "F"]) & df["nv"].notna() & ~df["p_cens"]]
    if s.empty:
        return None
    base = ["SpatialDimType", "SpatialDim", "TimeDim", "dims_nosex", "ds"]
    keep = base + ["cm"] + VCOLS
    B = _sfx(s[s.sex == "B"][keep], VCOLS, "_B")
    M = _sfx(s[s.sex == "M"][keep], VCOLS, "_a")
    F = _sfx(s[s.sex == "F"][keep], VCOLS, "_b")
    mf = _unique_join(M, F, base)
    if mf.empty:
        return None
    return _unique_join(B, mf, base)


def check_B2(df):
    t = _sex_triples(df)
    if t is None or t.empty:
        return _empty()
    lo = np.minimum(t.nv_a, t.nv_b); hi = np.maximum(t.nv_a, t.nv_b)
    tol = np.maximum.reduce([t.u_B, t.u_a, t.u_b])
    below = t.nv_B < lo - tol * (1 + 1e-9)
    above = t.nv_B > hi + tol * (1 + 1e-9)
    m = below | above
    s = t[m]
    if s.empty:
        return _empty()
    exc = np.where(below[m], lo[m] - s.nv_B, s.nv_B - hi[m])
    return pd.DataFrame({
        "check": "B2", "cls": "ERROR", "subtype": np.where(below[m], "both_below_min", "both_above_max"),
        "IndicatorCode": s.IndicatorCode_B.astype(str).to_numpy(),
        "Ids": [f"{a},{b},{c}" for a, b, c in zip(s.Id_B, s.Id_a, s.Id_b)],
        "SpatialDimType": s.SpatialDimType.to_numpy(), "SpatialDim": s.SpatialDim.to_numpy(),
        "TimeDim": s.TimeDim.to_numpy(), "dims": s.dims_nosex.to_numpy(),
        "values": [f"both={_fmt(b)} ('{vb}'); male={_fmt(m_)} ('{vm}'); female={_fmt(f)} ('{vf}')"
                   for b, vb, m_, vm, f, vf in zip(s.nv_B, s.Value_B, s.nv_a, s.Value_a, s.nv_b, s.Value_b)],
        "evidence": [f"Both-sexes value {_fmt(b)} lies outside [min, max] of male {_fmt(m_)} and female {_fmt(f)} "
                     f"by {_fmt(e)} (tolerance {_fmt(tt)})"
                     for b, m_, f, e, tt in zip(s.nv_B, s.nv_a, s.nv_b, exc, tol[m])],
        "score": exc / np.maximum(tol[m], 1e-12)})


def check_B3(df):
    t = _sex_triples(df)
    if t is None or t.empty:
        return _empty()
    tol = np.maximum.reduce([t.u_B, t.u_a, t.u_b])
    diff = t.nv_B - (t.nv_a + t.nv_b)
    thr = np.maximum(2 * tol, 0.005 * t.nv_B.abs())
    m = diff.abs() > thr * (1 + 1e-9)
    s = t[m]
    if s.empty:
        return _empty()
    return pd.DataFrame({
        "check": "B3", "cls": "LIKELY ERROR", "subtype": np.where(diff[m] > 0, "both_gt_sum", "both_lt_sum"),
        "IndicatorCode": s.IndicatorCode_B.astype(str).to_numpy(),
        "Ids": [f"{a},{b},{c}" for a, b, c in zip(s.Id_B, s.Id_a, s.Id_b)],
        "SpatialDimType": s.SpatialDimType.to_numpy(), "SpatialDim": s.SpatialDim.to_numpy(),
        "TimeDim": s.TimeDim.to_numpy(), "dims": s.dims_nosex.to_numpy(),
        "values": [f"both={_fmt(b)} ('{vb}'); male={_fmt(m_)} ('{vm}'); female={_fmt(f)} ('{vf}')"
                   for b, vb, m_, vm, f, vf in zip(s.nv_B, s.Value_B, s.nv_a, s.Value_a, s.nv_b, s.Value_b)],
        "evidence": [f"Both-sexes count {_fmt(b)} != male + female = {_fmt(m_ + f)} (difference {_fmt(d)}, "
                     f"{_fmt(100 * d / b if b else np.nan)}%; threshold {_fmt(th)}). Caveat: sexes may be modelled separately"
                     for b, m_, f, d, th in zip(s.nv_B, s.nv_a, s.nv_b, diff[m], thr[m])],
        "score": (diff[m].abs() / np.maximum(s.nv_B.abs(), 1e-12)).to_numpy()})


def check_pair(sub, sup, pair):
    """B4/B5: sub must be <= sup (times scale). sub/sup are prepped frames.
    pair: dict with check, pair_id, kind ('indicator' or 'dim'), dim_type, ..."""
    base = ["SpatialDimType", "SpatialDim", "TimeDim", "dims", "ds"]
    if pair["kind"] == "dim":
        base = ["SpatialDimType", "SpatialDim", "TimeDim", "_dims_other", "ds"]
    vc = VCOLS + (["dims"] if pair["kind"] == "dim" else [])
    keep = list(dict.fromkeys(base + ["cm"] + vc))
    a = _sfx(sub[sub.nv.notna() & ~sub.p_cens][keep], vc, "_a")
    b = _sfx(sup[sup.nv.notna() & ~sup.p_cens][keep], vc, "_b")
    if a.empty or b.empty:
        return _empty(), 0
    if pair["kind"] == "dim":
        # many sub values (one per dim value) vs one superset record per key
        kb = b.groupby(base, dropna=False).size()
        b = b[b.set_index(base).index.isin(kb[kb == 1].index)]
        j = a.merge(b.drop(columns=["cm"]), on=base)
    else:
        j = _unique_join(a, b, base)
    if j.empty:
        return _empty(), 0
    scale = float(pair.get("scale_sub", 1) or 1)
    tol = np.maximum(j.u_a * scale, j.u_b)
    m = j.nv_a * scale > j.nv_b + tol * (1 + 1e-9)
    s = j[m]
    if s.empty:
        return _empty(), len(j)
    dcol = "dims_a" if "dims_a" in s else "dims"
    exc = s.nv_a * scale - s.nv_b
    f = pd.DataFrame({
        "check": pair["check"], "cls": "ERROR", "subtype": pair["pair_id"],
        "IndicatorCode": s.IndicatorCode_a.astype(str).to_numpy(),
        "Ids": [f"{x},{y}" for x, y in zip(s.Id_a, s.Id_b)],
        "SpatialDimType": s.SpatialDimType.to_numpy(), "SpatialDim": s.SpatialDim.to_numpy(),
        "TimeDim": s.TimeDim.to_numpy(), "dims": s[dcol].to_numpy(),
        "values": [f"subset {ia}={_fmt(x)} ('{vx}'); superset {ib}={_fmt(y)} ('{vy}')"
                   for ia, x, vx, ib, y, vy in zip(s.IndicatorCode_a, s.nv_a, s.Value_a, s.IndicatorCode_b, s.nv_b, s.Value_b)],
        "evidence": [f"{pair['sub_label']} ({_fmt(x)}) exceeds {pair['sup_label']} ({_fmt(y)}) by {_fmt(e)} "
                     f"(tolerance {_fmt(t)}); rule: {pair['rationale']}"
                     for x, y, e, t in zip(s.nv_a * scale, s.nv_b, exc, tol[m])],
        "score": (exc / np.maximum(tol[m], 1e-12)).to_numpy()})
    return f, len(j)


def check_B6(df, members, min_cov=0.9):
    """members: dict aggregate code -> set of country codes (already restricted to those
    that appear in this indicator). Aggregates: SpatialDimType REGION (WHO regions) and GLOBAL.
    ANOMALY if the aggregate lies outside [min, max] of its reporting members (+- 1 display
    unit) and >= 90% of members report for the same year and dims."""
    d = df[df.nv.notna() & ~df.p_cens]
    agg = d[d.SpatialDim.isin(members.keys()) & d.SpatialDimType.isin(["REGION", "GLOBAL"])]
    cty = d[d.SpatialDimType == "COUNTRY"]
    if agg.empty or cty.empty:
        return _empty()
    mt = pd.DataFrame([(a, c) for a, cs in members.items() for c in cs], columns=["aggcode", "SpatialDim"])
    nmem = mt.groupby("aggcode").size()
    cm = cty[["SpatialDim", "TimeDim", "dims", "nv", "u", "Id"]].merge(mt, on="SpatialDim")
    if cm.empty:
        return _empty()
    g = cm.groupby(["aggcode", "TimeDim", "dims"], sort=False)
    st = g.agg(lo=("nv", "min"), hi=("nv", "max"), umax=("u", "max"), nrep=("SpatialDim", "nunique"),
               imin=("nv", "idxmin"), imax=("nv", "idxmax")).reset_index()
    st["nmem"] = st["aggcode"].map(nmem)
    st = st[st.nrep >= min_cov * st.nmem]
    a = agg.rename(columns={"SpatialDim": "aggcode"}).merge(st, on=["aggcode", "TimeDim", "dims"])
    if a.empty:
        return _empty()
    tol = np.maximum(a.u, a.umax) * (1 + 1e-9)
    below = a.nv < a.lo - tol; above = a.nv > a.hi + tol
    a = a[below | above].copy()
    if a.empty:
        return _empty()
    a["exc"] = np.where(a.nv < a.lo, a.lo - a.nv, a.nv - a.hi)
    out = []
    for r in a.itertuples():
        mn = cm.loc[r.imin]; mx = cm.loc[r.imax]
        cov = r.nrep / r.nmem
        out.append(dict(check="B6", cls="ANOMALY", subtype="below_min" if r.nv < r.lo else "above_max",
                        IndicatorCode=str(r.IndicatorCode), Ids=str(r.Id), SpatialDimType=r.SpatialDimType,
                        SpatialDim=r.aggcode, TimeDim=r.TimeDim, dims=r.dims,
                        values=f"aggregate={_fmt(r.nv)} ('{r.Value}'); member min={_fmt(r.lo)} ({mn.SpatialDim}, Id {mn.Id}); "
                               f"member max={_fmt(r.hi)} ({mx.SpatialDim}, Id {mx.Id})",
                        evidence=f"{r.aggcode} value {_fmt(r.nv)} lies outside the range of its {r.nrep}/{r.nmem} reporting "
                                 f"members ({cov:.0%}) [{_fmt(r.lo)}, {_fmt(r.hi)}] by {_fmt(r.exc)}",
                        score=r.exc / max(max(r.u, r.umax), 1e-12)))
    return pd.DataFrame(out, columns=FLAG_COLS)


# ----------------------------------------------------------------------------- C
def check_C1(df, typical=None, domain=None, tol_frac=0.15, min_units=10):
    """Single-point factor-10^k jump (k in +-1..3) vs both the previous year (t-1) and the
    next year (t+1), within 15%, i.e. it reverts. Guard: all three values must be >= 10
    display units so that the ratio is not a quantisation coincidence of small integers.
    LIKELY ERROR if the jump value is outside the indicator's typical range
    [q0.5%, q99.5%] (or outside the A3 domain), else ANOMALY."""
    d = df[df.nv.notna() & ~df.p_cens].copy()
    if len(d) < 3:
        return _empty()
    skey = ["SpatialDimType", "SpatialDim", "dims", "ds"]
    d["_sk"] = _key(d, skey)
    # drop duplicate (series, year) entirely (B1 covers them)
    dd = d.duplicated(["_sk", "TimeDim"], keep=False)
    d = d[~dd].sort_values(["_sk", "TimeDim"])
    if len(d) < 3:
        return _empty()
    g = d.groupby("_sk", sort=False)
    prev_v = g.nv.shift(1); next_v = g.nv.shift(-1)
    prev_t = g.TimeDim.shift(1); next_t = g.TimeDim.shift(-1)
    prev_u = g.u.shift(1); next_u = g.u.shift(-1)
    prev_id = g.Id.shift(1); next_id = g.Id.shift(-1)
    v = d.nv
    ok = (prev_t == d.TimeDim - 1) & (next_t == d.TimeDim + 1) & prev_v.notna() & next_v.notna()
    ok &= (v != 0) & (prev_v != 0) & (next_v != 0)
    ok &= (np.sign(v) == np.sign(prev_v)) & (np.sign(v) == np.sign(next_v))
    ok &= (v.abs() >= min_units * d.u) & (prev_v.abs() >= min_units * prev_u) & (next_v.abs() >= min_units * next_u)
    ok = ok.fillna(False).astype(bool)
    if not ok.any():
        return _empty()
    r1 = (v / prev_v).where(ok); r2 = (v / next_v).where(ok)
    k1 = np.round(np.log10(r1.abs())); k2 = np.round(np.log10(r2.abs()))
    m = ok & (k1 == k2) & k1.abs().between(1, 3)
    m &= ((r1.abs() / 10.0 ** k1 - 1).abs() <= tol_frac) & ((r2.abs() / 10.0 ** k2 - 1).abs() <= tol_frac)
    m = m.fillna(False).astype(bool)
    if not m.any():
        return _empty()
    s = d[m]
    out = []
    for i, r in zip(s.index, s.itertuples()):
        k = int(k1[i])
        reasons = []
        if typical is not None and (r.nv < typical[0] or r.nv > typical[1]):
            reasons.append(f"outside indicator's typical range [{_fmt(typical[0])}, {_fmt(typical[1])}] (q0.5-q99.5)")
        if domain is not None and (r.nv < domain[0] or r.nv > domain[1]):
            reasons.append(f"outside logical domain [{domain[0]}, {domain[1]}]")
        cls = "LIKELY ERROR" if reasons else "ANOMALY"
        out.append(dict(check="C1", cls=cls, subtype=f"x10^{k}", IndicatorCode=str(r.IndicatorCode),
                        Ids=f"{r.Id},{int(prev_id[i])},{int(next_id[i])}", SpatialDimType=r.SpatialDimType,
                        SpatialDim=r.SpatialDim, TimeDim=r.TimeDim, dims=r.dims,
                        values=f"{int(prev_t[i])}={_fmt(prev_v[i])}; {r.TimeDim}={_fmt(r.nv)} ('{r.Value}'); {int(next_t[i])}={_fmt(next_v[i])}",
                        evidence=f"value in {r.TimeDim} is {_fmt(r1[i])}x the previous year and {_fmt(r2[i])}x the next year "
                                 f"(~10^{k} within {int(tol_frac*100)}%), then reverts"
                                 + ("; " + "; ".join(reasons) if reasons else ""),
                        score=abs(k) + (1 if reasons else 0)))
    return pd.DataFrame(out, columns=FLAG_COLS)


def _poisson_sf(m, lam):
    """P(X >= m), X ~ Poisson(lam)."""
    term = math.exp(-lam + m * math.log(lam) - math.lgamma(m + 1))
    tot, k = 0.0, m
    while term > 1e-300 and k < m + 200:
        tot += term
        k += 1
        term *= lam / k
    return tot


def check_C2(df, min_countries=5, min_sig=3, min_distinct=50, window_units=10, alpha=0.01):
    """Identical displayed values repeated across >= 5 countries for one (year, dims).
    Guards against coincidence: the value must have >= 3 significant displayed digits and
    be nonzero, the indicator must have >= 50 distinct displayed values (not categorical),
    and the cluster must be improbable by chance: with the local density estimated from the
    other countries within +-10 display units (lam = max(N_window - m, 1) / 20 per display
    bin), P(Poisson(lam) >= m) x (number of (year, dims, value) cells tested in the
    indicator) < 0.01 (Bonferroni)."""
    d = df[df.nv.notna() & ~df.p_cens & df.p_val.notna()]
    cty = d[d.SpatialDimType == "COUNTRY"]
    if cty.empty or d.p_val.nunique() < min_distinct:
        return _empty()
    cand = cty[(cty.p_sig >= min_sig) & (cty.p_val != 0)]
    if cand.empty:
        return _empty()
    aggs = d[d.SpatialDimType != "COUNTRY"]
    out = []
    keys = ["TimeDim", "dims", "p_val"]
    sz = cand.groupby(keys, sort=False).agg(m=("SpatialDim", "nunique"), u=("u", "max")).reset_index()
    n_tests = len(sz)
    sz = sz[sz.m >= min_countries]
    if sz.empty:
        return _empty()
    # N_window: countries in the same (year, dims) within +-window_units display units
    cty_g = {k: np.sort(g.p_val.dropna().to_numpy()) for k, g in cty.groupby(["TimeDim", "dims"], sort=False)}
    nwin = []
    for t, dims, pv, uu in zip(sz.TimeDim, sz.dims, sz.p_val, sz.u):
        arr = cty_g[(t, dims)]
        w = window_units * uu * (1 + 1e-9)
        nwin.append(int(np.searchsorted(arr, pv + w, "right") - np.searchsorted(arr, pv - w, "left")))
    sz["nwin"] = nwin
    sz["ngrp"] = [len(cty_g[(t, dd)]) for t, dd in zip(sz.TimeDim, sz.dims)]
    sz["pval"] = [_poisson_sf(int(m), max(nw - m, 1) / (2.0 * window_units)) * n_tests for m, nw in zip(sz.m, sz.nwin)]
    sz = sz[sz.pval < alpha]
    if sz.empty:
        return _empty()
    agg_g = {k: g for k, g in aggs.groupby(["TimeDim", "dims"], sort=False)} if len(aggs) else {}
    ci = cand.set_index(keys).sort_index()
    for r in sz.itertuples():
        g = ci.loc[[(r.TimeDim, r.dims, r.p_val)]]
        ag = agg_g.get((r.TimeDim, r.dims))
        ag = ag[(ag.nv - r.p_val).abs() <= r.u] if ag is not None else aggs.iloc[:0]
        agtxt = (f"; equals aggregate value of {', '.join(sorted(set(ag.SpatialDim.astype(str))))[:120]}" if len(ag) else "")
        ctys = sorted(set(g.SpatialDim.astype(str)))
        out.append(dict(check="C2", cls="ANOMALY", subtype="repeated_value", IndicatorCode=str(g.IndicatorCode.iloc[0]),
                        Ids=",".join(map(str, g.Id)), SpatialDimType="COUNTRY", SpatialDim=",".join(ctys),
                        TimeDim=r.TimeDim, dims=r.dims, values=f"value '{g.Value.iloc[0]}' x {r.m} countries",
                        evidence=f"{r.m} of {r.ngrp} country records report the identical value {_fmt(r.p_val)} "
                                 f"({g.p_sig.iloc[0]} significant digits) in {r.TimeDim}; only {r.nwin} within "
                                 f"+-{window_units} display units; chance probability (Bonferroni over {n_tests} cells) "
                                 f"{r.pval:.2g}{agtxt}",
                        score=-math.log10(max(r.pval, 1e-300))))
    return pd.DataFrame(out, columns=FLAG_COLS) if out else _empty()
