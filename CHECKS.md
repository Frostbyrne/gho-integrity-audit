# Check catalogue (pre-registered before looking at the data)

Each check yields *flags*. Each flag carries the record id(s), the rule, the evidence and a confidence class:

- **ERROR**: logically impossible; no methodological explanation exists.
- **LIKELY ERROR**: a recognisable error signature (scaling, swap, shift), confirmed by a second, independent signal.
- **ANOMALY**: suspicious and worth a look, but plausibly legitimate. It is reported separately and never counted as an error.

## A. Internal consistency within a GHO record (ERROR)
- A1 `Low > High`.
- A2 `NumericValue` outside `[Low, High]`. Tolerance: 1 unit in the last displayed digit, so display rounding is never flagged.
- A3 A value outside the indicator's logical domain: a percentage or proportion < 0 or > 100; a rate, count or prevalence < 0; a probability outside [0,1]. The unit comes from the indicator name or metadata ("%", "per 1000", "number of", "rate", "proportion"). Indicators whose unit we can't parse are skipped.
- A4 The displayed `Value` string disagrees with `NumericValue`/`Low`/`High` beyond rounding of the displayed precision. This is a publication error, because users read the string.

## B. Cross-record consistency within GHO
- B1 **Duplicate keys**: the same (indicator, location, time, all dims) published more than once with different values (ERROR).
- B2 **Sex bounds** (rates, means, proportions only, not counts): the both-sexes value is outside [min(male, female) − tol, max(male, female) + tol] (ERROR). A population-weighted mean must lie between the components. Tolerance = 1 display unit.
- B3 **Count additivity**: for counts, both-sexes ≠ male + female beyond rounding (> max(1 display unit × 2, 0.5%)) (LIKELY ERROR, since estimates may be modelled separately; reported with that caveat).
- B4 **Nesting**: subset ≤ superset when one indicator is defined as a subset of another, e.g. "deaths from X" ≤ "all deaths", or "SAM" ≤ "GAM". Only pairs we can define from the names, listed explicitly in `checks/nesting_pairs.csv` (ERROR).
- B5 **Severity ordering**: e.g. severe stunting ≤ stunting, severe wasting ≤ wasting, and similar pairs in the same survey and year (ERROR).
- B6 **Aggregate bounds**: a regional or global rate lies between the min and max of its member countries for the same indicator and year, when ≥ 90% of members report (ANOMALY only, because membership and weights vary).

## C. Time-series signatures within GHO (ANOMALY unless confirmed)
- C1 A single-point jump by a factor ≈ 10, 100 or 1000 (within 15%) that reverts the next year → likely a unit or decimal error (LIKELY ERROR if the value is also outside the indicator's typical range).
- C2 Identical values repeated across many countries for one year (copy-paste signature).

## D. Republished copies vs GHO (the "same number, different place" audit)
Only for series where the republisher names WHO, UNICEF, UN IGME or UNAIDS as its source, and `series_map.csv` maps it to a GHO indicator with high confidence.
- D1 **Exact-match rate**: the share of (country, year, sex) cells equal after rounding to the republisher's precision. This is a descriptive statistic, not a flag.
- D2 **Scaling signature**: ratio republished/GHO ≈ 10^k (k ≠ 0) within 1% (LIKELY ERROR).
- D3 **Swap signatures**: the republished value equals GHO for the other sex, another country (ISO neighbour or alphabetical neighbour) or year ± 1 exactly, while not equalling the correct cell (LIKELY ERROR).
- D4 **Vintage drift**: values differ by a non-signature amount. This is reported only as an aggregate, "republisher X lags GHO by N% of cells", and *never* called an error, because revisions are legitimate.

## Guards against false positives
- Every ERROR or LIKELY ERROR flag is re-checked against the live API at report time. Anything already fixed is reported as "fixed since snapshot".
- Archived indicators are reported separately.
- A random sample of 50 flags per check is hand-verified (by an independent subagent) before publication, and the precision is published.
