"""Fetch whole live indicators into a compact parquet (temporary analysis cache; delete after)."""
import sys, requests, pandas as pd, time
UA = 'Mozilla/5.0 (compatible; data-audit-verifier/1.0)'
codes = sys.argv[2:]; out = sys.argv[1]
frames = []
for c in codes:
    for a in range(5):
        try:
            r = requests.get('https://ghoapi.azureedge.net/api/' + c, headers={'User-Agent': UA}, timeout=900); r.raise_for_status(); break
        except Exception as e:
            print('retry', c, e); time.sleep(5 * (a + 1))
    v = r.json()['value']; del r
    df = pd.DataFrame(v, columns=['Id', 'SpatialDimType', 'SpatialDim', 'TimeDim', 'Dim1', 'Dim2', 'Dim3', 'Value', 'NumericValue', 'Low', 'High', 'Date'])
    df['ind'] = c; frames.append(df); print(c, len(df), flush=True); del v
pd.concat(frames).to_parquet(out, index=False)
