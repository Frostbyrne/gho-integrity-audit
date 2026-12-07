#!/usr/bin/env python3
"""Snapshot the entire WHO Global Health Observatory (GHO) OData API.

Idempotent and resumable: each indicator is written atomically to
data/raw/gho/<IndicatorCode>.jsonl.gz with a sidecar state file in
data/raw/gho/_state/<IndicatorCode>.json (fetch timestamp, counts, sha256,
method, error).  Indicators whose state says "ok" and whose file still matches
the recorded sha256 are skipped on re-run.  Use --refetch to force.

Politeness: <= 4 concurrent requests, retries with exponential backoff,
generic User-Agent.  Safety: aborts if free disk space drops below 3 GB.

Usage:
  python fetch/fetch_gho.py [--workers 4] [--only CODE ...] [--refetch] [--meta-only]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import random
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

BASE = "https://ghoapi.azureedge.net/api"
UA = "gho-snapshot/1.0 (data-integrity audit; python-requests)"
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw" / "gho"
STATE = RAW / "_state"
META = DATA / "raw" / "meta"
MIN_FREE_BYTES = 3 * 1024**3
PAGE_SIZE = 1000           # server max for $top (larger -> HTTP 400)
PAGE_THRESHOLD = 1_500_000 # above this, page with $orderby=Id ($top<=1000) instead of one full GET
MAX_RETRIES = 8
TIMEOUT = (30, 600)

_stop = threading.Event()
_local = threading.local()


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def free_bytes() -> int:
    return shutil.disk_usage(DATA).free


def check_disk() -> None:
    if free_bytes() < MIN_FREE_BYTES:
        _stop.set()
        raise RuntimeError(f"free disk space below 3 GB ({free_bytes()/1e9:.2f} GB) - stopping")


def session() -> requests.Session:
    s = getattr(_local, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "Accept": "application/json",
                          "Accept-Encoding": "gzip, deflate"})
        _local.s = s
    return s


def get_json(url: str):
    """GET with retries + exponential backoff (honours Retry-After)."""
    last = None
    bad_json = 0
    for attempt in range(MAX_RETRIES):
        if _stop.is_set():
            raise RuntimeError("stopped")
        try:
            r = session().get(url, timeout=TIMEOUT)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                raise FileNotFoundError(f"HTTP 404 for {url}")
            last = f"HTTP {r.status_code}: {r.text[:200]!r}"
            wait = None
            if r.status_code in (429, 503) and r.headers.get("Retry-After", "").isdigit():
                wait = int(r.headers["Retry-After"])
            if 400 <= r.status_code < 500 and r.status_code not in (408, 429):
                raise RuntimeError(last)
        except ValueError as e:  # truncated / invalid JSON body (server-side quirk)
            last = f"{type(e).__name__}: {e}"
            wait = None
            bad_json += 1
            if bad_json >= 3:
                raise RuntimeError(f"invalid JSON body x3: {last}")
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
            wait = None
        delay = wait if wait is not None else min(300, 2 ** attempt + random.random() * 2)
        time.sleep(delay)
    raise RuntimeError(f"giving up after {MAX_RETRIES} attempts: {last}")


def iter_pages(url: str):
    """Yield (page_json) following @odata.nextLink."""
    pages = 0
    while url:
        d = get_json(url)
        pages += 1
        yield d
        url = d.get("@odata.nextLink")


def gz_write_atomic(path: Path, data: bytes) -> str:
    """Deterministic gzip (mtime=0, no filename) written atomically; returns sha256."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0, compresslevel=9) as g:
            g.write(data)
    os.replace(tmp, path)
    return sha256_file(path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False, sort_keys=False))
    os.replace(tmp, path)


# --------------------------------------------------------------------------- indicators

def fetch_indicator(code: str) -> dict:
    check_disk()
    q = quote(code, safe="")
    st = {"IndicatorCode": code, "status": "error", "fetch_started": now_utc()}
    expected = None
    try:
        d = get_json(f"{BASE}/{q}?$count=true&$top=0")
        expected = d.get("@odata.count")
    except Exception as e:
        st["count_error"] = str(e)
    st["expected_count"] = expected

    records: list = []
    pages = 0
    method = "full"
    if expected is not None and expected > PAGE_THRESHOLD:
        method = "paged_orderby_id"
    else:
        try:
            for d in iter_pages(f"{BASE}/{q}"):
                pages += 1
                records.extend(d.get("value", []))
        except RuntimeError as e:
            if _stop.is_set():
                raise
            st["full_fetch_error"] = str(e)
            method = "paged_orderby_id"
        if method == "paged_orderby_id":
            pass
        elif pages > 1:
            method = "full+nextLink"
        if expected is not None and len(records) != expected:
            st["full_fetch_count_mismatch"] = len(records)
            method = "paged_orderby_id"
            records = []
    if method == "paged_orderby_id":
        records, pages = [], 0
        skip = 0
        while True:
            check_disk()
            url = f"{BASE}/{q}?$orderby=Id&$top={PAGE_SIZE}&$skip={skip}"
            got = 0
            for d in iter_pages(url):  # nextLink would also be followed if server emits it
                pages += 1
                v = d.get("value", [])
                records.extend(v)
                got += len(v)
            if got < PAGE_SIZE:
                break
            skip += PAGE_SIZE

    ids = [r.get("Id") for r in records]
    n_unique = len(set(ids))
    st.update(n_records=len(records), n_unique_ids=n_unique, pages=pages, method=method)
    if n_unique != len(records):
        st["warning_duplicate_ids"] = len(records) - n_unique
    if expected is not None and len(records) != expected:
        st["warning_count_mismatch"] = f"got {len(records)} expected {expected}"

    buf = io.StringIO()
    for r in records:
        buf.write(json.dumps(r, ensure_ascii=False, separators=(",", ":")))
        buf.write("\n")
    del records
    check_disk()
    path = RAW / f"{code}.jsonl.gz"
    st["sha256"] = gz_write_atomic(path, buf.getvalue().encode("utf-8"))
    st["bytes"] = path.stat().st_size
    st["fetched_at"] = now_utc()
    st["status"] = "ok"
    return st


def worker(code: str, refetch: bool) -> dict:
    sp = STATE / f"{code}.json"
    path = RAW / f"{code}.jsonl.gz"
    if not refetch and sp.exists() and path.exists():
        try:
            old = json.loads(sp.read_text())
            if old.get("status") == "ok" and old.get("sha256") == sha256_file(path):
                old["_skipped"] = True
                return old
        except Exception:
            pass
    try:
        st = fetch_indicator(code)
    except Exception as e:
        st = {"IndicatorCode": code, "status": "error", "error": f"{type(e).__name__}: {e}",
              "fetched_at": now_utc()}
    write_json(sp, st)
    return st


# --------------------------------------------------------------------------- metadata

def fetch_all_values(url: str) -> list:
    out = []
    for d in iter_pages(url):
        out.extend(d.get("value", []))
    return out


def fetch_meta(workers: int) -> list[dict]:
    META.mkdir(parents=True, exist_ok=True)
    fetched_at = now_utc()
    indicators = fetch_all_values(f"{BASE}/Indicator")
    gz_write_atomic(META / "Indicator.json.gz", json.dumps(indicators, ensure_ascii=False).encode())
    for name in ("IndicatorDimension", "Region", "RegionCountry"):
        try:
            v = fetch_all_values(f"{BASE}/{name}")
            gz_write_atomic(META / f"{name}.json.gz", json.dumps(v, ensure_ascii=False).encode())
        except Exception as e:
            print(f"meta {name} failed: {e}; saving raw body", file=sys.stderr)
            try:
                r = session().get(f"{BASE}/{name}", timeout=TIMEOUT)
                gz_write_atomic(META / f"{name}.RAW_INVALID_JSON.txt.gz", r.content)
            except Exception:
                pass
    # OData $metadata (EDMX schema for every entity set)
    for attempt in range(MAX_RETRIES):
        try:
            r = session().get(f"{BASE}/$metadata", timeout=TIMEOUT)
            r.raise_for_status()
            gz_write_atomic(META / "odata_metadata.xml.gz", r.content)
            break
        except Exception as e:
            time.sleep(2 ** attempt)
    # Dimensions + values
    dims = fetch_all_values(f"{BASE}/DIMENSION")
    out = {"fetched_at": fetched_at, "source": f"{BASE}/DIMENSION", "dimensions": []}

    def dv(dim):
        code = dim["Code"]
        try:
            vals = fetch_all_values(f"{BASE}/DIMENSION/{quote(code, safe='')}/DimensionValues")
            return {**dim, "n_values": len(vals), "values": vals}
        except Exception as e:
            return {**dim, "error": str(e), "values": []}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        res = list(ex.map(dv, dims))
    out["dimensions"] = res
    write_json(DATA / "gho_dimensions.json", out)
    write_json(META / "meta_fetch.json", {"fetched_at": fetched_at, "n_indicators": len(indicators),
                                          "n_dimensions": len(dims),
                                          "dimension_errors": [d["Code"] for d in res if "error" in d]})
    return indicators


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--meta-only", action="store_true")
    ap.add_argument("--skip-meta", action="store_true")
    a = ap.parse_args()
    a.workers = max(1, min(4, a.workers))  # hard cap: be polite
    RAW.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    check_disk()

    if a.skip_meta and (META / "Indicator.json.gz").exists():
        indicators = json.loads(gzip.decompress((META / "Indicator.json.gz").read_bytes()))
    else:
        indicators = fetch_meta(a.workers)
        print(f"[{now_utc()}] metadata: {len(indicators)} indicators", flush=True)
    if a.meta_only:
        return 0
    codes = [i["IndicatorCode"] for i in indicators]
    if a.only:
        codes = [c for c in codes if c in set(a.only)] or a.only
    done = ok = err = skipped = 0
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(worker, c, a.refetch): c for c in codes}
        for f in as_completed(futs):
            st = f.result()
            done += 1
            if st.get("status") == "ok":
                ok += 1
                skipped += bool(st.get("_skipped"))
            else:
                err += 1
                print(f"  FAIL {st['IndicatorCode']}: {st.get('error')}", flush=True)
            if done % 50 == 0 or done == len(codes):
                print(f"[{now_utc()}] {done}/{len(codes)} ok={ok} (skipped={skipped}) err={err} "
                      f"free={free_bytes()/1e9:.2f}GB elapsed={time.time()-t0:.0f}s", flush=True)
            if _stop.is_set():
                print("STOP: disk space guard tripped", flush=True)
                ex.shutdown(cancel_futures=True)
                return 2
    return 0 if err == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
