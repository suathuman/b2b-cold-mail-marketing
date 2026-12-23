"""Regression tests for the fresh review of the send core (H1-H3, M2-M7, L1-L2). Synthetic data."""
import threading, time, uuid
import psycopg, pytest
from cme.core import backup, budget, events, operations as ops
from cme.db import Database, params
from cme.guardian import contacts, policy as G
from cme.sales import replies
from helpers import POLICY, outreach

def ready(db, ws, cost=None, **k):
    with db.scope(ws) as c: o = outreach(c, ws, country="US", **k); return o, ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY, cost=cost)["id"]
def one(db, ws, q, *a):
    with db.scope(ws) as c: return c.execute(q, a).fetchone()
def state(db, ws, i): return one(db, ws, "SELECT state FROM operations WHERE id=%s", i)["state"]

@pytest.mark.parametrize("what", ["stop", "opt_out", "product"])
def test_h1_nothing_leaves_after_a_stop_that_came_after_the_dispatch(db, ws, what, monkeypatch):
    o, i = ready(db, ws); p = ops.SandboxProvider(); real = ops.envelope; done = []
    def act():
        with db.scope(ws) as c:
            if what == "stop": G.set_stop(c, ws, "workspace", "test")
            elif what == "opt_out": G.suppress(c, ws, o["hash"], "opt_out")
            else: c.execute("UPDATE products SET current_version=current_version+1 WHERE id=(SELECT product_id FROM messages WHERE id=%s)", (o["message"],))
    scope = db.scope; n = []
    def spy(w, own=False):  # the second transaction of execute() starts: everything before it is committed
        n.append(1)
        if len(n) == 2 and not done: done.append(1); act()
        return scope(w, own)
    monkeypatch.setattr(db, "scope", spy); r = ops.execute(db, ws, i, p, POLICY)
    assert done and r[0] == "not_executed" and p.sent == {} and state(db, ws, i) == "not_executed"

def test_h1_a_stop_waits_for_the_running_send_and_then_holds(db, ws):
    _, i = ready(db, ws); t = {}
    class Slow(ops.SandboxProvider):
        def send(self, k, m): s.start(); time.sleep(.5); t["sent"] = time.time(); return super().send(k, m)
    def stop():
        with db.scope(ws) as c: G.set_stop(c, ws, "workspace", "test")
        t["stopped"] = time.time()
    s = threading.Thread(target=stop); assert ops.execute(db, ws, i, Slow(), POLICY)[0] == "confirmed"; s.join(); assert t["stopped"] > t["sent"]

def test_h1_worker_that_slept_too_long_does_not_send(db, ws, monkeypatch):
    _, i = ready(db, ws); p = ops.SandboxProvider(); scope = db.scope; n = []
    def spy(w, own=False):
        n.append(1)
        if len(n) == 2:
            with scope(ws) as c: c.execute("UPDATE operations SET dispatched_at=dispatched_at-interval '10 minutes' WHERE id=%s", (i,))
        return scope(w, own)
    monkeypatch.setattr(db, "scope", spy); assert ops.execute(db, ws, i, p, POLICY) == ("not_executed", ["NOT_SENT_IN_TIME"]) and p.sent == {}

def test_m7_provider_gets_exactly_what_was_approved(db, ws):
    o, i = ready(db, ws); pol = POLICY | dict(approval_required=True); got = []
    class P(ops.SandboxProvider):
        def send(self, k, m): got.append(m); return super().send(k, m)
    with db.scope(ws) as c: m = c.execute("SELECT * FROM messages WHERE id=%s", (o["message"],)).fetchone(); ops.approve(c, ws, i, G.content_hash(m["subject"], m["body"], m["claims"]))
    with db.scope(ws) as c: c.execute("UPDATE contacts SET email='someone.else@example.invalid' WHERE address_hash=%s", (o["hash"],))
    with pytest.raises(Exception, match="no valid approval"): ops.execute(db, ws, i, P(), pol)
    with db.scope(ws) as c: c.execute("UPDATE contacts SET email=%s WHERE address_hash=%s", (o["email"], o["hash"]))
    assert ops.execute(db, ws, i, P(), pol)[0] == "confirmed" and got[0]["recipient"] == o["email"] and {"sender", "subject", "body"} <= set(got[0])

def test_m2_reopened_operation_holds_its_money_and_a_surprise_blocks_the_budget(db, ws, owner):
    owner.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',100)", (ws,)); cost = dict(budget="m", amount_minor=100, currency="CHF")
    class Late(ops.SandboxProvider):
        def __init__(self, extra=None): super().__init__(); self.extra = extra
        def send(self, k, m):
            ops.reconcile(db, ws, self, 0, 0)  # closed as absent while the request is running; its money is free again
            if self.extra: self.extra()
            self.sent[k] = 1; raise TimeoutError
    b = lambda: one(db, ws, "SELECT spent_minor s, reserved_minor r, blocked_reason x FROM budgets WHERE name='m'")
    _, i = ready(db, ws, cost); p = Late(); ops.execute(db, ws, i, p, POLICY); assert (b()["s"], b()["r"], b()["x"]) == (0, 100, None)
    ops.reconcile(db, ws, p, 0, 0); assert (b()["s"], b()["r"]) == (100, 0); owner.execute("UPDATE budgets SET limit_minor=200 WHERE workspace_id=%s", (ws,))
    _, j = ready(db, ws, cost); k = []
    q = Late(lambda: k.append(ready(db, ws, cost)[1])); ops.execute(db, ws, j, q, POLICY); assert state(db, ws, k[0]) == "prepared" and b()["x"] == "COST_ABOVE_LIMIT"
    owner.execute("UPDATE budgets SET limit_minor=900 WHERE workspace_id=%s", (ws,)); assert state(db, ws, ready(db, ws, cost)[1]) == "held"  # until a person has looked

def test_m3_events_wait_for_an_opt_out_in_progress(db, ws, dbname):
    """Both change the same messages. With one common first lock they cannot block each other in a circle."""
    o, _ = ready(db, ws)
    with db.scope(ws) as c: events.emit(c, ws, "product.version.changed", c.execute("SELECT product_id p FROM messages WHERE id=%s", (o["message"],)).fetchone()["p"], {"version": 99})
    t = threading.Thread(target=lambda: events.dispatch(db, ws))
    with db.scope(ws) as c: c.execute("SELECT pg_advisory_xact_lock(7001)"); t.start(); t.join(.5); assert t.is_alive()
    t.join(5); assert not t.is_alive() and one(db, ws, "SELECT qa_status q FROM messages WHERE id=%s", o["message"])["q"] == "invalidated"

def test_m4_opt_out_from_an_unknown_address_goes_to_a_person(db, ws):
    o, _ = ready(db, ws); say = lambda frm, **k: replies.handle(c, ws, {"id": uuid.uuid4().hex, "from": frm, "text": "unsubscribe"} | k)
    with db.scope(ws) as c: assert say("alias@elsewhere.invalid")["action"] == "review" and say(o["email"])["action"] == "suppressed" and c.execute("SELECT count(*) n FROM suppressions").fetchone()["n"] == 2

def test_m5_a_lost_or_foreign_key_is_an_error(dbname, tmp_path, monkeypatch):
    G._key.cache_clear(); k = tmp_path / "hash.key"; monkeypatch.setattr(G, "KEY", k)  # never the real file
    try:
        with pytest.raises(RuntimeError, match="missing"): G.address_hash("a@b.invalid")
        assert not k.exists(); G.make_key(); assert len(k.read_bytes()) == 32 and list(tmp_path.iterdir()) == [k]
        with psycopg.connect(**params("cme_owner", dbname)) as c, pytest.raises(RuntimeError, match="does not belong"): G.check_key(c)
        G._key.cache_clear(); k.write_bytes(b"short")
        with pytest.raises(RuntimeError, match="damaged"): G.address_hash("a@b.invalid")
    finally: G._key.cache_clear()

def test_m6_restore_keeps_a_paused_sender_paused_and_holds_tasks(db, ws, dbname, tmp_path):
    from cme.core import tasks
    o, _ = ready(db, ws)
    with db.scope(ws) as c: t = tasks.enqueue(c, ws, "sim", {}, uuid.uuid4().hex)
    f, _ = backup.create(dbname, tmp_path); names = ["cme_restored_" + uuid.uuid4().hex[:8] for _ in range(2)]
    with db.scope(ws) as c: c.execute("UPDATE sender_profiles SET health='paused', auth_ok=false WHERE id=%s", (o["sender"],))
    try:
        for n, live in zip(names, (dbname, None)):
            backup.restore(f, n, live)
            with psycopg.connect(**params("cme_owner", n)) as c:
                assert c.execute("SELECT status s FROM tasks WHERE id=%s", (t,)).fetchone()["s"] == "cancelled" and ("WITHOUT" in c.execute("SELECT reason r FROM stops WHERE scope='global' AND cleared_at IS NULL ORDER BY id DESC").fetchone()["r"]) == (live is None)
                if live: assert c.execute("SELECT health h, auth_ok a FROM sender_profiles WHERE id=%s", (o["sender"],)).fetchone() == dict(h="paused", a=False)
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: [c.execute(f"DROP DATABASE IF EXISTS {n} WITH (FORCE)") for n in names]

def test_l2_one_failing_question_does_not_stop_the_others(db, ws):
    ids = [ready(db, ws)[1] for _ in range(2)]
    class P(ops.SandboxProvider):
        def send(self, k, m): self.sent[k] = 1; raise TimeoutError
        def lookup(self, k):
            if k == self.bad: raise ConnectionError
            return super().lookup(k)
    with db.scope(ws) as c: c.execute("UPDATE sender_profiles SET email=id::text||'@example.invalid'")  # two mailboxes: one would wait for its unclear send
    p = P(); [ops.execute(db, ws, i, p, POLICY) for i in ids]; p.bad = list(p.sent)[0]; r = ops.reconcile(db, ws, p, 0, 0); assert [r[str(i)] for i in ids] == ["outcome_unknown", "confirmed"]

def test_n1_deleting_a_person_waits_for_the_running_task(db, ws):
    from cme import capabilities as K, worker
    from cme.core import tasks
    m = f"{uuid.uuid4().hex}@example.invalid"; err = []; go = threading.Event()
    def cap(ctx):
        def save(c): go.set(); time.sleep(.3); c.execute("SELECT pg_advisory_xact_lock(7001)")
        return {}, save
    K.REG["sim"] = K.Capability("sim", "1", "x", (), (), cap)
    try:
        with db.scope(ws) as c: tasks.enqueue(c, ws, "sim", dict(recipient=dict(email=m)), uuid.uuid4().hex)
        def rm():
            go.wait(5)
            try:
                with db.scope(ws) as c: contacts.delete_person(c, ws, m)
            except Exception as e: err.append(type(e).__name__)
        t = threading.Thread(target=rm); t.start(); worker.run_one(db, "w"); t.join()
        assert go.is_set() and err == [] and one(db, ws, "SELECT count(*) n FROM suppressions WHERE kind='deleted'")["n"] == 1 and m not in str(one(db, ws, "SELECT input FROM tasks WHERE capability='sim'"))
    finally: K.REG.pop("sim", None)

def test_n2_only_the_whole_address_is_removed(db, ws):
    from cme.core import tasks
    a = f"a{uuid.uuid4().hex[:6]}@x.invalid"; near = ["ann" + a, "b." + a, a + ".example", a[:-7] + "-y.invalid"]
    with db.scope(ws) as c:
        ids = [tasks.enqueue(c, ws, "sim", dict(recipient=dict(email=x), text=f"to <{x}>, hello"), uuid.uuid4().hex) for x in (a.upper(), *near)]; r = contacts.delete_person(c, ws, a)
        got = [c.execute("SELECT input i FROM tasks WHERE id=%s", (i,)).fetchone()["i"] for i in ids]
    assert r["task_records"] == 1 and got[0] == dict(deleted=True) and [g["recipient"]["email"] for g in got[1:]] == near

def test_n3_old_database_does_not_accept_a_new_key(db, ws, dbname, tmp_path, monkeypatch):
    with db.scope(ws) as c: o = outreach(c, ws)
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        c.execute("DELETE FROM contacts WHERE workspace_id<>%s", (ws,))  # other tests leave invented hashes; rolled back below
        G.prove_key(c); G._key.cache_clear(); monkeypatch.setattr(G, "KEY", tmp_path / "hash.key")
        try:
            with pytest.raises(RuntimeError, match="missing"): G.prove_key(c)
            assert not G.KEY.exists(); G.KEY.write_bytes(b"x" * 32)
            with pytest.raises(RuntimeError, match="does not belong"): G.prove_key(c)
            c.execute("DELETE FROM contacts"); c.execute("INSERT INTO suppressions(workspace_id,address_hash,kind) VALUES (%s,'h','opt_out')", (ws,))
            with pytest.raises(RuntimeError, match="confirm-key"): G.prove_key(c)
            G.prove_key(c, confirm=True); c.rollback()
        finally: G._key.cache_clear()

def test_n4_a_message_past_its_deadline_does_not_leave(db, ws, monkeypatch):
    monkeypatch.setattr(ops, "SEND_LIMIT", .1); _, i = ready(db, ws)
    class Hangs(ops.SandboxProvider):
        def send(self, k, m): time.sleep(.3); return super().send(k, m)
    p = Hangs(); assert ops.execute(db, ws, i, p, POLICY) == ("not_executed", ["NOT_SENT_IN_TIME"]) and p.sent == {}

def test_n5_a_stop_gets_through_when_the_pool_is_full(dbname, ws):
    d = Database(dbname, 1)
    with d.scope(ws):
        with d.scope(ws, own=True) as c: G.set_stop(c, ws, "workspace", "test")
    d.close()

def test_n6_suspected_double_send_costs_twice(db, ws, owner):
    owner.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',500)", (ws,)); cost = dict(budget="m", amount_minor=100, currency="CHF"); o, i = ready(db, ws, cost)
    class Late(ops.SandboxProvider):
        def send(self, k, m):
            ops.reconcile(db, ws, self, 0, 0)
            with db.scope(ws) as c: j = ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY, cost=cost)["id"]
            assert ops.execute(db, ws, j, ops.SandboxProvider(), POLICY)[0] == "confirmed"; raise TimeoutError
    ops.execute(db, ws, i, Late(), POLICY); assert one(db, ws, "SELECT spent_minor s, reserved_minor r FROM budgets") == dict(s=200, r=0)

def test_deletion_finds_the_address_anywhere_in_a_text(db, ws):
    from cme.core import tasks
    a = f"a{uuid.uuid4().hex[:6]}@x.invalid"; texts = [f"hello\n{a}\nbye", f"\t{a}", f"{a}.", f"\"{a}\"", f"mailto:{a}?x=1", f"ä {a.upper()}"]
    with db.scope(ws) as c:
        ids = [tasks.enqueue(c, ws, "sim", dict(text=t, deep=[dict(x=t)]), uuid.uuid4().hex) for t in texts]; r = contacts.delete_person(c, ws, a)
        left = [t for t, i in zip(texts, ids) if a in str(c.execute("SELECT input i FROM tasks WHERE id=%s", (i,)).fetchone()["i"]).lower()]
    assert left == [] and r["task_records"] == len(texts)

@pytest.mark.parametrize("t", ["{'email': 'A@x.ch'}", "see...a@x.ch", "-a@x.ch-", "+a@x.ch", "_a@x.ch_", "hi\\na@x.ch", "%3Ca@x.ch%3E", "a%40x.ch", "a＠x.ch", "mailto:a@x.ch?s=1", "http://h/?to=a@x.ch", "'a@x.ch'.", "*a@x.ch*"])
def test_scrubber_finds(t): out = contacts.scrubber(["a@x.ch"])(t); assert "[deleted]" in out and "x.ch" not in out.lower(), out
@pytest.mark.parametrize("t", ["anna@x.ch", "b.a@x.ch", "bob&a@x.ch", "o'a@y.ch", "a@x.ch.example", "a@x-y.ch", "b+a@x.ch", "b_a@x.ch", "xa@x.ch"])
def test_scrubber_leaves_others(t): assert contacts.scrubber(["a@x.ch"])(t) == t
def test_scrubber_keeps_all_values(): assert contacts.scrubber(["a@x.ch"])({"a@x.ch": 1, "A@x.ch": 2, "n": [3, None]}) == {"[deleted]": 1, "[deleted] 2": 2, "n": [3, None]}

def test_service_provider_keeps_its_deadline(db, ws, owner, monkeypatch):
    """A blocked receipt table: the send ends in time, and nothing is written after a stop."""
    monkeypatch.setattr(ops, "SEND_LIMIT", .4); _, i = ready(db, ws); own = psycopg.connect(**params("cme_owner", db.dbname))
    own.execute("LOCK TABLE sandbox_receipts IN ACCESS EXCLUSIVE MODE"); t = threading.Timer(1.5, own.rollback); t.start(); t0 = time.time()
    st = ops.execute(db, ws, i, ops.DurableSandbox(db, ws), POLICY)[0]; assert time.time() - t0 < 1.4 and st == "outcome_unknown"; t.join(); own.close(); time.sleep(.3)
    assert one(db, ws, "SELECT count(*) n FROM sandbox_receipts")["n"] == 0

def test_a_slow_save_gives_the_lock_back(db, ws, monkeypatch):
    from cme import capabilities as K, worker
    from cme.core import tasks
    monkeypatch.setattr(worker, "SAVE_LIMIT", 1)
    with db.scope(ws) as c: i = tasks.enqueue(c, ws, "slow", {}, uuid.uuid4().hex)
    held = threading.Event(); monkeypatch.setitem(K.REG, "slow", K.Capability("slow", "1", "x", (), (), lambda ctx: ({}, lambda c: (held.set(), time.sleep(4)))))
    t = threading.Thread(target=worker.run_one, args=(db, "w")); t.start(); assert held.wait(20); t0 = time.time()
    with db.scope(ws, own=True) as c: t1 = time.time(); G.set_stop(c, ws, "workspace", "test"); t2 = time.time()
    assert t2 - t1 < 2.5, f"connect {t1 - t0:.2f}, stop {t2 - t1:.2f}"; t.join(); assert one(db, ws, "SELECT status s FROM tasks WHERE id=%s", i)["s"] != "completed"

def test_tasks_of_a_deleted_person_do_not_run(db, ws):
    from cme.core import tasks
    a = f"a{uuid.uuid4().hex[:6]}@x.invalid"
    with db.scope(ws) as c:
        i, j = [tasks.enqueue(c, ws, "sim", dict(recipient=dict(email=x)), uuid.uuid4().hex) for x in (a.upper(), "b@x.invalid")]; contacts.delete_person(c, ws, a)
    f = lambda k: one(db, ws, "SELECT status s, error_code e, input i FROM tasks WHERE id=%s", k); assert f(i) == dict(s="cancelled", e="person_deleted", i=dict(deleted=True)) and f(j)["i"] == dict(recipient=dict(email="b@x.invalid")) and f(j)["s"] != "cancelled"
