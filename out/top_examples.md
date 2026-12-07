# Top examples per check

Five clearest flags per check (most severe class first, then largest violation relative to display precision; at most one example per indicator where possible). Non-archived indicators preferred. Snapshot: data/gho_all.parquet (2026-12-07).


## A1

No flags.


## A2

- **ERROR** `NUTRITION_ANAEMIA_CHILDREN_NUM` (Number of children aged 6-59 months with anaemia (thousands))  
  UNREGION 142, 1995, dims: SEX=SEX_BTSX  
  values: NumericValue=208474.199; Low=17688; High=24085; Value='208474 [17688-24085]'  
  evidence: NumericValue 208474.199 > High 24085 (tolerance 1 display unit = 1)  
  records: [6037121](https://ghoapi.azureedge.net/api/NUTRITION_ANAEMIA_CHILDREN_NUM?$filter=Id%20eq%206037121)

- **ERROR** `FOODBORNE_YLD_CASE` (Foodborne years lived with disability per case)  
  GLOBAL GLOBAL, 2009, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_TOX; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_LEA  
  values: NumericValue=-16.7; Low=-1.3; High=5.3; Value='-16.7 [-1.3 - 5.3]'  
  evidence: NumericValue -16.7 < Low -1.3 (tolerance 1 display unit = 0.1)  
  records: [230539](https://ghoapi.azureedge.net/api/FOODBORNE_YLD_CASE?$filter=Id%20eq%20230539)

- **ERROR** `SA_0000001822` (Alcohol, total per capita (15+) consumption (in litres of pure alcohol) with 95%CI)  
  COUNTRY BHS, 2018, dims: SEX=SEX_MLE  
  values: NumericValue=7.6; Low=21.7; High=27.4; Value='7.6 [21.7-27.4]'  
  evidence: NumericValue 7.6 < Low 21.7 (tolerance 1 display unit = 0.1)  
  records: [9155955](https://ghoapi.azureedge.net/api/SA_0000001822?$filter=Id%20eq%209155955)

- **ERROR** `FOODBORNE_YLL_CASE` (Foodborne years of life lost per case)  
  GLOBAL GLOBAL, 2009, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_TOX; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_LEA  
  values: NumericValue=19.8; Low=2.8; High=8.1; Value='19.8 [2.8 - 8.1]'  
  evidence: NumericValue 19.8 > High 8.1 (tolerance 1 display unit = 0.1)  
  records: [234037](https://ghoapi.azureedge.net/api/FOODBORNE_YLL_CASE?$filter=Id%20eq%20234037)

- **ERROR** `SA_0000001409` (Alcohol, abstainers lifetime (%), age-standardized)  
  COUNTRY ARE, 2007, dims: SEX=SEX_FMLE  
  values: NumericValue=91.2921585; Low=83.6927641; High=83.7480553; Value='91.3 [83.7 - 83.7]'  
  evidence: NumericValue 91.2921585 > High 83.7480553 (tolerance 1 display unit = 0.1)  
  records: [5320543](https://ghoapi.azureedge.net/api/SA_0000001409?$filter=Id%20eq%205320543)


## A3

- **ERROR** `FINPROTECTION_CATA_TOT_10_POP` (Population with household spending on health greater than 10% of total household budget (SDG 3.8.2, reported data) (%))  
  COUNTRY CPV, 2001, dims: RESIDENCEAREATYPE=RESIDENCEAREATYPE_URB  
  values: NumericValue=311.03; Value='311.03'  
  evidence: NumericValue 311.03 outside logical domain [0, 100] for unit class 'pct'  
  records: [8378412](https://ghoapi.azureedge.net/api/FINPROTECTION_CATA_TOT_10_POP?$filter=Id%20eq%208378412)

- **ERROR** `TB_rdst_num_prct` (The number of people with susceptibility test result for rifampicin among bacteriologically confirmed pulmonary TB patients expressed as percentage.)  
  COUNTRY NPL, 2017, dims: TB_TREATHISTORY=TB_TREATHISTORY_TB_TREATHISTORY_RETREATED  
  values: NumericValue=364.70588; Value='364.7'  
  evidence: NumericValue 364.70588 outside logical domain [0, 100] for unit class 'pct'  
  records: [1764931](https://ghoapi.azureedge.net/api/TB_rdst_num_prct?$filter=Id%20eq%201764931)

- **ERROR** `TB_conf_mdr_tx_pct` (Confirmed cases of MDR-TB started treatment for MDR-TB (%))  
  COUNTRY PAK, 2009, dims: -  
  values: NumericValue=751; Value='751'  
  evidence: NumericValue 751 outside logical domain [0, 100] for unit class 'pct'  
  records: [9452621](https://ghoapi.azureedge.net/api/TB_conf_mdr_tx_pct?$filter=Id%20eq%209452621)

- **ERROR** `TB_hiv_cpt_pct` (HIV-positive TB patients on CPT (co-trimoxazole preventive therapy) (%))  
  COUNTRY LKA, 2006, dims: -  
  values: NumericValue=500; Value='500'  
  evidence: NumericValue 500 outside logical domain [0, 100] for unit class 'pct'  
  records: [6447113](https://ghoapi.azureedge.net/api/TB_hiv_cpt_pct?$filter=Id%20eq%206447113)

- **ERROR** `FOODBORNE_DTH` (Foodborne deaths)  
  GLOBAL GLOBAL, 2021, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_TOX; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_LEA  
  values: Low=-52302.9; Value='466010.9 [-52302.9 - 1181106.1]'  
  evidence: Low -52302.9 outside logical domain [0, inf] for unit class 'nonneg'  
  post-hoc note: only an uncertainty bound is outside the domain; the point estimate is inside (interval-method artefact)  
  records: [211459](https://ghoapi.azureedge.net/api/FOODBORNE_DTH?$filter=Id%20eq%20211459)


## A4

- **ERROR** `NCD_DTH_TOT` (Total NCD Deaths)  
  COUNTRY CAF, 2022, dims: GHECAUSES=GHECAUSES_GHE060; SEX=SEX_FMLE  
  values: High=29618.5; Value='13 125 [5 027-13 125]'  
  evidence: Value displays 13125 ('13 125 [5 027-13 125]') but High = 29618.5  
  records: [1387584](https://ghoapi.azureedge.net/api/NCD_DTH_TOT?$filter=Id%20eq%201387584)

- **ERROR** `PHYSICALACTIVITY_ACTIVEENVIRONMENTS` (Physical activity active environments)  
  COUNTRY DZA, 2023, dims: ROADSAFETY_QUESTION=ROADSAFETY_QUESTION_WALKINGPROMOTION  
  values: NumericValue=-10; Value='No data'  
  evidence: Value displays a missing-data marker ('No data') but NumericValue = -10  
  records: [470750](https://ghoapi.azureedge.net/api/PHYSICALACTIVITY_ACTIVEENVIRONMENTS?$filter=Id%20eq%20470750)

- **ERROR** `LEAD_1` (Percentage of the children under 15 years with blood lead levels above 5ug/dl)  
  REGION WHO_LMI_SEAR, 2004, dims: -  
  values: NumericValue=0.74; Value='74'  
  evidence: Value displays 74 ('74') but NumericValue = 0.74; ratio NumericValue/display = 10^-2 (scaling signature)  
  records: [3933516](https://ghoapi.azureedge.net/api/LEAD_1?$filter=Id%20eq%203933516)

- **ERROR** `LEAD_2` (Percentage of the children under 15 years with blood lead levels above 10ug/dl)  
  REGION WHO_LMI_AFR, 2004, dims: -  
  values: NumericValue=0.12; Value='12'  
  evidence: Value displays 12 ('12') but NumericValue = 0.12; ratio NumericValue/display = 10^-2 (scaling signature)  
  records: [4854547](https://ghoapi.azureedge.net/api/LEAD_2?$filter=Id%20eq%204854547)

- **ERROR** `LEAD_3` (Percentage of the adults (15+ years) with blood lead levels above 5ug/dl)  
  REGION WHO_LMI_HIC, 2004, dims: -  
  values: NumericValue=0.06; Value='6'  
  evidence: Value displays 6 ('6') but NumericValue = 0.06; ratio NumericValue/display = 10^-2 (scaling signature)  
  records: [6637925](https://ghoapi.azureedge.net/api/LEAD_3?$filter=Id%20eq%206637925)


## B1

- **ERROR** `FOODBORNE_DALY` (Foodborne disability-adjusted life years)  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_YEARSUNDER5; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA  
  values: Id 204703: Value='596218.0 [377775.8 - 865767.4]' NumericValue=596218; Id 204704: Value='183.0 [56.7 - 406.4]' NumericValue=183; Id 204705: Value='13529.1 [2171.8 - 56973.6]' NumericValue=13529.1; Id 204706: Value='1827.6 [409.5 - 5248.9]' NumericValue=1827.6; Id 204707: Value='681.3 [127.6 - 1926.9]' NumericValue=681.3; Id 204708: Value='6559.8 [2105.6 - 15592.9]' NumericValue=6559.8; Id 204709:   
  evidence: 15 records share the full key (indicator, location, year, Dim1-3, DataSourceDim) with 15 different values  
  records: [204703](https://ghoapi.azureedge.net/api/FOODBORNE_DALY?$filter=Id%20eq%20204703) [204704](https://ghoapi.azureedge.net/api/FOODBORNE_DALY?$filter=Id%20eq%20204704) [204705](https://ghoapi.azureedge.net/api/FOODBORNE_DALY?$filter=Id%20eq%20204705) [204706](https://ghoapi.azureedge.net/api/FOODBORNE_DALY?$filter=Id%20eq%20204706) (+11 more)

- **ERROR** `FOODBORNE_DALY_100k` (Foodborne disability-adjusted life years per 100 000)  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA  
  values: Id 236079: Value='5.0 [3.2 - 7.1]' NumericValue=5; Id 236080: Value='11.6 [8.0 - 16.9]' NumericValue=11.6; Id 236081: Value='3.1 [0.5 - 13.2]' NumericValue=3.1; Id 236082: Value='20.5 [4.6 - 58.2]' NumericValue=20.5; Id 236083: Value='3.2 [0.6 - 9.2]' NumericValue=3.2; Id 236084: Value='1.7 [0.6 - 4.1]' NumericValue=1.7; Id 236085: Value='90.9 [56.9 - 182.8]' NumericValue=90.9; Id 236086: Value='0  
  evidence: 15 records share the full key (indicator, location, year, Dim1-3, DataSourceDim) with 13 different values  
  records: [236079](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_100k?$filter=Id%20eq%20236079) [236080](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_100k?$filter=Id%20eq%20236080) [236081](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_100k?$filter=Id%20eq%20236081) [236082](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_100k?$filter=Id%20eq%20236082) (+11 more)

- **ERROR** `FOODBORNE_DALY_CASE` (Foodborne disability-adjusted life years per case)  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IBA  
  values: Id 222079: Value='0.0 [0.0 - 0.1]' NumericValue=0; Id 222080: Value='2.2 [1.2 - 4.0]' NumericValue=2.2; Id 222081: Value='7.4 [6.2 - 8.7]' NumericValue=7.4; Id 222082: Value='6.4 [5.7 - 6.9]' NumericValue=6.4; Id 222083: Value='6.8 [4.4 - 10.0]' NumericValue=6.8; Id 222084: Value='0.8 [0.4 - 1.3]' NumericValue=0.8; Id 222085: Value='0.4 [0.2 - 0.9]' NumericValue=0.4  
  evidence: 7 records share the full key (indicator, location, year, Dim1-3, DataSourceDim) with 7 different values  
  records: [222079](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_CASE?$filter=Id%20eq%20222079) [222080](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_CASE?$filter=Id%20eq%20222080) [222081](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_CASE?$filter=Id%20eq%20222081) [222082](https://ghoapi.azureedge.net/api/FOODBORNE_DALY_CASE?$filter=Id%20eq%20222082) (+3 more)

- **ERROR** `FOODBORNE_DTH` (Foodborne deaths)  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA  
  values: Id 208095: Value='1265.9 [580.5 - 2277.5]' NumericValue=1265.9; Id 208096: Value='7096.0 [6331.6 - 7769.7]' NumericValue=7096; Id 208097: Value='2026.0 [376.2 - 8849.5]' NumericValue=2026; Id 208098: Value='0.0 [0.0 - 0.0]' NumericValue=0; Id 208099: Value='0.0 [0.0 - 0.0]' NumericValue=0; Id 208100: Value='1214.6 [359.2 - 3106.8]' NumericValue=1214.6; Id 208101: Value='22690.5 [18494.6 - 29686.5]  
  evidence: 15 records share the full key (indicator, location, year, Dim1-3, DataSourceDim) with 11 different values  
  records: [208095](https://ghoapi.azureedge.net/api/FOODBORNE_DTH?$filter=Id%20eq%20208095) [208096](https://ghoapi.azureedge.net/api/FOODBORNE_DTH?$filter=Id%20eq%20208096) [208097](https://ghoapi.azureedge.net/api/FOODBORNE_DTH?$filter=Id%20eq%20208097) [208098](https://ghoapi.azureedge.net/api/FOODBORNE_DTH?$filter=Id%20eq%20208098) (+11 more)

- **ERROR** `FOODBORNE_DTH_100K` (Foodborne deaths per 100 000)  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_YEARS05PLUS; FOODBORNE_HAZARD1=FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF; FOODBORNE_HAZARD2=FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IBA  
  values: Id 239569: Value='0.0 [0.0 - 0.0]' NumericValue=0; Id 239570: Value='4.3 [2.0 - 9.2]' NumericValue=4.3; Id 239571: Value='0.0 [0.0 - 0.1]' NumericValue=0; Id 239572: Value='0.4 [0.2 - 0.7]' NumericValue=0.4; Id 239573: Value='3.0 [1.0 - 7.8]' NumericValue=3; Id 239574: Value='0.7 [0.2 - 1.6]' NumericValue=0.7; Id 239575: Value='0.1 [0.0 - 0.4]' NumericValue=0.1  
  evidence: 7 records share the full key (indicator, location, year, Dim1-3, DataSourceDim) with 6 different values  
  records: [239569](https://ghoapi.azureedge.net/api/FOODBORNE_DTH_100K?$filter=Id%20eq%20239569) [239570](https://ghoapi.azureedge.net/api/FOODBORNE_DTH_100K?$filter=Id%20eq%20239570) [239571](https://ghoapi.azureedge.net/api/FOODBORNE_DTH_100K?$filter=Id%20eq%20239571) [239572](https://ghoapi.azureedge.net/api/FOODBORNE_DTH_100K?$filter=Id%20eq%20239572) (+3 more)


## B2

- **ERROR** `GHE_YLDRATE` (Years of healthy life lost due to disability (YLDs) (per 100 000 population))  
  MGHEREG WBINC_LOINC, 2012, dims: AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE002  
  values: both=18112.4707 ('18,112.5'); male=1582.19995 ('1,582.2'); female=1452.5 ('1,452.5')  
  evidence: Both-sexes value 18112.4707 lies outside [min, max] of male 1582.19995 and female 1452.5 by 16530.27075 (tolerance 0.1)  
  records: [2635389](https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=Id%20eq%202635389) [8623420](https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=Id%20eq%208623420) [4088818](https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=Id%20eq%204088818)

- **ERROR** `WHS4_106` (Care-seeking for children with symptoms of acute respiratory infection (%))  
  COUNTRY BOL, 2008, dims: -  
  values: both=59.8 ('59.8'); male=50.1 ('50.1'); female=51.7 ('51.7')  
  evidence: Both-sexes value 59.8 lies outside [min, max] of male 50.1 and female 51.7 by 8.1 (tolerance 0.1)  
  records: [2055197](https://ghoapi.azureedge.net/api/WHS4_106?$filter=Id%20eq%202055197) [8267496](https://ghoapi.azureedge.net/api/WHS4_106?$filter=Id%20eq%208267496) [5937604](https://ghoapi.azureedge.net/api/WHS4_106?$filter=Id%20eq%205937604)

- **ERROR** `SA_0000001473` (Alcohol-related disease mortality, per 100,000 (15+ years))  
  COUNTRY SWE, 2001, dims: -  
  values: both=13.7 ('13.7'); male=8.6 ('8.6'); female=3.7 ('3.7')  
  evidence: Both-sexes value 13.7 lies outside [min, max] of male 8.6 and female 3.7 by 5.1 (tolerance 0.1)  
  records: [8777269](https://ghoapi.azureedge.net/api/SA_0000001473?$filter=Id%20eq%208777269) [1864514](https://ghoapi.azureedge.net/api/SA_0000001473?$filter=Id%20eq%201864514) [7971084](https://ghoapi.azureedge.net/api/SA_0000001473?$filter=Id%20eq%207971084)

- **ERROR** `TOBACCO_MPOWER_M3_PREVALENCE` (Tobacco Monitor: school-based national surveys, tobacco use, tobacco smoking, and cigarette smoking, prevalence)  
  COUNTRY GBR, 2024, dims: TOBACCO_INDICATOR=TOBACCO_INDICATOR_Yth_curr_cig_smoking  
  values: both=3.31 ('3.31'); male=2.67 ('2.67'); female=2.81 ('2.81')  
  evidence: Both-sexes value 3.31 lies outside [min, max] of male 2.67 and female 2.81 by 0.5 (tolerance 0.01)  
  records: [5915376](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_M3_PREVALENCE?$filter=Id%20eq%205915376) [4957097](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_M3_PREVALENCE?$filter=Id%20eq%204957097) [3805550](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_M3_PREVALENCE?$filter=Id%20eq%203805550)

- **ERROR** `SE_PRE_PARTN` (Participation rate in organized learning (one year before the official primary entry age) (%))  
  COUNTRY GRC, 2014, dims: -  
  values: both=92.0981 ('92.1'); male=87.6487 ('87.6'); female=88.10694 ('88.1')  
  evidence: Both-sexes value 92.0981 lies outside [min, max] of male 87.6487 and female 88.10694 by 3.99116 (tolerance 0.1)  
  records: [2932327](https://ghoapi.azureedge.net/api/SE_PRE_PARTN?$filter=Id%20eq%202932327) [2759057](https://ghoapi.azureedge.net/api/SE_PRE_PARTN?$filter=Id%20eq%202759057) [3421640](https://ghoapi.azureedge.net/api/SE_PRE_PARTN?$filter=Id%20eq%203421640)


## B3

- **LIKELY ERROR** `GHE_DALYNUM` (Disability-adjusted life years (DALYs))  
  MGHEREG MDG_LAC, 2000, dims: AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE049  
  values: both=8447053 ('8,447,053'); male=8382573 ('8,382,573'); female=6156530 ('6,156,530')  
  evidence: Both-sexes count 8447053 != male + female = 14539103 (difference -6092050, -72.1204188%; threshold 42235.265). Caveat: sexes may be modelled separately  
  records: [6413232](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%206413232) [7048613](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%207048613) [29530](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%2029530)

- **LIKELY ERROR** `M_Est_cig_curr_users` (Number of current cigarette smokers, estimate)  
  COUNTRY TUV, 2005, dims: -  
  values: both=2000 ('2000'); male=2000 ('2000'); female=1000 ('1000')  
  evidence: Both-sexes count 2000 != male + female = 3000 (difference -1000, -50%; threshold 10). Caveat: sexes may be modelled separately  
  records: [8730197](https://ghoapi.azureedge.net/api/M_Est_cig_curr_users?$filter=Id%20eq%208730197) [8546903](https://ghoapi.azureedge.net/api/M_Est_cig_curr_users?$filter=Id%20eq%208546903) [7102702](https://ghoapi.azureedge.net/api/M_Est_cig_curr_users?$filter=Id%20eq%207102702)

- **LIKELY ERROR** `M_Est_smk_curr_users` (Number of current tobacco smokers, estimate)  
  COUNTRY TUV, 2024, dims: -  
  values: both=2000 ('2000'); male=2000 ('2000'); female=1000 ('1000')  
  evidence: Both-sexes count 2000 != male + female = 3000 (difference -1000, -50%; threshold 10). Caveat: sexes may be modelled separately  
  records: [8068176](https://ghoapi.azureedge.net/api/M_Est_smk_curr_users?$filter=Id%20eq%208068176) [2562488](https://ghoapi.azureedge.net/api/M_Est_smk_curr_users?$filter=Id%20eq%202562488) [8240325](https://ghoapi.azureedge.net/api/M_Est_smk_curr_users?$filter=Id%20eq%208240325)

- **LIKELY ERROR** `M_Est_tob_curr_users` (Number of current of tobacco users, estimate)  
  COUNTRY TUV, 2020, dims: -  
  values: both=2000 ('2000'); male=2000 ('2000'); female=1000 ('1000')  
  evidence: Both-sexes count 2000 != male + female = 3000 (difference -1000, -50%; threshold 10). Caveat: sexes may be modelled separately  
  records: [8480208](https://ghoapi.azureedge.net/api/M_Est_tob_curr_users?$filter=Id%20eq%208480208) [8291898](https://ghoapi.azureedge.net/api/M_Est_tob_curr_users?$filter=Id%20eq%208291898) [7200522](https://ghoapi.azureedge.net/api/M_Est_tob_curr_users?$filter=Id%20eq%207200522)

- **LIKELY ERROR** `GHE_DALYNUM` (Disability-adjusted life years (DALYs))  
  MGHEREG REG7_WPR, 2012, dims: AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE011  
  values: both=3673432 ('3,673,432'); male=1975136 ('1,975,136'); female=3982508 ('3,982,508')  
  evidence: Both-sexes count 3673432 != male + female = 5957644 (difference -2284212, -62.18195954%; threshold 18367.16). Caveat: sexes may be modelled separately  
  records: [2519074](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%202519074) [2677480](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%202677480) [7854191](https://ghoapi.azureedge.net/api/GHE_DALYNUM?$filter=Id%20eq%207854191)


## B4

- **ERROR** `GHE_YLLNUM` (Years of life lost from mortality (YLLs))  
  GLOBAL GLOBAL, 2000, dims: AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE001; SEX=SEX_BTSX  
  values: subset GHE_YLLNUM=1125353216 ('1,125,353,233'); superset GHE_DALYNUM=925727936 ('925,727,919')  
  evidence: YLLs (1125353216) exceeds DALYs (925727936) by 199625280 (tolerance 1); rule: DALY = YLL + YLD with YLL>=0 and YLD>=0  
  records: [3841270](https://ghoapi.azureedge.net/api/GHE_YLLNUM?$filter=Id%20eq%203841270) [4592826](https://ghoapi.azureedge.net/api/GHE_YLLNUM?$filter=Id%20eq%204592826)

- **ERROR** `GHE_YLDRATE` (Years of healthy life lost due to disability (YLDs) (per 100 000 population))  
  MGHEREG MDG_CCA, 2012, dims: AGEGROUP=AGEGROUP_YEARS70+; GHECAUSES=GHECAUSES_GHE110; SEX=SEX_MLE  
  values: subset GHE_YLDRATE=108010.7969 ('108,010.8'); superset GHE_YLDRATE=26496.30078 ('26,496.3')  
  evidence: YLD rate for one cause (108010.7969) exceeds YLD rate all causes (26496.30078) by 81514.4961 (tolerance 0.1); rule: any single cause <= all causes (same denominator)  
  records: [7199373](https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=Id%20eq%207199373) [7659589](https://ghoapi.azureedge.net/api/GHE_YLDRATE?$filter=Id%20eq%207659589)

- **ERROR** `GHE_YLDNUM` (Years of healthy life lost due to disability (YLDs))  
  MGHEREG WBDCP_SSA, 2012, dims: AGEGROUP=AGEGROUP_AGEAll; GHECAUSES=GHECAUSES_GHE138; SEX=SEX_FMLE  
  values: subset GHE_YLDNUM=2484515 ('2,484,515.0'); superset GHE_DALYNUM=1817187 ('1,817,187')  
  evidence: YLDs (2484515) exceeds DALYs (1817187) by 667328 (tolerance 1); rule: DALY = YLL + YLD with YLL>=0 and YLD>=0  
  records: [6821717](https://ghoapi.azureedge.net/api/GHE_YLDNUM?$filter=Id%20eq%206821717) [9490504](https://ghoapi.azureedge.net/api/GHE_YLDNUM?$filter=Id%20eq%209490504)

- **ERROR** `M_Est_smk_curr_users` (Number of current tobacco smokers, estimate)  
  COUNTRY SYC, 2030, dims: SEX=SEX_FMLE  
  values: subset M_Est_smk_curr_users=2000 ('2000'); superset M_Est_tob_curr_users=1000 ('1000')  
  evidence: number of current tobacco smokers (2000) exceeds number of current tobacco users (1000) by 1000 (tolerance 1); rule: tobacco smokers are a subset of tobacco users  
  records: [2255845](https://ghoapi.azureedge.net/api/M_Est_smk_curr_users?$filter=Id%20eq%202255845) [2302267](https://ghoapi.azureedge.net/api/M_Est_smk_curr_users?$filter=Id%20eq%202302267)

- **ERROR** `M_Est_cig_curr_std` (Estimate of current cigarette smoking prevalence (%) (age-standardized))  
  COUNTRY SRB, 2030, dims: SEX=SEX_MLE  
  values: subset M_Est_cig_curr_std=65.7 ('65.7 [49.8-81.6]'); superset M_Est_smk_curr_std=37.4 ('37.4 [26.5-48.4]')  
  evidence: current cigarette smoking % (age-std) (65.7) exceeds current tobacco smoking % (age-std) (37.4) by 28.3 (tolerance 0.1); rule: subset with same standard population  
  records: [7955444](https://ghoapi.azureedge.net/api/M_Est_cig_curr_std?$filter=Id%20eq%207955444) [6106669](https://ghoapi.azureedge.net/api/M_Est_cig_curr_std?$filter=Id%20eq%206106669)


## B5

- **ERROR** `NUTSEVWASTINGNUM` (Severe wasted numbers among children under 5 years of age (millions), model-based estimates)  
  UNREGION 18, 1990, dims: -  
  values: subset NUTSEVWASTINGNUM=562.8 ('562.8 [199.2-1442.4]'); superset NUTWASTINGNUM=376.3 ('376.3 [230.7-605.1]')  
  evidence: severe wasting numbers (millions) (562.8) exceeds wasting numbers (millions) (376.3) by 186.5 (tolerance 0.1); rule: severe wasting (WHZ<-3SD) is a subset of wasting (WHZ<-2SD)  
  records: [1150695](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201150695) [1003698](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201003698)

- **ERROR** `FINPROTECTION_CATA_TOT_25_POP` (Population with household spending on health greater than 25% of total household budget (SDG 3.8.2, reported data) (%))  
  COUNTRY YEM, 1998, dims: RESIDENCEAREATYPE=RESIDENCEAREATYPE_RUR  
  values: subset FINPROTECTION_CATA_TOT_25_POP=1.46 ('1.46'); superset FINPROTECTION_CATA_TOT_10_POP=0.06 ('0.06')  
  evidence: health spending >25% of budget (% reported) (1.46) exceeds health spending >10% of budget (% reported) (0.06) by 1.4 (tolerance 0.01); rule: >25% of budget is a subset of >10% of budget  
  records: [8535130](https://ghoapi.azureedge.net/api/FINPROTECTION_CATA_TOT_25_POP?$filter=Id%20eq%208535130) [6566165](https://ghoapi.azureedge.net/api/FINPROTECTION_CATA_TOT_25_POP?$filter=Id%20eq%206566165)

- **ERROR** `NUTSEVWASTINGPREV` (Severe wasted prevalence among children under 5 years of age (%), model-based estimates)  
  UNREGION 18, 1990, dims: -  
  values: subset NUTSEVWASTINGPREV=8.4 ('8.4 [3.0-21.6]'); superset NUTWASTINGPREV=5.6 ('5.6 [3.4-9.0]')  
  evidence: severe wasting % (model) (8.4) exceeds wasting % (model) (5.6) by 2.8 (tolerance 0.1); rule: severe wasting (WHZ<-3SD) is a subset of wasting (WHZ<-2SD)  
  records: [1153047](https://ghoapi.azureedge.net/api/NUTSEVWASTINGPREV?$filter=Id%20eq%201153047) [1005591](https://ghoapi.azureedge.net/api/NUTSEVWASTINGPREV?$filter=Id%20eq%201005591)

- **ERROR** `NUTSEVWASTINGNUM` (Severe wasted numbers among children under 5 years of age (millions), model-based estimates)  
  UNREGION 18, 1991, dims: -  
  values: subset NUTSEVWASTINGNUM=513.8 ('513.8 [187.2-1295.6]'); superset NUTWASTINGNUM=366.5 ('366.5 [227.6-582.6]')  
  evidence: severe wasting numbers (millions) (513.8) exceeds wasting numbers (millions) (366.5) by 147.3 (tolerance 0.1); rule: severe wasting (WHZ<-3SD) is a subset of wasting (WHZ<-2SD)  
  records: [1150735](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201150735) [1003738](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201003738)

- **ERROR** `NUTSEVWASTINGNUM` (Severe wasted numbers among children under 5 years of age (millions), model-based estimates)  
  UNREGION 18, 1992, dims: -  
  values: subset NUTSEVWASTINGNUM=468.5 ('468.5 [175.8-1160.0]'); superset NUTWASTINGNUM=356.7 ('356.7 [224.2-560.6]')  
  evidence: severe wasting numbers (millions) (468.5) exceeds wasting numbers (millions) (356.7) by 111.8 (tolerance 0.1); rule: severe wasting (WHZ<-3SD) is a subset of wasting (WHZ<-2SD)  
  records: [1150775](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201150775) [1003778](https://ghoapi.azureedge.net/api/NUTSEVWASTINGNUM?$filter=Id%20eq%201003778)


## B6

- **ANOMALY** `HIV_STATUSKNOWNART` (Percentage of people living with HIV who know their status receiving antiretroviral therapy)  
  REGION SEAR, 2025, dims: -  
  values: aggregate=25 ('25 [18 - 31]'); member min=70 (BGD, Id 616409); member max=92 (THA, Id 616424)  
  evidence: SEAR value 25 lies outside the range of its 8/8 reporting members (100%) [70, 92] by 45  
  records: [616529](https://ghoapi.azureedge.net/api/HIV_STATUSKNOWNART?$filter=Id%20eq%20616529)

- **ANOMALY** `HIV_ARTCOVERAGE` (Estimated antiretroviral therapy coverage among people living with HIV (%))  
  REGION SEAR, 2025, dims: -  
  values: aggregate=22 ('22 [16 - 27]'); member min=44 (BGD, Id 609501); member max=82 (THA, Id 609518)  
  evidence: SEAR value 22 lies outside the range of its 9/9 reporting members (100%) [44, 82] by 22  
  records: [609631](https://ghoapi.azureedge.net/api/HIV_ARTCOVERAGE?$filter=Id%20eq%20609631)

- **ANOMALY** `TB_1` (Tuberculosis treatment coverage (%))  
  REGION SEAR, 2022, dims: -  
  values: aggregate=76 ('76 [68-86]'); member min=51 (MMR, Id 1677102); member max=70 (THA, Id 1678465)  
  evidence: SEAR value 76 lies outside the range of its 8/8 reporting members (100%) [51, 70] by 6  
  records: [1677992](https://ghoapi.azureedge.net/api/TB_1?$filter=Id%20eq%201677992)

- **ANOMALY** `PHE_HHAIR_PROP_POP_CATEGORY_FUELS` (Proportion of population with primary reliance on fuels and technologies for cooking, by fuel type (%))  
  REGION SEAR, 2005, dims: HOUSEHOLDCOOKINGFUEL=HOUSEHOLDCOOKINGFUEL_FUEL_KEROSENE; RESIDENCEAREATYPE=RESIDENCEAREATYPE_URB  
  values: aggregate=16.97 ('16.97 [12.09 - 22.22]'); member min=0 (THA, Id 4957); member max=12.9 (NPL, Id 5176331)  
  evidence: SEAR value 16.97 lies outside the range of its 10/10 reporting members (100%) [0, 12.9] by 4.07  
  records: [8649165](https://ghoapi.azureedge.net/api/PHE_HHAIR_PROP_POP_CATEGORY_FUELS?$filter=Id%20eq%208649165)

- **ANOMALY** `WSH_WATER_SAFELY_MANAGED` (Population using safely managed drinking-water services (%))  
  REGION SEAR, 2019, dims: RESIDENCEAREATYPE=RESIDENCEAREATYPE_TOTL  
  values: aggregate=70.52608781 ('71'); member min=19.2988925 (NPL, Id 2357704); member max=67.93336671 (IND, Id 2656449)  
  evidence: SEAR value 70.52608781 lies outside the range of its 7/7 reporting members (100%) [19.2988925, 67.93336671] by 2.592721095  
  records: [6156105](https://ghoapi.azureedge.net/api/WSH_WATER_SAFELY_MANAGED?$filter=Id%20eq%206156105)


## C1

- **LIKELY ERROR** `CHILDMORT10TO19` (Adolescent mortality rate (per 1 000 age specific cohort))  
  COUNTRY RWA, 1994, dims: AGEGROUP=AGEGROUP_YEARS15-19; SEX=SEX_BTSX  
  values: 1993=37.92357; 1994=383.02378 ('383.02 [310.79-469.96]'); 1995=41.3246  
  evidence: value in 1994 is 10.09988722x the previous year and 9.268662734x the next year (~10^1 within 15%), then reverts; outside indicator's typical range [0.3952159, 35.7090855] (q0.5-q99.5)  
  records: [3784537](https://ghoapi.azureedge.net/api/CHILDMORT10TO19?$filter=Id%20eq%203784537) [6764291](https://ghoapi.azureedge.net/api/CHILDMORT10TO19?$filter=Id%20eq%206764291) [7634549](https://ghoapi.azureedge.net/api/CHILDMORT10TO19?$filter=Id%20eq%207634549)

- **LIKELY ERROR** `GHED_EXT_pc_US_SHA2011` (External health expenditure (EXT) per capita in US$)  
  COUNTRY NIU, 2006, dims: -  
  values: 2005=255.8430595; 2006=2749.247572 ('2749.25'); 2007=284.8165202  
  evidence: value in 2006 is 10.74583605x the previous year and 9.652697006x the next year (~10^1 within 15%), then reverts; outside indicator's typical range [0, 393.1958386] (q0.5-q99.5)  
  records: [5458647](https://ghoapi.azureedge.net/api/GHED_EXT_pc_US_SHA2011?$filter=Id%20eq%205458647) [4670863](https://ghoapi.azureedge.net/api/GHED_EXT_pc_US_SHA2011?$filter=Id%20eq%204670863) [7241226](https://ghoapi.azureedge.net/api/GHED_EXT_pc_US_SHA2011?$filter=Id%20eq%207241226)

- **LIKELY ERROR** `LIFE_0000000033` (nLx - person-years lived between ages x and x+n)  
  COUNTRY HTI, 2010, dims: AGEGROUP=AGEGROUP_YEARS85PLUS; SEX=SEX_FMLE  
  values: 2009=37173.85428; 2010=4196.459906 ('4196.45991'); 2011=38132.38104  
  evidence: value in 2010 is 0.112887404x the previous year and 0.1100497738x the next year (~10^-1 within 15%), then reverts; outside indicator's typical range [28225.41494, 498161.5723] (q0.5-q99.5)  
  records: [8759752](https://ghoapi.azureedge.net/api/LIFE_0000000033?$filter=Id%20eq%208759752) [2305272](https://ghoapi.azureedge.net/api/LIFE_0000000033?$filter=Id%20eq%202305272) [2864102](https://ghoapi.azureedge.net/api/LIFE_0000000033?$filter=Id%20eq%202864102)

- **LIKELY ERROR** `LIFE_0000000034` (Tx - person-years lived above age x)  
  COUNTRY HTI, 2010, dims: AGEGROUP=AGEGROUP_YEARS85PLUS; SEX=SEX_FMLE  
  values: 2009=37173.85428; 2010=4196.459906 ('4196.45991'); 2011=38132.38104  
  evidence: value in 2010 is 0.112887404x the previous year and 0.1100497738x the next year (~10^-1 within 15%), then reverts; outside indicator's typical range [29237.75422, 8185243.197] (q0.5-q99.5)  
  records: [7043543](https://ghoapi.azureedge.net/api/LIFE_0000000034?$filter=Id%20eq%207043543) [7948602](https://ghoapi.azureedge.net/api/LIFE_0000000034?$filter=Id%20eq%207948602) [2966489](https://ghoapi.azureedge.net/api/LIFE_0000000034?$filter=Id%20eq%202966489)

- **ANOMALY** `MALARIA_RDT_TEST` (Number of malaria suspects examined by rapid diagnostic test (RDT))  
  COUNTRY ECU, 2021, dims: -  
  values: 2020=383; 2021=35294 ('35 294'); 2022=316  
  evidence: value in 2021 is 92.15143603x the previous year and 111.6898734x the next year (~10^2 within 15%), then reverts  
  records: [2087972](https://ghoapi.azureedge.net/api/MALARIA_RDT_TEST?$filter=Id%20eq%202087972) [7989097](https://ghoapi.azureedge.net/api/MALARIA_RDT_TEST?$filter=Id%20eq%207989097) [3090015](https://ghoapi.azureedge.net/api/MALARIA_RDT_TEST?$filter=Id%20eq%203090015)


## C2

- **ANOMALY** `TAXBEV_VATSALES` (Value-added/sales tax on beverages (%))  
  COUNTRY ATG,CZE,DMA,ETH,GIN,GMB,GRD,HND,JAM,MUS,NAM,NIC,NOR,NZL,SAU,SLE,SWZ,SYC,UZB,VUT,, 2022, dims: BEVERAGE=BEVERAGE_BEV_SUGAR_CARBONATED; BEVERAGETYPE=BEVERAGETYPE_NONALCOHOLIC  
  values: value '13.04' x 23 countries  
  evidence: 23 of 135 country records report the identical value 13.04 (4 significant digits) in 2022; only 23 within +-10 display units; chance probability (Bonferroni over 217 cells) 9.5e-51  
  records: [3108926](https://ghoapi.azureedge.net/api/TAXBEV_VATSALES?$filter=Id%20eq%203108926) [6747178](https://ghoapi.azureedge.net/api/TAXBEV_VATSALES?$filter=Id%20eq%206747178) [4450925](https://ghoapi.azureedge.net/api/TAXBEV_VATSALES?$filter=Id%20eq%204450925) [7542101](https://ghoapi.azureedge.net/api/TAXBEV_VATSALES?$filter=Id%20eq%207542101) (+19 more)

- **ANOMALY** `R_VAT` (Taxes as a % of price: value added tax)  
  COUNTRY ATG,DMA,ETH,FJI,GMB,GRD,JAM,LKA,LSO,MUS,NAM,NIC,NZL,PAN,SAU,SWZ,SYC,TKM,UZB,WSM,, 2022, dims: TOBACCO_NICOTINE_PRODUCT=TOBACCO_NICOTINE_PRODUCT_CIGARETTE_MOSTSOLD  
  values: value '13.04' x 22 countries  
  evidence: 22 of 185 country records report the identical value 13.04 (4 significant digits) in 2022; only 22 within +-10 display units; chance probability (Bonferroni over 533 cells) 1.1e-47  
  records: [8748614](https://ghoapi.azureedge.net/api/R_VAT?$filter=Id%20eq%208748614) [9407135](https://ghoapi.azureedge.net/api/R_VAT?$filter=Id%20eq%209407135) [2637562](https://ghoapi.azureedge.net/api/R_VAT?$filter=Id%20eq%202637562) [4371158](https://ghoapi.azureedge.net/api/R_VAT?$filter=Id%20eq%204371158) (+18 more)

- **ANOMALY** `TOBACCO_MPOWER_R_TAX` (Tobacco Raise taxes: National taxes for tobacco and nicotine products)  
  COUNTRY ATG,DMA,ETH,FJI,GMB,GRD,JAM,LKA,LSO,MUS,NAM,NZL,PAN,SAU,SWZ,SYC,TKM,UZB,WSM,ZAF,, 2022, dims: TOBACCO_INDICATOR=TOBACCO_INDICATOR_TAX_VALUEADDED; TOBACCO_NICOTINE_PRODUCT=TOBACCO_NICOTINE_PRODUCT_CIGARETTE_MOSTSOLD  
  values: value '13.04' x 21 countries  
  evidence: 21 of 184 country records report the identical value 13.04 (4 significant digits) in 2022; only 21 within +-10 display units; chance probability (Bonferroni over 6283 cells) 5.6e-44  
  records: [7946025](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_TAX?$filter=Id%20eq%207946025) [8159075](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_TAX?$filter=Id%20eq%208159075) [8163905](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_TAX?$filter=Id%20eq%208163905) [8446975](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_TAX?$filter=Id%20eq%208446975) (+17 more)

- **ANOMALY** `TAXBEV_TOTALTAXES` (Total taxes on beverages (%))  
  COUNTRY CZE,GIN,GRD,NAM,NZL,SWZ,UZB,ZWE, 2022, dims: BEVERAGE=BEVERAGE_BEV_SUGAR_CARBONATED; BEVERAGETYPE=BEVERAGETYPE_NONALCOHOLIC  
  values: value '13.04' x 8 countries  
  evidence: 8 of 135 country records report the identical value 13.04 (4 significant digits) in 2022; only 8 within +-10 display units; chance probability (Bonferroni over 753 cells) 7e-13  
  records: [9002393](https://ghoapi.azureedge.net/api/TAXBEV_TOTALTAXES?$filter=Id%20eq%209002393) [6360137](https://ghoapi.azureedge.net/api/TAXBEV_TOTALTAXES?$filter=Id%20eq%206360137) [2329189](https://ghoapi.azureedge.net/api/TAXBEV_TOTALTAXES?$filter=Id%20eq%202329189) [8757014](https://ghoapi.azureedge.net/api/TAXBEV_TOTALTAXES?$filter=Id%20eq%208757014) (+4 more)

- **ANOMALY** `TOBACCO_MPOWER_R_PRICE` (Tobacco Raise taxes: Retail price for tobacco and nicotine products)  
  COUNTRY CIV,CMR,COG,GNQ,NER,SEN,TCD,TGO, 2024, dims: TOBACCO_INDICATOR=TOBACCO_INDICATOR_PRICE_IN_USD; TOBACCO_NICOTINE_PRODUCT=TOBACCO_NICOTINE_PRODUCT_CIGARETTE_PREMIUM  
  values: value '1.65' x 8 countries  
  evidence: 8 of 164 country records report the identical value 1.65 (3 significant digits) in 2024; only 9 within +-10 display units; chance probability (Bonferroni over 4461 cells) 4.1e-12  
  records: [1839989](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_PRICE?$filter=Id%20eq%201839989) [2965638](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_PRICE?$filter=Id%20eq%202965638) [4756698](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_PRICE?$filter=Id%20eq%204756698) [5332479](https://ghoapi.azureedge.net/api/TOBACCO_MPOWER_R_PRICE?$filter=Id%20eq%205332479) (+4 more)
