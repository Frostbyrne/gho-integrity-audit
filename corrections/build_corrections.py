#!/usr/bin/env python3
"""Build corrections/corrections.csv.gz for the confirmed GHO root causes (verify/CONFIRMED.md).

root_cause_id uses the CONFIRMED.md section numbers (RC01..RC12).
Actions:
  replace  - field gets corrected_value (mechanically derived, no guessing)
  withdraw - published value is demonstrably wrong and the right value is not derivable -> set to null
  flag     - keep, but mark unreliable / suspect (not provably wrong per record, or not attributable)
  relabel  - indicator-level metadata correction (IndicatorName); no record values change
Multi-field rows use '|' between field names and between the matching published values.

Run:  nice -n 19 taskset -c 1 fetch/.venv/bin/python corrections/build_corrections.py
Writes corrections/corrections.csv.gz and corrections/validation.json (SUMMARY.md is written by hand from it).
"""
import json, math, os, sys
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GHO = os.path.join(ROOT, 'data', 'gho_all.parquet')
OUT = os.path.join(ROOT, 'corrections')
K = ['SpatialDim', 'TimeDim', 'Dim1', 'Dim2', 'Dim3']
COLS = ['Id', 'IndicatorCode', 'SpatialDimType', 'SpatialDim', 'ParentLocationCode', 'TimeDim',
        'Dim1Type', 'Dim1', 'Dim2Type', 'Dim2', 'Dim3Type', 'Dim3', 'Value', 'NumericValue', 'Low', 'High']

rows = []
V = {}  # validation results


def load(code, cols=COLS):
    return pq.read_table(GHO, filters=[('IndicatorCode', '=', code)], columns=cols).to_pandas()


def dims_str(r):
    out = []
    for i in (1, 2, 3):
        t, v = r.get(f'Dim{i}Type'), r.get(f'Dim{i}')
        if isinstance(v, str):
            out.append(f'{t}={v}')
    return '; '.join(out)


def num(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ''
    return repr(float(x))


def emit(rc, r, field, pub, corr, action, rule, evidence):
    rows.append(dict(root_cause_id=rc, IndicatorCode=r['IndicatorCode'], Id=int(r['Id']) if r is not None and 'Id' in r else '',
                     location=r['SpatialDim'], year=r['TimeDim'], dims=dims_str(r), field=field,
                     published_value=pub, corrected_value=corr, action=action, rule=rule, evidence=evidence))


def emit_meta(rc, code, pub, corr, rule, evidence):
    rows.append(dict(root_cause_id=rc, IndicatorCode=code, Id='', location='', year='', dims='', field='IndicatorName',
                     published_value=pub, corrected_value=corr, action='relabel', rule=rule, evidence=evidence))


def withdraw(rc, r, fields, rule, evidence, action='withdraw'):
    pub = '|'.join(('' if not isinstance(r[f], str) else r[f]) if f == 'Value' else num(r[f]) for f in fields)
    emit(rc, r, '|'.join(fields), pub, '', action, rule, evidence)


def decimals(x):
    for k in range(0, 7):
        if abs(round(x, k) - x) <= 1e-9 * max(1.0, abs(x)):
            return k
    return 7


ind_names = pd.read_csv(os.path.join(ROOT, 'data', 'gho_indicators.csv')).set_index('code')['name']

# ---------------------------------------------------------------- RC01 GHE_YLDRATE holds DALY rates
def rc01():
    rc = 'RC01'
    cols = COLS
    y = load('GHE_YLDRATE')
    small = ['Id'] + K + ['NumericValue']
    m = y.copy()
    for c, n in [('GHE_DALYRATE', 'D'), ('GHE_YLLRATE', 'L'), ('GHE_YLDNUM', 'YN'), ('GHE_DALYNUM', 'DN'),
                 ('GHE_YLLNUM', 'LN')]:
        t = load(c, small).rename(columns={'NumericValue': n, 'Id': 'Id_' + n})
        m = m.merge(t, on=K, how='left')
    assert len(m) == len(y)
    Y, D, L = m.NumericValue, m.D, m.L
    hasD = D.notna() & (D > 0)
    subst = hasD & ((Y - D).abs() <= 1e-4 * D.abs() + 0.05) & (L >= 0.01 * D)
    C = D - L
    # derivation uncertainty: DALYRATE values with <=1 decimal are display-rounded (+-0.05), else >= 2 decimals (+-0.005);
    # YLLRATE mostly carries float32 ~5 decimals (+-0.0005), integers +-0.5.
    dD = D.map(lambda x: decimals(x) if pd.notna(x) else 7)
    dL = L.map(lambda x: decimals(x) if pd.notna(x) else 7)
    uD = np.where(dD <= 1, 0.05, 0.005)
    uL = np.where(dL >= 3, 0.0005, 0.5 * 10.0 ** (-dL.clip(upper=2)))
    U = uD + uL
    precise = subst & (C > 0) & (U <= 0.05 * C)
    imprecise = subst & ~precise
    pop = m.DN / D * 1e5
    Vchk = m.YN / pop * 1e5
    rule_r = 'RC01.R1 YLDRATE := DALYRATE - YLLRATE (same loc/year/sex/age/cause); applied where |YLDRATE-DALYRATE|<=1e-4*DALYRATE+0.05 and YLLRATE>=1% of DALYRATE and derivation uncertainty <=5%'
    rule_w = 'RC01.R2 published YLDRATE equals DALYRATE (wrong) but DALYRATE-YLLRATE is negative or not precise to 5% given display rounding -> withdraw'
    n_rep = n_wd = 0
    for i in np.flatnonzero(precise.values):
        r = m.iloc[i]
        c = round(float(C.iloc[i]), 4)
        chk = Vchk.iloc[i]
        ev = (f'YLD={r.NumericValue!r} DALY={r.D!r} YLL={r.L!r}; check YLDNUM/(DALYNUM/DALYRATE)*1e5='
              + (f'{chk:.4g}' if pd.notna(chk) else 'n/a'))
        emit(rc, r, 'NumericValue', num(r.NumericValue), repr(c), 'replace', rule_r, ev)
        emit(rc, r, 'Value', r.Value, f'{c:,.1f}', 'replace', rule_r, 'display string of corrected NumericValue')
        n_rep += 1
    for i in np.flatnonzero(imprecise.values):
        r = m.iloc[i]
        c, u = float(C.iloc[i]), float(U[i])
        chk = Vchk.iloc[i]
        ev = (f'YLD={r.NumericValue!r} DALY={r.D!r} YLL={r.L!r}; DALY-YLL={c:.4g}+-{u:.3g} -> true YLD in '
              f'[{max(0.0, c - u):.4g}, {max(0.0, c + u):.4g}]; YLDNUM-implied=' + (f'{chk:.4g}' if pd.notna(chk) else 'n/a'))
        withdraw(rc, r, ['NumericValue', 'Value'], rule_w, ev)
        n_wd += 1
    # cells with no DALYRATE: cannot apply the rule; flag if YLDRATE disagrees with YLDNUM/(YLLNUM/YLLRATE) by >5%
    popL = m.LN / L * 1e5
    VL = m.YN / popL * 1e5
    noD = D.isna() & (m.YN >= 100) & (L > 0) & (m.LN >= 100)
    bad_noD = noD & ((Y / VL - 1).abs() > 0.05)
    rule_f = 'RC01.R3 no DALYRATE cell; YLDRATE disagrees >5% with YLDNUM/(YLLNUM/YLLRATE)*1e5 -> flag (not corrected: rule needs DALYRATE)'
    for i in np.flatnonzero(bad_noD.values):
        r = m.iloc[i]
        withdraw(rc, r, ['NumericValue'], rule_f, f'YLD={r.NumericValue!r}; YLDNUM-implied via YLL population={VL.iloc[i]:.4g}', 'flag')
    # validation
    ok = precise & m.YN.notna() & (m.DN > 0)
    ratio = (Vchk / C)[ok]
    big = ok & (m.YN >= 1000)
    rb = (Vchk / C)[big]
    v = dict(n_records=int(len(y)), n_with_dalyrate=int(hasD.sum()), n_substituted_rule=int(subst.sum()),
             n_replace=int(n_rep), n_withdraw=int(n_wd), n_negative=int((subst & (C <= 0)).sum()),
             n_flag_no_dalyrate=int(bad_noD.sum()), n_no_dalyrate=int(D.isna().sum()),
             verify_n=int(ok.sum()), verify_median_ratio=float(ratio.median()),
             verify_within_1pct=float(((ratio - 1).abs() <= 0.01).mean()),
             verify_within_5pct=float(((ratio - 1).abs() <= 0.05).mean()),
             verify_YLDNUMge1000_n=int(big.sum()),
             verify_YLDNUMge1000_within_1pct=float(((rb - 1).abs() <= 0.01).mean()),
             verify_YLDNUMge1000_within_5pct=float(((rb - 1).abs() <= 0.05).mean()),
             published_vs_check_median_ratio=float((Vchk / Y)[ok].median()),
             pop_YLL_over_pop_DALY_median=float(((m.LN / L) / (m.DN / D))[ok].median()))
    # B2 / B4 re-check after correction
    corrY = Y.copy()
    corrY[precise] = C[precise].round(4)
    corrY[imprecise] = np.nan
    m['Ycorr'] = corrY
    idx = m.set_index('Id')
    f = pd.read_parquet(os.path.join(ROOT, 'out', 'flags.parquet'))
    fy = f[(f.IndicatorCode == 'GHE_YLDRATE') & f.check.isin(['B2', 'B4'])]
    res = {'B2': {'resolved': 0, 'withdrawn': 0, 'still': 0}, 'B4': {'resolved': 0, 'withdrawn': 0, 'still': 0}}
    for fr in fy.itertuples():
        ids = [int(x) for x in fr.Ids.split(',')]
        if any(i not in idx.index for i in ids):
            continue
        vals = [idx.at[i, 'Ycorr'] for i in ids]
        if any(pd.isna(x) for x in vals):
            res[fr.check]['withdrawn'] += 1
            continue
        if fr.check == 'B2':
            b, ml, fm = vals
            bad = not (min(ml, fm) - 0.1 <= b <= max(ml, fm) + 0.1)
        else:
            sub, sup = vals[0], vals[1]
            bad = sub > sup + 0.1
        res[fr.check]['still' if bad else 'resolved'] += 1
    v['audit_flags_after_correction'] = res
    # full B2 recount over all cells before/after
    def b2count(col):
        p = m.pivot_table(index=['SpatialDim', 'TimeDim', 'Dim2', 'Dim3'], columns='Dim1', values=col, aggfunc='first')
        p = p.dropna(subset=['SEX_BTSX', 'SEX_MLE', 'SEX_FMLE'])
        lo = p[['SEX_MLE', 'SEX_FMLE']].min(axis=1) - 0.1
        hi = p[['SEX_MLE', 'SEX_FMLE']].max(axis=1) + 0.1
        return int(((p.SEX_BTSX < lo) | (p.SEX_BTSX > hi)).sum()), int(len(p))
    v['B2_violations_before'] = b2count('NumericValue')
    v['B2_violations_after_(cells_with_all_3_sexes_nonnull)'] = b2count('Ycorr')
    V['RC01'] = v
    print('RC01', v, flush=True)


# ---------------------------------------------------------------- RC02 NCD_DTH_TOT upper bound string
def fmt_ncd(x, sep):
    k = math.floor(x + 0.5)
    return f'{k:,}'.replace(',', ' ') if sep else str(k)


def rc02():
    rc = 'RC02'
    n = load('NCD_DTH_TOT')
    p = n.Value.str.extract(r'^(.*) \[(.*)-(.*)\]$')
    assert p[0].notna().all()
    sep = n.NumericValue.map(lambda x: math.floor(x + 0.5) >= 10000)
    fP = [fmt_ncd(a, s) for a, s in zip(n.NumericValue, sep)]
    fL = [fmt_ncd(a, s) for a, s in zip(n.Low, sep)]
    fH = [fmt_ncd(a, s) for a, s in zip(n.High, sep)]
    aff = (p[2] == p[0]) & (n.High.map(lambda x: math.floor(x + 0.5)) != n.NumericValue.map(lambda x: math.floor(x + 0.5)))
    full = pd.Series([f'{a} [{b}-{c}]' for a, b, c in zip(fP, fL, fH)], index=n.index)
    v = dict(n_records=int(len(n)), n_affected=int(aff.sum()),
             affected_iff_point_ge_10000=bool(((n.NumericValue.map(lambda x: math.floor(x + 0.5)) >= 10000) == aff).all()),
             formatter_reproduces_unaffected_full_string=float((full == n.Value)[~aff].mean()),
             formatter_reproduces_point_and_low_on_affected=float(((pd.Series(fP, index=n.index) == p[0]) & (pd.Series(fL, index=n.index) == p[1]))[aff].mean()))
    rule = "RC02.R1 Value := '<point> [<low>-<High rounded half-up>]' keeping the published point and low text; upper bound taken from numeric High (format rule validated on all unaffected records)"
    for i in np.flatnonzero(aff.values):
        r = n.iloc[i]
        corr = f'{p.iloc[i, 0]} [{p.iloc[i, 1]}-{fH[i]}]'
        emit(rc, r, 'Value', r.Value, corr, 'replace', rule, f'High={r.High!r}; string upper bound equals point {p.iloc[i, 0]}')
    V['RC02'] = v
    print('RC02', v, flush=True)


# ---------------------------------------------------------------- RC03 alcohol production/trade 1000x
ALC = ['SA_0000001676', 'SA_0000001677', 'SA_0000001678', 'SA_0000001679', 'SA_0000001684', 'SA_0000001685',
       'SA_0000001686', 'SA_0000001687']


def rc03():
    rc = 'RC03'
    v = {'per_indicator': {}}
    rule = "RC03.R1 NumericValue := float(Value with ',' removed) where Value has a thousands comma (published NumericValue = that /1000 exactly)"
    jumps_before, jumps_after = [], []
    for code in ALC:
        t = load(code)
        m = t.Value.str.contains(',', na=False)
        corr = pd.to_numeric(t.Value.str.replace(',', ''), errors='coerce')
        exact = np.isclose(t.NumericValue[m] * 1000, corr[m], rtol=0, atol=1e-6).all()
        assert exact, code
        for i in np.flatnonzero(m.values):
            r = t.iloc[i]
            emit(rc, r, 'NumericValue', num(r.NumericValue), repr(float(corr.iloc[i])), 'replace', rule,
                 f"Value='{r.Value}' unit 1000s hl; NumericValue x1000 = {corr.iloc[i]:.0f}")
        after = t.NumericValue.copy()
        after[m] = corr[m]
        a4 = float(np.isclose(after, corr)[(t.Value.notna() & t.NumericValue.notna()).values].mean())
        t = t.assign(after=after, comma=m, yr=t.TimeDim.astype(int)).sort_values(['SpatialDim', 'yr'])
        g = t.groupby('SpatialDim')
        for loc, s in g:
            s = s[s.NumericValue.notna() & (s.NumericValue > 0)]
            for a, b in zip(s.itertuples(), list(s.itertuples())[1:]):
                if b.yr == a.yr + 1 and a.comma != b.comma:
                    jumps_before.append(b.NumericValue / a.NumericValue)
                    jumps_after.append(b.after / a.after)
        v['per_indicator'][code] = dict(name=ind_names.get(code), n=int(len(t)), n_corrected=int(m.sum()),
                                        max_published_NumericValue=float(t.NumericValue.max()),
                                        max_corrected=float(after.max()),
                                        A4_value_string_agrees_after=a4)
    lb, la = np.abs(np.log10(jumps_before)), np.abs(np.log10(jumps_after))
    v['threshold_crossings_n'] = len(jumps_before)
    v['crossing_median_abs_log10_ratio_before'] = float(np.median(lb))
    v['crossing_median_abs_log10_ratio_after'] = float(np.median(la))
    v['crossing_share_within_2x_before'] = float((lb < math.log10(2)).mean())
    v['crossing_share_within_2x_after'] = float((la < math.log10(2)).mean())
    u = load('SA_0000001678')
    u = u[u.SpatialDim == 'USA'].sort_values('TimeDim')
    v['USA_beer_sales_corrected_1000hl'] = {r.TimeDim: float(r.Value.replace(',', '')) for r in u.itertuples()}
    v['USA_beer_sales_billion_litres_2005'] = float(u[u.TimeDim == '2005'].Value.iloc[0].replace(',', '')) * 1000 * 100 / 1e9
    V['RC03'] = v
    print('RC03', v, flush=True)


# ---------------------------------------------------------------- RC04 GHE count additivity
def rc04():
    rc = 'RC04'
    small = ['Id', 'IndicatorCode', 'SpatialDim', 'TimeDim', 'Dim1Type', 'Dim1', 'Dim2Type', 'Dim2', 'Dim3Type', 'Dim3', 'Value', 'NumericValue']
    d = load('GHE_DALYNUM', small)
    l = load('GHE_YLLNUM', small)
    y = load('GHE_YLDNUM', small)
    m = d.merge(l, on=K, suffixes=('', '_L')).merge(y, on=K, suffixes=('', '_Y'))
    gap = m.NumericValue - (m.NumericValue_L + m.NumericValue_Y)
    bad = (gap.abs() > 0.01 * m.NumericValue.abs()) & (gap.abs() > 2)
    rule = 'RC04.R1 DALY != YLL + YLD by >1% (and >2) in GHE_DALYNUM/YLLNUM/YLDNUM -> flag all three records; which one is wrong is not determinable'
    for i in np.flatnonzero(bad.values):
        r = m.iloc[i]
        ev = f'DALY={r.NumericValue:.0f} YLL={r.NumericValue_L:.0f} YLD={r.NumericValue_Y:.0f} gap={gap.iloc[i]:.0f}' + (' (YLL>DALY)' if r.NumericValue_L > r.NumericValue + 2 else '')
        for suf in ('', '_L', '_Y'):
            rr = {c: r[c + suf] if c + suf in r.index else r[c] for c in small}
            rr['IndicatorCode'] = r['IndicatorCode' + suf]
            withdraw(rc, rr, ['NumericValue', 'Value'], rule, ev, 'flag')
    # B3 sex additivity on GHE_DALYNUM (from audit flags; 23/23 verified)
    f = pd.read_parquet(os.path.join(ROOT, 'out', 'flags.parquet'))
    b3 = f[(f.check == 'B3') & (f.IndicatorCode == 'GHE_DALYNUM')]
    idx = d.set_index('Id')
    rule3 = 'RC04.R2 GHE_DALYNUM both-sexes != male + female (audit B3, verified) -> flag both/male/female records; inconsistent record not determinable in general'
    nb3 = 0
    for fr in b3.itertuples():
        for i in [int(x) for x in fr.Ids.split(',')]:
            if i in idx.index:
                r = idx.loc[i].to_dict()
                r['Id'] = i
                withdraw(rc, r, ['NumericValue', 'Value'], rule3, fr.evidence.split('. Caveat')[0], 'flag')
                nb3 += 1
    V['RC04'] = dict(cells_checked=int(len(m)), cells_daly_ne_yll_plus_yld=int(bad.sum()),
                     cells_yll_gt_daly=int((bad & (m.NumericValue_L > m.NumericValue + 2)).sum()),
                     top_causes=m[bad].Dim3.value_counts().head(5).to_dict(),
                     b3_flags=int(len(b3)), b3_records_flagged=nb3)
    print('RC04', V['RC04'], flush=True)


# ---------------------------------------------------------------- RC05 FOODBORNE duplicate keys
def rc05():
    rc = 'RC05'
    codes = [c for c, n in pd.read_csv(os.path.join(ROOT, 'data', 'gho_indicators.csv'))[['code', 'n_records']].values
             if str(c).startswith('FOODBORNE_') and n > 0]
    rule = 'RC05.R1 FOODBORNE_* records sharing (location, year, Dim1-3) with no distinguishing field: specific hazard dimension lost -> withdraw (unattributable)'
    rule_same = 'RC05.R2 duplicate-key FOODBORNE_* group whose records all carry the same NumericValue: hazard identity lost but value common to all members -> flag'
    v = {'indicators': len(codes), 'per_indicator': {}}
    for code in codes:
        t = load(code)
        key = t[K].fillna('')
        grp = key.groupby(K, sort=False).ngroup()
        size = grp.map(grp.value_counts())
        nuniq = t.groupby(grp).NumericValue.transform('nunique')
        dup = size > 1
        for i in np.flatnonzero(dup.values):
            r = t.iloc[i]
            k = int(nuniq.iloc[i])
            withdraw(rc, r, ['NumericValue', 'Value', 'Low', 'High'], rule if k > 1 else rule_same,
                     f'{int(size.iloc[i])} records share this key ({k} distinct NumericValues)', 'withdraw' if k > 1 else 'flag')
        v['per_indicator'][code] = dict(n=int(len(t)), dup_groups=int(grp[dup].nunique()), dup_records=int(dup.sum()),
                                        withdrawn_records=int((dup & (nuniq > 1)).sum()),
                                        groups_identical_values=int((t[dup].groupby(grp[dup]).NumericValue.nunique() <= 1).sum()))
    v['total_dup_records'] = int(sum(x['dup_records'] for x in v['per_indicator'].values()))
    v['total_withdrawn'] = int(sum(x['withdrawn_records'] for x in v['per_indicator'].values()))
    V['RC05'] = v
    print('RC05', v['total_withdrawn'], flush=True)


# ---------------------------------------------------------------- RC06 percent stored as fraction
PCT = ['TOTENV_5', 'TOTENV_6', 'TOTENV_11', 'TOTENV_12', 'LEAD_1', 'LEAD_2', 'LEAD_3', 'LEAD_4', 'SHS_1', 'SHS_2', 'SHS_3']


def rc06():
    rc = 'RC06'
    rule = "RC06.R1 NumericValue := float(Value) (percent); indicator name is a percentage and NumericValue = Value/100"
    v = {'per_indicator': {}}
    for code in PCT:
        t = load(code)
        val = pd.to_numeric(t.Value, errors='coerce')
        need = ~np.isclose(t.NumericValue, val) & val.notna()
        frac_ok = pd.Series(np.isclose(t.NumericValue * 100, val, atol=0.51), index=t.index)
        for i in np.flatnonzero(need.values):
            r = t.iloc[i]
            note = '' if frac_ok.iloc[i] else f' NOTE NumericValue*100={r.NumericValue * 100:.0f} differs from Value by 1pp (rounding); Value used'
            emit(rc, r, 'NumericValue', num(r.NumericValue), repr(float(val.iloc[i])), 'replace', rule,
                 f"Value='{r.Value}' NumericValue={r.NumericValue!r}{note}")
        consistent = np.isclose(t.NumericValue, val) & (val != 0)
        v['per_indicator'][code] = dict(name=ind_names.get(code), n=int(len(t)), n_corrected=int(need.sum()),
                                        n_already_percent_scale=int(consistent.sum()), n_zero=int((val == 0).sum()),
                                        low_high_present=int(t.Low.notna().sum() + t.High.notna().sum()),
                                        value_range=[float(val.min()), float(val.max())],
                                        already_percent_examples=t[consistent][['SpatialDim', 'Value']].head(3).values.tolist())
    V['RC06'] = v
    print('RC06', {k: x['n_corrected'] for k, x in v['per_indicator'].items()}, flush=True)


# ---------------------------------------------------------------- RC07 anaemia region CIs
def rc07():
    rc = 'RC07'
    t = load('NUTRITION_ANAEMIA_CHILDREN_NUM')
    outside = (t.NumericValue < t.Low) | (t.NumericValue > t.High)
    un = outside & t.SpatialDim.isin(['2', '142'])
    small = outside & t.SpatialDim.isin(['MCO', 'NIU', 'SMR'])
    rule = 'RC07.R1 UN-region (M49 2, 142) bounds ~1/10 of point (digit truncated; lost digit unknown) -> withdraw Low/High (point kept)'
    rule2 = 'RC07.R2 small-country bounds displayed/stored as 0 while point > 0 (precision loss) -> flag Low/High'
    for i in np.flatnonzero(un.values):
        r = t.iloc[i]
        withdraw(rc, r, ['Low', 'High'], rule, f"Value='{r.Value}'; bounds x10 = [{r.Low * 10:.0f}-{r.High * 10:.0f}] would bracket point but last digit unknown")
    for i in np.flatnonzero(small.values):
        r = t.iloc[i]
        withdraw(rc, r, ['Low', 'High'], rule2, f"Value='{r.Value}' point={r.NumericValue!r}", 'flag')
    other = outside & ~un & ~small
    V['RC07'] = dict(n_outside_ci=int(outside.sum()), withdraw_unregion=int(un.sum()), flag_small_country=int(small.sum()),
                     other_outside=int(other.sum()),
                     x10_brackets_point=float(((t.Low * 10 <= t.NumericValue) & (t.NumericValue <= t.High * 10))[un].mean()))
    print('RC07', V['RC07'], flush=True)


# ---------------------------------------------------------------- RC08 alcohol CIs excluding point
def rc08():
    rc = 'RC08'
    v = {}
    rule = 'RC08.R1 point estimate outside its own 95% CI by > 1 display unit (0.1) -> withdraw Low/High (CI from another vintage/row; point kept)'
    for code in ['SA_0000001822', 'SA_0000001409', 'SA_0000001746']:
        t = load(code)
        bad = (t.NumericValue < t.Low - 0.1) | (t.NumericValue > t.High + 0.1) | (t.Low > t.High)
        for i in np.flatnonzero(bad.values):
            r = t.iloc[i]
            withdraw(rc, r, ['Low', 'High'], rule, f"Value='{r.Value}'")
        v[code] = dict(n_withdrawn=int(bad.sum()), by_year=t[bad].TimeDim.value_counts().to_dict(),
                       locations=sorted(t[bad].SpatialDim.unique().tolist()))
    V['RC08'] = v
    print('RC08', v, flush=True)


# ---------------------------------------------------------------- RC09/RC10 unit labels
def rc09_10():
    h = load('HEPB_HBSAG_CARRIER')
    c = h[h.SpatialDimType == 'COUNTRY'].groupby(['TimeDim', 'Dim1', 'Dim2']).NumericValue.agg(['sum', 'count'])
    g = h[h.SpatialDim == 'GLOBAL'].set_index(['TimeDim', 'Dim1', 'Dim2']).NumericValue
    j = c.join(g.rename('GLOBAL'))
    j['ratio'] = j['sum'] / j['GLOBAL']
    chn = h[(h.SpatialDim == 'CHN') & (h.TimeDim == '2020') & (h.Dim1 == 'AGEGROUP_YEARSALL')].NumericValue.iloc[0]
    lw = load('HEPATITIS_HBV_LIVINGWITH_NUM')
    hh = h[h.Dim1 == 'AGEGROUP_YEARSALL'][['SpatialDim', 'TimeDim', 'NumericValue']].merge(
        lw[['SpatialDim', 'TimeDim', 'NumericValue']], on=['SpatialDim', 'TimeDim'], suffixes=('', '_lw'))
    hh = hh[(hh.NumericValue > 10)]
    rat = (hh.NumericValue_lw / hh.NumericValue)
    ev = (f"sum of {int(j['count'].iloc[0])} country values = GLOBAL (ratio {', '.join(f'{x:.4f}' for x in j.ratio)}) -> values are additive counts, not rates; "
          f"GLOBAL 2020 all ages 283,245 ~ WHO 296 million only if thousands; CHN 2020 {chn:,.0f} would be {chn / 1000:.0f}% as a rate per 100k; "
          f"HEPATITIS_HBV_LIVINGWITH_NUM / this, same country-year: median {rat.median():.0f} (n={len(rat)})")
    emit_meta('RC09', 'HEPB_HBSAG_CARRIER', ind_names['HEPB_HBSAG_CARRIER'],
              'Hepatitis B surface antigen (HBsAg) carriers (thousands)',
              'RC09.R1 unit label: values are counts in thousands, not per 100 000', ev)
    V['RC09'] = dict(sum_countries_over_global=j.ratio.round(5).tolist(), CHN_2020=float(chn),
                     livingwith_over_carrier_median=float(rat.median()), livingwith_over_carrier_n=int(len(rat)),
                     livingwith_over_carrier_IQR=[float(rat.quantile(.25)), float(rat.quantile(.75))])
    v10 = {}
    for code, prev in [('NUTWASTINGNUM', 'NUTWASTINGPREV'), ('NUTSEVWASTINGNUM', 'NUTSEVWASTINGPREV')]:
        a = load(code)
        p = load(prev)
        mm = a.merge(p[['SpatialDim', 'TimeDim', 'NumericValue']], on=['SpatialDim', 'TimeDim'], suffixes=('', '_p'))
        gl = mm[(mm.SpatialDim == 'GLOBAL')]
        u5 = (gl.NumericValue / gl.NumericValue_p * 100)
        g22 = a[(a.SpatialDim == 'GLOBAL') & (a.TimeDim == '2022')].NumericValue.iloc[0]
        ev = (f"GLOBAL 2022 = {g22:,.1f}; implied under-5 population NUM/PREV*100 (GLOBAL, all years) median {u5.median():,.0f} "
              f"-> {u5.median() / 1e3:,.0f} million if thousands (UN WPP ~650-680 million) vs {u5.median() / 1e3:,.0f} billion if millions; "
              f"JME 2022 wasting ~45 million children")
        emit_meta('RC10', code, ind_names[code], ind_names[code].replace('(millions)', '(thousands)'),
                  'RC10.R1 unit label: values are thousands, not millions', ev)
        v10[code] = dict(GLOBAL_2022=float(g22), implied_u5_pop_median=float(u5.median()),
                         implied_u5_pop_range=[float(u5.min()), float(u5.max())])
    V['RC10'] = v10
    print('RC09/10', V['RC09'], v10, flush=True)


# ---------------------------------------------------------------- RC11 SEAR HIV aggregates
def rc11():
    rc = 'RC11'
    v = {}
    rule = 'RC11.R1 SEAR aggregate below the minimum of all reporting SEAR member countries (impossible for a weighted mean) -> withdraw value and CI'
    rule2 = 'RC11.R2 other years of the same SEAR aggregate series: not provably impossible in that year but produced by the same (faulty) aggregation -> flag'
    for code in ['HIV_ARTCOVERAGE', 'HIV_STATUSKNOWNART']:
        t = load(code)
        mem = t[(t.ParentLocationCode == 'SEAR') & (t.SpatialDimType == 'COUNTRY') & t.NumericValue.notna()]
        g = mem.groupby('TimeDim').NumericValue.agg(['min', 'max', 'count'])
        s = t[t.SpatialDim == 'SEAR'].join(g, on='TimeDim')
        nw = nf = 0
        for _, r in s.iterrows():
            ev = f"SEAR={r.Value}; {int(r['count']) if pd.notna(r['count']) else 0} members range [{r['min']}, {r['max']}]"
            if pd.notna(r['min']) and r.NumericValue < r['min'] - 0.5:
                withdraw(rc, r, ['NumericValue', 'Value', 'Low', 'High'], rule, ev); nw += 1
            else:
                withdraw(rc, r, ['NumericValue', 'Value', 'Low', 'High'], rule2, ev, 'flag'); nf += 1
        v[code] = dict(withdraw=nw, flag=nf, withdraw_years=sorted(s[s.NumericValue < s['min'] - 0.5].TimeDim.tolist()))
    V['RC11'] = v
    print('RC11', v, flush=True)


# ---------------------------------------------------------------- RC12 FINPROTECTION urban/rural
def rc12():
    rc = 'RC12'
    rule = 'RC12.R1 urban/rural cells impossible (share >100%, national outside urban-rural range, or >25% share above >10% share) -> withdraw urban and rural records'
    t10 = load('FINPROTECTION_CATA_TOT_10_POP')
    t25 = load('FINPROTECTION_CATA_TOT_25_POP')
    both = pd.concat([t10, t25])
    both = both[both.Dim1Type == 'RESIDENCEAREATYPE'].copy()
    both = both[both.Dim2.isna()]
    piv = both.pivot_table(index=['SpatialDim', 'TimeDim'], columns=['IndicatorCode', 'Dim1'], values='NumericValue', aggfunc='first')
    reasons = {}
    for (loc, yr), r in piv.iterrows():
        rs = []
        for code in ['FINPROTECTION_CATA_TOT_10_POP', 'FINPROTECTION_CATA_TOT_25_POP']:
            u, ru, to = r.get((code, 'RESIDENCEAREATYPE_URB')), r.get((code, 'RESIDENCEAREATYPE_RUR')), r.get((code, 'RESIDENCEAREATYPE_TOTL'))
            if pd.notna(u) and pd.notna(ru):
                if max(u, ru) > 100:
                    rs.append(f'{code[-6:-4]}: urban/rural >100% ({u}, {ru})')
                if pd.notna(to) and not (min(u, ru) - 0.5 <= to <= max(u, ru) + 0.5):
                    rs.append(f'{code[-6:-4]}: national {to} outside urban-rural [{u}, {ru}]')
        for a in ['URB', 'RUR']:
            x10, x25 = r.get(('FINPROTECTION_CATA_TOT_10_POP', 'RESIDENCEAREATYPE_' + a)), r.get(('FINPROTECTION_CATA_TOT_25_POP', 'RESIDENCEAREATYPE_' + a))
            if pd.notna(x10) and pd.notna(x25) and x25 > x10 + 0.05:
                rs.append(f'{a}: >25% share {x25} above >10% share {x10}')
        if rs:
            reasons[(loc, yr)] = '; '.join(rs)
    rule_new = 'RC12.R2 same impossibility signature as RC12.R1 but cell not among the hand-verified ones in CONFIRMED.md -> flag urban and rural records (verify before withdrawing)'
    confirmed = {('CPV', '2001'), ('YEM', '1998')}
    n = 0
    for (loc, yr), why in reasons.items():
        sel = both[(both.SpatialDim == loc) & (both.TimeDim == yr) & both.Dim1.isin(['RESIDENCEAREATYPE_URB', 'RESIDENCEAREATYPE_RUR'])]
        for _, r in sel.iterrows():
            if (loc, yr) in confirmed:
                withdraw(rc, r, ['NumericValue', 'Value'], rule, why); n += 1
            else:
                withdraw(rc, r, ['NumericValue', 'Value'], rule_new, why, 'flag')
    V['RC12'] = dict(cells=[f'{a} {b}: {w}' for (a, b), w in reasons.items()], records_withdrawn=n)
    print('RC12', V['RC12'], flush=True)


if __name__ == '__main__':
    for fn in [rc01, rc02, rc03, rc04, rc05, rc06, rc07, rc08, rc09_10, rc11, rc12]:
        fn()
    df = pd.DataFrame(rows, columns=['root_cause_id', 'IndicatorCode', 'Id', 'location', 'year', 'dims', 'field',
                                     'published_value', 'corrected_value', 'action', 'rule', 'evidence'])
    df.to_csv(os.path.join(OUT, 'corrections.csv.gz'), index=False, compression={'method': 'gzip', 'compresslevel': 9, 'mtime': 0})
    cnt = df.groupby(['root_cause_id', 'action']).agg(rows=('Id', 'size'), records=('Id', 'nunique')).reset_index()
    V['counts'] = cnt.to_dict('records')
    print(cnt.to_string())
    with open(os.path.join(OUT, 'validation.json'), 'w') as f:
        json.dump(V, f, indent=1, default=str)
