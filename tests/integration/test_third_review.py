"""Regression tests for the third independent review. HTTP parts run against the real service."""
import uuid
import psycopg, pytest
from cme.core import backup, operations as ops
from cme.db import params
from cme.discovery import adapters, export, sources
from cme.guardian import contacts
from cme.sales import qa, replies
from helpers import POLICY, outreach
from service import product, wait
from test_review_findings import PASS, rep
from test_sales_loop import a, approve, op, row, start, svc, until
SUPPRESS = ("opt_out", "complaint", "negative")

@pytest.mark.parametrize("t", ["Teşekkür ederim.", "Sağ olun.", "Evet, ilgileniyoruz. Demo ayarlayalım.\nTeşekkürler\nAyşe", "Fiyat nedir?\n\nTeşekkür ederim,\nMehmet", "Sounds good.\nTeşekkürler", "Ne m'oubliez pas !", "Ne nous oubliez pas.", "Don't call me, email me.", "Ne m'appelez pas, écrivez-moi.", "Aramayın, yazın.", "Bizi aramayın, mail atın.", "Bitte nicht abmelden.", "Our team wants to know how to\nunsubscribe.", "We handle legal action letters.", "We are reporting your figures to the board, send the offer.", "Don't write, call me."])
def test_1_4_harmless(t): assert replies.classify(t) not in SUPPRESS
@pytest.mark.parametrize("t", ["Hayır, teşekkürler.", "Gerek yok, teşekkür ederiz.", "Almayalım", "Please do not contact us again.\nMax", "unsubscribe"])
def test_1_real_refusals_still_count(t): assert replies.classify(t) in SUPPRESS

def expire(dbname, oid):
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE approvals SET expires_at=now()-interval '1 hour' WHERE operation_id=%s", (oid,))
def test_2_expired_approval_can_be_renewed(a, dbname):
    x = row(a, op(a, start(a, product(a)))["operation_id"]); assert x["needs_approval"] and x["recipient"].endswith(".invalid") and x["sent_before"] == 0
    a.post("/v1/stop", json=dict(reason="t")); t = approve(a, x).json()["task_id"]; expire(dbname, x["id"])
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE stops SET cleared_at=now()")
    for _ in range(100):
        s = a.get(f"/v1/tasks/{t}").json()["status"]
        if s == "approval_required": break
        __import__("time").sleep(.1)
    assert s == "approval_required" and row(a, x["id"])["needs_approval"]
    assert approve(a, x).json()["task_id"] == t; assert not until(a, x["id"], "confirmed")["needs_approval"]
def test_2_waiting_operation_can_be_cancelled(a):
    x = row(a, op(a, start(a, product(a)))["operation_id"]); assert a.post(f"/v1/operations/{x['id']}/cancel").status_code == 200 and row(a, x["id"])["state"] == "cancelled" and a.post(f"/v1/operations/{x['id']}/cancel").status_code == 409

def test_9_approver_sees_an_earlier_message(a):
    pid = product(a); m = f"{uuid.uuid4().hex}@acme.invalid"; x = row(a, op(a, start(a, pid, email=m))["operation_id"]); approve(a, x); until(a, x["id"], "confirmed")
    y = row(a, op(a, start(a, pid, email=m))["operation_id"]); assert y["sent_before"] == 1 and y["recipient"] == m and y["sender_email"] == "sam@sender.invalid"

def test_10_sweep_resolves_unknown_without_a_task(db, ws):
    from cme.worker import sweep
    class NoAnswer(ops.DurableSandbox):
        def send(self, k, m): super().send(k, m); raise TimeoutError
    with db.scope(ws) as c: o = outreach(c, ws); i = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY)["id"]
    assert ops.execute(db, ws, i, NoAnswer(db, ws), POLICY)[0] == "outcome_unknown" and sweep(db)[str(ws)][str(i)] == "confirmed" and str(ws) not in sweep(db)

def test_3_other_country_for_the_same_address_is_held_until_corrected(a, owner):
    pid = product(a); m = f"{uuid.uuid4().hex}@acme.invalid"; x = row(a, op(a, start(a, pid, "US", email=m))["operation_id"]); assert approve(a, x | {}).status_code == 202; until(a, x["id"], "confirmed"); owner.execute("UPDATE operations SET dispatched_at=now()-interval '20 days' WHERE id=%s", (x["id"],))  # the next message to one person needs a gap
    y = row(a, op(a, start(a, pid, "US", email=m))["operation_id"]); assert y["state"] == "prepared"
    z = op(a, start(a, pid, "CH", email=m)); assert (z["state"], z["reasons"]) == ("held", ["CONTACT_DATA_CONFLICT"]) and row(a, y["id"])["state"] == "cancelled"
    a.post("/v1/sandbox/replies", json=dict(event_id="e", sender=m, text="Hmm.")); u = f"/v1/contacts/{y['contact_id']}/release"; assert a.post(u).status_code == 422  # an answer does not settle the conflict
    assert a.post(u, json=dict(country="CH", type="corporate")).status_code == 200 and op(a, start(a, pid, "CH", email=m))["reasons"] == ["RECIPIENT_CH_CONSENT_REQUIRED"]

def test_5_absence_notice_holds_too(db, ws):
    with db.scope(ws) as c:
        o = outreach(c, ws); r = rep(c, ws, o, o["email"], "Absence du bureau. Oubliez-moi."); p = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY); assert r["cls"] == "auto_reply" and p["reasons"] == ["REPLY_NEEDS_PERSON"]

def q(x, **k): return qa.assess("s", f"Hello Acme Freight, we think that this is of use to you and your team. {x} Sam. Reply opt-out.", [], PASS, dict(company="Acme Freight", language="en", sender_name="Sam", product_version=1, current_version=1) | k)["reasons"]
def test_6_7_no_false_blocks():
    assert q("Is it of use to your customers?") == [] and q("Hi.", other_companies=["Acme"]) == [] and q("Like Zeta.", other_companies=["Zeta"]) == ["OTHER_COMPANY_NAMED"] and q("It takes 30 minutes.") == ["NUMBER_WITHOUT_EVIDENCE"]
def test_7_company_named_like_a_template_word(a):
    pid = product(a); s = lambda n: a.post("/v1/sandbox/outreach", json=dict(product_id=pid, idempotency_key=n, recipient=dict(company=n, email=f"{uuid.uuid4().hex}@x.invalid", country="US", type="corporate"), sender=dict(name="Sam Synthetic", email="s@s.invalid", postal_address="Example St 1", country="US")))
    for n in ("team", "Acme", "Acme Freight", "Zeta Logistics"): assert op(a, s(n))["state"] == "prepared"

def test_8_restore_leaves_no_locked_money(db, dbname, ws, tmp_path):
    cost = lambda n: dict(budget="m", amount_minor=n, currency="CHF")
    with db.scope(ws) as c: c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',200)", (ws,))
    f, _ = backup.create(dbname, tmp_path)
    with db.scope(ws) as c: x, y = outreach(c, ws), outreach(c, ws); ops.prepare(c, ws, x["message"], x["sender"], "a", POLICY, cost=cost(60)); u = ops.prepare(c, ws, y["message"], y["sender"], "b", POLICY, cost=cost(30))
    ops.execute(db, ws, u["id"], ops.SandboxProvider("after"), POLICY); t = "cme_test_r" + uuid.uuid4().hex[:8]
    try:
        backup.restore(f, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: assert c.execute("SELECT spent_minor s, reserved_minor r FROM budgets WHERE workspace_id=%s", (ws,)).fetchone() == dict(s=30, r=0)
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {t} WITH (FORCE)")

def test_export_stops_when_terms_changed(db, ws):
    import datetime as dt
    s = sources.load()
    with db.scope(ws) as c:
        adapters.store(c, ws, s["ted"], [adapters.Record(source_id="ted", source_record_id="1", name="Synthetic", country="DE", kind="tender", title="t", locator="l")], dt.datetime.now(dt.timezone.utc), "synthetic")
        assert len(export.companies(c, s)["companies"]) == 1 and export.companies(c, s | dict(ted=s["ted"] | dict(policy_version="new")))["withheld_by_source_rights"] == 1
