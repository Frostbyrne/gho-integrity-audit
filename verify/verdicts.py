"""Assign per-flag verdicts for the hand-verification sample (rules written after reading the records;
each rule cites the evidence used). Output: verify/verdicts.csv, verify/precision.csv"""
import re, numpy as np, pandas as pd
t = pd.read_parquet('verify/targets.parquet')
ls = pd.read_csv('verify/live_status.csv')
t = t.merge(ls, on='flag_key')
S = t[t['sample']].copy()
live = pd.read_parquet('verify/_ghe_live.parquet')
key = ['SpatialDim', 'TimeDim', 'Dim1', 'Dim2', 'Dim3']
wide = pd.read_parquet('verify/_ghe_wide.parquet').set_index(key)
id2key = live.set_index('Id')[key + ['ind', 'NumericValue']]
snap = pd.read_parquet('verify/snap_records.parquet').set_index('Id')

def nums(s):
    return [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', s)]

def ghe_rate_check(ids):
    """For GHE_YLDRATE records: is each record's value equal to DALYRATE for the same cell (=> mislabelled DALY rate)?"""
    out = []
    for i in ids:
        if i not in id2key.index: continue
        r = id2key.loc[i]
        if r.ind != 'GHE_YLDRATE': continue
        k = tuple(r[key])
        w = wide.loc[k]
        daly, yll, yld = w.GHE_DALYRATE, w.GHE_YLLRATE, w.GHE_YLDRATE
        eq = abs(yld - daly) <= 0.01 * abs(daly) + 0.1 and yll > 1
        # implied population consistency
        pr = (w.GHE_YLDNUM / yld) / (w.GHE_DALYNUM / daly) if yld and daly else np.nan
        out.append((r.Dim1, eq, pr))
    return out

V = []
for r in S.itertuples():
    ind, chk, cls = r.IndicatorCode, r.check, r.cls
    ids = [int(x) for x in str(r.Ids).split(',') if x.strip()]
    v, why = 'UNCERTAIN', ''
    if chk == 'A2':
        nv = nums(r.values)
        if ind.startswith('FOODBORNE'):
            v, why = 'UNCERTAIN', 'per-case FERG metric is a ratio of two uncertain estimates; point (ratio of central estimates) can fall outside the percentile UI of the ratio; negative bounds show a differential method. Not provably impossible.'
        elif ind == 'NUTRITION_ANAEMIA_CHILDREN_NUM':
            v, why = 'TRUE ERROR', 'UN-region (M49 2 Africa / 142 Asia) bounds are ~1/10 of the point; point matches PREV x population and AFR WHO-region scale (AFR 2019 = 102515 [96321-108504]); bounds lost their last digit.'
        elif ind == 'SA_0000001409':
            v, why = 'TRUE ERROR', 'ARE only: point 5-8 pp above a CI that is sometimes degenerate (e.g. 83.69-83.75); not explainable by bootstrap asymmetry.'
        elif ind == 'SA_0000001416':
            pt, lo, hi = nv[0], nv[1], nv[2]
            gap = max(lo - pt, pt - hi)
            if gap > max(0.5, hi - lo):
                v, why = 'TRUE ERROR', f'point outside CI by {gap:.2f} pp, more than the CI width'
            else:
                v, why = 'UNCERTAIN', f'point outside a collapsed CI (width {hi-lo:.2f}) by only {gap:.2f} pp; consistent with percentile-bootstrap CI not containing the full-model point; CI itself implausibly narrow'
        elif ind.startswith('SA_0000001822') or ind.startswith('SA_0000001746') or ind.startswith('SA_0000001749') or ind.startswith('SA_0000001751'):
            v, why = 'TRUE ERROR', 'point outside its own 95% CI; SA_0000001822 2018 shows a systematic pattern (46/582 records, e.g. BHS male 7.6 [21.7-27.4]); SA_0000001746 VCT has malformed bound ".09"'
        elif ind == 'MDG_0000000034':
            v, why = 'TRUE ERROR', 'point below its own lower bound'
    elif chk == 'A3':
        if ind.startswith('FINPROTECTION'):
            v, why = 'TRUE ERROR', 'share of population >100% (CPV 2001 urban 311.03, rural 246.1, while national total = 2.81); urban/rural cells corrupt'
        elif ind == 'TB_conf_mdr_tx_pct':
            v, why = 'FALSE POSITIVE', 'legitimate >100% ratio: MDR-TB patients enrolled in year t include cases confirmed in earlier years / without confirmation (WHO Global TB Report notes enrolment can exceed detection)'
        elif ind == 'TB_hiv_cpt_pct':
            v, why = 'UNCERTAIN', 'ratio of two country-reported counts (numerator may include HIV+ patients not in the denominator cohort); >100% is a reporting inconsistency WHO publishes uncapped, not a processing error'
        elif ind == 'TB_rdst_num_prct':
            v, why = 'UNCERTAIN', 'ratio of country-reported counts; tested patients can include non-bacteriologically-confirmed or reclassified new/retreated cases; >100% reflects numerator/denominator mismatch in reported data'
    elif chk == 'A4' and cls == 'ANOMALY':
        v, why = 'TRUE ERROR', 'NumericValue is 1000x too small: Value "8,382" uses a thousands separator (unit = 1000s hectolitres; e.g. USA beer sales 210,831 thousand hl ~ 21 bn litres is right, 210.831 is not); in all 8 SA_00000016xx indicators every value >= 1000 was parsed as decimal comma (max NumericValue < 1000). Under-classified as ANOMALY.'
    elif chk == 'A4':
        if ind == 'NCD_DTH_TOT':
            v, why = 'TRUE ERROR', 'display string upper bound replaced by the point estimate; deterministic: 9855/9855 records with point >= 10000 (space thousands separator) and 0 below; High field is correct'
        elif ind == 'GHE_YLLRATE':
            v, why = 'FALSE POSITIVE', 'precision misparse: value rounded to 0.1 and printed with a padded trailing zero ("1,893.70"); difference 0.03 is immaterial'
        elif ind.startswith(('TOTENV', 'LEAD', 'SHS')):
            v, why = 'TRUE ERROR', 'indicator is a percentage and Value shows 16 but NumericValue = 0.16 (fraction); API/CSV numeric users get a 100x wrong number'
        elif ind == 'PHYSICALACTIVITY_ACTIVEENVIRONMENTS':
            v, why = 'UNCERTAIN', 'categorical indicator coded 10/50/100; -10 is a "No data" sentinel. Value string is correct; misleading only to users averaging NumericValue'
    elif chk == 'B1':
        if ind.startswith('FOODBORNE'):
            v, why = 'TRUE ERROR', 'up to 15 records per (region, year, age, hazard group, hazard subgroup) with different values and no distinguishing field (Comments/DataSourceDim empty): the specific-hazard dimension is missing, so the values are unattributable'
        else:
            v, why = 'UNCERTAIN', 'two sources for the same year without a DataSourceDim'
    elif chk == 'B2':
        if ind == 'GHE_YLDRATE':
            res = ghe_rate_check(ids)
            bad = [s for s, eq, pr in res if eq]
            if bad:
                v, why = 'TRUE ERROR', f'sex value(s) {bad} equal GHE_DALYRATE for the same cell (YLL>0) and imply a population inconsistent with GHE_YLDNUM: GHE_YLDRATE holds DALY rates (ratio implied pop YLD/DALY = {[round(p,3) for s,e,p in res]})'
            else:
                v, why = 'UNCERTAIN', f'no DALY-rate substitution detected; implied-pop ratios {[round(p,3) if p==p else None for s,e,p in res]}'
        elif ind in ('MORTADO', 'CHILDMORT5TO14'):
            v, why = 'UNCERTAIN', '1994 only, African/LDC aggregates: both-sexes probability includes Rwanda-genocide crisis deaths apparently not distributed to sex-specific series; incoherent but has a methodological cause'
    elif chk == 'B3':
        if ind == 'GHE_DALYNUM':
            # check with YLL+YLD per sex
            rows = [id2key.loc[i] for i in ids if i in id2key.index]
            kk = {x.Dim1: tuple(x[key]) for x in rows}
            sums = {}
            for sx, k in kk.items():
                w = wide.loc[k]; sums[sx] = (w.GHE_DALYNUM, w.GHE_YLLNUM + w.GHE_YLDNUM)
            b, m, f = sums.get('SEX_BTSX'), sums.get('SEX_MLE'), sums.get('SEX_FMLE')
            okb = abs(b[0] - (m[0] + f[0])) / max(b[0], 1)
            v, why = 'TRUE ERROR', f'GHE numbers are additive by construction (not separately modelled): DALY both={b[0]:.0f} vs M+F={m[0]+f[0]:.0f} ({okb:.1%}); YLL+YLD: both={b[1]:.0f}, M={m[1]:.0f}, F={f[1]:.0f}'
        else:
            nv = nums(r.values.replace(' ', ''))
            b, m, f = nv[0], nv[2], nv[4]
            d = abs(b - (m + f))
            if d <= 1500:
                v, why = 'FALSE POSITIVE', f'values rounded to nearest 1000; |both-(M+F)|={d:.0f} <= 1500 (max rounding error of three rounded numbers); check took display unit as 1'
            else:
                v, why = 'UNCERTAIN', f'|both-(M+F)|={d:.0f} ({d/b:.1%}); WHO tobacco trend estimates are modelled by sex separately; not provably an error'
    elif chk == 'B4':
        nv = nums(r.values.split('superset')[0].split('=')[-2] + ' ' + r.values.split('superset')[1])
        if r.subtype == 'yld_daly_num':
            v, why = 'FALSE POSITIVE', 'YLD exceeds DALY by 2-4 units (<0.05%) for a cause with ~0 YLL: aggregation rounding, not a data error'
        elif r.subtype == 'yll_daly_num':
            sub = float(re.search(r'GHE_YLLNUM=(\d+)', r.values).group(1)); sup = float(re.search(r'GHE_DALYNUM=(\d+)', r.values).group(1))
            ex = (sub - sup) / sup
            if ex > 0.001:
                v, why = 'TRUE ERROR', f'YLL exceeds DALY by {ex:.1%} (DALY = YLL + YLD by definition, YLD>=0)'
            else:
                v, why = 'FALSE POSITIVE', f'YLL exceeds DALY by {ex:.3%}: rounding'
        elif r.subtype.startswith('ghe_cause') or r.subtype == 'yld_daly_rate':
            res = ghe_rate_check(ids)
            bad = [s for s, eq, pr in res if eq]
            if bad or r.subtype == 'ghe_cause_vs_all_yldrate':
                v, why = 'TRUE ERROR', ('cause-specific YLD rate exceeds all-cause YLD rate for the same population; the cause cell equals GHE_DALYRATE for that cell (DALY rate published as YLD rate)' if bad else 'cause-specific YLD rate exceeds all-cause YLD rate for the same population (same denominator, so impossible); no exact DALY-rate substitution in this cell')
        elif ind.startswith('M_Est') or ind.startswith('Yth'):
            v, why = 'UNCERTAIN', 'nested tobacco estimates (smokers within users) come from separately fitted models; incoherent but a known modelling artefact'
    elif chk == 'B5':
        if ind.startswith('FINPROTECTION'):
            v, why = 'TRUE ERROR', 'YEM 1998: >25% share (1.46/1.02) exceeds >10% share (0.06/0.05) and both urban & rural >10% values are far below the national total 6.09: urban/rural cells corrupt (look like fractions or mis-keyed)'
        else:
            v, why = 'UNCERTAIN', 'JME model-based severe wasting and wasting are fitted separately; CIs overlap widely (e.g. 8.4 [3.0-21.6] vs 5.6 [3.4-9.0]); incoherent but methodological'
    elif chk == 'B6':
        if ind == 'HEPB_HBSAG_CARRIER':
            v, why = 'TRUE ERROR', 'aggregate-bounds rule is moot because the indicator is not a rate: country and aggregate values are counts in thousands (CHN 87,447 [79,336-96,113]; GLOBAL 2020 = 283,245 ~ WHO-reported 296 million) although the name says "per 100 000 population" - unit label error'
        elif ind in ('HIV_ARTCOVERAGE', 'HIV_STATUSKNOWNART'):
            v, why = 'TRUE ERROR', 'SEAR aggregate (22%, 25%) is far below every member incl. India (77%); all SEAR members except PRK report, so no weighting can produce it. Should be LIKELY ERROR, not ANOMALY'
        elif ind == 'TB_1':
            v, why = 'FALSE POSITIVE', 'India (largest SEAR member, high coverage) has no 2022 record in TB_1, so the member range excludes the dominant country'
        else:
            v, why = 'FALSE POSITIVE', 'SEAR aggregate includes members/imputations not in the GHO country list (7/10 members reporting for WASH; regional modelled estimate for fuels); exceedance small'
    elif chk == 'C1':
        loc = r.SpatialDim; y = r.TimeDim
        if loc == 'RWA' and y == 1994:
            v, why = 'FALSE POSITIVE', '1994 Rwandan genocide: real mortality spike'
        elif loc == 'HTI' and y == 2010:
            v, why = 'FALSE POSITIVE', '2010 Haiti earthquake: real period-life-table spike (nqx up ~10x, nLx/Tx at 85+ correspondingly down)'
        elif loc == 'LBY' and y == 2023:
            v, why = 'FALSE POSITIVE', 'Sept 2023 Derna (Storm Daniel) flood deaths: real spike'
        elif ind == 'GHED_EXT_pc_US_SHA2011':
            v, why = 'UNCERTAIN', 'Niue (pop ~1,600): one-off donor-funded reconstruction after Cyclone Heta (new hospital ~2006) can produce a 10x one-year jump in external spending per capita'
        elif ind == 'ODA_2':
            v, why = 'FALSE POSITIVE', 'ODA commitments are lumpy; alternating 4/45/5/48 is not a single-point reverting pattern'
        elif ind in ('NUTRITION_ANAEMIA_CHILDREN_PREV',):
            v, why = 'UNCERTAIN', ''
        else:
            v, why = 'UNCERTAIN', 'single-year ~10x drop/jump in country-reported counts; consistent with a dropped/added digit, but partial reporting cannot be excluded without the national source'
    elif chk == 'C2':
        if ind in ('R_VAT', 'TAXBEV_VATSALES', 'TOBACCO_MPOWER_R_TAX'):
            vv = nums(r.values)[0]
            v, why = 'FALSE POSITIVE', f'VAT as % of tax-inclusive price is r/(1+r): {vv} corresponds to a common statutory VAT rate shared by these countries (16.67=20%, 17.36=21%, 10.71=12%, 9.09=10%, 15.25=18%, 15.97=19%, 14.53=17%, 18.7=23%)'
        else:
            v, why = 'FALSE POSITIVE', 'model-based estimate: data-sparse countries receive the same regional/imputed value'
    url = r.api_url if isinstance(r.api_url, str) else ''
    V.append(dict(flag_key=r.flag_key, check=chk, cls=cls, IndicatorCode=ind, SpatialDim=r.SpatialDim, TimeDim=r.TimeDim,
                  live_status=r.live_status, verdict=v, reason=why, url_checked=url))
V = pd.DataFrame(V)
# Section D
D = pd.DataFrame([
    dict(flag_key='D-WB-SH.DTH.1014.FE-GMB-1992', check='D3', cls='LIKELY ERROR', IndicatorCode='CHILDMORT_DEATHS_10TO14', SpatialDim='GMB', TimeDim=1992,
         live_status='STILL PRESENT (WB live 146; GHO live F=149 M=146)', verdict='FALSE POSITIVE',
         reason='vintage drift, not a swap: GHO records dated 2023-02, WB updated 2026-07 (newer UN IGME round). WB F 140..154 and M 142..158 are smooth series that cross GHO M/F only by coincidence in 1992; in other years neither equals the other-sex GHO cell',
         url_checked="https://api.worldbank.org/v2/country/GMB/indicator/SH.DTH.1014.FE?format=json ; https://ghoapi.azureedge.net/api/CHILDMORT_DEATHS_10TO14?$filter=SpatialDim eq 'GMB'"),
    dict(flag_key='D-WB-SH.DTH.1014.MA-GMB-1992', check='D3', cls='LIKELY ERROR', IndicatorCode='CHILDMORT_DEATHS_10TO14', SpatialDim='GMB', TimeDim=1992,
         live_status='STILL PRESENT (WB live 149; GHO live F=149 M=146)', verdict='FALSE POSITIVE',
         reason='same as female series (reciprocal of the same coincidental crossing)',
         url_checked="https://api.worldbank.org/v2/country/GMB/indicator/SH.DTH.1014.MA?format=json"),
])
V = pd.concat([V, D], ignore_index=True)
V.to_csv('verify/verdicts.csv', index=False)
P = V.groupby(['check', 'cls']).verdict.value_counts().unstack(fill_value=0)
for c in ['TRUE ERROR', 'FALSE POSITIVE', 'UNCERTAIN']:
    if c not in P: P[c] = 0
P['n_sampled'] = P[['TRUE ERROR', 'FALSE POSITIVE', 'UNCERTAIN']].sum(axis=1)
P['precision_true_over_true_plus_false'] = (P['TRUE ERROR'] / (P['TRUE ERROR'] + P['FALSE POSITIVE'])).round(3)
P['precision_lower_bound_uncertain_as_false'] = (P['TRUE ERROR'] / P['n_sampled']).round(3)
pop = t.assign(pool=lambda d: d.recheck | (d.cls == 'ANOMALY')).groupby(['check', 'cls']).size()
allf = pd.read_parquet('out/flags.parquet')
nf = allf.assign(nn=allf.posthoc_note.fillna('') == '').groupby(['check', 'cls']).apply(lambda g: g.nn.sum() if g.name[1] != 'ANOMALY' else len(g))
P['population_flags'] = nf.reindex(P.index)
P.loc[('D3', 'LIKELY ERROR'), 'population_flags'] = 2
P = P.reset_index()
P.to_csv('verify/precision.csv', index=False)
print(P.to_string())
print(V.groupby(['check', 'IndicatorCode', 'verdict']).size().to_string())
