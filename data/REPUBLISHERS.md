# Republisher snapshots (World Bank, UN SDG Global Database, Our World in Data)

Snapshot date: 2026-12-07. These are health series that other major portals **republish** from WHO and other UN agencies. They are meant to be compared against WHO's GHO, which is fetched separately. GHO data itself is not fetched here. Only the GHO *indicator code list* was fetched, to build the mapping.

## How to rebuild

```
python3 -m venv fetch/.venv && fetch/.venv/bin/pip install pandas pyarrow requests pycountry
nice -n 19 fetch/.venv/bin/python fetch/fetch_wdi.py      # ~35 min (WB API is slow: ~10 s per 17.5k-row indicator)
nice -n 19 fetch/.venv/bin/python fetch/fetch_sdg.py      # ~8 min
nice -n 19 fetch/.venv/bin/python fetch/fetch_owid.py     # <1 min
nice -n 19 fetch/.venv/bin/python fetch/build_series_map.py
```

All fetchers are idempotent. Raw files that already exist are reused, so a rerun rebuilds only the parquet tables. To re-download, pass `--refresh`. To rebuild the tables from raw files only, pass `--tidy-only`.

Request behaviour:
- At most 4 concurrent requests.
- Exponential backoff on network errors, HTTP 429 and HTTP 5xx.
- A generic User-Agent.
- The scripts abort if free disk space drops below 3 GB.

## Tidy schema (all three parquet files, zstd compression)

`source, series_code, series_name, country_iso3, year, sex, age, other_dims (JSON text), value, lower, upper, source_attribution, last_updated`

## Counts and sizes

| table | source tag | series | rows | countries (iso3) | years | parquet | raw (gz) |
|---|---|---|---|---|---|---|---|
| data/wdi.parquet | WB_WDI | 304 | 2,098,719 | 261 incl. WB aggregates | 1960–2025 | 13 MB (both tags) | 40 MB |
| | WB_HNP | 68 | 402,038 | | | | |
| data/sdg.parquet | UN_SDG | 114 | 520,334 (213,704 with CIs) | 242 M49 to ISO3 | 1990–2025 | 4.1 MB | 14 MB |
| data/owid.parquet | OWID | 13 charts / 13 value columns | 106,830 | 237 | 1543–2025 | 0.6 MB | 0.8 MB |

The total footprint is about 72 MB of data plus a 362 MB Python venv in `fetch/.venv`, which can be deleted.

## Endpoints and selection

### World Bank (`https://api.worldbank.org/v2/`)
- **Catalogue:**
  - `/indicator?format=json&per_page=20000&page=1..2`: 29,544 rows, 29,490 unique ids. The same id can appear under several sources.
  - `/topic/8/indicator`: 658 rows across 7 WB databases.
  - `/country`: used for the aggregate flag.
  - `/sources`
- **Selection:**
  - **WDI** (source 2): topic 8 together with every indicator whose `sourceNote`/`sourceOrganization` matches `WHO` (case-sensitive) or one of the case-insensitive terms `World Health Organization|UNICEF|IGME|Inter-agency Group for Child Mortality|UNAIDS|WUENIC|Global Health Observatory`. This gives 304 indicators: 250 from topic 8, 275 citing an agency, 153 both.
  - **HNP Stats** (source 16), same rule, keeping only indicators not already in WDI: 68 indicators. These are WHO series that WDI no longer carries, such as BCG, Pol3, Hib3, MCV2, hypertension, stillbirths and TB mortality.
  - **Excluded:** `DT.*`. These are financial flows *to* UNICEF and UNAIDS, not data from them.
  - **Rejected regex:** a case-insensitive `WHO` matched the English word "who" and pulled in 1,300+ Education Statistics series, so `WHO` is matched case-sensitively.
- **Data:** `/country/all/indicator/{id}?format=json&per_page=20000&source={2|16}`. Each indicator fits on one page (about 17.5k rows = 266 areas × 66 years). The raw files keep nulls; the parquet drops rows with a null value.
- **`last_updated`:** the response header's `lastupdated`, which is per database rather than per indicator. It is 2026-11-11 for WDI and 2026-07-01 for HNP.
- **`source_attribution`:** the indicator's `sourceOrganization`, verbatim.
- **`sex`:** parsed from `.FE`/`.MA` in the code. `age` is null because the age is encoded in the series code and name.
- **`other_dims`:** `wb_country_id`, `wb_country_name`, `is_aggregate`, `obs_status`.

### UN SDG Global Database (`https://unstats.un.org/sdgs/UNSDGAPIV5/v1/sdg/`, release 2026.Q3.G.01)
- **Catalogue:** `Series/List?allreleases=false` (713 series), `Indicator/List`, `Goal/3/Target/List?includechildren=true`, `GeoArea/List`, `GeoArea/Tree`.
- **Selection:** 114 series.
  - 42 are series under Goal 3.
  - 72 are health-related series under other goals:
    - 1.a.2; 2.2.1, 2.2.2, 2.2.3
    - 5.2.1, 5.2.2, 5.3.1, 5.3.2, 5.6.1, 5.6.2
    - 6.1.1, 6.2.1, 6.3.1, 6.a.1, 6.b.1
    - 7.1.2; 11.6.2
    - 16.1.1, 16.2.1, 16.9.1; 17.19.2
  - The list is `HEALTH_INDICATORS` in `fetch_sdg.py`.
- **Data:** `Series/Data?seriesCode=X&page=n&pageSize=10000` (141 pages). The JSON carries every dimension and attribute per observation.
- **Metadata:** `POST SDMXMetadata/GetSDMXMetaData?serieses=X`. This needs an empty body with `Content-Length: 0`, otherwise the server returns HTTP 411. It yields the custodian agency (`SDG_CUSTODIAN_AGENCIES`) and `META_LAST_UPDATE`, which are stored in `raw/sdg/meta/selection.json.gz`.
- **Column mapping:**
  - `source_attribution` is the series custodian agency.
  - The observation-level `source` field, which is often very specific (e.g. "MMEIG estimates available at …"), is in `other_dims.obs_source`.
  - `last_updated` is the release code.
  - `sex` is mapped to both/female/male. `age` is the raw SDG code (e.g. `<5Y`, `15-49`).
  - Every other dimension goes into `other_dims` with a `dim:` prefix (Location, Reporting Type, Name of non-communicable disease, …). Attributes use an `attr:` prefix (Nature, Units, …). `geoAreaCode`, `geoAreaName`, footnotes and `time_detail` are also stored there.
- **ISO3:** country M49 codes are converted with pycountry. Regional and aggregate M49 codes get a null `country_iso3`; this applies to 13.6% of rows.

### Our World in Data (`https://ourworldindata.org/grapher/<slug>.csv|.metadata.json?v=1&csvType=full&useColumnShortNames=true`)
- **Slugs:**
  - share-of-children-immunized-dtp3
  - share-of-children-vaccinated-against-measles
  - child-mortality-igme
  - infant-mortality
  - incidence-of-tuberculosis-sdgs
  - tuberculosis-case-detection-rate
  - incidence-of-malaria
  - universal-health-coverage-index
  - healthy-life-expectancy-at-birth
  - share-of-the-population-infected-with-hiv
  - share-of-children-younger-than-5-who-suffer-from-stunting
  - maternal-mortality
  - life-expectancy
- **Columns:**
  - `series_code` = `<slug>::<column shortName>`.
  - `source_attribution` = the column's `citationShort`; `last_updated` = the column's `lastUpdated`.
  - OWID entity codes such as `OWID_WRL` get a null `country_iso3`; the raw code is in `other_dims.owid_code`.
  - Columns that only serve the chart's scatter or colour encoding (population, GDP per capita, owid_region) are skipped.

## Mapping table: `data/series_map.csv`

The table has one row per republished series. Columns: `source, series_code, series_name, n_obs, gho_indicator_code, gho_indicator_name, confidence, method, note, fuzzy_suggestion, fuzzy_score, source_attribution`.

- **`curated`:** a hand-checked equivalence (definition and unit read against the GHO list). Every curated code is validated as present in the GHO list fetched on 2026-12-07.
- **`curated(base code)`:** WB `.FE`/`.MA`/`.RU`/`.UR` variants inherit the base series mapping. The comparison needs a matching GHO `SEX_*` or `RESIDENCEAREATYPE_*` filter.
- **Identical code:** GHO republishes some SDG series under the SDG code itself (e.g. `SH_STA_FGMS`, `SP_DYN_MRBF18`, `SG_REG_BRTH`). These are mapped `high`.
- **Uncertain matches:** `gho_indicator_code` is left **blank**. A token-overlap best guess appears only in `fuzzy_suggestion` (when its score is at least 0.35). It is not verified; do not use it without checking.

| source | series | high | medium | blank |
|---|---|---|---|---|
| WB_WDI | 304 | 112 | 32 | 160 |
| WB_HNP | 68 | 20 | 15 | 33 |
| UN_SDG | 114 | 48 | 17 | 49 |
| OWID | 13 | 10 | 3 | 0 |

The mapped series point to 140 distinct GHO codes. Most blank WDI rows are not WHO products, so no GHO counterpart is expected. This covers about 110 series:
- WPP population structure (SP.POP.*)
- ILO child labour (SL.*)
- DHS attitudes toward wife-beating (SG.VAW.*)
- migration
- FAO food security

Excluding those, WB coverage is 179 of 256. For SDG, the blank rows are mostly the 5.6.2 law sub-components, 6.3.1/6.b.1 water-governance series, 1.a.2 spending shares and registration-coverage counts.

**Spot check (U5MR):**
- WB `SH.DYN.MORT` and SDG `SH_DYN_MORT` (sex=both) agree on all 4,875 shared country-years to within WB's 1-decimal rounding.
- OWID `child-mortality-igme` × 10 also agrees.

## Quirks to know before comparing

1. **Unit scaling:**
   - WB health-workforce series (`SH.MED.PHYS.ZS`, `NUMW.P3`, `CMHW.P3`, `BEDS.ZS`) are per 1,000 people; GHO's are per 10,000 (factor 10).
   - OWID `child-mortality-igme` and `infant-mortality` are **per 100** live births; GHO's are per 1,000.
   - SDG `SH_STA_STNTN` is in thousands; GHO `NUTSTUNTINGNUM` is in millions.
2. **Different producer, same concept:**
   - WB life expectancy (`SP.DYN.LE00.*`), adult mortality and adolescent fertility come from UN WPP.
   - OWID `life-expectancy` is a Riley/HMD/WPP composite.
   - SDG homicide (`VC_IHR_PSRC`) comes from UNODC.
   - These are mapped to the GHO concept at `medium` and flagged "PRODUCER DIFFERS". Expect real differences that are not integrity errors.
3. **Second-hand chains:**
   - OWID `incidence-of-malaria` is cited as "WHO GHO via World Bank" (column `sh_mlr_incd_p3`), so it is WHO → WB → OWID.
   - OWID `maternal-mortality` splices MMEIG with historical sources ("major processing").
4. **Modelled vs survey estimates:**
   - WB has both: `SH.STA.STNT.ZS`/`OWGH.ZS`/`WAST.ZS` are JME survey-based; `.ME.` codes are JME model-based. They map to different GHO codes (`NUTRITION_ANT_HAZ_NE2` vs `NUTSTUNTINGPREV`).
   - OWID's stunting chart is the survey-based series (1,130 points).
   - SDG `SH_STA_STNT` is model-based.
5. **Methodology forks in the SDG database:**
   - `SH_ACS_UNHC_25` (UHC SCI, "2025 methodology") sits alongside `SH_ACS_UNHC`.
   - `SH_HAP_HBSAG_26` sits alongside `SH_HAP_HBSAG`.
   - GHO may carry only one of each pair.
6. **SDG `"NaN"` values:**
   - 21,335 SDG observations carry the literal string `"NaN"` as their value. They are kept with `value = null`.
   - Most are in `SH_HIV_INCD` (15,432), followed by HPV/PCV3/MCV2 coverage.
   - These are presumably cells the custodian blanked.
7. **WB `last_updated` granularity:** WB `lastupdated` is per database, not per series. HNP Stats (2026-07-01) is older than WDI (2026-11-11), so HNP copies of WHO series may lag.
8. **WB income-group aggregates:** rows for income groups (Low/Lower-middle/Upper-middle/High income) come with an empty `countryiso3code`. Regional aggregates use WB 3-letter codes (AFE, WLD, …) that are *not* ISO codes. Use `other_dims.is_aggregate` to filter them.
9. **WB 400 errors:** the WB API returned one transient HTTP 400 (for `SH.UHC.FBP1.TO`, source 16). The same request succeeded on retry. The fetcher now retries once and records any failure in `raw/wdi/meta/fetch_status.json.gz` instead of crashing. The final fetch has 0 failures across 372 indicators.
10. **Duplicate WB ids:** the WB catalogue lists the same id under multiple databases (54 duplicates). The data API defaults to source 2, so the HNP pull passes `source=16` explicitly.
11. **OWID metadata:** OWID's `universal-health-coverage-index` column has no `unit` in its metadata.
