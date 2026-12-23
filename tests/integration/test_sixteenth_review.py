"""Findings of the fourth independent review of 22 December. Synthetic only."""
import datetime as dt, time, uuid
import pytest
from cme.core import backup, operations as ops
from cme.db import migrate
from cme.discovery import contracts as X
from cme.guardian import contacts, policy as G, proof
from cme.sales import replies, today
from helpers import outreach
from test_company_rule import firm, person, qualified
from test_mail_reports import kept
from test_origin_and_proof import DAY, consent, live, origin, reasons
from test_person_rule import again, older
from test_sending import reply, send
from test_thirteenth_review import old_hash, old_person, restored
def look(db, ws):
    with db.scope(ws) as c: return today.show(c)
items = lambda r: {i["what"]: i["n"] for i in r["todo"]}

def test_1_another_complete_record_does_not_prove_the_one_that_decides(db, owner, ws, live):
    x = outreach(owner, ws, country="CH", sender=dict(jurisdiction="DE")); origin(db, ws, x); consent(db, ws, x, channel="phone", wording=""); consent(db, ws, x, basis="existing_customer", channel="contract"); assert "CONSENT_NOT_PROVEN" in reasons(db, ws, x)
    consent(db, ws, x); assert "CONSENT_NOT_PROVEN" not in reasons(db, ws, x)
def test_2_a_restore_keeps_the_mark_of_a_bought_list(db, owner, ws, dbname, tmp_path):
    x = outreach(owner, ws); origin(db, ws, x, "public_register"); f, _ = backup.create(dbname, tmp_path); origin(db, ws, x, "bought_list")
    assert restored(f, dbname, lambda c: {r["kind"] for r in c.execute("SELECT kind FROM contact_origins WHERE contact_id=%s", (x["contact"],))}) == {"public_register", "bought_list"}
def test_3_and_5_an_unknown_result_is_named(db, owner, ws):
    x, y = outreach(owner, ws), outreach(owner, ws, sender=dict(email="other@example.invalid"))  # two mailboxes: one would wait for its unclear send
    for o, state in ((x, "outcome_unknown"), (y, "not_executed")): assert send(db, ws, o)[1][0] == "confirmed"; owner.execute("UPDATE operations SET state=%s WHERE message_id=%s", (state, o["message"]))
    r = look(db, ws); assert r["sending"]["stage"] == "unknown" and items(r)["unknown"] == 1 and r["sending"]["steps"]["sent"] == 0
    with db.scope(ws) as c: a, b = (proof.about(c, ws, o["email"])["messages"][0] for o in (x, y)); assert a["sent_at"] is None and a["perhaps_sent_at"] and b["sent_at"] is None and b["perhaps_sent_at"] is None
def test_4_many_companies_do_not_slow_the_list(db, owner, ws):
    owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) SELECT %s,'DE','Firma '||md5(g::text),'synthetic' FROM generate_series(1,2000) g", (ws,)); t = time.process_time(); look(db, ws); assert time.process_time() - t < .3  # comparing all of them took 1.1 s
def test_6_a_release_and_an_answer_survive_the_join(db, owner, ws, dbname):
    x = old_person(owner, ws); ms = [x, *(again(owner, ws, x, False) for _ in range(3))]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    reply(db, ws, x, "Who are you?")
    with db.scope(ws) as c: replies.release(c, ws, x["contact"])
    outreach(owner, ws, contact=dict(email=x["email"], address_hash=G.address_hash(x["email"]))); migrate(dbname); assert send(db, ws, ms[3])[1][0] == "confirmed"
    a = old_person(owner, ws); owner.execute("UPDATE contacts SET needs_person='ambiguous' WHERE id=%s", (a["contact"],)); b = outreach(owner, ws, contact=dict(email=a["email"], address_hash=G.address_hash(a["email"]), needs_person="auto_reply")); migrate(dbname); assert kept(owner, b)["p"] == "ambiguous"
@pytest.mark.parametrize("why", ["sent", "held"])
def test_7_a_live_database_from_before_the_update(db, owner, ws, dbname, tmp_path, why):
    x = old_person(owner, ws); y = outreach(owner, ws, contact=dict(email=x["email"], address_hash=G.address_hash(x["email"]))); f, _ = backup.create(dbname, tmp_path)
    send(db, ws, x) if why == "sent" else owner.execute("UPDATE contacts SET needs_person='ambiguous' WHERE id=%s", (x["contact"],))
    assert restored(f, dbname, lambda c: [r["needs_person"] for r in c.execute("SELECT needs_person FROM contacts WHERE email=%s", (x["email"],))]) == ["restored" if why == "sent" else "ambiguous"]
def test_8_two_companies_of_one_name_are_two(db, owner, ws):
    for _ in range(2): k = firm(owner, ws); owner.execute("UPDATE companies SET name='Muster' WHERE id=%s", (k,)); x = person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "Who are you?")
    assert items(look(db, ws))["answers"] == 2
def test_9_a_stop_of_the_whole_system_is_the_operators(db, owner, ws):
    G.global_stop(owner, "t")
    try: x = outreach(owner, ws); send(db, ws, x); r = look(db, ws); assert next(b for b in r["sending"]["blocked"] if b["family"] == "EMERGENCY_STOP")["kind"] == "operator" and r["todo"][0]["names"] == ["bütün sistem: t"]
    finally: G.global_stop(owner, clear=True)
def test_a_subject_alone_makes_no_machine(): f = lambda t, s, **h: replies.classify(t, {"Subject": s, **h}); assert f("We have our own tool for this, why would we switch?", "Out of office software") == "ambiguous" and f("I am back on Monday.", "Out of office") == "auto_reply" == f("Urgent? Call 1.", "Out of office", **{"Auto-Submitted": "auto-replied"})
def test_de_sa_with_a_capital(): assert not X.is_firm("Jean De SA") and X.is_firm("Made SA")
