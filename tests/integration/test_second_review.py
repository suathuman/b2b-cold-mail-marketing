"""Regression tests for the second independent review (N1-N11)."""
import datetime as dt, uuid
import psycopg, pytest
from cme.core import backup, budget, events, operations as ops
from cme.db import params
from cme.discovery import export, sources
from cme.errors import CmeError
from cme.evolution import diagnose, experiments as X
from cme.intelligence import product, signals
from cme.sales import qa, replies
from cme.guardian import policy as G
from helpers import POLICY, outreach
from test_review_findings import PASS, rep
K = lambda: uuid.uuid4().hex

@pytest.mark.parametrize("text", ["Hmm.", "Can we have a call?", "Please check info@x.invalid on your list."])
def test_n1_answer_holds_the_contact_until_released(db, ws, text):
    with db.scope(ws) as c:
        o = outreach(c, ws); ops.prepare(c, ws, o["message"], o["sender"], K(), POLICY); rep(c, ws, o, "colleague@example.invalid", text)
        p = ops.prepare(c, ws, o["message"], o["sender"], K(), POLICY); assert (p["state"], p["reasons"]) == ("held", ["REPLY_NEEDS_PERSON"])
        replies.release(c, ws, o["contact"]); assert ops.prepare(c, ws, o["message"], o["sender"], K(), POLICY)["state"] == "prepared"
        with pytest.raises(CmeError): replies.release(c, ws, o["contact"])

HARMLESS = ["How do you delete our data after the contract ends?", "Can it stop the emails from piling up?", "Is there an unsubscribe management feature?", "Don't email me the PDF, send a link instead.", "We don't email. Please call us.", "Schreiben Sie uns nicht erst nächstes Jahr, sondern jetzt!", "Bitte keine Mails mit Anhang, schicken Sie einen Link.", "Kann man sich beim Tool automatisch abmelden?", "Listeden silinen faturalar geri getirilebilir mi?", "Verilerimi silmeden aktarabilir misiniz?", "Bize arama, filtreleme lazım. Demo?", "Our lawyer wants to read the contract before we sign.", "Wir nutzen ein Beschwerdemanagement, geht das?", "Şikayet yönetimi modülü var mı?", "Une réclamation client peut-elle être suivie dans l'outil ?", "Endişeye gerek yok, yarın arayın.", "No interest charges, right? Sounds good.", "Pas intéressé par la formation, mais par le logiciel oui."]
@pytest.mark.parametrize("t", HARMLESS)
def test_n2_harmless_text_never_suppresses(t): assert replies.classify(t) not in ("opt_out", "complaint", "negative")
CLEAR = ["PLEASE UNSUBSCRIBE ME\nAyşe", "I am not interested.\nAyşe Yılmaz", "UNSUBSCRIBE us. Barış", "STOP", "We'd like to be removed from your list.", "Please remove info@acme.ch from your list.", "I no longer wish to receive these.", "Do not call again.", "Bitte entfernen Sie mich aus Ihrem Verteiler.", "Hören Sie auf, mir zu schreiben.", "Ich widerspreche der Nutzung meiner Daten zu Werbezwecken.", "Mail listenizden çıkmak istiyorum.", "E-posta göndermeyi bırakın.", "Bana ulaşmayın.", "Je ne souhaite plus recevoir vos e-mails.", "Arrêtez de m'envoyer des mails.", "Merci de me retirer de votre liste.", "Non merci."]
@pytest.mark.parametrize("t", CLEAR)
def test_n3_clear_refusal_suppresses(t): assert replies.classify(t) in ("opt_out", "negative", "complaint")
def test_n3_our_own_footer():
    assert replies.classify("Sounds good.\n\nOn Mon, Sam wrote:\nHello\nUnsubscribe: here", sent="Hello\nUnsubscribe: here") == "positive"
    assert replies.classify("Sounds good.\n\nOn Mon, Sam wrote:\nHello\nUnsubscribe") == "ambiguous"  # author of the last line unknown

def test_n4_late_timeout_reopens_and_books_the_cost(db, ws):
    class LateTimeout(ops.SandboxProvider):
        def send(self, k, m): assert ops.reconcile(db, ws, self, 0, 0)[str(a["id"])] == "not_executed"; super().send(k, m); raise TimeoutError
    with db.scope(ws) as c: c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',100)", (ws,)); o = outreach(c, ws); a = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY, cost=dict(budget="m", amount_minor=40, currency="CHF"))
    p = LateTimeout(); assert ops.execute(db, ws, a["id"], p, POLICY)[0] == "outcome_unknown"
    with db.scope(ws) as c: assert "DUPLICATE_OPERATION" in ops.prepare(c, ws, o["message"], o["sender"], "k2", POLICY)["reasons"]
    ops.reconcile(db, ws, p)
    with db.scope(ws) as c: assert c.execute("SELECT o.state, b.spent_minor s, b.reserved_minor r FROM operations o, budgets b WHERE o.id=%s", (a["id"],)).fetchone() == dict(state="confirmed", s=40, r=0)

def test_n5_restore_takes_over_unknowns_money_and_stops(db, dbname, ws, tmp_path):
    cost = dict(budget="m", amount_minor=40, currency="CHF")
    with db.scope(ws) as c:
        c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',200)", (ws,)); os_ = [outreach(c, ws) for _ in range(3)]; ids = [ops.prepare(c, ws, o["message"], o["sender"], f"k{i}", POLICY, cost=cost)["id"] for i, o in enumerate(os_)]
    f, _ = backup.create(dbname, tmp_path); ops.execute(db, ws, ids[0], ops.SandboxProvider(), POLICY); ops.execute(db, ws, ids[1], ops.SandboxProvider("after"), POLICY)
    with db.scope(ws) as c: G.set_stop(c, ws, "workspace", "after backup")
    t = "cme_test_r" + uuid.uuid4().hex[:8]
    try:
        backup.restore(f, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c:
            assert [c.execute("SELECT state FROM operations WHERE id=%s", (i,)).fetchone()["state"] for i in ids] == ["confirmed", "outcome_unknown", "held"] or c.execute("SELECT state FROM operations WHERE id=%s", (ids[2],)).fetchone()["state"] == "cancelled"
            assert c.execute("SELECT spent_minor s, reserved_minor r FROM budgets WHERE workspace_id=%s", (ws,)).fetchone() == dict(s=40, r=40)
            assert c.execute("SELECT count(*) n FROM stops WHERE cleared_at IS NULL AND workspace_id=%s", (ws,)).fetchone()["n"] == 1
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {t} WITH (FORCE)")

def q(x): return qa.assess("s", f"Hello Acme, we think that this is of use to you and your team. {x} Sam. Reply opt-out.", [], PASS, dict(company="Acme", language="en", authorized_prices=["CHF 200"], authorized_references=["Nestle"], sender_name="Sam", product_version=1, current_version=1))["reasons"]
@pytest.mark.parametrize("x", ["CHF 200k", "CHF 200 000", "CHF 200 million", "CHF 200-900", "CHF 200 to 900", "99.- CHF", "CHF: 99"])
def test_n6_price_variants(x): assert q(f"It costs {x} per year.") == ["UNAUTHORIZED_PRICE"]
@pytest.mark.parametrize("x", ["Zu unseren Kunden gehört Kuehne.", "Kuehne is one of our clients, like Nestle.", "Our valued clients include Kuehne."])
def test_n6_references(x): assert q(x) == ["UNPROVEN_REFERENCE"]
def test_n6_german_list(): assert qa.bad_reference("Unsere Kunden wie Nestle sowie die Kuehne AG", ["Nestle"], [], "de") and not qa.bad_reference("Unsere Kunden wie Nestle sparen Zeit", ["Nestle"], [], "de")
def test_n6_recipient_is_fixed(db, ws):
    with pytest.raises(psycopg.errors.RaiseException), db.scope(ws) as c: a, b = outreach(c, ws), outreach(c, ws); c.execute("UPDATE messages SET contact_id=%s WHERE id=%s", (b["contact"], a["message"]))

def test_n8_export_follows_the_present_status(db, ws):
    from cme.discovery import adapters
    s = sources.load(); now = dt.datetime.now(dt.timezone.utc)
    with db.scope(ws) as c:
        adapters.store(c, ws, s["ted"], [adapters.Record(source_id="ted", source_record_id="1", name="Synthetic", country="DE", kind="tender", title="t", locator="l")], now, "synthetic")
        assert [x["data_mode"] for x in export.companies(c, s)["companies"]] == ["synthetic"]
        assert export.companies(c, s | dict(ted=s["ted"] | dict(status="blocked"))) == dict(companies=[], withheld_by_source_rights=1)

def test_n9_signals():
    assert product.parse("# Signals\n- accountant, ,\n", "s")["signals"] == ["accountant"]
    now = dt.datetime.now(dt.timezone.utc); old = now - dt.timedelta(days=1); e = lambda f, u, at, **k: dict(field=f, value="accountant", source_locator=u, independence_group="lever", observed_at=at, event_at=k.get("ev"))
    j = e("job", "https://jobs.lever.co/a/1", old); f = lambda *r: signals.fuse(signals.from_evidence(r, ["accountant"]), dict(job=.5, tender=1.0), now)
    assert len(f(j, e("job_snapshot", "https://jobs.lever.co/b", now))["active"]) == 1 and f(j, e("job_snapshot", "https://jobs.lever.co/a", now))["ended"]
    assert f(e("tender", "t", old, ev=now - dt.timedelta(days=2000)))["active"] == []

def test_n10_no_version_left_is_reported(db, ws):
    with db.scope(ws) as c:
        c.execute("INSERT INTO capability_versions VALUES (%s,'x','1','active')", (ws,)); assert X.monitor(c, ws, "x", 0, 1) == "stopped_no_earlier_version"
        assert c.execute("SELECT count(*) n FROM audit WHERE action='capability.none_active'").fetchone()["n"] == 1

def test_n11_broken_diagnosis_does_not_block_events(db, ws, monkeypatch):
    monkeypatch.setattr(diagnose, "run", lambda c, w: c.execute("SELECT 1/0"))
    with db.scope(ws) as c: events.emit(c, ws, "task.completed", "a", {"capability": "opportunity.evaluate"}); events.emit(c, ws, "other", "b")
    assert events.dispatch(db, ws) == 2
