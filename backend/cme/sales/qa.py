"""Independent message QA by fixed rules. One hard failure blocks; nothing averages it away.
Known limit: rules cannot find every invented statement. A human must read the first real messages."""
import re
from decimal import Decimal
from ..guardian.policy import content_hash
GUARANTEE = re.compile(r"\bguarant\w*|\bgarant\w*|risk[- ]free|100\s?%\s*(sicher|sure|kesin)|kesin (kazanç|sonuç)", re.I)
REFERENCE = re.compile(r"\b(our (client|customer)s?|companies like|trusted by|(our|unser\w*|notre|nos|of our) ([\w-]+ )?(client|customer|kunde)\w*|kunden wie|müşteri(miz|lerimiz)\w*)\b", re.I)
CUR = r"(?:chf|s?fr\.?|franken|francs?|frank|eur|euros?|avro|€|usd|us\$|dollars?|dolar|\$|gbp|£|pounds?|(?-i:TRY)|tl|₺|lira)"
AMOUNT = r"\d[\d'’.,]*"
MORE = r"(?:\s?(?:k|m|mio|mrd|tsd|tausend|thousand|million\w*|milyon|bin|mille)\b|\s?(?:-|–|to|bis|à|ile)\s?\d[\d'’.,]*)?"  # CHF 200k, CHF 200-900
AMOUNT = r"\d[\d'’.,]*(?:[ \u00a0]\d{3}(?!\d))*"
PRICE = re.compile(rf"(?<!\w){CUR}[\s:]{{0,3}}{AMOUNT}{MORE}|{AMOUNT}{MORE}(?:\.?[-–])?\s?{CUR}(?!\w)", re.I)
NUM = re.compile(r"\d+(?:[.,]\d+)?\s?(?:%|percent|per cent|prozent|yüzde|pour cent|x\b|times|mal\b|kat\b|hours?|minutes?|minuten?|dakika|weeks?|wochen?|hafta|months?|monate?|ay\b|stunden|saat|days|tage|gün)", re.I)
OPTOUT = re.compile(r"unsubscribe|opt[- ]?out|no further (e-?mails|messages)|abmelden|keine weiteren|çıkmak|désinscrire", re.I)
STOP = dict(en="the and you your for with is are of to we", de="und der die das sie ihre für mit ist sind wir nicht", fr="le la les et vous votre pour avec est nous des", tr="ve bir için ile bu siz sizin olarak biz daha")

def money(s):
    """('CHF', Decimal) from one price text. Two digits after the last mark are cents, three are thousands."""
    if re.search(rf"{AMOUNT}(?:\s?(?:k|m|mio|mrd|tsd|tausend|thousand|million\w*|milyon|bin|mille)\b|\s?(?:-|–|to|bis|à|ile)\s?\d)", s, re.I): return s, None  # never equal to an authorised price
    n = re.sub(r"[ \u00a0]", "", re.search(AMOUNT, s)[0]).rstrip(".,'’"); c = re.sub(r"[\d\s'’.,:–-]", "", s).lower()
    m = re.fullmatch(r"(.*?)[.,](\d{1,2})", n); whole, cents = m.groups() if m else (n, "0")
    code = next((k for k, v in dict(CHF="chf fr sfr franken franc francs frank", EUR="eur euro euros avro €", USD="usd us$ dollar dollars dolar $", GBP="gbp £ pound pounds", TRY="try tl ₺ lira").items() if c in v.split()), c)
    return code, Decimal(re.sub(r"\D", "", whole) + "." + cents)

NEUTRAL = "CHF EUR USD GBP TRY Switzerland Germany Austria France Turkey Europe European EU Swiss German English French Turkish API PDF ERP CRM IT".split()
def bad_reference(text, allowed, neutral, lang="en"):
    """A sentence about customers may name authorised customers only. German writes every noun with a capital,
    so there only names next to an authorised name or directly after "wie" are checked."""
    for s in re.split(r"(?<=[.!?])\s+|\n", text):
        if REFERENCE.search(s):
            if not any(a.lower() in s.lower() for a in allowed): return True
            if lang == "de":
                for a in allowed: s = re.sub(re.escape(a), "\x00", s, flags=re.I)
                cap, link = r"[A-ZÄÖÜ]\w+", r"\s*(?:,|&|und|sowie|oder)\s*(?:(?:auch|die|der|das|den)\s+)*"
                if re.search(rf"\x00{link}{cap}|{cap}{link}\x00|\bwie\s+{cap}", s): return True
                continue
            s = re.sub(r"\b(" + "|".join(NEUTRAL) + r")\b", "", s)
            for a in [*allowed, *neutral]: s = re.sub(re.escape(a), "", s, flags=re.I)
            if re.search(r"(?<=\s)[A-ZÄÖÜÇŞİ]\w+", s): return True
            if (f := re.match(r"\W*([A-ZÄÖÜÇŞİ]\w+)\s+(is|are|and|was|uses|trusts|also|joined)\b", s)) and f[1] not in ("One", "This", "That", "It", "There", "Here", "Some", "Many", "Most", "All", "Each", "They", "We", "Our", "What"): return True
    return False

def language(text):
    w = re.findall(r"\w+", text.lower())
    s = {k: sum(x in v.split() for x in w) for k, v in STOP.items()}
    b = max(s, key=s.get)
    return b if s[b] >= 3 else None

def assess(subject, body, claims, passport, ctx):
    """ctx: company, other_companies, language, authorized_prices, authorized_references, sender_name, product_version, current_version."""
    block, revise = [], []
    text = subject + "\n" + body
    known = {c["id"]: c for c in passport["claims"]}
    linked = [known[c["evidence_id"]]["text"] for c in claims if c.get("evidence_id") in known]
    if ctx["product_version"] != ctx["current_version"]: block.append("PRODUCT_VERSION_CHANGED")
    if GUARANTEE.search(text): block.append("GUARANTEE")
    if bad_reference(text, ctx.get("authorized_references", []), [ctx["company"], ctx["sender_name"]], ctx["language"]): block.append("UNPROVEN_REFERENCE")
    if any(money(p) not in {money(a) for a in ctx.get("authorized_prices", [])} for p in PRICE.findall(text)): block.append("UNAUTHORIZED_PRICE")
    for cl in claims:
        k = known.get(cl.get("evidence_id"))
        if not k: block.append("CLAIM_WITHOUT_EVIDENCE")
        elif cl["text"].strip(" .").lower() != k["text"].strip(" .").lower(): block.append("CLAIM_DIFFERS_FROM_EVIDENCE")
        elif k["status"] == "not_available": block.append("CLAIM_NOT_AVAILABLE")
        elif k["section"] == "benefits" and k["status"] != "supported": block.append("BENEFIT_NOT_PROVEN")
    if any(not any(n in l for l in linked) for n in NUM.findall(PRICE.sub("", text))): block.append("NUMBER_WITHOUT_EVIDENCE")
    rest = re.sub(re.escape(ctx["company"]), " ", text, flags=re.I)  # "Acme" inside "Acme Freight" is not another company
    if any(re.search(rf"\b{re.escape(o)}\b", rest, re.I) for o in ctx.get("other_companies", [])): block.append("OTHER_COMPANY_NAMED")
    if ctx["company"].lower() not in text.lower(): block.append("RECIPIENT_COMPANY_MISSING")
    if language(body) != ctx["language"]: revise.append("LANGUAGE")
    if claims and passport.get("written_in") not in (None, ctx["language"]): revise.append("CLAIMS_IN_OTHER_LANGUAGE")  # they are quoted word for word from the document
    if ctx["sender_name"].lower() not in body.lower(): revise.append("SENDER_NOT_NAMED")
    if not OPTOUT.search(body): revise.append("NO_OPT_OUT_LINE")
    if len(body.split()) > 120: revise.append("TOO_LONG")
    return dict(status="block" if block else "revise" if revise else "pass", reasons=sorted(set(block)) + revise, reviewer="rules-1")

def review(c, message_id, passport, ctx):
    """Judge the stored text and bind the result to exactly this text."""
    m = c.execute("SELECT * FROM messages WHERE id=%s FOR UPDATE", (message_id,)).fetchone()
    r = assess(m["subject"], m["body"], m["claims"], passport, ctx)
    c.execute("UPDATE messages SET qa_status=%s, qa_reasons=%s, qa_hash=%s WHERE id=%s", (r["status"], r["reasons"], content_hash(m["subject"], m["body"], m["claims"]), message_id))
    return r
