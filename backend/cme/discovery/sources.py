"""Source router. Rights and status first, then quality, then cost."""
import pathlib, yaml
from ..db import ROOT
from ..errors import CmeError

EU = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())

HOW = dict(demand="Open public tenders. Give words in the language of the country (1 to 5, searched in title and lot description), a cpv code, or both. A product that public bodies do not buy has no demand source here.",
           company_identity="Official register data of companies. It proves that a company exists, not that it needs anything. CH: words from the purpose of the company, in its language, or a name. NO: nace (industry code), employees_min, employees_max, or a name. Other countries: name.", hiring_signal="Open jobs of one company that you name: site, company, country.")

def covers(s, country):
    c = set(s["countries"])
    return bool(c & {"*", country}) or ("EU" in c and country in EU)

def load(path=None):
    s = yaml.safe_load(pathlib.Path(path or ROOT / "policies/sources.yaml").read_text())
    if bad := [i for i, x in s.items() if not all(isinstance(c, str) for c in x["countries"])]: raise ValueError(f"write the country in quotes, YAML reads NO as false: {bad}")
    return s

def eligibility(s, reviewed_version=None, budget_minor=0):
    if s["status"] == "blocked": return "blocked"
    if s["status"] == "review" or (reviewed_version is not None and reviewed_version != s["policy_version"]): return "policy_review"
    if s["status"] == "needs_credentials": return "approval_required"
    if s["cost_minor"] is None or s["cost_minor"] > budget_minor: return "hold_budget"
    return "allow"

def route(sources, field, country, down=(), budget_minor=0, reviewed=None):
    """Return the chosen source, or a hold with the reason for every rejected source."""
    why, ok = {}, []
    for sid, s in sources.items():
        if field not in s["fields"] or not covers(s, country): continue
        e = "unavailable" if sid in down else eligibility(s, (reviewed or {}).get(sid), budget_minor)
        if e == "allow": ok.append(sid)
        else: why[sid] = e
    ok.sort(key=lambda i: (not sources[i]["official"], sources[i]["cost_minor"], "*" in sources[i]["countries"]))  # the register of the country before a worldwide one
    return dict(decision="allow" if ok else "hold", source=ok[0] if ok else None, fallback=bool(ok and why), rejected=why)

def require(s, right):
    """right is 'persist' or 'export'."""
    if not s.get(right): raise CmeError("policy_denied", f"source does not allow {right}")

def _hash(query):
    import hashlib, json
    q = query | ({"words": sorted({str(w).lower() for w in query["words"]})} if query.get("words") else {})
    return hashlib.sha256(json.dumps(q, sort_keys=True, ensure_ascii=False).lower().encode()).hexdigest()

def reserve(c, ws, source_id, most, query, task_id):
    """For a source that asks for few searches: at most `most` in 24 hours for all projects together, and no project gets the same answer twice. A repeated try of the same task is no new search."""
    from ..errors import CmeError
    h = _hash(query); c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"source:{source_id}",))
    same = c.execute("SELECT * FROM source_calls WHERE source_id=%s AND query_sha256=%s AND at>now()-interval '24 hours'", (source_id, h)).fetchone()
    if same and same["task_id"] == task_id and task_id is not None: return
    if same and same["done"]: raise CmeError("conflict", f"{source_id}: the same search was made in the last 24 hours, its companies are already here")
    if c.execute("SELECT count(*) n FROM source_days WHERE source_id=%s AND at>now()-interval '24 hours'", (source_id,)).fetchone()["n"] >= most: raise CmeError("budget_exhausted", f"{source_id}: at most {most} searches in 24 hours, out of regard for the public service")
    c.execute("INSERT INTO source_days(source_id) VALUES (%s)", (source_id,))
    c.execute("INSERT INTO source_calls(workspace_id,source_id,query_sha256,task_id) VALUES (%s,%s,%s,%s) ON CONFLICT (workspace_id,source_id,query_sha256) DO UPDATE SET at=now(), task_id=excluded.task_id, done=false", (ws, source_id, h, task_id))

def answered(c, source_id, query): c.execute("UPDATE source_calls SET done=true WHERE source_id=%s AND query_sha256=%s", (source_id, _hash(query)))
