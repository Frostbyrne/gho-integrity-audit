#!/usr/bin/env python3
"""Inject root-cause cards + precision table into site/index.html -> docs/index.html"""
import csv, json, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = "https://ghoapi.azureedge.net/api/"
cards = [
 dict(sev="HIGH", title="GHE_YLDRATE (YLDs per 100,000) mostly contains DALY rates",
  what="In 84% of cause-specific cells where years of life lost are non-trivial (94,981 of 113,608; 93% at a 1% tolerance), the published <i>YLD</i> rate equals the <i>DALY</i> rate. Only 14% satisfy the defining identity YLD = DALY − YLL. The all-cause rows are correct, and the YLD counts contradict the rates. Example: global 2000, cause GHE001: YLD rate 20,304.57 vs DALY rate 20,304.60, with YLL rate 18,376.6, so the YLD rate should be about 1,928.",
  extent="≈95,000 cells · all regions/income groups · 2000 and 2012 · symptoms: both-sexes outside male/female (2,345), cause > all causes (770)",
  url=A+"GHE_YLDRATE?$filter=SpatialDim%20eq%20'GLOBAL'%20and%20TimeDim%20eq%202000", fix="YLD = DALY − YLL"),
 dict(sev="HIGH", title="Alcohol production & trade: numeric values 1000× too small (8 indicators)",
  what="In “1000s hectolitres” indicators, every value ≥ 1,000 has a display string like '210,831' but a NumericValue of 210.831. The thousands separator was parsed as a decimal comma. USA beer sales read as 21 million litres instead of 21 billion.",
  extent="2,013 records · SA_0000001676–1679, 1684–1687",
  url=A+"SA_0000001678?$filter=SpatialDim%20eq%20'USA'", fix="NumericValue × 1000"),
 dict(sev="HIGH", title="Percentages stored as fractions (TOTENV, LEAD, SHS indicators)",
  what="The indicator names and display strings are percentages ('16'), but the numeric field holds 0.16. Anyone using the API or CSV numbers gets values 100× too small for environmental burden fractions.",
  extent="472 records · TOTENV_5/6/11/12, LEAD_1–4, SHS_1–3",
  url=A+"TOTENV_5?$filter=SpatialDim%20eq%20'BHR'", fix="NumericValue × 100"),
 dict(sev="HIGH", title="SEAR regional HIV treatment coverage is impossible",
  what="South-East Asia Region ART coverage 2025 = 22% while every reporting member is 44–82% (India 77%). The same holds every year from 2013 to 2025. Known-status-on-ART is 25% vs members at 70–92%. No weighting of members can produce these aggregates.",
  extent="HIV_ARTCOVERAGE 2013–2025, HIV_STATUSKNOWNART 2015–2025 · used in 95-95-95 tracking",
  url=A+"HIV_ARTCOVERAGE?$filter=SpatialDim%20eq%20'SEAR'%20and%20TimeDim%20eq%202025", fix="withdraw aggregate"),
 dict(sev="HIGH", title="GHE burden counts don't add up (DALY ≠ YLL + YLD)",
  what="DALYs are computed additively, yet 1,876 cells violate DALY = YLL + YLD by more than 1%, and in 209 cells YLL exceeds DALY (global 2000 self-harm: YLL 17.9 M > DALY 14.2 M). Separately, both-sexes ≠ male + female in 66 regional cells.",
  extent="≈2,150 cells · GHE_DALYNUM / YLLNUM / YLDNUM", url=A+"GHE_DALYNUM?$filter=SpatialDim%20eq%20'GLOBAL'%20and%20TimeDim%20eq%202000", fix="flag"),
 dict(sev="HIGH", title="SDG 3.8.2 financial hardship: corrupt urban/rural cells",
  what="Cape Verde 2001: national share spending >10% of budget on health = 2.81%, but urban = <b>311%</b> and rural = 246%. Yemen 1998: urban and rural are both below the national figure and below the stricter >25% share.",
  extent="FINPROTECTION_CATA_TOT_10/25_POP · CPV 2001, YEM 1998", url=A+"FINPROTECTION_CATA_TOT_10_POP?$filter=SpatialDim%20eq%20'CPV'%20and%20TimeDim%20eq%202001%20and%20Dim1%20eq%20'RESIDENCEAREATYPE_URB'", fix="withdraw"),
 dict(sev="MEDIUM", title="NCD deaths: displayed upper bound replaced by the point estimate",
  what="In 100% of records with a point estimate ≥ 10,000, and in none below, the display string shows an interval like '458 779 [376 020-458 779]': the upper bound has been replaced by the estimate. The numeric High field is correct. This is a formatting bug in the branch that inserts thousands separators.",
  extent="9,855 of 14,112 records · NCD_DTH_TOT · all countries, 2000–2023",
  url=A+"NCD_DTH_TOT?$filter=SpatialDim%20eq%20'FRA'%20and%20TimeDim%20eq%202001", fix="rebuild string from High"),
 dict(sev="MEDIUM", title="Child wasting counts labelled “millions” are thousands",
  what="NUTWASTINGNUM global 2022 = 44,157.8 “millions” (the real figure is about 45 million children). The unit label is off by 1000× across both wasting count indicators (SDG 2.2.2 numbers).",
  extent="2,800 records · NUTWASTINGNUM, NUTSEVWASTINGNUM", url=A+"NUTWASTINGNUM?$filter=SpatialDim%20eq%20'GLOBAL'", fix="relabel unit"),
 dict(sev="MEDIUM", title="Hepatitis B carriers labelled “per 100,000” are counts in thousands",
  what="China 2020 = 87,447 “per 100,000”, which would be 87% of the population. Global = 283,245, which matches WHO's own figure of ~296 million only if read as thousands.",
  extent="794 records · HEPB_HBSAG_CARRIER", url=A+"HEPB_HBSAG_CARRIER?$filter=SpatialDim%20eq%20'CHN'", fix="relabel unit"),
 dict(sev="MEDIUM", title="Anaemia counts: regional uncertainty bounds lost a digit",
  what="For UN regions Africa and Asia, every year: point estimate 112,787 thousand with bounds [10,597–11,943]. The interval excludes its own estimate by 10×.",
  extent="50 records · NUTRITION_ANAEMIA_CHILDREN_NUM", url=A+"NUTRITION_ANAEMIA_CHILDREN_NUM?$filter=SpatialDim%20eq%20'2'%20and%20TimeDim%20eq%202019%20and%20Dim1%20eq%20'SEX_BTSX'", fix="withdraw bounds"),
 dict(sev="MEDIUM", title="Alcohol consumption (SDG 3.5.2 family): 95% CIs that exclude their own estimate",
  what="2018 total per-capita consumption: Bahamas male 7.6 [21.7–27.4], Thailand male 13.4 [21.1–27.5], and 44 more. UAE abstainer rates sit 5–8 points above their CIs.",
  extent="46 + UAE records · SA_0000001822, SA_0000001409", url=A+"SA_0000001822?$filter=SpatialDim%20eq%20'BHS'%20and%20TimeDim%20eq%202018%20and%20Dim1%20eq%20'SEX_MLE'", fix="withdraw CIs"),
 dict(sev="DATA LOSS", title="Foodborne disease burden: hazard identity dropped",
  what="Up to 15 records share the same key (location, year, age, hazard group) with different values and no distinguishing field. The specific hazard dimension appears to have been dropped on export, so the WHO FERG estimates can't be attributed to a hazard.",
  extent="≈20,300 records · 14 FOODBORNE_* indicators", url=A+"FOODBORNE_DALY?$filter=SpatialDim%20eq%20'GLOBAL'%20and%20TimeDim%20eq%202000%20and%20Dim1%20eq%20'AGEGROUP_YEARSUNDER5'%20and%20Dim2%20eq%20'FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF'%20and%20Dim3%20eq%20'FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA'", fix="restore dimension"),
]
prec = []
for r in csv.DictReader(open(os.path.join(R, "verify/precision.csv"))):
    p = r["precision_true_over_true_plus_false"]
    prec.append(dict(check=r["check"], cls=r["cls"], flags=int(float(r["population_flags"] or 0)), n=r["n_sampled"],
                     prec=(f"{float(p):.2f}" if p not in ("", "nan") else "—")))
html = open(os.path.join(R, "site/index.html")).read()
html = html.replace("/*__CARDS__*/[]", json.dumps(cards)).replace("/*__PREC__*/[]", json.dumps(prec))
open(os.path.join(R, "docs/index.html"), "w").write(html)
open(os.path.join(R, "docs/.nojekyll"), "w").write("")
json.dump(cards, open(os.path.join(R, "docs/root_causes.json"), "w"), indent=1)
print("built", len(cards), "cards")
