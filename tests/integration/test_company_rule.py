"""One company is one conversation: an answer or a recent message to one person holds the others. Synthetic only."""
import threading, uuid
import pytest
from psycopg.types.json import Jsonb
from cme.core import operations as ops
from cme.errors import CmeError
from cme.guardian import company, policy as G
from cme.sales import replies
from helpers import POLICY, outreach
from test_sending import reply, send, case

@pytest.fixture(autouse=True)
def qualified(monkeypatch):
    from cme import capabilities as K; monkeypatch.setattr(K, "decisions", lambda c, o: {"qualified_candidate"})  # the decision has its own tests

def firm(owner, ws, **k): return owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) VALUES (%s,'US',%s,'synthetic') RETURNING id", (ws, uuid.uuid4().hex)).fetchone()["id"]
def person(owner, ws, k):
    o = outreach(owner, ws, sender=dict(email=uuid.uuid4().hex + "@example.invalid")); op = owner.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'qualified_candidate',%s) RETURNING id", (ws, o["product"], k, Jsonb({}))).fetchone()["id"]
    owner.execute("UPDATE messages SET opportunity_id=%s WHERE id=%s", (op, o["message"])); return o
def prep(db, ws, o):
    with db.scope(ws) as c: return ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)
run = lambda db, ws, i: ops.execute(db, ws, i, ops.SandboxProvider(), POLICY)

def test_one_person_of_a_company_at_a_time(db, owner, ws):
    k = firm(owner, ws); x, y, z = person(owner, ws, k), person(owner, ws, k), person(owner, ws, firm(owner, ws))
    assert send(db, ws, x)[1][0] == "confirmed" and send(db, ws, z)[1][0] == "confirmed"
    s, why = send(db, ws, y)[1]; assert s != "confirmed" and why == ["COLLEAGUE_CONTACTED_RECENTLY"]
    owner.execute("UPDATE operations SET dispatched_at=now()-interval '15 days' WHERE message_id=%s", (x["message"],)); assert send(db, ws, y)[1][0] == "confirmed"

def test_two_colleagues_at_the_same_moment(db, owner, ws):
    for _ in range(4):
        k = firm(owner, ws); ids = [prep(db, ws, person(owner, ws, k))["id"] for _ in range(4)]; got = []
        ts = [threading.Thread(target=lambda i=i: got.append(run(db, ws, i)[0])) for i in ids]; [t.start() for t in ts]; [t.join() for t in ts]; assert sorted(got) == ["confirmed", "held", "held", "held"]

@pytest.mark.parametrize("text", ["Please remove me from your list.", "Sounds good, call me.", "Who are you?", "Not interested."])
def test_an_answer_holds_the_colleagues_until_a_person_decides(db, owner, ws, text):
    k = firm(owner, ws); x, y = person(owner, ws, k), person(owner, ws, k); waiting = prep(db, ws, y); assert waiting["state"] == "prepared"
    send(db, ws, x); reply(db, ws, x, text)
    r = owner.execute("SELECT state, reasons FROM operations WHERE id=%s", (waiting["id"],)).fetchone(); assert r["state"] == "cancelled" and "COLLEAGUE_ANSWERED" in r["reasons"]
    owner.execute("UPDATE operations SET dispatched_at=now()-interval '40 days' WHERE message_id=%s", (x["message"],)); assert send(db, ws, y)[1][1] == ["COLLEAGUE_ANSWERED"]
    with db.scope(ws) as c: h = company.open_holds(c); assert [z["company_id"] for z in h] == [k]; company.release(c, ws, k, "asked for the other person")
    assert send(db, ws, y)[1][0] == "confirmed"
    with db.scope(ws) as c, pytest.raises(CmeError): company.release(c, ws, k, "again")

def test_absence_and_undeliverable_mail_are_no_answer(db, owner, ws):
    k = firm(owner, ws); x = person(owner, ws, k); send(db, ws, x); assert reply(db, ws, x, "I am out of the office until Monday.", **{"Auto-Submitted": "auto-replied"})["cls"] == "auto_reply"; reply(db, ws, x, "no such user", **{"Content-Type": "multipart/report; report-type=delivery-status"})
    with db.scope(ws) as c: assert company.open_holds(c) == []

def test_merged_records_are_one_company_and_a_deleted_person_leaves_the_hold(db, owner, ws):
    from cme.guardian import contacts
    k, dup = firm(owner, ws), firm(owner, ws); x, y = person(owner, ws, dup), person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "Not interested."); owner.execute("UPDATE companies SET merged_into=%s WHERE id=%s", (k, dup))
    with db.scope(ws) as c: assert company.open_holds(c)[0]["company_id"] == k; contacts.delete_person(c, ws, x["email"])
    assert send(db, ws, y)[1][1] == ["COLLEAGUE_ANSWERED"]
    with db.scope(ws) as c: company.release(c, ws, k, "ok")
    assert send(db, ws, y)[1][0] == "confirmed"

def test_other_projects_see_nothing(db, owner, ws, ws2=None):
    k = firm(owner, ws); x = person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "Not interested."); other = owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", (uuid.uuid4().hex,)).fetchone()["id"]
    with db.scope(other) as c: assert company.open_holds(c) == []
    with db.scope(other) as c, pytest.raises(CmeError): company.release(c, other, k, "x")

def test_a_restore_keeps_what_was_answered_after_the_backup(db, owner, ws, dbname, tmp_path):
    import psycopg
    from cme.core import backup
    from cme.db import params
    k, k2 = firm(owner, ws), firm(owner, ws); x, z = person(owner, ws, k), person(owner, ws, k2); [send(db, ws, o) for o in (x, z)]; reply(db, ws, z, "Not interested.")
    f, _ = backup.create(dbname, tmp_path); reply(db, ws, x, "Not interested."); n = "cme_restored_" + uuid.uuid4().hex[:8]
    with db.scope(ws) as c: company.release(c, ws, k2, "settled")
    try:
        backup.restore(f, n, dbname)
        with psycopg.connect(**params("cme_owner", n)) as c: assert {r["k"]: r["r"] is None for r in c.execute("SELECT company_id k, released_at r FROM company_holds WHERE company_id=ANY(%s)", ([k, k2],)).fetchall()} == {k: True, k2: False}
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)")

def test_a_release_also_ends_the_quiet_days(db, owner, ws):
    k = firm(owner, ws); x, y, z = (person(owner, ws, k) for _ in range(3)); send(db, ws, x); reply(db, ws, x, "Please write to my colleague.")
    with db.scope(ws) as c: company.release(c, ws, k, "asked for the colleague")
    assert send(db, ws, y)[1][0] == "confirmed" and send(db, ws, z)[1][1] == ["COLLEAGUE_CONTACTED_RECENTLY"]  # only what was sent before the decision is settled by it

def test_deleting_a_person_does_not_free_the_colleagues(db, owner, ws):
    from cme.guardian import contacts
    k, old = firm(owner, ws), firm(owner, ws); x, y, u, v = person(owner, ws, k), person(owner, ws, k), person(owner, ws, old), person(owner, ws, old); send(db, ws, x); send(db, ws, u)
    owner.execute("UPDATE operations SET dispatched_at=now()-interval '20 days' WHERE message_id=%s", (u["message"],))
    with db.scope(ws) as c: contacts.delete_person(c, ws, x["email"]); contacts.delete_person(c, ws, u["email"]); assert [(h["company_id"], h["reasons"]) for h in company.open_holds(c)] == [(k, ["person_deleted"])]
    assert send(db, ws, y)[1][1] == ["COLLEAGUE_ANSWERED"] and send(db, ws, v)[1][0] == "confirmed"

@pytest.mark.parametrize("text", ["Please remove me from your list.", "Sounds good, call me."])
def test_an_answer_without_a_thread_holds_the_company_too(db, owner, ws, text):
    k = firm(owner, ws); x, y = person(owner, ws, k), person(owner, ws, k); send(db, ws, x)
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, **{"from": f"X <{x['email']}>"}, text=text, headers={}, message_id=None)); assert [h["company_id"] for h in company.open_holds(c)] == [k]
    owner.execute("UPDATE operations SET dispatched_at=now()-interval '40 days' WHERE message_id=%s", (x["message"],)); assert send(db, ws, y)[1][1] == ["COLLEAGUE_ANSWERED"]
