"""Self-diagnosis after every finished goal: measure, name the largest gaps, record the next action.
It never changes rules, permissions or budgets. A finding closes itself when its measure is gone. Adding unaffected companies lowers only the share, so that alone does not close it."""
from psycopg.types.json import Jsonb
from ..core import events
MIN_N, SHARE = 10, .3  # fewer cases are not reported as a pattern
MODE = "CASE WHEN k.data_mode='live' AND v.data_mode<>'synthetic' THEN 'live' ELSE 'synthetic' END"

def _groups(rows, of, what):
    """Each product and each kind of data for itself: a large product must not hide a small one, nor test data the real data."""
    out = {}
    for r in rows:
        n = of[r["product_id"], r["mode"]]
        if n >= MIN_N and r["k"] / n >= SHARE: out.setdefault(r[what], []).append(dict(product_id=r["product_id"] and str(r["product_id"]), product=r["product"], data_mode=r["mode"], affected=r["k"], of=n))
    return {w: sorted(gs, key=lambda g: (g["data_mode"] != "live", -g["affected"], str(g["product_id"]))) for w, gs in out.items()}
_text = lambda gs, more: "; ".join(f"{g['affected']} of {g['of']}{more}" + (f" ({g['product']}, {g['data_mode']})" if g["product"] else "") for g in gs[:5])

def measure(c):
    out = {}; q = lambda s: c.execute(s).fetchall()
    base = f"SELECT o.product_id, p.name product, {MODE} mode, %s count(*) k FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id LEFT JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version %s WHERE k.merged_into IS NULL GROUP BY 1,2,3"
    of = {(r["product_id"], r["mode"]): r["k"] for r in q(base % ("", ""))}
    total = {r["reason"]: r["k"] for r in q("SELECT reason, count(*) k FROM opportunities, jsonb_array_elements_text(profile->'reasons') reason GROUP BY 1")}  # what `run` compares with later
    for why, gs in _groups(q(base % ("reason,", "CROSS JOIN LATERAL jsonb_array_elements_text(o.profile->'reasons') reason") + ",4"), of, "reason").items():
        out["blocker:" + why] = (dict(affected=sum(g["affected"] for g in gs), of=sum(g["of"] for g in gs), total=total[why], groups=gs), f"{why} stops {_text(gs, ' companies')}", *ACTIONS.get(why, ("Find a permitted source for this field", "user")))
    for r in c.execute("SELECT capability, error_code, count(*) k FROM tasks WHERE status IN ('failed','blocked') AND error_code<>'dependency_failed' AND updated_at>now()-interval '7 days' GROUP BY 1,2 HAVING count(*)>=2").fetchall():
        out[f"failure:{r['capability']}:{r['error_code']}"] = (dict(count=r["k"], days=7), f"{r['capability']} failed {r['k']} times with {r['error_code']}", "Reproduce with a fixture, fix, add a regression test", "user")
    base = "SELECT o.product_id, p.name product, d.data_mode mode, %s count(*) k FROM deals d LEFT JOIN opportunities o ON o.id=d.opportunity_id LEFT JOIN products p ON p.id=o.product_id WHERE d.stage='lost' GROUP BY 1,2,3"
    of = {(r["product_id"], r["mode"]): r["k"] for r in q(base % "")}
    for why, gs in _groups(q(base % "lower(trim(d.reason)) reason," + ",4"), of, "reason").items():
        if why: out["lost:" + why[:80]] = (dict(affected=sum(g["affected"] for g in gs), of=sum(g["of"] for g in gs), groups=gs), f"{_text(gs, ' lost deals')} name this reason: {why[:80]}", "Check offer, price and target group for this reason", "user")
    return out

ACTIONS = {"DEMAND_UNKNOWN": ("No permitted source links tenders to these companies (TED has no usable Swiss company numbers). Start from demand sources, or name their job boards", "user"), "LANGUAGE": ("Read the official language of known tender notices", "automatic"),
           "NEED_NOT_VERIFIED": ("Talk to customers; no data source can verify a need", "user"), "PRODUCT_NOT_READY": ("Complete the product document", "user")}

def run(c, ws):
    found = measure(c)
    c.execute("UPDATE improvements SET status='resolved', resolved_at=now() WHERE status='open' AND NOT dedup_key=ANY(%s) AND NOT (dedup_key LIKE 'blocker:%%' AND 2*(SELECT count(*) FROM opportunities o WHERE o.profile->'reasons' ? substr(dedup_key,9)) > coalesce(opened_affected,0))", (list(found),))
    new = 0
    for k, (m, text, action, who) in found.items():
        r = c.execute("INSERT INTO improvements(workspace_id,dedup_key,finding,measure,next_action,authority,opened_affected) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,dedup_key) WHERE status='open' DO UPDATE SET finding=excluded.finding, measure=excluded.measure, next_action=excluded.next_action, authority=excluded.authority RETURNING (xmax=0) AS new", (ws, k, text, Jsonb(m), action, who, m.get("total"))).fetchone()
        new += r["new"]
    # still open, although no single product shows a pattern any more: say what is true now, for all of them together. A product below MIN_N can still be stopped completely, so nothing is said about a share
    n = c.execute("SELECT count(*) n FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE k.merged_into IS NULL").fetchone()["n"]
    for r in c.execute("SELECT i.id, substr(i.dedup_key,9) why, (SELECT count(*) FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE k.merged_into IS NULL AND o.profile->'reasons' ? substr(i.dedup_key,9)) k FROM improvements i WHERE i.status='open' AND i.dedup_key LIKE 'blocker:%%' AND NOT i.dedup_key=ANY(%s)", (list(found),)).fetchall():
        c.execute("UPDATE improvements SET finding=%s, measure=%s WHERE id=%s", (f"{r['why']} stops {r['k']} of {n} assessments (a company counts once for each product). No product shows a pattern in its test data alone or in its real data alone: that takes at least {MIN_N} companies and {round(SHARE * 100)} percent of them", Jsonb(dict(affected=r["k"], of=n, total=r["k"], groups=[])), r["id"]))
    if new: events.emit(c, ws, "improvement.found", ws, {"new": new})
    return dict(open=len(found), new=new)
