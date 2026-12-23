"""Findings of the third independent review of 22 December. Synthetic only."""
import datetime as dt, uuid
import pytest
from cme.core import tasks
from cme.db import migrate
from cme.discovery import contracts as X
from cme.guardian import company, contacts, policy as G
from cme.sales import replies
from helpers import outreach
from test_company_rule import firm, person, qualified
from test_expiring_contracts import notice, one, product
from test_mail_reports import DSN, kept
from test_person_rule import again, older
from test_sending import reply, send, state
from test_thirteenth_review import ev, old_hash, old_person

def twice(db, owner, ws, dbname, **k):
    """An old record that was written to and a second one of the same person, in one company with a colleague."""
    f = firm(owner, ws); mail = f"a{uuid.uuid4().hex[:8]}@müller.invalid"; x, col = person(owner, ws, f), person(owner, ws, f)
    owner.execute("UPDATE contacts SET email=%s, address_hash=%s WHERE id=%s", (mail, old_hash(mail), x["contact"])); send(db, ws, x)
    y = outreach(owner, ws, contact=dict(email=mail, address_hash=G.address_hash(mail)) | k); migrate(dbname); return f, x | dict(email=mail), y, col
rows = lambda owner, mail: owner.execute("SELECT id, address_status s, needs_person p FROM contacts WHERE email=%s", (mail,)).fetchall()

def test_1_two_records_become_one_with_the_whole_history(db, owner, ws, dbname):
    f, x, y, col = twice(db, owner, ws, dbname); r = rows(owner, x["email"]); assert [k["id"] for k in r] == [y["contact"]] and r[0]["s"] == "verified" and r[0]["p"] is None
    assert owner.execute("SELECT contact_id k FROM messages WHERE id=%s", (x["message"],)).fetchone()["k"] == y["contact"]; assert "PERSON_CONTACTED_RECENTLY" in send(db, ws, y)[1][1]
    with pytest.raises(Exception, match="recipient"): owner.execute("UPDATE messages SET contact_id=%s WHERE id=%s", (col["contact"], x["message"]))  # the protection is on again
def test_1_a_complaint_without_a_thread_reaches_the_sender_and_the_company(db, owner, ws, dbname):
    f, x, y, col = twice(db, owner, ws, dbname)
    with db.scope(ws) as c: assert replies.handle(c, ws, ev(ws, x["email"], "This is spam. I will report you."))["cls"] == "complaint"; assert [h["company_id"] for h in company.open_holds(c)] == [f]
    assert state(owner, x["sender"])["health"] == "paused"
def test_1_a_deletion_keeps_the_hold(db, owner, ws, dbname):
    f, x, y, col = twice(db, owner, ws, dbname)
    with db.scope(ws) as c: contacts.delete_person(c, ws, x["email"]); assert [h["reasons"] for h in company.open_holds(c)] == [["person_deleted"]]
def test_2_the_good_record_stays_good(db, owner, ws, dbname):
    f, x, y, col = twice(db, owner, ws, dbname); reply(db, ws, x, "Who are you?"); migrate(dbname); assert rows(owner, x["email"])[0]["s"] == "verified" and rows(owner, x["email"])[0]["p"] == "ambiguous"
def test_2_a_real_bounce_and_a_contradiction_are_kept(db, owner, ws, dbname):
    mail = f"b{uuid.uuid4().hex[:8]}@müller.invalid"; outreach(owner, ws, contact=dict(email=mail, address_hash=old_hash(mail), address_status="invalid", needs_person="bounce")); outreach(owner, ws, contact=dict(email=mail, address_hash=G.address_hash(mail), jurisdiction="CH")); migrate(dbname)
    r = rows(owner, mail); assert len(r) == 1 and r[0]["s"] == "invalid" and r[0]["p"] == "data_conflict+bounce"
def test_3_a_machine_notice_never_starts_the_count_again(db, owner, ws):
    ms = [outreach(owner, ws)]; ms += [again(owner, ws, ms[0], False) for _ in range(3)]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    r = reply(db, ws, ms[0], "Ich bin bis Montag nicht im Büro.", **{"Auto-Submitted": "auto-replied"}); assert r["cls"] == "ambiguous" and kept(owner, ms[0])["p"] == "machine_notice"
    with db.scope(ws) as c: replies.release(c, ws, ms[0]["contact"])
    assert "PERSON_LIMIT_REACHED" in send(db, ws, ms[3])[1][1]
def test_3_it_does_not_cover_a_real_answer(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); reply(db, ws, x, "Who are you?"); reply(db, ws, x, "Ich bin bis Montag nicht im Büro.", **{"Auto-Submitted": "auto-replied"}); assert kept(owner, x)["p"] == "ambiguous"
@pytest.mark.parametrize("form", ["Jane <mailto:j@x.invalid?subject=a>", "<mailto:%6A@x.invalid?subject=a&body=b>", "Jane <MAILTO:J@x.invalid>"])
def test_4_a_link_in_brackets_loses_its_subject(form): assert G.one_address(form) == "j@x.invalid"
def test_5_everybody_who_is_held_is_listed(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); reply(db, ws, x, "Who are you?")
    with db.scope(ws) as c: assert [k["id"] for k in contacts.held(c)] == [x["contact"]]
def test_6_the_later_search_keeps_its_rows(db, owner, ws):
    p = product(owner, ws); r = one(notice(1))[0]; now = dt.datetime.now(dt.timezone.utc); ids = []
    for i in (5, 0):
        with db.scope(ws) as c: ids.append(tasks.enqueue(c, ws, "sim", {}, uuid.uuid4().hex))
        owner.execute("UPDATE tasks SET created_at=now()-make_interval(mins=>%s) WHERE id=%s", (i, ids[-1]))
    a, b = ids; got = lambda c: c.execute("SELECT search_id s FROM expiring_contracts").fetchone()["s"]
    with db.scope(ws) as c: X.save(c, ws, p, "DE", b, r, now); X.save(c, ws, p, "DE", a, r, now + dt.timedelta(minutes=1)); assert got(c) == b
@pytest.mark.parametrize("name", ["A.S. Jansen", "J.B.V. de Vries", "S.A. Rossi", "Jean de SA", "Maria da SA"])
def test_7_initials_are_no_firm(name): assert not X.is_firm(name)
@pytest.mark.parametrize("name", ["Muster S.A.", "Muster B.V.", "Muster a.s.", "Muster S.r.l. (Milano)", "Muster SA", "Muster GmbH & Co. KG"])
def test_7_firms_stay_firms(name): assert X.is_firm(name)
def test_7_two_lots_with_one_end_are_marked(): assert one(notice(1, contract_duration_end_date_lot=["2027-09-30Z", "2027-09-30Z"]))[0][0]["several"] is True
@pytest.mark.parametrize("text", ["Action: delivered\n<<< 550 No such user here", "Action: delayed\nThe server replied: 550"])
def test_9_the_code_of_the_other_server_counts(text): assert replies.classify(text, DSN) == "bounce"
@pytest.mark.parametrize("line", ["512 bytes delivered", "540 ms"])
def test_9_a_size_does_not(line): assert replies.classify(f"Action: delivered\nStatus: 2.0.0\n{line}", DSN) == "delivery_notice"
