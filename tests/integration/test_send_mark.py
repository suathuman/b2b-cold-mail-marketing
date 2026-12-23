"""A send that has started leaves a mark that outlives its session. If the session ends without a result (the provider hangs beyond its deadline, the worker dies), the next message of the mailbox finds the mark and waits. Synthetic only."""
import threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
import pytest
from cme.core import operations as ops
from helpers import POLICY
from test_domain_pause import box
from test_sending import send
def ready(db, ws, o):
    with db.scope(ws) as c: return ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)
row = lambda owner, i: owner.execute("SELECT state, sending_since s FROM operations WHERE id=%s", (i,)).fetchone()

def test_a_provider_that_hangs_beyond_its_deadline_holds_the_mailbox(db, owner, ws, monkeypatch):
    monkeypatch.setattr(ops, "SEND_LIMIT", -4.7)  # the server ends the idle session of the sending transaction after 0.3 seconds instead of 15
    ids, calls, inside = [ready(db, ws, box(owner, ws, "q@firma.invalid"))["id"] for _ in range(2)], [], threading.Event()
    class Hangs(ops.SandboxProvider):
        def send(self, k, m): calls.append(k); inside.set(); time.sleep(1.5); raise TimeoutError
    with ThreadPoolExecutor(2) as e:
        first = e.submit(ops.execute, db, ws, ids[0], Hangs(), POLICY); assert inside.wait(20); t = time.time()
        assert ops.execute(db, ws, ids[1], Hangs(), POLICY) == ("held", ["SENDER_RESULT_UNKNOWN"]) and time.time() - t < 1.4  # decided while the first one still hangs
        assert first.result() == ("outcome_unknown", ["PROVIDER_RESULT_UNKNOWN"]) and len(calls) == 1
def test_a_worker_that_died_at_the_provider_holds_the_mailbox_at_once(db, owner, ws):
    i = send(db, ws, box(owner, ws, "q@firma.invalid"))[0]; owner.execute("UPDATE operations SET state='dispatched', dispatched_at=clock_timestamp(), sending_since=clock_timestamp() WHERE id=%s", (i,))
    assert ready(db, ws, box(owner, ws, "q@firma.invalid"))["state"] == "prepared"  # the first gate has no lock on the mailbox, so the message may simply be on its way: nothing is held for that
    assert send(db, ws, box(owner, ws, "q@firma.invalid"))[1] == ("held", ["SENDER_RESULT_UNKNOWN"]) and send(db, ws, box(owner, ws, "other@firma.invalid"))[1][0] == "confirmed"
    owner.execute("UPDATE operations SET sending_since=NULL WHERE id=%s", (i,)); assert send(db, ws, box(owner, ws, "q@firma.invalid"))[1][0] == "confirmed"  # dispatched a moment ago and not yet at the provider: two workers do not hold each other
def test_the_mark_is_gone_after_a_result(db, owner, ws):
    i, r = send(db, ws, box(owner, ws, "a@firma.invalid")); assert r[0] == "confirmed" and row(owner, i)["s"] is None
    class No(ops.SandboxProvider):
        def send(self, k, m): raise ops.NotSent("certainly not")
    j, r = send(db, ws, box(owner, ws, "a@firma.invalid"), No()); assert r[0] == "not_executed" and row(owner, j)["s"] is None and send(db, ws, box(owner, ws, "a@firma.invalid"))[1][0] == "confirmed"
def test_without_the_mark_nothing_is_sent(db, owner, ws, monkeypatch):
    def broken(*a): raise OSError("no connection")
    monkeypatch.setattr(ops, "_mark", broken); p = ops.SandboxProvider(); i, r = send(db, ws, box(owner, ws, "a@firma.invalid"), p); assert r[0] == "not_executed" and not p.sent and row(owner, i)["state"] == "not_executed"
def test_the_mark_is_set_while_the_provider_works(db, owner, ws):
    seen = []; o = ready(db, ws, box(owner, ws, "a@firma.invalid"))
    class Looks(ops.SandboxProvider):
        def send(self, k, m): seen.append(row(owner, o["id"])); return super().send(k, m)
    assert ops.execute(db, ws, o["id"], Looks(), POLICY)[0] == "confirmed" and seen[0]["state"] == "dispatched" and seen[0]["s"] is not None
