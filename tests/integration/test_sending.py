"""Slow start, automatic pause, the mail service adapter against a fake server, country rules and the order of the list. Synthetic only; nothing is sent."""
import datetime as dt, json, re, threading, uuid
import pytest
from cme.core import operations as ops
from cme.core.operations import NotSent
from cme.errors import CmeError
from cme.guardian import egress, policy as G, senders
from cme.integrations.graph import Graph
from cme.intelligence.priority import rate
from cme.sales import replies
from helpers import POLICY, outreach
from service import client
from test_sales_loop import a, svc
TODAY = dt.date.today(); D = lambda n: TODAY + dt.timedelta(days=n)
S = lambda since=-400, start=0, cap=None: dict(domain_since=since is not None and D(since) or None, ramp_start=start is not None and D(start) or None, daily_cap=cap)

def test_the_ramp_rises_slowly_and_never_above_what_a_person_set():
    f = lambda day, **k: senders.daily_limit(S(**k), D(day)); assert [f(x) for x in (-1, 0, 6, 7, 14, 21, 28, 41, 42, 4000)] == [0, 3, 3, 5, 8, 12, 15, 15, 20, 20]
    assert f(0, since=-29) == 0 and f(0, since=-30) == 3 and f(0, since=None) == 0 and f(100, cap=4) == 4 and f(100, cap=25) == 25 and f(0, cap=25) == 3 and f(0, start=None) is None

def send(db, ws, o, prov=None): 
    with db.scope(ws) as c: op = ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)
    return op["id"], (op["state"], op["reasons"]) if op["state"] != "prepared" else ops.execute(db, ws, op["id"], prov or ops.SandboxProvider(), POLICY)
def case(owner, ws, sender, n): return [outreach(owner, ws) | dict(sender=sender) for _ in range(n)]
def ramp(owner, s, **k): owner.execute("UPDATE sender_profiles SET domain_since=%(domain_since)s, ramp_start=%(ramp_start)s, daily_cap=%(daily_cap)s WHERE id=%(id)s", S(**k) | dict(id=s))

def test_the_daily_limit_holds_also_for_sends_at_the_same_time(db, owner, ws):
    first = outreach(owner, ws); ramp(owner, first["sender"], cap=3); more = case(owner, ws, first["sender"], 7); got = []
    with db.scope(ws) as c: ids = [ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)["id"] for o in [first, *more]]
    ts = [threading.Thread(target=lambda i=i: got.append(ops.execute(db, ws, i, ops.SandboxProvider(), POLICY))) for i in ids]; [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(s for s, _ in got) == ["confirmed"] * 3 + ["held"] * 5 and all(r == ["SENDER_DAILY_LIMIT"] for s, r in got if s == "held")
    assert send(db, ws, outreach(owner, ws, sender=dict(email="other@example.invalid")))[1][0] == "confirmed"  # another sender without a ramp, sandbox only

def reply(db, ws, o, text, **h):
    with db.scope(ws) as c: return replies.handle(c, ws, dict(id=uuid.uuid4().hex, **{"from": o["email"]}, text=text, headers=h, message_id=o["message"]))
def state(owner, s): return owner.execute("SELECT health, pause_reason FROM sender_profiles WHERE id=%s", (s,)).fetchone()
def test_a_complaint_or_two_bounces_pause_the_sender_until_a_person_ends_it(db, owner, ws):
    x = outreach(owner, ws); rest = case(owner, ws, x["sender"], 6); [send(db, ws, o) for o in [x, *rest[:4]]]; bounce = {"Content-Type": "multipart/report; report-type=delivery-status"}
    assert reply(db, ws, x, "undeliverable", **bounce)["cls"] == "bounce" and reply(db, ws, x, "undeliverable", **bounce)["cls"] == "bounce" and state(owner, x["sender"])["health"] == "ok"  # twice the same message is one
    reply(db, ws, rest[0], "undeliverable", **bounce); assert state(owner, x["sender"]) == dict(health="paused", pause_reason="BOUNCES_2_OF_LAST_50")
    assert send(db, ws, rest[4])[1] == ("held", ["SENDER_HEALTH_PAUSED"])
    with db.scope(ws) as c: senders.resume(c, ws, x["sender"], "addresses checked")
    assert send(db, ws, rest[4])[1][0] == "confirmed"; reply(db, ws, rest[1], "undeliverable", **bounce); assert state(owner, x["sender"])["health"] == "ok"  # counted from the moment a person looked
    assert reply(db, ws, rest[2], "This is spam. I will report you.")["cls"] == "complaint" and state(owner, x["sender"]) == dict(health="paused", pause_reason="COMPLAINT")
    with db.scope(ws) as c, pytest.raises(CmeError): senders.resume(c, ws, uuid.uuid4(), "nobody")

def test_only_a_person_sets_the_ramp_or_ends_a_pause(a, svc, dbname, owner):
    ws = uuid.uuid4().hex; full, low = client(svc, dbname, ("read", "write", "approve"), ws), client(svc, dbname, ("read", "write", "live_read"), ws); w = owner.execute("SELECT id FROM workspaces WHERE name=%s", (ws,)).fetchone()["id"]; s = outreach(owner, w)["sender"]; u = f"/v1/senders/{s}"
    b = dict(domain_since=str(D(-90)), start=str(D(0)), daily_cap=20); assert low.post(u + "/ramp", json=b).status_code == 403 == low.post(u + "/resume", json=dict(reason="because")).status_code and a.post(u + "/ramp", json=b).status_code == 404
    r = full.post(u + "/ramp", json=b); assert r.status_code == 200 and r.json()["limit_today"] == 3 and low.get("/v1/senders").json()["senders"][0]["sent_today"] == 0
    for bad in (dict(daily_cap=26), dict(daily_cap=0), dict(start=str(D(-1))), dict(domain_since=str(D(1)))): assert full.post(u + "/ramp", json=b | bad).status_code == 422, bad
    assert full.post(u + "/resume", json=dict(reason="because")).status_code == 409

class Fake:
    """A mail service that behaves as documented: 201 with the draft, 202 without a body, the sent copy keeps its immutable id."""
    def __init__(self, **k): self.box, self.log, self.k = {}, [], k
    def __call__(self, method, url, hosts, json=None, max_redirects=3, timeout=30, headers=None, until=None):
        assert until and hosts == {"graph.microsoft.com"} and max_redirects == 0 and headers["Prefer"] == 'IdType="ImmutableId"' and headers["Authorization"] == "Bearer t0ken"; self.log.append((method, url.split("/me/messages")[1])); body = lambda x: __import__("json").dumps(x).encode()
        if method == "POST" and url.endswith("/messages"):
            if e := self.k.get("create"): raise e
            i = "AAkALg" + uuid.uuid4().hex + "=="; d = json | dict(id=i, isDraft=True, ccRecipients=[], bccRecipients=[]); self.box[i] = d; return body(d | self.k.get("change", {}))
        i = url.split("/me/messages/")[1].split("/")[0].split("?")[0].replace("%3D", "=")
        if method == "POST":
            if self.k.get("really", True): self.box[i]["isDraft"] = False
            if e := self.k.get("send"): raise e
            return b""
        if self.k.get("gone"): raise CmeError("invalid_schema", "HTTP 404")
        return body(dict(id=i, isDraft=self.box[i]["isDraft"]))
MAIL = dict(id="m", sender="s@example.invalid", recipient="x@example.invalid", subject="Hello", body="Line one\n\nLine two")

def test_the_adapter_sends_one_exact_message_once(db, ws):
    f = Fake(); g = Graph(db, ws, lambda: "t0ken", f); assert g.lookup("k") == "absent" and g.send("k", MAIL).startswith("graph-AAkALg") and g.lookup("k") == "found" and [m for m, _ in f.log] == ["POST", "POST", "GET"]
    with pytest.raises(RuntimeError): g.send("k", MAIL)
    assert len(f.log) == 3  # a second attempt with the same key does not even ask the service
    for change in (dict(subject="Hello!"), dict(body=dict(contentType="html", content="Line one")), dict(body=dict(contentType="text", content="Line one\n\nLine two\n\nSent with X")), dict(toRecipients=[]), {"sender": dict(emailAddress=dict(address="intern@other.invalid"))}, dict(replyTo=[dict(emailAddress=dict(address="intern@other.invalid"))]), dict(ccRecipients=[dict(emailAddress=dict(address="y@example.invalid"))]), dict(id="../../users/other"), dict(id=None), {"from": None}, {"from": dict(emailAddress=dict(address="boss@example.invalid"))}):
        f = Fake(change=change)
        with pytest.raises(NotSent): Graph(db, ws, lambda: "t0ken", f).send(uuid.uuid4().hex, MAIL)
        assert len(f.log) == 1, change  # nothing was sent
    assert Graph(db, ws, lambda: "t0ken", Fake(change=dict(body=dict(contentType="text", content="Line one\r\n\r\nLine two\r\n")))).send(uuid.uuid4().hex, MAIL)

def test_an_unclear_answer_stays_unclear_and_is_never_sent_again(db, ws):
    lost = CmeError("provider_unavailable", "ReadTimeout"); f = Fake(send=lost); g = Graph(db, ws, lambda: "t0ken", f); k = uuid.uuid4().hex
    with pytest.raises(CmeError): g.send(k, MAIL)
    assert g.lookup(k) == "found"
    f = Fake(send=lost, really=False); g = Graph(db, ws, lambda: "t0ken", f); k = uuid.uuid4().hex
    with pytest.raises(CmeError): g.send(k, MAIL)
    assert g.lookup(k) is None  # still a draft: it may be on its way
    with pytest.raises(RuntimeError): g.send(k, MAIL)
    for e in (CmeError("rate_limited", "5"), CmeError("unauthorized", "x"), egress.TooLate()):
        g = Graph(db, ws, lambda: "t0ken", Fake(send=e, really=False)); k = uuid.uuid4().hex
        with pytest.raises(NotSent): g.send(k, MAIL)
        assert g.lookup(k) == "absent"
    with pytest.raises(NotSent): Graph(db, ws, lambda: "t0ken", Fake(create=lost)).send(uuid.uuid4().hex, MAIL)
    with pytest.raises(NotSent): Graph(db, ws, lambda: "t0ken", Fake()).send(uuid.uuid4().hex, MAIL | dict(deadline=1.0))

def test_live_sending_stays_closed(db, owner, ws):
    f = Fake(); o = outreach(owner, ws); ramp(owner, o["sender"])
    with db.scope(ws) as c: op = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY, mode="live")
    assert op["state"] == "denied" and "EXTERNAL_SEND_NOT_AUTHORIZED" in op["reasons"] and ops.execute(db, ws, op["id"], Graph(db, ws, lambda: "t0ken", f), POLICY)[0] == "denied" and f.log == []
    import pathlib, cme; used = [p.name for p in pathlib.Path(cme.__file__).parent.rglob("*.py") if "integrations" not in str(p) and "integrations" in p.read_text()]; assert used == []  # connected nowhere

def test_new_consent_countries_only_forbid():
    s = dict(name="n", email="e", postal_address="p", jurisdiction="US"); f = lambda k, b: G.combine(G.jurisdiction_check(G.load_policy(), k, "corporate", s, b))[0]
    assert [f(k, None) for k in ("AT", "IT", "ES", "NL")] == ["deny"] * 4 and [f(k, "existing_customer") for k in ("AT", "IT", "ES", "NL")] == ["deny"] * 4 and [f(k, "express_consent") for k in ("AT", "IT", "ES", "NL")] == ["review"] * 4 and f("SE", None) == f("FR", None) == "review"

def test_the_order_is_no_permission_and_unknown_is_not_zero():
    now = dt.datetime.now(dt.timezone.utc); o = lambda d, **k: dict(decision=d, reasons=[]) | k; days = lambda n: dict(next_deadline=dict(at=now + dt.timedelta(days=n)), tender_open=True)
    best = rate(o("qualified_candidate", need=dict(at="x"), tender_detail=dict(value=90000), **days(30)), now); assert best["group"] == "A" and "permission" not in str(best)
    t = rate(o("research_company", reasons=["LANGUAGE"], matched=dict(title=["x"], description=[]), **days(20)), now); assert t["group"] == "B" and t["axes"]["problem"]["level"] == "unknown" and t["axes"]["value"]["level"] == "unknown"
    assert rate(o("research_company", reasons=["LANGUAGE"], matched=dict(title=[], description=["x"]), **days(2)), now)["group"] == "C" and rate(o("research_demand", reasons=["DEMAND_UNKNOWN"]), now)["group"] == "D"
    for hard in ("not_fit", "hold", "sensitive_review", "product_not_ready"): assert rate(o(hard, need=dict(at="x"), tender_detail=dict(value=9e6), **days(60)), now)["group"] == "D"
    import inspect; assert "priority" not in inspect.getsource(G) and "priority" not in inspect.getsource(ops)

def test_a_policy_refusal_stops_the_sender_and_keeps_the_address(db, owner, ws):
    bounce = {"Content-Type": "multipart/report; report-type=delivery-status"}; status = lambda o: owner.execute("SELECT address_status s FROM contacts WHERE id=%s", (o["contact"],)).fetchone()["s"]
    x = outreach(owner, ws); y = outreach(owner, ws, sender=dict(email="other@anders.invalid")); [send(db, ws, o) for o in (x, y)]
    reply(db, ws, x, "Status: 5.7.26\nunauthenticated mail is not accepted", **bounce); assert state(owner, x["sender"]) == dict(health="paused", pause_reason="REFUSED_BY_POLICY_5_7") and status(x) == "verified"
    reply(db, ws, y, "Status: 5.1.1\nno such user, host 15.7.1.4", **bounce); assert state(owner, y["sender"])["health"] == "ok" and status(y) == "invalid"

def test_a_restore_keeps_the_ramp_and_what_the_mail_service_was_told(db, owner, ws, dbname, tmp_path):
    import psycopg
    from cme.core import backup
    from cme.db import params
    o = outreach(owner, ws); ramp(owner, o["sender"], start=-60, cap=25); f, _ = backup.create(dbname, tmp_path); n = "cme_restored_" + uuid.uuid4().hex[:8]; k = uuid.uuid4().hex
    late = outreach(owner, ws) | dict(sender=o["sender"]); quiet = outreach(owner, ws, sender=dict(email="quiet@example.invalid")); f, _ = backup.create(dbname, tmp_path); assert send(db, ws, late)[1][0] == "confirmed"
    ramp(owner, o["sender"], start=0, cap=4); g = Graph(db, ws, lambda: "t0ken", Fake()); g.send(k, MAIL)
    try:
        backup.restore(f, n, dbname)
        with psycopg.connect(**params("cme_owner", n)) as c:
            assert c.execute("SELECT ramp_start r, daily_cap d FROM sender_profiles WHERE id=%s", (o["sender"],)).fetchone() == dict(r=TODAY, d=4) and c.execute("SELECT state s FROM provider_drafts WHERE key=%s", (k,)).fetchone()["s"] == "sending"
            h = lambda i: c.execute("SELECT health h, pause_reason r FROM sender_profiles WHERE id=%s", (i,)).fetchone(); assert h(o["sender"]) == dict(h="paused", r="RESTORED") and h(quiet["sender"])["h"] == "ok"  # a message left after the backup, so the count is not known
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)")

def test_a_second_profile_of_the_mailbox_escapes_nothing(db, owner, ws):
    P = lambda c, email="S@example.invalid", street="Other Street 2": senders.profile(c, ws, dict(name="Synthetic Sender", email=email, postal_address=street, country="US"))
    x = outreach(owner, ws); y, z = outreach(owner, ws), outreach(owner, ws); ramp(owner, x["sender"], cap=1); assert send(db, ws, x)[1][0] == "confirmed"
    with db.scope(ws) as c: n = P(c); assert P(c) == n != x["sender"]
    assert owner.execute("SELECT daily_cap d FROM sender_profiles WHERE id=%s", (n,)).fetchone()["d"] == 1 and send(db, ws, y | dict(sender=n))[1] == ("held", ["SENDER_DAILY_LIMIT"])
    reply(db, ws, x, "This is spam. I will report you."); assert state(owner, n)["health"] == "paused"
    with db.scope(ws) as c: k = P(c, street="Third 3"); assert P(c, "new@example.invalid") and c.execute("SELECT health h FROM sender_profiles WHERE id=%s", (k,)).fetchone()["h"] == "paused"; senders.resume(c, ws, k, "talked to the person")
    assert {state(owner, i)["health"] for i in (x["sender"], n, k)} == {"ok"}

def test_a_complaint_without_a_thread_stops_the_one_who_wrote(db, owner, ws):
    x = outreach(owner, ws); y = outreach(owner, ws, sender=dict(email="other@example.invalid")); [send(db, ws, o) for o in (x, y)]
    assert reply(db, ws, x | dict(message=None), "This is spam. I will report you.")["cls"] == "complaint" and state(owner, x["sender"])["health"] == "paused" and state(owner, y["sender"])["health"] == "ok"

def test_a_version_number_in_our_own_text_is_no_refusal(db, owner, ws):
    body = "Our product version 5.7.2 does things."; bounce = {"Content-Type": "multipart/report; report-type=delivery-status"}; x = outreach(owner, ws, message=dict(body=body)); owner.execute("UPDATE messages SET qa_hash=%s WHERE id=%s", (G.content_hash("s", body, []), x["message"])); assert send(db, ws, x)[1][0] == "confirmed"
    for t in ("550 5.1.1 does not exist", "550 mailbox does not exist"): reply(db, ws, x, t + "\n\n-----Original Message-----\n" + body, **bounce)
    assert state(owner, x["sender"])["health"] == "ok" and owner.execute("SELECT address_status s FROM contacts WHERE id=%s", (x["contact"],)).fetchone()["s"] == "invalid"

def test_the_transmission_ends_with_the_deadline():
    import time, httpx
    calls = []; tr = httpx.MockTransport(lambda r: calls.append(r) or httpx.Response(200, content=b"{}")); f = lambda until, wait=0: egress.fetch("POST", "https://a.example/x", {"a.example"}, transport=tr, resolver=lambda h: time.sleep(wait) or ["93.184.216.34"], until=until)
    assert f(time.time() + 5) == b"{}" and len(calls) == 1
    with pytest.raises(egress.TooLate): f(time.time() + .2, .3)  # the name lookup took too long
    assert len(calls) == 1

def test_a_person_can_lower_the_cap_while_the_ramp_runs(db, owner, ws):
    x = outreach(owner, ws); ramp(owner, x["sender"], start=-20, cap=20)
    with db.scope(ws) as c:
        senders.set_ramp(c, ws, x["sender"], D(-400), D(-20), 2); assert next(s for s in senders.overview(c) if s["id"] == x["sender"])["limit_today"] == 2
        with pytest.raises(CmeError): senders.set_ramp(c, ws, x["sender"], D(-400), D(-60), 20)

@pytest.mark.parametrize("text,sender,address", [("Status: 5.1.8\nAccess denied, bad outbound sender", "REFUSED_BY_POLICY", "verified"), ("Status: 5.1.90\ndaily limit for message recipients reached", "REFUSED_BY_POLICY", "verified"), ("550 5.2.2 Submission quota exceeded", "REFUSED_BY_POLICY", "verified"),
    ("Status: 5.2.2\nmailbox full", None, "verified"), ("Status: 5.2.121\nrecipient's per hour limit", None, "verified"), ("Status: 4.4.7\nmessage expired", None, "verified"), ("Status: 5.4.1\nrelay access denied", None, "verified"), ("Status: 5.1.10\nrecipient not found", None, "invalid"), ("Status: 5.1.1\nbad destination, see also 5.7.1", None, "invalid"), ("the mailbox does not exist", None, "invalid")])
def test_a_bounce_blames_the_address_only_when_the_address_is_wrong(db, owner, ws, text, sender, address):
    """Codes read at learn.microsoft.com (non-delivery reports in Exchange Online) on 22 December 2026; RFC 3463 calls 5.2.2 a full mailbox."""
    x = outreach(owner, ws); send(db, ws, x); r = reply(db, ws, x, text, **{"Content-Type": "multipart/report; report-type=delivery-status"}); assert r["cls"] == ("bounce_temporary" if re.search("5\\.2\\.2\nmailbox|4\\.4\\.7", text) else "bounce")
    s = state(owner, x["sender"]); k = owner.execute("SELECT address_status s, needs_person p FROM contacts WHERE id=%s", (x["contact"],)).fetchone()
    assert k["s"] == address and k["p"] and (s["health"] == "paused" and s["pause_reason"].startswith(sender) if sender else s["health"] == "ok") and (address == "invalid" or r["action"] == "review")
