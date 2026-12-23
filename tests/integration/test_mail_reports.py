"""What a mail system says is not what a person says: delivery reports, complaint reports, absence notices, and one spelling per address. Synthetic only."""
import uuid
import pytest
from cme.guardian import company, contacts, policy as G
from cme.sales import replies
from helpers import outreach
from service import client
from test_company_rule import firm, person, qualified
from test_sales_loop import svc
from test_sending import case, reply, send, state
DSN = {"Content-Type": "multipart/report; report-type=delivery-status"}; ARF = {"Content-Type": "multipart/report; report-type=feedback-report"}
kept = lambda owner, o: owner.execute("SELECT address_status s, needs_person p FROM contacts WHERE id=%s", (o["contact"],)).fetchone()

@pytest.mark.parametrize("text", ["Action: delivered\nStatus: 2.0.0", "Action: relayed\nStatus: 2.1.5", "Final-Recipient: rfc822; a@b.invalid\nAction: delayed\nStatus: 4.4.1", "Action: delayed\nWe will try again."])
def test_a_receipt_or_a_delay_changes_nothing(db, owner, ws, text):
    x = outreach(owner, ws); more = case(owner, ws, x["sender"], 2); [send(db, ws, o) for o in (x, *more)]
    for o in (x, *more): assert reply(db, ws, o, text, **DSN)["cls"] == "delivery_notice"
    assert all(kept(owner, o) == dict(s="verified", p=None) for o in (x, *more)) and state(owner, x["sender"])["health"] == "ok"

@pytest.mark.parametrize("text", ["Action: failed\nStatus: 5.2.2\nmailbox full", "Action: failed\nStatus: 4.4.7\nexpired"])
def test_a_full_mailbox_or_a_time_out_is_for_a_person_and_does_not_pause_the_sender(db, owner, ws, text):
    x = outreach(owner, ws); more = case(owner, ws, x["sender"], 2); [send(db, ws, o) for o in (x, *more)]
    for o in (x, *more): r = reply(db, ws, o, text, **DSN); assert (r["cls"], r["action"]) == ("bounce_temporary", "review")
    assert all(kept(owner, o) == dict(s="verified", p="bounce_temporary") for o in (x, *more)) and state(owner, x["sender"])["health"] == "ok"

@pytest.mark.parametrize("text", ["Action: failed\nStatus: 5.1.1", "Action: delivered\nStatus: 2.0.0\n\nAction: failed\nStatus: 5.1.1", "Action: delayed\nStatus: 5.1.1", "undeliverable"])
def test_a_real_failure_still_counts(db, owner, ws, text):
    x = outreach(owner, ws); y = case(owner, ws, x["sender"], 1)[0]; [send(db, ws, o) for o in (x, y)]
    for o in (x, y): assert reply(db, ws, o, text, **DSN)["cls"] == "bounce" and kept(owner, o)["s"] == "invalid"
    assert state(owner, x["sender"])["health"] == "paused"

def test_a_complaint_report_stops_the_sender(db, owner, ws):
    x, y = outreach(owner, ws), outreach(owner, ws, sender=dict(email="two@example.invalid")); [send(db, ws, o) for o in (x, y)]
    assert reply(db, ws, x, "Feedback-Type: abuse\nVersion: 1", **ARF)["cls"] == "complaint" and state(owner, x["sender"])["pause_reason"] == "COMPLAINT"
    assert owner.execute("SELECT 1 FROM suppressions WHERE address_hash=%s", (x["hash"],)).fetchone()
    assert reply(db, ws, y, "Feedback-Type: not-spam\nVersion: 1", **ARF)["cls"] == "ambiguous" and state(owner, y["sender"])["health"] == "ok"

@pytest.mark.parametrize("text,headers,cls", [
    ("x", {"X-Autorespond": "yes"}, "auto_reply"), ("x", {"Precedence": "auto_reply"}, "auto_reply"), ("Back on Monday.", {"Subject": "Automatic reply: your message"}, "auto_reply"), ("550 5.1.1 no such user", {"X-Failed-Recipients": "a@b.invalid"}, "bounce"),
    ("I am out of the office until Monday.", {}, "auto_reply"), ("Ich bin bis Montag abwesend.", {}, "auto_reply"), ("Out of office. Please remove me from your list.", {"Auto-Submitted": "auto-replied"}, "opt_out"),
    ("I am interested. I was out of office last week.", {}, "ambiguous"), ("I was out of the office, let me look at it.", {}, "ambiguous"), ("Ich war letzte Woche abwesend, melde mich.", {}, "ambiguous"), ("Geçen hafta ofis dışındaydım, bakıyorum.", {}, "ambiguous")])
def test_absence_is_decided_by_the_header_first(text, headers, cls): assert replies.classify(text, headers) == cls

def test_a_real_answer_that_mentions_an_absence_holds_the_company(db, owner, ws):
    k = firm(owner, ws); x, y = person(owner, ws, k), person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "I am interested. I was out of office last week.")
    with db.scope(ws) as c: assert [h["company_id"] for h in company.open_holds(c)] == [k]

SAME = ["jane@example.invalid", "<jane@example.invalid>", "Jane Doe <Jane@Example.invalid>", '"Doe, Jane" <jane@example.invalid>', "mailto:jane@example.invalid", " JANE@EXAMPLE.INVALID. "]
def test_one_person_has_one_hash():
    assert len({G.address_hash(x) for x in SAME}) == 1 and G.address_hash("a@müller.invalid") == G.address_hash("a@xn--mller-kva.invalid") == G.address_hash("A@MÜLLER.invalid")
    assert len({G.address_hash(x) for x in ("jane@example.invalid", "jan@example.invalid", "jane+a@example.invalid", "a@straße.invalid", "a@strasse.invalid")}) == 5
def test_plain_addresses_keep_the_hash_they_have():
    import hashlib, hmac
    assert G.address_hash(" Jane@Example.invalid") == hmac.new(G._key(), b"jane@example.invalid", hashlib.sha256).hexdigest()

@pytest.mark.parametrize("form", SAME[1:])
def test_a_deletion_works_in_every_spelling(svc, dbname, owner, form):
    name = uuid.uuid4().hex; c = client(svc, dbname, ("read", "write", "approve"), name); c.get("/v1/data/old"); w = owner.execute("SELECT id FROM workspaces WHERE name=%s", (name,)).fetchone()["id"]
    owner.execute("INSERT INTO contacts(workspace_id,email,address_hash,company,jurisdiction) VALUES (%s,'jane@example.invalid',%s,'X','US')", (w, G.address_hash("jane@example.invalid")))
    r = c.post("/v1/contacts/delete", json=dict(email=form)); assert r.status_code == 200 and r.json()["contacts"] == 1
    assert not owner.execute("SELECT 1 FROM contacts WHERE workspace_id=%s", (w,)).fetchone() and owner.execute("SELECT kind FROM suppressions WHERE workspace_id=%s AND address_hash=%s", (w, G.address_hash("jane@example.invalid"))).fetchone()["kind"] == "deleted"
@pytest.mark.parametrize("bad", ["jane", "a@b.invalid, c@d.invalid", "<a@b.invalid> <c@d.invalid>", "a b@c.invalid", "@x.invalid", "a@", "a@b@c.invalid"])
def test_an_unclear_deletion_is_refused_and_not_answered_with_ok(svc, dbname, bad):
    assert client(svc, dbname, ("read", "write", "approve")).post("/v1/contacts/delete", json=dict(email=bad)).status_code == 422

def test_a_deletion_finds_both_ways_to_write_the_domain_in_old_tasks(db, ws):
    from cme.core import tasks
    for given in ("ann@müller.invalid", "<ann@xn--mller-kva.invalid>"):
        with db.scope(ws) as c:
            ids = [tasks.enqueue(c, ws, "sim", dict(text=f"to {x} now"), uuid.uuid4().hex) for x in ("ann@müller.invalid", "ann@xn--mller-kva.invalid", "joann@müller.invalid")]; contacts.delete_person(c, ws, given)
            assert [c.execute("SELECT input->>'text' t FROM tasks WHERE id=%s", (i,)).fetchone()["t"] for i in ids] == ["to [deleted] now"] * 2 + ["to joann@müller.invalid now"]

@pytest.mark.parametrize("text", ["Action: delivered\nStatus: 2.0.0\n\nPlease remove me from your list.", "Action: delayed\n\nI am not interested.", "Status: 2.0.0\nBitte löschen Sie meine Daten."])
def test_a_wish_inside_a_receipt_is_never_lost(db, owner, ws, text):
    x = outreach(owner, ws); send(db, ws, x); r = reply(db, ws, x, text, **DSN); assert r["action"] == "review" and kept(owner, x)["p"] == "ambiguous"
def test_the_usual_words_of_a_delay_need_nobody():
    assert replies.classify("THIS IS A WARNING MESSAGE ONLY.\nYou do not need to resend your message.\nYour message could not be delivered yet.\nAction: delayed\nStatus: 4.4.1", DSN) == "delivery_notice"
