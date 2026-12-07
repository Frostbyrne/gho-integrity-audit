#!/usr/bin/env python3
"""Build analysis-ready outputs from the raw GHO snapshot.

Inputs : data/raw/gho/*.jsonl.gz, data/raw/gho/_state/*.json, data/raw/meta/*
Outputs: data/gho_indicators.csv, data/gho_all.parquet, data/quirks.json,
         data/SNAPSHOT.md

Streams one indicator at a time into a single parquet file (zstd), so memory
stays bounded.  Records quirks noticed in passing (no analysis).
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw" / "gho"
STATE = RAW / "_state"
META = DATA / "raw" / "meta"

FLOAT_COLS = ["NumericValue", "Low", "High"]
INT_COLS = ["Id"]
STR_COLS = ["IndicatorCode", "SpatialDimType", "SpatialDim", "ParentLocationCode", "ParentLocation",
            "TimeDimType", "TimeDim", "Dim1Type", "Dim1", "Dim2Type", "Dim2", "Dim3Type", "Dim3",
            "DataSourceDimType", "DataSourceDim", "Value", "Comments", "Date",
            "TimeDimensionValue", "TimeDimensionBegin", "TimeDimensionEnd"]
KNOWN = set(FLOAT_COLS) | set(INT_COLS) | set(STR_COLS)

SCHEMA = pa.schema(
    [("Id", pa.int64())]
    + [(c, pa.string()) for c in STR_COLS if c not in ("TimeDim",)]
    + [("TimeDim", pa.string()), ("TimeDimInt", pa.int64())]
    + [(c, pa.float64()) for c in FLOAT_COLS]
    + [("Archived", pa.bool_()), ("ExtraFields", pa.string())]
)

NUM_RE = re.compile(r"^\s*[<>≤≥~]?\s*(-?[\d\s   ,]*\.?\d+(?:[eE][-+]?\d+)?)")
QUIRK_EXAMPLES = 8


def to_float(v, bad: Counter, col: str):
    if v is None:
        return None
    if isinstance(v, bool):
        bad[col] += 1
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        bad[col] += 1
        return None


def parse_value_string(s):
    """Leading number of the display string (thousands separators removed) and
    the rounding half-width implied by its displayed precision."""
    if not isinstance(s, str):
        return None, None
    m = NUM_RE.match(s)
    if not m:
        return None, None
    t = re.sub(r"[\s\u00a0\u202f\u2009,]", "", m.group(1))
    try:
        x = float(t)
    except ValueError:
        return None, None
    if "e" in t.lower():
        return x, abs(x) * 0.005
    if "." in t:
        half = 0.5 * 10 ** -len(t.split(".")[1])
    else:
        digits = t.lstrip("-")
        k = len(digits) - len(digits.rstrip("0")) if digits.strip("0") else 0
        half = 0.5 * 10 ** k  # allow significant-figure rounding (e.g. "1 230 000")
    return x, half


def main() -> int:
    indicators = json.loads(gzip.decompress((META / "Indicator.json.gz").read_bytes()))
    names = {i["IndicatorCode"]: i.get("IndicatorName") or "" for i in indicators}
    codes = [i["IndicatorCode"] for i in indicators]

    out_pq = DATA / "gho_all.parquet"
    tmp_pq = out_pq.with_suffix(".parquet.tmp")
    writer = pq.ParquetWriter(tmp_pq, SCHEMA, compression="zstd", compression_level=9)

    rows_csv = []
    failures = []
    total = 0
    q = {  # quirk counters + examples
        "value_numeric_disagree": Counter(), "value_numeric_examples": [],
        "numeric_precision_loss": Counter(), "precision_loss_examples": [],
        "low_gt_high": Counter(), "low_gt_high_examples": [],
        "numeric_outside_low_high": Counter(), "numeric_outside_examples": [],
        "numeric_null_value_numberlike": Counter(),
        "value_null_numeric_present": Counter(),
        "non_numeric_typed": Counter(), "timedim_non_int": Counter(),
        "extra_fields": Counter(), "dup_ids_within_indicator": {},
        "indicatorcode_field_mismatch": Counter(), "empty_indicators": [],
        "nan_or_inf": Counter(),
    }

    for code in codes:
        sp = STATE / f"{code}.json"
        st = json.loads(sp.read_text()) if sp.exists() else {"status": "missing", "error": "never fetched"}
        archived = names.get(code, "").startswith("Archived")
        row = {"code": code, "name": names.get(code, ""), "n_records": "", "archived": archived,
               "fetched_at": st.get("fetched_at", ""), "sha256": st.get("sha256", ""),
               "status": st.get("status"), "expected_count": st.get("expected_count", ""),
               "method": st.get("method", ""), "bytes": st.get("bytes", "")}
        path = RAW / f"{code}.jsonl.gz"
        if st.get("status") != "ok" or not path.exists():
            failures.append({"code": code, "error": st.get("error", "file missing")})
            rows_csv.append(row)
            continue
        if st.get("warning_count_mismatch") or st.get("warning_duplicate_ids"):
            failures.append({"code": code, "error": "WARNING (data kept): " +
                             "; ".join(str(st[k]) for k in ("warning_count_mismatch", "warning_duplicate_ids") if k in st)})
        cols = {f.name: [] for f in SCHEMA}
        bad = Counter()
        n = 0
        seen = set()
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                n += 1
                rid = r.get("Id")
                if rid in seen:
                    q["dup_ids_within_indicator"][code] = q["dup_ids_within_indicator"].get(code, 0) + 1
                seen.add(rid)
                if r.get("IndicatorCode") != code:
                    q["indicatorcode_field_mismatch"][code] += 1
                cols["Id"].append(int(rid) if rid is not None else None)
                for c in STR_COLS:
                    v = r.get(c)
                    cols[c].append(None if v is None else (v if isinstance(v, str) else json.dumps(v)))
                td = r.get("TimeDim")
                if isinstance(td, int) and not isinstance(td, bool):
                    cols["TimeDimInt"].append(td)
                else:
                    cols["TimeDimInt"].append(None)
                    if td is not None:
                        q["timedim_non_int"][code] += 1
                nv, lo, hi = (to_float(r.get(c), bad, c) for c in FLOAT_COLS)
                for c, x in zip(FLOAT_COLS, (nv, lo, hi)):
                    if x is not None and (math.isnan(x) or math.isinf(x)):
                        q["nan_or_inf"][code] += 1
                    cols[c].append(x)
                cols["Archived"].append(archived)
                extra = {k: v for k, v in r.items() if k not in KNOWN}
                if extra:
                    q["extra_fields"].update(extra.keys())
                cols["ExtraFields"].append(json.dumps(extra, ensure_ascii=False) if extra else None)

                # --- quirks noticed in passing
                val = r.get("Value")
                pv, half = parse_value_string(val)
                if nv is not None and pv is not None:
                    # flag only if Value is NOT NumericValue rounded to the displayed precision
                    if abs(pv - nv) <= half * 1.0001 + 1e-9 * max(1.0, abs(nv)):
                        pass
                    elif abs(pv - nv) <= 1e-4 * max(1.0, abs(nv)):
                        # Value string carries more digits than NumericValue (precision loss)
                        q["numeric_precision_loss"][code] += 1
                        if len(q["precision_loss_examples"]) < QUIRK_EXAMPLES:
                            q["precision_loss_examples"].append({"code": code, "Id": rid, "Value": val, "NumericValue": r.get("NumericValue")})
                    else:
                        q["value_numeric_disagree"][code] += 1
                        if len(q["value_numeric_examples"]) < QUIRK_EXAMPLES * 3:
                            q["value_numeric_examples"].append({"code": code, "Id": rid, "Value": val, "NumericValue": r.get("NumericValue")})
                if nv is None and pv is not None:
                    q["numeric_null_value_numberlike"][code] += 1
                if (val is None or val == "") and nv is not None:
                    q["value_null_numeric_present"][code] += 1
                if lo is not None and hi is not None and lo > hi:
                    q["low_gt_high"][code] += 1
                    if len(q["low_gt_high_examples"]) < QUIRK_EXAMPLES * 3:
                        q["low_gt_high_examples"].append({"code": code, "Id": rid, "Value": val, "NumericValue": r.get("NumericValue"), "Low": r.get("Low"), "High": r.get("High")})
                elif nv is not None and lo is not None and hi is not None and not (lo <= nv <= hi):
                    q["numeric_outside_low_high"][code] += 1
                    if len(q["numeric_outside_examples"]) < QUIRK_EXAMPLES * 3:
                        q["numeric_outside_examples"].append({"code": code, "Id": rid, "Value": val, "NumericValue": r.get("NumericValue"), "Low": r.get("Low"), "High": r.get("High")})
        for k, v in bad.items():
            q["non_numeric_typed"][f"{code}:{k}"] += v
        if n:
            writer.write_table(pa.table(cols, schema=SCHEMA))
        else:
            q["empty_indicators"].append(code)
        total += n
        row["n_records"] = n
        rows_csv.append(row)
    writer.close()
    tmp_pq.replace(out_pq)
    # Ids shared across indicators (Id is the OData key; check global uniqueness)
    import pyarrow.compute as pc
    idt = pq.read_table(out_pq, columns=["Id", "IndicatorCode"])
    vc = pc.value_counts(idt["Id"])
    dup_mask = pc.greater(vc.field("counts"), 1)
    dup_vals = pc.filter(vc.field("values"), dup_mask)
    dup_ids_across = {"n_ids_repeated": len(dup_vals),
                      "examples": dup_vals.to_pylist()[:10]}
    del idt, vc

    with open(DATA / "gho_indicators.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_csv[0].keys()))
        w.writeheader()
        w.writerows(rows_csv)

    def summarize(counter):
        return {"records": sum(counter.values()), "indicators": len(counter),
                "top": counter.most_common(15)}

    quirks = {
        "value_string_vs_NumericValue_disagree": summarize(q["value_numeric_disagree"]),
        "value_string_vs_NumericValue_examples": q["value_numeric_examples"],
        "NumericValue_less_precise_than_Value": summarize(q["numeric_precision_loss"]),
        "NumericValue_less_precise_examples": q["precision_loss_examples"],
        "low_greater_than_high": summarize(q["low_gt_high"]),
        "low_greater_than_high_examples": q["low_gt_high_examples"],
        "numeric_outside_low_high": summarize(q["numeric_outside_low_high"]),
        "numeric_outside_low_high_examples": q["numeric_outside_examples"],
        "NumericValue_null_but_Value_numberlike": summarize(q["numeric_null_value_numberlike"]),
        "Value_empty_but_NumericValue_present": summarize(q["value_null_numeric_present"]),
        "non_numeric_in_float_fields": dict(q["non_numeric_typed"]),
        "TimeDim_non_integer": summarize(q["timedim_non_int"]),
        "nan_or_inf": dict(q["nan_or_inf"]),
        "extra_fields_seen": dict(q["extra_fields"]),
        "duplicate_ids_within_indicator": q["dup_ids_within_indicator"],
        "ids_shared_across_indicators": dup_ids_across,
        "IndicatorCode_field_mismatch": dict(q["indicatorcode_field_mismatch"]),
        "empty_indicators": q["empty_indicators"],
    }
    (DATA / "quirks.json").write_text(json.dumps(quirks, indent=1, ensure_ascii=False))

    # ---- SNAPSHOT.md
    states = [json.loads(p.read_text()) for p in sorted(STATE.glob("*.json"))]
    fetched = sorted(s["fetched_at"] for s in states if s.get("fetched_at"))
    def du(p: Path) -> int:
        return sum(x.stat().st_size for x in p.rglob("*") if x.is_file()) if p.is_dir() else p.stat().st_size
    raw_b, meta_b = du(RAW), du(META)
    pq_b = out_pq.stat().st_size
    tot_b = du(DATA)
    dims = json.loads((DATA / "gho_dimensions.json").read_text())
    n_dimvals = sum(len(d.get("values", [])) for d in dims["dimensions"])
    mf = json.loads((META / "meta_fetch.json").read_text())
    ok = [r for r in rows_csv if r["status"] == "ok"]
    n_arch = sum(1 for r in rows_csv if r["archived"])
    methods = Counter(s.get("method") for s in states if s.get("status") == "ok")
    real_fail = [x for x in failures if not x["error"].startswith("WARNING")]
    warns = [x for x in failures if x["error"].startswith("WARNING")]
    pf = pq.ParquetFile(out_pq)
    md = []
    md.append("# WHO GHO snapshot\n")
    md.append(f"- Built: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
    md.append(f"- Source: https://ghoapi.azureedge.net/api/ (OData v4)")
    md.append(f"- Metadata fetched: {mf['fetched_at']}; indicator data fetched {fetched[0] if fetched else '?'} .. {fetched[-1] if fetched else '?'} (UTC; per-indicator time in gho_indicators.csv)")
    md.append(f"- Fetcher: `fetch/fetch_gho.py` (resumable; state in `data/raw/gho/_state/`); tables: `fetch/build_tables.py`\n")
    md.append("## Counts\n")
    md.append(f"| item | value |\n|---|---|")
    md.append(f"| indicators listed by `/api/Indicator` | {len(codes)} |")
    md.append(f"| indicators fetched OK | {len(ok)} |")
    md.append(f"| indicators failed | {len(real_fail)} |")
    md.append(f"| indicators with 0 records | {len(q['empty_indicators'])} |")
    md.append(f"| archived indicators (name starts 'Archived') | {n_arch} |")
    md.append(f"| total records | {total:,} |")
    md.append(f"| parquet rows / row groups | {pf.metadata.num_rows:,} / {pf.metadata.num_row_groups} |")
    md.append(f"| dimensions / dimension values | {len(dims['dimensions'])} / {n_dimvals:,} |")
    md.append(f"| fetch methods | {dict(methods)} |\n")
    md.append("## Size\n")
    md.append(f"| path | bytes | MB |\n|---|---|---|")
    for lbl, b in [("data/raw/gho (jsonl.gz + state)", raw_b), ("data/raw/meta", meta_b),
                   ("data/gho_all.parquet", pq_b), ("data/ total", tot_b)]:
        md.append(f"| {lbl} | {b:,} | {b/1e6:.1f} |")
    md.append("")
    md.append("## Failures\n")
    if real_fail:
        for x in real_fail:
            md.append(f"- `{x['code']}`: {x['error']}")
    else:
        md.append("None.")
    if warns:
        md.append("\nWarnings (data kept):")
        for x in warns:
            md.append(f"- `{x['code']}`: {x['error']}")
    md.append("\n## Files\n")
    md.append("- `data/raw/gho/<IndicatorCode>.jsonl.gz` — one JSON record per line, exactly the fields the API returned (deterministic gzip, mtime=0, so sha256 is content-reproducible).")
    md.append("- `data/raw/meta/` — `Indicator`, `IndicatorDimension`, `RegionCountry`, OData `$metadata` (EDMX), gzip.")
    md.append("- `data/gho_dimensions.json` — every `/api/DIMENSION` entry with its `DimensionValues` (decode SpatialDim, Dim1..3, e.g. SEX_BTSX).")
    md.append("- `data/gho_indicators.csv` — code, name, n_records, archived, fetched_at, sha256 (of the .jsonl.gz), status, expected_count ($count), method, bytes.")
    md.append("- `data/gho_all.parquet` — all records; NumericValue/Low/High float64; raw `Value` display string kept; `TimeDim` kept as string plus `TimeDimInt`; unknown fields in `ExtraFields` (JSON).")
    md.append("- `data/quirks.json` — counters/examples of oddities noticed in passing (not analysed).")
    (DATA / "SNAPSHOT.md").write_text("\n".join(md) + "\n")
    print(f"indicators={len(codes)} ok={len(ok)} failed={len(real_fail)} records={total} parquet={pq_b/1e6:.1f}MB data={tot_b/1e6:.1f}MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
