"""A person says that two records are one company. Reversible, nothing is deleted. Synthetic data."""
import uuid
import psycopg
from cme.db import params
from service import client, product
from test_opportunity_to_sale import a, fact, opp
from test_sales_loop import op, row, start, svc
U = "/v1/companies/duplicates"
def cid(dbname, o):
    with psycopg.connect(**params("cme_owner", dbname)) as c: return str(c.execute("SELECT company_id i FROM opportunities WHERE id=%s", (o,)).fetchone()["i"])
def pair(a, dbname, n1="Acme Freight", n2="ACME Freight Inc.", **k):
    pid = product(a); o1, o2 = opp(a, dbname, pid, name=n1, **k), opp(a, dbname, pid, name=n2, **k); return pid, o1, o2, cid(dbname, o1), cid(dbname, o2)
def say(a, k, o, d="same"): return a.post(U, json=dict(keep=k, other=o, decision=d))
def seen(a): return {x["id"]: x for x in a.get("/v1/opportunities").json()["opportunities"]}

def test_merge_joins_facts_and_undo_separates_them(a, dbname):
    pid, o1, o2, k1, k2 = pair(a, dbname); assert a.get(U).json()["total"] == 1
    fact(a, o1, facts=dict(language="en")); fact(a, o2, facts=dict(invoices_per_month=800), need="They want it")
    d = say(a, k1, k2).json()["decision_id"]; s = seen(a); assert set(s) == {o1} and s[o1]["decision"] == "qualified_candidate" and a.get(U).json()["total"] == 0 and len(a.get("/v1/export/companies").json()["companies"]) + a.get("/v1/export/companies").json()["withheld_by_source_rights"] == 1
    x = op(a, start(a, pid, opportunity_id=o1)); assert x["state"] == "prepared" and fact(a, o2, facts=dict(language="en")).status_code == 409
    assert a.post(f"{U}/{d}/undo").status_code == 200 and a.post(f"{U}/{d}/undo").status_code == 404
    s = seen(a); assert row(a, x["operation_id"])["state"] == "cancelled" and s[o1]["facts"] == dict(languages=["en"]) and s[o1]["need"] is None and s[o2]["need"] and s[o2]["facts"] == dict(invoices_per_month=800)

def test_different_is_remembered(a, dbname):
    _, _, _, k1, k2 = pair(a, dbname); assert say(a, k1, k2, "different").status_code == 201 and a.get(U).json()["total"] == 0 and say(a, k2, k1).status_code == 409 and len(seen(a)) == 2

def test_refused_merges(a, svc, dbname):
    _, _, _, k1, k2 = pair(a, dbname, mode="live"); assert say(a, k1, k2).status_code == 201
    pid = product(a); o3 = opp(a, dbname, pid, name="Beta"); k3 = cid(dbname, o3); assert say(a, k1, k3).status_code == 409  # real with synthetic
    assert say(a, k3, k3).status_code == 422 and say(a, k3, str(uuid.uuid4())).status_code == 404 and say(client(svc, dbname, ("read", "write", "approve")), k1, k2).status_code == 404 and say(client(svc, dbname, ("read", "write")), k1, k2).status_code == 403

def test_company_with_a_deal_is_the_one_to_keep(a, dbname):
    _, o1, o2, k1, k2 = pair(a, dbname); fact(a, o2, need="They want it", facts=dict(invoices_per_month=800, language="en")); assert a.post("/v1/deals", json=dict(opportunity_id=o2, currency="CHF")).status_code == 201
    assert say(a, k1, k2).status_code == 409 and say(a, k2, k1).status_code == 201

def test_next_collection_finds_the_kept_company(db, ws):
    from datetime import datetime, timezone
    from cme.discovery import adapters, merge, sources
    p = sources.load()["gleif"]; rec = lambda n, r: adapters.Record(source_id="gleif", source_record_id=n, name=n, country="CH", registry_id=r, kind="company_identity", locator="https://x")
    now = datetime.now(timezone.utc)
    with db.scope(ws) as c:
        i, j = (adapters.store(c, ws, p, [x], now, "mock")["company_ids"][0] for x in (rec("Muster AG", None), rec("Muster", "CHE-1")))
        merge.decide(c, ws, uuid.UUID(i), uuid.UUID(j), "same"); assert c.execute("SELECT registry_id r FROM companies WHERE id=%s", (i,)).fetchone()["r"] == "CHE-1"
        assert [adapters.store(c, ws, p, [x], now, "mock")["company_ids"] for x in (rec("Muster AG", None), rec("Muster", "CHE-1"))] == [[i], [i]]
