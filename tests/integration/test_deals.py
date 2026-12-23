"""Opportunity -> deal -> signature -> money received, through the real service. Synthetic data."""
import uuid
import psycopg
from cme.db import params
from cme.evolution import diagnose
from service import DOC, client, product
from test_opportunity_to_sale import a, fact, opp
from test_sales_loop import svc
def deal(a, dbname, mode="synthetic", pmode="synthetic", **k):
    pid = a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document=DOC, data_mode=pmode)).json()["product_id"]; o = opp(a, dbname, pid, mode=mode); fact(a, o, need="They want it", facts=dict(invoices_per_month=800, language="en")); return o, a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF") | k)
def st(a, d, s, **k): return a.post(f"/v1/deals/{d}/stage", json=dict(stage=s) | k)
def pay(a, d, n, ev="1", kind="payment", cur="CHF"): return a.post(f"/v1/deals/{d}/ledger", json=dict(kind=kind, provider="bank", event_id=ev, currency=cur, amount_minor=n, occurred_at="2026-12-21T10:00:00Z"))

def test_from_opportunity_to_received_money(a, dbname):
    o, r = deal(a, dbname); d = r.json()["deal_id"]; assert a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF")).status_code == 409
    assert st(a, d, "contracted").status_code == 422 and [st(a, d, s).status_code for s in ("engaged", "discovery", "proposal")] == [200] * 3 and pay(a, d, 100).status_code == 409
    assert st(a, d, "contracted", signed_ref="abc", value_minor=1000).status_code == 422  # capacity unknown
    assert a.post("/v1/capacity", json=dict(total=0)).status_code == 200 and st(a, d, "contracted", signed_ref="abc", value_minor=1000).status_code == 409
    a.post("/v1/capacity", json=dict(total=1)); assert st(a, d, "contracted", value_minor=1000).status_code == 422 and st(a, d, "contracted", signed_ref="abc", value_minor=1000).json() == dict(stage="contracted") and a.post("/v1/capacity", json=dict(total=0)).status_code == 409
    assert pay(a, d, 400).json() == dict(recorded=True, payment_status="partial_receipt") and pay(a, d, 400).json()["recorded"] is False and pay(a, d, 600, "2").json()["payment_status"] == "collected"
    assert pay(a, d, 1001, "3", "refund").status_code == 409 and pay(a, d, 200, "4", "refund").json()["payment_status"] == "partially_refunded"
    x = a.get("/v1/deals").json(); assert x["received"] == [dict(data_mode="synthetic", currency="CHF", net_minor=800, deals=1)] and x["deals"][0]["payment_status"] == "partially_refunded"

def test_synthetic_and_real_money_stay_apart(a, dbname):
    a.post("/v1/capacity", json=dict(total=9))
    for m, p in (("synthetic", "user_document"), ("live", "synthetic"), ("live", "user_document")):  # only a real company with a real product is real
        d = deal(a, dbname, m, p)[1].json()["deal_id"]; [st(a, d, s) for s in ("engaged", "discovery", "proposal")]; st(a, d, "contracted", signed_ref="abc", value_minor=500); pay(a, d, 500, m + p)
    assert [(x["data_mode"], x["net_minor"]) for x in a.get("/v1/deals").json()["received"]] == [("live", 500), ("synthetic", 1000)]

def test_who_may_do_it(a, svc, dbname):
    d = deal(a, dbname)[1].json()["deal_id"]; other = client(svc, dbname, ("read", "write", "approve")); agent = client(svc, dbname, ("read", "write"))
    assert st(other, d, "engaged").status_code == 404 and pay(other, d, 1).status_code == 409 and other.get("/v1/deals").json()["deals"] == [] and st(agent, d, "engaged").status_code == pay(agent, d, 1).status_code == agent.post("/v1/capacity", json=dict(total=1)).status_code == 403
    o = opp(a, dbname, product(a)); assert a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF")).status_code == 422  # not qualified

def test_lost_reasons_become_a_finding(db, ws):
    with db.scope(ws) as c:
        for i in range(10): c.execute("INSERT INTO deals(workspace_id,name,stage,reason) VALUES (%s,'x','lost',%s)", (ws, "Too expensive" if i < 6 else f"r{i}"))
        assert list(diagnose.measure(c)) == ["lost:too expensive"]

def signed(a, dbname, cap=9, **k):
    a.post("/v1/capacity", json=dict(total=cap)); d = deal(a, dbname, **k)[1].json()["deal_id"]; [st(a, d, s) for s in ("engaged", "discovery", "proposal")]
    assert st(a, d, "contracted", signed_ref="abc", value_minor=2_500_000).status_code == 200; return d

def test_receipt_number_with_other_data_is_refused(a, dbname):
    from concurrent.futures import ThreadPoolExecutor
    d1, d2 = signed(a, dbname), signed(a, dbname); assert pay(a, d1, 100, "1001").status_code == 201
    assert pay(a, d2, 2_500_000, "1001").status_code == 409 and pay(a, d1, 200, "1001").status_code == 409 and pay(a, d1, 100, "1001").json()["recorded"] is False
    with ThreadPoolExecutor(4) as x: r = sorted(y.status_code for y in x.map(lambda d: pay(a, d, 300, "1002"), (d1, d2, d1, d2)))
    assert r == [201, 201, 409, 409] and sum(x["net_minor"] for x in a.get("/v1/deals").json()["received"]) == 400

def test_new_product_upload_cannot_make_test_money_real(a, dbname):
    d = signed(a, dbname, mode="live"); pay(a, d, 500, "x"); n = a.get("/v1/deals").json()["deals"][0]["product"]
    assert a.post("/v1/products", json=dict(name=n, document=DOC + "\n", data_mode="user_document")).json()["changed"] and [x["data_mode"] for x in a.get("/v1/deals").json()["received"]] == ["synthetic"]

def test_finished_customer_frees_one_place(a, dbname):
    d = signed(a, dbname, cap=2); o = a.get("/v1/deals").json()["deals"][0]["opportunity_id"]; e = lambda how="completed": a.post(f"/v1/deals/{d}/end", json=dict(how=how, reason="work delivered")).status_code
    assert a.post("/v1/capacity", json=dict(total=2)).json() == dict(total=2, used=1) and a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF")).status_code == 409
    assert e() == 200 and e() == 409 and e("churned") == 409 and a.post("/v1/capacity", json=dict(total=2)).json()["used"] == 0
    assert pay(a, d, 2_500_000).json()["payment_status"] == "collected" and a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF")).status_code == 201

def test_open_deal_cannot_end(a, dbname):
    d = deal(a, dbname)[1].json()["deal_id"]; assert a.post(f"/v1/deals/{d}/end", json=dict(how="churned", reason="x")).status_code == 409
