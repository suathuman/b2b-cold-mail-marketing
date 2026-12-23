"""Act on a finding: one permitted read-only step, then measure the SAME companies again.
Limits: only after a goal that was itself allowed to read live sources; only sources the router allows; each notice is asked once;
at most DAILY steps a day; a step never starts another step. It cannot change rules, permissions, thresholds or budgets."""
import re
from psycopg.types.json import Jsonb
from .. import capabilities as K
from ..core import events, tasks
from ..discovery import sources
DAILY, BATCH, KEY, ACTION = 5, 50, "blocker:LANGUAGE", "read_official_notice_language"
OPEN_STEP, NO_STEP = "Read the official language of known tender notices", "No automatic step left; an official source for the language of the remaining companies is needed"

def plan(c):
    """The product and country with the most companies whose language is unknown and whose tender notice was not asked for yet."""
    rows = c.execute("""SELECT DISTINCT ON (o.product_id, o.company_id) o.product_id, o.company_id, k.country, e.source_locator loc FROM opportunities o JOIN companies k ON k.id=o.company_id
        JOIN evidence e ON e.entity=k.id::text AND e.source_id='ted' AND e.field='tender' AND e.data_mode='live'
        WHERE o.profile->'reasons' ? 'LANGUAGE' AND NOT EXISTS (SELECT 1 FROM improvement_actions a WHERE a.action=%s AND a.input->'notices' ? regexp_replace(e.source_locator,'^.*/','') HAVING count(*) FILTER (WHERE a.outcome<>'failed')>0 OR count(*)>=3) ORDER BY o.product_id, o.company_id, e.observed_at DESC, e.source_locator""", (ACTION,)).fetchall()
    src, groups = sources.load(), {}
    for r in rows:
        n = r["loc"].rsplit("/", 1)[-1]
        if re.fullmatch(r"[0-9]{1,8}-[0-9]{4}", n) and sources.route(src, "demand", r["country"])["source"] == "ted": groups.setdefault((str(r["product_id"]), r["country"]), []).append((str(r["company_id"]), n))
    if not groups: return None
    (pid, country), g = max(groups.items(), key=lambda x: (len(x[1]), x[0])); g = g[:BATCH]
    return dict(product_id=pid, country=country, companies=[a for a, _ in g], notices=sorted({b for _, b in g}))

def _blocked(c, b):
    """Companies of the baseline whose language is still unknown. The decision text is not used: another gate can hide the reason."""
    return c.execute("SELECT count(*) n FROM companies WHERE id=ANY(%s::uuid[]) AND NOT (attributes ? 'language' OR attributes ? 'languages')", (b["companies"],)).fetchone()["n"]

def start(c, ws):
    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"improve:{ws}",))  # one at a time, so the daily limit holds
    if not c.execute("SELECT 1 FROM improvements WHERE dedup_key=%s AND status='open'", (KEY,)).fetchone(): return None
    if c.execute("SELECT 1 FROM stops WHERE cleared_at IS NULL AND scope<>'campaign'").fetchone(): return None
    if c.execute("SELECT count(*) n FROM improvement_actions WHERE created_at>now()-interval '1 day'").fetchone()["n"] >= DAILY: return None
    p = plan(c)
    if not p: return None
    # a failed step may be tried again, three times at most
    h = tasks.digest([ACTION, p["product_id"], p["notices"], c.execute("SELECT count(*) n FROM improvement_actions WHERE outcome='failed'").fetchone()["n"]]); w = K.workflow(); inp = dict(product_id=p["product_id"], country=p["country"], scenarios=[], queries=dict(demand=dict(notices=p["notices"])))
    g = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,product_id,mode,workflow) VALUES (%s,%s,%s,%s,'live_read',%s) ON CONFLICT (workspace_id,dedup_key) DO NOTHING RETURNING id", (ws, "improve:" + h, "Self-improvement: " + OPEN_STEP, p["product_id"], Jsonb(w))).fetchone()
    if not g: return None
    c.execute("INSERT INTO improvement_actions(workspace_id,dedup_key,action,input_hash,input,goal_id,baseline) VALUES (%s,%s,%s,%s,%s,%s,%s)", (ws, KEY, ACTION, h, Jsonb(dict(notices=p["notices"])), g["id"], Jsonb(dict(product_id=p["product_id"], companies=p["companies"], affected=_blocked(c, p)))))
    ids = {}
    for n in K.validate_workflow(w): ids[n["id"]] = tasks.enqueue(c, ws, n["capability"].split("@")[0], inp, f"{g['id']}:{n['id']}", g["id"], n["id"], [ids[d] for d in n.get("depends_on", [])])
    events.audit(c, ws, "evolution", "improvement.start", "allow", [ACTION, f"companies={len(p['companies'])}"], g["id"])
    return g["id"]

def settle(c, ws):
    """Close steps whose goal has ended, with the count for the companies of the baseline and no others."""
    for a in c.execute("SELECT a.*, (SELECT array_agg(DISTINCT t.status) FROM tasks t WHERE t.goal_id=a.goal_id) st FROM improvement_actions a WHERE a.outcome='running' FOR UPDATE").fetchall():
        st = set(a["st"] or ())
        if st == {"completed"}: k = _blocked(c, a["baseline"]); out = "improved" if k < a["baseline"]["affected"] else "unchanged"
        elif st & {"failed", "blocked", "cancelled", "approval_required"}: k, out = None, "failed"
        else: continue
        c.execute("UPDATE improvement_actions SET outcome=%s, after=%s, finished_at=now() WHERE id=%s", (out, Jsonb(dict(affected=k)), a["id"])); events.audit(c, ws, "evolution", "improvement.result", out, [f"before={a['baseline']['affected']}", f"after={k}"], a["goal_id"])

def step(c, ws, task_id):
    settle(c, ws)
    g = c.execute("SELECT g.mode, (g.dedup_key LIKE 'watch:%%' OR g.dedup_key LIKE 'bidcheck:%%' OR EXISTS (SELECT 1 FROM improvement_actions a WHERE a.goal_id=g.id)) own FROM tasks t JOIN goals g ON g.id=t.goal_id WHERE t.id=%s", (task_id,)).fetchone()
    if g and g["mode"] == "live_read" and not g["own"]: start(c, ws)
    label(c)

def label(c):
    more = plan(c) or c.execute("SELECT 1 FROM improvement_actions WHERE outcome='running'").fetchone()
    c.execute("UPDATE improvements SET authority=%s, next_action=%s WHERE dedup_key=%s AND status='open'", ("automatic", OPEN_STEP, KEY) if more else ("user", NO_STEP, KEY))
