"""Regression tests for the fourth independent review."""
import datetime as dt, threading, uuid
import psycopg, pytest
from cme.core import backup, operations as ops
from cme.db import Database, params
from cme.discovery import adapters, export, sources
from cme.guardian import contacts
from cme.worker import sweep
from helpers import POLICY, outreach

def target(): return "cme_test_r" + uuid.uuid4().hex[:8]
def drop(t):
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {t} WITH (FORCE)")

def dbs():
    with psycopg.connect(**params("cme_owner", "postgres")) as c: return {r["datname"] for r in c.execute("SELECT datname FROM pg_database")}

def test_1_failed_restore_leaves_nothing_and_never_touches_an_existing_database(db, dbname, ws, tmp_path):
    f, _ = backup.create(dbname, tmp_path); t = target()
    with pytest.raises(psycopg.OperationalError): backup.restore(f, t, "cme_test_does_not_exist")
    assert t not in dbs()
    try:
        backup.restore(f, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: c.execute("CREATE TABLE mine (x int)")
        with pytest.raises(FileExistsError): backup.restore(f, t, dbname)
        f.write_bytes(b"damaged")
        with pytest.raises(FileExistsError): backup.restore(f, t)
        with pytest.raises(FileExistsError): backup.restore(f, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: c.execute("SELECT * FROM mine")
        assert dbname in dbs()
    finally: drop(t)

def test_1_4_raised_limit_and_receipts_are_taken_over(db, dbname, ws, tmp_path):
    cost = lambda n: dict(budget="m", amount_minor=n, currency="CHF")
    class NoAnswer(ops.DurableSandbox):
        def send(self, k, m): super().send(k, m); raise TimeoutError
    with db.scope(ws) as c: c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',50)", (ws,)); o = outreach(c, ws); a = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY, cost=cost(40))
    f, _ = backup.create(dbname, tmp_path); ops.execute(db, ws, a["id"], NoAnswer(db, ws), POLICY)
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE budgets SET limit_minor=500 WHERE workspace_id=%s", (ws,))
    with db.scope(ws) as c: x = outreach(c, ws, sender=dict(email="other@example.invalid")); b = ops.prepare(c, ws, x["message"], x["sender"], "k2", POLICY, cost=cost(90))  # its own mailbox: the first one waits for its unclear send
    ops.execute(db, ws, b["id"], ops.SandboxProvider(), POLICY); t = target()
    try:
        backup.restore(f, t, dbname); r = Database(t, 2); assert sweep(r, settle_after=0)[str(ws)][str(a["id"])] == "confirmed"; r.close()
        with psycopg.connect(**params("cme_owner", t)) as c: assert c.execute("SELECT limit_minor l, spent_minor s, reserved_minor r FROM budgets WHERE workspace_id=%s", (ws,)).fetchone() == dict(l=500, s=130, r=0)
    finally: drop(t)

def test_2_parallel_imports_with_other_countries_hold(db, ws):
    for i in range(10):
        out, b = [], threading.Barrier(2)
        def go(co):
            b.wait()
            with db.scope(ws) as c: out.append(contacts.import_contact(c, ws, f"p{i}@example.invalid", "X", co, "corporate", mailbox_verified=True)["status"])
        t = [threading.Thread(target=go, args=(x,)) for x in ("US", "CH")]; [x.start() for x in t]; [x.join() for x in t]; assert sorted(out) == ["data_conflict", "verified"]
    with db.scope(ws) as c: assert c.execute("SELECT count(*) n FROM contacts WHERE needs_person='data_conflict'").fetchone()["n"] == 10

def test_5_export_works_again_after_new_collection(db, ws):
    s, now = sources.load(), dt.datetime.now(dt.timezone.utc); new = s["ted"] | dict(policy_version="new"); rec = lambda i: [adapters.Record(source_id="ted", source_record_id=i, name="Synthetic", country="DE", kind="tender", title="t", locator=i)]
    with db.scope(ws) as c:
        adapters.store(c, ws, s["ted"], rec("1"), now, "synthetic"); n = lambda: len(export.companies(c, s | dict(ted=new))["companies"]); assert n() == 0
        adapters.store(c, ws, new, rec("2"), now + dt.timedelta(minutes=1), "synthetic"); assert n() == 1

def test_7_sweep_continues_after_an_error(db, ws, ws2, monkeypatch):
    real, seen = ops.reconcile, []
    for w in (ws, ws2):
        with db.scope(w) as c: o = outreach(c, w); i = ops.prepare(c, w, o["message"], o["sender"], "k", POLICY)["id"]
        ops.execute(db, w, i, ops.SandboxProvider("after"), POLICY)
    def once(d, w, *a, **k):
        seen.append(w)
        if len(seen) == 1: raise RuntimeError
        return real(d, w, *a, **k)
    monkeypatch.setattr(ops, "reconcile", once); sweep(db); assert {ws, ws2} <= set(seen)
