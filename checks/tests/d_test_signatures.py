"""Unit tests for the section D signature detectors (checks/d_lib.py) on synthetic data.

Run:  nice -n 19 taskset -c 1 fetch/.venv/bin/python -m unittest checks/tests/d_test_signatures.py -v
(stdlib unittest: pytest is not installed in fetch/.venv)
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import d_lib as L  # noqa: E402


class Precision(unittest.TestCase):
    def test_decimals_of(self):
        self.assertEqual(L.decimals_of(12.0), 0)
        self.assertEqual(L.decimals_of(12.3), 1)
        self.assertEqual(L.decimals_of(0.723), 3)
        self.assertEqual(L.decimals_of(0.1 + 0.2), 1)  # float noise is not precision

    def test_infer_decimals_quantile(self):
        v = [12.3, 11.0, 10.4, 9.9, 8.7] * 20 + [1 / 3]  # one noisy value does not set the precision
        self.assertEqual(L.infer_decimals(v), 1)

    def test_match_rounding_either_side(self):
        self.assertTrue(L.match(26.4, 26.433395, 1))
        self.assertTrue(L.match(26.5, 26.45, 1))      # half-way rounds either way
        self.assertFalse(L.match(26.5, 26.433, 1))
        self.assertTrue(L.match(146.0, 146.0, 0))
        self.assertFalse(L.match(146.0, 149.0, 0))

    def test_match_relative_float_noise(self):
        # OWID-style float storage: equal to 2e-8 relative even at 7 dp
        self.assertTrue(L.match(2.6433395 * (1 + 2e-8), 2.6433395, 7))
        self.assertFalse(L.match(2.6433395 * (1 + 1e-4), 2.6433395, 7))

    def test_sigdigits(self):
        self.assertEqual(list(L.sigdigits([1400000.0, 146.0, 12.3, 12.0, 0.1, 0.0], [0, 0, 1, 1, 2, 1])),
                         [2, 3, 3, 2, 1, 0])

    def test_nontrivial(self):
        self.assertEqual(list(L.nontrivial([0.0, 100.0, 5.0, 55.0, 2.3], [0, 0, 0, 0, 1])),
                         [False, False, False, True, True])


class ScalingD2(unittest.TestCase):
    def cells(self, rows):
        return pd.DataFrame(rows, columns=["rep", "gho", "d"])

    def test_detects_times_ten_exact(self):
        r = L.d2_scaling(self.cells([(263.0, 26.3, 0), (2.63, 26.3, 2), (26.3, 26.3, 1)]))
        self.assertEqual(r.k.iloc[0], 1)
        self.assertTrue(r.exact.iloc[0])
        self.assertEqual(r.k.iloc[1], -1)
        self.assertTrue(r.exact.iloc[1])
        self.assertTrue(np.isnan(r.k.iloc[2]))  # matching cell: no signature

    def test_within_one_percent_but_not_exact(self):
        r = L.d2_scaling(self.cells([(265.0, 26.3, 0)]))  # ratio 10.08 -> signature, not an exact rescale
        self.assertEqual(r.k.iloc[0], 1)
        self.assertFalse(r.exact.iloc[0])

    def test_rejects_non_power_and_k0(self):
        r = L.d2_scaling(self.cells([(280.0, 26.3, 0), (26.8, 26.3, 1), (120.0, 10.0, 0)]))
        self.assertTrue(np.isnan(r.k.iloc[0]))   # 10.6x: outside 1 %
        self.assertTrue(np.isnan(r.k.iloc[1]))   # k = 0 is drift, not scaling
        self.assertTrue(np.isnan(r.k.iloc[2]))   # 12x

    def test_rejects_low_information_values(self):
        r = L.d2_scaling(self.cells([(1.0, 0.1, 0), (0.0, 5.0, 0)]))
        self.assertTrue(r.k.isna().all())


class SwapsD3(unittest.TestCase):
    def setUp(self):
        # key 0: female cell exchanged with male; key 1: correct; key 2: value 100; key 3: neighbours share value
        self.cells = pd.DataFrame({
            "key": [0, 1, 2, 3, 4, 5],
            "rep": [146.0, 52.4, 100.0, 61.2, 18.1, 5.0],
            "gho": [149.0, 52.4, 97.0, 64.0, 18.0, 7.0],
            "d": [0, 1, 0, 1, 1, 0],
        })
        self.alts = pd.DataFrame({
            "key": [0, 1, 2, 3, 4, 5, 0],
            "pattern": ["other_sex", "year_minus1", "year_minus1", "iso_neighbour", "year_plus1", "year_minus1",
                        "iso_neighbour"],
            "alt_iso3": ["GMB", "AAA", "AAA", "BBB", "AAA", "AAA", "GNB"],
            "alt_year": [1992, 2000, 2000, 2001, 2002, 2003, 1992],
            "alt_variant": ["male/total"] + ["both/total"] * 6,
            "alt_value": [146.0, 52.4, 100.0, 61.2, 18.1, 5.0, 500.0],
        })

    def test_candidates(self):
        h = L.d3_candidates(self.cells, self.alts)
        self.assertEqual(sorted(h.key.tolist()), [0, 3])
        # 1: equals correct cell; 2: trivial 100; 4: rep within 1 display unit of correct; 5: < 3 sig digits
        self.assertEqual(h.loc[h.key == 0, "pattern"].tolist(), ["other_sex"])

    def test_neighbours_sharing_value_excluded(self):
        alts = self.alts.copy()
        alts.loc[3, "alt_value"] = 64.0  # neighbour equals the correct cell
        cells = self.cells.copy()
        cells.loc[3, "rep"] = 64.0 + 0.0
        h = L.d3_candidates(cells, alts)
        self.assertNotIn(3, h.key.tolist())

    def test_n_alt_matches_counts_distinct_cells(self):
        alts = pd.concat([self.alts, pd.DataFrame({
            "key": [0], "pattern": ["alpha_neighbour"], "alt_iso3": ["GMB"], "alt_year": [1992],
            "alt_variant": ["male/total"], "alt_value": [146.0]})], ignore_index=True)
        h = L.d3_candidates(self.cells, alts)
        self.assertTrue((h.loc[h.key == 0, "n_alt_matches"] == 1).all())


def hits_frame(rows):
    return pd.DataFrame(rows, columns=["key", "series", "variant", "iso3", "year", "pattern", "alt_iso3",
                                       "alt_year", "alt_variant", "n_alt_matches"])


class Confirmation(unittest.TestCase):
    def test_reciprocal_sex_swap(self):
        h = hits_frame([
            (0, "S", "female/total", "GMB", 1992, "other_sex", "GMB", 1992, "male/total", 1),
            (1, "S", "male/total", "GMB", 1992, "other_sex", "GMB", 1992, "female/total", 1),
            (2, "S", "female/total", "ECU", 2021, "other_sex", "ECU", 2021, "male/total", 1),
        ])
        c = L.confirm_swaps(h)
        self.assertEqual(c.confirmed.tolist(), [True, True, False])
        self.assertTrue(c.reciprocal.iloc[0])

    def test_reciprocal_country_swap(self):
        h = hits_frame([
            (0, "S", "both/total", "ZMB", 2020, "iso_neighbour", "ZWE", 2020, "both/total", 1),
            (1, "S", "both/total", "ZWE", 2020, "alpha_neighbour", "ZMB", 2020, "both/total", 1),
        ])
        self.assertTrue(L.confirm_swaps(h).confirmed.all())

    def test_year_shift_run_and_span(self):
        rows = [(i, "S", "both/total", "BOL", 2013 + i, "year_minus1", "BOL", 2012 + i, "both/total", 1)
                for i in range(4)]
        h = hits_frame(rows)
        # run of 4 without span requirement -> confirmed
        self.assertTrue(L.confirm_swaps(h).confirmed.all())
        # run of 4 out of 30 compared years -> partial run, not confirmed (post-hoc rule)
        span = pd.DataFrame({"series": ["S"], "variant": ["both/total"], "iso3": ["BOL"], "n_span": [30]})
        self.assertFalse(L.confirm_swaps(h, span=span).confirmed.any())
        # run covers the whole span -> confirmed
        span.loc[0, "n_span"] = 4
        self.assertTrue(L.confirm_swaps(h, span=span).confirmed.all())

    def test_broken_run_not_confirmed(self):
        h = hits_frame([(i, "S", "both/total", "X", y, "year_plus1", "X", y + 1, "both/total", 1)
                        for i, y in enumerate([2000, 2001, 2003, 2004])])
        c = L.confirm_swaps(h)
        self.assertEqual(c.run_len.tolist(), [2, 2, 2, 2])
        self.assertFalse(c.confirmed.any())

    def test_non_unique_alternative_not_confirmed(self):
        h = hits_frame([
            (0, "S", "female/total", "GMB", 1992, "other_sex", "GMB", 1992, "male/total", 2),
            (1, "S", "male/total", "GMB", 1992, "other_sex", "GMB", 1992, "female/total", 1),
        ])
        self.assertEqual(L.confirm_swaps(h).confirmed.tolist(), [False, True])


class Neighbours(unittest.TestCase):
    def test_pairs(self):
        cn = pd.DataFrame({"iso3": ["AUT", "AUS", "BEL", "ZWE"], "name": ["Austria", "Australia", "Belgium", "Zimbabwe"]})
        p = L.neighbour_pairs(cn)
        iso = set(map(tuple, p[p.pattern == "iso_neighbour"][["iso3", "alt_iso3"]].values))
        self.assertIn(("AUS", "AUT"), iso)
        self.assertIn(("BEL", "ZWE"), iso)
        self.assertNotIn(("AUS", "ZWE"), iso)
        alpha = set(map(tuple, p[p.pattern == "alpha_neighbour"][["iso3", "alt_iso3"]].values))
        self.assertIn(("AUS", "AUT"), alpha)  # Australia, Austria adjacent by name

    def test_runs(self):
        r = L.runs(pd.Series([2000, 2001, 2002, 2005, 2007, 2008]))
        self.assertEqual(r.tolist(), [3, 3, 3, 1, 2, 2])


if __name__ == "__main__":
    unittest.main()
