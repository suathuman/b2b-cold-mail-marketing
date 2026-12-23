"""Findings of the ninth independent review (74b5642..53a2e80). Synthetic only."""
import shutil, time, uuid
import psycopg, pytest
from cme.core import backup, operations as ops
from cme.db import ROOT, migrate, params
from cme.discovery import merge
from cme.guardian import senders
from cme.sales import replies
from test_domain_pause import box, health
from test_nineteenth_review import DOMAIN, OWN, line, new, report, resume
from test_sending import send
from test_thirteenth_review import restored
from test_unclear_send import unclear

def at(tmp_path, version):
    n = "cme_test_old_" + uuid.uuid4().hex[:8]; m = tmp_path / ("m" + uuid.uuid4().hex[:4]); m.mkdir()
    for f in (ROOT / "migrations").glob("[0-9]*.sql"):
        if int(f.name[:3]) <= version: shutil.copy(f, m)
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f"CREATE DATABASE {n}")
    migrate(n, m); return n
@pytest.fixture
def older(tmp_path):
    made = []
    def make(version): made.append(at(tmp_path, version)); return made[-1], psycopg.connect(**params("cme_owner", made[-1]), autocommit=True)
    yield make
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c:
        for n in made: c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)")

# 1. the live database does not know yet which pauses wait behind another
def test_a_restore_beside_a_live_database_from_before_the_waiting_pauses_keeps_the_domain_stopped(older, tmp_path):
    n, c = older(40); w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]
    ids = [c.execute("INSERT INTO sender_profiles(workspace_id,name,email,postal_address,jurisdiction,auth_ok,provider_allows_outreach) VALUES (%s,'S',%s,'P 1','CH',true,true) RETURNING id", (w, m)).fetchone()["id"] for m in ("a@firma.invalid", "k@firma.invalid")]
    f, _ = backup.create(n, tmp_path); c.execute("UPDATE sender_profiles SET health='paused', pause_reason='COMPLAINT' WHERE id=%s", (ids[0],)); c.execute("UPDATE sender_profiles SET health='paused', pause_reason='REFUSED_BY_POLICY_5_7' WHERE id=%s", (ids[1],))
    def look(r):
        r.execute("SELECT set_config('app.workspace',%s,false)", (str(w),)); senders.resume(r, w, ids[0], "complaint settled"); return tuple(r.execute("SELECT health, pause_reason FROM sender_profiles WHERE id=%s", (ids[0],)).fetchone().values())
    assert restored(f, n, look) == ("paused", DOMAIN)

# 2. a real refusal beside a rule of one recipient, written in a way the strict pattern does not see
@pytest.mark.parametrize("text", ["550 5.7.133 the group only accepts internal senders\n550 rejected by our filter, status 5.7.1.", "550 5.7.133 group only. Also refused with 5.7.26.", "550 5.7.133 group only\n> 550 5.7.1 rejected by policy", "550 5.7.133 group only, see 5.7.1330"])
def test_any_other_trace_of_a_refusal_keeps_the_domain_stopped(db, owner, ws, text):
    a, b = box(owner, ws, "a@firma.invalid"), box(owner, ws, "b@firma.invalid"); assert send(db, ws, a)[1][0] == "confirmed"; report(db, ws, a, "Undeliverable. " + text)
    assert health(owner, a) == ("paused", OWN) and health(owner, b) == ("paused", DOMAIN)
def test_a_code_at_the_end_of_a_sentence_is_read(): assert replies.blame(set(replies.re.findall(replies.STATUS, "refused, status 5.7.1. Host 15.7.1.4 said so, version 5.7.2.1")), "") == ("5_7", False)

# 3 and 4. old decisions
def test_a_restore_does_not_undo_the_correction_of_old_decisions(older, tmp_path):
    n, c = older(38); w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]; p = line(c, w, ["live"], "objection:price", "dismissed")
    m = tmp_path / "to41"; m.mkdir(); [shutil.copy(f, m) for f in (ROOT / "migrations").glob("[0-9]*.sql") if int(f.name[:3]) <= 41]; migrate(n, m)
    c.execute("INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version,data_mode) VALUES (%s,%s,'objection:price','accepted',1,'synthetic')", (w, p))  # made after 039: it says itself what it is about
    f, _ = backup.create(n, tmp_path); assert restored(f, n, lambda r: [x["m"] for x in r.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s ORDER BY id", (p,))]) == ["live", "synthetic"]
def test_an_old_decision_about_companies_that_did_not_fit_is_never_moved(older):
    n, c = older(38); w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]; p = line(c, w, ["live"], "not_fit:INDUSTRY", "dismissed"); migrate(n)
    assert c.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s", (p,)).fetchone()["m"] == "synthetic"  # which companies had this line when the decision was made is not recorded

# 5. the sentence of a finding that stays open
def test_the_open_finding_counts_assessments_and_names_the_kinds_of_data(db, owner, ws):
    from cme.evolution import diagnose
    from test_diagnosis_by_product import product
    a = product(owner, ws, 12, ["INDUSTRY"]); p = product(owner, ws, 16, ["INDUSTRY"]); k = owner.execute("SELECT company_id FROM opportunities WHERE product_id=%s LIMIT 8", (p,)).fetchall()
    owner.execute("UPDATE companies SET data_mode='live' WHERE id=ANY(%s)", ([r["company_id"] for r in k],))
    with db.scope(ws) as c: diagnose.run(c, ws)
    owner.execute("UPDATE opportunities SET profile='{\"reasons\": []}' WHERE product_id=%s", (a,))
    with db.scope(ws) as c: diagnose.run(c, ws)
    assert owner.execute("SELECT finding FROM improvements WHERE workspace_id=%s AND dedup_key='blocker:INDUSTRY' AND status='open'", (ws,)).fetchone()["finding"] == "INDUSTRY stops 16 of 28 assessments (a company counts once for each product). No product shows a pattern in its test data alone or in its real data alone: that takes at least 10 companies and 30 percent of them"

# 6. long names
def test_long_names_do_not_stop_the_page():
    import random
    r = random.Random(3); words = "international logistics holding management consulting engineering services solutions partners global".split()
    xs = [dict(id=9000 + i, name=f"Neue Muster {x}", country="DE", registry_id=None, domain=None) for i, x in enumerate(("GmbH", "AG"))] + [dict(id=i, name=" ".join(r.sample(words, 6)) + " " + "%08x" % r.getrandbits(32), country="DE", registry_id=None, domain=None) for i in range(1500)]
    t = time.process_time(); found, _ = merge.candidates(xs); assert time.process_time() - t < merge.SECONDS + 2 and any({a["name"], b["name"]} == {"Neue Muster GmbH", "Neue Muster AG"} for a, b, _ in found)

# older than the range
def test_reconcile_reports_what_a_person_settled_meanwhile(db, owner, ws):
    i, p = unclear(db, owner, ws, box(owner, ws, "r@firma.invalid"))
    class Absent(ops.SandboxProvider):
        mode = "sandbox"
        def lookup(self, k): ops.settle_by_person(db, ws, i, True); return "absent"
    assert ops.reconcile(db, ws, Absent())[str(i)] == "confirmed"
def test_not_there_can_be_corrected_to_sent(db, owner, ws):
    x = box(owner, ws, "r@firma.invalid"); i, _ = unclear(db, owner, ws, x); assert ops.settle_by_person(db, ws, i, False) == "not_executed" and ops.settle_by_person(db, ws, i, True) == "confirmed"
    assert owner.execute("SELECT status s FROM messages WHERE id=%s", (x["message"],)).fetchone()["s"] == "sent"
    j = send(db, ws, box(owner, ws, "z@firma.invalid"), ops.SandboxProvider(fail="before"))[0]; owner.execute("UPDATE operations SET state='not_executed' WHERE id=%s", (j,))
    with pytest.raises(Exception): ops.settle_by_person(db, ws, j, True)  # nobody said "not there" about this one

# found by the advisor and left open by the review: the copy from the live database undoes or misses more
def test_a_restore_does_not_bring_back_what_migration_044_took_away(older, tmp_path):
    n, c = older(38); w = c.execute("INSERT INTO workspaces(name) VALUES ('w') RETURNING id").fetchone()["id"]; p = line(c, w, ["live"], "not_fit:INDUSTRY", "dismissed")
    m = tmp_path / "to43"; m.mkdir(); [shutil.copy(f, m) for f in (ROOT / "migrations").glob("[0-9]*.sql") if int(f.name[:3]) <= 43]; migrate(n, m)
    assert c.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s", (p,)).fetchone()["m"] == "live"  # what 042 did
    c.execute("INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version,data_mode) VALUES (%s,%s,'not_fit:INDUSTRY','accepted',1,'live')", (w, p))  # made after 039 by a person who saw the real line
    f, _ = backup.create(n, tmp_path); assert restored(f, n, lambda r: [x["m"] for x in r.execute("SELECT data_mode m FROM feedback_decisions WHERE product_id=%s ORDER BY id", (p,))]) == ["synthetic", "live"]
def test_a_mailbox_stopped_after_the_backup_is_still_stopped_after_the_restore(db, owner, ws, dbname, tmp_path):
    f, _ = backup.create(dbname, tmp_path); a = box(owner, ws, "a@spaeter.invalid"); assert send(db, ws, a)[1][0] == "confirmed"; report(db, ws, a)
    def look(r):
        r.execute("SELECT set_config('app.workspace',%s,false)", (str(ws),)); return (tuple(r.execute("SELECT health, pause_reason FROM sender_profiles WHERE id=%s", (a["sender"],)).fetchone().values()), r.execute("SELECT health h FROM sender_profiles WHERE id=%s", (senders.profile(r, ws, dict(email="neu@spaeter.invalid", name="N", postal_address="P 1", country="CH")),)).fetchone()["h"])
    assert restored(f, dbname, look) == (("paused", OWN), "paused")
def test_one_time_limit_for_the_whole_list(monkeypatch):
    seen = []; monkeypatch.setattr(merge, "match", lambda a, b: seen.append(1) or "separate"); monkeypatch.setattr(merge, "SECONDS", -1)
    assert merge.candidates([dict(id=i, name="Hotel Alpenblick", country="DE", registry_id=None, domain=None) for i in range(600)]) == ([], True) and not seen
    assert "en yeni 500" not in (ROOT / "backend/cme/ui.html").read_text().lower()
