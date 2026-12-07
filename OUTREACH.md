# OUTREACH log

Report: https://frostbyrne.github.io/gho-integrity-audit/ · Repo: https://github.com/Frostbyrne/gho-integrity-audit · Release v1.0.0 (snapshot + corrections)

## Discoverability (done 2026-12-07)
- Public repo with description and topics, a README that leads with the findings, Pages report, and release v1.0.0 with the data snapshot, checksum and corrections table.

## Ready to send — needs the user (not sent)

WHO's GHO has no public issue tracker. The canonical channel is the GHO team's contact address listed on https://www.who.int/data/gho (gho_info@who.int at the time of writing; please confirm on the page). This message would be sent from a personal account, so it is drafted here for review rather than sent automatically.

**To:** GHO team (address from who.int/data/gho)
**Subject:** Data errors in 12 GHO API indicators (YLD rates, alcohol trade units, SEAR HIV aggregates, …) — evidence and corrections attached

> Dear GHO team,
>
> We ran an independent, reproducible consistency audit of all 3,095 indicators in the GHO OData API (snapshot 2026-12-07) and found 12 issues. Each was re-checked against the live API and independently verified. The most consequential:
>
> 1. **GHE_YLDRATE:** in about 84% of cause-specific cells (2000, 2012), the YLD rate equals GHE_DALYRATE, while YLD = DALY − YLL with YLL > 0. The YLD counts (GHE_YLDNUM) agree with DALY − YLL, not with the published rate. Example: GLOBAL 2000 GHE001.
> 2. **SA_0000001676–1679 and 1684–1687** (alcohol production/trade, 1000s hl): NumericValue is 1000× too small whenever Value has a thousands comma ('210,831' → 210.831). 2,013 records.
> 3. **TOTENV_5/6/11/12, LEAD_1–4, SHS_1–3:** NumericValue holds a fraction (0.16) while Value and the indicator name are percentages (16). 472 records.
> 4. **HIV_ARTCOVERAGE / HIV_STATUSKNOWNART, SEAR aggregate:** 22% / 25% while every reporting member is 44–82% / 70–92% (2013–2025).
> 5. **Unit labels:** NUTWASTINGNUM / NUTSEVWASTINGNUM are labelled "(millions)" but the values are thousands. HEPB_HBSAG_CARRIER is labelled "per 100 000" but the values are counts in thousands.
> 6. **NCD_DTH_TOT:** the Value string shows the point estimate as the upper bound whenever the estimate is ≥ 10,000 (the High field is correct). 9,855 records.
>
> Also: GHE_DALYNUM ≠ YLL + YLD in 1,882 cells; FOODBORNE_* records with duplicate keys (a hazard dimension appears to be missing); NUTRITION_ANAEMIA_CHILDREN_NUM regional bounds missing a digit; SA_0000001822 2018 CIs that exclude the estimate; FINPROTECTION_CATA_TOT_10/25_POP urban/rural for CPV 2001 and YEM 1998.
>
> Full evidence with record IDs and API links: https://github.com/Frostbyrne/gho-integrity-audit/blob/main/verify/CONFIRMED.md
> Machine-readable corrections (published → corrected value, or withdraw): https://github.com/Frostbyrne/gho-integrity-audit/tree/main/corrections
>
> We'd be glad to be corrected if any of these is intended. Thank you for maintaining the GHO.

## Other venues (suggested, need a human account)
- **SDG custodian contacts:** for SDG 3.8.2 (FINPROTECTION) and the JME wasting unit label, the UN SDG metadata pages list WHO/UNICEF focal points.
- **UNAIDS / WHO HIV data team:** the SEAR aggregate (also published in World Health Statistics regional tables).
- **Our World in Data / World Bank:** no errors found in their copies, so nothing to report. The note that GHO often carries *older* vintages may interest them.

## Filed
- (none; no public tracker exists for GHO)
