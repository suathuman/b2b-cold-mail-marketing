"""Daily searches: only a person switches them on, once a day, stopped by a stop."""
import uuid
import psycopg, pytest
from cme.db import Database, params
from cme.discovery import watch
from cme.guardian import policy as G
from service import client, product
from test_opportunity_to_sale import a
from test_sales_loop import svc
W = dict(country="DE", demand=dict(words=["Archivierung"], country="DEU"))
def ws_of(dbname, pid):
    with psycopg.connect(**params("cme_owner", dbname)) as c: return c.execute("SELECT workspace_id w FROM products WHERE id=%s", (pid,)).fetchone()["w"]

def test_rights_and_limits(a, svc, dbname):
    pid = product(a); add = lambda c, **k: c.post("/v1/watches", json=dict(product_id=pid) | W | k)
    low = client(svc, dbname, ("read", "write", "live_read")); assert add(low).status_code == 403 and add(client(svc, dbname, ("read", "write", "live_read", "approve"))).status_code == 404  # another workspace
    assert add(a).status_code == 403  # may approve, but not read live sources
    me = client(svc, dbname, ("read", "write", "live_read", "approve")); mine = product(me); r = me.post("/v1/watches", json=dict(product_id=mine) | W); assert r.status_code == 201 and me.post("/v1/watches", json=dict(product_id=mine) | W).status_code == 409
    x = me.get("/v1/watches").json()["watches"]; assert [(w["product"], w["last_day"], w["demand"]) for w in x] == [("Synthetic", None, W["demand"])] and a.get("/v1/watches").json()["watches"] == []
    assert me.post(f"/v1/watches/{r.json()['id']}/end").status_code == 200 and me.get("/v1/watches").json()["watches"] == []

def test_once_a_day_and_not_during_a_stop(a, dbname):
    pid = product(a); ws = ws_of(dbname, pid); db = Database(dbname, 2)
    try:
        with db.scope(ws) as c:
            wid = watch.add(c, ws, pid, "DE", W["demand"]); G.set_stop(c, ws, "workspace", "t"); assert watch.run_due(c, ws) == []
            c.execute("UPDATE stops SET cleared_at=now()"); g = watch.run_due(c, ws); assert len(g) == 1 and watch.run_due(c, ws) == []
            i = c.execute("SELECT input i FROM tasks WHERE goal_id=%s LIMIT 1", (g[0],)).fetchone()["i"]; assert i["queries"]["demand"]["words"] == ["Archivierung"] and len(i["queries"]["demand"]["since"]) == 8
            c.execute("UPDATE watches SET last_day=current_date-9, last_goal_id=NULL"); c.execute("UPDATE goals SET dedup_key='old' WHERE id=%s", (g[0],)); assert len(watch.run_due(c, ws)) == 1 and watch.run_due(c, ws) == []  # nine missed days, one run
            watch.end(c, ws, wid); c.execute("UPDATE watches SET last_day=NULL"); assert watch.run_due(c, ws) == []
            c.execute("UPDATE tasks SET status='cancelled' WHERE status<>'completed'")
    finally: db.close()

def test_bad_searches_and_the_limit(a, dbname):
    from cme.errors import CmeError
    pid = product(a); ws = ws_of(dbname, pid); db = Database(dbname, 2)
    try:
        with db.scope(ws) as c:
            for bad in ({}, dict(country="DEU"), dict(words=["a"], country="DEU"), dict(words=["Archiv"], country="DEU", limit=9999), dict(notices=["1-2026"], country="DEU"), dict(words=["Archiv"])):
                with pytest.raises(CmeError): watch.add(c, ws, pid, "DE", bad)
            for i in range(5): watch.add(c, ws, pid, "DE", dict(words=[f"Archiv {i}"], country="DEU"))
            with pytest.raises(CmeError, match="at most"): watch.add(c, ws, pid, "DE", dict(words=["Neu"], country="DEU"))
            c.execute("UPDATE watches SET ended_at=now()")
    finally: db.close()

def test_reserved_goal_keys(a):
    assert a.post("/v1/goals", json=dict(objective="x", product_id=product(a), country="DE", idempotency_key="watch:1")).status_code == 422
