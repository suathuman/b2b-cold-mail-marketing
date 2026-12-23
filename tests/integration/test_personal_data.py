"""Deletion of a person through the service, and the list of old data. Synthetic data."""
import uuid
import psycopg
from cme.db import params
from service import client, product
from test_opportunity_to_sale import a
from test_sales_loop import op, start, svc
def everywhere(dbname, needle):
    """Every table that still contains the text."""
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        t = [r["t"] for r in c.execute("SELECT c.oid::regclass::text t FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind='r'").fetchall()]
        return [x for x in t if c.execute(f"SELECT 1 FROM {x} z WHERE z::text ILIKE %s LIMIT 1", (f"%{needle}%",)).fetchone()]

def test_deleted_person_is_found_nowhere(a, svc, dbname):
    m = f"Pat.{uuid.uuid4().hex}@acme.invalid"; pid = product(a); op(a, start(a, pid, email=m)); assert "tasks" in everywhere(dbname, m)
    d = lambda c, x: c.post("/v1/contacts/delete", json=dict(email=x)); assert d(client(svc, dbname, ("read", "write")), m).status_code == 403 and d(a, "nobody").status_code == 422
    assert d(client(svc, dbname, ("read", "write", "approve")), m).json()["contacts"] == 0 and "contacts" in everywhere(dbname, m)  # another workspace deletes nothing here
    assert d(a, m.lower()).json()["contacts"] == 1 and everywhere(dbname, m) == [] and a.get("/v1/operations").status_code == 200
    assert start(a, pid, email=m).status_code == 403 and everywhere(dbname, m) == []

def test_old_data_is_listed_and_nothing_is_deleted(a, dbname):
    m = f"{uuid.uuid4().hex}@acme.invalid"; op(a, start(a, product(a), email=m)); assert a.get("/v1/data/old").json()["contacts"] == []
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE contacts SET created_at=now()-interval '400 days' WHERE email=%s", (m,))
    assert [x["email"] for x in a.get("/v1/data/old").json()["contacts"]] == [m] and "contacts" in everywhere(dbname, m)

def test_unknown_opt_out_waits_for_a_person(a, svc, dbname):
    r = a.post("/v1/sandbox/replies", json=dict(event_id=uuid.uuid4().hex, sender="alias@elsewhere.invalid", text="unsubscribe")).json(); assert r["action"] == "review"
    x = a.get("/v1/replies/open").json()["replies"]; assert [(y["class"], y["company"]) for y in x] == [("opt_out", None)]; u = f"/v1/replies/{x[0]['id']}/done"
    assert client(svc, dbname, ("read", "write")).post(u).status_code == 403 and a.post(u).status_code == 200 and a.post(u).status_code == 404 and a.get("/v1/replies/open").json()["replies"] == []

def test_stop_and_opt_out_do_not_wait_for_a_pool_connection(a, dbname):
    """Sixty requests wait for the effect lock and use up the pool and could use up the threads. The stop still reaches the lock queue."""
    import threading, time, httpx
    W = "SELECT count(*) n FROM pg_locks l JOIN pg_database d ON d.oid=l.database WHERE l.locktype='advisory' AND NOT l.granted AND d.datname=current_database()"
    got = []; call = lambda path, body: got.append((path, httpx.post(str(a.base_url) + path, json=body, headers=dict(a.headers), timeout=60).status_code))
    with psycopg.connect(**params("cme_owner", dbname)) as hold, psycopg.connect(**params("cme_owner", dbname), autocommit=True) as see:
        def until(n):
            for _ in range(80):
                if see.execute(W).fetchone()["n"] >= n: return True
                time.sleep(.1)
        hold.execute("SELECT pg_advisory_xact_lock(7001)")
        t = [threading.Thread(target=call, args=("/v1/products", dict(name=f"Synthetic {i}", document="# Status\nready", data_mode="synthetic"))) for i in range(60)]; [x.start() for x in t]
        assert until(12); n = see.execute(W).fetchone()["n"]
        u = [threading.Thread(target=call, args=x) for x in (("/v1/stop", dict(reason="test")), ("/v1/sandbox/replies", dict(event_id="e", sender="q@x.invalid", text="unsubscribe")), ("/v1/contacts/delete", dict(email="q@x.invalid")))]; [x.start() for x in u]
        ok = until(n + 3); hold.rollback(); [x.join() for x in t + u]
    assert ok and all(s < 300 or (s == 503 and p == "/v1/products") for p, s in got) and sum(s < 300 for _, s in got) >= 27, got
