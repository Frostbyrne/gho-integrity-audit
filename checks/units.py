"""Derive a unit class per GHO indicator from its name (pre-registered rule: unit comes
from the indicator name; indicators we cannot parse are skipped by unit-dependent checks).

Rules are applied in order; the first match wins. Each rule records the matched phrase.
All rules below were written BEFORE running any check on the data (they are based on
reading indicator names only). Any later change is listed in POSTHOC_RULES and marked
in the output column `rule_origin`.

Output: checks/indicator_units.csv
  code, name, n_records, archived, unit_class, matched_phrase, a3_domain, b_group, rule_origin

a3_domain:  pct   -> value must be in [0, 100]
            nonneg-> value must be >= 0
            prob  -> value must be in [0, 1]
            none  -> no A3 check (class known but spec gives no domain, or unbounded)
b_group:    ratemean -> B2 (sex bounds) and B6 (aggregate bounds) apply
            count    -> B3 (count additivity) applies
            none
"""
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

# Numbers directly followed by % are thresholds ("greater than 25% of budget", "95%CI"),
# not units. They are removed before looking for a % unit marker.
THRESH_PCT = re.compile(r"\d+(?:\.\d+)?\s*%")

# (unit_class, regex, a3_domain, b_group)
RULES = [
    # "climate change" is a topic, not a change quantity: neutralised before matching (see classify)
    # Signed quantities / changes / attributable fractions (AAFs can be negative because
    # of protective effects): no domain, no sex-bounds.
    ("signed_or_change",
     r"\b(?:change|changes|growth|increase|decrease|reduction|difference|gap|net migration|"
     r"trend|excess|deviation|balance|z-score|attributable fractions?|AAFs?)\b",
     "none", "none"),
    ("rank", r"\brank\b", "none", "none"),
    ("currency", r"^(?!.*(?:%|\bper cent\b)).*?(US\$|\bUSD\b|\bEuros?\b|\bprices?\b|exchange rates?|\bPPP\b)", "none", "none"),
    # Rates per N population / births etc. (incl. "per 100'000", "per 100,000", "per 5 million")
    ("per_n",
     r"\bper\s*(?:1|10|100|1[ ,'.]?000|10[ ,'.]?000|100[ ,'.]?000|1[ ,'.]?000[ ,'.]?000|"
     r"5 million|million|100 inhabitants)\b",
     "nonneg", "ratemean"),
    # Percentages that are ratios / can legitimately exceed 100 (a-priori list)
    ("percent_ratio",
     r"(?:relative to|\bratio\b|occupancy|enrol|of target|of GDP per capita|per capita GDP|"
     r"net survival|relative survival)"
     r"(?=.*%)",
     "nonneg", "none"),
    ("percent", r"%|\bper ?cent(?:age)?\b", "pct", "ratemean"),
    ("probability", r"\bprobability\b|^nqx\b", "prob", "ratemean"),
    ("count",
     r"\bnumbers?\b|\(number|\bno\. of\b|\bcount\b|\(thousands\)|\(millions\)|\('000\)|"
     r"in thousands|^total\b.*\bdeaths\b|\((?:DALYs|YLLs|YLDs)\)\s*$|\bdeaths\s*$",
     "nonneg", "count"),
    ("proportion", r"\bproportion\b|\bshare\b|\bfraction\b", "pct", "ratemean"),
    ("rate", r"\brates?\b", "nonneg", "ratemean"),
    ("prevalence", r"\bprevalence\b", "nonneg", "ratemean"),
    ("per_capita_mean", r"\bper capita\b", "none", "ratemean"),
    ("mean", r"\bmean\b|\bmedian\b|\baverage\b", "none", "ratemean"),
    ("years", r"\(years\)|\blife expectancy\b|\bin years\b", "none", "ratemean"),
    ("index", r"\bindex\b|\bscore\b", "none", "none"),
]
RULES_C = [(c, re.compile(p, re.I), d, b) for c, p, d, b in RULES]

# Post-hoc changes (made after seeing data) are listed here with justification.
# code -> (unit_class, a3_domain, b_group, reason)
POSTHOC_RULES = {
    "LIFE_0000000031": ("lifetable_radix", "nonneg", "none",
                        "life-table lx on a 100 000 radix per sex: not a population count, not additive over sex (B3 false positives)"),
    "LIFE_0000000032": ("lifetable_radix", "nonneg", "none",
                        "life-table ndx on a 100 000 radix per sex: not a population count, not additive over sex (B3 false positives)"),
    "NCD_UNDER70": ("proportion", "pct", "ratemean",
                    "parser bug: 'as a proportion of all NCD deaths' was matched by the count rule ('deaths' at end of name)"),
    "R_afford_gdp": ("percent_ratio", "nonneg", "none",
                     "'percentage of GDP per capita required to purchase 2000 cigarettes' can exceed 100; a-priori percent_ratio "
                     "rule only looked for '%' not 'percentage'"),
}


def classify(name: str):
    if not isinstance(name, str):
        return "unclassified", "", "none", "none"
    name = re.sub(r"climate change", "climate-topic", name, flags=re.I)
    stripped = THRESH_PCT.sub(" ", name)
    for cls, rx, dom, bg in RULES_C:
        target = stripped if cls in ("percent", "percent_ratio") else name
        m = rx.search(target)
        if m:
            return cls, m.group(m.lastindex or 0).strip(), dom, bg
    return "unclassified", "", "none", "none"


def is_archived(code, name, flag):
    return bool(flag) or "ARCHIVED" in str(code).upper() or str(name).strip().lower().startswith("archived")


def build():
    ind = pd.read_csv(ROOT / "data/gho_indicators.csv")
    rows = []
    for r in ind.itertuples():
        cls, phrase, dom, bg = classify(r.name)
        origin = "pre-registered"
        if r.code in POSTHOC_RULES:
            cls, dom, bg, why = POSTHOC_RULES[r.code]
            phrase = f"POST-HOC: {why}"
            origin = "post-hoc"
        rows.append(dict(code=r.code, name=r.name, n_records=r.n_records,
                         archived=is_archived(r.code, r.name, r.archived),
                         unit_class=cls, matched_phrase=phrase, a3_domain=dom, b_group=bg,
                         rule_origin=origin))
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "checks/indicator_units.csv", index=False)
    return out


if __name__ == "__main__":
    u = build()
    nz = u[u.n_records > 0]
    print("indicators:", len(u), "with records:", len(nz))
    print(nz.unit_class.value_counts().to_string())
    print("unclassified with records:", (nz.unit_class == "unclassified").sum())
    if len(sys.argv) > 1:
        pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 140)
        for c in nz.unit_class.unique():
            s = nz[nz.unit_class == c]
            print("====", c, len(s))
            print(s[["code", "matched_phrase", "name"]].sample(min(12, len(s)), random_state=0).to_string(index=False))
