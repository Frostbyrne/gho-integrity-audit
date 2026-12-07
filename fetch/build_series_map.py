#!/usr/bin/env python3
"""Build data/series_map.csv: republished series -> candidate GHO IndicatorCode.

Method
  1. CURATED: hand-checked equivalences (code + definition + unit read against the
     GHO indicator list in data/raw/gho_indicator_list.json.gz). confidence = high | medium.
     WDI sex/residence variants (.FE/.MA/.RU/.UR) inherit the base code's mapping,
     noted as needing a GHO dimension filter (SEX_* / RESIDENCEAREATYPE_*).
  2. FUZZY: everything else gets a token-overlap best guess in `fuzzy_suggestion`
     only; gho_indicator_code is left BLANK (confidence blank) -- not trusted.
Every curated code is validated against the GHO list; misses are reported and dropped.

Inputs: data/{wdi,sdg,owid}.parquet, data/raw/gho_indicator_list.json.gz
        (the list is fetched once from https://ghoapi.azureedge.net/api/Indicator if absent)
"""
from __future__ import annotations

import csv
import re
import sys

import pyarrow.parquet as pq

from _common import DATA, RAW, get, read_gz_json, session, write_gz

GHO_LIST = RAW / "gho_indicator_list.json.gz"

# (code, confidence, note). Notes flag unit/definition/producer differences.
WDI = {
    "SH.IMM.IDPT": ("WHS4_100", "high", "WUENIC DTP3"),
    "SH.IMM.MEAS": ("WHS8_110", "high", "WUENIC MCV1"),
    "SH.IMM.HEPB": ("WHS4_117", "high", "WUENIC HepB3"),
    "SH.IMM.HIB3": ("WHS4_129", "high", "WUENIC Hib3"),
    "SH.IMM.IBCG": ("WHS4_543", "high", "WUENIC BCG"),
    "SH.IMM.MEA2": ("MCV2", "high", "WUENIC MCV2"),
    "SH.IMM.POL3": ("WHS4_544", "medium", "GHO WHS4_544 now labelled IPVc; historic Pol3 code"),
    "SH.VAC.TTNS.ZS": ("WHS4_128", "high", "PAB"),
    "SH.DYN.MORT": ("MDG_0000000007", "high", "UN IGME U5MR"),
    "SH.DYN.NMRT": ("WHOSIS_000003", "high", "UN IGME NMR"),
    "SP.DYN.IMRT.IN": ("MDG_0000000001", "high", "UN IGME IMR"),
    "SH.DTH.MORT": ("CM_01", "high", "IGME under-five deaths (number)"),
    "SH.DTH.IMRT": ("CM_02", "high", "IGME infant deaths (number)"),
    "SH.DTH.NMRT": ("CM_03", "high", "IGME neonatal deaths (number)"),
    "SH.DYN.STLB": ("WHOSIS_000014", "high", "stillbirth rate"),
    "SP.DYN.AMRT": ("WHOSIS_000004", "medium", "WB adult mortality is UN WPP, GHO is WHO life tables"),
    "SH.STA.MMRT": ("MDG_0000000026", "high", "MMEIG modelled MMR"),
    "SH.STA.MMRT.NE": ("MDG_0000000032", "medium", "country-reported MMR"),
    "SH.MMR.DTHS": ("MORT_MATERNALNUM", "high", "MMEIG maternal deaths"),
    "SH.TBS.INCD": ("MDG_0000000020", "high", "WHO GTB incidence"),
    "SH.TBS.CURE.ZS": ("TB_c_new_tsr", "medium", "WB 'new cases' vs GHO new TB cases"),
    "SH.TBS.DTEC.ZS": ("TB_1", "medium", "case detection = notified/estimated incidence = GHO treatment coverage"),
    "SH.TBS.MORT": ("MDG_0000000017", "medium", "GHO = HIV-negative TB deaths per 100k"),
    "SH.MLR.INCD.P3": ("MALARIA_EST_INCIDENCE", "high", "also SDGMALARIA"),
    "SH.MLR.NETS.ZS": ("MDG_0000000013", "medium", "survey-based ITN use <5"),
    "SH.MLR.TRET.ZS": ("MDG_0000000014", "medium", "survey-based"),
    "SH.MLR.IPTP.ZS": ("MALARIA_IPTP3_COVERAGE", "medium", "WB IPTp definition (any dose?) vs GHO IPTp3"),
    "SH_UHC_SCI": ("UHC_INDEX_REPORTED", "high", ""),
    "SH_UHC_SCI_CAPACITY": ("UHC_SCI_CAPACITY", "high", ""),
    "SH_UHC_SCI_ID": ("UHC_SCI_INFECT", "high", ""),
    "SH_UHC_SCI_NCD": ("UHC_SCI_NCD", "high", ""),
    "SH_UHC_SCI_RMNCH": ("UHC_SCI_RMNCH", "high", ""),
    "SH.STA.STNT.ME.ZS": ("NUTSTUNTINGPREV", "high", "JME model-based"),
    "SH.STA.STNT.ZS": ("NUTRITION_ANT_HAZ_NE2", "high", "JME survey-based"),
    "SH.STA.OWGH.ME.ZS": ("NUTOVERWEIGHTPREV", "high", "JME model-based"),
    "SH.STA.OWGH.ZS": ("NUTRITION_ANT_WHZ_NE2", "high", "JME survey-based"),
    "SH.STA.WAST.ZS": ("NUTRITION_WH_2", "high", "JME survey-based"),
    "SH.STA.MALN.ZS": ("NUTRITION_WA_2", "high", "JME survey-based underweight"),
    "SH.ANM.CHLD.ZS": ("NUTRITION_ANAEMIA_CHILDREN_PREV", "high", ""),
    "SH.PRG.ANEM": ("NUTRITION_ANAEMIA_PREGNANT_PREV", "high", ""),
    "SH.ANM.NPRG.ZS": ("NUTRITION_ANAEMIA_NONPREGNANT_PREV", "high", ""),
    "SH.ANM.ALLW.ZS": ("NUTRITION_ANAEMIA_REPRODUCTIVEAGE_PREV", "high", ""),
    "SH.STA.BFED.ZS": ("NUTRITION_579", "medium", "alt NUT_BF_EBF"),
    "SH.STA.BRTW.ZS": ("LBW_PREVALENCE", "medium", "WB LBW may be survey-based, GHO modelled"),
    "SN.ITK.VITA.ZS": ("WHS4_124", "medium", ""),
    "SH.H2O.SMDW.ZS": ("WSH_WATER_SAFELY_MANAGED", "high", "JMP"),
    "SH.H2O.BASW.ZS": ("WSH_WATER_BASIC", "high", "JMP"),
    "SH.STA.SMSS.ZS": ("WSH_SANITATION_SAFELY_MANAGED", "high", "JMP"),
    "SH.STA.BASS.ZS": ("WSH_SANITATION_BASIC", "high", "JMP"),
    "SH.STA.ODFC.ZS": ("WSH_SANITATION_OD", "high", "JMP"),
    "SH.STA.SUIC.P5": ("SDGSUICIDE", "high", "crude rate; MH_12 is age-standardized"),
    "SH.STA.TRAF.P5": ("RS_198", "high", ""),
    "SH.STA.POIS.P5": ("SDGPOISON", "high", ""),
    "SH.STA.WASH.P5": ("SDGWSHBOD", "high", ""),
    "SH.STA.AIRP.P5": ("SDGAIRBODA", "high", "age-standardized"),
    "SH.DYN.NCOM.ZS": ("NCDMORT3070", "high", ""),
    "SH.PRV.SMOK": ("M_Est_tob_curr_std", "medium", "age-standardized current tobacco use"),
    "SH.ALC.PCAP.LI": ("SA_0000001746", "medium", "total APC 15+, projected; several GHO alcohol variants"),
    "SH.MED.PHYS.ZS": ("HWF_0001", "high", "UNIT: WB per 1,000 vs GHO per 10,000 (x10)"),
    "SH.MED.NUMW.P3": ("HWF_0006", "high", "UNIT: WB per 1,000 vs GHO per 10,000 (x10)"),
    "SH.MED.CMHW.P3": ("WHS6_150", "medium", "UNIT: WB per 1,000 vs GHO per 10,000 (x10)"),
    "SH.MED.BEDS.ZS": ("WHS6_102", "medium", "UNIT: WB per 1,000 vs GHO per 10,000 (x10); WB blends OECD/other"),
    "SH.MED.SAOP.P5": ("UHC_HRHSURGEONDENSITY", "medium", "WB specialist surgical workforce (SAO) vs GHO surgeons"),
    "SH.STA.BRTC.ZS": ("MDG_0000000025", "high", ""),
    "SH.STA.ANVC.ZS": ("WHS4_111", "high", ""),
    "SH.STA.ANV4.ZS": ("WHS4_154", "high", ""),
    "SH.DYN.AIDS.ZS": ("MDG_0000000029", "high", "UNAIDS"),
    "SH.HIV.ARTC.ZS": ("HIV_ARTCOVERAGE", "high", "UNAIDS"),
    "SH.HIV.INCD.TL": ("HIV_0000000026", "high", "UNAIDS new infections"),
    "SH.HIV.TOTL": ("HIV_0000000001", "high", "UNAIDS PLHIV"),
    "SH.DYN.AIDS.DH": ("HIV_0000000006", "medium", "UNAIDS AIDS deaths"),
    "SH.HIV.PMTC.ZS": ("WHS4_99", "medium", ""),
    "SH.PRG.SYPH.ZS": ("PercposANC", "medium", ""),
    "SH.HTN.PREV.ZS": ("NCD_HYP_PREVALENCE_A", "medium", "age-standardized assumed"),
    "SH.HTN.TRET.ZS": ("NCD_HYP_TREATMENT_A", "medium", "age-standardized assumed"),
    "SH.STA.OWAD.ZS": ("NCD_BMI_25A", "medium", "age-standardized assumed"),
    "SH.XPD.CHEX.GD.ZS": ("GHED_CHEGDP_SHA2011", "high", "GHED"),
    "SH.XPD.CHEX.PC.CD": ("GHED_CHE_pc_US_SHA2011", "high", "GHED"),
    "SH.XPD.CHEX.PP.CD": ("GHED_CHE_pc_PPP_SHA2011", "high", "GHED"),
    "SH.XPD.OOPC.CH.ZS": ("GHED_OOPSCHE_SHA2011", "high", "GHED"),
    "SH.XPD.OOPC.PC.CD": ("GHED_OOP_pc_US_SHA2011", "high", "GHED"),
    "SH.XPD.OOPC.PP.CD": ("GHED_OOP_pc_PPP_SHA2011", "high", "GHED"),
    "SH.XPD.GHED.CH.ZS": ("GHED_GGHE-DCHE_SHA2011", "high", "GHED"),
    "SH.XPD.GHED.GD.ZS": ("GHED_GGHE-DGDP_SHA2011", "high", "GHED"),
    "SH.XPD.GHED.GE.ZS": ("GHED_GGHE-DGGE_SHA2011", "high", "GHED"),
    "SH.XPD.GHED.PC.CD": ("GHED_GGHE-D_pc_US_SHA2011", "high", "GHED"),
    "SH.XPD.GHED.PP.CD": ("GHED_GGHE-D_pc_PPP_SHA2011", "high", "GHED"),
    "SH.XPD.PVTD.CH.ZS": ("GHED_PVT-DCHE_SHA2011", "high", "GHED"),
    "SH.XPD.PVTD.PC.CD": ("GHED_PVT-D_pc_US_SHA2011", "high", "GHED"),
    "SH.XPD.PVTD.PP.CD": ("GHED_PVT-D_pc_PPP_SHA2011", "high", "GHED"),
    "SH.XPD.EHEX.CH.ZS": ("GHED_EXTCHE_SHA2011", "high", "GHED"),
    "SH.XPD.EHEX.PC.CD": ("GHED_EXT_pc_US_SHA2011", "high", "GHED"),
    "SH.XPD.EHEX.PP.CD": ("GHED_EXT_pc_PPP_SHA2011", "high", "GHED"),
    "SH.STA.HYGN.ZS": ("WSH_HYGIENE_BASIC", "high", "JMP"),
    "EG.CFT.ACCS.ZS": ("PHE_HHAIR_PROP_POP_CLEAN_FUELS", "high", "WHO household energy DB"),
    "EN.ATM.PM25.MC.M3": ("SDGPM25", "medium", "WB may use urban/total variant"),
    "SG.VAW.1549.ZS": ("SDGIPV12M", "medium", "WB age 15-49 vs GHO 15+; GHO AGEGROUP filter"),
    "SP.REG.BRTH.ZS": ("WHS9_91", "medium", "WB from UNICEF; GHO civil registration coverage"),
    "SP.REG.DTHS.ZS": ("WHS10_8", "medium", ""),
    "SP.DYN.LE00.IN": ("WHOSIS_000001", "medium", "PRODUCER DIFFERS: WB = UN WPP, GHO = WHO GHE life tables"),
    "SP.ADO.TFRT": ("MDG_0000000003", "medium", "PRODUCER DIFFERS: WB = UN WPP"),
    "SH.DTH.1014": ("CHILDMORT_DEATHS_10TO14", "high", "IGME"),
    "SH.DTH.1019": ("DEATHADO", "high", "IGME"),
    "SH.DYN.1014": ("CHILDMORT_MORTALITY_10TO14", "high", "IGME"),
    "SH.DYN.1019": ("CHILDMORT10TO19", "high", "IGME"),
    "SH.HIV.INCD.TL.P3": ("SDGHIV", "high", "UNAIDS"),
    "SH.HIV.INCD.YG.P3": ("SDGHIV1524", "high", "UNAIDS"),
    "SP.M15.2024.FE.ZS": ("SP_DYN_MRBF15", "high", "UNICEF"),
    "SP.M18.2024.FE.ZS": ("SP_DYN_MRBF18", "high", "UNICEF"),
    "SH.STA.FGMS.ZS": ("SH_STA_FGMS", "high", "UNICEF"),
    "SH.STA.MALR": ("WHS3_48", "medium", "WB 'reported' may include unconfirmed"),
    "SH.FPL.SATM.ZS": ("fpsmo", "medium", "survey-based GHO (DHS) series; WB is married women"),
    "SH.DYN.0514": ("CHILDMORT5TO14", "high", ""),
}

SDG = {
    "SH_STA_MORT": ("MDG_0000000026", "high", ""),
    "SH_STA_BRTC": ("MDG_0000000025", "high", ""),
    "SH_DYN_MORT": ("MDG_0000000007", "high", ""),
    "SH_DYN_IMRT": ("MDG_0000000001", "high", ""),
    "SH_DYN_NMRT": ("WHOSIS_000003", "high", ""),
    "SH_DYN_MORTN": ("CM_01", "high", ""),
    "SH_DYN_IMRTN": ("CM_02", "high", ""),
    "SH_DYN_NMRTN": ("CM_03", "high", ""),
    "SH_TBS_INCD": ("MDG_0000000020", "high", ""),
    "SH_STA_MALR": ("SDGMALARIA", "high", "= MALARIA_EST_INCIDENCE"),
    "SH_HAP_HBSAG": ("SDGHEPHBSAGPRV", "high", ""),
    "SH_TRP_INTVN": ("SDGNTDTREATMENT", "high", ""),
    "SH_DTH_NCOM": ("NCDMORT3070", "high", ""),
    "SH_DTH_RNCOM": ("SDG_SH_DTH_RNCOM", "high", ""),
    "SH_STA_SCIDE": ("SDGSUICIDE", "high", "crude"),
    "SH_STA_SCIDEN": ("SDG_SH_STA_SCIDEN", "high", ""),
    "SH_STA_TRAF": ("RS_198", "high", ""),
    "SH_FPL_MTMM": ("SDGFPALL", "high", "UN Pop Division modelled"),
    "SP_DYN_ADKL": ("MDG_0000000003", "medium", "UN Pop Division"),
    "SH_ACS_UNHC": ("UHC_INDEX_REPORTED", "high", ""),
    "SH_XPD_EARN10": ("FINPROTECTION_CATA_TOT_10_LEVEL_SH", "medium", "SDG 3.8.2 >10%"),
    "SH_XPD_EARN25": ("FINPROTECTION_CATA_TOT_25_LEVEL_SH", "medium", "SDG 3.8.2 >25%"),
    "SH_STA_AIRP": ("SDGAIRBOD", "high", "crude"),
    "SH_STA_ASAIRP": ("SDGAIRBODA", "high", "age-standardized"),
    "SH_STA_WASH": ("SDGWSHBOD", "high", ""),
    "SH_STA_POISN": ("SDGPOISON", "high", ""),
    "SH_PRV_SMOK": ("M_Est_tob_curr_std", "high", "age-standardized"),
    "SH_ACS_DTP3": ("WHS4_100", "high", ""),
    "SH_ACS_MCV2": ("MCV2", "high", ""),
    "SH_ACS_PCV3": ("PCV3", "high", ""),
    "SH_ACS_HPV": ("SDGHPVRECEIVED", "high", ""),
    "SH_IHR_CAPS": ("SDGIHR", "medium", "SPAR; GHO average vs SDG by capacity"),
    "SH_STA_STNT": ("NUTSTUNTINGPREV", "high", "JME model-based"),
    "SN_STA_OVWGT": ("NUTOVERWEIGHTPREV", "high", "JME model-based"),
    "SH_STA_OVRW": ("NUTOVERWEIGHTPREV", "high", "JME model-based"),
    "SH_STA_WAST": ("NUTRITION_WH_2", "high", "JME survey-based"),
    "SH_STA_ANEM": ("NUTRITION_ANAEMIA_REPRODUCTIVEAGE_PREV", "medium", "SDG series has pregnancy-status dim -> _PREGNANT_/_NONPREGNANT_"),
    "SH_H2O_SAFE": ("WSH_WATER_SAFELY_MANAGED", "high", ""),
    "SH_SAN_SAFE": ("WSH_SANITATION_SAFELY_MANAGED", "high", ""),
    "SH_SAN_DEFECT": ("WSH_SANITATION_OD", "high", ""),
    "EG_EGY_CLEAN": ("PHE_HHAIR_PROP_POP_CLEAN_FUELS", "high", ""),
    "EN_ATM_PM25": ("SDGPM25", "high", ""),
    "VC_VAW_MARR": ("SDGIPV12M", "medium", "check age group"),
    "SH_ALC_CONSPT": ("SA_0000001746", "medium", "alcohol APC; several GHO variants"),
    "SH_MED_DEN": ("HWF_0001", "medium", "SDG series is multi-occupation (doctors/nurses/dentists/pharm) -> HWF_0001/0006/0010/0014"),
    "EN_WWT_WWDS": ("WSH_DOMESTIC_WASTE_SAFELY_TREATED", "high", ""),
    "SH_HLF_EMED": ("SDGHEALTHFACILITIESESSENTIALMEDS", "high", ""),
    "SH_LGR_ACSRHE": ("FULL_EQUAL_ACCESS_SRHC", "high", "sub-component series (C1..C13, S1..S4) left unmapped"),
    "SH_STA_ANEM_NPRG": ("NUTRITION_ANAEMIA_NONPREGNANT_PREV", "high", ""),
    "SH_STA_ANEM_PREG": ("NUTRITION_ANAEMIA_PREGNANT_PREV", "high", ""),
    "SH_HAP_HBSAG_26": ("SDGHEPHBSAGPRV", "medium", "SDG '2026 methodology' -- GHO may still carry old method"),
    "SH_ACS_UNHC_25": ("UHC_INDEX_REPORTED", "medium", "SDG '2025 methodology' -- GHO may still carry old method"),
    "SH_AAP_ASMORT": ("AIR_50", "high", "age-standardized"),
    "SH_HAP_ASMORT": ("AIR_52", "high", "age-standardized"),
    "SH_SUD_ALCOL": ("SA_0000001462", "medium", ""),
    "SH_STA_TRAFN": ("RS_196", "high", ""),
    "SH_BLD_MRSA": ("AMR_INFECT_MRSA", "high", ""),
    "SH_BLD_ECOLI": ("AMR_INFECT_ECOLI", "high", ""),
    "SH_SAN_HNDWSH": ("WSH_HYGIENE_BASIC", "high", ""),
    "SH_STA_STNTN": ("NUTSTUNTINGNUM", "medium", "UNIT: SDG thousands vs GHO millions"),
    "SH_STA_WASTN": ("NUTRITION_WH_2_NUM", "medium", "survey-based, thousands"),
    "SN_STA_OVWGTN": ("NUTOVERWEIGHTNUM", "high", "thousands"),
    "VC_IHR_PSRC": ("VIOLENCE_HOMICIDERATE", "medium", "PRODUCER DIFFERS: SDG = UNODC, GHO = WHO GHE"),
    "VC_IHR_PSRCN": ("VIOLENCE_HOMICIDENUM", "medium", "PRODUCER DIFFERS: SDG = UNODC, GHO = WHO GHE"),
    "VC_VAW_NONMARR": ("RHR_NPSV", "medium", "check reference period (lifetime vs 12m RHR_NPSV12M)"),
    "VC_VAW_PHYPYV": ("CHILDVIOL", "medium", "SDG age 1-14 vs GHO 1-17"),
    "DC_TOF_HLTHNT": ("SDGODA01", "medium", "SDG = total millions; GHO SDGODA/SDGODA01 per capita"),
    "SH_HIV_INCD": ("SDGHIV", "medium", "SDG series has sex/age dims; GHO SDGHIV all-ages"),
}

OWID = {
    "share-of-children-immunized-dtp3": ("WHS4_100", "high", ""),
    "share-of-children-vaccinated-against-measles": ("WHS8_110", "high", ""),
    "child-mortality-igme": ("MDG_0000000007", "high", "UNIT: OWID per 100 live births vs GHO per 1,000 (x10)"),
    "infant-mortality": ("MDG_0000000001", "high", "UNIT: OWID per 100 live births vs GHO per 1,000 (x10)"),
    "incidence-of-tuberculosis-sdgs": ("MDG_0000000020", "high", ""),
    "tuberculosis-case-detection-rate": ("TB_1", "medium", ""),
    "incidence-of-malaria": ("MALARIA_EST_INCIDENCE", "high", "OWID took it from WDI SH.MLR.INCD.P3 (2nd-hand)"),
    "universal-health-coverage-index": ("UHC_INDEX_REPORTED", "high", ""),
    "healthy-life-expectancy-at-birth": ("WHOSIS_000002", "high", ""),
    "share-of-the-population-infected-with-hiv": ("MDG_0000000029", "high", "UNAIDS, ages 15-49"),
    "share-of-children-younger-than-5-who-suffer-from-stunting": ("NUTRITION_ANT_HAZ_NE2", "high", "survey-based estimates"),
    "maternal-mortality": ("MDG_0000000026", "medium", "OWID splices MMEIG with historical sources"),
    "life-expectancy": ("WHOSIS_000001", "medium", "PRODUCER DIFFERS: OWID composite (HMD/WPP), not WHO"),
}

VARIANT_RX = re.compile(r"\.(FE|MA|RU|UR)(?=\.|$)")
STOP = set("of the and in a an by to for per with among total all ages age years year % population people".split())


def norm_tokens(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return {t for t in s.split() if t not in STOP and len(t) > 1}


def fuzzy(name, gho):
    a = norm_tokens(name)
    best, score = None, 0.0
    for code, gname, toks in gho:
        if not toks:
            continue
        j = len(a & toks) / len(a | toks)
        if j > score:
            best, score = (code, gname), j
    return best, score


def wdi_lookup(code):
    if code in WDI:
        return WDI[code], None
    base = VARIANT_RX.sub("", code)
    variant = [m.group(1) for m in VARIANT_RX.finditer(code)]
    # SP.DYN.IMRT.FE.IN -> SP.DYN.IMRT.IN ; SH.STA.SUIC.FE.P5 -> SH.STA.SUIC.P5
    if base in WDI:
        return WDI[base], variant
    return None, None


def main():
    if not GHO_LIST.exists():
        r = get(session(), "https://ghoapi.azureedge.net/api/Indicator")
        r.raise_for_status()
        write_gz(GHO_LIST, r.content)
    gho_rows = read_gz_json(GHO_LIST)["value"]
    gho_names = {g["IndicatorCode"]: g["IndicatorName"] for g in gho_rows}
    gho = [(c, n, norm_tokens(n)) for c, n in gho_names.items()]

    series = []
    for src_file in ("wdi", "sdg", "owid"):
        t = pq.read_table(DATA / f"{src_file}.parquet",
                          columns=["source", "series_code", "series_name", "source_attribution"])
        df = t.group_by(["source", "series_code"]).aggregate(
            [("series_name", "max"), ("source_attribution", "max"), ("series_code", "count")]).to_pylist()
        series += df
    bad = []
    out = []
    for s in sorted(series, key=lambda r: (r["source"], r["series_code"])):
        src, code, name = s["source"], s["series_code"], s["series_name_max"]
        hit, variant, conf, note = None, None, "", ""
        if src.startswith("WB_"):
            hit, variant = wdi_lookup(code)
        elif src == "UN_SDG":
            hit = SDG.get(code)
            if hit is None and code in gho_names:  # GHO republishes some SDG series under the SDG code
                hit = (code, "high", "identical code in GHO")
        elif src == "OWID":
            hit = OWID.get(code.split("::")[0])
        gcode = None
        method = ""
        if hit:
            gcode, conf, note = hit
            method = "curated"
            if variant:
                note = (note + "; " if note else "") + f"variant {'/'.join(variant)} -> filter GHO SEX/RESIDENCE dim"
                method = "curated(base code)"
            if gcode and gcode not in gho_names:
                bad.append((src, code, gcode))
                note = f"curated code {gcode} NOT in GHO list; " + note
                gcode, conf = None, ""
        fz, fscore = fuzzy(name, gho)
        attrib = (s.get("source_attribution_max") or "")
        out.append(dict(
            source=src, series_code=code, series_name=name, n_obs=s["series_code_count"],
            gho_indicator_code=gcode or "", gho_indicator_name=gho_names.get(gcode, "") if gcode else "",
            confidence=conf if gcode else "", method=method if gcode else "", note=note,
            fuzzy_suggestion=f"{fz[0]} | {fz[1]}" if fz and not gcode and fscore >= 0.35 else "",
            fuzzy_score=round(fscore, 2) if not gcode and fscore >= 0.35 else "",
            source_attribution=attrib[:300].replace("\n", " ")))
    path = DATA / "series_map.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    by = {}
    for r in out:
        k = r["source"]
        by.setdefault(k, [0, 0, 0, 0])
        by[k][0] += 1
        by[k][1] += r["confidence"] == "high"
        by[k][2] += r["confidence"] == "medium"
        by[k][3] += bool(r["fuzzy_suggestion"])
    for k, (n, h, m, fz) in by.items():
        print(f"{k}: {n} series, mapped high={h} medium={m}, unmapped={n-h-m} (fuzzy suggestions {fz})")
    if bad:
        print("curated codes missing from GHO list:", bad, file=sys.stderr)


if __name__ == "__main__":
    main()
