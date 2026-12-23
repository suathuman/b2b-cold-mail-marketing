"""Findings of the last core review on 22 Dec."""
import datetime as dt, json, socket, time, uuid
import psycopg, pytest
from psycopg import sql
from cme.core import backup, tasks
from cme.db import Database, params
from cme.discovery import adapters, watch
from cme.errors import CmeError
from cme.guardian import contacts
from cme.intelligence import signals
from test_opportunity_to_sale import a
from test_sales_loop import svc
D = dict(words=["Archivierung"], country="DEU")
def prod(c, ws): return c.execute("INSERT INTO products(workspace_id,name,current_version) VALUES (%s,%s,0) RETURNING id", (ws, uuid.uuid4().hex)).fetchone()["id"]

def test_stalled_requests_do_not_keep_a_stop_out(a, svc):
    s = []
    for path in ["/v1/stop"] * 12 + ["/v1/products"] * 30:
        x = socket.create_connection(("127.0.0.1", svc.port)); x.sendall(f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{svc.port}\r\nContent-Type: application/json\r\nContent-Length: 50\r\n\r\n".encode()); s.append(x)
    time.sleep(.5); t = time.time(); assert a.get("/v1/health").status_code == 200 and a.post("/v1/stop", json=dict(reason="t")).status_code == 201 and time.time() - t < 3
    s[0].settimeout(9); assert b" 408 " in s[0].recv(99); [x.close() for x in s]
    assert a.post("/v1/products", content=b"x" * 2_100_000).status_code == 413

def test_deleting_brien_leaves_o_brien(db, ws):
    with db.scope(ws) as c:
        mk = lambda m: tasks.enqueue(c, ws, "sim", dict(recipient=dict(email=m), note=f"to {m}"), uuid.uuid4().hex); names = ["o'brien@x.invalid", "_brien@x.invalid", "d/brien@x.invalid"]; ids = [mk(m) for m in names]; contacts.delete_person(c, ws, "brien@x.invalid")
        got = [c.execute("SELECT input i, status s FROM tasks WHERE id=%s", (i,)).fetchone() for i in ids]
    assert [g["i"]["recipient"]["email"] for g in got] == names and got[0]["i"]["note"] == "to o'brien@x.invalid" and all(g["s"] != "cancelled" for g in got)

def test_restore_keeps_a_deleted_person_out_and_searches_off(db, ws, dbname, tmp_path):
    m = f"p{uuid.uuid4().hex[:8]}@x.invalid"
    with db.scope(ws) as c: p = prod(c, ws); w = watch.add(c, ws, p, "DE", D); on = watch.add(c, ws, p, "DE", dict(words=["Neu"], country="DEU")); tasks.enqueue(c, ws, "sim", dict(recipient=dict(email=m)), uuid.uuid4().hex); tasks.enqueue(c, ws, "sim", dict(text=f"\n{m}."), uuid.uuid4().hex)
    f, _ = backup.create(dbname, tmp_path)
    with db.scope(ws) as c: contacts.delete_person(c, ws, m); watch.end(c, ws, w)
    for live, want in ((dbname, {str(on)}), (None, set())):
        t = "cme_test_r" + uuid.uuid4().hex[:8]
        try:
            backup.restore(f, t, live)
            with psycopg.connect(**params("cme_owner", t)) as r:
                assert {str(x["id"]) for x in r.execute("SELECT id FROM watches WHERE ended_at IS NULL AND workspace_id=%s", (ws,)).fetchall()} == want
                if live: assert r.execute("SELECT count(*) n FROM tasks WHERE input::text LIKE %s", (f"%{m}%",)).fetchone()["n"] == 0
        finally:
            with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(t)))
    with db.scope(ws) as c: watch.end(c, ws, on)

def test_searches_that_cannot_work_and_repeats(db, ws):
    with db.scope(ws) as c:
        p = prod(c, ws)
        for country, d in (("DE", D | dict(country="FRA")), ("US", D | dict(country="XXX")), ("CH", D | dict(country="CHE"))):
            with pytest.raises(CmeError): watch.add(c, ws, p, country, d)
        w = watch.add(c, ws, p, "DE", D); c.execute("UPDATE watches SET last_day=current_date"); watch.end(c, ws, w); w = watch.add(c, ws, p, "DE", D); assert watch.run_due(c, ws) == []; watch.end(c, ws, w)

def test_signal_ends():
    now = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc); o = lambda h, exp, event=now: dict(root_event="u", type="tender", origin="ted", direct=True, closed=False, observed_at=now - dt.timedelta(hours=h), event_at=event, expires_at=exp)
    n = lambda *x: len(signals.fuse(x, dict(tender=1.0), now)["active"]); day = dt.timedelta(days=1)
    assert n(o(5, now - day), o(1, None)) == 1 and n(o(5, None), o(1, now - day)) == 0 and n(o(1, now + day, now - 400 * day)) == 1 and n(o(1, None, now - 400 * day)) == 0
    x = {"publication-number": "1-2026", "notice-title": {"eng": "t"}, "buyer-name": {"deu": ["B"]}, "buyer-country": ["DEU"], "publication-date": "2026-12-01", "deadline-receipt-tender-date-lot": ["9999-12-31-01:00"]}
    with pytest.raises(CmeError) as e: adapters.parse(adapters.Ted(), json.dumps(dict(notices=[x])).encode(), {})
    assert e.value.code == "schema_drift"
