"""Where a contact comes from and whether a consent could be shown. The live gate is tried with the switch turned on in the test only; the provider stays the sandbox. Synthetic only."""
import datetime as dt, uuid
import pytest
from cme.errors import CmeError
from cme.guardian import contacts, policy as G, proof
from cme.sales import replies
from helpers import outreach
from service import client
from test_company_rule import qualified
from test_sales_loop import svc, op, product, start
NOW = dt.datetime.now(dt.timezone.utc); DAY = NOW.date()

@pytest.fixture
def live(monkeypatch): monkeypatch.setattr(G, "LIVE_AUTHORIZED", True)
def reasons(db, ws, o, mode="live"):
    with db.scope(ws) as c: return set(G.check_message(c, ws, o["message"], o["sender"], G.load_policy(), mode, 1)[1])
def origin(db, ws, o, kind="company_website"):
    with db.scope(ws) as c: return proof.add_origin(c, ws, o["contact"], kind, "https://x.invalid/imprint", DAY)
def consent(db, ws, o, basis="express_consent", channel="double_opt_in", wording="Yes, X may write to me about Y.", sender="s@example.invalid", at=None):
    with db.scope(ws) as c: return proof.add_consent(c, ws, o["contact"], basis, channel, wording, at or NOW - dt.timedelta(days=1), sender, "form 17")

def test_the_switch_is_off(): assert G.LIVE_AUTHORIZED is False
def test_without_the_switch_nothing_changes(db, owner, ws): x = outreach(owner, ws); assert reasons(db, ws, x) == {"EXTERNAL_SEND_NOT_AUTHORIZED"} and reasons(db, ws, x, "sandbox") == set()
def test_a_live_message_needs_an_origin(db, owner, ws, live):
    x = outreach(owner, ws); assert "CONTACT_ORIGIN_MISSING" in reasons(db, ws, x)
    origin(db, ws, x, "synthetic"); assert "CONTACT_ORIGIN_MISSING" in reasons(db, ws, x)
    assert origin(db, ws, x) and not origin(db, ws, x); assert not {r for r in reasons(db, ws, x) if "ORIGIN" in r}
    origin(db, ws, x, "bought_list"); assert "CONTACT_ORIGIN_NOT_ALLOWED" in reasons(db, ws, x)  # another origin does not wash a bought list clean
@pytest.mark.parametrize("k", [dict(channel="phone"), dict(wording="  "), dict(sender="s@other.invalid"), dict(basis="requested_contact", wording="")])
def test_a_consent_that_cannot_be_shown_does_not_carry(db, owner, ws, live, k):
    x = outreach(owner, ws, country="DE", sender=dict(jurisdiction="DE")); origin(db, ws, x); assert consent(db, ws, x, **k)["complete"] is (k.get("sender") is not None)
    assert "CONSENT_NOT_PROVEN" in reasons(db, ws, x) and "CONSENT_NOT_PROVEN" not in reasons(db, ws, x, "sandbox")
    assert consent(db, ws, x)["complete"]; assert "CONSENT_NOT_PROVEN" not in reasons(db, ws, x)
def test_another_record_does_not_hide_a_weak_consent(db, owner, ws, live):
    x = outreach(owner, ws, country="DE", sender=dict(jurisdiction="DE")); origin(db, ws, x); consent(db, ws, x, channel="phone", wording=""); consent(db, ws, x, basis="existing_customer", channel="contract"); r = reasons(db, ws, x); assert "CONSENT_NOT_PROVEN" in r
def test_an_old_consent_without_words_does_not_carry(db, owner, ws, live): x = outreach(owner, ws, country="DE", consent="express_consent", sender=dict(jurisdiction="DE")); assert "CONSENT_NOT_PROVEN" in reasons(db, ws, x)
def test_where_no_consent_is_needed_a_weak_one_does_no_harm(db, owner, ws, live): x = outreach(owner, ws, consent="express_consent"); origin(db, ws, x); assert "CONSENT_NOT_PROVEN" not in reasons(db, ws, x)
def test_a_record_does_not_lift_an_opt_out(db, owner, ws):
    x = outreach(owner, ws)
    with db.scope(ws) as c: G.suppress(c, ws, x["hash"], "opt_out")
    with pytest.raises(CmeError): consent(db, ws, x)
def test_the_future_is_refused(db, owner, ws):
    x = outreach(owner, ws)
    with pytest.raises(CmeError): consent(db, ws, x, at=NOW + dt.timedelta(days=2))
    with pytest.raises(CmeError), db.scope(ws) as c: proof.add_origin(c, ws, x["contact"], "public_register", "r", DAY + dt.timedelta(days=2))
def test_deletion_takes_all_of_it(db, owner, ws):
    x = outreach(owner, ws); origin(db, ws, x); consent(db, ws, x)
    with db.scope(ws) as c: contacts.delete_person(c, ws, x["email"]); r = proof.about(c, ws, x["email"])
    assert r["contacts"] == r["origins"] == r["consents"] == r["messages"] == [] and [s["kind"] for s in r["suppressed"]] == ["deleted"]
def test_another_workspace_sees_and_writes_nothing(db, owner, ws, ws2):
    x = outreach(owner, ws); origin(db, ws, x)
    with db.scope(ws2) as c:
        assert proof.about(c, ws2, x["email"])["origins"] == []
        with pytest.raises(CmeError): proof.add_origin(c, ws2, x["contact"], "public_register", "r", DAY)
        with pytest.raises(CmeError): proof.add_consent(c, ws2, x["contact"], "express_consent", "phone", "", NOW - dt.timedelta(1), "s@x.invalid", "e")
def test_over_http(svc, dbname, owner):
    n = uuid.uuid4().hex; a, w = client(svc, dbname, ("read", "write", "approve"), n), client(svc, dbname, ("read", "write"), n); m = f"{uuid.uuid4().hex}@acme.invalid"; op(a, start(a, product(a), email=m))
    r = w.post("/v1/contacts/about", json=dict(email=m)); assert r.status_code == 403; r = a.post("/v1/contacts/about", json=dict(email="Q <" + m.upper() + ">")).json(); assert [o["kind"] for o in r["origins"]] == ["synthetic"] and len(r["messages"]) == 1
    u = f"/v1/contacts/{r['contacts'][0]['id']}/"; o = dict(kind="public_register", locator="https://x.invalid/1", collected_on=str(DAY)); c = dict(basis="express_consent", channel="signed_form", wording="Yes", given_at=(NOW - dt.timedelta(1)).isoformat(), sender="s@x.invalid", evidence="folder 3")
    assert w.post(u + "origin", json=o).json() == dict(new=True) and w.post(u + "consent", json=c).status_code == 403 and a.post(u + "consent", json=c).json()["complete"] is True and a.post(u + "origin", json=o | dict(kind="synthetic")).status_code == 422
    assert w.post(u + "origin", json=o | dict(kind="given_by_person")).status_code == 403 and a.post(u + "origin", json=o | dict(kind="given_by_person")).status_code == 201
    assert not owner.execute("SELECT 1 FROM audit WHERE array_to_string(reasons,' ') ILIKE %s OR ref ILIKE %s", (f"%{m}%",) * 2).fetchone()
