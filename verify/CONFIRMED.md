# Confirmed GHO data errors (independent verification)

Verifier run 2026-12-07 against the **live** GHO OData API (https://ghoapi.azureedge.net/api/). All 17,002 ERROR and LIKELY ERROR flags without a posthoc_note were re-fetched: **17,002 STILL PRESENT, 0 FIXED, 0 GONE**. Every flagged record matched the snapshot field by field. The snapshot was taken the same day, so this result is expected. The 41,696 underlying records are listed in `verify/live_status.csv` (see `live_fetch.py` and `live_status.py`). Per-flag verdicts are in `verdicts.csv` and precision in `precision.csv`.

Each item below is one **root cause**, not one record. Items are ordered by consequence. Unless noted, the record counts come from the full live indicators I fetched, or from the same-day snapshot where the live records were identical.

Prior public reports: web searches for the indicator codes together with "error", and for each symptom (decimal comma, YLD/DALY, HBsAg units), found nothing. That does not prove nobody has reported these. WHO's human-facing pages (who.int/data/gho indicator pages, data.who.int) render their tables in JavaScript and would not load for automated fetching. So I could **not** confirm whether the website shows the same numbers. The website still needs a manual browser check for each item.

---

> **Link update, 2026-12-09:** the WHO GHO API reassigns record `Id`s when it refreshes, so the original `$filter=Id eq …` example links (snapshot 2026-12-07) stopped resolving although the data cells themselves are unchanged. All example links now select the cell by `IndicatorCode` + `SpatialDim` + `TimeDim` (+ `Dim1/2/3`) and were re-checked on 2026-12-09: each returns the value cited in the text. The RC07 link now points to the cell the text quotes (UN region 2, 2019) rather than region 142 in 1995. Record Ids in `verify/verdicts.csv` and `corrections/corrections.csv.gz` refer to the 2026-12-07 snapshot; match on IndicatorCode, location, year and dims instead. Mapping and check: `verify/tools/stable_links.py`.

## 1. `GHE_YLDRATE` (YLDs per 100 000) mostly contains **DALY rates**
- **What:** For 100,202 of 107,569 cells that have a non-trivial YLL rate (93%), GHE_YLDRATE equals GHE_DALYRATE to within 1%. In those cells the population implied by YLDRATE (GHE_YLDNUM / YLDRATE) is a median 0.32× the population implied by DALYRATE, while the YLL- and DALY-implied populations agree (ratio 1.000). So DALYRATE and the count indicators are internally consistent, and YLDRATE is the series that is wrong.
- **Extent:** 165,900 records in the indicator. Substitution rate is 96% for sex- and age-specific cells, about 45% for all-ages male/female cells, and 34% for both-sexes cells. All 34 regional/income aggregates are affected, for both years (2000, 2012).
- **Symptoms the audit caught:** B2 (2,345 flags: both-sexes outside male/female, e.g. WBINC_UMINC 2000 stroke: both 2,344.9, male 49.8, female 2,227.7) and B4 (770 flags: cause > all causes, e.g. CVD YLD rate 64,194/100k at 70+ = 0.64 YLD per person-year from CVD alone). The audit did not identify the cause.
- **Example:** GLOBAL 2000, both sexes, all ages, GHE001: YLDRATE 20,304.57 vs DALYRATE 20,304.60 (YLLRATE 18,376.6). https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=SpatialDim%20eq%20'GLOBAL'%20and%20TimeDim%20eq%202000
- **Why not legitimate:** YLD = DALY − YLL with YLL > 0. A cause's YLD rate cannot equal its DALY rate when YLL is positive. The counts (GHE_YLDNUM) contradict the rates.
- **Likely cause:** the wrong measure column was loaded into the YLD-rate indicator for most cells.
- **Users:** GHE 2000–2012 regional burden tables (archived GHE round, still served).

## 2. `NCD_DTH_TOT`: upper bound in the display string replaced by the point estimate
- **What:** In `Value`, the upper bound equals the point estimate (e.g. `'458 779 [376 020-458 779]'`), while the `High` field holds the true bound (559,969.4).
- **Extent:** 9,855 of 14,112 records. The trigger is deterministic: it affects **100%** of records whose point estimate is ≥ 10,000 (formatted with a space thousands separator) and **0%** below that. All countries, aggregates, sexes and years 2000–2023 are affected.
- **Example:** FRA 2001 both sexes, Id in flag AC06429. https://ghoapi.azureedge.net/api/NCD_DTH_TOT?$filter=SpatialDim%20eq%20'FRA'%20and%20TimeDim%20eq%202001
- **Why not legitimate:** an upper bound equal to the median while the numeric `High` is 20–80% higher is a formatting fault.
- **Likely cause:** the string template reuses the point-estimate placeholder for the upper bound in the branch that inserts thousands separators.
- **Users:** "NCD deaths" (GHE 2021/2023 round, SDG 3.4 context pages). Anyone reading the displayed string sees a one-sided interval.

## 3. Alcohol production/trade (8 indicators): `NumericValue` 1000× too small
- **What:** In `SA_0000001676` (production), 1677, 1678 (beer sales), 1679, 1684 (wine sales), 1685 (spirits sales), 1686 and 1687 (spirits exports), all in "1000s hectolitres", every value ≥ 1,000 has `Value` `'210,831'` but `NumericValue` = 210.831. The maximum NumericValue across all 8 indicators is below 1,000.
- **Extent:** 2,013 records. Examples: USA beer sales 2000–2009, DEU, KOR, JPN, FRA.
- **Example:** USA 2005 beer sales: Value '210,831' (21 bn litres, which is right) vs NumericValue 210.831. https://ghoapi.azureedge.net/api/SA_0000001678?$filter=SpatialDim%20eq%20'USA'
- **Why not legitimate:** the unit is thousands of hl. 210.831 thousand hl would be 21 million litres for the whole USA. Series also jump 1000× wherever a country crosses 1,000.
- **Likely cause:** on ingest (records dated 2013-06-11) the thousands separator "," was parsed as a decimal comma.
- **Audit misclassification:** flagged only as A4 **ANOMALY**. It should be ERROR (20/20 sampled flags verified true).

## 4. GHE count indicators: DALY ≠ YLL + YLD, and sex totals don't add up
- **What:** In GHE_DALYNUM / GHE_YLLNUM / GHE_YLDNUM, 1,876 cells violate DALY = YLL + YLD by more than 1%, concentrated in GHE086/GHE082. In 209 cells YLL > DALY (e.g. GLOBAL 2000 self-harm: YLL 17,909,519 > DALY 14,240,896; GLOBAL 2000 GHE001: YLL 1.125 bn > DALY 0.926 bn). Separately, both-sexes DALY ≠ male + female in 66 cells (B3).
- **Example:** REG7_AHIGH 2012 GHE001: DALY both 25,848,444 = YLL+YLD both, but DALY male 15,455,173 vs male YLL+YLD 14,819,554. The male DALY record is the inconsistent one.
- **Why not legitimate:** GHE DALYs are computed additively (YLL + YLD, male + female). They are not separately modelled.
- **Audit note:** B3 is classed LIKELY ERROR with a "separate modelling" caveat. For GHE_DALYNUM the caveat doesn't apply (23/23 sampled flags verified true). For the M_Est tobacco counts it does (see the end of this file).

## 5. Foodborne disease burden (14 `FOODBORNE_*` indicators): records unattributable
- **What:** Up to 15 records share the same (GLOBAL, year, age group, hazard group, hazard subgroup) key with different values and no distinguishing field (Comments, DataSourceDim and ExtraFields are all empty). Example: 15 FOODBORNE_DALY records for GLOBAL 2000 under-5 "IPA", ranging from 0 to 1,207,272.
- **Extent:** 132 duplicate groups × 14 indicators, about 1,450 records per indicator (≈20,300 records).
- **Example:** https://ghoapi.azureedge.net/api/FOODBORNE_DALY?$filter=SpatialDim%20eq%20'GLOBAL'%20and%20TimeDim%20eq%202000%20and%20Dim1%20eq%20'AGEGROUP_YEARSUNDER5'%20and%20Dim2%20eq%20'FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF'%20and%20Dim3%20eq%20'FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA'
- **Likely cause:** the specific-hazard dimension (a 4th dimension) was dropped because the GHO schema only carries Dim1–3. The hazard identity is lost, so the data can't be used.
- **Users:** WHO FERG estimates (records dated 2026-06).

## 6. Percent indicators stored as fractions: `TOTENV_5/6/11/12`, `LEAD_1–4`, `SHS_1–3`
- **What:** The indicator name and `Value` are percentages (`'16'`), but `NumericValue` = 0.16.
- **Extent:** 194/205 records each in TOTENV_5 and TOTENV_6 (2012 country PAFs, "Deaths/DALYs attributable to the environment (%)"); 13–15/15 in TOTENV_11/12; 7–8/8 in each LEAD and SHS indicator. In total ≈ 462 records.
- **Example:** BHR 2012 TOTENV_5: Value '16', NumericValue 0.16. https://ghoapi.azureedge.net/api/TOTENV_5?$filter=SpatialDim%20eq%20'BHR'
- **Why not legitimate:** anyone using the numeric field (API, CSV export) gets 0.16% instead of 16%.

## 7. `NUTRITION_ANAEMIA_CHILDREN_NUM`: UN-region uncertainty bounds missing a digit
- **What:** For UN regions 2 (Africa) and 142 (Asia), in every year 1995–2019 the bounds are about 1/10 of the point. Example: region 2, 2019: point 112,787 thousand, bounds [10,597–11,943]; region 142, 2019: 136,450 [11,385–15,971]. The point is consistent with the WHO AFR region (102,515 [96,321–108,504]). The bounds are about 1/10 of the right size, with one digit truncated.
- **Extent:** 50 records (2 regions × 25 years). A few small countries (MCO, NIU, SMR) have related zero-bound artefacts.
- **Example:** https://ghoapi.azureedge.net/api/NUTRITION_ANAEMIA_CHILDREN_NUM?$filter=SpatialDim%20eq%20'2'%20and%20TimeDim%20eq%202019%20and%20Dim1%20eq%20'SEX_BTSX'
- **Users:** anaemia estimates feed WHA global nutrition target 2 tracking.

## 8. Alcohol consumption 95% CIs that exclude their own point estimate (`SA_0000001822`, 2018; `SA_0000001409`, ARE)
- **What:** SA_0000001822 ("total per capita (15+) consumption with 95%CI"), year 2018: 46 of 582 records (16 countries × 3 sexes) have the point far below the CI, e.g. BHS male 7.6 [21.7–27.4], THA male 13.4 [21.1–27.5], ATG male 10.3 [17–22.1]. In SA_0000001409 (abstainers, age-standardised), ARE alone has the point 5–8 pp above CIs that are sometimes degenerate (83.69–83.75). There is also a malformed bound in SA_0000001746 VCT: `'7.2 [5.8-.09]'`.
- **Example:** https://ghoapi.azureedge.net/api/SA_0000001822?$filter=SpatialDim%20eq%20'BHS'%20and%20TimeDim%20eq%202018%20and%20Dim1%20eq%20'SEX_MLE'
- **Likely cause:** the CIs come from a different estimate vintage or row than the point.
- **Users:** SDG 3.5.2 (alcohol per capita consumption) uses this family of indicators.

## 9. `HEPB_HBSAG_CARRIER` labelled "per 100 000 population" but values are counts (thousands)
- **What:** CHN 2020 all ages = 87,447 [79,336–96,113]; GLOBAL 2020 = 283,245, which matches WHO's own ~296 million people with chronic HBV only if read as thousands; NIU = 0.1. These values are counts in thousands. As rates per 100k they would be impossible (87% for China).
- **Extent:** the whole indicator, 794 records. The audit's B6 flags (aggregate outside member range) are a symptom: counts add up across members, rates don't.
- **Example:** https://ghoapi.azureedge.net/api/HEPB_HBSAG_CARRIER?$filter=SpatialDim%20eq%20'CHN'
- **Cause:** wrong unit in the indicator name. WHO's human-facing equivalent ("Total number of chronic hepatitis") is defined as a count.

## 10. Child wasting numbers labelled "(millions)" but values are thousands (not flagged by the audit)
- **What:** NUTWASTINGNUM GLOBAL 2022 = 44,157.8 "millions" (real figure ≈ 45 million children). NUTSEVWASTINGNUM GLOBAL = 12,655.6. Southern Africa = 216.6.
- **Extent:** whole indicators, 1,400 + 1,400 records. The unit label is off by 1000×.
- **Users:** UNICEF/WHO/World Bank Joint Malnutrition Estimates (SDG 2.2.2).

## 11. HIV regional aggregate for SEAR is impossible (`HIV_ARTCOVERAGE`, `HIV_STATUSKNOWNART`)
- **What:** SEAR ART coverage 2025 = 22 [16–27]%, while every reporting SEAR member is 44–82% (India 77%). The same holds every year 2013–2025. HIV_STATUSKNOWNART SEAR 2025 = 25%, while members are 70–92% (2015–2025).
- **Example:** https://ghoapi.azureedge.net/api/HIV_ARTCOVERAGE?$filter=SpatialDim%20eq%20'SEAR'%20and%20TimeDim%20eq%202025 , https://ghoapi.azureedge.net/api/HIV_STATUSKNOWNART?$filter=SpatialDim%20eq%20'SEAR'%20and%20TimeDim%20eq%202025
- **Why not legitimate:** all SEAR members except PRK (negligible HIV) report. No weighting of values in [44, 82] produces 22.
- **Likely cause:** the aggregation is wrong, probably India's numerator was omitted while its denominator was kept. I have not verified this.
- **Users:** SDG 3.3.1 context, World Health Statistics regional tables, 95-95-95 tracking.
- **Audit misclassification:** flagged only as B6 ANOMALY.

## 12. SDG 3.8.2 financial protection: corrupt urban/rural cells (`FINPROTECTION_CATA_TOT_10/25_POP`)
- **What:** CPV 2001: national >10% share = 2.81%, but urban = **311.03%** and rural = **246.1%**; the >25% shares are 0.49 / 33.76 / 66.88. YEM 1998: national >10% = 6.09%, but urban 0.05 and rural 0.06, which are below the national figure and below the >25% shares (1.02 / 1.46).
- **Example:** https://ghoapi.azureedge.net/api/FINPROTECTION_CATA_TOT_10_POP?$filter=SpatialDim%20eq%20'CPV'%20and%20TimeDim%20eq%202001%20and%20Dim1%20eq%20'RESIDENCEAREATYPE_URB'
- **Why not legitimate:** shares above 100%, the national total outside the urban–rural range, and the >25% share above the >10% share.
- **Users:** SDG indicator 3.8.2 (reported data).

---

### Flags the audit raised that I judge not to be errors
- **A3 TB percentages > 100%** (84 flags): `TB_conf_mdr_tx_pct` exceeds 100% legitimately, because enrolments in year t include cases confirmed earlier. `TB_hiv_cpt_pct` and `TB_rdst_num_prct` are uncapped ratios of country-reported counts, so I graded them UNCERTAIN. Precision on the sample was 1/28 decided.
- **B3 tobacco user counts** (`M_Est_*_users`): values are rounded to 1,000, and differences up to 1,500 are pure rounding (the check assumed a display unit of 1). Larger gaps come from separately modelled sexes.
- **B4 `GHE_YLDNUM` > `GHE_DALYNUM` by 2–4** (144 flags): below 0.05%, rounding.
- **A4 `GHE_YLLRATE`** (496 flags): `'1,893.70'` vs 1893.669 is a value rounded to one decimal and printed with a padded zero, i.e. a precision misparse.
- **C1 LIKELY ERROR** (4 flags): RWA 1994 (genocide) and HTI 2010 (earthquake, 2 life-table flags) are real spikes. NIU 2006 external health spending is plausibly a one-off reconstruction after Cyclone Heta. So 0 of 4 are confirmed.
- **D3 LIKELY ERROR** (GMB 1992, WB SH.DTH.1014.FE/MA): this is vintage drift. The GHO series is dated 2023-02 and WB was updated 2026-07. Two smooth series cross by coincidence in 1992; it is not a sex swap.
- **C2** (all 20 sampled): identical VAT shares are r/(1+r) of common statutory rates (16.67 = 20%, 17.36 = 21%, …), and model imputations give identical values by design.
