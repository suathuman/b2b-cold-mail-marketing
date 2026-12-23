"""Provider adapters for TED and GLEIF. Unexpected data is quarantined, never repaired by guessing."""
import hashlib, json, re
from datetime import datetime, timedelta, timezone
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from ..errors import CmeError
from ..guardian import egress
from ..intelligence.languages import code
from .entity import register_id, swiss_uid

class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str; source_record_id: str; name: str = Field(min_length=1); country: str = Field(pattern="^[A-Z]{2}$")
    registry_id: str | None = None; kind: str; title: str | None = None; event_at: str | None = None; expires_at: str | None = None; locator: str; attributes: dict = {}; detail: dict = {}

ISO3 = dict(DEU="DE", CHE="CH", AUT="AT", FRA="FR", ITA="IT", NLD="NL", BEL="BE", ESP="ES", POL="PL", SWE="SE", DNK="DK", FIN="FI", NOR="NO", IRL="IE", PRT="PT", CZE="CZ", LUX="LU", GRC="GR", HUN="HU", ROU="RO", BGR="BG", HRV="HR", SVN="SI", SVK="SK", EST="EE", LVA="LV", LTU="LT", CYP="CY", MLT="MT", LIE="LI", ISL="IS")

def _first(v, *langs):
    if isinstance(v, dict): v = next((v[l] for l in langs if l in v), next(iter(v.values()), None))
    return v[0] if isinstance(v, list) and v else v

def _day_end(x):
    """'2026-10-19+02:00' ends with that day in that time zone. TED gives the hour in another field; the whole day counts here."""
    m = re.fullmatch(r"(\d{4}-\d\d-\d\d)(Z|[+-]\d\d:\d\d)?", x)
    if not m: raise ValueError("bad date")
    return datetime.fromisoformat(m[1] + "T23:59:59" + (m[2] or "Z").replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()

# TED leaves the old deadline in a cancelled notice. "cancel-intent" is used for real cancellations and for planned changes alike, so it only warns.
STATE = {"cancel": "cancelled", "cancel-intent": "cancel_intent", "susp-review": "suspended"}
UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
def _detail(n):
    """What a person needs to decide on a bid. Mail addresses and telephone numbers in the text are not kept. Missing or odd values stay out."""
    text = _first(n.get("description-proc"), "deu", "eng", "fra"); out = {}
    if isinstance(text, str) and text.strip():
        text = re.sub(r"[^\s@]{1,100}@[^\s@]{1,200}", "[removed]", " ".join(text[:5000].split())); text = re.sub(r"(?<![\w.,])(?:\+|00|0)\d[\d ()/-]{6,18}\d(?![\w])", "[removed]", text); out["description"] = text[:700] + ("..." if len(text) > 700 else "")
    v, cur = _first(n.get("estimated-value-proc")), _first(n.get("estimated-value-cur-proc"))
    if re.fullmatch(r"\d{1,13}(\.\d{1,4})?", str(v or "")) and re.fullmatch(r"[A-Z]{3}", str(cur or "")) and float(v) > 1: out |= dict(value=round(float(v)), currency=cur)
    for f in ("document-url-lot", "submission-url-lot"):
        u = _first(n.get(f))
        if isinstance(u, str) and re.fullmatch(r"https://[^\s\"'<>]{4,400}", u): out["url"] = u; break
    if isinstance(n.get("procedure-type"), str) and re.fullmatch(r"[a-z-]{2,30}", n["procedure-type"]): out["procedure"] = n["procedure-type"]
    if UUID.fullmatch(str(_first(n.get("procedure-identifier")) or "")): out["procedure_id"] = _first(n["procedure-identifier"])
    if UUID.fullmatch(str(_first(n.get("notice-identifier")) or "")): out["id"] = f'{_first(n["notice-identifier"])}-{int(ver) if str(ver := _first(n.get("notice-version"))).isdecimal() else 1:02d}'  # the version belongs to it: changes can keep the identifier
    if x := re.fullmatch(r"([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?:-\d\d)?)|(\d{1,8}-\d{4})", str(_first(n.get("change-notice-version-identifier")) or "")): out["changes"] = x[2] or (x[1] if len(x[1]) > 36 else x[1] + "-01")  # the notice that this one changes or cancels
    if s := STATE.get(_first(n.get("change-reason-code"))): out["state"] = s
    if re.fullmatch(r"[a-z-]{2,30}", str(n.get("form-type"))): out["form"] = n["form-type"]
    if n.get("form-type") == "result": out["result"] = True
    return out

def _deadlines(n):
    """Every deadline of the lots, earliest first. Without a readable time for each lot the end of the day is stored and marked as time unknown."""
    out = {}
    for kind in ("tender", "request"):
        days, times = n.get(f"deadline-receipt-{kind}-date-lot") or [], n.get(f"deadline-receipt-{kind}-time-lot") or []
        for i, day in enumerate(days):
            at, t = _day_end(day), re.match(r"([01]\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?:\.\d+)?(Z|[+-]\d\d:\d\d)?$", str(times[i])) if len(times) == len(days) else None
            if t: at = datetime.fromisoformat(f"{day[:10]}T{t[1]}:{t[2]}:00{(t[3] or day[10:] or 'Z').replace('Z', '+00:00')}").astimezone(timezone.utc).isoformat()
            out[(at, kind)] = dict(at=at, kind=kind, time=bool(t))
    return [out[k] for k in sorted(out)]

def ted_words(cpv, words):
    if not isinstance(words, list) or len(words) > 5 or not all(isinstance(w, str) and re.fullmatch(r"[^\W_][\w -]{1,58}[^\W_]", w) for w in words): raise CmeError("invalid_schema", "TED words: 1 to 5 terms of 3 to 60 letters, digits, spaces or hyphens")
    if not (cpv or words) or (cpv and not re.fullmatch(r"[0-9]{1,8}", str(cpv))): raise CmeError("invalid_schema", "bad TED query")
    return ([f"classification-cpv={cpv}"] if cpv else []) + (["(" + " OR ".join(f'{f}~"{w}"' for w in words for f in ("notice-title", "description-lot")) + ")"] if words else [])

PLAN_DAYS = 180  # an uncalibrated start value: how long a planning notice counts
class Ted:
    """Open calls for tender only, newest first. Award and planning notices are no demand; an unsorted query returns the oldest notices."""
    id, version = "ted", "1.9.0"
    FIELDS = ["publication-number", "notice-title", "buyer-name", "buyer-country", "publication-date", "official-language", "submission-language", "form-type", "deadline-receipt-tender-date-lot", "deadline-receipt-request-date-lot",
              "deadline-receipt-tender-time-lot", "deadline-receipt-request-time-lot", "description-proc", "estimated-value-proc", "estimated-value-cur-proc", "document-url-lot", "submission-url-lot", "procedure-type", "procedure-identifier", "change-reason-code", "notice-identifier", "notice-version", "change-notice-version-identifier"]
    def request(self, q):
        if "notices" in q and "procedures" in q: raise CmeError("invalid_schema", "ask for notices or for procedures, not for both")
        if "notices" in q:
            if not 0 < len(q["notices"]) <= 50 or not all(re.fullmatch(r"[0-9]{1,8}-[0-9]{4}", str(x)) for x in q["notices"]): raise CmeError("invalid_schema", "bad TED notice list")
            return "POST", "https://api.ted.europa.eu/v3/notices/search", dict(query=f"publication-number IN ({' '.join(q['notices'])})", fields=self.FIELDS, limit=50, page=1, scope="ACTIVE")
        if "procedures" in q:  # every notice of these procedures: changes, new deadlines, results
            if not 0 < len(q["procedures"]) <= 20 or not all(UUID.fullmatch(str(x)) for x in q["procedures"]): raise CmeError("invalid_schema", "bad TED procedure list")
            return "POST", "https://api.ted.europa.eu/v3/notices/search", dict(query=f"procedure-identifier IN ({' '.join(q['procedures'])}) SORT BY publication-date DESC", fields=self.FIELDS, limit=250, page=int(q.get("page", 1)), scope="ALL")
        """cpv, words or both. Words are searched in the title and the lot description only: in the full text they mostly hit payment terms and forms."""
        cpv, words, cc = q.get("cpv"), q.get("words") or [], q["country"]
        since, today = str(q["since"]).replace("-", ""), datetime.now(timezone.utc).strftime("%Y%m%d")
        if not (cc.isalpha() and len(cc) == 3 and since.isdigit()) or not (cpv or words) or (cpv and not re.fullmatch(r"[0-9]{1,8}", str(cpv))): raise CmeError("invalid_schema", "bad TED query")
        if q.get("stage", "open") not in ("open", "planning"): raise CmeError("invalid_schema", "TED stage is open or planning")
        return "POST", "https://api.ted.europa.eu/v3/notices/search", dict(query=" AND ".join(ted_words(cpv, words)) + f" AND buyer-country={cc.upper()} AND publication-date>={since} AND " + ("form-type=planning" if q.get("stage") == "planning" else f"form-type=competition AND (deadline-receipt-tender-date-lot>={today} OR deadline-receipt-request-date-lot>={today})") + " SORT BY publication-date DESC", fields=self.FIELDS, limit=min(int(q.get("limit", 20)), 250), page=1, scope="ACTIVE")
    def available(self, d): return d.get("totalNoticeCount")
    def normalize(self, d, q=None):
        if d.get("timedOut"): raise CmeError("provider_unavailable", "TED stopped the search early; the list is not complete")
        for n in d["notices"]:
            pid = n["publication-number"]; lang = n.get("submission-language") or n.get("official-language") or []; lang = sorted({code(x) for x in ([lang] if isinstance(lang, str) else lang)})  # languages the buyer accepts, else those of the official notice
            ends = _deadlines(n)
            plan = n.get("form-type") == "planning" and ((q or {}).get("stage") == "planning" or "procedures" in (q or {}))  # only when the person asked for plans or marked one
            if STATE.get(_first(n.get("change-reason-code"))) == "cancelled": end = n["publication-date"][:10] + "T00:00:00+00:00"
            elif plan: end = (datetime.fromisoformat(n["publication-date"][:10]).replace(tzinfo=timezone.utc) + timedelta(days=PLAN_DAYS)).isoformat()
            elif n.get("form-type", "competition") != "competition": end = n["publication-date"][:10] + "T00:00:00+00:00"  # already awarded, or only planned
            else: end = max((x["at"] for x in ends), default=None)
            yield Record(source_id="ted", source_record_id=pid, name=_first(n["buyer-name"], "deu", "eng", "fra"), country=ISO3[_first(n["buyer-country"])], kind="plan" if plan else "tender",
                         title=_first(n["notice-title"], "eng"), event_at=n["publication-date"][:10], expires_at=end, locator=f"https://ted.europa.eu/en/notice/{pid}", attributes=dict(languages=lang) if lang else {}, detail=_detail(n) | (dict(deadlines=ends[:200]) if ends else {}))

class Gleif:
    id, version = "gleif", "1.0.0"
    def request(self, q):
        cc = q["country"]
        if not (cc.isalpha() and len(cc) == 2): raise CmeError("invalid_schema", "bad country")
        from urllib.parse import urlencode
        p = {"filter[entity.legalAddress.country]": cc.upper(), "filter[entity.status]": "ACTIVE", "page[size]": min(int(q.get("limit", 20)), 50)}
        if q.get("name"): p["filter[entity.legalName]"] = str(q["name"])[:100]
        return "GET", "https://api.gleif.org/api/v1/lei-records?" + urlencode(p), None
    def normalize(self, d, q=None):
        for r in d["data"]:
            e = r["attributes"]["entity"]; cc = e["legalAddress"]["country"]; reg = e.get("registeredAs")
            yield Record(source_id="gleif", source_record_id=r["id"], name=e["legalName"]["name"], country=cc, registry_id=register_id(cc, reg, (e.get("registeredAt") or {}).get("id")), kind="company_identity",
                         locator=f"https://search.gleif.org/#/record/{r['id']}", attributes=dict(lei=r["id"], city=e["legalAddress"].get("city"), status=e.get("status")))

class Lever:
    """Open jobs of one named company. The caller supplies the board name; nothing is guessed."""
    id, version, LIMIT = "lever", "1.0.0", 100
    def request(self, q):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", q["site"]) or not re.fullmatch("[A-Z]{2}", q["country"]) or not q["company"].strip(): raise CmeError("invalid_schema", "bad Lever query")
        return "GET", f"https://api.lever.co/v0/postings/{q['site']}?mode=json&limit={self.LIMIT}", None
    def normalize(self, d, q=None):
        if not isinstance(d, list): raise TypeError
        for j in d:
            yield Record(source_id="lever", source_record_id=j["id"], name=q["company"], country=q["country"], kind="job", title=j["text"], event_at=datetime.fromtimestamp(j["createdAt"] / 1000, timezone.utc).date().isoformat(), locator=j["hostedUrl"])

from .registers import Brreg, FindATender, Zefix, limit_of
ADAPTERS = {a.id: a for a in (Ted(), Gleif(), Lever(), FindATender(), Brreg(), Zefix())}

def prepare(source_id, q, country):
    """Fill in what a caller from another project cannot know (three-letter country code, start date) and refuse a bad query before any work starts."""
    if source_id == "ted" and not {"notices", "procedures"} & set(q):
        given = str(q.get("country") or country).upper()
        q = dict(since=(datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y%m%d"), limit=100) | q | dict(country=next((k for k, v in ISO3.items() if v == given), given))
        if ISO3.get(q["country"]) != country: raise CmeError("invalid_schema", f"the query asks for {q['country']}, the goal for {country}")
    elif source_id in ("gleif", "fts", "brreg", "lindas_zefix") and not {"notices", "procedures"} & set(q):
        q = dict(country=country) | q
        if q["country"] != country: raise CmeError("invalid_schema", f"the query asks for {q['country']}, the goal for {country}")
    _request(ADAPTERS[source_id], q); return q

def _request(a, q):
    try: return a.request(q)
    except (KeyError, AttributeError, TypeError, ValueError) as e: raise CmeError("invalid_schema", f"{a.id} query: {type(e).__name__} {e}")  # retrying cannot help

def partial(source_id, query, records, total):
    """The answer is known, or likely, to be only a part of what the source has."""
    if source_id == "lindas_zefix": return len(records) >= limit_of(query, 200)
    if total is None: return hasattr(ADAPTERS[source_id], "gather")
    asked = dict(brreg=limit_of(query, 100), gleif=min(int(query.get("limit", 20)), 50)).get(source_id, len(records))  # these leave out some records on purpose, so the page counts and not what is left of it
    return total > asked

def parse(adapter, raw: bytes, query=None):
    """Whole-batch validation. Any drift raises schema_drift with a hash, without the content."""
    try:
        return list(adapter.normalize(json.loads(raw), query))
    except (KeyError, TypeError, ValueError, OverflowError, AttributeError, ValidationError) as e:
        raise CmeError("schema_drift", f"{adapter.id} {type(e).__name__} sha256={hashlib.sha256(raw).hexdigest()}")

PAGES = 8  # of 250 notices
def collect(source_id, passport, query, fetch=egress.fetch):
    a = ADAPTERS[source_id]; m, url, body = _request(a, query)
    if hasattr(a, "gather"):  # a source that needs several requests for one answer. The total is None when not everything was read
        at, last = datetime.now(timezone.utc), [b""]
        def get(u): last[0] = fetch("GET", u, set(passport["hosts"])); return json.loads(last[0])
        try: recs, total = a.gather(query, get)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError, StopIteration, ValidationError) as e: raise CmeError("schema_drift", f"{a.id} {type(e).__name__} sha256={hashlib.sha256(last[0]).hexdigest()}")
        return recs, at, total
    at = datetime.now(timezone.utc); raw = fetch(m, url, set(passport["hosts"]), json=body); recs = parse(a, raw, query); total = a.available(json.loads(raw)) if hasattr(a, "available") else None  # how many the source has in all, if it says so
    for page in range(2, PAGES + 1):  # a history counts only when all of it was read
        if source_id != "ted" or "procedures" not in query or total is None or len(recs) >= total: break
        m, url, body = _request(a, query | dict(page=page)); more = parse(a, fetch(m, url, set(passport["hosts"]), json=body), query); known = {r.locator for r in recs}; recs += [r for r in more if r.locator not in known]
        if not more: break
    return recs, at, total

def snapshot(c, ws, passport, source_id, query, records, observed_at, task_id):
    """Remember a complete list of open jobs, so that a missing job can later count as closed."""
    from psycopg.types.json import Jsonb
    if source_id != "lever" or len(records) >= Lever.LIMIT: return []  # an incomplete list proves nothing about missing jobs
    row = c.execute("SELECT id FROM companies WHERE country=%s AND name=%s AND registry_id IS NULL", (query["country"], query["company"])).fetchone()
    if not row: return []
    c.execute("INSERT INTO evidence(workspace_id,task_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,adapter_version) VALUES (%s,%s,%s,'job_snapshot',%s,'observation','verified','lever',%s,%s,'lever','live','{internal_research}',%s,%s)",
              (ws, task_id, str(row["id"]), Jsonb(len(records)), passport["policy_version"], f"https://jobs.lever.co/{query['site']}", observed_at, Lever.version))
    return [str(row["id"])]

def store(c, ws, passport, records, observed_at, data_mode, task_id=None):
    """Upsert by official number. Records without one stay separate. Every company gets evidence."""
    from psycopg.types.json import Jsonb
    from .sources import require
    require(passport, "persist")
    ids, urls = [], sorted({r.locator for r in records if r.kind in ("tender", "plan")}); at = observed_at if isinstance(observed_at, datetime) else datetime.fromisoformat(observed_at)
    group = lambda f: "call" if f in ("tender", "plan") else f  # a plan that becomes a call, or the other way round, is a change
    last = {(x["source_locator"], x["g"]): x for x in c.execute("SELECT DISTINCT ON (source_locator, g) * FROM (SELECT source_locator, CASE WHEN field IN ('tender','plan') THEN 'call' ELSE field END g, field, entity, value, event_at, expires_at, adapter_version, source_policy_version, observed_at FROM evidence WHERE source_locator=ANY(%s)) q ORDER BY source_locator, g, observed_at DESC", (urls,)).fetchall()} if urls else {}
    read = {x["source_locator"]: x["read_at"] for x in c.execute("SELECT source_locator, read_at FROM notice_reads WHERE source_locator=ANY(%s)", (urls,)).fetchall()}
    for u in urls: c.execute("INSERT INTO notice_reads(workspace_id,source_locator,read_at) VALUES (%s,%s,%s) ON CONFLICT (workspace_id,source_locator) DO UPDATE SET read_at=greatest(notice_reads.read_at,excluded.read_at)", (ws, u, at))
    day = lambda x: x if x is None or isinstance(x, datetime) else datetime.fromisoformat(x) if len(x) > 10 else c.execute("SELECT %s::timestamptz t", (x,)).fetchone()["t"]
    for r in records:
        if r.registry_id:
            row = c.execute("SELECT merged_into AS id, false AS new FROM companies WHERE country=%s AND registry_id=%s AND merged_into IS NOT NULL", (r.country, r.registry_id)).fetchone() or c.execute("INSERT INTO companies(workspace_id,country,registry_id,name,data_mode,attributes) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,country,registry_id) WHERE registry_id IS NOT NULL AND merged_into IS NULL DO UPDATE SET name=excluded.name, attributes=excluded.attributes||companies.attributes RETURNING id, (xmax=0) AS new",
                            (ws, r.country, r.registry_id, r.name, data_mode, Jsonb(r.attributes))).fetchone()
        else:
            row = c.execute("SELECT coalesce(merged_into,id) AS id, false AS new FROM companies WHERE country=%s AND name=%s AND (registry_id IS NULL OR EXISTS (SELECT 1 FROM companies m WHERE m.merged_into=companies.id)) ORDER BY created_at LIMIT 1", (r.country, r.name)).fetchone() or \
                  c.execute("INSERT INTO companies(workspace_id,country,name,data_mode,attributes) VALUES (%s,%s,%s,%s,%s) RETURNING id, true AS new", (ws, r.country, r.name, data_mode, Jsonb(r.attributes))).fetchone()
        lang = r.attributes.get("languages")
        if lang: c.execute("UPDATE companies SET attributes=jsonb_set(attributes,'{languages}',(SELECT jsonb_agg(DISTINCT x) FROM jsonb_array_elements(coalesce(attributes->'languages','[]')||%s) x)) WHERE id=%s", (Jsonb(lang), row["id"]))
        for f, v in (*([("language", lang)] if lang else []), *([("tender_detail", r.detail)] if r.detail else []), ("identity", r.name), {"tender": ("tender", r.title), "plan": ("plan", r.title), "job": ("job", r.title)}.get(r.kind, ("registry_id", r.registry_id))):
            old, end = last.get((r.locator, group(f))) if r.kind in ("tender", "plan") else None, r.expires_at if f in ("tender", "plan") else None
            if old and old["observed_at"] <= at and (old["field"], old["entity"], old["value"], old["event_at"], old["expires_at"], old["adapter_version"], old["source_policy_version"]) == (f, str(row["id"]), v, day(r.event_at), day(end), ADAPTERS[r.source_id].version, passport["policy_version"]): continue
            c.execute("INSERT INTO evidence(workspace_id,task_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,event_at,expires_at,adapter_version) VALUES (%s,%s,%s,%s,%s,'observation',%s,%s,%s,%s,%s,%s,'{internal_research}',%s,%s,%s,%s)",
                      (ws, task_id, str(row["id"]), f, Jsonb(v), "unknown" if v is None else "verified" if passport["official"] else "unverified", r.source_id, passport["policy_version"], r.locator, r.source_id, data_mode, observed_at, r.event_at, end, ADAPTERS[r.source_id].version))
            if old and at < read.get(r.locator, at) and old["observed_at"] < read[r.locator]:  # this reading arrives late: the newer one was the same as `old` and left no row, so it gets one now and stays in front
                c.execute("""INSERT INTO evidence(workspace_id,task_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,event_at,expires_at,adapter_version)
                    SELECT workspace_id,task_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,%s,event_at,expires_at,adapter_version FROM evidence WHERE source_locator=%s AND field=%s AND entity=%s AND observed_at=%s LIMIT 1""", (read[r.locator], r.locator, old["field"], old["entity"], old["observed_at"]))
        ids.append((row["id"], row["new"]))
    return dict(raw_records=len(records), unique_companies=len({i for i, _ in ids}), new_companies=sum(n for _, n in ids), company_ids=sorted({str(i) for i, _ in ids}))
