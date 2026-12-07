"""Run pre-registered checks A, B, C (CHECKS.md) on data/gho_all.parquet.

Processes one indicator (= one parquet row group) at a time to keep RAM low.
Run as:  nice -n 19 taskset -c 0 fetch/.venv/bin/python checks/run_checks.py
Outputs (out/): flags.parquet, flags_summary.csv, flags_by_indicator.csv, top_examples.md,
run_stats.json
"""
import gzip
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import lib  # noqa: E402
import units  # noqa: E402

OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)
COLS = ["Id", "IndicatorCode", "SpatialDimType", "SpatialDim", "TimeDimType", "Dim1Type", "Dim1", "Dim2Type",
        "Dim2", "Dim3Type", "Dim3", "DataSourceDimType", "DataSourceDim", "Value", "Comments",
        "TimeDimensionBegin", "TimeDimensionEnd", "TimeDim", "TimeDimInt", "NumericValue", "Low", "High"]
WHO_REGIONS = ["AFR", "AMR", "EMR", "EUR", "SEAR", "WPR"]
DOMAIN_RANGE = {"pct": (0, 100), "nonneg": (0, np.inf), "prob": (0, 1)}


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def load_meta():
    u = units.build()
    u = u.set_index("code")
    rc = json.load(gzip.open(ROOT / "data/raw/meta/RegionCountry.json.gz"))
    members = defaultdict(set)
    for r in rc:
        if r["RegionCode"] in WHO_REGIONS:
            members[r["RegionCode"]].add(r["CountryCode"])
            members["GLOBAL"].add(r["CountryCode"])
    pf = pq.ParquetFile(ROOT / "data/gho_all.parquet")
    md = pf.metadata
    ci = [i for i in range(md.num_columns) if md.schema.column(i).name == "IndicatorCode"][0]
    rg = {}
    for i in range(md.num_row_groups):
        st = md.row_group(i).column(ci).statistics
        assert st.min == st.max, "row group spans several indicators"
        rg[st.min] = i
    return u, members, pf, rg


def read_ind(pf, rg, code):
    t = pf.read_row_group(rg[code], columns=COLS).to_pandas()
    return lib.prep(t)


def with_dims_other(df, dim_type):
    """dims string without the given dim type (for within-indicator dim nesting)."""
    df = df.copy()
    df["_dims_other"] = ["; ".join(p for p in s.split("; ") if not p.startswith(dim_type + "=")) for s in df.dims]
    df["_dimval"] = [next((p.split("=", 1)[1] for p in s.split("; ") if p.startswith(dim_type + "=")), None) for s in df.dims]
    return df


def main(only=None):
    t0 = time.time()
    u, members, pf, rg = load_meta()
    pairs = pd.read_csv(HERE / "nesting_pairs.csv", dtype=str).fillna("")
    dim_pairs = pairs[pairs.kind == "dim"]
    ind_pairs = pairs[pairs.kind == "indicator"]
    flags, stats = [], {}
    pair_stats = {}
    codes = list(rg.keys()) if not only else only
    for n, code in enumerate(codes):
        df = read_ind(pf, rg, code)
        info = u.loc[code]
        dom, bg = info.a3_domain, info.b_group
        st = dict(n=len(df), n_numeric=int(df.nv.notna().sum()), unit_class=info.unit_class)
        fl = [lib.check_A1(df), lib.check_A2(df), lib.check_A4(df), lib.check_B1(df)]
        if dom in DOMAIN_RANGE:
            fl.append(lib.check_A3(df, dom))
        if bg == "ratemean":
            fl.append(lib.check_B2(df))
            mem = {k: v & set(df.loc[df.SpatialDimType == "COUNTRY", "SpatialDim"]) for k, v in members.items()}
            mem = {k: v for k, v in mem.items() if v}
            fl.append(lib.check_B6(df, mem))
        if bg == "count":
            fl.append(lib.check_B3(df))
        nvv = df.nv.dropna()
        typical = (nvv.quantile(0.005), nvv.quantile(0.995)) if len(nvv) >= 20 else None
        fl.append(lib.check_C1(df, typical=typical, domain=DOMAIN_RANGE.get(dom)))
        fl.append(lib.check_C2(df))
        for _, p in dim_pairs[dim_pairs.sub_indicator == code].iterrows():
            d2 = with_dims_other(df, p.dim_type)
            sup = d2[d2._dimval == p.sup_dim_value]
            sub = d2[d2._dimval.notna() & (d2._dimval != p.sup_dim_value)]
            f, nj = lib.check_pair(sub, sup, dict(p))
            pair_stats[p.pair_id] = dict(n_compared=nj, n_flags=len(f))
            fl.append(f)
        fl = [f for f in fl if len(f)]
        if fl:
            flags.append(pd.concat(fl, ignore_index=True))
        st["n_flags"] = sum(len(f) for f in fl)
        stats[code] = st
        if n % 100 == 0 or len(df) > 100000:
            log(f"{n}/{len(codes)} {code} n={len(df)} flags={st['n_flags']} elapsed={time.time()-t0:.0f}s")
    # cross-indicator pairs
    cache = {}
    for _, p in ind_pairs.iterrows():
        if only and not (p.sub_indicator in only or p.sup_indicator in only):
            continue
        miss = [c for c in (p.sub_indicator, p.sup_indicator) if c not in rg]
        if miss:
            pair_stats[p.pair_id] = dict(n_compared=0, n_flags=0, missing=miss)
            continue
        for c in (p.sub_indicator, p.sup_indicator):
            if c not in cache:
                if len(cache) > 6:
                    cache.pop(next(iter(cache)))
                cache[c] = read_ind(pf, rg, c)
        f, nj = lib.check_pair(cache[p.sub_indicator], cache[p.sup_indicator], dict(p))
        pair_stats[p.pair_id] = dict(n_compared=nj, n_flags=len(f))
        if len(f):
            flags.append(f)
    log("pairs done", json.dumps(pair_stats)[:2000])
    F = pd.concat(flags, ignore_index=True) if flags else pd.DataFrame(columns=lib.FLAG_COLS)
    F["IndicatorName"] = F.IndicatorCode.map(u["name"])
    F["archived"] = F.IndicatorCode.map(u["archived"]).astype(bool)
    F["unit_class"] = F.IndicatorCode.map(u["unit_class"])
    F["TimeDim"] = pd.to_numeric(F["TimeDim"], errors="coerce").astype("Int64")
    for c in ["SpatialDimType", "SpatialDim", "dims", "values", "evidence", "Ids", "subtype"]:
        F[c] = F[c].astype(str)
    F["score"] = pd.to_numeric(F["score"], errors="coerce")
    F["first_id"] = F.Ids.str.split(",").str[0]
    F["api_url"] = [f"https://ghoapi.azureedge.net/api/{c}?$filter=" + quote(f"Id eq {i}")
                    for c, i in zip(F.IndicatorCode, F.first_id)]
    F = annotate(F)
    F = F.sort_values(["check", "cls", "IndicatorCode"]).reset_index(drop=True)
    F.to_parquet(OUT / "flags.parquet", compression="zstd", index=False)
    write_reports(F, u, stats, pair_stats, members)
    log("done", len(F), "flags", f"{time.time()-t0:.0f}s")


RATIO_DENOM = {"TB_1", "MDG_0000000030", "HEPATITIS_HBV_DIAGNOSIS_PERINFECTED_PER100",
               "HEPATITIS_HCV_DIAGNOSIS_PERINFECTED_CRD_PER100", "HEPATITIS_HCV_TREATMENT_CUM_PERINFECTED_CRD_PER100",
               "HEPATITIS_HCV_TREATMENT_PERDIAGNOSED_PER100"}
_PAIRVAL = re.compile(r"subset \S+=([-\d.e+]+) .*superset \S+=([-\d.e+]+)")


def annotate(F):
    """POST-HOC annotations (added after inspecting results). They never change check or
    class; they mark flag families we believe are false positives or immaterial."""
    notes = []
    for r in F.itertuples():
        n = ""
        name = str(r.IndicatorName).lower()
        if r.check == "B2" and re.search(r"age[- ]standardi[sz]ed", name):
            n = ("age-standardised: the both-sexes ASR can legitimately fall outside the two sex-specific ASRs "
                 "when the sex ratio of the population varies by age")
        elif r.check == "A3" and r.IndicatorCode in RATIO_DENOM:
            n = "percentage of an independently estimated denominator (notified/estimated); values >100% are possible"
        elif r.check == "A3" and (r.subtype.startswith("Low_") or r.subtype.startswith("High_")):
            n = "only an uncertainty bound is outside the domain; the point estimate is inside (interval-method artefact)"
        elif r.check in ("B4", "B5"):
            m = _PAIRVAL.search(r.values)
            if m:
                a, b = float(m.group(1)), float(m.group(2))
                if b != 0 and (a - b) / abs(b) < 1e-5:
                    n = f"immaterial: subset exceeds superset by {100 * (a - b) / abs(b):.2g}% of the superset"
        elif r.check == "B6" and r.IndicatorCode == "HEPB_HBSAG_CARRIER":
            n = "aggregate values look like counts while the name says 'per 100 000' (unit mislabel), so the bounds test is not meaningful"
        notes.append(n)
    F["posthoc_note"] = notes
    return F


def n_countries(s):
    c = set()
    for t, d in zip(s.SpatialDimType, s.SpatialDim):
        if t == "COUNTRY":
            c.update(d.split(","))
    return len(c)


def write_reports(F, u, stats, pair_stats, members):
    rows = []
    for (ck, cl), s in F.groupby(["check", "cls"]):
        na = s[~s.archived]
        rows.append(dict(check=ck, cls=cl, n_flags=len(s), n_indicators=s.IndicatorCode.nunique(),
                         n_countries=n_countries(s), n_flags_nonarchived=len(na),
                         n_indicators_nonarchived=na.IndicatorCode.nunique(),
                         n_records_flagged=len(set(",".join(s.Ids).split(","))),
                         n_flags_without_posthoc_note=int((s.posthoc_note == "").sum()),
                         n_indicators_without_posthoc_note=s[s.posthoc_note == ""].IndicatorCode.nunique()))
    S = pd.DataFrame(rows)
    S.to_csv(OUT / "flags_summary.csv", index=False)
    # per indicator
    st = pd.DataFrame.from_dict(stats, orient="index")
    st.index.name = "IndicatorCode"
    pv = F.assign(k=F.check + "_" + F.cls.str.replace(" ", "_")).pivot_table(
        index="IndicatorCode", columns="k", values="Ids", aggfunc="count", fill_value=0)
    bi = st.join(pv, how="left").fillna(0)
    bi.insert(0, "IndicatorName", u.loc[bi.index, "name"])
    bi.insert(1, "archived", u.loc[bi.index, "archived"].astype(bool))
    flagcols = [c for c in pv.columns]
    bi["total_flags"] = bi[flagcols].sum(axis=1) if flagcols else 0
    bi["total_error_flags"] = bi[[c for c in flagcols if c.endswith("_ERROR") and "LIKELY" not in c]].sum(axis=1) if flagcols else 0
    for c in flagcols + ["n", "n_numeric", "n_flags", "total_flags", "total_error_flags"]:
        bi[c] = bi[c].astype(int)
    bi = bi.drop(columns=["n_flags"]).sort_values("total_flags", ascending=False)
    bi.to_csv(OUT / "flags_by_indicator.csv")
    # exclusion stats
    allu = u[u.index.isin(stats.keys())]
    numeric = {c for c, s in stats.items() if s["n_numeric"] > 0}
    excl = dict(
        indicators_with_records=len(stats),
        indicators_with_numeric_values=len(numeric),
        unit_class_counts_with_records=allu.unit_class.value_counts().to_dict(),
        unclassified_with_records=int((allu.unit_class == "unclassified").sum()),
        unclassified_with_numeric=int(sum(1 for c in numeric if u.loc[c, "unit_class"] == "unclassified")),
        no_A3_domain_with_numeric=int(sum(1 for c in numeric if u.loc[c, "a3_domain"] not in DOMAIN_RANGE)),
        not_in_B2_B6_with_numeric=int(sum(1 for c in numeric if u.loc[c, "b_group"] != "ratemean")),
        not_in_B3_with_numeric=int(sum(1 for c in numeric if u.loc[c, "b_group"] != "count")),
        A3_indicators_checked=int(sum(1 for c in numeric if u.loc[c, "a3_domain"] in DOMAIN_RANGE)),
        B2_B6_indicators_checked=int(sum(1 for c in numeric if u.loc[c, "b_group"] == "ratemean")),
        B3_indicators_checked=int(sum(1 for c in numeric if u.loc[c, "b_group"] == "count")),
        archived_with_records=int(allu.archived.sum()),
        pair_stats=pair_stats,
        n_records=int(sum(s["n"] for s in stats.values())),
    )
    (OUT / "run_stats.json").write_text(json.dumps(excl, indent=1, default=int))
    # top examples
    order = {"ERROR": 0, "LIKELY ERROR": 1, "ANOMALY": 2}
    lines = ["# Top examples per check\n",
             "Five clearest flags per check (most severe class first, then largest violation relative to "
             "display precision; at most one example per indicator where possible). Non-archived indicators "
             "preferred. Snapshot: data/gho_all.parquet (2026-12-07).\n"]
    for ck in ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4", "B5", "B6", "C1", "C2"]:
        s = F[F.check == ck].copy()
        lines.append(f"\n## {ck}\n")
        if s.empty:
            lines.append("No flags.\n")
            continue
        s["o"] = s.cls.map(order)
        s["has_note"] = s.posthoc_note != ""
        s = s.sort_values(["archived", "has_note", "o", "score"], ascending=[True, True, True, False])
        pick = s.drop_duplicates("IndicatorCode").head(5)
        if len(pick) < 5:
            pick = pd.concat([pick, s[~s.index.isin(pick.index)].head(5 - len(pick))])
        for r in pick.itertuples():
            ids_ = r.Ids.split(",")
            urls = " ".join(f"[{i}](https://ghoapi.azureedge.net/api/{r.IndicatorCode}?$filter={quote('Id eq ' + i)})"
                            for i in ids_[:4])
            lines.append(f"- **{r.cls}** `{r.IndicatorCode}` ({r.IndicatorName}){' [ARCHIVED]' if r.archived else ''}  \n"
                         f"  {r.SpatialDimType} {r.SpatialDim[:80]}, {r.TimeDim}, dims: {r.dims or '-'}  \n"
                         f"  values: {r.values[:400]}  \n"
                         f"  evidence: {r.evidence[:500]}  \n"
                         + (f"  post-hoc note: {r.posthoc_note}  \n" if r.posthoc_note else "") +
                         f"  records: {urls}{' (+%d more)' % (len(ids_) - 4) if len(ids_) > 4 else ''}\n")
    (OUT / "top_examples.md").write_text("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1:] or None)
