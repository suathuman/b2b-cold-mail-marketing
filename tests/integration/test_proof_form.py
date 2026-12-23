"""The person enters origin and consent on the page, and can take back a consent entered by mistake. Synthetic only."""
import datetime as dt, re, uuid
import pytest
from cme.core import operations as ops
from cme.errors import CmeError
from cme.guardian import policy as G, proof
from cme.api import ConsentIn, OriginIn
from helpers import outreach
from service import client
from test_origin_and_proof import NOW, consent
from test_sales_loop import svc, op, product, start
from test_sending import POLICY
from test_today import UI
choices = lambda name: set(re.findall(r"(\w+):", re.search(rf"const {name}=\{{(.*?)\}};", UI, re.S)[1]))
held = lambda db, ws, x: _about(db, ws, x)["consents"]
def _about(db, ws, x):
    with db.scope(ws) as c: return proof.about(c, ws, x["email"])

def test_a_consent_entered_by_mistake_ends_and_the_prepared_message_stays_here(db, owner, ws):
    x = outreach(owner, ws, country="DE", sender=dict(jurisdiction="DE")); consent(db, ws, x)
    with db.scope(ws) as c: o = ops.prepare(c, ws, x["message"], x["sender"], uuid.uuid4().hex, POLICY)
    assert o["state"] == "prepared"; k = held(db, ws, x)[0]
    with db.scope(ws) as c: assert proof.end_consent(c, ws, k["id"]) is True
    with db.scope(ws) as c: assert proof.end_consent(c, ws, k["id"]) is False
    p = ops.SandboxProvider(); assert ops.execute(db, ws, o["id"], p, POLICY)[0] != "confirmed" and not p.sent
    r = _about(db, ws, x); assert r["consents"][0]["revoked_at"] and r["suppressed"] == []  # the record stays, and the person is not blocked
def test_ending_one_leaves_the_other(db, owner, ws):
    x = outreach(owner, ws, country="DE"); consent(db, ws, x); consent(db, ws, x, basis="existing_customer", channel="contract"); a = held(db, ws, x)
    with db.scope(ws) as c: proof.end_consent(c, ws, a[0]["id"])
    assert sum(k["revoked_at"] is None for k in held(db, ws, x)) == 1
def test_another_workspace_cannot_end_it(db, owner, ws, ws2):
    x = outreach(owner, ws); consent(db, ws, x); k = held(db, ws, x)[0]["id"]
    with pytest.raises(CmeError), db.scope(ws2) as c: proof.end_consent(c, ws2, k)
    assert held(db, ws, x)[0]["revoked_at"] is None
def test_the_answer_says_which_consent_would_carry(db, owner, ws):
    x = outreach(owner, ws); consent(db, ws, x); consent(db, ws, x, channel="phone"); consent(db, ws, x, wording=" "); assert sorted(k["complete"] for k in held(db, ws, x)) == [False, False, True]
def test_over_http(svc, dbname):
    n = uuid.uuid4().hex; a, w = client(svc, dbname, ("read", "write", "approve"), n), client(svc, dbname, ("read", "write"), n); m = f"{n}@acme.invalid"; op(a, start(a, product(a), email=m)); see = lambda: a.post("/v1/contacts/about", json=dict(email=m)).json()
    a.post(f"/v1/contacts/{see()['contacts'][0]['id']}/consent", json=dict(basis="express_consent", channel="signed_form", wording="Yes", given_at=(NOW - dt.timedelta(1)).isoformat(), sender="s@x.invalid", evidence="folder 3")); u = f"/v1/consents/{see()['consents'][0]['id']}/end"
    assert w.post(u).status_code == 403 and a.post(u).json() == dict(ended=True) and a.post(u).json() == dict(ended=False) and a.post(f"/v1/consents/{uuid.uuid4()}/end").status_code == 404
def test_the_page_offers_exactly_what_the_server_takes():
    of = lambda M, f: set(M.model_fields[f].annotation.__args__)
    assert choices("ORG") - {"synthetic"} == of(OriginIn, "kind") and choices("BASIS") == of(ConsentIn, "basis") and choices("CHAN") == of(ConsentIn, "channel")
