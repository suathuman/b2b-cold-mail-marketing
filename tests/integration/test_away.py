"""An absence notice names a day: it is proposed to a person, who decides from when somebody may be written to again. Synthetic only."""
import uuid
from datetime import date, timedelta
import pytest
from cme.core import backup
from cme.errors import CmeError
from cme.sales import replies, today
from cme.sales.away import back_on
from helpers import outreach
from service import client
from test_person_rule import again, older
from test_sales_loop import svc
from test_sending import reply, send
from test_thirteenth_review import restored
from test_who_wrote import let
T = date(2026, 12, 22); D = lambda m, d, y=2027: date(y, m, d)

@pytest.mark.parametrize("text,day", [
    ("I am out of the office until 5 January 2027.", D(1, 6)), ("I will be back on January 11th.", D(1, 11)), ("Out of office, returning Jan 4, 2027.", D(1, 4)), ("I am away from 23 December to 8 January and have no access.", D(1, 9)), ("I'm on leave through 2027-01-15.", D(1, 16)),
    ("Ich bin bis 05.01.2027 nicht im Büro.", D(1, 6)), ("Ich bin bis einschließlich 5. Januar abwesend.", D(1, 6)), ("Ab dem 11. Januar bin ich wieder erreichbar.", D(1, 11)), ("Ich bin vom 23.12. bis 8.1. im Urlaub.", D(1, 9)), ("Am 7. Jänner bin ich zurück.", D(1, 7)), ("Rückkehr: 01.03.27", D(3, 1)),
    ("Je suis absente jusqu'au 5 janvier 2027 inclus.", D(1, 6)), ("Je serai de retour le 1er février.", D(2, 1)), ("Absent du 23/12/2026 au 14/01/2027.", D(1, 15)),
    ("5 Ocak 2027 tarihine kadar ofis dışındayım.", D(1, 6)), ("11 Ocak'ta ofise döneceğim.", D(1, 11)), ("15 Şubat’a kadar izindeyim.", D(2, 16)), ("ŞUBAT ayında yokum, 1 MART itibarıyla dönüyorum.", D(3, 1)),
    ("I am out of the office until\n5 January. I will be back on 7 January.", D(1, 7))])
def test_the_day_is_read(text, day): assert back_on(text, T) == day

@pytest.mark.parametrize("text", ["I am out of the office.", "I am back on Monday.", "I am out until 03/04/2027.", "I was away until 5 December.", "Our offer is valid, price list of 5 January 2027.", "I will be back on 31.02.2027.", "Call me at 10.30 when I am back.", "I am out of the office until 5 January 2031.",
    "Version 5.1. is back on track", "Out until 5 January. Orders before 03/04/2027 are back on hold.", "", "until until until " * 5000])
def test_no_day_is_guessed(text): assert back_on(text, T) is None

def notice(db, ws, x, text, **h):
    with db.scope(ws) as c: return replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=text, headers=h or {"Auto-Submitted": "auto-replied"}, **{"from": x["email"]}))
row = lambda owner, x: tuple(owner.execute("SELECT back_on, not_before FROM contacts WHERE id=%s", (x["contact"],)).fetchone().values())
def inside(n): return today_(n).strftime("%Y-%m-%d")
today_ = lambda n: date.today() + timedelta(days=n)

def test_it_is_a_proposal_and_a_person_decides(db, owner, ws):
    x = outreach(owner, ws); m = again(owner, ws, x, False); assert send(db, ws, x)[1][0] == "confirmed"; older(owner, x, 60); notice(db, ws, x, f"I am out of the office, back on {inside(20)}."); assert row(owner, x) == (today_(20), None)
    let(db, ws, x, not_before=today_(20)); assert row(owner, x) == (None, today_(20)) and send(db, ws, m)[1] == ("held", ["PERSON_AWAY"])
    owner.execute("UPDATE contacts SET not_before=current_date WHERE id=%s", (x["contact"],)); assert send(db, ws, again(owner, ws, x, False))[1][0] == "confirmed"
def test_whoever_ignores_the_proposal_waits_for_nothing(db, owner, ws):
    x = outreach(owner, ws); m = again(owner, ws, x, False); send(db, ws, x); older(owner, x, 60); notice(db, ws, x, f"back on {inside(20)}"); let(db, ws, x); assert row(owner, x) == (None, None) and send(db, ws, m)[1][0] == "confirmed"
def test_an_answer_of_a_person_proposes_nothing(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); notice(db, ws, x, f"back on {inside(20)}"); reply(db, ws, x, f"Who are you? The trade fair is back on {inside(30)}."); assert row(owner, x)[0] is None
def test_the_quoted_original_is_not_read(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); notice(db, ws, x, f"I am out of the office.\n> We are back on {inside(20)}"); assert row(owner, x)[0] is None
@pytest.mark.parametrize("day", [0, -3, 400])
def test_a_day_outside_the_next_year_is_refused(db, owner, ws, day):
    x = outreach(owner, ws, contact=dict(needs_person="auto_reply"))
    with pytest.raises(CmeError): let(db, ws, x, not_before=today_(day))
def test_a_release_that_says_nothing_keeps_the_day_and_a_person_can_clear_it(db, owner, ws, ws2):
    x = outreach(owner, ws, contact=dict(needs_person="auto_reply")); let(db, ws, x, not_before=today_(20)); owner.execute("UPDATE contacts SET needs_person='ambiguous' WHERE id=%s", (x["contact"],)); let(db, ws, x); assert row(owner, x)[1] == today_(20)
    with pytest.raises(CmeError):
        with db.scope(ws2) as c: replies.wait(c, ws2, x["contact"], None)
    with db.scope(ws) as c: replies.wait(c, ws, x["contact"], None)
    assert row(owner, x)[1] is None
def test_a_restore_keeps_the_day(db, owner, ws, dbname, tmp_path):
    x = outreach(owner, ws, contact=dict(needs_person="auto_reply")); f, _ = backup.create(dbname, tmp_path); let(db, ws, x, not_before=today_(20))
    assert restored(f, dbname, lambda c: c.execute("SELECT not_before n FROM contacts WHERE id=%s", (x["contact"],)).fetchone()["n"]) == today_(20)
def test_the_page_and_the_reason(svc, dbname, owner, db):
    n = uuid.uuid4().hex; a, w = client(svc, dbname, ("read", "write", "approve"), n), client(svc, dbname, ("read", "write"), n); ws = owner.execute("SELECT id FROM workspaces WHERE name=%s", (n,)).fetchone()["id"]; x = outreach(owner, ws, contact=dict(needs_person="auto_reply", back_on=today_(9))); u = f"/v1/contacts/{x['contact']}"
    assert a.get("/v1/contacts/held").json()["contacts"][0]["back_on"] == inside(9) and w.post(u + "/wait", json=dict(until=None)).status_code == 403
    assert a.post(u + "/release", json=dict(not_before=inside(9))).status_code == 200 and a.post("/v1/contacts/about", json=dict(email=x["email"])).json()["contacts"][0]["not_before"] == inside(9)
    assert a.post(u + "/wait", json=dict(until=inside(12))).json() == dict(not_before=inside(12)) and a.post(u + "/wait", json=dict(until=inside(-1))).status_code == 422 and today.kind("PERSON_AWAY")[0] == "time"
