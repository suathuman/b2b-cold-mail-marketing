"""Findings of the review of d284102: each attack that delayed a stop, and deletion of unusual data."""
import json, threading, time, unicodedata, uuid
import psycopg, pytest
from cme.core import backup, tasks
from cme.db import EFFECT_LOCK, params
from cme.guardian import contacts
from test_opportunity_to_sale import a
from test_sales_loop import client, svc
from test_stated_facts import DOC, new
from test_tenth_review import drop
J = {"content-type": "application/json"}

def stop(a): t = time.time(); r = a.post("/v1/stop", json=dict(reason="t"), timeout=60); return r.status_code, r.json().get("sending_ended"), time.time() - t

def test_a_stop_counts_while_others_hold_the_lock(a, dbname):
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); out = []; th = threading.Thread(target=lambda: out.append(stop(a))); th.start(); time.sleep(1)
        with psycopg.connect(**params("cme_owner", dbname)) as d: n = d.execute("SELECT count(*) n FROM stops WHERE reason='t' AND cleared_at IS NULL AND created_at>now()-interval '5 seconds'").fetchone()["n"]
        th.join(); assert n >= 1 and out[0][:2] == (201, False) and out[0][2] < 6, (n, out)
    assert stop(a)[:2] == (201, True)

DOCS = dict(pem="\n".join("-----BEGIN PRIVATE KEY-----" * 150 for _ in range(48)), minimums="# Requirements\n" + "\n".join("ab 1 x " * 690 for _ in range(40)))
@pytest.mark.parametrize("kind", ["word", "keys", "pem", "minimums"])
def test_a_stop_is_not_kept_out(a, kind):
    keys = b'{"name":"x"' + b"".join(b',"%df\\\\":1' % i for i in range(98_000)) + b"}"
    f = dict(word=lambda: a.post("/v1/sandbox/replies", json=dict(event_id=uuid.uuid4().hex, sender="x@y.invalid", text="unsubscribe " + "a" * 40_000), timeout=90).status_code,
             keys=lambda: a.post("/v1/products", content=keys, headers=J, timeout=90).status_code).get(kind, lambda: a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document=DOCS[kind], data_mode="synthetic"), timeout=90).status_code)
    got = []; th = [threading.Thread(target=lambda: got.append(f())) for _ in range(6)]; [t.start() for t in th]; time.sleep(.2); s = stop(a); [t.join() for t in th]; print(kind, "stop took", round(s[2], 2), got)
    assert s[0] == 201 and s[2] < 4 and set(got) <= {201, 400, 422, 503}

def test_long_replies_are_accepted(a):
    for ch in ("ş", "😀"):
        r = a.post("/v1/sandbox/replies", content=json.dumps(dict(event_id=uuid.uuid4().hex, sender="x@y.invalid", text="unsubscribe\n\n" + (ch * 9 + " ") * 9_900)).encode(), headers=J, timeout=60); assert r.status_code == 201, r.text
    x = []; [x := [x] for _ in range(60)]; assert a.post("/v1/goals", json=dict(objective="o", product_id=str(uuid.uuid4()), country="DE", idempotency_key="k", scenarios=[dict(a=x)])).status_code == 422

def test_an_agent_cannot_undo_a_heading(a, svc, dbname):
    n = uuid.uuid4().hex; p = new(a, name=n)["product_id"]; agent = client(svc, dbname, ("read", "write", "live_read")); assert a.post(f"/v1/products/{p}/headings", json=dict(version=1, sections={"Untergrund": "requirements"})).status_code == 201
    from cme.cli import new_token
    with psycopg.connect(**params("cme_owner", dbname)) as c: w = c.execute("SELECT w.name FROM workspaces w JOIN products p ON p.workspace_id=w.id WHERE p.id=%s", (p,)).fetchone()["name"]
    agent.headers["authorization"] = "Bearer " + new_token(dbname, w, ["read", "write", "live_read"], "agent")
    assert agent.post("/v1/products", json=dict(name=n, document=DOC.replace("Untergrund", "Untergrund:: x"), data_mode="synthetic")).status_code == 403 and a.get(f"/v1/products/{p}/headings").json()["minimums"] == {"Regale": 3}

def test_unusual_data_live_and_after_a_restore(db, ws, dbname, tmp_path):
    m = f"ann{uuid.uuid4().hex[:6]}@müller.invalid"; l = m.split("@")[0]; pc = "m%C3%BCller.invalid"; t = "cme_test_r" + uuid.uuid4().hex[:8]
    odd = [f"{l}%40{pc}", f"?u=%3Fe%3D{l}%2540{pc}", f"{l}&#64;müller.invalid", f"{l}@xn--mller-kva.invalid", f"{l} (at) müller.invalid", f"{l}@" + unicodedata.normalize("NFD", "müller.invalid")]; other = unicodedata.normalize("NFD", "mü") + m
    deep = "[" * 900 + json.dumps("to " + m) + "]" * 900; clear = "[" * 900 + '"x"' + "]" * 900
    with db.scope(ws) as c:
        ids = [tasks.enqueue(c, ws, "sim", dict(text=x), uuid.uuid4().hex) for x in (*odd, other)]; d = [tasks.enqueue(c, ws, "sim", {}, uuid.uuid4().hex) for _ in range(2)]
        for i, x in zip(d, (deep, clear)): c.execute("UPDATE tasks SET input=jsonb_build_object('a',%s::jsonb) WHERE id=%s", (x, i))
    b, _ = backup.create(dbname, tmp_path); q = "SELECT input::text x FROM tasks WHERE id=%s"
    def check(c, near=None):
        left = [c.execute(q, (i,)).fetchone()["x"] for i in ids]; assert m not in c.execute(q, (d[0],)).fetchone()["x"] and c.execute(q, (d[1],)).fetchone()["x"].count("[") == 900 and other in json.loads(left[-1])["text"]
        return sum(l in x for x in left[:-1])
    with db.scope(ws) as c: r = contacts.delete_person(c, ws, m); n = check(c); print("left and counted", n, r); assert r["similar_left"] >= n
    try:
        backup.restore(b, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: check(c)
    finally: drop(t)
