"""Section D signature detectors (republished copies vs GHO).

Pure functions on small pandas frames so that each detector can be unit-tested
on synthetic data (checks/tests/d_test_signatures.py).  The pipeline that feeds
real data through them lives in checks/d_republished.py.

Conventions
-----------
A *cell* is (series, variant, iso3, year).  `variant` is a (sex, residence)
pair, sex in {both, male, female}, residence in {total, urban, rural, city, town}.
`rep` is the republished value AFTER documented-unit normalisation; `d` is the
number of decimals at which the comparison is made (see `compare_decimals`).
"match at precision d" means |a - b| <= 0.5 * 10**-d (plus float slack): the
republished number is what you get by rounding the GHO number to d decimals.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

EPS = 1e-9
REL_TOL = 1e-6  # float-storage noise: values carried beyond ~6 significant digits
                # (OWID/WB floats differ from GHO at ~2e-8 relative) are not "displayed precision"
TRIVIAL_VALUES = (0.0, 100.0)  # pre-registered "common round numbers"
MIN_SEP_UNITS = 1.5            # operationalisation of "neighbours share the value"
MIN_UNITS_NONTRIVIAL = 10      # value must carry >= 2 significant digits at precision d
RUN_CONFIRM = 3                # consecutive years needed to confirm a 1-sided swap/shift
MIN_SIG_D3 = 3                 # D3: republished value must carry >= 3 significant digits
                               # (trailing zeros stripped: UNAIDS 1,400,000 has 2) - operationalisation
SPAN_COVER = 0.8               # POST-HOC: a 1-sided run confirms only if it covers >= 80 % of the
                               # country's compared cells in that series (whole-series misalignment);
                               # partial runs occurred at the chance rate of the null patterns
SCALE_TOL = 0.01               # D2: within 1 %


# ----------------------------------------------------------------------------- precision
def decimals_of(x: float, cap: int = 8) -> int:
    """Smallest k <= cap with x == round(x, k) (shortest-repr sense)."""
    if x is None or not np.isfinite(x):
        return 0
    for k in range(cap + 1):
        if abs(round(x, k) - x) <= 1e-9 * max(1.0, abs(x)):
            return k
    return cap


def infer_decimals(values, q: float = 0.95, cap: int = 8) -> int:
    """Displayed precision of a series: the q-quantile of per-value decimals.

    A quantile rather than the max so that one float-noise value
    (0.30000000000000004) does not set the precision of the whole series, and
    rather than the mode so that values like 12.0 (0 decimals) in a 1-decimal
    series do not pull it down.
    """
    v = pd.Series(values).dropna()
    if v.empty:
        return 0
    if len(v) > 20000:
        v = v.sample(20000, random_state=0)
    ks = v.map(lambda x: decimals_of(float(x), cap))
    return int(np.ceil(ks.quantile(q)))


def compare_decimals(d_rep: int, d_gho: int) -> int:
    """Compare at the republisher's displayed precision, but never finer than
    what GHO itself carries (otherwise a GHO value stored at 1 dp could never
    'equal' a republished value carried at 5 dp)."""
    return int(min(d_rep, d_gho))


def unit(d: int) -> float:
    return 10.0 ** (-d)


def match(a, b, d):
    """Vectorised: a equals b after rounding to d decimals (either side rounded)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    d = np.asarray(d, dtype=float)
    tol = np.maximum(0.5 * 10.0 ** (-d) * (1 + 1e-7), REL_TOL * np.abs(b)) + EPS * np.maximum(1.0, np.abs(b))
    with np.errstate(invalid="ignore"):
        return np.abs(a - b) <= tol


def nontrivial(v, d):
    """Pre-registered: exclude common round numbers (0, 100); operationalised:
    also exclude values with < 2 significant digits at the compared precision,
    where an exact coincidence is cheap."""
    v = np.asarray(v, dtype=float)
    d = np.asarray(d, dtype=float)
    triv = np.zeros(v.shape, bool)
    for t in TRIVIAL_VALUES:
        triv |= match(v, t, d)
    small = np.abs(v) < MIN_UNITS_NONTRIVIAL * 10.0 ** (-d) - EPS
    return ~triv & ~small


def sigdigits(v, d):
    """Significant digits of v displayed at d decimals, trailing zeros stripped
    (conservative: 12.0 at 1 dp counts 2, 1,400,000 counts 2)."""
    v = np.abs(np.asarray(v, dtype=float))
    d = np.asarray(d, dtype=float) * np.ones_like(v)
    out = np.zeros(v.shape, dtype=int)
    for i, (x, dd) in enumerate(zip(v.ravel(), d.ravel())):
        if not np.isfinite(x) or x == 0:
            continue
        n = int(round(x * 10.0 ** dd))  # integer at the display resolution
        if n == 0:
            continue
        s = str(n).rstrip("0")
        out.flat[i] = len(s)
    return out


# ----------------------------------------------------------------------------- D1 / D4
def d1_match(cells: pd.DataFrame) -> pd.Series:
    """cells: columns rep, gho, d -> boolean exact match."""
    return pd.Series(match(cells.rep, cells.gho, cells.d), index=cells.index)


# ----------------------------------------------------------------------------- D2
def d2_scaling(cells: pd.DataFrame, tol: float = SCALE_TOL, kmax: int = 6) -> pd.DataFrame:
    """Scaling signature on mismatching cells.

    Input columns: rep, gho, d.  Returns a frame (same index) with
      k        : integer power of ten (NaN if no signature)
      ratio    : rep/gho
      exact    : rep equals gho*10**k at precision d (part of the 2nd signal)
    Only cells that do NOT match at k=0 and whose values are non-trivial are
    eligible.
    """
    rep = cells.rep.to_numpy(float)
    gho = cells.gho.to_numpy(float)
    d = cells.d.to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = rep / gho
        lg = np.log10(np.abs(ratio))
    k = np.round(lg)
    ok = (
        np.isfinite(lg)
        & (gho != 0)
        & (rep != 0)
        & (ratio > 0)
        & (k != 0)
        & (np.abs(k) <= kmax)
        & ~match(rep, gho, d)
    )
    with np.errstate(invalid="ignore", over="ignore"):
        near = np.abs(ratio / 10.0 ** k - 1.0) <= tol + EPS
    ok &= near
    # both values must carry >= 2 significant digits (rep at its precision d,
    # gho at precision d+k: gho*10^k has resolution 10^-d) so that the ratio is meaningful
    ok &= nontrivial(rep, d) & nontrivial(gho, d + np.where(np.isfinite(k), k, 0))
    ok &= sigdigits(rep, d) >= 2  # a 1-significant-digit value (0.1, 5) cannot carry a ratio signature
    exact = ok & match(rep, gho * 10.0 ** np.where(np.isfinite(k), k, 0), d)
    return pd.DataFrame(
        {"k": np.where(ok, k, np.nan), "ratio": ratio, "exact": exact}, index=cells.index
    )


# ----------------------------------------------------------------------------- D3
def d3_candidates(cells: pd.DataFrame, alts: pd.DataFrame) -> pd.DataFrame:
    """Swap candidates.

    cells: one row per republished cell with columns
        key, rep, gho, d   (key = any hashable cell id; gho = the correct cell)
    alts:  candidate alternative GHO cells, columns
        key, pattern, alt_iso3, alt_year, alt_variant, alt_value
    Returns the alts rows that qualify: rep equals alt at precision while
    (pre-registered) not equalling the correct cell, and (operationalised
    "non-trivial") rep is not 0/100 nor < 2 significant digits, the correct and
    the alternative cell differ by > MIN_SEP_UNITS display units (neighbours
    that share the value are excluded), and rep differs from the correct cell
    by > MIN_SEP_UNITS display units.
    """
    m = alts.merge(cells[["key", "rep", "gho", "d"]], on="key", how="inner")
    if m.empty:
        return m.assign(n_alt_matches=pd.Series(dtype=int))
    u = 10.0 ** (-m.d.to_numpy(float))
    rep, gho, alt, d = (m.rep.to_numpy(float), m.gho.to_numpy(float),
                        m.alt_value.to_numpy(float), m.d.to_numpy(float))
    q = (
        match(rep, alt, d)
        & ~match(rep, gho, d)
        & nontrivial(rep, d)
        & (sigdigits(rep, d) >= MIN_SIG_D3)
        & (np.abs(alt - gho) > MIN_SEP_UNITS * u)
        & (np.abs(rep - gho) > MIN_SEP_UNITS * u)
    )
    out = m[q].copy()
    # distinct alternative cells matched (ISO and alphabetical neighbour can be the same cell)
    cell = out.alt_iso3.astype(str) + "|" + out.alt_year.astype(str) + "|" + out.alt_variant.astype(str)
    out["n_alt_matches"] = cell.groupby(out.key).transform("nunique")
    return out


def runs(years: pd.Series) -> pd.Series:
    """Length of the run of consecutive integers each year belongs to."""
    y = years.sort_values()
    grp = (y.diff() != 1).cumsum()
    ln = grp.map(grp.value_counts())
    return ln.reindex(years.index)


def confirm_swaps(hits: pd.DataFrame, run_len: int = RUN_CONFIRM, span: pd.DataFrame | None = None,
                  span_cover: float = SPAN_COVER) -> pd.DataFrame:
    """Second, independent signal for D3 hits.

    hits columns: series, variant, iso3, year, pattern, alt_iso3, alt_year, alt_variant
    Adds: run_len (consecutive years sharing the same series/variant/iso3/
    pattern/alt mapping), reciprocal (bool), confirmed (bool), evidence2 (str).

    * other_sex: reciprocal = the opposite-sex republished cell of the same
      country-year is also an other_sex hit (male<->female exchanged).
    * country neighbour: reciprocal = the neighbour's republished cell equals
      this country's GHO value in the same year (A<->B exchanged).
    * year shift: no reciprocity; needs a run of >= run_len consecutive years
      shifted the same way.
    Any pattern is also confirmed by a run of >= run_len.  If `span` (columns
    series, variant, iso3, n_span = number of compared cells) is given, a run
    confirms only when it also covers >= span_cover of n_span (post-hoc).
    The alternative must be unique (n_alt_matches == 1) for any confirmation.
    """
    h = hits.copy()
    if h.empty:
        for c, v in (("run_len", 0), ("reciprocal", False), ("confirmed", False), ("evidence2", "")):
            h[c] = pd.Series(dtype=type(v))
        return h
    # run: the "alt relation" must be constant along the run
    rel = np.where(h.pattern.str.startswith("year"), h.pattern,
                   h.pattern + ":" + h.alt_iso3.astype(str) + ":" + h.alt_variant.astype(str))
    h["_rel"] = rel
    h["run_len"] = 0
    for _, g in h.groupby(["series", "variant", "iso3", "_rel"], sort=False):
        yrs = pd.Series(sorted(set(g.year)))
        rl = dict(zip(yrs, runs(yrs)))
        h.loc[g.index, "run_len"] = g.year.map(rl).to_numpy()
    keyset = set(zip(h.series, h.variant, h.iso3, h.year, h.pattern, h.alt_iso3, h.alt_variant))
    rec = []
    for r in h.itertuples(index=False):
        if r.pattern in ("other_sex", "other_residence"):
            rec.append((r.series, r.alt_variant, r.iso3, r.year, r.pattern, r.iso3, r.variant) in keyset)
        elif r.pattern in ("iso_neighbour", "alpha_neighbour"):
            rec.append(any((r.series, r.variant, r.alt_iso3, r.year, p, r.iso3, r.variant) in keyset
                           for p in ("iso_neighbour", "alpha_neighbour")))
        else:
            rec.append(False)
    h["reciprocal"] = rec
    need = pd.Series(run_len, index=h.index, dtype=float)
    if span is not None:
        n = h.merge(span, on=["series", "variant", "iso3"], how="left")["n_span"].fillna(0).to_numpy()
        need = np.maximum(run_len, np.ceil(span_cover * n))
        h["n_span"] = n
    run_ok = h.run_len >= need
    uniq = h.n_alt_matches.eq(1) if "n_alt_matches" in h else True
    h["confirmed"] = (h.reciprocal | run_ok) & uniq
    h["evidence2"] = np.where(h.reciprocal, "reciprocal exchange",
                              np.where(run_ok, "run of " + h.run_len.astype(str) + " consecutive years", ""))
    if isinstance(uniq, pd.Series):
        h.loc[~uniq & (h.evidence2 != ""), "evidence2"] += " (alternative not unique -> not confirmed)"
    return h.drop(columns="_rel")


# ----------------------------------------------------------------------------- neighbours
def neighbour_pairs(codes_names: pd.DataFrame) -> pd.DataFrame:
    """codes_names: iso3, name.  Returns iso3, alt_iso3, pattern for the ISO-code
    neighbours (adjacent in sorted ISO3) and alphabetical-name neighbours."""
    out = []
    for col, pat in (("iso3", "iso_neighbour"), ("name", "alpha_neighbour")):
        s = codes_names.sort_values(col).iso3.tolist()
        for i, c in enumerate(s):
            for j in (i - 1, i + 1):
                if 0 <= j < len(s):
                    out.append((c, s[j], pat))
    return pd.DataFrame(out, columns=["iso3", "alt_iso3", "pattern"]).drop_duplicates()


def offset_pairs(codes_names: pd.DataFrame, offset: int = 7) -> pd.DataFrame:
    """Null-model 'neighbours' (ISO list offset by +-offset): used only for the
    post-hoc chance baseline."""
    s = codes_names.sort_values("iso3").iso3.tolist()
    out = [(c, s[j], "null_iso_offset") for i, c in enumerate(s) for j in (i - offset, i + offset)
           if 0 <= j < len(s)]
    return pd.DataFrame(out, columns=["iso3", "alt_iso3", "pattern"])
