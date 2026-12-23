"""Findings of the independent review of 22 December (evening): a stop, an opt-out or a quiet period must not get lost. Synthetic only."""
import datetime as dt, hashlib, hmac, json, uuid
import psycopg, pytest
from cme.core import backup
from cme.db import migrate, params
from cme.errors import CmeError
from cme.guardian import company, contacts, policy as G
from cme.sales import replies
from helpers import outreach
from service import client
from test_company_rule import firm, person, qualified
from test_mail_reports import ARF, DSN, kept
from test_sales_loop import svc
from test_sending import reply, send, state
old_hash = lambda e: hmac.new(G._key(), e.strip().lower().encode(), hashlib.sha256).hexdigest()
ev = lambda ws, sender, text, h=None, m=None: dict(id=uuid.uuid4().hex, **{"from": sender}, text=text, headers=h or {}, message_id=m)

# 1. records from before the change of the address spelling
def old_person(owner, ws):
    mail = f"a{uuid.uuid4().hex[:8]}@müller.invalid"; return outreach(owner, ws, contact=dict(email=mail, address_hash=old_hash(mail))) | dict(email=mail)
def test_1_an_old_opt_out_is_still_known(db, owner, ws, dbname):
    o, gone = old_person(owner, ws), f"b{uuid.uuid4().hex[:8]}@müller.invalid"; owner.execute("INSERT INTO suppressions(workspace_id,address_hash,kind) VALUES (%s,%s,'opt_out'),(%s,%s,'deleted')", (ws, old_hash(o["email"]), ws, old_hash(gone))); migrate(dbname)
    with db.scope(ws) as c:
        for m in (o["email"], gone, gone.replace("müller", "xn--mller-kva"), f"X <{gone}>"): assert contacts.import_contact(c, ws, m, "X", "US")["status"] == "reimport_blocked", m
    assert "SUPPRESSED_OPT_OUT" in send(db, ws, o)[1][1]
def test_1_an_old_contact_can_be_deleted_and_can_opt_out(db, owner, ws, dbname):
    x, y = old_person(owner, ws), old_person(owner, ws); owner.execute("INSERT INTO consents(workspace_id,address_hash,basis,evidence_ref) VALUES (%s,%s,'express_consent','e')", (ws, old_hash(x["email"]))); migrate(dbname)
    assert owner.execute("SELECT 1 FROM consents WHERE address_hash=%s", (G.address_hash(x["email"]),)).fetchone()
    with db.scope(ws) as c: assert contacts.delete_person(c, ws, x["email"])["contacts"] == 1; replies.handle(c, ws, ev(ws, y["email"], "Please remove me."))
    assert "SUPPRESSED_OPT_OUT" in send(db, ws, y)[1][1]
def test_1_the_same_person_stored_twice_is_written_to_once_at_most(db, owner, ws, dbname):
    x = old_person(owner, ws); y = outreach(owner, ws, contact=dict(email=x["email"], address_hash=G.address_hash(x["email"]))); migrate(dbname); migrate(dbname); assert send(db, ws, x)[1][0] == "confirmed" and "PERSON_CONTACTED_RECENTLY" in send(db, ws, y)[1][1]
def test_1_the_right_key_is_accepted_for_old_contacts(owner, ws):
    old_person(owner, ws); G.prove_key(owner)
    with pytest.raises(RuntimeError): outreach(owner, ws, contact=dict(address_hash=uuid.uuid4().hex)); G.prove_key(type("C", (), dict(execute=lambda s, q, *a: owner.execute(q.replace("LIMIT 20", "ORDER BY created_at DESC LIMIT 1"), *a)))())

# 2 and 3. restore
def restored(f, dbname, look):
    n = "cme_restored_" + uuid.uuid4().hex[:8]
    try:
        backup.restore(f, n, dbname)
        with psycopg.connect(**params("cme_owner", n)) as c: return look(c)
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)")
holds = lambda k: lambda c: [r["reason"] for r in c.execute("SELECT reason FROM company_holds WHERE company_id=%s AND released_at IS NULL ORDER BY 1", (k,)).fetchall()]
def test_2_a_backup_from_before_the_hold_table_gets_the_holds(db, owner, ws, dbname, tmp_path):
    k = firm(owner, ws); x = person(owner, ws, k); send(db, ws, x); parts = [owner.execute("SELECT * FROM schema_migrations WHERE version BETWEEN 34 AND 36").fetchall()]
    owner.execute("ALTER TABLE company_holds RENAME TO keep_holds"); owner.execute("ALTER TABLE expiring_contracts RENAME TO keep_contracts"); owner.execute("DELETE FROM schema_migrations WHERE version BETWEEN 34 AND 36")
    try: f, _ = backup.create(dbname, tmp_path)
    finally:
        owner.execute("ALTER TABLE keep_holds RENAME TO company_holds"); owner.execute("ALTER TABLE keep_contracts RENAME TO expiring_contracts")
        for r in parts[0]: owner.execute("INSERT INTO schema_migrations VALUES (%s,%s,%s)", (r["version"], r["sha256"], r["applied_at"]))
    reply(db, ws, x, "Not interested."); assert restored(f, dbname, holds(k)) == ["negative"]
def test_3_what_was_sent_after_the_backup_is_not_forgotten(db, owner, ws, dbname, tmp_path):
    k, old = firm(owner, ws), firm(owner, ws); x, u, z = person(owner, ws, k), person(owner, ws, old), outreach(owner, ws); f, _ = backup.create(dbname, tmp_path); [send(db, ws, o) for o in (x, u, z)]
    owner.execute("UPDATE operations SET dispatched_at=now()-interval '20 days' WHERE message_id=%s", (u["message"],)); g = lambda c, o: c.execute("SELECT needs_person p FROM contacts WHERE id=%s", (o["contact"],)).fetchone()["p"]
    assert restored(f, dbname, lambda c: (holds(k)(c), holds(old)(c), g(c, x), g(c, z), g(c, u))) == (["restored"], [], "restored", "restored", None)

# 4. complaint report without a thread
@pytest.mark.parametrize("field", ["Original-Rcpt-To", "Original-Recipient", "Removal-Recipient"])
def test_4_a_complaint_report_names_the_person(db, owner, ws, field):
    k = firm(owner, ws); x, y = person(owner, ws, k), person(owner, ws, k); send(db, ws, x)
    with db.scope(ws) as c: r = replies.handle(c, ws, ev(ws, "fbl@isp.invalid", f"Feedback-Type: abuse\n{field}: {'rfc822;' if field == 'Original-Recipient' else ''} <{x['email']}>\nVersion: 1", ARF)); assert [h["company_id"] for h in company.open_holds(c)] == [k]
    assert r["cls"] == "complaint" and state(owner, x["sender"])["pause_reason"] == "COMPLAINT" and owner.execute("SELECT 1 FROM suppressions WHERE address_hash=%s", (x["hash"],)).fetchone()
def test_4_a_report_that_names_nobody_we_know_goes_to_a_person(db, owner, ws):
    with db.scope(ws) as c: assert replies.handle(c, ws, ev(ws, "fbl@isp.invalid", "Feedback-Type: abuse\nOriginal-Rcpt-To: nobody@else.invalid", ARF))["action"] == "review"

# 5. a failure is never a receipt
@pytest.mark.parametrize("text,h", [("failed permanently. 550 User unknown\nGenerated by mailer 2.3.1", {"X-Failed-Recipients": "a@b.invalid"}), ("250 2.0.0 OK\n550 No such user here", DSN), ("Undeliverable: user unknown\nmailer 2.1.0", DSN), ("mailer 2.3.1", DSN), ("Action: delivered\n550 no such user", DSN)])
def test_5_a_failure_is_no_receipt(db, owner, ws, text, h):
    x = outreach(owner, ws); send(db, ws, x); assert reply(db, ws, x, text, **h)["cls"] == "bounce" and kept(owner, x)["s"] == "invalid"
def test_5_a_delay_after_failed_attempts_is_a_delay(): assert replies.classify("Action: delayed\nStatus: 4.4.1\nThe last attempts failed, we will try again.", DSN) == "delivery_notice"

# 6. an absence in a real answer
@pytest.mark.parametrize("text", ["Ofis dışında çalışan ekibimiz için bunu konuşalım.", "Unsere Abwesenheiten laufen über Personio.", "Out of office? No. Who gave you my address?", "We build an out of office tool ourselves.", "Notre outil gère l'absence du bureau de chacun."])
def test_6_a_sentence_about_absence_is_an_answer(text): assert replies.classify(text) == "ambiguous"
@pytest.mark.parametrize("text", ["Out of office", "Automatic reply: I will answer later.", "I'm currently out of the office with limited access to mail.", "Ich bin derzeit abwesend und ab 7. Januar zurück.", "Je suis en congé. Absence du bureau.", "Şu anda ofis dışındayım.", "Otomatik yanıt: izindeyim."])
def test_6_a_notice_stays_a_notice(text): assert replies.classify(text) == "auto_reply"

# 7. one person, two companies
def test_7_an_answer_holds_every_company_of_the_person(db, owner, ws):
    k, k2 = firm(owner, ws), firm(owner, ws); x = person(owner, ws, k); o2 = person(owner, ws, k2); n = outreach(owner, ws, sender=dict(email="z@example.invalid"), message=dict(contact_id=x["contact"], opportunity_id=owner.execute("SELECT opportunity_id i FROM messages WHERE id=%s", (o2["message"],)).fetchone()["i"]))
    send(db, ws, x); owner.execute("UPDATE operations SET dispatched_at=now()-interval '20 days' WHERE message_id=%s", (x["message"],)); assert send(db, ws, n)[1][0] == "confirmed"; reply(db, ws, x, "Not interested.")
    with db.scope(ws) as c: assert {h["company_id"] for h in company.open_holds(c)} == {k, k2}

# 8. only what was shown is released
def test_8_a_later_answer_is_not_released_unseen(svc, dbname, db, owner):
    name = uuid.uuid4().hex; a = client(svc, dbname, ("read", "write", "approve"), name); a.get("/v1/company-holds"); w = owner.execute("SELECT id FROM workspaces WHERE name=%s", (name,)).fetchone()["id"]; k = firm(owner, w); x, y = person(owner, w, k), person(owner, w, k); send(db, w, x); reply(db, w, x, "Who are you?")
    seen = a.get("/v1/company-holds").json()["holds"][0]["latest"]; reply(db, w, x, "Not interested."); u = f"/v1/company-holds/{k}/release"; assert a.post(u, json=dict(reason="read it")).status_code == 422
    assert a.post(u, json=dict(reason="read it", seen=seen)).status_code == 200; h = a.get("/v1/company-holds").json()["holds"]; assert h[0]["reasons"] == ["negative"]
    assert a.post(u, json=dict(reason="read it", seen=seen)).status_code == 404 and a.post(u, json=dict(reason="read it", seen=h[0]["latest"])).status_code == 200 and a.get("/v1/company-holds").json()["holds"] == []

# 9. a link with a subject
def test_9_a_mail_link_with_a_subject_names_the_person(): assert G.one_address("mailto:J@x.invalid?subject=remove") == G.one_address("MAILTO:%6A@x.invalid") == "j@x.invalid" and G.one_address("mailto:a@x.invalid,b@x.invalid?cc=c") is None
@pytest.mark.parametrize("text", ["Cessez de m'écrire.", "Merci de cesser vos envois.", "Il faut que cela cesse."])
def test_a_french_stop_is_still_noticed(text): assert replies.classify(text) in ("opt_out", "ambiguous")
