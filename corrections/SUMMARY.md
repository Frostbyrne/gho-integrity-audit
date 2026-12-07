# GHO corrections dataset

Machine-readable corrections for the 12 root causes in `verify/CONFIRMED.md`, against the 2026-12-07 snapshot (`data/gho_all.parquet`). `root_cause_id` RCnn is the section number in CONFIRMED.md.

**Files**
- `corrections.csv.gz`: 237,151 rows. Columns: root_cause_id, IndicatorCode, Id, location, year, dims, field, published_value, corrected_value, action, rule, evidence.
- `build_corrections.py`: regenerates the CSV and `validation.json`.
- `apply_corrections.py`: applies the corrections to a table.
- `test_apply_corrections.py`: unit tests.

**Actions**
- `replace`: the field gets the corrected value. Used only where the value can be derived mechanically.
- `withdraw`: the published value is wrong and no correct value can be derived, so the field is set to null.
- `flag`: no change; the record is marked.
- `relabel`: an IndicatorName fix (empty Id).

Multi-field rows use `|`. `apply_corrections` only touches records whose current value equals `published_value`, so it is safe against later changes and idempotent. Applying all rows to the 919,268 affected records gave 0 stale and 0 missing.

| RC | Root cause | replace | withdraw | flag | relabel |
|---|---|---|---|---|---|
| RC01 | GHE_YLDRATE holds DALY rates | 75,799 (NumericValue + Value rows) | 18,505 | 2,447 | |
| RC02 | NCD_DTH_TOT upper bound in display string | 9,855 | | | |
| RC03 | Alcohol production/trade 1000× (8 indicators) | 2,013 | | | |
| RC04 | GHE count additivity | | | 5,756 | |
| RC05 | FOODBORNE_* duplicate keys (14 indicators) | | 20,223 | 1,953 | |
| RC06 | Percent stored as fraction (11 indicators) | 472 | | | |
| RC07 | Anaemia UN-region CIs | | 50 (Low/High) | 55 (Low/High) | |
| RC08 | Alcohol CIs excluding the point estimate | | 87 (Low/High) | | |
| RC09 | HEPB_HBSAG_CARRIER unit | | | | 1 |
| RC10 | NUT(SEV)WASTINGNUM unit | | | | 2 |
| RC11 | SEAR HIV aggregates | | 24 | 13 | |
| RC12 | FINPROTECTION urban/rural | | 8 | 4 | |

## Rules and validation

**RC01: GHE_YLDRATE holds DALY rates**
- **Rule R1, replace (94,304 cells pass the test):** cells with |YLD − DALY| ≤ 1e-4·DALY + 0.05 and YLL ≥ 1% of DALY get YLD := DALYRATE − YLLRATE. This is done only if the result is positive and its uncertainty is ≤ 5%. The uncertainty is DALY ± 0.05 if stored at ≤ 1 decimal, else ± 0.005; YLL ± 0.0005.
- **Rule R2, withdraw (18,505):** the published value is the DALY rate, but the difference is negative (3,471 cells) or too imprecise.
- **Rule R3, flag (2,447):** no DALYRATE record exists.
- **Validation:** against YLDNUM / (DALYNUM / DALYRATE), the median ratio is 1.0000003. 91.6% of corrected cells agree within 1% and 98.9% within 5%. Of the 811 misses above 5%, 545 are RC04 cells. The published YLDRATE gives a median ratio of 0.22.
- **Audit checks re-run:** B2 violations fall from 2,357 to 160. Of the B4 flags, 689 are resolved and 79 remain.

**RC02: NCD_DTH_TOT display string**
- **Rule:** Value := '<point> [<low>-<High>]'.
- **Validation:** the formatter reproduces 100% of the 4,257 unaffected strings exactly. The trigger (point estimate ≥ 10,000) holds in 100% of cases.

**RC03: Alcohol production/trade**
- **Rule:** NumericValue := Value with commas removed.
- **Validation:** NumericValue × 1000 equals that value exactly in all 2,013 records. Where a series crosses 1,000, the median |log10| year-to-year jump drops from 2.91 to 0.09. USA beer 2005 comes out at 21.1 bn L.

**RC04: GHE count additivity**
- **Rule:** flag.
- **Scope:** DALY ≠ YLL + YLD (by more than 1% and more than 2) in 1,882 cells, plus 66 sex-total breaks.

**RC05: FOODBORNE_* duplicate keys**
- **Scope:** 198 duplicate groups per indicator.
- **Rule:** groups whose values differ are withdrawn (20,223 records); groups whose values are identical are flagged (1,953).

**RC06: Percent stored as fraction**
- **Rule:** NumericValue := Value.
- **Scope:** 472 records (CONFIRMED.md's "≈462" mis-sums its own per-indicator figures). Records already on the % scale confirm Value is the correct side.

**RC07: Anaemia UN-region CIs**
- **Rule:** withdraw Low/High for M49 regions 2 and 142. Multiplying the bounds by 10 brackets the point in 100% of cases, but the lost digit is unknown.

**RC08: Alcohol CIs excluding the point estimate**
- **Rule:** withdraw Low/High where the point lies outside [Low − 0.1, High + 0.1].

**RC09: HEPB_HBSAG_CARRIER unit**
- **Rule:** relabel to "(thousands)".
- **Validation:** country values sum to the GLOBAL value. HEPATITIS_HBV_LIVINGWITH_NUM divided by this indicator has a median of 1,012.

**RC10: Wasting count unit**
- **Rule:** relabel "(millions)" to "(thousands)".
- **Validation:** the implied under-5 population is 650 million if the unit is thousands, versus 650 billion if millions.

**RC11: SEAR HIV aggregates**
- **Rule:** withdraw SEAR values below the minimum of all reporting members. Flag ARTCOVERAGE 2000–2012.

**RC12: FINPROTECTION urban/rural**
- **Rule:** withdraw CPV 2001 and YEM 1998.
- **Extra:** OMN 1999 (national 0.63 vs urban/rural 0.01) is flagged only; it is not yet confirmed.
