import gzip, json, pandas as pd, numpy as np
snap = pd.read_parquet('verify/snap_records.parquet').set_index('Id')
live = {}
for line in gzip.open('verify/live_records.jsonl.gz', 'rt'):
    v = json.loads(line); live[v['Id']] = v
F = ['Value', 'NumericValue', 'Low', 'High', 'SpatialDim', 'TimeDim', 'Dim1', 'Dim2', 'Dim3']
def same(a, b):
    if (a is None or (isinstance(a, float) and np.isnan(a))) and (b is None or (isinstance(b, float) and np.isnan(b))): return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)): return abs(float(a) - float(b)) < 1e-9
    return str(a) == str(b)
rec_status = {}
for i, r in snap.iterrows():
    if i not in live: rec_status[i] = 'GONE'; continue
    L = live[i]
    diff = [f for f in F if not same(r[f], L.get(f))]
    rec_status[i] = 'SAME' if not diff else 'CHANGED:' + '|'.join(diff)
t = pd.read_parquet('verify/targets.parquet')
out = []
for r in t.itertuples():
    ids = [int(x) for x in str(r.Ids).split(',') if x.strip()]
    st = [rec_status.get(i, 'NOSNAP') for i in ids]
    if all(s == 'SAME' for s in st): ls = 'STILL PRESENT'
    elif any(s == 'GONE' for s in st): ls = 'RECORD GONE'
    else: ls = 'CHANGED (re-evaluate): ' + ';'.join(st)
    out.append((r.flag_key, ls))
o = pd.DataFrame(out, columns=['flag_key', 'live_status'])
o.to_csv('verify/live_status.csv', index=False)
m = t.merge(o, on='flag_key')
print(m.groupby(['check', 'cls', 'recheck', 'live_status']).size().to_string())
print(pd.Series(rec_status).value_counts())
