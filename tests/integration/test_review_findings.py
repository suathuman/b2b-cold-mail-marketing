"""One regression test per finding of the adversarial review. The reviewer reproduced each finding against commit 40ba274; these tests were written with the fixes."""
import datetime as dt, threading, time, uuid
import psycopg, pytest
from cme.core import backup, budget, operations as ops, tasks
from cme.db import Database, params
from cme.errors import CmeError
from cme.evolution import experiments as X
from cme.guardian import egress, policy as G
from cme.intelligence import product
from cme.revenue import ledger
from cme.sales import qa, replies
from helpers import POLICY, outreach

def test_01_temp_table_cannot_hijack_definer_function(db, ws):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.unscoped() as c: c.execute("CREATE TEMP TABLE tasks (id int)")
    with db.unscoped() as c:
        for r in c.execute("SELECT proconfig FROM pg_proc WHERE prosecdef AND pronamespace='public'::regnamespace").fetchall(): assert r["proconfig"][0].endswith("pg_temp")

def test_02_one_message_one_send(db, ws):
    p = ops.SandboxProvider("after")
    with db.scope(ws) as c: o = outreach(c, ws); a = ops.prepare(c, ws, o["message"], o["sender"], "a", POLICY)
    assert ops.execute(db, ws, a["id"], p, POLICY)[0] == "outcome_unknown"; p.fail = None
    for k in "bc":
        with db.scope(ws) as c: assert "DUPLICATE_OPERATION" in ops.prepare(c, ws, o["message"], o["sender"], k, POLICY)["reasons"]
    ops.reconcile(db, ws, p)
    with db.scope(ws) as c: assert "MESSAGE_SENT" in ops.prepare(c, ws, o["message"], o["sender"], "d", POLICY)["reasons"]
    assert len(p.sent) == 1

def test_03_reconcile_does_not_overtake_a_slow_send(db, ws):
    class Slow(ops.SandboxProvider):
        def send(self, k, m): self.seen = ops.reconcile(db, ws, self, 0, settle); return super().send(k, m)
    for settle, during in ((900, "outcome_unknown"), (0, "not_executed")):
        with db.scope(ws) as c: o = outreach(c, ws); a = ops.prepare(c, ws, o["message"], o["sender"], str(settle), POLICY)
        p = Slow(); assert ops.execute(db, ws, a["id"], p, POLICY)[0] == "confirmed" and p.seen[str(a["id"])] == during
        with db.scope(ws) as c: assert c.execute("SELECT o.state, m.status FROM operations o JOIN messages m ON m.id=o.message_id WHERE o.id=%s", (a["id"],)).fetchone() == dict(state="confirmed", status="sent")

def test_04_optout_during_prepare_is_not_lost(db, ws, monkeypatch):
    with db.scope(ws) as c: c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',100)", (ws,)); o = outreach(c, ws); ops.prepare(c, ws, o["message"], o["sender"], "x", POLICY, cost=dict(budget="m", amount_minor=1, currency="CHF")); c.execute("UPDATE operations SET state='held'")
    real, err = budget.reserve, []
    monkeypatch.setattr(budget, "reserve", lambda *a: (real(*a), time.sleep(.6))[0])
    def run(f):
        try: f()
        except Exception as e: err.append(e)
    def prep():
        with db.scope(ws) as c: ops.prepare(c, ws, o["message"], o["sender"], "y", POLICY, cost=dict(budget="m", amount_minor=1, currency="CHF"))
    def out():
        time.sleep(.2)
        with db.scope(ws) as c: G.suppress(c, ws, o["hash"], "opt_out")
    t = [threading.Thread(target=run, args=(f,)) for f in (prep, out)]; [x.start() for x in t]; [x.join() for x in t]; assert not err
    with db.scope(ws) as c: assert c.execute("SELECT (SELECT count(*) FROM suppressions) s, (SELECT count(*) FROM operations WHERE state='prepared') p, (SELECT reserved_minor FROM budgets) r").fetchone() == dict(s=1, p=0, r=0)

@pytest.mark.parametrize("t", ["Please don’t email me again.", "Take me off your list.", "Please stop sending me emails.", "do not\ncontact us", "Bitte schreiben Sie mir nicht mehr.", "BENİ LİSTEDEN ÇIKARIN", "Artık mail göndermeyin.", "Ne m'envoyez plus d'e-mails.", "Delete my data.",
    "On Mon, Sam wrote:\n> Hello\n\nPlease unsubscribe me.", "On Mon, Sam wrote:\nHello, do you like it?\nunsubscribe", "un\u200bsubscribe", "Bitte keine Mails mehr", "Listenizden beni silin"])
def test_05_optouts_are_recognised(t): assert replies.classify(t, sent="Hello, do you like it?\nReply unsubscribe to stop.") == "opt_out"
@pytest.mark.parametrize("t,c", [("This is spam, I will report you.", "complaint"), ("Out of office. Also I am not interested, stop.", "negative"), ("Sounds good!\nOn Mon, Sam wrote:\nReply unsubscribe to stop.", "positive"), ("I never complained, call me", "ambiguous"), ("Do you offer an API?", "technical"), ("Can you send me the price?", "pricing"), ("Bana fiyat gönderir misiniz?", "pricing")])
def test_05_other_classes(t, c): assert replies.classify(t, sent="Reply unsubscribe to stop.") == c

FOOTER = "Hello Acme,\nwe read invoices.\nReply unsubscribe to stop."
@pytest.mark.parametrize("t,c", [("Can you take me through a demo?", "meeting"), ("Please don't send the contract yet, call me", "ambiguous"), ("Bir arama yapabilir miyiz?", "ambiguous"), ("Bir hatırlatma gönderin", "ambiguous"), ("Take our team through pricing please", "pricing"),
    ("Can we schedule a call? I never write long mails.", "ambiguous"), ("Bana yazma imkanınız var mı, fiyat nedir?", "pricing"), ("Is it GDPR compliant?", "ambiguous"), ("Do you filter spam invoices?", "ambiguous"), ("Wir bekommen keine E-Mails von Ihnen, Termin?", "ambiguous"),
    ("Sounds good.\n\nFrom: Sam <s@x>\nSent: Monday\nTo: Max\nSubject: Invoices\n\n" + FOOTER, "positive"), ("Klingt gut.\n\nVon: Sam\nGesendet: Montag\nAn: Max\nBetreff: Rechnungen\n\n" + FOOTER, "positive"), ("Unsubscribe me\n\nFrom: Sam <s@x>\nTo: Max\n\n" + FOOTER, "opt_out")])
def test_05_no_false_optout(t, c):
    """A false opt-out loses a customer for good. Unclear wording must go to a person instead."""
    assert replies.classify(t, sent=FOOTER) == c

def rep(c, ws, o, sender, text, **k): return replies.handle(c, ws, {"id": uuid.uuid4().hex, "from": sender, "text": text, "message_id": o["message"]} | k)
def test_06_identity_of_the_writer(db, ws):
    with db.scope(ws) as c:
        o = outreach(c, ws); replies.handle(c, ws, {"id": "1", "from": f"Max <{o['email']}>", "text": "unsubscribe"}); assert c.execute("SELECT 1 FROM suppressions WHERE address_hash=%s", (o["hash"],)).fetchone()
        o = outreach(c, ws); rep(c, ws, o, "alias@example.invalid", "not interested"); assert c.execute("SELECT status FROM messages WHERE id=%s", (o["message"],)).fetchone()["status"] == "stopped"
        o = outreach(c, ws); r = rep(c, ws, o, "mailer-daemon@example.invalid", "failed", headers={"Content-Type": 'multipart/report; report-type="delivery-status"'}); assert r["cls"] == "bounce" and c.execute("SELECT address_status s FROM contacts WHERE id=%s", (o["contact"],)).fetchone()["s"] == "invalid"
        o = outreach(c, ws); ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY); rep(c, ws, o, o["email"], "Hmm."); assert c.execute("SELECT state FROM operations WHERE idempotency_key='k'").fetchone()["state"] == "cancelled"

def test_07_workspace_cannot_touch_global_stop(db, ws, owner):
    G.global_stop(owner, "t")
    with db.scope(ws) as c: assert c.execute("UPDATE stops SET cleared_at=now()").rowcount == 0 and c.execute("SELECT count(*) n FROM stops WHERE scope='global' AND cleared_at IS NULL").fetchone()["n"] == 1
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.scope(ws) as c: c.execute("INSERT INTO stops(scope,reason) VALUES ('global','x')")

def test_08_restore_without_live_database_sends_nothing(db, dbname, ws, tmp_path):
    with db.scope(ws) as c: o = outreach(c, ws); a = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY); tasks.enqueue(c, ws, "x", {}, "k")
    f, _ = backup.create(dbname, tmp_path); t = "cme_test_r" + uuid.uuid4().hex[:8]
    try:
        backup.restore(f, t); r, p = Database(t, 2), ops.SandboxProvider()
        assert ops.execute(r, ws, a["id"], p, POLICY)[0] == "held" and tasks.claim(r, "w") is None
        with r.scope(ws) as c: assert {"MESSAGE_STOPPED", "EMERGENCY_STOP"} <= set(ops.prepare(c, ws, o["message"], o["sender"], "n", POLICY)["reasons"])
        r.close(); assert not p.sent
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {t} WITH (FORCE)")

PASS = product.parse("# Features\n- Not able to read handwriting [tested: x]\n- Reads invoices [tested: y]\n", "s")
BASE = "Hello Acme, we think that this is of use to you and your team. {} Sam. Reply opt-out."
def q(x="", claims=(), **k): return qa.assess("s", BASE.format(x), list(claims), PASS, dict(company="Acme", language="en", authorized_prices=["CHF 200", "EUR 1'500.50"], authorized_references=["Nestle"], sender_name="Sam", product_version=1, current_version=1) | k)["reasons"]
@pytest.mark.parametrize("x", ["EUR 200", "CHF 2.00", "Fr. 9.-", "9 Franken", "CHF 2000", "1500 €", "200 dollars"])
def test_09_wrong_prices(x): assert q(f"It costs {x}.") == ["UNAUTHORIZED_PRICE"]
@pytest.mark.parametrize("x", ["CHF 200", "200 CHF", "Fr. 200.-", "€ 1500.50", "1.500,50 EUR", ""])
def test_09_right_prices(x): assert q(f"It costs {x}.") == []
def test_09_claims_and_references():
    assert q("You save 90 percent.") == ["NUMBER_WITHOUT_EVIDENCE"]
    for t in ("able to read handwriting", "", "Reads"): assert q(claims=[dict(text=t, evidence_id="L2")]) == ["CLAIM_DIFFERS_FROM_EVIDENCE"]
    assert q("Our clients include Nestle and also Kuehne.") == ["UNPROVEN_REFERENCE"] and q("Our clients include Nestle.") == []

def qde(x): return qa.assess("s", f"Guten Tag Acme, wir denken, dass das für Sie und Ihr Team nützlich ist. {x} Sam. Antworten Sie mit abmelden.", [], PASS, dict(company="Acme", language="de", authorized_references=["Nestle"], sender_name="Sam", product_version=1, current_version=1))["reasons"]
def test_09_no_false_blocks():
    for x in ("You can try 30 days free.", ): assert q(x, authorized_prices=[]) == ["NUMBER_WITHOUT_EVIDENCE"]  # an unproven number, not a price
    for x in ("Our clients include Nestle in Switzerland.", "Our clients like Nestle pay CHF 200."): assert q(x) == []
    assert qde("Unsere Kunden wie Nestle sparen Zeit und Geld.") == []
    for x in ("Unsere Kunden wie Nestle und Kuehne sparen Zeit.", "Unsere Kunden wie Kuehne und Nestle sparen Zeit.", "Unsere Kunden sparen Zeit."): assert qde(x) == ["UNPROVEN_REFERENCE"]

def test_10_references_stay_in_the_workspace(db, ws, ws2):
    with db.scope(ws) as c: o = outreach(c, ws); d = c.execute("INSERT INTO deals(workspace_id,name) VALUES (%s,'d') RETURNING id", (ws,)).fetchone()["id"]
    for f in (lambda c: c.execute("INSERT INTO messages(workspace_id,contact_id,product_id,product_version,campaign,subject,body) SELECT %s,%s,id,1,'c','s','b' FROM products", (ws2, o["contact"])), lambda c: ledger.attribute(c, ws2, d, "a", .5)):
        with pytest.raises(psycopg.errors.ForeignKeyViolation), db.scope(ws2) as c: outreach(c, ws2); f(c)

def test_11_missing_safety_data_and_rollback_order(db, ws):
    P = dict(hypothesis="h", metric="m", min_per_arm=1, min_effect=0, maturity_days=0, quality_floor=.9); D = dict(baseline=dict(n=2000, x=60, mix={"all": 1}), challenger=dict(n=2000, x=120, mix={"all": 1}), tuned_on=[], holdout=[], age_days=1)
    for k in ({}, dict(quality=1), dict(safety_violations=0)): assert X.evaluate(P, D | k)["decision"] == "inconclusive"
    full = D | dict(quality=1, safety_violations=0); assert X.evaluate(P, full)["decision"] == "promotion_candidate"
    for k in ("holdout", "tuned_on"): assert X.evaluate(P, {a: b for a, b in full.items() if a != k})["decision"] == "inconclusive"
    assert X.evaluate(P, full | dict(challenger=dict(n=2000, x=120)))["decision"] == "inconclusive"
    with db.scope(ws) as c:
        for v, s in (("9", "active"), ("10", "candidate"), ("11", "candidate")): c.execute("INSERT INTO capability_versions VALUES (%s,'x',%s,%s)", (ws, v, s))
        X.promote(c, ws, "x", "10", "r"); X.promote(c, ws, "x", "11", "r"); X.monitor(c, ws, "x", 0, 1)
        assert c.execute("SELECT version FROM capability_versions WHERE state='active'").fetchone()["version"] == "10"

def test_12_released_reservation_is_not_reused(db, ws):
    with db.scope(ws) as c:
        c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',100)", (ws,)); r = budget.reserve(c, ws, "m", "k", 10, "CHF"); assert budget.reserve(c, ws, "m", "k", 10, "CHF") == r; budget.release(c, r)
        with pytest.raises(CmeError): budget.reserve(c, ws, "m", "k", 10, "CHF")

@pytest.mark.parametrize("ip", ["64:ff9b::a9fe:a9fe", "2002:a9fe:a9fe::1", "2001:0:4136:e378:8000:63bf:3fff:fdd2", "::ffff:0:a9fe:a9fe"])
def test_15_hidden_ipv4_is_denied(ip): assert not egress._public(ip)
