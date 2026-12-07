#!/usr/bin/env python3
"""Apply corrections/corrections.csv.gz to a GHO-format table.

A GHO-format table has (at least) the OData fields Id, IndicatorCode, Value, NumericValue, Low, High,
as returned by https://ghoapi.azureedge.net/api/<IndicatorCode> or stored in data/gho_all.parquet.

Actions in corrections.csv:
  replace  - set `field` to corrected_value
  withdraw - set each field in `field` ('|'-separated) to null
  flag     - change nothing; annotate the record
  relabel  - indicator metadata (IndicatorName); applied only if the table has an IndicatorName column
Every touched record gets a note in the `gho_correction` column, e.g. 'RC03:replace:NumericValue'.

Safety: a correction is applied only if the record's current value equals published_value
(numbers within 1e-9 relative, strings exactly). Otherwise it is skipped as 'stale', e.g. because WHO
fixed the record or it was already corrected, so applying twice is a no-op.

CLI:
  python apply_corrections.py IN.(parquet|csv) OUT.(parquet|csv) [--actions replace,withdraw,flag]
                              [--corrections corrections.csv.gz] [--only-affected]
--only-affected reads only the indicators named in corrections.csv (parquet input), so a 9.5M-row snapshot
is never fully loaded.
"""
import argparse
import math
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CORR = os.path.join(HERE, 'corrections.csv.gz')
NUMERIC = {'NumericValue', 'Low', 'High'}
NOTE = 'gho_correction'


def read_corrections(path=DEFAULT_CORR):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _same(cur, pub, field):
    if field in NUMERIC:
        cur_nan = cur is None or (isinstance(cur, float) and math.isnan(cur))
        if pub == '':
            return cur_nan
        if cur_nan:
            return False
        p = float(pub)
        return abs(float(cur) - p) <= 1e-9 * max(1.0, abs(p))
    if pub == '':
        return cur is None or (isinstance(cur, float) and math.isnan(cur)) or cur == ''
    return isinstance(cur, str) and cur == pub


def apply_corrections(df, corr, actions=('replace', 'withdraw', 'flag', 'relabel')):
    """Return (corrected copy of df, report dict). df is not modified."""
    out = df.copy()
    for f in NUMERIC:
        if f in out.columns:
            out[f] = out[f].astype('float64')
    if 'Value' in out.columns:
        out['Value'] = out['Value'].astype(object)
    notes = pd.Series([''] * len(out), index=out.index, dtype=object) if NOTE not in out.columns else out[NOTE].fillna('').astype(object)
    pos = {(c, int(i)): ix for ix, c, i in zip(out.index, out['IndicatorCode'], out['Id'])}
    rep = {'applied': {}, 'stale': 0, 'not_in_table': 0, 'stale_examples': [], 'relabel_pending': []}
    corr = corr[corr['action'].isin(actions)]
    for r in corr.itertuples(index=False):
        if r.action == 'relabel':
            if 'IndicatorName' in out.columns:
                m = (out['IndicatorCode'] == r.IndicatorCode) & (out['IndicatorName'] == r.published_value)
                out.loc[m, 'IndicatorName'] = r.corrected_value
                notes[m] = notes[m] + f'{r.root_cause_id}:relabel;'
                if m.any():
                    rep['applied'][(r.root_cause_id, 'relabel')] = rep['applied'].get((r.root_cause_id, 'relabel'), 0) + 1
            else:
                rep['relabel_pending'].append((r.IndicatorCode, r.corrected_value))
            continue
        ix = pos.get((r.IndicatorCode, int(r.Id)))
        if ix is None:
            rep['not_in_table'] += 1
            continue
        fields = r.field.split('|')
        pubs = r.published_value.split('|') if len(fields) > 1 else [r.published_value]
        if r.action != 'flag' and not all(_same(out.at[ix, f], p, f) for f, p in zip(fields, pubs)):
            rep['stale'] += 1
            if len(rep['stale_examples']) < 5:
                rep['stale_examples'].append((r.root_cause_id, r.IndicatorCode, r.Id, r.field))
            continue
        if r.action == 'replace':
            f = fields[0]
            out.at[ix, f] = float(r.corrected_value) if f in NUMERIC else r.corrected_value
        elif r.action == 'withdraw':
            for f in fields:
                out.at[ix, f] = float('nan') if f in NUMERIC else None
        notes[ix] = notes[ix] + f'{r.root_cause_id}:{r.action}:{r.field};'
        k = (r.root_cause_id, r.action)
        rep['applied'][k] = rep['applied'].get(k, 0) + 1
    out[NOTE] = notes
    return out, rep


def _read(path, codes=None):
    if path.endswith('.parquet'):
        import pyarrow.parquet as pq
        filt = [('IndicatorCode', 'in', sorted(codes))] if codes else None
        return pq.read_table(path, filters=filt).to_pandas()
    df = pd.read_csv(path, dtype={'Value': str}, keep_default_na=False, na_values=[''])
    return df[df['IndicatorCode'].isin(codes)] if codes else df


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('input')
    ap.add_argument('output')
    ap.add_argument('--corrections', default=DEFAULT_CORR)
    ap.add_argument('--actions', default='replace,withdraw,flag,relabel')
    ap.add_argument('--only-affected', action='store_true')
    a = ap.parse_args(argv)
    corr = read_corrections(a.corrections)
    codes = set(corr['IndicatorCode']) if a.only_affected else None
    df = _read(a.input, codes)
    out, rep = apply_corrections(df, corr, tuple(a.actions.split(',')))
    if a.output.endswith('.parquet'):
        out.to_parquet(a.output, index=False)
    else:
        out.to_csv(a.output, index=False)
    for (rc, act), n in sorted(rep['applied'].items()):
        print(f'{rc}\t{act}\t{n}')
    print(f"stale (published_value mismatch, skipped): {rep['stale']}; not in table: {rep['not_in_table']}", file=sys.stderr)
    for code, name in rep['relabel_pending']:
        print(f'relabel (metadata, table has no IndicatorName column): {code} -> {name}', file=sys.stderr)


if __name__ == '__main__':
    main()
