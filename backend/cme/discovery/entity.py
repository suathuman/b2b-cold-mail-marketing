"""Entity resolution and field resolution."""
import re, unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
LEGAL = r"\b(aktiengesellschaft|(gemeinnutzige )?gesellschaft mit beschrankter haftung|gesellschaft m b h|kommanditgesellschaft|offene handelsgesellschaft|eingetragener verein|eingetragene genossenschaft|unternehmergesellschaft|haftungsbeschrankt|societe anonyme|societe a responsabilite limitee|societe par actions simplifiee|societa per azioni|societa a responsabilita limitata|anonim sirketi|limited sirketi|sanayi ve ticaret|san ve tic|ltd sti|ag|gmbh|mbh|ggmbh|sa|sarl|sas|sasu|eurl|snc|ltd|limited|inc|llc|se|kg|ohg|gbr|eg|ev|ug|bv|nv|spa|srl|srls|plc|co|cie|as|sti|sirketi)\b"

def _plain(n):
    """Lower case without accents. "ä" and its replacement "ae" become the same letter."""
    n = unicodedata.normalize("NFKD", n.lower().replace("ß", "ss").replace("ı", "i").replace("ø", "o").replace("æ", "ae").replace("œ", "oe"))
    n = "".join(ch for ch in n if not unicodedata.combining(ch)); n = re.sub(r"(?<=[a-z])\.(?=[a-z]\b)", "", n)  # "s.p.a." -> "spa."
    return " ".join(re.sub(r"[^\w\s]|_", " ", n.replace("&", " ")).split())

@lru_cache(32768)  # every pair of a list asks for the same names again
def norm_name(n):
    p = _plain(n); core = " ".join(re.sub(LEGAL, " ", re.sub(LEGAL, " ", p)).split()) or p
    return re.sub(r"(?<=[^aeiouq\s])([aou])e(?=[^aeiou\s])", r"\1", core)

def norm_id(country, s):
    """Official number without spelling differences. None when nothing usable is left."""
    x = re.sub(r"[^0-9a-z]", "", (s or "").lower())
    if country == "CH": return swiss_uid(s) or None
    return x if len(re.sub(r"\D", "", x)) >= 3 else None

def register_id(country, number, register):
    """A Swiss UID stands alone. Elsewhere a number may repeat in another register (German HRB numbers do), so the register belongs to it."""
    n = norm_id(country, number)
    if country == "CH" or not n: return n
    if country == "NO" and register in ("RA000472", "RA000473"): return f"RA000472:{n}"  # GLEIF uses both codes; the Norwegian number is the same in both registers
    return f"{register}:{n}" if register and not re.fullmatch(r"RA(\d)\1{5}", register) else None  # assumption, not confirmed by a GLEIF page: RA888888 and RA999999 name no real register. If wrong, the company is only stored without a number

def alike(a, b):
    """Two names a person should compare: equal without legal form, nearly the same spelling, or one contains the other's whole name."""
    x, y = norm_name(a), norm_name(b); s, t = x.split(), y.split()
    if x == y or sorted(s) == sorted(t) or "".join(s) == "".join(t): return True
    if {w for w in s if w.isdigit()} != {w for w in t if w.isdigit()}: return False
    m = SequenceMatcher(None, " ".join(sorted(s)), " ".join(sorted(t)))
    if m.real_quick_ratio() >= .88 and m.quick_ratio() >= .88 and m.ratio() >= .88: return True  # the first two are upper bounds of the third
    small, big = sorted((s, t), key=len); return len(" ".join(small)) >= 5 and set(small) <= set(big)

def swiss_uid(s):
    """Return the canonical UID when the check digit is right, else None."""
    d = re.sub(r"\D", "", s or "")
    if len(d) != 9: return None
    c = (11 - sum(int(a) * b for a, b in zip(d, (5, 4, 3, 2, 7, 6, 5, 4))) % 11) % 11
    return f"CHE-{d[:3]}.{d[3:6]}.{d[6:]}" if c == int(d[8]) else None

def same_domain(r): return re.sub(r"^(https?://)?(www\.)?|/.*$", "", (r.get("domain") or "").lower())
def same_number(r): return r.get("registry_id") and (norm_id(r["country"], r["registry_id"]) or r["registry_id"])

def match(a, b):
    """merge | link_not_merge | separate | review. Only an official number can merge automatically."""
    if a["country"] != b["country"]: return "separate"
    same_dom = bool(same_domain(a)) and same_domain(a) == same_domain(b)
    x, y = a.get("registry_id"), b.get("registry_id"); ids = bool(x and y); equal = ids and same_number(a) == same_number(b)
    if "branch" in (a.get("role"), b.get("role")) or (ids and not equal and same_dom): return "link_not_merge"
    if equal: return "merge" if a["country"] == "CH" or ":" in x or alike(a["name"], b["name"]) else "review"  # without the register the same number may be two companies
    if ids: return "separate"  # two official numbers of one country that differ
    return "review" if same_dom or alike(a["name"], b["name"]) else "separate"

def resolve(observations, now):
    """One field, many observations. Copies of one origin count once. Conflicts are kept, not voted away."""
    live = [o for o in observations if not o.get("expires_at") or o["expires_at"] > now]
    if not live:
        return dict(status="stale" if observations else "unknown", value=None, independent=0)
    by = defaultdict(set)
    for o in live: by[str(o["value"])].add(o["independence_group"])
    groups = {g for s in by.values() for g in s}
    if len(by) > 1: return dict(status="conflicting", value=None, independent=len(groups), values=sorted(by))
    return dict(status="verified" if len(groups) >= 2 or any(o.get("official") for o in live) else "unverified", value=live[0]["value"], independent=len(groups))
