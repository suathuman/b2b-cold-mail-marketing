"""Qualification. Hard gates come first and no score can compensate for them."""
import re
from .languages import code
from .product import readiness
RESERVED = {"industry", "language", "languages", "integration", "sensitive_review_ref", "lei", "city", "status", "name"}  # company data with its own meaning; a product document cannot redefine it
# A safety net for sources without a sector field. It catches common names in four languages and will miss others.
SENSITIVE_NAME = re.compile(r"klini(k|c|que)|spital\b|spitäler|krankenh(aus|äuser)|hôpita|hospital|ospedal|hastane|kranken(kasse|versicherung)|gesundheit|\bhealth|\bsanté\b|sağlık|medizin|médic|\bmedic(al|ine|ina)|\btıp\b|tıbbi|pfleg(e|heim)|zahn(arzt|ärzt|med)|dental|diş (hekim|klin)|versicherung|insurance|assurance|assicura|sigorta|\b(AOK|DAK|BARMER|SUVA)\b|\bIKK\b|\bBKK\b|rechtsan(walt|wält)|rechtspraxis|kanzlei|law firm|\bavocat|\bavukat|hukuk büro|sykehus|sykehjem|\bhelse|\bleges|tannlege|forsikring|advokat", re.I)
SENSITIVE = {"hospital", "healthcare", "dental", "medical", "insurance", "legal", "public health"}

NACE = re.compile(r"(86|87|88|65)(\.|$)|69\.1")  # health, care, insurance, legal
def sensitive(company):
    """Without a known sector: by name, by the purpose in the register or by the official industry code."""
    return bool(SENSITIVE_NAME.search(f"{company.get('name') or ''} {company.get('purpose') or ''}") or NACE.match(str(company.get("nace") or "")))

def fit(passport, company):
    """'fit', 'not_fit' or 'unknown', with reasons. Missing data is unknown, never a mismatch."""
    bad, unk = [], []
    for k, need in passport["minimums"].items():
        have = company.get(k)
        if k.lower() in RESERVED or isinstance(have, (str, bool, list, dict)): have = None
        (unk if have is None else bad if have < need else []).append(k.upper())
    if passport.get("possible_minimums"): unk.append("REQUIREMENT_UNCLEAR")  # until a person confirms the list, a company is never suitable
    lang = company.get("languages") or [x for x in [company.get("language")] if x]  # one shared language is enough
    if not lang: unk.append("LANGUAGE")
    elif not {code(x) for x in lang} & {code(x) for x in passport["languages"]}: bad.append("LANGUAGE")
    if passport["industries"]:
        ind = company.get("industry")
        if not ind: unk.append("INDUSTRY")
        elif ind not in passport["industries"]: bad.append("INDUSTRY")
    return ("not_fit", bad) if bad else ("unknown", unk) if unk else ("fit", [])

def qualify(passport, company, need=None, demand_known=True, economics=None, capacity=None):
    """need: None, 'inferred' or 'verified'. The outcome never includes permission to contact anyone."""
    out = lambda d, *r: dict(decision=d, reasons=list(r), contact_permission="checked_separately_by_guardian")
    if company.get("industry") in SENSITIVE and company.get("integration", True) and not company.get("sensitive_review_ref"):
        return out("sensitive_review", "SENSITIVE_SECTOR")
    if not company.get("industry") and sensitive(company) and not company.get("sensitive_review_ref"):
        return out("sensitive_review", "SENSITIVE_SECTOR_BY_NAME")  # a person who enters the sector decides
    r = readiness(passport)
    if r != "ready":
        return out(r, "PRODUCT_NOT_READY")
    f, why = fit(passport, company)
    if f == "not_fit":
        return out("not_fit", *why)
    if capacity is not None and capacity <= 0:
        return out("hold", "NO_CAPACITY")
    if economics and economics["decision"] in ("hold", "alternative_channel"):
        return out("hold", *economics["reasons"])
    if not demand_known:
        return out("research_demand", "DEMAND_UNKNOWN")
    if f == "unknown":
        return out("research_company", *why)
    if need != "verified":
        return out("research_need", "NEED_NOT_VERIFIED")
    return out("qualified_candidate")
