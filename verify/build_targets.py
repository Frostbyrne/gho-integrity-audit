"""Build verification targets: flag keys, Ids, indicator per Id (from snapshot)."""
import pandas as pd, pyarrow.parquet as pq, pyarrow.compute as pc, numpy as np, json
f = pd.read_parquet('out/flags.parquet')
f['flag_key'] = ['AC%05d' % i for i in range(len(f))]
f['hasnote'] = f.posthoc_note.fillna('') != ''
f['recheck'] = (f.cls != 'ANOMALY') & ~f.hasnote
rng = np.random.default_rng(20261207)
f['sample'] = False
for (chk, cls), g in f.groupby(['check', 'cls']):
    if cls == 'ANOMALY':
        pool = g
        n = 20
    else:
        pool = g[~g.hasnote]
        n = 50
    take = pool.index if len(pool) <= n else rng.choice(pool.index, n, replace=False)
    f.loc[take, 'sample'] = True
tgt = f[f.recheck | f['sample']].copy()
ids = set()
for s in tgt.Ids:
    ids.update(int(x) for x in str(s).split(',') if x.strip())
print('flags to check', len(tgt), 'recheck', tgt.recheck.sum(), 'sample', tgt['sample'].sum(), 'ids', len(ids))
t = pq.read_table('data/gho_all.parquet', filters=[('Id', 'in', list(ids))])
snap = t.to_pandas()
print('snapshot rows', len(snap))
snap.to_parquet('verify/snap_records.parquet', index=False)
tgt.drop(columns=[]).to_parquet('verify/targets.parquet', index=False)
print(snap.groupby('IndicatorCode').size().sort_values().to_string())
