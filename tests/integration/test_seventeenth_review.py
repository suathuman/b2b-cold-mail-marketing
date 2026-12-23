"""Findings of the fifth independent review of 22 December. Synthetic only."""
import uuid
import pytest
from cme.core import backup, operations as ops
from cme.db import migrate
from cme.discovery import contracts as X
from cme.guardian import policy as G
from cme.sales import replies, today
from helpers import outreach
from test_company_rule import person, qualified, firm
from test_mail_reports import kept
from test_person_rule import again, older
from test_sending import reply, send
from test_thirteenth_review import old_hash, old_person, restored
def twins(owner, ws, first, second): a = old_person(owner, ws); owner.execute("UPDATE contacts SET needs_person=%s WHERE id=%s", (first, a["contact"])); return a, outreach(owner, ws, contact=dict(email=a["email"], address_hash=G.address_hash(a["email"]), needs_person=second))
state = lambda x: lambda c: [(r["needs_person"], r["address_status"]) for r in c.execute("SELECT needs_person, address_status FROM contacts WHERE email=%s", (x["email"],))]

@pytest.mark.parametrize("kind", ["opt_out", "complaint", "deleted"])
def test_1_an_opt_out_with_an_old_hash_survives_the_restore(db, owner, ws, dbname, tmp_path, kind):
    x = old_person(owner, ws); f, _ = backup.create(dbname, tmp_path); owner.execute("INSERT INTO suppressions(workspace_id,address_hash,kind) VALUES (%s,%s,%s)", (ws, old_hash(x["email"]), kind))
    look = lambda c: (c.execute("SELECT count(*) n FROM contacts WHERE email=%s", (x["email"],)).fetchone()["n"], [r["kind"] for r in c.execute("SELECT kind FROM suppressions WHERE address_hash=%s", (G.address_hash(x["email"]),))])
    assert restored(f, dbname, look) == (0 if kind == "deleted" else 1, [kind])
def test_1_a_deletion_goes_before_a_weaker_word(db, owner, ws, dbname, tmp_path):
    x = old_person(owner, ws); f, _ = backup.create(dbname, tmp_path); owner.execute("INSERT INTO suppressions(workspace_id,address_hash,kind) VALUES (%s,%s,'deleted'),(%s,%s,'opt_out')", (ws, old_hash(x["email"]), ws, G.address_hash(x["email"])))
    assert restored(f, dbname, state(x)) == []
@pytest.mark.parametrize("subject,text", [("Automatic reply: your request", "Thank you for your message. I am away until Monday. Urgent? Call 555."), ("Automatische Antwort: Ihre Anfrage", "Danke für Ihre Nachricht. Ich bin bis Montag nicht im Büro."), ("Out of office until Monday", "Urgent? Call 555.")])
def test_2_a_notice_known_by_its_subject_does_not_reset_the_limit(db, owner, ws, subject, text):
    x = outreach(owner, ws); ms = [x, *(again(owner, ws, x, False) for _ in range(3))]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=text, headers={"Subject": subject}, **{"from": x["email"]}))
    with db.scope(ws) as c: assert not c.execute("SELECT counts_as_reply n FROM replies WHERE message_id=%s", (x["message"],)).fetchone()["n"]; replies.release(c, ws, x["contact"])
    assert "PERSON_LIMIT_REACHED" in send(db, ws, ms[3])[1][1]
@pytest.mark.parametrize("text", ["We have our own tool for this and will stay with it.", "We already use a product for that."])
def test_3_words_of_an_absence_in_a_subject_do_not_make_a_machine(text): assert replies.classify(text, {"Subject": "Out of office software"}) not in replies.MACHINE
def test_3_a_plain_notice_stays_a_notice():
    for s in ("Out of office", "Automatic reply: your request", "Abwesenheitsnotiz: Ihre Anfrage", "Otomatik yanıt: teklif"): assert replies.classify("I am back on Monday.", {"Subject": s}) == "auto_reply", s
def test_4_one_company_with_one_answer_is_one_line(db, owner, ws):
    k = firm(owner, ws); owner.execute("UPDATE companies SET name='Muster' WHERE id=%s", (k,)); x = person(owner, ws, k); owner.execute("UPDATE contacts SET company='Muster' WHERE id=%s", (x["contact"],)); m = again(owner, ws, x, False); assert send(db, ws, m)[1][0] == "confirmed"
    owner.execute("UPDATE messages SET opportunity_id=NULL WHERE id=%s", (m["message"],)) ; reply(db, ws, x | m, "Who are you?")
    with db.scope(ws) as c: assert {i["what"]: i["n"] for i in today.show(c)["todo"]}["answers"] == 1
def test_5_a_mark_of_an_older_version_is_not_taken_over(db, owner, ws, dbname, tmp_path):
    a, _ = twins(owner, ws, "stored_twice", None); owner.execute("UPDATE contacts SET address_status='invalid' WHERE id=%s", (a["contact"],)); f, _ = backup.create(dbname, tmp_path); assert restored(f, dbname, state(a)) == [(None, "verified")]
@pytest.mark.parametrize("a,b,want", [("ambiguous", "auto_reply", "ambiguous"), ("auto_reply", "ambiguous", "ambiguous"), (None, "data_conflict", "data_conflict"), ("ambiguous", "data_conflict", "data_conflict+ambiguous")])
def test_6_the_real_answer_stays_the_reason(db, owner, ws, dbname, tmp_path, a, b, want):
    x, y = twins(owner, ws, None, None); f, _ = backup.create(dbname, tmp_path)
    for o, m in ((x, a), (y, b)): owner.execute("UPDATE contacts SET needs_person=%s WHERE id=%s", (m, o["contact"]))
    assert restored(f, dbname, state(x))[0][0] == want
def test_another_country_of_the_second_record_is_a_contradiction(db, owner, ws, dbname, tmp_path):
    x, y = twins(owner, ws, None, None); f, _ = backup.create(dbname, tmp_path); owner.execute("UPDATE contacts SET jurisdiction='DE' WHERE id=%s", (x["contact"],)); assert restored(f, dbname, state(x))[0][0] == "data_conflict"
def test_de_sa_in_capitals(): assert not X.is_firm("Jean DE SA") and X.is_firm("Made SA")
