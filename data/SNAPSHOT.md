# WHO GHO snapshot

- Built: 2026-12-07T09:03:11Z
- Source: https://ghoapi.azureedge.net/api/ (OData v4)
- Metadata fetched: 2026-12-07T08:07:49Z; indicator data fetched 2026-12-07T08:07:09Z .. 2026-12-07T08:43:29Z (UTC; per-indicator time in gho_indicators.csv)
- Fetcher: `fetch/fetch_gho.py` (resumable; state in `data/raw/gho/_state/`); tables: `fetch/build_tables.py`

## Counts

| item | value |
|---|---|
| indicators listed by `/api/Indicator` | 3095 |
| indicators fetched OK | 3095 |
| indicators failed | 0 |
| indicators with 0 records | 606 |
| archived indicators (name starts 'Archived') | 34 |
| total records | 9,520,042 |
| parquet rows / row groups | 9,520,042 / 2489 |
| dimensions / dimension values | 204 / 20,869 |
| fetch methods | {'full': 3095} |

## Size

| path | bytes | MB |
|---|---|---|
| data/raw/gho (jsonl.gz + state) | 301,288,427 | 301.3 |
| data/raw/meta | 305,109 | 0.3 |
| data/gho_all.parquet | 202,604,462 | 202.6 |
| data/ total | 582,111,744 | 582.1 |

## Failures

None.

## Files

- `data/raw/gho/<IndicatorCode>.jsonl.gz` — one JSON record per line, exactly the fields the API returned (deterministic gzip, mtime=0, so sha256 is content-reproducible).
- `data/raw/meta/` — `Indicator`, `IndicatorDimension`, `RegionCountry`, OData `$metadata` (EDMX), gzip.
- `data/gho_dimensions.json` — every `/api/DIMENSION` entry with its `DimensionValues` (decode SpatialDim, Dim1..3, e.g. SEX_BTSX).
- `data/gho_indicators.csv` — code, name, n_records, archived, fetched_at, sha256 (of the .jsonl.gz), status, expected_count ($count), method, bytes.
- `data/gho_all.parquet` — all records; NumericValue/Low/High float64; raw `Value` display string kept; `TimeDim` kept as string plus `TimeDimInt`; unknown fields in `ExtraFields` (JSON).
- `data/quirks.json` — counters/examples of oddities noticed in passing (not analysed).

## API quirks noticed in passing (not analysed; counters + examples in `quirks.json`)

- **Paging**: the server never emitted `@odata.nextLink`; every indicator came back complete in a single GET (largest: LIFE_0000000029..35, 268,128 records / ~160 MB JSON each). Record counts matched `$count=true` for all 3095. `$top` is capped at 1000 (HTTP 400 above that), and `$top/$skip` without `$orderby` returns rows in a non-deterministic order, so the fallback pager uses `$orderby=Id`.
- **Empty indicators**: 606 of 3095 listed indicators return 0 records (e.g. many `HRH_*`, `IHR*`, `AIR_*`, `EMFLIMIT*900/1800`).
- **`/api/Region`** returns HTTP 200 with a truncated JSON body (`{"@odata.context":...,"value":[` then EOF); raw body kept in `raw/meta/Region.RAW_INVALID_JSON.txt.gz`. `RegionCountry` works.
- `$metadata` lists 5 entity sets that are not indicators: DIMENSION, Indicator, IndicatorDimension, Region, RegionCountry. Records also carry `ParentLocationCode`/`ParentLocation` (not in the documented field list).
- 3 dimensions have no values: COUNTY, HHS_POLICY, VACCINATIONSTATUS. Every SpatialDim/Dim1-3/DataSourceDim code in the data decodes via `gho_dimensions.json`.
- **Value vs NumericValue disagreements** (beyond display rounding): 3,483 records in 37 indicators. Patterns: Value is 100x NumericValue (percent vs fraction, e.g. LEAD_2/LEAD_4, TOTENV_5/6: Value "24" vs 0.24); a comma read as thousands separator vs decimal (SA_0000001676..1687: Value "17,453" vs 17.453); GHE_YLDRATE, SDGCONFLICT, PercposANC others.
- **NumericValue less precise than Value**: 7,429 records (GHE_*NUM/RATE, ITU_IDI, ITU_ICT_2), NumericValue truncated to ~5 decimals and sometimes not correctly rounded (Value 91.90938245 → NumericValue 91.90939).
- **Low > High swaps**: none in the numeric fields. **NumericValue outside [Low, High]**: 993 records in 21 indicators, e.g. SA_0000001416 (24.09 with CI 23.94-23.97), NUTRITION_ANAEMIA_*_NUM (Low=High=0 but NumericValue 0.18), MDG_0000000034 (Value "… [27-42]" with NumericValue 0.0, so missing is coded as 0), SA_0000001746 (Value "7.2 [5.8-.09]", Low=0.09, which looks like a typo).
- NumericValue null although Value looks numeric: 58,008 records / 169 indicators (e.g. WSH_SANITATION_OD Value "0"). Value empty while NumericValue present: 12 records (TB_e_prev_num, HRH_43).
- Value strings use mixed thousands separators and odd spacing (e.g. "58 000 [ 28 000- 100 000]").
- No duplicate Ids within or across indicators; TimeDim always an integer; no unexpected fields.
