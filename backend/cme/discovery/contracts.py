"""Public contracts that end in some months: whoever supplies this today may have to bid again. From award notices of TED.
That is no proof of a need: the buyer can extend, stop or already have a new contract. So nothing here creates an opportunity, a decision or a contact (D-08 stays open)."""
import calendar, re
from datetime import date, datetime, timezone
from ..errors import CmeError
from . import adapters as A, sources

FROM, TO, PAGES, SIZE = 6, 18, 4, 250  # months ahead, own start values; at most 1000 notices of one search
FIELDS = ["publication-number", "notice-title", "buyer-name", "buyer-country", "publication-date", "form-type", "winner-name", "contract-duration-start-date-lot", "contract-duration-end-date-lot", "renewal-maximum-lot", "notice-identifier", "notice-version", "change-notice-version-identifier"]
# A supplier can be one person under their own name. Only a name with a legal form is kept; for the others the notice is the place to look.
FIRM = re.compile(r"(?<!\w)(gmbh|mbh|g\.m\.b\.h\.?|kgaa|ohg|gbr|sasu|sarl|ltd|limited|plc|llp|a/s|oyj|sp\. ?z ?o\. ?o\.?|zrt|nyrt|eood|university|universität|stiftung)(?!\w)", re.I)
END = r"(\s*\([^()]*\))?$"
# Letters with dots are initials too (A.S. Jansen): they count only as the last word.
DOTTED = re.compile(r"\s(a\.g\.|e\.v\.|s\.a\.s\.?|s\.à\.? ?r\.l\.?|s\.a\.r\.l\.?|s\.a\.|s\.r\.l\.?|s\.p\.a\.?|s\.l\.|s\.l\.u\.?|b\.v\.?|n\.v\.?|s\.r\.o\.?|a\.s\.|d\.o\.o\.?)" + END, re.I)
# Short forms are names too (Maria As, Jean de Sa): they count only as the last word and in their own spelling, and not in a short name that is all capitals.
SHORT = re.compile(r"(?<!\b[Dd][EeAaOo])\s(AG|KG|SE|SA|AB|AS|UG|eG|SL|SLU|BV|NV|SAS|SRL|SpA|SPA|Inc\.?|ApS|Oy|OY|Kft\.?|OOD|Lda\.?|SCOP)" + END)
def is_firm(name): return bool(FIRM.search(name) or DOTTED.search(name) or (m := SHORT.search(name)) and (m[1] in ("AG", "KG", "eG", "UG") or not name.isupper()))

def _months(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12); return date(y, m + 1, min(d.day, calendar.monthrange(y, m + 1)[1]))

def prepare(q, country, today=None):
    """Refuse a bad search before any work starts. The words and codes follow the rules of the tender search."""
    r = sources.route(sources.load(), "demand", country)
    if r["decision"] != "allow" or r["source"] != "ted": raise CmeError("policy_denied", f"no permitted source of award notices for {country}")
    lo, hi = q.get("from_months", FROM), q.get("to_months", TO)
    if not (0 <= lo < hi <= 60): raise CmeError("invalid_schema", "months: 0 to 60, the first smaller than the second")
    given = {k: q[k] for k in ("cpv", "words") if q.get(k)}; full = A.prepare("ted", given, country); t = today or datetime.now(timezone.utc).date()
    return given | dict(country=full["country"], ends_from=_months(t, lo).isoformat(), ends_to=_months(t, hi).isoformat())

def body(q, page=1):
    d = lambda k: date.fromisoformat(q[k]).strftime("%Y%m%d")
    what = " AND ".join(A.ted_words(q.get("cpv"), q.get("words") or []))
    return dict(query=f"{what} AND buyer-country={q['country']} AND form-type=result AND contract-duration-end-date-lot>={d('ends_from')} AND contract-duration-end-date-lot<={d('ends_to')} SORT BY publication-date DESC", fields=FIELDS, limit=SIZE, page=page, scope="ALL")

def _days(v):
    out = []
    for x in v or []:
        try: out.append(date.fromisoformat(str(x)[:10]))
        except ValueError: pass
    return out

def read(d, q):
    """One row per notice: the earliest end inside the asked months. Lots with another end are left out, so a lot that ends in ten years does not hide one that ends next year."""
    if d.get("timedOut"): raise CmeError("provider_unavailable", "TED stopped the search early; the list is not complete")
    # the question asks for a result notice with an end date, so an answer without these fields is a changed format and no empty list
    lo, hi, rows = date.fromisoformat(q["ends_from"]), date.fromisoformat(q["ends_to"]), []
    for n in d["notices"]:
        starts, ends = _days(n.get("contract-duration-start-date-lot")), _days(n["contract-duration-end-date-lot"]); inside = sorted(x for x in ends if lo <= x <= hi)
        if not inside or n["form-type"] != "result": continue
        names = n.get("winner-name") or {}; names = {" ".join(str(x).split())[:200] for v in (names.values() if isinstance(names, dict) else [names]) for x in (v if isinstance(v, list) else [v]) if x}
        firms = sorted(x for x in names if is_firm(x)); more = [int(x) for x in n.get("renewal-maximum-lot") or [] if re.fullmatch(r"\d{1,3}", str(x))]
        ident = str(A._first(n.get("notice-identifier")) or ""); ver = str(A._first(n.get("notice-version")) or "1")
        rows.append(dict(locator=f"https://ted.europa.eu/en/notice/{n['publication-number']}", buyer=str(A._first(n["buyer-name"], "deu", "eng", "fra"))[:300], title=str(A._first(n.get("notice-title"), "eng") or "")[:500] or None, suppliers=firms[:20], unnamed=len(firms) < len(names) or not names,
                         start=min(starts).isoformat() if len(starts) == 1 else None, end=inside[0].isoformat(), renewals=max(more) if more else None, published=n["publication-date"][:10], id=f"{ident}-{int(ver) if ver.isdecimal() else 1:02d}", several=len(ends) > 1, changes=str(A._first(n.get("change-notice-version-identifier")) or "")))
    return rows

def collect(q, passport, fetch):
    import json
    rows, seen, total = [], 0, None
    for page in range(1, PAGES + 1):
        raw = fetch("POST", "https://api.ted.europa.eu/v3/notices/search", set(passport["hosts"]), json=body(q, page))
        try: d = json.loads(raw); rows += read(d, q); n = len(d["notices"]); total = int(d["totalNoticeCount"])
        except (KeyError, TypeError, ValueError, AttributeError) as e: raise CmeError("schema_drift", f"ted awards {type(e).__name__}")
        seen += n
        if not n or seen >= total: break
    old = {r["changes"] for r in rows if r["changes"]}
    rows = [r for r in rows if r["id"] not in old and r["id"][:36] not in {x for x in old if len(x) == 36} and r["locator"].rsplit("/", 1)[1] not in old]  # a corrected notice counts once
    return list({(r["locator"], r["end"]): r for r in rows}.values()), seen, total

def save(c, ws, product_id, country, task_id, rows, at):
    for r in rows:
        c.execute("""INSERT INTO expiring_contracts(workspace_id,product_id,country,search_id,source_id,source_locator,buyer,title,suppliers,supplier_unnamed,starts_on,ends_on,renewals,several_lots,published_on,read_at) VALUES (%s,%s,%s,%s,'ted',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (workspace_id,product_id,source_locator,ends_on) DO UPDATE SET search_id=excluded.search_id, read_at=excluded.read_at, buyer=excluded.buyer, title=excluded.title, suppliers=excluded.suppliers, supplier_unnamed=excluded.supplier_unnamed, renewals=excluded.renewals, several_lots=excluded.several_lots WHERE excluded.search_id=expiring_contracts.search_id OR (SELECT created_at FROM tasks WHERE id=excluded.search_id)>coalesce((SELECT created_at FROM tasks WHERE id=expiring_contracts.search_id),'-infinity')""",
                  (ws, product_id, country, task_id, r["locator"], r["buyer"], r["title"], r["suppliers"], r["unnamed"], r["start"], r["end"], r["renewals"], r["several"], r["published"], at))

def current(c, product_id=None):
    """The last finished search for each product and country, the nearest end first. Also a search without a result replaces the one before."""
    last = c.execute("""SELECT DISTINCT ON (t.input->>'product_id', t.input->>'country') t.id, t.input->>'product_id' product_id, p.name product, t.input->>'country' country, t.output, t.updated_at FROM tasks t JOIN products p ON p.id::text=t.input->>'product_id'
        WHERE t.capability='contract.expiring' AND t.status='completed' AND (%s::text IS NULL OR t.input->>'product_id'=%s) ORDER BY t.input->>'product_id', t.input->>'country', t.created_at DESC""", (product_id and str(product_id),) * 2).fetchall()
    rows = c.execute("SELECT id, search_id, source_locator url, buyer, title, suppliers, supplier_unnamed, starts_on, ends_on, renewals, several_lots, published_on FROM expiring_contracts WHERE search_id=ANY(%s) AND hidden_at IS NULL AND ends_on>=current_date ORDER BY ends_on, buyer, id", ([x["id"] for x in last],)).fetchall()
    return [dict(product_id=x["product_id"], product=x["product"], country=x["country"], read=x["output"]["read"], available=x["output"]["available"], incomplete=x["output"]["incomplete"], ends_from=x["output"]["ends_from"], ends_to=x["output"]["ends_to"], contracts=[{k: v for k, v in r.items() if k != "search_id"} for r in rows if r["search_id"] == x["id"]]) for x in last]

def hide(c, ws, i):
    if not c.execute("UPDATE expiring_contracts SET hidden_at=now() WHERE id=%s AND hidden_at IS NULL", (i,)).rowcount: raise CmeError("not_found", "contract")
