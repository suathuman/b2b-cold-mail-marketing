"""One person gets few messages with time between them, and a company with a running or signed deal gets none from the machine. Synthetic only."""
import threading, uuid
import pytest
from cme.sales import replies
from helpers import outreach
from test_company_rule import firm, person, prep, qualified, run
from test_sending import reply, send

def again(owner, ws, o, opportunity=True):
    """Another message to the same person, for another product."""
    opp = owner.execute("SELECT opportunity_id i FROM messages WHERE id=%s", (o["message"],)).fetchone()["i"] if opportunity else None
    return outreach(owner, ws, sender=dict(email=uuid.uuid4().hex + "@example.invalid"), message=dict(contact_id=o["contact"], opportunity_id=opp)) | dict(contact=o["contact"], email=o["email"], hash=o["hash"])
def older(owner, o, days): owner.execute("UPDATE operations SET dispatched_at=now()-make_interval(days=>%s) WHERE message_id=%s", (days, o["message"]))

@pytest.mark.parametrize("linked", [True, False])
def test_two_products_do_not_write_to_one_person_at_once(db, owner, ws, linked):
    x = person(owner, ws, firm(owner, ws)) if linked else outreach(owner, ws); y = again(owner, ws, x, linked); assert send(db, ws, x)[1][0] == "confirmed" and send(db, ws, y)[1] == ("held", ["PERSON_CONTACTED_RECENTLY"])
    older(owner, x, 15); assert send(db, ws, y)[1][0] == "confirmed"
def test_after_three_messages_without_an_answer_it_is_over(db, owner, ws):
    ms = [outreach(owner, ws)]; ms += [again(owner, ws, ms[0], False) for _ in range(3)]
    for i, m in enumerate(ms[:3]): assert send(db, ws, m)[1][0] == "confirmed"; older(owner, m, 200 - i)
    s, why = send(db, ws, ms[3])[1]; assert s == "denied" and why == ["PERSON_LIMIT_REACHED"]
def test_the_same_person_at_the_same_moment(db, owner, ws):
    for _ in range(4):
        x = outreach(owner, ws); ids = [prep(db, ws, m)["id"] for m in [x, *(again(owner, ws, x, False) for _ in range(3))]]; got = []
        ts = [threading.Thread(target=lambda i=i: got.append(run(db, ws, i)[0])) for i in ids]; [t.start() for t in ts]; [t.join() for t in ts]; assert sorted(got) == ["confirmed", "held", "held", "held"]
def test_a_person_who_answered_and_was_released_can_be_written_to(db, owner, ws):
    x = outreach(owner, ws); y = again(owner, ws, x, False); send(db, ws, x); reply(db, ws, x, "Who are you?")
    with db.scope(ws) as c: replies.release(c, ws, x["contact"])
    assert send(db, ws, y)[1][0] == "confirmed"

def deal(owner, ws, k, stage="proposal"):
    o = owner.execute("SELECT id FROM opportunities WHERE company_id=%s LIMIT 1", (k,)).fetchone()["id"]; owner.execute("INSERT INTO deals(workspace_id,name,stage,currency,opportunity_id) VALUES (%s,'d',%s,'EUR',%s)", (ws, stage, o))
@pytest.mark.parametrize("stage,free", [("qualified", False), ("proposal", False), ("paused", False), ("contracted", False), ("lost", True), ("cancelled", True), ("disqualified", True)])
def test_a_company_in_talks_or_a_customer_is_for_a_person(db, owner, ws, stage, free):
    k = firm(owner, ws); person(owner, ws, k); y = person(owner, ws, k); deal(owner, ws, k, stage); s, why = send(db, ws, y)[1]
    assert s == "confirmed" if free else (s, why) == ("held", ["EXISTING_RELATION"])
def test_a_deal_that_begins_after_the_approval_still_stops_it(db, owner, ws):
    k = firm(owner, ws); x = person(owner, ws, k); o = prep(db, ws, x); deal(owner, ws, k); assert run(db, ws, o["id"]) == ("held", ["EXISTING_RELATION"])
def test_a_deal_of_a_merged_record_counts(db, owner, ws):
    k, dup = firm(owner, ws), firm(owner, ws); person(owner, ws, dup); y = person(owner, ws, k); deal(owner, ws, dup); owner.execute("UPDATE companies SET merged_into=%s WHERE id=%s", (k, dup)); assert send(db, ws, y)[1] == ("held", ["EXISTING_RELATION"])
