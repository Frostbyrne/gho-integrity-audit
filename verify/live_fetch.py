"""Re-fetch flagged records from the live GHO API. Keeps only needed records (small output)."""
import gzip, json, sys, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, requests
BASE = 'https://ghoapi.azureedge.net/api/'
UA = 'Mozilla/5.0 (compatible; data-audit-verifier/1.0)'
snap = pd.read_parquet('verify/snap_records.parquet', columns=['Id', 'IndicatorCode'])
need = snap.groupby('IndicatorCode').Id.apply(lambda s: sorted(set(int(x) for x in s))).to_dict()

def get(url, params=None):
    d = 2
    for a in range(6):
        try:
            r = requests.get(url, params=params, headers={'User-Agent': UA, 'Accept-Encoding': 'gzip'}, timeout=600)
            if r.status_code == 429 or r.status_code >= 500:
                raise requests.HTTPError(str(r.status_code))
            return r
        except Exception as e:
            print('retry', url, e, file=sys.stderr); time.sleep(d); d *= 2
    raise RuntimeError(url)

def work(code):
    ids = need[code]; t0 = dt.datetime.utcnow().isoformat() + 'Z'
    found = []
    if len(ids) <= 25:
        method = 'filter'
        for i in range(0, len(ids), 12):
            chunk = ids[i:i + 12]
            flt = ' or '.join(f'Id eq {x}' for x in chunk)
            r = get(BASE + code, {'$filter': flt})
            if r.status_code != 200:
                return code, method, len(ids), 0, r.status_code, t0, []
            found += r.json().get('value', [])
    else:
        method = 'full'
        r = get(BASE + code)
        if r.status_code != 200:
            return code, method, len(ids), 0, r.status_code, t0, []
        s = set(ids)
        vals = r.json().get('value', [])
        found = [v for v in vals if v.get('Id') in s]
        del vals
    for v in found:
        v['_ind'] = code
    print(code, method, len(ids), len(found), flush=True)
    return code, method, len(ids), len(found), 200, t0, found

codes = sorted(need, key=lambda c: -len(need[c]))
log = []
with gzip.open('verify/live_records.jsonl.gz', 'wt') as out, ThreadPoolExecutor(3) as ex:
    for code, method, n, nf, st, t0, recs in ex.map(work, codes):
        log.append(dict(indicator=code, method=method, n_needed=n, n_found=nf, http=st, fetched_at=t0))
        for v in recs:
            out.write(json.dumps(v) + '\n')
pd.DataFrame(log).to_csv('verify/live_fetch_log.csv', index=False)
