"""Rewrite GHO evidence links from record Id (unstable across API refreshes) to stable cell filters
(IndicatorCode + SpatialDim + TimeDim + Dim1/2/3). Prints old -> new and the values each new link returns."""
import json, urllib.parse, urllib.request
BASE = "https://ghoapi.azureedge.net/api/"
# old Id link -> (indicator, SpatialDim, TimeDim, required dim values)
CELLS = {
 "FOODBORNE_DALY?$filter=Id%20ge%20204703%20and%20Id%20le%20204717":
   ("FOODBORNE_DALY", "GLOBAL", 2000, ["AGEGROUP_YEARSUNDER5", "FOODBORNE_HAZARD1_FOODBORNE_HAZARD1_INF", "FOODBORNE_HAZARD2_FOODBORNE_HAZARD2_IPA"]),
 "NUTRITION_ANAEMIA_CHILDREN_NUM?$filter=Id%20eq%206037121": ("NUTRITION_ANAEMIA_CHILDREN_NUM", "2", 2019, ["SEX_BTSX"]),
 "SA_0000001822?$filter=Id%20eq%209155955": ("SA_0000001822", "BHS", 2018, ["SEX_MLE"]),
 "HIV_ARTCOVERAGE?$filter=Id%20eq%20609631": ("HIV_ARTCOVERAGE", "SEAR", 2025, []),
 "HIV_STATUSKNOWNART?$filter=Id%20eq%20616529": ("HIV_STATUSKNOWNART", "SEAR", 2025, []),
 "FINPROTECTION_CATA_TOT_10_POP?$filter=Id%20eq%208378412": ("FINPROTECTION_CATA_TOT_10_POP", "CPV", 2001, ["RESIDENCEAREATYPE_URB"]),
}
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "data-audit-linkcheck/1.0"})
    return json.load(urllib.request.urlopen(req, timeout=60))["value"]
def q(s): return urllib.parse.quote(s, safe="'")
out = {}
for old, (ind, sp, t, dims) in CELLS.items():
    rows = get(BASE + ind + "?$filter=" + q(f"SpatialDim eq '{sp}' and TimeDim eq {t}"))
    hit = [r for r in rows if all(d in (r.get("Dim1"), r.get("Dim2"), r.get("Dim3")) for d in dims)]
    slots = []
    for d in dims:
        k = next(k for k in ("Dim1", "Dim2", "Dim3") if hit[0].get(k) == d)
        slots.append(f"{k} eq '{d}'")
    flt = " and ".join([f"SpatialDim eq '{sp}'", f"TimeDim eq {t}"] + slots)
    new = ind + "?$filter=" + q(flt)
    chk = get(BASE + new)
    out[old] = new
    print(f"{ind} {sp} {t} {dims}: {len(chk)} record(s): " +
          "; ".join(f"{r['NumericValue']} [{r['Low']}-{r['High']}]" for r in chk[:15]))
json.dump(out, open(__file__.replace(".py", ".json"), "w"), indent=1)
