"""A send without an answer: its mailbox waits, and a person who looked into the mailbox can say what happened. Nothing is ever sent again by it. Synthetic only."""
import uuid
import pytest
from cme.core import operations as ops
from cme.errors import CmeError
from helpers import outreach
from service import client
from test_domain_pause import box
from test_sales_loop import svc
from test_sending import POLICY, send
def unclear(db, owner, ws, x, minutes=20):
    p = ops.SandboxProvider(fail="after"); i, r = send(db, ws, x, p); assert r[0] == "outcome_unknown"; owner.execute("UPDATE operations SET dispatched_at=now()-make_interval(mins=>%s), settle_from=now()-make_interval(mins=>%s) WHERE id=%s", (minutes, minutes, i)); return i, p
state = lambda owner, i: owner.execute("SELECT state FROM operations WHERE id=%s", (i,)).fetchone()["state"]
def test_the_mailbox_waits_and_another_does_not(db, owner, ws):
    x, y, z = box(owner, ws, "a@firma.invalid"), box(owner, ws, "A@firma.invalid"), box(owner, ws, "b@firma.invalid"); i, _ = unclear(db, owner, ws, x)
    assert send(db, ws, y)[1] == ("held", ["SENDER_RESULT_UNKNOWN"]) and send(db, ws, z)[1][0] == "confirmed"; ops.settle_by_person(db, ws, i, True); assert "SENDER_RESULT_UNKNOWN" not in send(db, ws, box(owner, ws, "a@firma.invalid"))[1][1]
def test_a_message_approved_before_waits_too(db, owner, ws):
    x, y = box(owner, ws, "a@firma.invalid"), box(owner, ws, "a@firma.invalid")
    with db.scope(ws) as c: o = ops.prepare(c, ws, y["message"], y["sender"], uuid.uuid4().hex, POLICY)
    unclear(db, owner, ws, x); p = ops.SandboxProvider(); assert ops.execute(db, ws, o["id"], p, POLICY) == ("held", ["SENDER_RESULT_UNKNOWN"]) and not p.sent
def test_seen_in_the_mailbox_means_sent(db, owner, ws):
    x = outreach(owner, ws); i, p = unclear(db, owner, ws, x); assert ops.settle_by_person(db, ws, i, True) == "confirmed" and owner.execute("SELECT status s FROM messages WHERE id=%s", (x["message"],)).fetchone()["s"] == "sent" and len(p.sent) == 1
def test_not_there_means_not_sent_and_nothing_goes_again(db, owner, ws):
    x = outreach(owner, ws); i, p = unclear(db, owner, ws, x); assert ops.settle_by_person(db, ws, i, False) == "not_executed"; q = ops.SandboxProvider(); assert ops.execute(db, ws, i, q, POLICY)[0] == "not_executed" and not q.sent
def test_not_there_is_not_believed_too_early(db, owner, ws):
    i, _ = unclear(db, owner, ws, outreach(owner, ws), 5)
    with pytest.raises(CmeError): ops.settle_by_person(db, ws, i, False)
    assert state(owner, i) == "outcome_unknown" and ops.settle_by_person(db, ws, i, True) == "confirmed"
def test_only_an_unclear_send_can_be_settled(db, owner, ws, ws2):
    i = send(db, ws, outreach(owner, ws))[0]; j, _ = unclear(db, owner, ws, box(owner, ws, "u@firma.invalid"))
    for w, k in ((ws, i), (ws2, j), (ws, uuid.uuid4())):
        with pytest.raises(CmeError): ops.settle_by_person(db, w, k, False)
    assert (state(owner, i), state(owner, j)) == ("confirmed", "outcome_unknown")
def test_over_http(svc, dbname, owner, db):
    n = uuid.uuid4().hex; a, w = client(svc, dbname, ("read", "write", "approve"), n), client(svc, dbname, ("read", "write"), n); ws = owner.execute("SELECT id FROM workspaces WHERE name=%s", (n,)).fetchone()["id"]; i = send(db, ws, outreach(owner, ws))[0]; owner.execute("UPDATE operations SET state='outcome_unknown', mode='live', dispatched_at=now()-interval '1 hour' WHERE id=%s", (i,)); u = f"/v1/operations/{i}/settle"
    assert w.post(u, json=dict(sent=True)).status_code == 403 and a.post(u, json={}).status_code == 422 and a.post(u, json=dict(sent=True)).json() == dict(state="confirmed") and a.post(u, json=dict(sent=True)).status_code == 409
    assert owner.execute("SELECT reasons r FROM audit WHERE action='operation.settle' AND ref=%s", (str(i),)).fetchone()["r"] == ["sent"]
def test_a_worker_that_died_while_sending_counts_as_unclear(db, owner, ws):
    x = box(owner, ws, "a@firma.invalid"); i, _ = unclear(db, owner, ws, x); set_ = lambda m: owner.execute("UPDATE operations SET state='dispatched', settle_from=NULL, sending_since=NULL, dispatched_at=now()-make_interval(mins=>%s) WHERE id=%s", (m, i))  # died before the provider was called; with the mark see test_send_mark.py
    set_(5); assert send(db, ws, box(owner, ws, "a@firma.invalid"))[1] == ("held", ["SENDER_RESULT_UNKNOWN"])
    set_(0); assert send(db, ws, box(owner, ws, "a@firma.invalid"))[1][0] == "confirmed"  # still under way: two workers must not hold each other
    with pytest.raises(CmeError): ops.settle_by_person(db, ws, i, True)
    set_(20); assert ops.settle_by_person(db, ws, i, False) == "not_executed"
