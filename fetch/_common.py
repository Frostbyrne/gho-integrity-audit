"""Shared helpers for the republisher fetchers.

- polite HTTP session (generic UA, retries with exponential backoff)
- bounded concurrency (MAX_WORKERS <= 4)
- gzip-on-disk raw cache; a file that exists is never refetched unless --refresh
- free-disk guard (abort if < MIN_FREE_GB)
- tidy-table schema + parquet writer
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
UA = "Mozilla/5.0 (compatible; health-data-audit/1.0; research snapshot)"
MAX_WORKERS = 4
MIN_FREE_GB = 3.0

TIDY_SCHEMA = pa.schema([
    ("source", pa.string()),
    ("series_code", pa.string()),
    ("series_name", pa.string()),
    ("country_iso3", pa.string()),
    ("year", pa.int32()),
    ("sex", pa.string()),
    ("age", pa.string()),
    ("other_dims", pa.string()),   # JSON object
    ("value", pa.float64()),
    ("lower", pa.float64()),
    ("upper", pa.float64()),
    ("source_attribution", pa.string()),
    ("last_updated", pa.string()),
])


def check_disk():
    free = shutil.disk_usage(ROOT).free / 1e9
    if free < MIN_FREE_GB:
        sys.exit(f"ABORT: only {free:.2f} GB free (< {MIN_FREE_GB} GB)")
    return free


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Encoding": "gzip, deflate"})
    return s


def get(sess, url, *, params=None, method="GET", tries=6, timeout=180, **kw):
    """HTTP with exponential backoff on network errors / 429 / 5xx."""
    delay = 2.0
    for attempt in range(tries):
        try:
            r = sess.request(method, url, params=params, timeout=timeout, **kw)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            return r
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
            if attempt == tries - 1:
                raise
            ra = None
            if isinstance(e, requests.HTTPError) and e.response is not None:
                ra = e.response.headers.get("Retry-After")
            wait = float(ra) if ra and ra.isdigit() else delay
            print(f"  retry {attempt+1}/{tries} in {wait:.0f}s: {url} ({e})", file=sys.stderr)
            time.sleep(wait)
            delay = min(delay * 2, 120)


def write_gz(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wb", compresslevel=9) as f:
        f.write(data)
    os.replace(tmp, path)


def read_gz(path: Path) -> bytes:
    with gzip.open(path, "rb") as f:
        return f.read()


def read_gz_json(path: Path):
    return json.loads(read_gz(path))


def cached(path: Path, refresh: bool) -> bool:
    return path.exists() and not refresh


def write_parquet(rows_or_table, path: Path):
    if isinstance(rows_or_table, pa.Table):
        t = rows_or_table
    else:
        cols = {f.name: [r.get(f.name) for r in rows_or_table] for f in TIDY_SCHEMA}
        t = pa.table(cols, schema=TIDY_SCHEMA)
    tmp = path.with_suffix(".parquet.tmp")
    pq.write_table(t, tmp, compression="zstd", compression_level=9)
    os.replace(tmp, path)
    return t.num_rows


def dumps(d) -> str | None:
    d = {k: v for k, v in d.items() if v not in (None, "", [], [""])}
    return json.dumps(d, ensure_ascii=False, sort_keys=True) if d else None
