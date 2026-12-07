#!/usr/bin/env python3
"""Our World in Data grapher snapshots for a small set of key WHO/UN-sourced charts.

For each slug: <slug>.csv (csvType=full, column short names) + <slug>.metadata.json.
`life-expectancy` is included because it was requested, but OWID builds it from
Riley/Zijdeman/HMD/UN WPP -- NOT WHO; treat it as a non-WHO control series.
`incidence-of-malaria` is a second-hand republish (WHO GHO -> World Bank WDI -> OWID).

Raw:  data/raw/owid/<slug>.csv.gz, data/raw/owid/<slug>.metadata.json.gz
Tidy: data/owid.parquet  (one row per entity x year x numeric indicator column)

Idempotent: cached raw files are reused; --refresh refetches.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor

from _common import (DATA, RAW, cached, check_disk, dumps, get, read_gz,
                     read_gz_json, session, write_gz, write_parquet)

BASE = "https://ourworldindata.org/grapher"
OUT = RAW / "owid"
PARAMS = {"v": "1", "csvType": "full", "useColumnShortNames": "true"}
SLUGS = [
    "share-of-children-immunized-dtp3",            # WUENIC DTP3
    "share-of-children-vaccinated-against-measles",  # WUENIC MCV1
    "child-mortality-igme",                        # UN IGME U5MR (per 100 live births!)
    "infant-mortality",                            # UN IGME IMR
    "incidence-of-tuberculosis-sdgs",              # WHO GTB
    "tuberculosis-case-detection-rate",            # WHO GTB
    "incidence-of-malaria",                        # WHO GHO via World Bank
    "universal-health-coverage-index",             # WHO GHO UHC SCI
    "healthy-life-expectancy-at-birth",            # WHO GHO HALE
    "share-of-the-population-infected-with-hiv",   # UNAIDS
    "share-of-children-younger-than-5-who-suffer-from-stunting",  # WHO GHO (JME)
    "maternal-mortality",                          # UN MMEIG + historical sources
    "life-expectancy",                             # control: non-WHO composite
]
SKIP_COLS = {"owid_region", "population", "ny_gdp_pcap_pp_kd"}  # scatter/colour auxiliaries, not WHO data


def fetch_slug(sess, slug, refresh):
    for ext in ("csv", "metadata.json"):
        path = OUT / f"{slug}.{ext}.gz"
        if cached(path, refresh):
            continue
        check_disk()
        r = get(sess, f"{BASE}/{slug}.{ext}", params=PARAMS)
        r.raise_for_status()
        write_gz(path, r.content)
        if r.history:  # record redirects (slug renamed)
            write_gz(OUT / f"{slug}.redirect.txt.gz", r.url.encode())
    return slug


def fnum(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def tidy():
    rows = []
    for slug in SLUGS:
        meta = read_gz_json(OUT / f"{slug}.metadata.json.gz")
        cols = meta["columns"]
        short = {c.get("shortName"): (title, c) for title, c in cols.items()}
        text = read_gz(OUT / f"{slug}.csv.gz").decode("utf-8-sig")
        rd = csv.DictReader(io.StringIO(text))
        timecol = "year" if "year" in rd.fieldnames else ("day" if "day" in rd.fieldnames else rd.fieldnames[2])
        vcols = [c for c in rd.fieldnames if c not in ("entity", "code", timecol) and c not in SKIP_COLS]
        for rec in rd:
            code = rec.get("code") or None
            iso = code if code and len(code) == 3 and not code.startswith("OWID") else None
            for vc in vcols:
                v = fnum(rec[vc])
                if v is None:
                    continue
                title, c = short.get(vc, (vc, {}))
                yr = rec[timecol]
                rows.append(dict(
                    source="OWID", series_code=f"{slug}::{vc}", series_name=c.get("titleShort") or title,
                    country_iso3=iso, year=int(yr) if yr.lstrip("-").isdigit() else None,
                    sex=None, age=None,
                    other_dims=dumps({"entity": rec["entity"], "owid_code": code, "slug": slug,
                                      "unit": c.get("unit"), "owid_variable_id": c.get("owidVariableId"), "time_raw": None if yr.lstrip("-").isdigit() else yr}),
                    value=v, lower=None, upper=None,
                    source_attribution=c.get("citationShort"), last_updated=c.get("lastUpdated")))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--tidy-only", action="store_true")
    a = ap.parse_args()
    check_disk()
    if not a.tidy_only:
        sess = session()
        with ThreadPoolExecutor(2) as ex:
            list(ex.map(lambda s: fetch_slug(sess, s, a.refresh), SLUGS))
    rows = tidy()
    n = write_parquet(rows, DATA / "owid.parquet")
    print(f"wrote data/owid.parquet: {n} rows from {len(SLUGS)} charts")


if __name__ == "__main__":
    sys.exit(main())
