#!/usr/bin/env python3
"""Unit tests for apply_corrections on a handful of real snapshot records.

Run: nice -n 19 taskset -c 1 fetch/.venv/bin/python -m unittest discover -s corrections -p 'test_*.py' -v
"""
import math
import os
import sys
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from apply_corrections import apply_corrections, read_corrections  # noqa: E402

GHO = os.path.join(os.path.dirname(HERE), 'data', 'gho_all.parquet')


def pick(corr, **kw):
    m = pd.Series(True, index=corr.index)
    for k, v in kw.items():
        m &= corr[k] == v
    sel = corr[m]
    assert len(sel) >= 1, kw
    return sel


class TestApply(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(GHO):
            raise unittest.SkipTest('snapshot parquet not available')
        cls.corr = read_corrections()
        c = cls.corr
        cls.cases = {
            'beer': pick(c, IndicatorCode='SA_0000001678', location='USA', year='2005'),
            'env': pick(c, IndicatorCode='TOTENV_5', location='BHR'),
            'ncd': pick(c, IndicatorCode='NCD_DTH_TOT', location='FRA', year='2001',
                        dims='SEX=SEX_BTSX; GHECAUSES=GHECAUSES_GHE060'),
            'yld': pick(c, IndicatorCode='GHE_YLDRATE', location='GLOBAL', year='2000',
                        dims='SEX=SEX_BTSX; AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE001'),
            'cpv': pick(c, IndicatorCode='FINPROTECTION_CATA_TOT_10_POP', location='CPV', year='2001'),
            'anaemia': pick(c, IndicatorCode='NUTRITION_ANAEMIA_CHILDREN_NUM', location='2', year='2004'),
            'food': pick(c, root_cause_id='RC05', action='withdraw').head(2),
            'gheflag': pick(c, root_cause_id='RC04').head(1),
        }
        ids = {(r.IndicatorCode, int(r.Id)) for s in cls.cases.values() for r in s.itertuples()}
        import pyarrow.parquet as pq
        t = pq.read_table(GHO, filters=[('IndicatorCode', 'in', sorted({k[0] for k in ids})),
                                        ('Id', 'in', sorted({k[1] for k in ids}))]).to_pandas()
        cls.df = t[[(a, int(b)) in ids for a, b in zip(t.IndicatorCode, t.Id)]].reset_index(drop=True)
        cls.ids = {str(i) for _, i in ids}
        cls.sub = c[c.Id.isin(cls.ids)]
        cls.out, cls.rep = apply_corrections(cls.df, cls.sub)

    def rec(self, case, df=None):
        df = self.out if df is None else df
        r = self.cases[case].iloc[0]
        return df[(df.IndicatorCode == r.IndicatorCode) & (df.Id == int(r.Id))].iloc[0]

    def test_all_found_and_none_stale(self):
        self.assertEqual(len(self.df), len(self.ids))
        self.assertEqual(self.rep['stale'], 0)
        self.assertEqual(self.rep['not_in_table'], 0)

    def test_rc03_beer_thousands_comma(self):
        before, after = self.rec('beer', self.df), self.rec('beer')
        self.assertEqual(before.Value, '210,831')
        self.assertAlmostEqual(before.NumericValue, 210.831)
        self.assertEqual(after.NumericValue, 210831.0)
        self.assertEqual(after.Value, '210,831')

    def test_rc06_percent(self):
        after = self.rec('env')
        self.assertEqual(after.Value, '16')
        self.assertEqual(after.NumericValue, 16.0)

    def test_rc02_ncd_upper_bound(self):
        before, after = self.rec('ncd', self.df), self.rec('ncd')
        hi = math.floor(before.High + 0.5)
        self.assertTrue(after.Value.endswith('-' + f'{hi:,}'.replace(',', ' ') + ']'), after.Value)
        self.assertEqual(after.Value.split(' [')[0], before.Value.split(' [')[0])
        self.assertEqual(after.NumericValue, before.NumericValue)

    def test_rc01_yld_rate(self):
        before, after = self.rec('yld', self.df), self.rec('yld')
        self.assertAlmostEqual(before.NumericValue, 20304.57, places=1)  # published = DALY rate
        self.assertAlmostEqual(after.NumericValue, 20304.6 - 18376.6, delta=0.2)  # DALY - YLL
        self.assertEqual(after.Value, f'{after.NumericValue:,.1f}')

    def test_withdraw(self):
        n = 0
        for r in self.cases['cpv'].itertuples():
            a = self.out[(self.out.IndicatorCode == r.IndicatorCode) & (self.out.Id == int(r.Id))].iloc[0]
            self.assertTrue(math.isnan(a.NumericValue))
            self.assertIsNone(a.Value)
            n += 1
        self.assertEqual(n, 2)  # urban + rural; national record untouched
        a = self.rec('anaemia')
        self.assertTrue(math.isnan(a.Low) and math.isnan(a.High))
        self.assertFalse(math.isnan(a.NumericValue))  # point kept
        for r in self.cases['food'].itertuples():
            a = self.out[(self.out.IndicatorCode == r.IndicatorCode) & (self.out.Id == int(r.Id))].iloc[0]
            self.assertTrue(math.isnan(a.NumericValue))

    def test_flag_changes_nothing(self):
        before, after = self.rec('gheflag', self.df), self.rec('gheflag')
        self.assertEqual(before.NumericValue, after.NumericValue)
        self.assertIn('RC04:flag', after.gho_correction)

    def test_relabel(self):
        meta = pd.DataFrame({'Id': [0], 'IndicatorCode': ['HEPB_HBSAG_CARRIER'],
                             'IndicatorName': ['Hepatitis B surface antigen (HBsAG) carriers (per 100 000 population)']})
        out, rep = apply_corrections(meta, self.corr[self.corr.action == 'relabel'])
        self.assertEqual(out.IndicatorName.iloc[0], 'Hepatitis B surface antigen (HBsAg) carriers (thousands)')

    def test_idempotent_and_stale_guard(self):
        out2, rep2 = apply_corrections(self.out.drop(columns='gho_correction'), self.sub)
        self.assertEqual(rep2['applied'].get(('RC03', 'replace'), 0), 0)
        self.assertGreater(rep2['stale'], 0)
        self.assertEqual(self.rec('beer', out2).NumericValue, 210831.0)
        # a record WHO has since changed is skipped, not overwritten
        df = self.df.copy()
        b = self.cases['beer'].iloc[0]
        df.loc[(df.IndicatorCode == b.IndicatorCode) & (df.Id == int(b.Id)), 'NumericValue'] = 999.0
        out3, _ = apply_corrections(df, self.sub)
        self.assertEqual(self.rec('beer', out3).NumericValue, 999.0)
        self.assertEqual(self.rec('beer', out3).gho_correction, '')


if __name__ == '__main__':
    unittest.main()
