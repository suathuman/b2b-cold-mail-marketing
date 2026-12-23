"""National sources beside TED and GLEIF: company registers of Norway and Switzerland, tenders of the United Kingdom.
Names of contact persons, mail addresses and telephone numbers in the answers are never passed on."""
import re, time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from ..errors import CmeError
from .entity import register_id

WORD = re.compile(r"[^\W_][\w -]{1,58}[^\W_]")
def bad(why): return CmeError("invalid_schema", why)
def words_of(q, source):
    w = q.get("words") or []
    if not isinstance(w, list) or len(w) > 5 or not all(isinstance(x, str) and WORD.fullmatch(x) for x in w): raise bad(f"{source} words: 1 to 5 terms of 3 to 60 letters, digits, spaces or hyphens")
    return w
def only(q, *known):
    if x := sorted(set(q) - {*known, "country", "limit"}): raise bad("unknown field in the query: " + ", ".join(x))
def limit_of(q, most): return min(max(int(q.get("limit", 50)), 1), most)

def clean(text, most=700):
    """Text without mail addresses and telephone numbers."""
    text = re.sub(r"[^\s@]{1,100}@[^\s@]{1,200}", "[removed]", " ".join(text[:5000].split())); text = re.sub(r"(?<!\w)(?<!\d[.,])(?!\d{1,2}\.\d{1,2}\.\d{2,4}(?!\d))(?:\+|00|0)\d[\d ()/.-]{6,18}\d(?!\w)", "[removed]", text)
    return text[:most] + ("..." if len(text) > most else "")

class Brreg:
    """Norwegian companies by industry code and size. Sole traders (ENK) are left out: their data is personal data."""
    id, version = "brreg", "1.0.0"
    def request(self, q):
        only(q, "nace", "name", "employees_min", "employees_max"); p = dict(konkurs="false", size=limit_of(q, 100))
        if q.get("country", "NO") != "NO" or not (q.get("nace") or q.get("name")): raise bad("Norwegian register: give nace, name or both")
        if q.get("nace"):
            if not re.fullmatch(r"\d\d(\.\d{1,3})?", str(q["nace"])): raise bad("nace looks like 62 or 62.100")
            p["naeringskode"] = q["nace"]
        if q.get("name"): p["navn"] = str(q["name"])[:100]
        for k, n in (("employees_min", "fraAntallAnsatte"), ("employees_max", "tilAntallAnsatte")):
            if q.get(k) is not None: p[n] = int(q[k])
        return "GET", "https://data.brreg.no/enhetsregisteret/api/enheter?" + urlencode(p), None
    def available(self, d): return d["page"]["totalElements"]
    def normalize(self, d, q=None):
        from .adapters import Record
        d["page"]["totalElements"]
        for e in (d.get("_embedded") or {}).get("enheter", []):
            form = e["organisasjonsform"]["kode"]
            if form == "ENK" or e.get("konkurs") or e.get("underAvvikling"): continue
            nr, at = e["organisasjonsnummer"], e.get("forretningsadresse") or {}; known = dict(city=at.get("poststed"), legal_form=form, nace=(e.get("naeringskode1") or {}).get("kode"), employees=e["antallAnsatte"] if isinstance(e.get("antallAnsatte"), int) and e.get("harRegistrertAntallAnsatte", True) else None, website=e.get("hjemmeside"))
            yield Record(source_id="brreg", source_record_id=nr, name=e["navn"], country="NO", registry_id=register_id("NO", nr, "RA000472"), kind="company_identity", locator=f"https://data.brreg.no/enhetsregisteret/api/enheter/{nr}", attributes={k: v for k, v in known.items() if v is not None})

class Zefix:
    """Swiss companies by words of their purpose. The register has no industry code and no number of employees. Sole traders (0101) are left out."""
    id, version = "lindas_zefix", "1.0.0"
    def request(self, q):
        only(q, "words", "name"); words = words_of(q, "Zefix"); name = q.get("name")
        if q.get("country", "CH") != "CH" or not (words or name) or (name and not WORD.fullmatch(str(name))): raise bad("Swiss register: give words from the purpose (in the language of the company), name or both")
        has = lambda v, w: f'CONTAINS(LCASE({v}),"{w.lower()}")'  # WORD has no quote, no backslash and no bracket
        where = (f"FILTER({' || '.join(has('?desc', w) for w in words)}) " if words else "") + (f"FILTER({has('?name', name)}) " if name else "")
        s = ("PREFIX s:<http://schema.org/> PREFIX a:<https://schema.ld.admin.ch/> SELECT ?c (MIN(?name) AS ?n) (MIN(?uid) AS ?u) (MIN(?form) AS ?f) (MIN(?loc) AS ?l) (MIN(?desc) AS ?d) FROM <https://lindas.admin.ch/foj/zefix> WHERE "
             "{ ?c a a:ZefixOrganisation ; s:legalName ?name ; s:description ?desc ; s:identifier ?i ; s:additionalType ?form . ?i s:value ?uid . OPTIONAL { ?c s:address ?x . ?x s:addressLocality ?loc } "
             f'FILTER(STRSTARTS(STR(?uid),"CHE")) FILTER(?form != <https://ld.admin.ch/ech/97/legalforms/0101>) {where}}} GROUP BY ?c ORDER BY ?c LIMIT {limit_of(q, 200)}')
        return "GET", "https://ld.admin.ch/query?query=" + quote(s, safe=""), None
    def normalize(self, d, q=None):
        from .adapters import Record
        for b in d["results"]["bindings"]:
            if "c" not in b: continue
            v = {k: x["value"] for k, x in b.items()}; c, form = v["c"], v["f"].rsplit("/", 1)[-1]
            if not re.fullmatch(r"https://register\.ld\.admin\.ch/zefix/company/\d{1,9}", c): raise ValueError("unexpected company address")
            yield Record(source_id="lindas_zefix", source_record_id=c.rsplit("/", 1)[-1], name=v["n"], country="CH", registry_id=register_id("CH", v["u"], None), kind="company_identity", locator=c, attributes={k: x for k, x in dict(city=v.get("l"), legal_form=form, purpose=clean(v["d"], 400)).items() if x})

FORM = dict(planning="planning", planningUpdate="planning", planningCancellation="planning", tender="competition", tenderUpdate="competition", tenderAmendment="competition", tenderCancellation="competition")
AFTER = {"award", "awardUpdate", "awardCancellation", "contract", "contractUpdate", "contractAmendment", "contractCancellation", "contractTermination", "implementation", "implementationUpdate", "implementationTermination"}
class FindATender:
    """Open calls of the United Kingdom. The service cannot search for words, and its filter for the tender stage leaves out corrections and cancellations.
    So the notices of the period are read and filtered here, and the state of each match comes from the whole history of its procedure."""
    id, version, BASE, DAYS, PAGES, MATCHES = "fts", "1.0.0", "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages", 60, 20, 25
    PAUSE = .25  # seconds between two requests: on 2026-12-22 about 80 requests within ten minutes were answered with 429 and a wait of 120 s. The limit itself is not published
    SECONDS = 75  # a task has two minutes; what was not read by then is reported as incomplete
    def request(self, q):
        if "procedures" in q:
            only(q, "procedures")
            if not isinstance(q["procedures"], list) or not 0 < len(q["procedures"]) <= 20 or not all(re.fullmatch(r"ocds-h6vhtk-[0-9a-f]{6}", str(x)) for x in q["procedures"]): raise bad("bad Find a Tender procedure list")
            return "GET", f"{self.BASE}/{q['procedures'][0]}", None
        only(q, "words", "cpv", "since", "stage"); words = words_of(q, "Find a Tender"); cpv = str(q.get("cpv") or "")
        if q.get("country", "GB") != "GB" or q.get("stage", "open") != "open": raise bad("Find a Tender: country GB, open calls only")
        if not (words or cpv) or (cpv and not re.fullmatch(r"\d{2,8}", cpv)): raise bad("Find a Tender: give words (English), a cpv code of 2 to 8 digits, or both")
        since = datetime.strptime(str(q["since"]).replace("-", ""), "%Y%m%d") if q.get("since") else datetime.now(timezone.utc) - timedelta(days=self.DAYS)
        return "GET", self.BASE + "?" + urlencode(dict(updatedFrom=since.strftime("%Y-%m-%dT00:00:00"), stages="tender", limit=100)), None
    def _pages(self, get, url, most, until):
        """(releases, read to the end)"""
        out = []
        for _ in range(most):
            if time.monotonic() > until: return out, False
            time.sleep(self.PAUSE)
            d = get(url); out += d["releases"]; url = (d.get("links") or {}).get("next")
            if not url: return out, True
            if not url.startswith(self.BASE): raise ValueError("the next page is somewhere else")
        return out, False
    def _hit(self, r, q):
        t = r["tender"]; cpv = str(q.get("cpv") or ""); cpv = cpv[:2] + cpv[2:].rstrip("0"); text = " ".join(str(x) for x in (t.get("title"), t.get("description"), *(y for l in t.get("lots") or [] for y in (l.get("title"), l.get("description")))) if x)
        codes = [c.get("id") or "" for i in t.get("items") or [] for c in [i.get("classification") or {}, *(i.get("additionalClassifications") or [])]] + [(t.get("classification") or {}).get("id") or ""]
        return (not cpv or any(str(c).startswith(cpv) for c in codes)) and (not q.get("words") or any(re.search(r"(?<!\w)" + re.escape(w), text, re.I) for w in q["words"]))
    def gather(self, q, get):
        """(records, how many match in all or None when that is not known)"""
        full, until = True, time.monotonic() + self.SECONDS
        if "procedures" in q: ids = q["procedures"]
        else:
            found, full = self._pages(get, self.request(q)[1], self.PAGES, until); ids = list(dict.fromkeys(r["ocid"] for r in sorted(found, key=lambda r: r["date"], reverse=True) if self._hit(r, q)))
            most = min(limit_of(q, self.MATCHES), self.MATCHES); full &= len(ids) <= most; ids = ids[:most]
        out = []
        for x in ids:
            try: hist, whole = self._pages(get, f"{self.BASE}/{x}", 5, until + 15)
            except CmeError as e:
                if e.code != "rate_limited" or not out: raise
                full = False; break  # keep what was read; a retry would begin again from the first page
            full &= whole and bool(hist)
            if whole: out += self.history(hist)  # half a history can hide a cancellation
            if time.monotonic() > until: full &= x == ids[-1]; break
        return out, len(out) if full else None
    def history(self, releases):
        """One record for each notice of one procedure. A correction or a cancellation is about the call before it."""
        from .adapters import Record
        out, call = [], None
        for r in sorted(releases, key=lambda r: (datetime.fromisoformat(r["date"]), r["id"])):
            tags, t = r["tag"], r.get("tender") or {}; forms = {FORM.get(x) or ("result" if x in AFTER else None) for x in tags}
            if None in forms or not forms: raise ValueError("unknown kind of notice")
            form = "competition" if "competition" in forms else "result" if "result" in forms else "planning"; at = datetime.fromisoformat(r["date"]).astimezone(timezone.utc)
            if not re.fullmatch(r"\d{1,8}-\d{4}", r["id"]): raise ValueError("unexpected number")
            some = "tenderCancellation" in tags and any(l.get("status") == "active" for l in t.get("lots") or [])  # only a part ends: a warning, the call stays visible
            dead = "tenderCancellation" in tags and not some or form == "competition" and t.get("status") in ("cancelled", "withdrawn", "unsuccessful")
            over = form == "competition" and not dead and t.get("status") == "complete"  # finished: an earlier date does not count any more
            ends = [dict(at=datetime.fromisoformat(x).astimezone(timezone.utc).isoformat(), kind=k, time=True) for k, x in (("request", t.get("expressionOfInterestDeadline")), ("tender", (t.get("tenderPeriod") or {}).get("endDate"))) if x] if form == "competition" and not over else []
            ends.sort(key=lambda x: x["at"]); val = t.get("value") or {}; amount = val.get("amountGross") or val.get("amount"); url = next((u for u in [t.get("submissionMethodDetails"), *(d.get("url") for d in t.get("documents") or [])] if isinstance(u, str) and re.fullmatch(r"https://[^\s\"'<>]{4,400}", u)), None)
            detail = dict(procedure_id=r["ocid"], form=form) | (dict(description=clean(t["description"])) if t.get("description") else {}) | (dict(value=round(amount), currency=val["currency"]) if isinstance(amount, (int, float)) and amount > 1 and re.fullmatch("[A-Z]{3}", str(val.get("currency"))) else {}) | (dict(url=url) if url else {}) | (dict(procedure=t["procurementMethod"]) if re.fullmatch(r"[a-z-]{2,30}", str(t.get("procurementMethod"))) else {}) \
                | (dict(state="cancelled") if dead else dict(state="cancel_intent") if some else {}) | (dict(result=True) if form == "result" else {}) | (dict(over=True) if over else {}) | (dict(deadlines=ends) if ends else {}) | (dict(changes=call) if call and form == "competition" else {})
            if form == "competition": call = r["id"]
            who = next(p for p in r["parties"] if "buyer" in (p.get("roles") or [])); lang = sorted({x for x in (t.get("submissionTerms") or {}).get("languages") or [r.get("language") or "en"] if re.fullmatch("[a-z]{2}", x)})
            out.append(Record(source_id="fts", source_record_id=r["id"], name=who["name"], country=(who.get("address") or {}).get("country") or "GB", kind="tender", title=t.get("title") and clean(t["title"], 500), event_at=at.isoformat(), expires_at=at.isoformat() if dead or form != "competition" else max((x["at"] for x in ends), default=None),
                              locator=f"https://www.find-tender.service.gov.uk/Notice/{r['id']}", attributes=dict(languages=lang) if lang else {}, detail=detail))
        return out
