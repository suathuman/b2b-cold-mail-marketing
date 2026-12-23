"""A refusal for policy reasons (5.7.x) hits the name of the domain, so every mailbox of it stops. Synthetic only."""
import uuid
import pytest
from cme.guardian import senders
from helpers import outreach
from test_sending import reply, send
def box(owner, ws, mail, **k): return outreach(owner, ws, sender=dict(email=mail, **k))
health = lambda owner, x: tuple(owner.execute("SELECT health, pause_reason FROM sender_profiles WHERE id=%s", (x["sender"],)).fetchone().values())
def refuse(db, ws, x, code="5.7.1"):
    assert send(db, ws, x)[1][0] == "confirmed"
    with db.scope(ws) as c: from cme.sales import replies; replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=f"Undeliverable. {code} rejected", headers={"Content-Type": "multipart/report; report-type=delivery-status"}, **{"from": "mailer-daemon@x.invalid"}))
def test_every_mailbox_of_the_domain_stops_and_no_other(db, owner, ws, ws2):
    a, b, sub, up, other, near, far = (box(owner, w, m) for w, m in ((ws, "a@m.firma.invalid"), (ws, "b@M.Firma.invalid"), (ws, "c@x.m.firma.invalid"), (ws, "d@firma.invalid"), (ws, "e@anders.invalid"), (ws, "f@notfirma.invalid"), (ws2, "g@m.firma.invalid")))
    refuse(db, ws, a); assert health(owner, a) == ("paused", "REFUSED_BY_POLICY_5_7") and [health(owner, x) for x in (b, sub, up)] == [("paused", "DOMAIN_REFUSED_BY_POLICY_5_7")] * 3
    assert [health(owner, x)[0] for x in (other, near, far)] == ["ok"] * 3 and "SENDER_HEALTH_PAUSED" in send(db, ws, b)[1][1] and send(db, ws, other)[1][0] == "confirmed"
@pytest.mark.parametrize("code", ["5.1.8", "5.2.0"])
def test_a_fault_of_one_mailbox_or_address_stays_there(db, owner, ws, code): a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); refuse(db, ws, a, code); assert health(owner, b)[0] == "ok"
def test_a_new_mailbox_of_a_stopped_domain_starts_stopped(db, owner, ws):
    a = box(owner, ws, "a@firma.invalid"); refuse(db, ws, a)
    with db.scope(ws) as c: n = senders.profile(c, ws, dict(email="new@firma.invalid", name="N", postal_address="P 1", country="CH")); m = senders.profile(c, ws, dict(email="new@anders.invalid", name="N", postal_address="P 1", country="CH"))
    assert health(owner, dict(sender=n)) == ("paused", "DOMAIN_REFUSED_BY_POLICY_5_7") and health(owner, dict(sender=m))[0] == "ok"
def test_an_older_pause_keeps_its_reason_and_a_person_ends_each(db, owner, ws):
    a, b, d = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid", health="paused", pause_reason="COMPLAINT"), box(owner, ws, "d@firma.invalid"); refuse(db, ws, a); assert health(owner, b) == ("paused", "COMPLAINT")
    with db.scope(ws) as c: senders.resume(c, ws, d["sender"], "asked the provider")
    assert health(owner, d)[0] == "ok" and health(owner, a)[0] == health(owner, b)[0] == "paused"
def test_the_step_is_in_the_audit(db, owner, ws):
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); refuse(db, ws, a); assert owner.execute("SELECT reasons FROM audit WHERE action='sender.pause' AND ref=%s", (str(b["sender"]),)).fetchone()["reasons"] == ["DOMAIN_REFUSED_BY_POLICY_5_7"]
def test_ending_an_older_pause_does_not_free_a_refused_domain(db, owner, ws):
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid", health="paused", pause_reason="COMPLAINT"); refuse(db, ws, a); go = lambda x: _resume(db, ws, x)
    go(b); assert health(owner, b) == ("paused", "DOMAIN_REFUSED_BY_POLICY_5_7"); go(b); assert health(owner, b)[0] == "ok"; go(a); assert health(owner, a)[0] == "ok"
def _resume(db, ws, x):
    with db.scope(ws) as c: senders.resume(c, ws, x["sender"], "talked to them")
def test_a_restore_keeps_the_whole_domain_stopped(db, owner, ws, dbname, tmp_path):
    from cme.core import backup
    from test_thirteenth_review import restored
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); f, _ = backup.create(dbname, tmp_path); refuse(db, ws, a)
    assert restored(f, dbname, lambda c: tuple(c.execute("SELECT health, pause_reason FROM sender_profiles WHERE id=%s", (b["sender"],)).fetchone().values())) == ("paused", "DOMAIN_REFUSED_BY_POLICY_5_7")
