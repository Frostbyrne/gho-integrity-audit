#!/usr/bin/env python3
"""World Bank WDI (and HNP Stats) health indicators republished from WHO & UN agencies.

Selection:
  WDI (source 2): topic 8 (Health)  UNION  any indicator whose sourceNote /
  sourceOrganization cites WHO / UNICEF / UN IGME / UNAIDS / WUENIC / GHO.
  HNP Stats (source 16): same rule, only indicators NOT already in the WDI set
  (HNP carries extra WHO series that WDI dropped).
  Excluded: DT.* (financial flows *to* UN agencies, not data *from* them).

Raw:   data/raw/wdi/meta/*.json.gz, data/raw/wdi/data/<src>/<id>_p<n>.json.gz
Tidy:  data/wdi.parquet (null values dropped; raw keeps them)

Idempotent: cached raw files are reused; pass --refresh to refetch everything.
Usage: nice -n 19 fetch/.venv/bin/python fetch/fetch_wdi.py [--refresh] [--tidy-only]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from _common import (DATA, MAX_WORKERS, RAW, cached, check_disk, dumps, get,
                     read_gz_json, session, write_gz, write_parquet)

API = "https://api.worldbank.org/v2"
OUT = RAW / "wdi"
SRC_NAMES = {"2": "WB_WDI", "16": "WB_HNP"}
CITE_RX = re.compile(
    r"\bWHO\b|(?i:World Health Organi[sz]ation|UNICEF|\bIGME\b|"
    r"Inter-agency Group for Child Mortality|UNAIDS|WUENIC|Global Health Observatory)")


def fetch_meta(sess, refresh):
    meta = OUT / "meta"
    # full indicator catalogue (~29.5k rows, 2 pages)
    p = 1
    while True:
        path = meta / f"indicators_all_p{p}.json.gz"
        if not cached(path, refresh):
            r = get(sess, f"{API}/indicator", params={"format": "json", "per_page": 20000, "page": p})
            r.raise_for_status()
            write_gz(path, r.content)
        hdr = read_gz_json(path)[0]
        if p >= int(hdr["pages"]):
            break
        p += 1
    for name, url, params in [
        ("topic8", f"{API}/topic/8/indicator", {"format": "json", "per_page": 5000}),
        ("countries", f"{API}/country", {"format": "json", "per_page": 1000}),
        ("sources", f"{API}/sources", {"format": "json", "per_page": 1000}),
    ]:
        path = meta / f"{name}.json.gz"
        if not cached(path, refresh):
            r = get(sess, url, params=params)
            r.raise_for_status()
            write_gz(path, r.content)


def load_catalogue():
    meta = OUT / "meta"
    inds = []
    for path in sorted(meta.glob("indicators_all_p*.json.gz")):
        inds += read_gz_json(path)[1]
    t8 = read_gz_json(meta / "topic8.json.gz")[1]
    return inds, t8


def select(inds, t8):
    t8keys = {(i["id"], i["source"]["id"]) for i in t8}
    by_key = {}
    for i in inds + t8:
        by_key.setdefault((i["id"], i["source"]["id"]), i)
    sel = {}
    for (iid, src), i in sorted(by_key.items()):
        if src not in SRC_NAMES or iid.startswith("DT."):
            continue
        text = (i.get("sourceNote") or "") + " " + (i.get("sourceOrganization") or "")
        cites = bool(CITE_RX.search(text))
        in_t8 = (iid, src) in t8keys
        if not (cites or in_t8):
            continue
        if src == "16" and (iid, "2") in sel:
            continue  # prefer WDI copy
        sel[(iid, src)] = dict(id=iid, source_id=src, name=i["name"],
                               sourceOrganization=i.get("sourceOrganization"),
                               sourceNote=i.get("sourceNote"),
                               in_topic8=in_t8, cites_un_health_agency=cites)
    # WDI wins even if HNP was seen first (sorted order puts "16" < "2")
    sel = {k: v for k, v in sel.items() if not (k[1] == "16" and (k[0], "2") in sel)}
    return list(sel.values())


def fetch_indicator(sess, ind, refresh):
    iid, src = ind["id"], ind["source_id"]
    d = OUT / "data" / src
    page, pages, n = 1, 1, 0
    while page <= pages:
        path = d / f"{iid}_p{page}.json.gz"
        if not cached(path, refresh):
            check_disk()
            r = get(sess, f"{API}/country/all/indicator/{iid}",
                    params={"format": "json", "per_page": 20000, "page": page, "source": src})
            if r.status_code == 400:  # seen once, transient; one slow retry then record
                time.sleep(30)
                r = get(sess, r.url)
            if not r.ok:
                return iid, src, n, f"HTTP {r.status_code} page {page}"
            js = r.json()
            if not isinstance(js, list) or len(js) < 2 or "message" in js[0]:
                write_gz(path, r.content)  # keep error body for the record
                return iid, src, 0, f"API message: {json.dumps(js)[:200]}"
            write_gz(path, r.content)
        js = read_gz_json(path)
        if not isinstance(js, list) or len(js) < 2:
            return iid, src, 0, f"bad payload {json.dumps(js)[:200]}"
        pages = int(js[0].get("pages") or 1)
        n += len(js[1] or [])
        page += 1
    return iid, src, n, None


SEX_RX = re.compile(r"\.(FE|MA)(\.|$)")


def tidy(selection):
    countries = read_gz_json(OUT / "meta" / "countries.json.gz")[1]
    # data rows carry the 2-char id (e.g. "ZH"); the country list keys on iso3 with iso2Code
    agg = {c["iso2Code"] for c in countries if c["region"]["value"].strip() == "Aggregates"}
    agg |= {c["id"] for c in countries if c["region"]["value"].strip() == "Aggregates"}
    rows = []
    for ind in selection:
        iid, src = ind["id"], ind["source_id"]
        m = SEX_RX.search(iid)
        sex = {"FE": "female", "MA": "male"}.get(m.group(1)) if m else None
        for path in sorted((OUT / "data" / src).glob(f"{iid}_p*.json.gz")):
            js = read_gz_json(path)
            if not isinstance(js, list) or len(js) < 2 or not js[1]:
                continue
            lu = js[0].get("lastupdated")
            for o in js[1]:
                if o["value"] is None:
                    continue
                cid = o["country"]["id"]
                iso = o.get("countryiso3code") or None
                rows.append(dict(
                    source=SRC_NAMES[src], series_code=iid, series_name=o["indicator"]["value"],
                    country_iso3=iso, year=int(o["date"]) if str(o["date"]).isdigit() else None,
                    sex=sex, age=None,
                    other_dims=dumps({"wb_country_id": cid, "wb_country_name": o["country"]["value"],
                                      "is_aggregate": cid in agg or None,
                                      "obs_status": o.get("obs_status"), "date_raw": None if str(o["date"]).isdigit() else o["date"]}),
                    value=float(o["value"]), lower=None, upper=None,
                    source_attribution=ind.get("sourceOrganization"), last_updated=lu))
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
    inds, t8 = load_catalogue()
    selection = select(inds, t8)
    write_gz(OUT / "meta" / "selection.json.gz", json.dumps(selection, indent=1).encode())
    print(f"selected {len(selection)} indicators "
          f"({sum(s['source_id']=='2' for s in selection)} WDI, {sum(s['source_id']=='16' for s in selection)} HNP)")
    status = []
    if not a.tidy_only:
        with ThreadPoolExecutor(MAX_WORKERS) as ex:
            futs = [ex.submit(fetch_indicator, sess, s, a.refresh) for s in selection]
            for k, f in enumerate(as_completed(futs), 1):
                iid, src, n, err = f.result()
                status.append(dict(id=iid, source_id=src, n_obs_raw=n, error=err))
                if err or k % 50 == 0:
                    print(f"  [{k}/{len(futs)}] {src}/{iid} n={n} {err or ''}", flush=True)
        write_gz(OUT / "meta" / "fetch_status.json.gz", json.dumps(status, indent=1).encode())
    rows = tidy(selection)
    n = write_parquet(rows, DATA / "wdi.parquet")
    print(f"wrote data/wdi.parquet: {n} rows")


if __name__ == "__main__":
    sys.exit(main())
