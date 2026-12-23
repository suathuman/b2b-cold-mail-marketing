"""The day somebody is back, read from an absence notice. Only a proposal for a person. A day that can be read in two ways, or that lies outside the next months, is not proposed; of several the latest counts."""
import re, unicodedata
from datetime import date, timedelta

MONTHS = ("january jan januar janner janvier janv ocak", "february feb februar fevrier fevr subat", "march mar marz maerz mrz mars mart", "april apr avril avr nisan", "may mai mayis", "june jun juni juin haziran", "july jul juli juillet juil temmuz", "august aug aout agustos",
          "september sep sept septembre eylul", "october oct oktober okt octobre ekim", "november nov novembre kasim", "december dec dezember dez decembre aralik")
M = {w: i for i, x in enumerate(MONTHS, 1) for w in x.split()}; NAME = "|".join(sorted(M, key=len, reverse=True))
DATE = re.compile(rf"(?<![\w.,/-])(?:(?P<iso>\d{{4}}-\d\d?-\d\d?)|(?P<d1>\d\d?)(?:\.|st|nd|rd|th|er)? ?(?:of )?(?P<m1>{NAME})\b\.?(?:,? (?P<y1>\d{{4}}))?|(?P<m2>{NAME})\.? (?P<d2>\d\d?)(?:st|nd|rd|th)?\b(?:,? (?P<y2>\d{{4}}))?"
                  r"|(?P<d3>\d\d?)\. ?(?P<m3>\d\d?)(?:\. ?(?P<y3>\d{4}|\d\d)?)?(?! ?(?:uhr|h\b))|(?P<d4>\d\d?)/(?P<m4>\d\d?)/(?P<y4>\d{4}|\d\d))(?![\d/:])")
LAST = r"(?:until|till|through|thru|up to|bis(?: einschlie(?:ss|ß)lich| inkl\.?| zum| und mit)*|jusqu'?(?: ?au| ?a)?|jusqu'au)(?: (?:and including|including|the|dem|le|on))*\s*$"  # the day after it is the last day away
LAST_AFTER = r"^(?:'?\w{0,3})?(?: tarihin?e| gunune| aksamina)? (?:dahil )?(?:kadar|degin|dek)\b"
TO = r"(?:\bto|\bau|\bbis|-|–)(?: the| le| zum)?\s*$"
BACK = r"\bback\b|\breturn|\bavailable again|\bzuruck|\bwieder\b|\bruckkehr|\bretour\b|\bdon(?:ecegi|uyor|us)|\bitibar|\ba partir du\b"

NUMBER = r"\b(?:version|release|chapter|kapitel|nr|no|punkt|surum|v)\.? ?$"  # "version 5.1" is no day

def _plain(t):
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", t).replace("’", "'").replace("ı", "i")); return " ".join("".join(ch for ch in t if not unicodedata.combining(ch)).lower().split())

def _day(m, today):
    """A date, or None when it is no day or can be read in two ways."""
    g = m.groupdict()
    if g["iso"]: y, mo, d = map(int, g["iso"].split("-"))
    else:
        i = next(i for i in "1234" if g["d" + i]); d = int(g["d" + i]); mo = M[g["m" + i]] if i in "12" else int(g["m" + i]); y = g["y" + i] and int(g["y" + i])
        if i == "4" and (d <= 12 and mo <= 12 and d != mo): return None
        if i == "4" and mo > 12: d, mo = mo, d
    if y is not None and y < 100: y += 2000
    try: return date(y, mo, d) if y else next(x for x in (date(today.year + k, mo, d) for k in (0, 1)) if x >= today)
    except (ValueError, StopIteration): return None

def back_on(text, today, most=365):
    days = []
    for u in re.split(r"(?<=[a-z\d]{3}[.!?])\s+(?=\D)", _plain(text[:20_000])):
        found = list(DATE.finditer(u[:2000]))
        for i, m in enumerate(found):
            before, after = u[max(0, m.start() - 40):m.start()], u[m.end():m.end() + 40]
            if re.search(NUMBER, before): continue
            last = re.search(LAST, before) or re.search(LAST_AFTER, after) or i and re.search(TO, u[found[i - 1].end():m.start()])
            if not last and not re.search(BACK, u): continue
            d = _day(m, today)
            if d is None: return None  # one day that is not certain makes the others uncertain
            if not (m["iso"] or m["y1"] or m["y2"] or m["y3"] or m["y4"]) and d - today > timedelta(days=180): return None  # without a year: more likely a day that has passed
            days.append(d + timedelta(days=1) if last else d)
    best = max(days, default=None)
    return best if best and timedelta(0) < best - today <= timedelta(days=most) else None
