"""P00 evidence: real PostgreSQL, real threads, real processes."""
import os, signal, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor
import psycopg, pytest
from cme.core import budget, events, operations as ops, tasks
from cme.errors import CmeError
from cme.guardian import policy as G
from helpers import POLICY, outreach

def mkbudget(c, ws, limit=1000):
    c.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'main','CHF',%s)", (ws, limit))

def test_parallel_reservations_never_overspend(db, ws):
    with db.scope(ws) as c: mkbudget(c, ws)
    def go(i):
        try:
            with db.scope(ws) as c: budget.reserve(c, ws, "main", f"k{i}", 70, "CHF")
            return 1
        except CmeError as e:
            assert e.code == "budget_exhausted"; return 0
    with ThreadPoolExecutor(25) as ex: ok = sum(ex.map(go, range(100)))
    with db.scope(ws) as c: b = c.execute("SELECT * FROM budgets").fetchone()
    assert ok == 14 and b["reserved_minor"] == 980

def test_same_reservation_key_in_parallel_reserves_once(db, ws):
    with db.scope(ws) as c: mkbudget(c, ws)
    def go(_):
        try:
            with db.scope(ws) as c: budget.reserve(c, ws, "main", "same", 100, "CHF")
        except psycopg.errors.UniqueViolation: pass
    with ThreadPoolExecutor(10) as ex: list(ex.map(go, range(10)))
    with db.scope(ws) as c: assert c.execute("SELECT reserved_minor FROM budgets").fetchone()["reserved_minor"] == 100

def test_settle_release_and_unknown_cost(db, ws):
    with db.scope(ws) as c:
        mkbudget(c, ws)
        a = budget.reserve(c, ws, "main", "a", 300, "CHF"); b = budget.reserve(c, ws, "main", "b", 200, "CHF")
        budget.settle(c, a, 120); budget.settle(c, a, 120); budget.release(c, b); budget.release(c, b)
        r = c.execute("SELECT * FROM budgets").fetchone(); assert (r["reserved_minor"], r["spent_minor"]) == (0, 120)
        d = budget.reserve(c, ws, "main", "d", 50, "CHF")
        for bad in (None, 51):
            with pytest.raises(CmeError): budget.settle(c, d, bad)
        with pytest.raises(CmeError): budget.reserve(c, ws, "main", "e", 10, "EUR")

def test_each_task_claimed_exactly_once(db, ws):
    with db.scope(ws) as c: ids = {tasks.enqueue(c, ws, "x", {"i": i}, f"k{i}") for i in range(40)}
    def go(n):
        got = []
        while t := tasks.claim(db, f"w{n}"): got.append(t["id"])
        return got
    with ThreadPoolExecutor(12) as ex: got = sum(ex.map(go, range(12)), [])
    assert len(got) == 40 and set(got) == ids

def test_stale_worker_is_fenced(db, ws):
    with db.scope(ws) as c: tasks.enqueue(c, ws, "x", {}, "k")
    old = tasks.claim(db, "old", ttl=0.05); time.sleep(0.1)
    new = tasks.claim(db, "new"); assert new["id"] == old["id"] and new["fencing_token"] == old["fencing_token"] + 1
    with pytest.raises(CmeError), db.scope(ws) as c: tasks.complete(c, old, {"from": "old"})
    with pytest.raises(CmeError): tasks.checkpoint(db, old, {})
    with db.scope(ws) as c: tasks.complete(c, new, {"from": "new"})
    with db.scope(ws) as c: assert c.execute("SELECT output FROM tasks").fetchone()["output"] == {"from": "new"}

def test_sigkill_mid_task_resumes_from_checkpoint(db, dbname, ws):
    with db.scope(ws) as c: tid = tasks.enqueue(c, ws, "x", {}, "k")
    code = ("import sys,time\nfrom cme.db import Database\nfrom cme.core import tasks\nd=Database(sys.argv[1])\n"
            "t=tasks.claim(d,'victim',1.0)\ntasks.checkpoint(d,t,{'step':3},1.0)\nprint('ready',flush=True)\ntime.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", code, dbname], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "ready"
    p.send_signal(signal.SIGKILL); p.wait()
    assert tasks.claim(db, "early") is None
    time.sleep(1.1)
    t = tasks.claim(db, "heir"); assert t["id"] == tid and t["checkpoint"] == {"step": 3} and t["attempts"] == 2

def test_idempotent_enqueue_and_conflict(db, ws):
    with db.scope(ws) as c:
        assert tasks.enqueue(c, ws, "x", {"a": 1}, "k") == tasks.enqueue(c, ws, "x", {"a": 1}, "k")
        with pytest.raises(CmeError): tasks.enqueue(c, ws, "x", {"a": 2}, "k")

def test_attempts_exhausted_and_dependency_blocks(db, ws):
    with db.scope(ws) as c:
        a = tasks.enqueue(c, ws, "x", {}, "a", max_attempts=1); b = tasks.enqueue(c, ws, "x", {}, "b", depends_on=[a])
    assert tasks.claim(db, "w", 0.05)["id"] == a; time.sleep(0.1)
    assert tasks.claim(db, "w") is None; tasks.claim(db, "w")
    with db.scope(ws) as c: assert {r["id"]: r["status"] for r in c.execute("SELECT id,status FROM tasks")} == {a: "failed", b: "blocked"}

def test_workspace_isolation_in_database(db, ws, ws2):
    with db.scope(ws) as c: tid = tasks.enqueue(c, ws, "x", {"secret": 1}, "k")
    with db.scope(ws2) as c:
        assert c.execute("SELECT * FROM tasks").fetchall() == []
        assert c.execute("UPDATE tasks SET status='cancelled' WHERE id=%s", (tid,)).rowcount == 0
        with pytest.raises(CmeError): tasks.control(c, ws2, tid, "cancel")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.scope(ws2) as c: tasks.enqueue(c, ws, "x", {}, "forged")
    with db.unscoped() as c: assert c.execute("SELECT * FROM tasks").fetchall() == []

def test_audit_is_append_only(db, ws):
    with db.scope(ws) as c: events.audit(c, ws, "t", "a", "allow")
    for q in ("DELETE FROM audit", "UPDATE audit SET decision='x'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege), db.scope(ws) as c: c.execute(q)

def test_global_stop_halts_queue_and_dispatch(db, ws, owner):
    with db.scope(ws) as c:
        o = outreach(c, ws); op = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY); assert op["state"] == "prepared"
        tasks.enqueue(c, ws, "x", {}, "k")
    G.global_stop(owner, "test")
    p = ops.SandboxProvider()
    assert tasks.claim(db, "w") is None
    s, r = ops.execute(db, ws, op["id"], p, POLICY); assert s == "denied" and "EMERGENCY_STOP" in r and not p.sent

def test_live_send_is_always_denied(db, ws):
    with db.scope(ws) as c:
        o = outreach(c, ws, consent="express_consent"); op = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY, mode="live")
    assert op["state"] == "denied" and op["reasons"] == ["EXTERNAL_SEND_NOT_AUTHORIZED"]

def test_duplicate_execute_sends_once(db, ws):
    with db.scope(ws) as c:
        mkbudget(c, ws); o = outreach(c, ws)
        op = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY, cost=dict(budget="main", amount_minor=5, currency="CHF"))
    calls = []
    class P(ops.SandboxProvider):
        def send(self, k, m): calls.append(k); time.sleep(0.05); return super().send(k, m)
    p = P()
    with ThreadPoolExecutor(8) as ex: list(ex.map(lambda _: ops.execute(db, ws, op["id"], p, POLICY), range(8)))
    assert calls == ["k"]
    with db.scope(ws) as c: assert c.execute("SELECT spent_minor, reserved_minor FROM budgets").fetchone() == {"spent_minor": 5, "reserved_minor": 0}

@pytest.mark.parametrize("fail,final,sends", [("after", "confirmed", 1), ("before", "not_executed", 0)])
def test_unknown_outcome_is_reconciled_not_resent(db, ws, fail, final, sends):
    with db.scope(ws) as c: o = outreach(c, ws); op = ops.prepare(c, ws, o["message"], o["sender"], "k", POLICY)
    p = ops.SandboxProvider(fail)
    assert ops.execute(db, ws, op["id"], p, POLICY)[0] == "outcome_unknown"
    assert ops.execute(db, ws, op["id"], p, POLICY)[0] == "outcome_unknown"
    assert list(ops.reconcile(db, ws, p, settle_after=0).values()) == [final] and len(p.sent) == sends

def test_optout_race_never_sends_after_optout_committed(db, ws):
    """Opt-out and dispatch run at the same time. A dispatch may only be earlier than the opt-out."""
    for i in range(25):
        with db.scope(ws) as c: o = outreach(c, ws); op = ops.prepare(c, ws, o["message"], o["sender"], f"k{i}", POLICY)
        p = ops.SandboxProvider()
        def opt():
            with db.scope(ws) as c: G.suppress(c, ws, o["hash"], "opt_out")
        with ThreadPoolExecutor(2) as ex:
            a, b = ex.submit(ops.execute, db, ws, op["id"], p, POLICY), ex.submit(opt); a.result(); b.result()
        with db.scope(ws) as c:
            r = c.execute("SELECT o.dispatched_at, s.created_at, o.state FROM operations o, suppressions s WHERE o.id=%s AND s.address_hash=%s", (op["id"], o["hash"])).fetchone()
        assert bool(p.sent) == (r["state"] == "confirmed")

def test_cancel_paths_release_the_reservation(db, ws):
    """Found by simulations/chaos.py: suppression used to leave the budget reserved forever."""
    from cme.guardian.contacts import revoke_sender
    with db.scope(ws) as c:
        mkbudget(c, ws); os_ = [outreach(c, ws) for _ in range(2)]
        for i, o in enumerate(os_): ops.prepare(c, ws, o["message"], o["sender"], f"k{i}", POLICY, cost=dict(budget="main", amount_minor=50, currency="CHF"))
        assert c.execute("SELECT reserved_minor r FROM budgets").fetchone()["r"] == 100
        G.suppress(c, ws, os_[0]["hash"], "opt_out"); revoke_sender(c, ws, os_[1]["sender"])
        assert c.execute("SELECT reserved_minor r FROM budgets").fetchone()["r"] == 0

def test_event_handler_runs_once(db, ws):
    with db.scope(ws) as c:
        o = outreach(c, ws); c.execute("UPDATE products SET current_version=2 WHERE id=%s", (o["product"],))
        events.emit(c, ws, "product.version.changed", o["product"], {"version": 2})
    assert events.dispatch(db, ws) == 1 and events.dispatch(db, ws) == 0
    with db.scope(ws) as c: assert c.execute("SELECT qa_status FROM messages").fetchone()["qa_status"] == "invalidated"
