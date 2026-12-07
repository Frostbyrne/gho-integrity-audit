#!/usr/bin/env python3
"""UN SDG Global Database (UNSDGAPIV5): Goal 3 + health-related series from other goals.

Selection: every series of the current release whose goal list contains 3, plus
series under the health-related indicators in HEALTH_INDICATORS (nutrition, WASH,
clean fuels, PM2.5, violence/FGM/child marriage, birth registration, health spending).

Raw:  data/raw/sdg/meta/{goal3_targets,series_list,indicator_list,geoarea_tree}.json.gz
      data/raw/sdg/meta/sdmx/<series>.json.gz   (SDMX metadata: custodian, last update)
      data/raw/sdg/data/<series>_p<n>.json.gz  (Series/Data pages; full dims/attrs)
Tidy: data/sdg.parquet

Idempotent: cached raw files are reused; --refresh refetches.
Usage: nice -n 19 fetch/.venv/bin/python fetch/fetch_sdg.py [--refresh] [--tidy-only]
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import pycountry

from _common import (DATA, MAX_WORKERS, RAW, cached, check_disk, dumps, get,
                     read_gz_json, session, write_gz, write_parquet)

API = "https://unstats.un.org/sdgs/UNSDGAPIV5/v1/sdg"
OUT = RAW / "sdg"
PAGE = 10000

HEALTH_INDICATORS = {
    "1.a.2",            # gov spending on essential services incl. health (UNESCO/WHO)
    "2.2.1", "2.2.2",   # stunting; wasting/overweight (UNICEF/WHO/WB JME)
    "2.2.3",            # anaemia in women 15-49 (WHO)
    "5.2.1", "5.2.2",   # intimate-partner / non-partner violence (WHO-led VAW IAWG)
    "5.3.1", "5.3.2",   # child marriage, FGM (UNICEF)
    "5.6.1", "5.6.2",   # SRH decisions / laws (UNFPA)
    "6.1.1", "6.2.1",   # safely managed water / sanitation+hygiene (WHO/UNICEF JMP)
    "6.3.1",            # wastewater safely treated (WHO/UN-Habitat)
    "6.a.1", "6.b.1",   # WASH ODA / participation (WHO GLAAS)
    "7.1.2",            # clean cooking fuels (WHO)
    "11.6.2",           # PM2.5 (WHO)
    "16.1.1",           # homicide (UNODC, WHO mortality DB input)
    "16.2.1",           # violent discipline of children (UNICEF)
    "16.9.1",           # birth registration (UNICEF/UNSD)
    "17.19.2",          # birth/death registration completeness (UNSD/UNFPA/WHO)
}

SEX = {"BOTHSEX": "both", "FEMALE": "female", "MALE": "male"}


def fetch_json(sess, path, url, refresh, **kw):
    if not cached(path, refresh):
        r = get(sess, url, **kw)
        r.raise_for_status()
        write_gz(path, r.content)
    return read_gz_json(path)


def fetch_meta(sess, refresh):
    m = OUT / "meta"
    fetch_json(sess, m / "goal3_targets.json.gz", f"{API}/Goal/3/Target/List", refresh,
               params={"includechildren": "true"})
    fetch_json(sess, m / "series_list.json.gz", f"{API}/Series/List", refresh,
               params={"allreleases": "false"})
    fetch_json(sess, m / "indicator_list.json.gz", f"{API}/Indicator/List", refresh)
    fetch_json(sess, m / "geoarea_list.json.gz", f"{API}/GeoArea/List", refresh)
    fetch_json(sess, m / "geoarea_tree.json.gz", f"{API}/GeoArea/Tree", refresh)


def select():
    series = read_gz_json(OUT / "meta" / "series_list.json.gz")
    sel = []
    for s in series:
        if "3" in s["goal"] or HEALTH_INDICATORS & set(s["indicator"]):
            sel.append(dict(code=s["code"], description=s["description"], goal=s["goal"],
                            target=s["target"], indicator=s["indicator"], release=s["release"]))
    return sorted(sel, key=lambda s: s["code"])


def strip_html(s):
    if not s:
        return None
    s = re.sub(r"<[^>]+>", " ", html.unescape(s))
    return re.sub(r"\s+", " ", s).strip() or None


def fetch_series(sess, s, refresh):
    code = s["code"]
    # SDMX metadata (POST with empty body; server needs Content-Length)
    mpath = OUT / "meta" / "sdmx" / f"{code}.json.gz"
    if not cached(mpath, refresh):
        r = get(sess, f"{API}/SDMXMetadata/GetSDMXMetaData", method="POST",
                params={"serieses": code}, headers={"Content-Length": "0"}, data=b"")
        if r.ok:
            write_gz(mpath, r.content)
    page, pages, n = 1, 1, 0
    while page <= pages:
        path = OUT / "data" / f"{code}_p{page}.json.gz"
        if not cached(path, refresh):
            check_disk()
            r = get(sess, f"{API}/Series/Data",
                    params={"seriesCode": code, "page": page, "pageSize": PAGE}, timeout=600)
            r.raise_for_status()
            write_gz(path, r.content)
        js = read_gz_json(path)
        pages = int(js.get("totalPages") or 1)
        n += len(js.get("data") or [])
        total = js.get("totalElements")
        page += 1
    return code, n, total


def series_meta(code):
    p = OUT / "meta" / "sdmx" / f"{code}.json.gz"
    out = {}
    if p.exists():
        for c in read_gz_json(p):
            if c["conceptId"] in ("SDG_CUSTODIAN_AGENCIES", "META_LAST_UPDATE",
                                  "CONTACT_ORGANISATION", "SOURCE_TYPE", "DATA_SOURCE"):
                v = strip_html(c.get("conceptHTML") or c.get("conceptDesc"))
                if v:
                    out[c["conceptId"]] = v[:2000]
    return out


def m49_to_iso3(code):
    try:
        c = pycountry.countries.get(numeric=f"{int(code):03d}")
    except (ValueError, KeyError, LookupError):
        return None
    return c.alpha_3 if c else None


def fnum(x):
    if x is None or x == "":
        return None
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def tidy(selection):
    rows = []
    for s in selection:
        code = s["code"]
        meta = series_meta(code)
        custodian = meta.get("SDG_CUSTODIAN_AGENCIES")
        for path in sorted(OUT.glob(f"data/{code}_p*.json.gz"),
                           key=lambda p: int(p.stem.split("_p")[-1].split(".")[0])):
            js = read_gz_json(path)
            for o in js.get("data") or []:
                dims = dict(o.get("dimensions") or {})
                sex = dims.pop("Sex", None)
                age = dims.pop("Age", None)
                v = fnum(o.get("value"))
                other = {"geoAreaCode": o.get("geoAreaCode"), "geoAreaName": o.get("geoAreaName"),
                         **{f"dim:{k}": val for k, val in dims.items()},
                         **{f"attr:{k}": val for k, val in (o.get("attributes") or {}).items()},
                         "obs_source": o.get("source"),
                         "footnotes": [f for f in (o.get("footnotes") or []) if f] or None,
                         "time_detail": o.get("time_detail"), "timeCoverage": o.get("timeCoverage"),
                         "basePeriod": o.get("basePeriod"),
                         "value_raw": o.get("value") if v is None else None,
                         "indicator": o.get("indicator")}
                tp = o.get("timePeriodStart")
                rows.append(dict(
                    source="UN_SDG", series_code=code, series_name=o.get("seriesDescription"),
                    country_iso3=m49_to_iso3(o.get("geoAreaCode")),
                    year=int(tp) if tp is not None else None,
                    sex=SEX.get(sex, sex), age=age, other_dims=dumps(other),
                    value=v, lower=fnum(o.get("lowerBound")), upper=fnum(o.get("upperBound")),
                    source_attribution=custodian, last_updated=s["release"]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--tidy-only", action="store_true")
    a = ap.parse_args()
    check_disk()
    sess = session()
    if not a.tidy_only:
        fetch_meta(sess, a.refresh)
    selection = select()
    print(f"selected {len(selection)} series")
    if not a.tidy_only:
        status = []
        with ThreadPoolExecutor(MAX_WORKERS) as ex:
            futs = {ex.submit(fetch_series, sess, s, a.refresh): s["code"] for s in selection}
            for k, f in enumerate(as_completed(futs), 1):
                try:
                    code, n, total = f.result()
                    err = None if total is None or n == total else f"got {n} of {total}"
                except Exception as e:  # keep going; record failure
                    code, n, total, err = futs[f], 0, None, repr(e)[:300]
                status.append(dict(code=code, n=n, total=total, error=err))
                if err or k % 25 == 0:
                    print(f"  [{k}/{len(futs)}] {code} n={n} {err or ''}", flush=True)
        write_gz(OUT / "meta" / "fetch_status.json.gz", json.dumps(status, indent=1).encode())
    for s in selection:
        s.update(series_meta(s["code"]))
    write_gz(OUT / "meta" / "selection.json.gz", json.dumps(selection, indent=1).encode())
    rows = tidy(selection)
    n = write_parquet(rows, DATA / "sdg.parquet")
    print(f"wrote data/sdg.parquet: {n} rows")


if __name__ == "__main__":
    sys.exit(main())
