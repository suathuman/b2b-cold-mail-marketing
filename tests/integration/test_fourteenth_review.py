"""Findings of the second independent review of 22 December (night). Synthetic only."""
import uuid
import pytest
from cme.db import migrate
from cme.discovery import contracts as X
from cme.guardian import company, contacts, policy as G
from cme.sales import replies
from helpers import outreach
from service import client
from test_company_rule import firm, person, qualified
from test_expiring_contracts import notice, one, product
from test_mail_reports import DSN, kept
from test_person_rule import again, older
from test_sales_loop import svc
from test_sending import reply, send
from test_thirteenth_review import ev, old_person, restored

def test_1_a_second_answer_of_the_same_kind_is_not_released_unseen(db, owner, ws):
    k = firm(owner, ws); x = person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "Who are you?")
    with db.scope(ws) as c: seen = company.open_holds(c)[0]["latest"]
    reply(db, ws, x, "Why does your firm write to us at all?")
    with db.scope(ws) as c: company.release(c, ws, k, "read", seen); assert [h["company_id"] for h in company.open_holds(c)] == [k]

@pytest.mark.parametrize("held", [True, False])
def test_2_the_second_record_of_a_person_takes_over_the_hold(db, owner, ws, dbname, held):
    x = old_person(owner, ws); send(db, ws, x); held and owner.execute("UPDATE contacts SET needs_person='ambiguous' WHERE id=%s", (x["contact"],)); y = outreach(owner, ws, contact=dict(email=x["email"], address_hash=G.address_hash(x["email"]))); migrate(dbname)
    assert kept(owner, y)["p"] == ("ambiguous" if held else None) and set(send(db, ws, y)[1][1]) == {"PERSON_CONTACTED_RECENTLY"} | ({"REPLY_NEEDS_PERSON"} if held else set())
    if held:
        with db.scope(ws) as c: replies.release(c, ws, y["contact"])
    migrate(dbname); assert kept(owner, y)["p"] is None  # what a person settled stays settled

def three(db, owner, ws, first=None):
    ms = [first or outreach(owner, ws)]; ms += [again(owner, ws, ms[0], False) for _ in range(4)]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    return ms
@pytest.mark.parametrize("why", ["conflict", "auto", "restored"])
def test_3_only_a_real_answer_starts_the_count_again(db, owner, ws, why):
    x = outreach(owner, ws); send(db, ws, x); reply(db, ws, x, "Who are you?")
    with db.scope(ws) as c: replies.release(c, ws, x["contact"])
    ms = [again(owner, ws, x, False) for _ in range(4)]
    older(owner, x, 400); owner.execute("UPDATE replies SET received_at=now()-interval '395 days' WHERE message_id=%s", (x["message"],)); owner.execute("UPDATE audit SET at=now()-interval '390 days' WHERE ref=%s", (str(x["contact"]),))
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    assert "PERSON_LIMIT_REACHED" in send(db, ws, ms[3])[1][1]
    if why == "auto": reply(db, ws, ms[2], "x", **{"Auto-Submitted": "auto-replied"})
    else: owner.execute("UPDATE contacts SET needs_person=%s WHERE id=%s", (dict(conflict="data_conflict", restored="restored")[why], x["contact"]))
    with db.scope(ws) as c: replies.release(c, ws, x["contact"], *(("US", "corporate") if why == "conflict" else ()))
    assert "PERSON_LIMIT_REACHED" in send(db, ws, again(owner, ws, x, False))[1][1]
def test_3_an_absence_notice_after_an_answer_does_not_hide_the_answer(db, owner, ws):
    x = outreach(owner, ws); send(db, ws, x); reply(db, ws, x, "Who are you?"); reply(db, ws, x, "x", **{"Auto-Submitted": "auto-replied"}); assert kept(owner, x)["p"] == "ambiguous"
def test_7_an_answer_without_a_thread_starts_the_count_again(db, owner, ws):
    ms = three(db, owner, ws)
    with db.scope(ws) as c: replies.handle(c, ws, ev(ws, ms[0]["email"], "Sounds good, call me.")); replies.release(c, ws, ms[0]["contact"])
    assert send(db, ws, ms[3])[1][0] == "confirmed"

def test_5_a_held_person_without_a_message_can_be_found_and_released(svc, dbname, db, owner):
    n = uuid.uuid4().hex; a, low = client(svc, dbname, ("read", "write", "approve"), n), client(svc, dbname, ("read",), n); a.get("/v1/senders"); w = owner.execute("SELECT id FROM workspaces WHERE name=%s", (n,)).fetchone()["id"]
    x, y = outreach(owner, w, contact=dict(needs_person="restored")), outreach(owner, w); h = low.get("/v1/contacts/held").json()["contacts"]; assert [(k["id"], k["needs_person"]) for k in h] == [(str(x["contact"]), "restored")]
    assert a.post(f"/v1/contacts/{x['contact']}/release").status_code == 200 and low.get("/v1/contacts/held").json()["contacts"] == []

@pytest.mark.parametrize("line", ["Remote server: 250 OK, delivered in 512 ms", "Size: 540 bytes", "Message 550 of 600 was handed over", "Queue: 5001 done"])
def test_6_a_number_in_a_receipt_is_no_error_code(db, owner, ws, line):
    x = outreach(owner, ws); send(db, ws, x); assert reply(db, ws, x, f"Action: delivered\nStatus: 2.0.0\n{line}", **DSN)["cls"] == "delivery_notice" and kept(owner, x) == dict(s="verified", p=None)
@pytest.mark.parametrize("line", ["550 no such user", "Diagnostic-Code: smtp; 550 no such user", "The server said: 554 rejected", "550-no such user"])
def test_6_an_error_code_still_counts(line): assert replies.classify(f"Action: delivered\n{line}", DSN) == "bounce"

@pytest.mark.parametrize("name,firm_", [("Maria As", 0), ("Jean de Sa", 0), ("Kim Se", 0), ("Ali Ab", 0), ("Sa Nguyen", 0), ("MARIA AS", 0), ("Maria Ag", 0), ("Muster AG", 1), ("Muster SE", 1), ("Muster Bau SA", 1), ("Muster GmbH München", 1), ("Muster SE & Co. KG", 1), ("Volvo Muster AB", 1), ("Muster eG", 1), ("Universität Musterstadt", 1), ("Muster S.p.A.", 1), ("muster gmbh", 1)])
def test_9_only_a_legal_form_makes_a_firm(name, firm_): assert X.is_firm(name) == bool(firm_)
def test_10_suppliers_of_several_lots_are_marked():
    r = one(notice(1, contract_duration_end_date_lot=["2027-09-30Z", "2030-01-01Z"]), notice(2))[0]; assert [x["several"] for x in r] == [True, False]
@pytest.mark.parametrize("form", ["j@x.invalid <mailto:j@x.invalid>", "Jane <mailto:J@x.invalid>", "Doe, Jane <j@x.invalid>", "'j@x.invalid' <j@x.invalid>", "<j@x.invalid>"])
def test_12_forms_of_mail_programs(form): assert G.one_address(form) == "j@x.invalid"
@pytest.mark.parametrize("form", ["a@x.invalid <j@x.invalid>", "a@x.invalid, Jane <j@x.invalid>", "<a@x.invalid> <j@x.invalid>", "Jane <>", "Jane"])
def test_12_two_addresses_stay_unclear(form): assert G.one_address(form) is None
