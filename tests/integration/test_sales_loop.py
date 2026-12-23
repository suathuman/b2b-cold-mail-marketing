"""P03 through the real service process and its workers: draft, QA, gate, approval, sandbox, reply. Synthetic data only."""
import time, uuid
import pytest
from cme.core import operations as ops
from cme.errors import CmeError
from cme.guardian import policy as G
from helpers import outreach
from service import Service, client, product, wait

DE_DOC = "# Stand\nverfügbar\n# Funktionen\n- Liest Rechnungen aus PDF und legt sie ab [getestet: synthetisch-1]\n# Nutzen\n- Spart Zeit für die Buchhaltung [nachweis: synthetisch-2]\n# Umfang\n- Einrichtung und Hilfe per E-Mail\n# Sprachen\n- de\n"
@pytest.fixture(scope="module")
def svc(dbname):
    s = Service(dbname); yield s; s.p.terminate(); s.p.wait(10)
@pytest.fixture
def a(svc, dbname): return client(svc, dbname, ("read", "write", "approve"))
def start(c, pid, country="US", key=None, email=None, lang="en", **k):
    return c.post("/v1/sandbox/outreach", json=dict(product_id=pid, language=lang, idempotency_key=key or uuid.uuid4().hex, recipient=dict(company="Acme Freight", email=email or f"{uuid.uuid4().hex}@acme.invalid", country=country, type="corporate"), sender=dict(name="Sam Synthetic", email="sam@sender.invalid", postal_address="Example St 1", country="US")) | k)
def op(c, r):
    g = wait(c, r.json()["goal_id"]); assert g["status"] == "completed", g
    return c.get(f"/v1/tasks/{r.json()['tasks']['operation']}").json()["artifacts"][0]
def row(c, i): return next(x for x in c.get("/v1/operations").json()["operations"] if x["id"] == i)
def approve(c, o): return c.post(f"/v1/operations/{o['id']}/approve", json=dict(content_hash=o["content_hash"]))
def until(c, i, state):
    for _ in range(100):
        if row(c, i)["state"] == state: return row(c, i)
        time.sleep(.1)
    raise AssertionError(row(c, i))
def test_full_loop_then_optout_blocks_the_next_message(a):
    pid = product(a); mail = f"{uuid.uuid4().hex}@acme.invalid"; r = start(a, pid, email=mail); o = op(a, r); assert o["state"] == "prepared", o
    x = row(a, o["operation_id"]); assert "Reads invoices from PDF" in x["body"] and "Exports CSV" not in x["body"] and x["qa_status"] == "pass"  # the untested feature is left out
    time.sleep(1); assert row(a, x["id"])["state"] == "prepared"  # nothing happens without approval
    assert approve(a, x).status_code == 202; until(a, x["id"], "confirmed"); assert approve(a, x).status_code == 409
    rep = a.post("/v1/sandbox/replies", json=dict(event_id="e1", sender=f"Max <{mail}>", text="Please don’t email me again.", message_id=x["message_id"])).json(); assert rep["cls"] == "opt_out"
    assert a.post("/v1/sandbox/replies", json=dict(event_id="e1", sender=mail, text="unsubscribe")).json()["action"] == "duplicate"
    i = start(a, pid, email=mail).json()["goal_id"]; g = wait(a, i)
    for _ in range(100):  # the following tasks are blocked a moment later
        if not any(t["status"] == "queued" for t in g["tasks"]): break
        time.sleep(.1); g = a.get(f"/v1/goals/{i}").json()
    assert g["status"] == "blocked" and {t["error_code"] for t in g["tasks"]} == {"policy_denied", "dependency_failed"}

@pytest.mark.parametrize("country,state", [("CH", "denied"), ("DE", "denied"), ("GB", "held"), ("FR", "held")])
def test_countries_without_consent_never_reach_approval(a, country, state):
    o = op(a, start(a, product(a), country)); assert o["state"] == state and any(country in x or "JURISDICTION" in x or "RECIPIENT" in x for x in o["reasons"]), o
    assert approve(a, row(a, o["operation_id"])).status_code == 409

def test_optout_after_approval_request_cancels(a):
    x = row(a, op(a, start(a, product(a)))["operation_id"])
    a.post("/v1/sandbox/replies", json=dict(event_id="e", sender="boss@acme.invalid", text="Not interested", message_id=x["message_id"])); assert row(a, x["id"])["state"] == "cancelled" and approve(a, x).status_code == 409

def test_release_needs_the_approver(a, svc, dbname):
    ws = uuid.uuid4().hex; full, low = client(svc, dbname, ("read", "write", "approve"), ws), client(svc, dbname, ("read", "write"), ws); pid, m = product(full), "x@acme.invalid"
    x = row(full, op(full, start(full, pid, email=m))["operation_id"]); full.post("/v1/sandbox/replies", json=dict(event_id="e", sender=m, text="Hmm.", message_id=x["message_id"]))
    k = row(full, x["id"]); assert k["needs_person"] == "ambiguous" and op(full, start(full, pid, email=m))["reasons"] == ["REPLY_NEEDS_PERSON"]
    assert low.post(f"/v1/contacts/{k['contact_id']}/release").status_code == 403 and a.post(f"/v1/contacts/{k['contact_id']}/release").status_code == 409
    assert full.post(f"/v1/contacts/{k['contact_id']}/release").status_code == 200 and op(full, start(full, pid, email=m))["state"] == "prepared"

def test_approval_needs_scope_and_the_shown_text(a, svc, dbname):
    ws = uuid.uuid4().hex; full, low = client(svc, dbname, ("read", "write", "approve"), ws), client(svc, dbname, ("read", "write"), ws)
    x = row(full, op(full, start(full, product(full)))["operation_id"]); assert approve(low, x).status_code == 403
    assert approve(full, x | dict(content_hash="0" * 64)).status_code == 409 and approve(a, x).status_code == 404 and row(full, x["id"])["state"] == "prepared"

def test_only_synthetic_data(a):
    pid = product(a); real = a.post("/v1/products", json=dict(name="Real", document="# Status\n- ready", data_mode="user_document")).json()["product_id"]
    assert start(a, real).status_code == 403
    for e in ("max@acme.com", "max@acme.invalid.com", "a@b.invalid\nBcc: x@y.com"): assert start(a, pid, email=e).status_code == 422

def test_repeat_is_one_operation_and_changed_input_is_refused(a):
    pid = product(a); m = "same@acme.invalid"; r1, r2 = start(a, pid, key="k", email=m), start(a, pid, key="k", email=m); assert r1.json() == r2.json(); op(a, r1)
    assert start(a, pid, key="k", email="other@acme.invalid").status_code == 409 and len(a.get("/v1/operations").json()["operations"]) == 1

def test_german_text_passes_its_own_review(a):
    o = op(a, start(a, product(a, DE_DOC, "Deutsch"), lang="de")); assert o["state"] == "prepared", o
    o = op(a, start(a, product(a), lang="de")); assert o["state"] == "denied" and "QA" in str(o["reasons"]), o  # English claims in a German message

def test_kill_during_dispatch_sends_once(db, ws):
    """The provider took the message, then the process died before the result was saved."""
    pol = G.load_policy()
    with db.scope(ws) as c:
        o = outreach(c, ws); p = ops.prepare(c, ws, o["message"], o["sender"], "k", pol)
    with pytest.raises(CmeError, match="approval"): ops.execute(db, ws, p["id"], ops.DurableSandbox(db, ws), pol)
    with db.scope(ws) as c: h = c.execute("SELECT qa_hash FROM messages").fetchone()["qa_hash"]; ops.approve(c, ws, p["id"], h); c.execute("UPDATE messages SET body='changed'")
    with db.scope(ws) as c: c.execute("UPDATE messages SET qa_hash=%s", (G.content_hash("s", "changed", []),))
    with pytest.raises(CmeError, match="approval"): ops.execute(db, ws, p["id"], ops.DurableSandbox(db, ws), pol)  # approval was for another text
    with db.scope(ws) as c: c.execute("UPDATE messages SET body='b', qa_hash=%s", (h,))
    class Dies(ops.DurableSandbox):
        def send(self, k, m): super().send(k, m); raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt): ops.execute(db, ws, p["id"], Dies(db, ws), pol)
    prov = ops.DurableSandbox(db, ws); assert ops.execute(db, ws, p["id"], prov, pol)[0] == "dispatched"
    assert ops.reconcile(db, ws, prov, stale_after=0)[str(p["id"])] == "confirmed"
    with db.scope(ws) as c: assert c.execute("SELECT count(*) n FROM sandbox_receipts").fetchone()["n"] == 1
