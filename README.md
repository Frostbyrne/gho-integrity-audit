# GHO Integrity Audit

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24943350.svg)](https://doi.org/10.5281/zenodo.24943350)

**We checked all 9,520,042 records in WHO's Global Health Observatory and found 12 confirmed root causes of error, affecting about 130,000 records.** We also checked WHO-sourced data republished by the World Bank, the UN SDG Global Database and Our World in Data, and found no copying errors.

📊 **Report:** https://frostbyrne.github.io/gho-integrity-audit/

## Headline findings (all live in the GHO API on 2026-12-07)

| # | Problem | Records | Fix |
|---|---|---|---|
| 1 | **`GHE_YLDRATE` mostly holds DALY rates.** In 84% of cause-specific cells (93% at a 1% tolerance), the YLD rate equals the DALY rate, although YLD = DALY − YLL and YLL > 0 | ≈95,000 | YLD = DALY − YLL |
| 2 | **Alcohol production/trade 1000× too small.** The thousands comma was parsed as a decimal comma ('210,831' → 210.831) | 2,013 | × 1000 |
| 3 | **Percentages stored as fractions** (TOTENV, LEAD, SHS). The display shows 16, the number is 0.16 | 472 | × 100 |
| 4 | **SEAR HIV ART coverage 22%** while every member is 44–82%, every year 2013–2025 | 13 + 11 | withdraw |
| 5 | **GHE DALY ≠ YLL + YLD**; YLL > DALY in 209 cells | ≈2,150 | flag |
| 6 | **SDG 3.8.2 financial hardship: urban share 311%** (Cape Verde 2001) | 6 | withdraw |
| 7 | **NCD deaths:** displayed upper bound replaced by the point estimate for every estimate ≥ 10,000 | 9,855 | rebuild string |
| 8 | **Child wasting counts labelled "millions" are thousands** (SDG 2.2.2) | 2,800 | relabel |
| 9 | **Hepatitis B carriers labelled "per 100,000" are counts in thousands** | 794 | relabel |
| 10 | **Anaemia regional intervals lost a digit** (point 112,787; bounds 10,597–11,943) | 50 | withdraw bounds |
| 11 | **Alcohol consumption 95% CIs exclude their own estimate** (SDG 3.5.2 family) | ≈50 | withdraw CIs |
| 12 | **Foodborne disease burden:** the hazard dimension was dropped, leaving up to 15 indistinguishable records per key | ≈20,300 | restore dimension |

**Republished copies:** World Bank 83.2%, UN SDG 89.9% and OWID 86.2% exact agreement with GHO across 818k cells. The rate of transcription-error signatures (×10ⁿ, sex/country swaps, year shifts) matches a null baseline. Where copies differ, the cause is vintage, and **GHO often carries the older estimates**.

## Fix tracker

[![Fix tracker: are the reported errors fixed?](https://img.shields.io/badge/fix%20tracker-weekly%20live%20check-1c5cab)](https://frostbyrne.github.io/agency-fix-tracker/)

The errors confirmed here were reported to the publishing agency. The [Agency Accountability Tracker](https://frostbyrne.github.io/agency-fix-tracker/) re-queries the agency's live API every week and tests mechanically whether each reported error is still present: still wrong, partially fixed, fixed, or regressed. It records the date a fix was first seen and keeps an append-only history. Probes are samples of each issue, so a fixed probe does not mean every affected record is fixed. Issue IDs on the tracker are `GHO-RCnn` for this audit's root causes. Source: [Frostbyrne/agency-fix-tracker](https://github.com/Frostbyrne/agency-fix-tracker).

## Method

1. **Snapshot** of all 3,095 GHO indicators (`fetch/`), with record counts verified against the server's `$count`, plus World Bank WDI/HNP, UN SDG and OWID series mapped to GHO codes (`data/series_map.csv`).
2. **Pre-registered checks** ([CHECKS.md](CHECKS.md)), written before looking at the data. Implemented in `checks/` with unit tests.
3. **Live re-check:** all 17,002 unannotated ERROR / LIKELY ERROR flags were still present.
4. **Independent hand verification** of a seeded random sample (`verify/`). Precision is published per check, including the checks that performed poorly.
5. **Root-cause analysis** ([verify/CONFIRMED.md](verify/CONFIRMED.md)) and **corrections** ([corrections/](corrections/)).

## Limitations

We audit the API; WHO's JavaScript-rendered pages were not checked. "Not previously reported" means our web searches found nothing. Logical checks only catch errors that break an identity. Some affected indicators belong to older estimate rounds that are still being served.

## Data & license

The snapshot parquet (≈200 MB) is attached to the GitHub release, and fetchers rebuild it. Code is MIT; audit outputs are CC-BY-4.0. GHO data is © WHO. This audit is independent and not affiliated with WHO; corrections are welcome as issues.
