"""Whoever ends the wait for a person says whether a person or a mail system wrote. The rules cannot always see it: in the second blind set 19 of 40 notices looked like answers. Synthetic only."""
import itertools, uuid
import pytest
from cme.errors import CmeError
from cme.guardian import policy as G
from cme.sales import replies, today
from helpers import outreach
from service import client
from test_company_rule import firm, person, qualified
from test_origin_and_proof import NOW, consent, live, origin, reasons
from test_person_rule import again, older
from test_sales_loop import svc
from test_sending import reply, send
ROW = "We have received your message and will reply within two working days."
def three(db, owner, ws, text, subject=None):
    x = outreach(owner, ws); ms = [x, *(again(owner, ws, x, False) for _ in range(3))]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=text, headers={"Subject": subject} if subject else {}, **{"from": x["email"]}))
    return x, ms[3]
def let(db, ws, x, **k):
    with db.scope(ws) as c: replies.release(c, ws, x["contact"], **k)
counted = lambda owner, x: owner.execute("SELECT counts_as_reply n FROM replies WHERE message_id=%s", (x["message"],)).fetchone()["n"]

def test_a_notice_that_looked_like_an_answer_does_not_reset_the_limit(db, owner, ws):
    x, m = three(db, owner, ws, ROW); assert counted(owner, x); let(db, ws, x, written_by="machine"); assert not counted(owner, x) and "PERSON_LIMIT_REACHED" in send(db, ws, m)[1][1]
def test_an_answer_that_looked_like_a_notice_does(db, owner, ws):
    x, m = three(db, owner, ws, "We have our own tool for this.", "Out of office software"); assert not counted(owner, x); let(db, ws, x, written_by="person"); assert counted(owner, x) and send(db, ws, m)[1][0] == "confirmed"
def test_without_a_word_nothing_changes(db, owner, ws):
    x, m = three(db, owner, ws, "Who are you?"); let(db, ws, x); assert counted(owner, x) and send(db, ws, m)[1][0] == "confirmed"
@pytest.mark.parametrize("mark", ["restored", "data_conflict"])
def test_where_nobody_answered_there_is_nothing_to_say(db, owner, ws, mark):
    x = outreach(owner, ws, contact=dict(needs_person=mark))
    with pytest.raises(CmeError): let(db, ws, x, written_by="person", country="CH", recipient_type="corporate")
def test_an_earlier_answer_keeps_its_count(db, owner, ws):
    x, _ = three(db, owner, ws, "Who are you?"); let(db, ws, x); reply(db, ws, x, ROW); let(db, ws, x, written_by="machine")
    assert [r["n"] for r in owner.execute("SELECT counts_as_reply n FROM replies WHERE message_id=%s ORDER BY received_at", (x["message"],))] == [True, False]
@pytest.mark.parametrize("text,headers", [("452 4.2.2 mailbox full", {"Content-Type": "multipart/report; report-type=delivery-status"}), ("I am back on Monday.", {"Auto-Submitted": "auto-replied"}), ("Your request 4711 was opened.", {"Auto-Submitted": "auto-generated"})])
def test_what_a_machine_certainly_wrote_is_no_person(db, owner, ws, text, headers):
    x = outreach(owner, ws); m = again(owner, ws, x, False); assert send(db, ws, x)[1][0] == "confirmed"
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=text, headers=headers, **{"from": x["email"]}))
    with pytest.raises(CmeError): let(db, ws, x, written_by="person")
    let(db, ws, x); assert "PERSON_CONTACTED_RECENTLY" in send(db, ws, m)[1][1]
def test_only_the_last_notice_loses_its_count(db, owner, ws):
    x, _ = three(db, owner, ws, "Who are you?"); reply(db, ws, x, ROW); let(db, ws, x, written_by="machine")
    assert [r["n"] for r in owner.execute("SELECT counts_as_reply n FROM replies WHERE message_id=%s ORDER BY received_at", (x["message"],))] == [True, False]
def test_a_notice_after_the_answer_is_not_counted_as_the_answer(db, owner, ws):
    x, _ = three(db, owner, ws, "Who are you?")
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text="I am back on Monday.", headers={"Auto-Submitted": "auto-replied"}, **{"from": x["email"]}))
    let(db, ws, x, written_by="person"); assert [r["n"] for r in owner.execute("SELECT counts_as_reply n FROM replies WHERE message_id=%s ORDER BY received_at", (x["message"],))] == [True, False]
def _answers(db, ws): return {i["what"]: i["n"] for i in _show(db, ws)["todo"]}["answers"]
def test_one_company_written_in_two_ways_is_one_line(db, owner, ws):
    k = firm(owner, ws); owner.execute("UPDATE companies SET name='Muster AG' WHERE id=%s", (k,)); x = person(owner, ws, k); owner.execute("UPDATE contacts SET company='Muster' WHERE id=%s", (x["contact"],)); m = again(owner, ws, x, False)
    assert send(db, ws, m)[1][0] == "confirmed"; owner.execute("UPDATE messages SET opportunity_id=NULL WHERE id=%s", (m["message"],)); reply(db, ws, x | m, "Who are you?"); assert _answers(db, ws) == 1
def test_a_stranger_of_the_same_name_is_another_line(db, owner, ws):
    k = firm(owner, ws); owner.execute("UPDATE companies SET name='Muster' WHERE id=%s", (k,)); a, b = person(owner, ws, k), outreach(owner, ws, contact=dict(company="Muster"))
    for x in (a, b): assert send(db, ws, x)[1][0] == "confirmed"; reply(db, ws, x, "Who are you?")
    assert _answers(db, ws) == 2
def test_a_refusal_under_an_absence_subject_holds_the_colleague(db, owner, ws):
    k = firm(owner, ws); a, b = person(owner, ws, k), person(owner, ws, k); assert send(db, ws, a)[1][0] == "confirmed"; older(owner, a, 20)
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=a["message"], text="We have our own tool for this and will stay with it.", headers={"Subject": "Out of office software"}, **{"from": a["email"]}))
    assert "COLLEAGUE_ANSWERED" in send(db, ws, b)[1][1]
@pytest.mark.parametrize("order", list(itertools.permutations(["existing_customer", "requested_contact"])))
def test_gate_and_proof_look_at_the_same_consent(db, owner, ws, live, order):
    x = outreach(owner, ws, country="DE", sender=dict(jurisdiction="DE")); origin(db, ws, x)
    for b in order: consent(db, ws, x, basis=b, channel="contract" if b == "existing_customer" else "phone")
    r = reasons(db, ws, x); assert "CONSENT_NOT_PROVEN" in r and not any("CONSENT_REQUIRED" in y for y in r)  # one sufficient basis is enough, but it is the one that needs the proof
    consent(db, ws, x, basis="requested_contact", channel="mail_from_person"); assert "CONSENT_NOT_PROVEN" not in reasons(db, ws, x)
def test_a_send_that_never_reported_back_is_listed(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); n = lambda: {i["what"]: i["n"] for i in _show(db, ws)["todo"]}.get("unknown", 0)
    owner.execute("UPDATE operations SET state='dispatched', dispatched_at=now() WHERE message_id=%s", (x["message"],)); assert n() == 0; owner.execute("UPDATE operations SET dispatched_at=now()-interval '3 minutes' WHERE message_id=%s", (x["message"],)); assert n() == 1
def _show(db, ws):
    with db.scope(ws) as c: return today.show(c)
def test_over_http(svc, dbname, owner):
    n = uuid.uuid4().hex; a = client(svc, dbname, ("read", "write", "approve"), n); w = owner.execute("SELECT id FROM workspaces WHERE name=%s", (n,)).fetchone(); w = w or owner.execute("SELECT id FROM workspaces ORDER BY created_at DESC LIMIT 1").fetchone(); x = outreach(owner, w["id"], contact=dict(needs_person="ambiguous")); u = f"/v1/contacts/{x['contact']}/release"
    assert a.post(u, json=dict(written_by="ghost")).status_code == 422 and a.post(u, json=dict(written_by="machine")).json() == dict(released=True)
