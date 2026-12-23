"""Daily searches that a person switched on. At most one run per search and day: after sleep or a restart the missed days are not caught up."""
import traceback
from datetime import datetime, timedelta, timezone
from psycopg.types.json import Jsonb
from .. import capabilities as K
from ..core import events, tasks
from ..errors import CmeError
from . import notices, sources
from .adapters import ADAPTERS, prepare
MAX, DAYS = 5, 180

def _queries(q): return dict(demand=q["demand"] | dict(since=(datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y%m%d"), limit=250))

def add(c, ws, product_id, country, demand):
    if set(demand) - {"cpv", "words", "country", "stage"}: raise CmeError("invalid_schema", "a daily search takes words, cpv, stage and country only")
    if not demand.get("country"): raise CmeError("invalid_schema", "a daily search names its country")
    x = sources.route(sources.load(), "demand", country)
    if x["decision"] != "allow" or x["source"] not in ADAPTERS: raise CmeError("policy_denied", f"no permitted demand source for {country}")
    demand = demand | dict(country=prepare(x["source"], _queries(dict(demand=demand))["demand"], country)["country"])  # refuse now what could never run
    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"watch:{ws}",))
    if not c.execute("SELECT 1 FROM products WHERE id=%s FOR UPDATE", (product_id,)).fetchone(): raise CmeError("not_found", "product")
    if c.execute("SELECT count(*) n FROM watches WHERE ended_at IS NULL").fetchone()["n"] >= MAX: raise CmeError("conflict", f"at most {MAX} daily searches; end one first")
    r = c.execute("INSERT INTO watches(workspace_id,product_id,country,queries,last_day,last_goal_id) SELECT %(w)s,%(p)s,%(c)s,%(q)s,x.last_day,x.last_goal_id FROM (SELECT 1) one LEFT JOIN LATERAL (SELECT last_day, last_goal_id FROM watches WHERE product_id=%(p)s AND country=%(c)s AND queries=%(q)s ORDER BY last_day DESC NULLS LAST LIMIT 1) x ON true ON CONFLICT DO NOTHING RETURNING id", dict(w=ws, p=product_id, c=country, q=Jsonb(dict(demand=demand)))).fetchone()
    if not r: raise CmeError("conflict", "this daily search exists already")
    events.audit(c, ws, "user", "watch.add", "allow", ref=r["id"]); return r["id"]

def end(c, ws, wid):
    if not c.execute("UPDATE watches SET ended_at=now() WHERE id=%s AND ended_at IS NULL", (wid,)).rowcount: raise CmeError("not_found", "daily search")
    events.audit(c, ws, "user", "watch.end", "allow", ref=wid)

def run_due(c, ws):
    """Start the searches of today. A stop also stops these."""
    if c.execute("SELECT 1 FROM stops WHERE cleared_at IS NULL AND scope<>'campaign'").fetchone(): return []
    out = []
    for w in c.execute("SELECT *, current_date::text today FROM watches WHERE ended_at IS NULL AND (last_day IS NULL OR last_day<current_date) ORDER BY created_at FOR UPDATE SKIP LOCKED").fetchall():
        try:
            with c.transaction():  # one bad search must not hold up the others
                g, _ = K.start_goal(c, ws, f"watch:{w['id']}:{w['today']}", "Daily search", w["product_id"], "live_read", dict(product_id=str(w["product_id"]), country=w["country"], scenarios=[], queries=_queries(w["queries"])))
                c.execute("UPDATE watches SET last_day=current_date, last_goal_id=%s WHERE id=%s", (g, w["id"])); events.audit(c, ws, "watch", "watch.run", "allow", ref=w["id"]); out.append(g)
        except Exception: traceback.print_exc()
    return out

def switch_bid_check(c, ws, on):
    c.execute("INSERT INTO bid_checks(workspace_id,switched_on) VALUES (%s,%s) ON CONFLICT (workspace_id) DO UPDATE SET switched_on=excluded.switched_on, last_try=NULL", (ws, on))
    events.audit(c, ws, "user", "bidcheck.on" if on else "bidcheck.off", "allow")

def run_bid_check(c, ws):
    """Look at the marked notices that were not read for 20 hours. A failed look is repeated after three hours; the page shows the day of the last real reading."""
    if c.execute("SELECT 1 FROM stops WHERE cleared_at IS NULL AND scope<>'campaign'").fetchone(): return []
    if not c.execute("UPDATE bid_checks SET last_try=now() WHERE workspace_id=%s AND switched_on AND (last_try IS NULL OR last_try<now()-interval '3 hours') RETURNING 1 x", (ws,)).fetchone(): return []
    if not _due(c): return []
    try:
        with c.transaction(): events.audit(c, ws, "watch", "bidcheck.run", "allow"); return check_marked(c, ws, True)["goals"]
    except Exception: traceback.print_exc(); return []  # last_try stays, so the next try is in three hours and not in 30 seconds

def _due(c):
    """Marked procedures that were not read completely for 20 hours, the longest wait first. Also cancelled ones, which can be opened again; none that ended more than 60 days ago."""
    now = datetime.now(timezone.utc); never = datetime.min.replace(tzinfo=timezone.utc)
    return sorted((b for b in notices.bids(c) if b["procedure"] and (b["checked_at"] or never) < now - timedelta(hours=20) and not (b["deadline"] and b["deadline"] < now - timedelta(days=60))), key=lambda b: b["checked_at"] or never)

def check_marked(c, ws, only_due=False):
    """Read every notice of the procedures marked for a bid again. The caller compares checked_at with `since`: a goal that ended well does not prove that each notice was read."""
    rows = _due(c) if only_due else [x for x in notices.bids(c) if x["procedure"]]; groups, goals = {}, []
    for r in rows: groups.setdefault((r["product_id"], r["country"]), []).append(r["procedure"])
    since = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0); hour = since.strftime("%Y%m%d%H")
    failed = c.execute("SELECT count(DISTINCT g.id) n FROM goals g JOIN tasks t ON t.goal_id=g.id WHERE g.dedup_key LIKE %s AND t.status IN ('failed','blocked','cancelled')", (f"bidcheck:{hour}:%",)).fetchone()["n"]
    if failed >= 5: raise CmeError("conflict", "the source failed five times this hour; try again in the next hour")
    for (pid, country), ps in groups.items():
        ps = list(dict.fromkeys(ps))[:100]; ps = [sorted(ps[i:i + 10]) for i in range(0, len(ps), 10)]
        for part in ps: goals.append(K.start_goal(c, ws, f"bidcheck:{hour}:{failed}:{tasks.digest([str(pid), country, part])}", "Check marked notices", pid, "live_read", dict(product_id=str(pid), country=country, scenarios=[], queries=dict(demand=dict(procedures=part, country=country))))[0])
    return dict(goals=goals, notices=len(rows), since=since)
