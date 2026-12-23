"""Full live_read path with a fake transport: routing, storage, repeat run, drift. No network."""
import json, uuid
import pytest
from psycopg.types.json import Jsonb
from cme import capabilities as K
from cme.core import tasks
from cme.discovery import adapters, sources
from cme.errors import CmeError
from cme.worker import run_one
from service import DOC

def ted(n): return dict(notices=[{"publication-number": f"{i}-2026", "notice-title": {"eng": "IT"}, "buyer-name": {"deu": [f"Synthetic Buyer {i % 3}"]}, "buyer-country": ["DEU"], "publication-date": "2026-12-01+01:00"} for i in range(n)])
def gleif(*ids): return dict(data=[dict(id=f"LEI{i}", attributes=dict(entity=dict(legalName=dict(name=f"Synthetic {i} AG"), legalAddress=dict(country="CH", city="X"), registeredAs=u, status="ACTIVE"))) for i, u in enumerate(ids)])
Q = dict(demand=dict(cpv="72", country="DEU", since="20261201"), company_identity=dict(country="CH"))

def run(db, ws, fetch, key, queries=Q):
    with db.scope(ws) as c:
        p = c.execute("INSERT INTO products(workspace_id,name) VALUES (%s,%s) RETURNING id", (ws, key)).fetchone()["id"]
        c.execute("INSERT INTO product_versions(product_id,workspace_id,version,source_text,source_label) VALUES (%s,%s,1,%s,'s')", (p, ws, DOC))
        g = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,mode,workflow) VALUES (%s,%s,'o','live_read',%s) RETURNING id", (ws, key, Jsonb({}))).fetchone()["id"]
        ids = {}
        for n in K.validate_workflow(K.workflow()): ids[n["id"]] = tasks.enqueue(c, ws, n["capability"].split("@")[0], dict(product_id=str(p), country="DE", queries=queries), key + n["id"], g, n["id"], [ids[d] for d in n.get("depends_on", [])])
    while run_one(db, "w", fetch): pass
    with db.scope(ws) as c: return {r["node"]: r for r in c.execute("SELECT * FROM tasks WHERE goal_id=%s", (g,))}

def fake(m, url, hosts, json=None):
    import json as j
    return j.dumps(ted(7) if "ted.europa" in url else gleif("CHE-109.322.551", "CHE-109.322.551", "bad")).encode()

def test_each_query_reaches_its_source_and_repeat_adds_nothing(db, ws):
    a = run(db, ws, fake, "a"); col = a["discovery"]["output"]["collections"]
    assert (col["demand"]["source"], col["company_identity"]["source"]) == ("ted", "gleif")
    assert (col["demand"]["raw_records"], col["demand"]["unique_companies"]) == (7, 3)
    assert (col["company_identity"]["raw_records"], col["company_identity"]["unique_companies"]) == (3, 2)
    b = run(db, ws, fake, "b")["discovery"]["output"]["collections"]
    assert b["demand"]["new_companies"] == b["company_identity"]["new_companies"] == 0
    with db.scope(ws) as c: assert c.execute("SELECT count(*) n FROM companies").fetchone()["n"] == 5
    assert "qualified_candidate" not in a["result"]["output"]["counts"]

def test_bad_query_is_not_retried(db, ws):
    t = run(db, ws, fake, "a", dict(demand=dict(country="DEU")))["discovery"]; assert (t["status"], t["error_code"], t["attempts"]) == ("failed", "invalid_schema", 1)

def test_drift_is_quarantined_and_stores_nothing(db, ws):
    t = run(db, ws, lambda *a, **k: b'{"notices":[{"new":1}]}', "a"); assert t["discovery"]["error_code"] == "schema_drift"
    with db.scope(ws) as c: assert c.execute("SELECT (SELECT count(*) FROM quarantine) q, (SELECT count(*) FROM companies) n").fetchone() == dict(q=1, n=0)

def test_every_active_source_has_an_adapter_for_its_fields():
    assert {k for k, s in sources.load().items() if s["status"] == "active"} == set(adapters.ADAPTERS)
