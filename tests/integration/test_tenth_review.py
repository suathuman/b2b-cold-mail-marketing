"""Findings of the review of d57e084."""
import json, threading, time, uuid
import psycopg, pytest
from psycopg import sql
from cme.core import backup, tasks
from cme.db import params
from cme.guardian import contacts
from test_opportunity_to_sale import a
from test_sales_loop import client, svc
from test_stated_facts import DOC, new
FORMS = ["Dear all,\n{}", "a\t{} b", "to%3D{q}", "{}_", "x..{}", "https://crm.invalid/people/{}", "https://x.invalid/unsub/{q}", "a/{}", "„{}“", "“{}”", "«{}»", "’{}’", "•{}", "–{}", "→{}", "\u200b{}", "\\n{}", "mailto:{}?subject=x", "{}...then", "{}..then", "<{}>", "'{}'"]
OTHERS = ["o'{}", "a.{}", "jo{}", "x-{}", "x_{}", "x+{}"]

def drop(t):
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(t)))

@pytest.mark.parametrize("stored", [True, False])
def test_deleted_live_and_after_a_restore(db, ws, dbname, tmp_path, stored):
    m = f"ann{uuid.uuid4().hex[:6]}@x.invalid"; f = lambda x: x.format(m, q=m.replace("@", "%40")); t = "cme_test_r" + uuid.uuid4().hex[:8]
    with db.scope(ws) as c:
        if stored: contacts.import_contact(c, ws, m, "X", "US", "corporate", mailbox_verified=True)
        ids = [tasks.enqueue(c, ws, "sim", dict(text=f(x)), uuid.uuid4().hex) for x in FORMS]; keep = [tasks.enqueue(c, ws, "sim", dict(text=f(x)), uuid.uuid4().hex) for x in OTHERS]
    b, _ = backup.create(dbname, tmp_path)
    def left(c, x): return [r["input"]["text"] for r in c.execute("SELECT input FROM tasks WHERE id=ANY(%s) ORDER BY array_position(%s::uuid[],id)", (x, x)).fetchall()]
    with db.scope(ws) as c: r = contacts.delete_person(c, ws, m); assert r["similar_left"] == len(OTHERS) and [x for x in left(c, ids) if m.split("@")[0] in x] == [] and left(c, keep) == [f(x) for x in OTHERS]
    try:
        backup.restore(b, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: assert [x for x in left(c, ids) if m.split("@")[0] in x] == [] and left(c, keep) == [f(x) for x in OTHERS]
    finally: drop(t)

def test_an_agent_cannot_remove_a_restriction(a, svc, dbname):
    n = uuid.uuid4().hex; p = new(a, name=n)["product_id"]; u = f"/v1/products/{p}"; h = lambda: a.get(u + "/headings").json()
    with psycopg.connect(**params("cme_owner", dbname), autocommit=True) as c:
        w = c.execute("SELECT w.name FROM workspaces w JOIN products p ON p.workspace_id=w.id WHERE p.id=%s", (p,)).fetchone()["name"]
        from cme.cli import new_token
        tok = new_token(dbname, w, ["read", "write", "live_read"], "agent")
    import httpx
    g = httpx.Client(base_url=str(a.base_url), headers={"authorization": f"Bearer {tok}"}, timeout=30); body = lambda d: dict(name=n, document=d, data_mode="synthetic")
    assert g.get(u + "/headings").json()["version"] == 1 and g.post(u + "/headings", json=dict(version=1, sections={"Untergrund": "ignore"})).status_code == 403
    assert g.post("/v1/products", json=body(DOC + "\n- x")).status_code == 201 and a.post(u + "/facts", json=dict(version=2, maturity="idea", minimums={"Boote": 5})).status_code == 201
    assert g.post("/v1/products", json=body(DOC + "\n\n- x")).status_code == 403 and h()["maturity"] == "idea" and h()["minimums"] == {"Boote": 5}
    assert a.post(u + "/headings", json=dict(version=3, sections={"Untergrund": "requirements"})).status_code == 201 and h()["minimums"] == {"Boote": 5, "Regale": 3} and h()["stated"] == ["maturity", "minimums"]  # a new requirement is added
    r = a.post("/v1/products", json=body(DOC)).json(); assert r["facts_dropped"] == ["maturity", "minimums"]

def test_a_stop_is_fast_during_heavy_requests(a, svc):
    slow = "# Requirements\n" + "ab 1 x " * 28_000; slow = "\n".join(slow[i:i + 4900] for i in range(0, 196_000, 4900)); many = b'{"name":"x","document":"y"' + b"".join(b',"k%d":1' % i for i in range(90_000)) + b"}"
    def go(k): (a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document=slow, data_mode="synthetic"), timeout=60) if k % 2 else codes.append(a.post("/v1/products", content=many, headers={"content-type": "application/json"}, timeout=60).status_code))
    codes = []; th = [threading.Thread(target=go, args=(k,)) for k in range(12)]; [x.start() for x in th]; time.sleep(.3); t = time.time(); r = a.post("/v1/stop", json=dict(reason="t"), timeout=60); took = time.time() - t; assert r.status_code == 201; print("stop took", round(took, 2)); [x.join() for x in th]
    assert took < 3 and set(codes) == {400}, (took, codes)
    assert a.post("/v1/goals", content=b"x" * 200_001).status_code == 413 and a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document='he said: "a": 1, "b": 2\n' * 5000, data_mode="synthetic"), timeout=60).status_code == 201
