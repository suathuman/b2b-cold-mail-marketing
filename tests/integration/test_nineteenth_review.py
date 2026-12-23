"""Findings of the eighth independent review (e0dece8..88e2b4e). Synthetic only."""
import threading, time, uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import pytest
from cme.core import backup, operations as ops
from cme.guardian import senders
from cme.sales import replies
from helpers import POLICY
from test_domain_pause import box, health
from test_sending import send
from test_thirteenth_review import restored
OWN, DOMAIN = "REFUSED_BY_POLICY_5_7", "DOMAIN_REFUSED_BY_POLICY_5_7"
def new(db, ws, mail, name="N"):
    with db.scope(ws) as c: return dict(sender=senders.profile(c, ws, dict(email=mail, name=name, postal_address="P 1", country="CH")))
def report(db, ws, x, text="Undeliverable. 550 5.7.1 rejected by policy"):
    with db.scope(ws) as c: replies.handle(c, ws, dict(id=uuid.uuid4().hex, message_id=x["message"], text=text, headers={"Content-Type": "multipart/report; report-type=delivery-status"}, **{"from": "mailer-daemon@x.invalid"}))
def pause(db, ws, x, why):
    with db.scope(ws) as c: c.execute("SELECT pg_advisory_xact_lock(%s)", (senders.EFFECT_LOCK,)); return senders.pause(c, ws, x["sender"], why)
def resume(db, ws, x):
    with db.scope(ws) as c: senders.resume(c, ws, x["sender"], "looked at it")

# 1. one mailbox, two reasons to stop: the second one was written nowhere
@pytest.mark.parametrize("prior", ["COMPLAINT", "BOUNCES_2_OF_LAST_50", "RESTORED"])
@pytest.mark.parametrize("hit", ["itself", "kin"])
def test_a_refusal_that_meets_an_older_pause_is_not_lost(db, owner, ws, prior, hit):
    a = box(owner, ws, "a@firma.invalid"); held = a if hit == "itself" else box(owner, ws, "k@firma.invalid"); assert send(db, ws, a)[1][0] == "confirmed"  # "itself": the domain has this one mailbox only
    pause(db, ws, held, prior); report(db, ws, a); assert health(owner, held) == ("paused", prior)
    assert health(owner, new(db, ws, "new@firma.invalid")) == ("paused", DOMAIN) and health(owner, new(db, ws, "new@anders.invalid"))[0] == "ok"
    twin = new(db, ws, held["sender"] and ("a" if hit == "itself" else "k") + "@firma.invalid", "another name"); assert health(owner, twin) == ("paused", prior)  # a second profile of the mailbox knows both reasons
    resume(db, ws, held); assert health(owner, held) == health(owner, twin) == ("paused", OWN if hit == "itself" else DOMAIN)
    resume(db, ws, held); assert health(owner, held)[0] == health(owner, twin)[0] == "ok"
def test_a_complaint_during_another_pause_waits_behind_it(db, owner, ws):
    a = box(owner, ws, "a@firma.invalid"); assert pause(db, ws, a, "BOUNCES_2_OF_LAST_50") and not pause(db, ws, a, "COMPLAINT")
    for again in ("COMPLAINT", "BOUNCES_3_OF_LAST_50", "BOUNCES_2_OF_LAST_50"): pause(db, ws, a, again)  # the same reason, or one more bounce, is no second pause
    assert owner.execute("SELECT reasons r FROM audit WHERE action='sender.pause' AND ref=%s ORDER BY id", (str(a["sender"]),)).fetchall()[1]["r"] == ["COMPLAINT", "BEHIND_ANOTHER_PAUSE"]
    resume(db, ws, a); assert health(owner, a) == ("paused", "COMPLAINT"); resume(db, ws, a); assert health(owner, a)[0] == "ok"
    with pytest.raises(Exception): resume(db, ws, a)
def test_the_domain_and_the_mailbox_itself_are_one_refusal(db, owner, ws):
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); assert send(db, ws, a)[1][0] == send(db, ws, b)[1][0] == "confirmed"
    report(db, ws, a); report(db, ws, b); assert (health(owner, a), health(owner, b)) == (("paused", OWN), ("paused", DOMAIN))
    resume(db, ws, a); resume(db, ws, b); assert health(owner, a)[0] == health(owner, b)[0] == "ok"
def test_the_overview_names_the_pause_that_waits(db, owner, ws):
    a = box(owner, ws, "a@firma.invalid"); pause(db, ws, a, "COMPLAINT"); pause(db, ws, a, OWN)
    with db.scope(ws) as c: assert [(s["pause_reason"], s["also_paused"]) for s in senders.overview(c) if s["id"] == a["sender"]] == [("COMPLAINT", [OWN])]
def test_a_restore_keeps_the_pause_that_waits_and_adds_its_own(db, owner, ws, dbname, tmp_path):
    a = box(owner, ws, "a@firma.invalid"); f, _ = backup.create(dbname, tmp_path); assert send(db, ws, a)[1][0] == "confirmed"; pause(db, ws, a, "COMPLAINT"); report(db, ws, a)
    assert restored(f, dbname, lambda c: tuple(c.execute("SELECT health, pause_reason, also_paused FROM sender_profiles WHERE id=%s", (a["sender"],)).fetchone().values())) == ("paused", "COMPLAINT", [OWN, "RESTORED"])

# 2. the mailbox was free again before the missing answer was written down
def two(db, owner, ws):
    x, y = box(owner, ws, "q@firma.invalid"), box(owner, ws, "q@firma.invalid"); ids, calls, inside, go = [], [], threading.Event(), threading.Event()
    for o in (x, y):
        with db.scope(ws) as c: ids.append(ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)["id"])
    class Down(ops.SandboxProvider):
        def send(self, k, m): calls.append(k); inside.set(); go.wait(20); raise TimeoutError
    def at_the_lock():
        """True as soon as one transaction waits for the lock of the mailbox."""
        end = time.time() + 20; n = lambda: owner.execute("SELECT count(*) n FROM pg_locks l JOIN pg_database d ON d.oid=l.database WHERE d.datname=current_database() AND l.locktype='advisory' AND NOT l.granted").fetchone()["n"]
        while not n() and time.time() < end: time.sleep(.02)
        return n() == 1
    return x, y, ids, calls, inside, go, Down, at_the_lock
unknown = lambda owner, ws: owner.execute("SELECT count(*) n FROM outbox WHERE event_type='communication.unknown' AND workspace_id=%s", (ws,)).fetchone()["n"]
def test_a_send_waiting_at_the_first_gate_is_held(db, owner, ws):
    x, y, ids, calls, inside, go, Down, at_the_lock = two(db, owner, ws)
    with ThreadPoolExecutor(2) as e:
        first = e.submit(ops.execute, db, ws, ids[0], Down(), POLICY); assert inside.wait(20)
        second = e.submit(ops.execute, db, ws, ids[1], Down(), POLICY); assert at_the_lock(); go.set()  # only now the first one gets no answer
        assert first.result() == ("outcome_unknown", ["PROVIDER_RESULT_UNKNOWN"]) and second.result() == ("held", ["SENDER_RESULT_UNKNOWN"]) and len(calls) == 1
    assert unknown(owner, ws) == 1
def test_a_send_waiting_at_the_second_look_does_not_go(db, owner, ws, monkeypatch):
    """The case of the review: the second message has passed the first gate and stands at the lock of the mailbox while the first one is being sent."""
    x, y, ids, calls, inside, go, Down, at_the_lock = two(db, owner, ws); real, seen, count, past = ops.G.check_message, defaultdict(int), threading.Lock(), threading.Event()
    def check(c, w, message, *a):
        with count: seen[message] += 1; n = seen[message]
        if n == 2 and message == x["message"]: assert past.wait(20)  # the first one looks again only when the second one is past its first gate
        if n == 2 and message == y["message"]: past.set(); assert inside.wait(20)  # and the second one lets the first one take the mailbox
        return real(c, w, message, *a)
    monkeypatch.setattr(ops.G, "check_message", check)
    with ThreadPoolExecutor(2) as e:
        first, second = (e.submit(ops.execute, db, ws, i, Down(), POLICY) for i in ids); assert at_the_lock(); go.set()
        assert first.result() == ("outcome_unknown", ["PROVIDER_RESULT_UNKNOWN"]) and second.result() == ("not_executed", ["SENDER_RESULT_UNKNOWN"]) and len(calls) == 1
    assert unknown(owner, ws) == 1

# 3. a sentence about every product that is false for the small ones
def test_a_finding_that_stays_open_says_nothing_false_about_small_products(db, owner, ws):
    from cme.evolution import diagnose
    from test_diagnosis_by_product import product
    a = product(owner, ws, 12, ["INDUSTRY"]); product(owner, ws, 9, ["INDUSTRY"]); product(owner, ws, 9, ["INDUSTRY"])
    with db.scope(ws) as c: diagnose.run(c, ws)
    owner.execute("UPDATE opportunities SET profile='{\"reasons\": []}' WHERE product_id=%s", (a,))
    with db.scope(ws) as c: diagnose.run(c, ws)
    r = owner.execute("SELECT status, finding, measure FROM improvements WHERE workspace_id=%s AND dedup_key='blocker:INDUSTRY'", (ws,)).fetchone()
    assert r["status"] == "open" and r["finding"] == "INDUSTRY stops 18 of 30 assessments (a company counts once for each product). No product shows a pattern in its test data alone or in its real data alone: that takes at least 10 companies and 30 percent of them" and r["measure"]["groups"] == []

# 5 and 6. a database from before migration 039
import json, shutil
import psycopg
from cme.db import ROOT, migrate, params
from cme.intelligence import feedback as F
@pytest.fixture
def old(tmp_path):
    """(name, connection) of a database as it was before migration 039."""
    n = "cme_test_old_" + uuid.uuid4().hex[:8]; m = tmp_path / "m"; m.mkdir()
    for f in (ROOT / "migrations").glob("[0-9]*.sql"):
        if int(f.name[:3]) <= 38: shutil.copy(f, m)
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"CREATE DATABASE {n}")
    try:
        migrate(n, m)
        with psycopg.connect(**params("cme_owner", n), autocommit=True) as c: yield n, c
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)")
def line(c, w, modes, key, decision):
    """A product whose companies are of these kinds, all with this line, and one decision about it."""
    one = lambda q, *a: c.execute(q, a).fetchone()["id"]; kind, what = key.split(":"); p = one("INSERT INTO products(workspace_id,name) VALUES (%s,%s) RETURNING id", w, uuid.uuid4().hex)
    c.execute("INSERT INTO product_versions(product_id,workspace_id,version,source_text,source_label) VALUES (%s,%s,1,'x','x')", (p, w))
    for m in modes:
        k = one("INSERT INTO companies(workspace_id,country,name,data_mode) VALUES (%s,'DE',%s,%s) RETURNING id", w, uuid.uuid4().hex, m)
        o = one("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,%s,%s) RETURNING id", w, p, k, "not_fit" if kind == "not_fit" else "x", json.dumps(dict(reasons=[what] if kind == "not_fit" else [])))
        if kind == "objection": c.execute("INSERT INTO objections(workspace_id,opportunity_id,product_version,reason) VALUES (%s,%s,1,%s)", (w, o, what))
    c.execute("INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version) VALUES (%s,%s,%s,%s,1)", (w, p, key, decision)); return p
def test_a_decision_from_before_the_kinds_stays_with_the_real_data_it_was_about(old):
    n, c = old; w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]
    cases = [(["live"], "objection:price", "live"), (["live", "live"], "not_fit:INDUSTRY", "synthetic"), (["synthetic"], "objection:price", "synthetic"), (["live", "synthetic"], "objection:price", "synthetic"), (["live", "synthetic"], "not_fit:INDUSTRY", "synthetic"), (["live"], "not_fit:OTHER", "synthetic")]
    ps = [line(c, w, modes, key, "dismissed") for modes, key, _ in cases]; migrate(n)
    assert [c.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s", (p,)).fetchone()["m"] for p in ps] == [x[2] for x in cases]
    assert [(i["mode"], i["key"], i["status"]) for i in F.show(c, ps[0])["items"]] == [("live", "objection:price", "dismissed")] and sorted((i["mode"], i["status"]) for i in F.show(c, ps[3])["items"]) == [("live", "open"), ("synthetic", "dismissed")]
    later = line(c, w, ["live"], "objection:price", "done"); c.execute("UPDATE feedback_decisions SET data_mode='synthetic' WHERE product_id=%s", (later,))  # made after 039, so it says itself what it is about
    c.execute("DELETE FROM schema_migrations WHERE version=42"); migrate(n); assert c.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s", (later,)).fetchone()["m"] == "synthetic"
def test_a_restore_beside_a_live_database_from_before_the_kinds_keeps_later_feedback(old, tmp_path):
    n, c = old; w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]; p = line(c, w, ["live"], "objection:price", "done"); f, _ = backup.create(n, tmp_path)
    o = c.execute("SELECT id FROM opportunities WHERE product_id=%s", (p,)).fetchone()["id"]; c.execute("INSERT INTO objections(workspace_id,opportunity_id,product_version,reason) VALUES (%s,%s,1,'security')", (w, o)); c.execute("INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version) VALUES (%s,%s,'objection:security','accepted',1)", (w, p))
    assert restored(f, n, lambda r: (sorted((x["reason"], x["data_mode"]) for x in r.execute("SELECT reason, data_mode FROM objections")), sorted((x["key"], x["decision"]) for x in r.execute("SELECT key, decision FROM feedback_decisions")))) == ([("price", "live"), ("security", "live")], [("objection:price", "done"), ("objection:security", "accepted")])

# 4. a rule of one recipient is not a refusal of the domain
@pytest.mark.parametrize("code", sorted(replies.RECIPIENT_RULE))
def test_a_rule_of_one_recipient_stops_the_mailbox_and_not_the_domain(db, owner, ws, code):
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); assert send(db, ws, a)[1][0] == "confirmed"; report(db, ws, a, f"Undeliverable. 550 {code} the recipient only accepts senders of its own organisation")
    assert health(owner, a) == ("paused", "REFUSED_BY_POLICY_" + code.replace(".", "_")) and health(owner, b)[0] == "ok" and health(owner, new(db, ws, "new@firma.invalid"))[0] == "ok"
    resume(db, ws, a); assert health(owner, a)[0] == "ok"
@pytest.mark.parametrize("text", ["550 5.7.1 you are not allowed to post to this list", "550 5.7.133 the group only accepts internal senders; 550 5.7.1 rejected by policy", "550 5.7.26 unauthenticated mail"])
def test_every_other_refusal_for_policy_still_stops_the_domain(db, owner, ws, text):
    """Also a text that reads like a rule of one list: the words of a report decide nothing, only the exact code."""
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); assert send(db, ws, a)[1][0] == "confirmed"; report(db, ws, a, "Undeliverable. " + text)
    assert health(owner, a) == ("paused", OWN) and health(owner, b) == ("paused", DOMAIN)
def test_the_page_names_every_rule_of_one_recipient():
    from cme.db import ROOT
    page = (ROOT / "backend/cme/ui.html").read_text(); assert all("REFUSED_BY_POLICY_" + c.replace(".", "_") + ":" in page for c in replies.RECIPIENT_RULE)

# suspected by the review, repeated here: the person of a send without an answer is deleted, and the list no longer says where to look
from cme.guardian import contacts
from cme.sales import today
from service import client
from test_sales_loop import svc
from test_unclear_send import unclear
def deleted(db, owner, ws):
    x = box(owner, ws, "d@firma.invalid"); i, _ = unclear(db, owner, ws, x); mail = owner.execute("SELECT email e FROM contacts WHERE id=%s", (x["contact"],)).fetchone()["e"]
    with db.scope(ws) as c: contacts.delete_person(c, ws, mail)
    return i
def test_a_send_without_an_answer_names_its_mailbox_when_the_person_is_gone(db, owner, ws):
    deleted(db, owner, ws); unclear(db, owner, ws, box(owner, ws, "e@firma.invalid"), 5)
    with db.scope(ws) as c: t = next(r for r in today.todo(c) if r["what"] == "unknown")
    assert t["names"] == ["alıcısı silindi (gönderen kutu: d@firma.invalid)", "Synthetic Co (gönderen kutu: e@firma.invalid)"] and (today.datetime.now(today.timezone.utc) - t["at"]).total_seconds() > 19 * 60
def test_the_page_gets_the_mailbox_and_the_time_of_such_a_send(svc, dbname, owner, db):
    n = uuid.uuid4().hex; a = client(svc, dbname, ("read",), n); ws = owner.execute("SELECT id FROM workspaces WHERE name=%s", (n,)).fetchone()["id"]; i = deleted(db, owner, ws)
    r = next(o for o in a.get("/v1/operations").json()["operations"] if o["id"] == str(i)); assert r["unclear"] and r["message_id"] is None and r["recipient"] is None and r["sender_email"] == "d@firma.invalid" and r["dispatched_at"]
    page = (ROOT / "backend/cme/ui.html").read_text(); assert "alıcısı sonradan silinen bir mesaj" in page and "r.dispatched_at" in page
