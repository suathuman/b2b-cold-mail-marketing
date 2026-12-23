"""What is the state of a tender today? The only place that answers this: the list, the bids, the calendar and the decision all ask here.
All notices of one procedure form a group. The newest CALL counts (a result or another later type never replaces a call: it can be about one lot only).
For each notice only the newest reading counts, whichever buyer name it was published under."""
import re
from datetime import datetime, timedelta, timezone

def _number(url):
    n = url.rsplit("/", 1)[-1].split("-")[0]; return int(n) if n.isdigit() and len(n) <= 12 else 0

def next_deadline(detail, expires, kind="tender"):
    """The deadline to meet next: {at, day, kind, time}. `day` is the day at the buyer. Without a known time `at` is the end of that day. A plan has no deadline, only an end of our own."""
    if not expires: return None
    day = lambda at: (at - timedelta(hours=2)).date().isoformat()  # an end of day is stored in UTC; west of Greenwich that is already the next day
    if kind == "plan": return dict(at=expires, day=day(expires), kind="plan", time=False)
    now = datetime.now(timezone.utc); all_ = [x | dict(at=datetime.fromisoformat(x["at"])) for x in (detail or {}).get("deadlines", [])]
    if not all_: return dict(at=expires, day=day(expires), kind="tender", time=False)
    ahead = [x for x in all_ if x["at"] > now]
    if not ahead and expires > now: return dict(at=expires, day=day(expires), kind="tender", time=False)
    x = (ahead or all_[-1:])[0]; req = [y for y in all_ if y["kind"] == "request"]
    return x | dict(day=day(x["at"]), more=max(len(ahead) - 1, 0)) | (dict(request_over=True) if req and x["kind"] == "tender" and all(y["at"] <= now for y in req) else {})

def _form(m):
    d = m["detail"] or {}; return d.get("form") or ("result" if d.get("result") else "planning" if m["kind"] == "plan" else "competition")

def _group(key, members, now, checked=None):
    order = lambda m: (m["published"] is not None, m["published"] or now, _number(m["url"]))
    by = lambda *f: [m for m in members if _form(m) in f]
    cur, state = _call(by("competition"), order) if by("competition") else (max(by("planning") or members, key=order), None); d = cur["detail"] or {}
    if _form(cur) == "competition" and not cur["deadline"] and d.get("state") != "cancelled" and not d.get("over"):  # a correction or a warning without a date does not take the known deadline away
        if old := max((m for m in by("competition") if m["deadline"] and (m["detail"] or {}).get("state") != "cancelled"), key=order, default=None): cur = cur | dict(deadline=old["deadline"]); d = d | dict(deadlines=(old["detail"] or {}).get("deadlines", []))
    state = state or d.get("state"); dead = state == "cancelled"; results = [m for m in by("result") if order(m) > order(cur)]
    return cur | dict(key=key, procedure=key if key != cur["url"] else None, urls={m["url"] for m in members}, state=state, open=bool(cur["deadline"] and cur["deadline"] > now and not dead), order=order(cur),
                      result=max(results, key=order)["url"] if results else None, next=None if dead else next_deadline(d, cur["deadline"], cur["kind"]), read_last=max(m["read_at"] for m in members), checked_at=checked, first_seen=min(m["first_seen"] for m in members if _form(m) == _form(cur)))

def _call(calls, order):
    """(the call that counts, a state taken from another notice). TED names the notice that a change or a cancellation is about. Some buyers publish a new call first and cancel the old notice afterwards:
    then only the old one is over. Where the target is unclear the call stays visible with a warning, because a hidden open call is the worse error."""
    d = lambda m: m["detail"] or {}; ref = lambda m: d(m).get("changes"); number = lambda m: m["url"].rsplit("/", 1)[-1]
    full = lambda x: x + "-01" if x and len(x) == 36 else x  # older readings stored the identifier without its version
    names = lambda m, x: bool(x) and full(x) in (full(d(m).get("id")), number(m))
    about = lambda x, m: x is not m and names(m, ref(x)) and (order(x) > order(m) or order(x)[:2] == order(m)[:2] and not names(x, ref(m)))  # only a later notice replaces an earlier one; on one day the numbers need not follow the order
    dead = [m for m in calls if d(m).get("state") == "cancelled"]
    lost = lambda x: not ref(x) or not re.fullmatch(r"\d+-\d{4}", ref(x)) and not any(names(m, ref(x)) for m in calls)  # names no notice, or one by an id that no notice read here has
    left = [m for m in calls if m not in dead and not any(about(x, m) for x in calls)]; blind = [m for m in left if not d(m).get("id")]; one = sum(not d(m).get("state") for m in blind) <= 1  # a warning is no second call
    hit = lambda m: m not in left or (one and m in blind and any(order(x) > order(m) and lost(x) for x in dead))  # read by an older version, without its id: probably the one that is meant, if there is only one call
    alive = [m for m in calls if m not in dead and not hit(m)]
    if not alive: return max(dead or calls, key=order), None
    cur = max(alive, key=lambda m: (not d(m).get("state"), order(m)))
    def line(m):
        """(numbers of all notices that m goes back to, whether that is complete)"""
        seen, todo, known = {number(m)}, [m], True
        while todo:
            x = todo.pop()
            if not ref(x): continue
            t = [y for y in calls if y is not x and names(y, ref(x))]; known &= bool(t)
            for y in t:
                if number(y) not in seen: seen.add(number(y)); todo.append(y)
        return seen, known
    (mine, sure), later = line(cur), []
    for m in calls:
        if m is not cur and d(m).get("state") and order(m) > order(cur):
            its, known = line(m)
            if not ref(m) or not known or not sure or its & mine: later.append(m)
    return cur, ("suspended" if d(max(later, key=order))["state"] == "suspended" else "cancel_intent") if later else None

def groups(c, urls):
    """{url: group} for each given notice that was ever read."""
    urls = list({u for u in urls if u})
    if not urls: return {}
    procs = [r["p"] for r in c.execute("SELECT DISTINCT value->>'procedure_id' p FROM evidence WHERE field='tender_detail' AND source_locator=ANY(%s) AND value ? 'procedure_id'", (urls,)).fetchall()]
    if procs: urls = list({*urls, *(r["u"] for r in c.execute("SELECT DISTINCT source_locator u FROM evidence WHERE field='tender_detail' AND value->>'procedure_id'=ANY(%s)", (procs,)).fetchall())})
    detail = {r["u"]: r["value"] for r in c.execute("SELECT DISTINCT ON (source_locator) source_locator u, value FROM evidence WHERE field='tender_detail' AND source_locator=ANY(%s) ORDER BY source_locator, observed_at DESC", (urls,)).fetchall()}
    rows = c.execute("""SELECT DISTINCT ON (source_locator) source_locator url, value#>>'{}' title, field kind, event_at published, expires_at deadline, observed_at read_at, independence_group origin, min(observed_at) OVER (PARTITION BY source_locator) first_seen
        FROM evidence WHERE field IN ('tender','plan') AND source_locator=ANY(%s) ORDER BY source_locator, observed_at DESC""", (urls,)).fetchall()
    seen = {r["source_locator"]: r["read_at"] for r in c.execute("SELECT source_locator, read_at FROM notice_reads WHERE source_locator=ANY(%s)", (urls,)).fetchall()}  # an unchanged notice adds no evidence
    full = {r["source_locator"]: r["read_at"] for r in c.execute("SELECT source_locator, read_at FROM notice_reads WHERE source_locator=ANY(%s)", (["procedure:" + v["procedure_id"] for v in detail.values() if (v or {}).get("procedure_id")],)).fetchall()}
    by, now, out = {}, datetime.now(timezone.utc), {}
    for r in rows: r["read_at"] = max(r["read_at"], seen.get(r["url"], r["read_at"]))
    for r in rows: d = detail.get(r["url"]); by.setdefault((d or {}).get("procedure_id") or r["url"], []).append(r | dict(detail=d))
    for k, m in by.items():
        g = _group(k, m, now, full.get("procedure:" + k))  # only a reading of the whole procedure is a check: a search can miss a cancellation
        for u in g["urls"]: out[u] = g
    return out

def of_companies(c, ids):
    """{company id: its groups}. Notices of records merged into a company belong to it."""
    keep = {str(r["id"]): str(r["k"]) for r in c.execute("SELECT id, coalesce(merged_into,id) k FROM companies WHERE id=ANY(%s::uuid[]) OR merged_into=ANY(%s::uuid[])", (ids, ids)).fetchall()}
    own = c.execute("SELECT DISTINCT entity, source_locator u FROM evidence WHERE entity=ANY(%s) AND field IN ('tender','plan')", (list(keep),)).fetchall(); g, out = groups(c, [r["u"] for r in own]), {}
    for r in own: out.setdefault(keep[r["entity"]], {})[g[r["u"]]["key"]] = g[r["u"]]
    return {k: list(v.values()) for k, v in out.items()}

def companies_of(c, urls):
    """Companies (as text, kept records only) that hold any notice of the procedures of these notices."""
    all_ = list({u for g in groups(c, urls).values() for u in g["urls"]})
    return {r["k"] for r in c.execute("SELECT DISTINCT coalesce(k.merged_into,k.id)::text k FROM evidence e JOIN companies k ON k.id::text=e.entity WHERE e.source_locator=ANY(%s) AND e.field IN ('tender','plan')", (all_,)).fetchall()}

def marks(c):
    """Every mark with its product, the company that is kept, and its group. The newest mark of a group counts."""
    rows = c.execute("SELECT n.*, o.product_id, coalesce(k.merged_into,k.id) company_id FROM notice_marks n JOIN opportunities o ON o.id=n.opportunity_id JOIN companies k ON k.id=o.company_id ORDER BY n.at DESC, n.id").fetchall(); g, seen, out = groups(c, [r["notice"] for r in rows]), set(), []
    for r in rows:
        x = g.get(r["notice"]); r |= dict(group=x, key=x["key"] if x else r["notice"]); i = (r["product_id"], r["company_id"], r["key"])
        if i not in seen: seen.add(i); out.append(r)
    return out

def set_mark(c, ws, oid, notice, mark, note):
    """A mark belongs to the procedure, so it stays when the buyer corrects the notice. '' stands for a buyer without a notice."""
    from ..errors import CmeError
    o = c.execute("SELECT o.product_id p, coalesce(k.merged_into,k.id) k FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE o.id=%s FOR UPDATE OF o", (oid,)).fetchone()
    if not o: raise CmeError("not_found", "opportunity")
    g = groups(c, [notice]).get(notice)
    if mark != "none" and notice and not (g and any(x["key"] == g["key"] for x in of_companies(c, [str(o["k"])]).get(str(o["k"]), []))): raise CmeError("not_found", "notice")
    n = c.execute("DELETE FROM notice_marks WHERE notice=ANY(%s) AND opportunity_id IN (SELECT x.id FROM opportunities x JOIN companies k ON k.id=x.company_id WHERE x.product_id=%s AND coalesce(k.merged_into,k.id)=%s)", (list(g["urls"]) if g else [notice], o["p"], o["k"])).rowcount
    if mark == "none": return n
    # after a merge the mark stays with the record that had the notice first (readings during the merge are stored with the kept one), so it is still right when the merge is undone
    own = g and c.execute("SELECT x.id FROM opportunities x JOIN companies k ON k.id=x.company_id JOIN LATERAL (SELECT min(e.observed_at) t FROM evidence e WHERE e.entity=k.id::text AND e.source_locator=ANY(%s)) f ON f.t IS NOT NULL WHERE x.product_id=%s AND coalesce(k.merged_into,k.id)=%s ORDER BY f.t, x.id<>%s LIMIT 1", (list(g["urls"]), o["p"], o["k"], oid)).fetchone()
    c.execute("INSERT INTO notice_marks(workspace_id,opportunity_id,notice,mark,note) VALUES (%s,%s,%s,%s,%s)", (ws, own["id"] if own else oid, notice, mark, note)); return n

def bids(c):
    """Every notice marked for a bid, the next deadline first; over, cancelled and unknown ones last."""
    now, out = datetime.now(timezone.utc), []
    for m in marks(c):
        if m["mark"] != "bid": continue
        g, n = m["group"] or {}, c.execute("SELECT k.name company, k.country, p.name product FROM companies k, products p WHERE k.id=%s AND p.id=%s", (m["company_id"], m["product_id"])).fetchone()
        out.append(dict(id=m["opportunity_id"], key=m["key"], product_id=m["product_id"], notice=m["notice"], note=m["note"], marked_at=m["at"], company=n["company"], country=n["country"], product=n["product"], title=g.get("title"), kind=g.get("kind"), deadline=g.get("deadline"), next=g.get("next"),
                        state=g.get("state"), result=g.get("result"), newer=dict(url=g["url"]) if g and g["url"] != m["notice"] else None, procedure=g.get("procedure"), can_check=bool(g.get("procedure")), checked_at=g.get("checked_at"), read_at=g.get("read_last")))
    return sorted(out, key=lambda x: (not x["next"] or x["next"]["at"] <= now, x["next"]["at"] if x["next"] else now, x["company"]))
