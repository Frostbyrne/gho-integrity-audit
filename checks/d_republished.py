"""Section D of CHECKS.md: republished copies (WB WDI/HNP, UN SDG, OWID) vs GHO.

Run:  nice -n 19 taskset -c 1 fetch/.venv/bin/python checks/d_republished.py
Outputs (out/): d_match_rates.csv, d_flags.parquet, d_summary.csv, d_top_examples.md,
                d_baselines.csv (post-hoc chance baselines), d_mapping_used.csv

Pre-registered vs post-hoc
--------------------------
Pre-registered (CHECKS.md D1-D4): exact-match rate, scaling 10^k within 1 %,
swap to other sex / ISO- or alphabetical-neighbour country / year+-1, vintage
drift reported only in aggregate; LIKELY ERROR needs "a second, independent
signal".  Operationalisations fixed here before looking at any flag: see
d_lib.py constants.  Everything else is labelled `post-hoc` in the outputs:
  * other_residence swap (urban<->rural), by analogy with other_sex
  * SDG SH_STA_MALR -> MALARIA_EST_INCIDENCE fallback (mapped SDGMALARIA has 0 GHO rows)
  * chance baselines (year+-2, ISO-offset+-7) in d_baselines.csv
  * series-level "undocumented unit convention" when >50 % of a series' cells
    carry the same 10^k
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d_lib as L  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "data", ROOT / "out"

AGENCY_RX = re.compile(
    r"World Health Organi[sz]ation|\bWHO\b|UNICEF|United Nations Children|"
    r"Inter-agency Group for Child Mortality|\bIGME\b|UNAIDS|Joint United Nations Programme on HIV",
    re.I,
)
# documented unit differences (REPUBLISHERS.md "Quirks" 1 + series_map notes).
# factor f: republished * f is in GHO units.
DOC_UNITS = {
    ("WB_WDI", "SH.MED.PHYS.ZS"): 10, ("WB_WDI", "SH.MED.NUMW.P3"): 10,
    ("WB_WDI", "SH.MED.CMHW.P3"): 10, ("WB_WDI", "SH.MED.BEDS.ZS"): 10,
    ("UN_SDG", "SH_STA_STNTN"): 1e-3,
}
POSTHOC_CODE_FALLBACK = {("UN_SDG", "SH_STA_MALR"): "MALARIA_EST_INCIDENCE"}
SDG_LOC = {None: "total", "ALLAREA": "total", "URBAN": "urban", "RURAL": "rural",
           "CITY": "city", "TSUB": "town"}
GHO_RES = {"RESIDENCEAREATYPE_TOTL": "total", "RESIDENCEAREATYPE_URB": "urban",
           "RESIDENCEAREATYPE_RUR": "rural", "RESIDENCEAREATYPE_CITY": "city",
           "RESIDENCEAREATYPE_TOWN": "town"}
GHO_SEX = {"SEX_BTSX": "both", "SEX_MLE": "male", "SEX_FMLE": "female"}
# dimension values that mean "no breakdown" for the headline cell
NEUTRAL_RX = re.compile(r"(?:_TOTL|_TOTAL)$|^AGEGROUP_YEARSALL$|^GHECAUSE_GHE000000$")
AGE_OVERRIDE = {"CHILDMORT10TO19": "AGEGROUP_YEARS10-19", "DEATHADO": "AGEGROUP_YEARS10-19"}


def log(*a):
    print(*a, flush=True)


# ============================================================================ mapping
def load_mapping() -> pd.DataFrame:
    m = pd.read_csv(DATA / "series_map.csv")
    m = m[m.confidence.eq("high") & m.gho_indicator_code.notna()].copy()
    m["agency_ok"] = m.source_attribution.fillna("").str.contains(AGENCY_RX)
    m["producer_differs"] = m.note.fillna("").str.contains("PRODUCER DIFFERS", case=False)
    m["unit_factor"] = 1.0
    for (src, code), f in DOC_UNITS.items():
        m.loc[(m.source == src) & (m.series_code == code), "unit_factor"] = f
    m.loc[m.note.fillna("").str.contains(r"UNIT:.*\(x10\)"), "unit_factor"] = 10.0
    m["gho_code_used"] = m.gho_indicator_code
    m["mapping_label"] = "pre-registered"
    for (src, code), g in POSTHOC_CODE_FALLBACK.items():
        sel = (m.source == src) & (m.series_code == code)
        m.loc[sel, "gho_code_used"] = g
        m.loc[sel, "mapping_label"] = "post-hoc (fallback code)"
    m["republisher"] = m.source.replace({"WB_HNP": "WB", "WB_WDI": "WB", "UN_SDG": "SDG"})
    return m


# ============================================================================ republishers
def load_rep(m: pd.DataFrame) -> pd.DataFrame:
    frames = []
    cols = ["source", "series_code", "country_iso3", "year", "sex", "other_dims", "value"]
    for fn in ("wdi", "sdg", "owid"):
        codes = m.series_code[m.source.str.lower().str.contains({"wdi": "wb", "sdg": "sdg", "owid": "owid"}[fn])]
        if codes.empty:
            continue
        d = pd.read_parquet(DATA / f"{fn}.parquet", columns=cols,
                            filters=[("series_code", "in", sorted(codes.unique()))])
        d = d[d.value.notna() & d.country_iso3.notna()]
        od = d.other_dims.map(json.loads)
        if fn == "wdi":
            d = d[~od.map(lambda o: bool(o.get("is_aggregate", False)))]
            od = od.loc[d.index]
            d["url_loc"] = od.map(lambda o: o.get("wb_country_id"))
            d["res"] = np.select([d.series_code.str.contains(r"\.RU\."), d.series_code.str.contains(r"\.UR\.")],
                                 ["rural", "urban"], "total")
        elif fn == "sdg":
            d["url_loc"] = od.map(lambda o: o.get("geoAreaCode"))
            d["res"] = od.map(lambda o: SDG_LOC.get(o.get("dim:Location"), "other"))
        else:
            d["url_loc"] = od.map(lambda o: o.get("slug"))
            d["res"] = "total"
        d["sex"] = d.sex.fillna("both").astype(object)
        frames.append(d.drop(columns="other_dims"))
    r = pd.concat(frames, ignore_index=True)
    r = r.merge(m[["source", "series_code"]], on=["source", "series_code"])
    return r


# ============================================================================ GHO
def load_gho(codes) -> pd.DataFrame:
    cols = ["IndicatorCode", "SpatialDimType", "SpatialDim", "TimeDimInt", "Dim1", "Dim2", "Dim3",
            "DataSourceDim", "NumericValue", "Value", "Archived", "Date"]
    t = pq.read_table(DATA / "gho_all.parquet", columns=cols,
                      filters=[("IndicatorCode", "in", sorted(set(codes))), ("SpatialDimType", "=", "COUNTRY")])
    g = t.to_pandas()
    # some indicators (e.g. WSH_SANITATION_OD) publish only the display string: fall back to its leading number
    # ('13', '26.4 [23.0-29.7]'); censored strings like '<1' / '>99' stay unparsed and are skipped
    parsed = pd.to_numeric(g.Value.str.extract(r"^\s*(-?\d+(?:\.\d+)?)(?:\s|\[|$)", expand=False), errors="coerce")
    n_fb = int((g.NumericValue.isna() & parsed.notna()).sum())
    if n_fb:
        log("GHO NumericValue null but Value parseable (used as fallback):", n_fb,
            g.loc[g.NumericValue.isna() & parsed.notna()].IndicatorCode.value_counts().head(10).to_dict())
    g["NumericValue"] = g.NumericValue.fillna(parsed)
    g = g[g.NumericValue.notna()]
    out = []
    for code, gg in g.groupby("IndicatorCode"):
        dims = gg[["Dim1", "Dim2", "Dim3", "DataSourceDim"]]
        sex = pd.Series("both", index=gg.index, dtype=object)
        res = pd.Series("total", index=gg.index, dtype=object)
        keep = pd.Series(True, index=gg.index)
        age_ovr = AGE_OVERRIDE.get(code)
        single = {c: (dims[c].dropna().nunique() == 1) for c in dims.columns}
        for c in dims.columns:
            v = dims[c]
            is_sex = v.isin(GHO_SEX.keys())
            is_res = v.isin(GHO_RES.keys())
            sex = sex.where(~is_sex, v.map(GHO_SEX))
            res = res.where(~is_res, v.map(GHO_RES))
            neutral = v.isna() | v.str.contains(NEUTRAL_RX, na=False) | is_sex | is_res
            if c == "DataSourceDim":
                neutral |= v.notna()  # survey source: kept; duplicates become 'ambiguous'
            if age_ovr:
                neutral = (neutral & ~v.str.startswith("AGEGROUP_", na=False)) | v.eq(age_ovr)
            elif single[c]:
                neutral |= v.notna()
            keep &= neutral
        gg = gg[keep].assign(sex=sex[keep], res=res[keep])
        if gg.sex.nunique() == 1 and gg.sex.iloc[0] != "both":
            gg["sex"] = "*"  # single-sex indicator (e.g. women 15-49): sex is not a dimension
        out.append(gg)
    g = pd.concat(out, ignore_index=True)
    # one value per cell; identical duplicates collapse, different ones -> ambiguous
    agg = g.groupby(["IndicatorCode", "SpatialDim", "TimeDimInt", "sex", "res"]).agg(
        gho=("NumericValue", "first"), gho_min=("NumericValue", "min"), gho_max=("NumericValue", "max"),
        gho_n=("NumericValue", "size"), gho_display=("Value", "first"), archived=("Archived", "max"),
        gho_date=("Date", "max"),
    ).reset_index()
    agg["ambiguous"] = (agg.gho_max - agg.gho_min) > 1e-9 * np.maximum(1, agg.gho_max.abs())
    # censored display ('<0.01', '>99'): NumericValue is a bound placeholder, not a value -> not compared
    agg["censored"] = agg.gho_display.fillna("").str.lstrip().str.match(r"[<>]")
    agg = agg.rename(columns={"IndicatorCode": "gho_code", "SpatialDim": "iso3", "TimeDimInt": "year"})
    return agg


def country_names() -> pd.DataFrame:
    d = json.load(open(DATA / "gho_dimensions.json"))
    vals = next(x for x in d["dimensions"] if x["Code"] == "COUNTRY")["values"]
    return pd.DataFrame([(v["Code"], v["Title"]) for v in vals], columns=["iso3", "name"])


# ============================================================================ urls
def rep_url(source, series_code, iso3, year, url_loc):
    if source.startswith("WB"):
        return f"https://data.worldbank.org/indicator/{series_code}?locations={url_loc}"
    if source == "UN_SDG":
        return (f"https://unstats.un.org/sdgs/UNSDGAPIV5/v1/sdg/Series/Data?seriesCode={series_code}"
                f"&areaCode={url_loc}&timePeriod={year}")
    slug = series_code.split("::")[0]
    return f"https://ourworldindata.org/grapher/{slug}?tab=table&country={iso3}"


def gho_url(code, iso3, year):
    return f"https://ghoapi.azureedge.net/api/{code}?$filter=SpatialDim eq '{iso3}' and TimeDim eq {year}"


# ============================================================================ main
def main():
    OUT.mkdir(exist_ok=True)
    m = load_mapping()
    log("high mappings", len(m), "agency_ok", int(m.agency_ok.sum()), "producer_differs", int(m.producer_differs.sum()))
    m.to_csv(OUT / "d_mapping_used.csv", index=False,
             columns=["source", "series_code", "gho_indicator_code", "gho_code_used", "mapping_label",
                      "agency_ok", "producer_differs", "unit_factor", "method", "note"])
    mu = m[m.agency_ok & ~m.producer_differs].copy()
    rep = load_rep(mu)
    log("rep rows", len(rep))
    gho = load_gho(mu.gho_code_used)
    log("gho cells", len(gho), "ambiguous", int(gho.ambiguous.sum()))
    names = country_names()

    # ------------------------------------------------------------- precision per series
    rep = rep.merge(mu[["source", "series_code", "gho_code_used", "unit_factor", "republisher", "mapping_label"]],
                    on=["source", "series_code"])
    dprec = rep.groupby(["source", "series_code"]).value.apply(L.infer_decimals).rename("d_rep_raw").reset_index()
    gprec = gho.groupby("gho_code").gho.apply(L.infer_decimals).rename("d_gho").reset_index()
    rep = rep.merge(dprec, on=["source", "series_code"]).merge(gprec, left_on="gho_code_used", right_on="gho_code", how="left")
    rep["gho_code"] = rep.gho_code_used  # keep the code even when GHO has no rows for it
    rep["d_rep"] = rep.d_rep_raw - np.round(np.log10(rep.unit_factor)).astype(int)
    rep["d"] = np.minimum(rep.d_rep, rep.d_gho.fillna(rep.d_rep)).astype(int)
    rep["rep_raw"] = rep.value
    rep["rep"] = rep.value * rep.unit_factor
    # sex key for single-sex GHO indicators
    single_sex = set(gho.loc[gho.sex == "*", "gho_code"])
    rep["gsex"] = np.where(rep.gho_code.isin(single_sex), "*", rep.sex)
    # a single-sex republished series (e.g. SDG maternal mortality, sex=female) mapped 'curated' to a GHO
    # indicator without a sex dimension compares with GHO's only (both) cell; WB .FE/.MA 'base code'
    # variants never do (they need a real GHO sex filter).
    gsexes = gho.groupby("gho_code").sex.agg(lambda x: set(x)).to_dict()
    meth = mu.set_index(["source", "series_code"]).method.to_dict()
    for (src, sc), g in rep.groupby(["source", "series_code"]):
        sx = set(g.sex)
        if len(sx) == 1 and meth.get((src, sc)) == "curated":
            x = next(iter(sx))
            have = gsexes.get(g.gho_code.iloc[0], set())
            if x not in have and have == {"both"}:
                rep.loc[g.index, "gsex"] = "both"

    key = ["gho_code", "iso3", "year"]
    gcols = ["gho", "gho_display", "ambiguous", "censored", "archived"]
    rep = rep.rename(columns={"country_iso3": "iso3"})
    cells = rep.merge(gho.rename(columns={"sex": "gsex"})[key + ["gsex", "res"] + gcols],
                      on=key + ["gsex", "res"], how="left")
    cells["key"] = np.arange(len(cells))
    cells["series_variant"] = cells.sex + "/" + cells.res
    # no GHO counterpart at all for these codes?
    present = set(gho.gho_code)
    cells["gho_code_has_data"] = cells.gho_code.isin(present)
    common = cells[cells.gho.notna() & ~cells.ambiguous.fillna(False).astype(bool)
                   & ~cells.censored.fillna(False).astype(bool)].copy()
    common["match"] = L.d1_match(common).to_numpy()

    # ------------------------------------------------------------- D1 match rates
    grp = ["republisher", "source", "series_code", "series_variant", "gho_code", "mapping_label"]
    gho_cnt = gho.groupby(["gho_code", "sex", "res"]).size().rename("n_gho_cells").reset_index()
    mr = cells.groupby(grp, dropna=False).agg(
        n_rep_cells=("key", "size"), unit_factor=("unit_factor", "first"), d_rep=("d_rep", "first"),
        d_gho=("d_gho", "first"), d_cmp=("d", "first"),
        n_ambiguous=("ambiguous", lambda s: int(s.fillna(False).astype(bool).sum())),
        n_gho_censored=("censored", lambda s: int(s.fillna(False).astype(bool).sum())),
        gho_has_data=("gho_code_has_data", "first"),
    ).reset_index()
    mm = common.groupby(grp).agg(n_common=("match", "size"), n_match=("match", "sum")).reset_index()
    rel = (common.rep - common.gho).abs() / common.gho.abs().replace(0, np.nan)
    common["abs_rel_diff"] = rel
    med = common[~common.match].groupby(grp).abs_rel_diff.median().rename("median_abs_rel_diff_mismatch").reset_index()
    mr = mr.merge(mm, on=grp, how="left").merge(med, on=grp, how="left")
    mr[["n_common", "n_match"]] = mr[["n_common", "n_match"]].fillna(0).astype(int)
    mr["match_rate"] = mr.n_match / mr.n_common.replace(0, np.nan)
    mr["rep_only_cells"] = mr.n_rep_cells - mr.n_common - mr.n_ambiguous - mr.n_gho_censored
    # GHO record timestamps (vintage evidence for D4): latest 'Date' among the indicator's records
    gdate = gho.groupby("gho_code").gho_date.max().str[:10].rename("gho_latest_record_date").reset_index()
    mr = mr.merge(gdate, on="gho_code", how="left")

    # ------------------------------------------------------------- D2 scaling
    sc = L.d2_scaling(common[["rep", "gho", "d"]])
    common = common.join(sc[["k", "ratio", "exact"]])
    k_share = (common[common.k.notna()].groupby(grp + ["k"]).size().rename("n_k").reset_index()
               .merge(mr[grp + ["n_common"]], on=grp))
    k_share["share"] = k_share.n_k / k_share.n_common
    systematic = k_share[k_share.share > 0.5]
    gr = gho.groupby(["gho_code", "sex", "res"]).gho.agg(["min", "max"]).reset_index()
    d2 = common[common.k.notna()].merge(gr.rename(columns={"sex": "gsex"}), on=["gho_code", "gsex", "res"], how="left")
    d2 = d2.merge(systematic[grp + ["k"]].assign(systematic=True), on=grp + ["k"], how="left")
    d2["systematic"] = d2.systematic.fillna(False).astype(bool)
    d2["outside_range"] = (d2.rep > d2["max"]) | (d2.rep < d2["min"])
    d2["run_len"] = 0
    for _, g in d2.groupby(grp + ["iso3", "k"]):
        yrs = pd.Series(sorted(set(g.year)))
        rl = dict(zip(yrs, L.runs(yrs)))
        d2.loc[g.index, "run_len"] = g.year.map(rl).to_numpy()
    d2["confirmed"] = d2.exact & (d2.outside_range | (d2.run_len >= 2)) & ~d2.systematic
    d2["pattern"] = "scale_10^" + d2.k.astype(int).astype(str)
    d2["evidence"] = [
        (f"ratio {r.ratio:.5g} = 10^{int(r.k)} within {abs(r.ratio / 10 ** r.k - 1):.2%}; "
         f"rescaled value {'equals' if r.exact else 'does not equal'} GHO at {int(r.d)} dp"
         + ("; outside GHO range [%.4g, %.4g]" % (r.min, r.max) if r.outside_range else "")
         + (f"; {int(r.run_len)}-year run" if r.run_len >= 2 else "")
         + ("; SERIES-WIDE (>50% of cells) -> unit convention, not a cell error" if r.systematic else ""))
        for r in d2.itertuples()]

    # ------------------------------------------------------------- D3 swaps
    nb = L.neighbour_pairs(names[names.iso3.isin(gho.iso3.unique())])
    nullnb = L.offset_pairs(names[names.iso3.isin(gho.iso3.unique())])
    gk = gho[~gho.ambiguous & ~gho.censored][["gho_code", "iso3", "year", "sex", "res", "gho"]].rename(columns={"sex": "gsex"})
    base = common[["key", "gho_code", "iso3", "year", "gsex", "res"]]
    alts = []

    def add(df, pattern, alt_iso, alt_year, alt_variant):
        alts.append(pd.DataFrame({"key": df.key.to_numpy(), "pattern": pattern, "alt_iso3": alt_iso,
                                  "alt_year": alt_year, "alt_variant": alt_variant, "alt_value": df.gho.to_numpy()}))

    # other sex: male<->female; both -> male or female
    for s_from, s_to in (("male", "female"), ("female", "male"), ("both", "male"), ("both", "female")):
        b = base[base.gsex == s_from].assign(alt_sex=s_to)
        j = b.merge(gk, left_on=["gho_code", "iso3", "year", "alt_sex", "res"],
                    right_on=["gho_code", "iso3", "year", "gsex", "res"], suffixes=("", "_g"))
        add(j, "other_sex", j.iso3.to_numpy(), j.year.to_numpy(), (j.alt_sex + "/" + j.res).to_numpy())
    # other residence (post-hoc)
    for r_from, r_to in (("urban", "rural"), ("rural", "urban"), ("total", "urban"), ("total", "rural")):
        b = base[base.res == r_from].assign(alt_res=r_to)
        j = b.merge(gk, left_on=["gho_code", "iso3", "year", "gsex", "alt_res"],
                    right_on=["gho_code", "iso3", "year", "gsex", "res"], suffixes=("", "_g"))
        add(j, "other_residence", j.iso3.to_numpy(), j.year.to_numpy(), (j.gsex + "/" + j.alt_res).to_numpy())
    # year shifts (+ null +-2)
    for dy, pat in ((-1, "year_minus1"), (1, "year_plus1"), (-2, "null_year_minus2"), (2, "null_year_plus2")):
        b = base.assign(alt_year=base.year + dy)
        j = b.merge(gk.rename(columns={"year": "alt_year"}), on=["gho_code", "iso3", "alt_year", "gsex", "res"])
        add(j, pat, j.iso3.to_numpy(), j.alt_year.to_numpy(), (j.gsex + "/" + j.res).to_numpy())
    # neighbours (+ null offset)
    for pairs in (nb, nullnb):
        b = base.merge(pairs, on="iso3")
        j = b.merge(gk.rename(columns={"iso3": "alt_iso3"}), on=["gho_code", "alt_iso3", "year", "gsex", "res"])
        for pat, jj in j.groupby("pattern"):
            add(jj, pat, jj.alt_iso3.to_numpy(), jj.year.to_numpy(), (jj.gsex + "/" + jj.res).to_numpy())
    alts = pd.concat(alts, ignore_index=True)
    is_null_alt = alts.pattern.str.startswith("null_")
    hits = pd.concat([L.d3_candidates(common[["key", "rep", "gho", "d"]], alts[~is_null_alt]),
                      L.d3_candidates(common[["key", "rep", "gho", "d"]], alts[is_null_alt])], ignore_index=True)
    hits = hits.merge(common[["key"] + grp + ["iso3", "year", "sex", "res", "rep_raw",
                                             "unit_factor", "gho_display", "url_loc", "archived"]], on="key")
    # alt_variant in republisher sex terms for reciprocity
    hits["variant"] = hits.series_variant
    # reciprocity across WB .FE/.MA/.RU/.UR series: they are separate series codes, so key on the base code
    hits["series"] = hits.source + "|" + hits.series_code.str.replace(r"\.(FE|MA|RU|UR)(?=\.|$)", "", regex=True)
    is_null = hits.pattern.str.startswith("null_")
    common["series"] = common.source + "|" + common.series_code.str.replace(r"\.(FE|MA|RU|UR)(?=\.|$)", "", regex=True)
    span = common.groupby(["series", "series_variant", "iso3"]).size().rename("n_span").reset_index().rename(
        columns={"series_variant": "variant"})
    hcols = ["key", "series", "variant", "iso3", "year", "pattern", "alt_iso3", "alt_year", "alt_variant", "n_alt_matches"]
    real = L.confirm_swaps(hits[~is_null][hcols], span=span)
    hits_real = hits[~is_null].merge(real[["key", "pattern", "alt_iso3", "alt_year", "alt_variant", "run_len", "n_span",
                                          "reciprocal", "confirmed", "evidence2"]],
                                     on=["key", "pattern", "alt_iso3", "alt_year", "alt_variant"])
    hits_real["confirm_rule"] = np.where(~hits_real.confirmed, "",
                                         np.where(hits_real.reciprocal, "reciprocal (pre-registered)",
                                                  "whole-series run (post-hoc)"))
    nulls = L.confirm_swaps(hits[is_null][hcols], span=span)

    # ------------------------------------------------------------- baselines (post-hoc)
    mism = common[~common.match]
    elig = mism[L.nontrivial(mism.rep, mism.d) & ((mism.rep - mism.gho).abs() > L.MIN_SEP_UNITS * 10.0 ** (-mism.d))]
    bl = []
    for pat, src_df in list(hits_real.groupby("pattern")) + list(nulls.merge(hits[["key", "republisher", "series_code"]].drop_duplicates(), on="key").groupby("pattern")):
        for rp, g in src_df.groupby("republisher"):
            bl.append({"pattern": pat, "republisher": rp, "cells_with_hit": g.key.nunique(),
                       "confirmed_cells": int(g.loc[g.confirmed, "key"].nunique()),
                       "eligible_mismatch_cells": int(elig[elig.republisher == rp].key.nunique()),
                       "label": "post-hoc baseline" if pat.startswith("null_") else
                       ("post-hoc" if pat == "other_residence" else "pre-registered")})
    bl = pd.DataFrame(bl)
    bl["hit_rate"] = bl.cells_with_hit / bl.eligible_mismatch_cells
    bl.to_csv(OUT / "d_baselines.csv", index=False)
    # per-series real-vs-null hit counts (post-hoc): the shift pattern is evidence only if it beats +-2
    allh = pd.concat([hits_real[["key", "pattern", "republisher", "series_code"]],
                      nulls[["key", "pattern"]].merge(hits[["key", "republisher", "series_code"]].drop_duplicates("key"), on="key")])
    bls = allh.groupby(["republisher", "series_code", "pattern"]).key.nunique().unstack(fill_value=0)
    bls.to_csv(OUT / "d_baselines_by_series.csv")

    # ------------------------------------------------------------- post-hoc: sex-ordering inversion
    sx = common[common.sex.isin(["male", "female"])]
    pv = sx.pivot_table(index=["republisher", "source", "series", "res", "iso3", "year"], columns="sex",
                        values=["rep", "gho", "d"], aggfunc="first").dropna()
    inv_rows = []
    if len(pv):
        pv.columns = [f"{a}_{b}" for a, b in pv.columns]
        pv = pv.reset_index()
        u = 10.0 ** (-pv.d_male)
        rd, gd = pv.rep_male - pv.rep_female, pv.gho_male - pv.gho_female
        straight = (pv.rep_male - pv.gho_male).abs() + (pv.rep_female - pv.gho_female).abs()
        swapped = (pv.rep_male - pv.gho_female).abs() + (pv.rep_female - pv.gho_male).abs()
        pv["inv"] = (rd * gd < 0) & (rd.abs() > L.MIN_SEP_UNITS * u) & (gd.abs() > L.MIN_SEP_UNITS * u) & (swapped < straight)
        for (rp, src, ser, res, iso), g in pv.groupby(["republisher", "source", "series", "res", "iso3"]):
            n, k = len(g), int(g.inv.sum())
            if n >= 5 and k / n >= 0.8:
                inv_rows.append({"republisher": rp, "source": src, "series": ser, "res": res, "iso3": iso, "n_years": n,
                                 "n_inverted": k, "y0": int(g.year.min()), "y1": int(g.year.max()),
                                 "rep_m_minus_f_median": float(rd[g.index].median()),
                                 "gho_m_minus_f_median": float(gd[g.index].median())})
    inv = pd.DataFrame(inv_rows)
    inv.to_csv(OUT / "d_sex_order_inversion.csv", index=False)
    log("sex-order inversion blocks (post-hoc):", len(inv))

    # ------------------------------------------------------------- flags table
    def urls(df, alt_iso, alt_year):
        return (
            [rep_url(s, c, i, y, u) for s, c, i, y, u in zip(df.source, df.series_code, df.iso3, df.year, df.url_loc)],
            [gho_url(g, i, y) for g, i, y in zip(df.gho_code, df.iso3, df.year)],
            [gho_url(g, i, y) for g, i, y in zip(df.gho_code, alt_iso, alt_year)],
        )

    fl2 = d2.copy()
    fl2["check"] = "D2"
    fl2["class"] = np.where(fl2.confirmed, "LIKELY ERROR", "ANOMALY")
    fl2.loc[fl2.systematic, "class"] = "SERIES UNIT CONVENTION (post-hoc)"
    fl2["alt_iso3"], fl2["alt_year"], fl2["alt_variant"] = fl2.iso3, fl2.year, fl2.series_variant
    fl2["alt_value"] = fl2.gho * 10.0 ** fl2.k
    fl2["alt_desc"] = "GHO correct cell x 10^" + fl2.k.astype(int).astype(str)
    fl2["label"] = np.where(fl2.systematic, "post-hoc", "pre-registered")
    fl2["n_alt_matches"] = 1
    fl2["reciprocal"] = False
    fl2["n_span"] = np.nan
    fl2["confirm_rule"] = np.where(fl2.confirmed, "exact rescaled + out-of-range/2-yr run (pre-registered 2nd signal)", "")

    fl3 = hits_real.copy()
    fl3["check"] = "D3"
    fl3["class"] = np.where(fl3.confirmed, "LIKELY ERROR", "ANOMALY")
    fl3["k"], fl3["ratio"] = np.nan, fl3.rep / fl3.gho
    fl3["alt_desc"] = ("GHO " + fl3.alt_iso3 + " " + fl3.alt_year.astype(str) + " " + fl3.alt_variant)
    fl3["label"] = np.where(fl3.pattern == "other_residence", "post-hoc", "pre-registered")
    fl3["evidence"] = (
        "republished equals " + fl3.alt_desc + " (" + fl3.alt_value.round(6).astype(str) + ") at " + fl3.d.astype(str)
        + " dp, not the correct cell (" + fl3.gho.round(6).astype(str) + "); matches " + fl3.n_alt_matches.astype(str)
        + " alternative cell(s)" + np.where(fl3.evidence2 != "", "; 2nd signal: " + fl3.evidence2, "; no 2nd signal"))
    keep = ["check", "pattern", "class", "label", "republisher", "source", "series_code", "series_variant", "gho_code",
            "mapping_label", "iso3", "year", "sex", "res", "rep_raw", "unit_factor", "rep", "gho", "gho_display", "d",
            "alt_iso3", "alt_year", "alt_variant", "alt_value", "alt_desc", "k", "ratio", "run_len", "n_span", "reciprocal",
            "n_alt_matches", "confirm_rule", "archived", "evidence"]
    parts = [fl2.assign(alt_year=fl2.alt_year.astype(int))[keep + ["url_loc"]], fl3[keep + ["url_loc"]]]
    if len(inv):
        # one ANOMALY row per inverted block, anchored on its last year (post-hoc check)
        anchor = common[common.sex.eq("female")].merge(inv[["series", "res", "iso3", "y1", "n_years", "n_inverted", "y0",
                                                           "rep_m_minus_f_median", "gho_m_minus_f_median"]],
                                                      left_on=["series", "res", "iso3", "year"],
                                                      right_on=["series", "res", "iso3", "y1"])
        fi = anchor.assign(check="D3", pattern="sex_order_inversion", **{"class": "ANOMALY"}, label="post-hoc",
                           alt_iso3=anchor.iso3, alt_year=anchor.year, alt_variant="male/" + anchor.res,
                           alt_value=np.nan, alt_desc="GHO same country-year, male", k=np.nan,
                           ratio=anchor.rep / anchor.gho, run_len=anchor.n_inverted, n_span=anchor.n_years,
                           reciprocal=False, n_alt_matches=0, confirm_rule="",
                           evidence=["republisher male-female gap has the opposite sign to GHO's in %d of %d years "
                                     "%d-%d (median M-F: republisher %+.4g, GHO %+.4g) and the sex-swapped pairing is "
                                     "closer than the straight one" % (a, b, c, e, f, g)
                                     for a, b, c, e, f, g in zip(anchor.n_inverted, anchor.n_years, anchor.y0,
                                                                 anchor.y1, anchor.rep_m_minus_f_median,
                                                                 anchor.gho_m_minus_f_median)])
        fi = fi.rename(columns={"rep": "rep", "gho": "gho"})
        parts.append(fi[keep + ["url_loc"]])
    flags = pd.concat(parts, ignore_index=True)
    flags = flags.rename(columns={"rep_raw": "republished_value", "rep": "republished_value_gho_units",
                                  "gho": "gho_value", "gho_display": "gho_value_display", "d": "compare_decimals",
                                  "res": "residence"})
    ru, gu, au = urls(flags.rename(columns={}), flags.alt_iso3, flags.alt_year)
    flags["url_republisher"], flags["url_gho"], flags["url_gho_alt"] = ru, gu, au
    flags = flags.drop(columns="url_loc").sort_values(["class", "check", "pattern", "republisher", "series_code", "iso3", "year"])
    flags["alt_year"] = flags.alt_year.astype(int)
    flags["archived"] = flags.archived.fillna(False).astype(bool)
    flags.to_parquet(OUT / "d_flags.parquet", index=False, compression="zstd")

    # ------------------------------------------------------------- D4 + summary
    sig_keys = set(fl3.key) | set(d2.loc[~d2.systematic, "key"])
    common["signature"] = common.key.isin(sig_keys)
    common["drift"] = ~common.match & ~common.signature & ~common.key.isin(d2.loc[d2.systematic, "key"])
    common["recent"] = common.year >= common.groupby(grp).year.transform("max") - 4
    d4 = common.groupby(grp).agg(n_common=("key", "size"), n_mismatch=("match", lambda s: int((~s).sum())),
                                 n_signature=("signature", "sum"), n_drift=("drift", "sum"),
                                 n_drift_last5y=("drift", lambda s: int((s & common.loc[s.index, "recent"]).sum()))
                                 ).reset_index()
    d4["drift_share"] = d4.n_drift / d4.n_common
    cls = flags.groupby(grp[:-1] + ["check", "class"]).size().unstack(["check", "class"], fill_value=0)
    cls.columns = [f"{a}_{b.replace(' ', '_')}" for a, b in cls.columns]
    summ = mr.merge(d4.drop(columns="n_common"), on=grp, how="left").merge(
        cls.reset_index(), on=grp[:-1], how="left")
    for c in summ.columns:
        if c.startswith("D2_") or c.startswith("D3_") or c.startswith("n_"):
            summ[c] = summ[c].fillna(0).astype(int)
    summ = summ.sort_values(["republisher", "series_code", "series_variant"])
    mr.sort_values(["republisher", "series_code", "series_variant"]).to_csv(OUT / "d_match_rates.csv", index=False, float_format="%.6g")
    summ.to_csv(OUT / "d_summary.csv", index=False, float_format="%.6g")

    # republisher-level D4 statement
    rl = summ.groupby("republisher").agg(n_common=("n_common", "sum"), n_match=("n_match", "sum"),
                                         n_drift=("n_drift", "sum"), n_series=("series_code", "nunique"))
    rl["match_rate"] = rl.n_match / rl.n_common
    rl["drift_share"] = rl.n_drift / rl.n_common
    rl.to_csv(OUT / "d_republisher_overview.csv", float_format="%.6g")
    log(rl.to_string())
    log(flags.groupby(["check", "pattern", "class"]).size().to_string())
    log(bl.to_string())
    write_examples(flags, summ, rl, systematic, mu, gho, common, bl, inv)


def _enc(u):
    return u.replace(" ", "%20")


def write_examples(flags, summ, rl, systematic, mu, gho, common, bl, inv):
    W = []
    a = W.append
    a("# Section D: republished copies vs GHO — clearest examples\n")
    a("Snapshot 2026-12-07 (GHO, WB WDI/HNP, UN SDG 2026.Q3, OWID). Generated by `checks/d_republished.py`; detectors "
      "in `checks/d_lib.py`, unit tests in `checks/tests/d_test_signatures.py`. Not yet re-checked against the live "
      "APIs (CHECKS.md guard, to be run at report time).\n")
    a("**Scope.** High-confidence rows of `data/series_map.csv` whose republisher attribution names WHO, UNICEF, "
      "UN IGME or UNAIDS (183 of 190; excluded: UNSD census, UN Pop Division/UNFPA, Tracking SDG7/IEA). No "
      "high-confidence row is flagged PRODUCER DIFFERS. Documented unit differences were normalised before any "
      "comparison (WB health workforce per 1,000 -> x10; OWID U5MR/IMR per 100 -> x10). GHO: COUNTRY rows only "
      "(aggregates dropped), headline cell = totals of every non-sex/non-residence dimension; WB aggregates "
      "(`is_aggregate`, non-ISO codes) and SDG regional M49 codes dropped; SDG `NaN` strings are null and skipped.\n")
    a("**Matching rule.** Equal = |republished − GHO| <= half a unit in the last compared decimal, where compared "
      "decimals = min(republisher's displayed decimals, GHO's), with a 1e-6 relative floor for float-storage noise.\n")
    a("**Classes.** LIKELY ERROR needs the signature *and* a second independent signal: for D3 a reciprocal exchange "
      "(A<->B or male<->female, pre-registered) or a run covering >= 80% of that country's compared years "
      "(post-hoc tightening, see confounders); for D2 an exact rescaled match plus out-of-range value or a >= 2-year "
      "run. Single-signal hits are ANOMALY and never counted as errors. Non-trivial (operationalisation): value not "
      "0/100, >= 3 significant digits (trailing zeros stripped), correct and alternative GHO cells >= 1.5 display "
      "units apart, unique matched alternative.\n")
    a("## D1 / D4 overview\n")
    a("| republisher | series×variants | compared cells | exact match | drift (mismatch, no signature) |\n|---|---|---|---|---|")
    for rp, r in rl.iterrows():
        a(f"| {rp} | {int(r.n_series)} | {int(r.n_common):,} | {r.match_rate:.1%} | {r.drift_share:.1%} |")
    a("")
    a("D4 statement (aggregate only, never an error): " + "; ".join(
        f"{rp} differs from the GHO snapshot in {r.drift_share:.1%} of shared cells" for rp, r in rl.iterrows()) + ".\n")
    nod = summ[(summ.n_common == 0)]
    if len(nod):
        a("Series with no comparable GHO cells (no GHO data for the mapped code, or no year/sex overlap): " + ", ".join(
            f"{r.republisher} `{r.series_code}` ({r.series_variant}, GHO `{r.gho_code}`)" for r in nod.itertuples()) + ".\n")

    le = flags[flags["class"] == "LIKELY ERROR"]
    a(f"## LIKELY ERROR flags: {len(le)}\n")
    for r in le.sort_values(["pattern", "series_code", "iso3", "year"]).itertuples():
        a(f"- **{r.check} {r.pattern}** — {r.republisher} [{r.series_code}]({r.url_republisher}) {r.iso3} {r.year} "
          f"({r.series_variant}): republished **{r.republished_value:.6g}**, GHO [{r.gho_code}]({_enc(r.url_gho)}) "
          f"correct cell **{r.gho_value:.6g}**, equals [{r.alt_desc}]({_enc(r.url_gho_alt)}) = {r.alt_value:.6g}. "
          f"{r.evidence}.")
    if len(le):
        a("\nContext (same country, both sexes, neighbouring years; republished vs GHO):\n")
        le2 = le.assign(base=le.series_code.str.replace(r"\.(FE|MA)(?=\.|$)", "", regex=True))
        for (base, iso, src), g in le2.groupby(["base", "iso3", "source"]):
            y = int(g.year.iloc[0])
            c = common[(common.iso3 == iso) & common.year.between(y - 3, y + 3) & (common.source == src)
                       & common.series_code.str.replace(r"\.(FE|MA)(?=\.|$)", "", regex=True).eq(base)
                       & common.sex.isin(["male", "female"])]
            if c.empty:
                continue
            p = c.pivot_table(index="year", columns="sex", values=["rep", "gho"], aggfunc="first").dropna()
            a(f"`{base}` {iso}:\n")
            a("| year | republished F | republished M | GHO F | GHO M |\n|---|---|---|---|---|")
            for yy, rr in p.iterrows():
                a(f"| {yy} | {rr[('rep', 'female')]:.6g} | {rr[('rep', 'male')]:.6g} | "
                  f"{rr[('gho', 'female')]:.6g} | {rr[('gho', 'male')]:.6g} |")
            flip = int(((p[("rep", "male")] - p[("rep", "female")]) * (p[("gho", "male")] - p[("gho", "female")]) < 0).sum())
            gd = gho[gho.gho_code == g.gho_code.iloc[0]].gho_date.max()
            a(f"\nIn {flip} of these {len(p)} years the republished male-female ordering is the opposite of GHO's. "
              f"GHO records for `{g.gho_code.iloc[0]}` are timestamped {str(gd)[:10]}"
              + ("; WB HNP database updated 2026-07-01" if src == "WB_HNP" else "") +
              ". So the exact exchange can be a sex-label swap *or* a vintage revision that reordered the sexes; "
              "it needs the live-API re-check and a look at the producer's current release.\n")

    a("## D2 scaling signature\n")
    d2 = flags[flags.check == "D2"]
    a(f"{len(d2)} cells show a 10^k ratio (k != 0, within 1%) after documented-unit normalisation and exclusion "
      "of censored GHO cells." +
      (" Series-wide 10^k conventions not in the documented list: " + "; ".join(
          f"{r.republisher} `{r.series_code}` 10^{int(r.k)} in {r.share:.0%} of cells" for r in systematic.itertuples())
       if len(systematic) else " No undocumented series-wide unit convention found.") + "\n")

    a("## Single-signal hits vs chance (post-hoc baseline)\n")
    a("Rates are hits per eligible mismatching cell. `null_*` rows apply the identical detector to alternatives that "
      "are *not* plausible swap targets (year ± 2, ISO-list offset ± 7). Real patterns at the null rate carry no "
      "evidence of error.\n")
    a("| pattern | republisher | cells with hit | hit rate | confirmed |\n|---|---|---|---|---|")
    for r in bl.sort_values(["republisher", "pattern"]).itertuples():
        a(f"| {r.pattern} | {r.republisher} | {r.cells_with_hit} | {r.hit_rate:.2%} | {r.confirmed_cells} |")
    a("")
    if len(inv):
        a("## Sex-ordering inversions (post-hoc, ANOMALY)\n")
        a("Blocks (>= 5 years, >= 80% of them) where the republisher's male−female gap has the opposite sign to "
          "GHO's and the sex-swapped pairing is closer:\n")
        for r in inv.itertuples():
            a(f"- {r.republisher} `{r.series.split('|')[1]}` {r.iso3} {r.y0}–{r.y1}: {r.n_inverted}/{r.n_years} years; "
              f"median M−F republisher {r.rep_m_minus_f_median:+.2f} vs GHO {r.gho_m_minus_f_median:+.2f}")
        a("")
    a("## Lowest exact-match series (D1; mostly vintage)\n")
    low = summ[summ.n_common >= 50].sort_values("match_rate").head(20)
    a("| republisher | series | variant | GHO (latest record) | compared | match | median rel. diff of mismatches |\n"
      "|---|---|---|---|---|---|---|")
    for r in low.itertuples():
        a(f"| {r.republisher} | `{r.series_code[:45]}` | {r.series_variant} | {r.gho_code} ({r.gho_latest_record_date}) | "
          f"{r.n_common} | {r.match_rate:.1%} | {r.median_abs_rel_diff_mismatch:.1%} |")
    cen = summ[summ.n_gho_censored > 0]
    a("\n## Confounders controlled\n")
    a("1. **Documented unit differences** normalised first (x10 health workforce, x10 OWID child mortality); no "
      "residual series-wide 10^k remained.")
    a("2. **Censored GHO cells** ('<0.01', '<100', '>99'): NumericValue is a bound placeholder, so these cells are "
      f"not compared ({int(summ.n_gho_censored.sum()):,} cells in "
      + ", ".join(f"`{r.series_code}`" for r in cen.drop_duplicates('series_code').itertuples()) + "). Before this "
      "exclusion they produced 15 spurious D2 'x10' LIKELY ERRORs (WB HIV incidence 0.1 vs GHO '<0.01').")
    a("3. **Float-storage noise**: OWID/WB floats differ from GHO at ~2e-8 relative; a 1e-6 relative floor stops "
      "these counting as mismatches (OWID U5MR/IMR went from 8-11% to 100% exact).")
    a("4. **Coarse rounding** (UNAIDS counts to 2 significant figures, integer coverage %): exact equality with a "
      "neighbour is cheap, so D3 requires >= 3 significant digits.")
    a("5. **Smooth modelled series + vintage revision** (IGME 10-19 mortality, GHE NCD/suicide/poisoning, OWID HALE): "
      "a revision of about one year's change makes the old value equal GHO's year±1 value, often for 3-8 consecutive "
      "years. The year±2 null shows the same hit and run rates, so partial runs are not evidence; only a run "
      "spanning >= 80% of the country's compared years confirms (post-hoc).")
    a("6. **Vintage direction**: GHO is not always the newer copy — GHO records for anaemia (2022-04-01) and "
      "IGME 10-14 deaths (2023-02-16) are timestamped well before the WB (2026-07/2026-11) and SDG (2026.Q3) "
      "database releases; which copy is current cannot be decided from the snapshots, so D4 drift carries no blame.")
    a("7. **Display-only GHO values**: `WSH_SANITATION_OD` has NumericValue null in 14,023 rows; the integer "
      "display string was used instead (compared at 0 dp).")
    a("8. **Survey vs modelled, sex/residence variants, single-sex indicators, WB .FE/.MA without a GHO sex "
      "split, aggregates**: handled by the mapping and GHO dimension filters; see `out/d_match_rates.csv`.")
    (OUT / "d_top_examples.md").write_text("\n".join(W) + "\n")


if __name__ == "__main__":
    main()
