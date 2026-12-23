"""Found by the simulation with seed 21: an old "absent" answer must not close an operation that changed after the question."""
import uuid
import pytest
from cme.core import operations as ops
from helpers import POLICY, outreach

@pytest.mark.parametrize("sent", [True, False])
def test_answer_from_before_the_late_send_is_not_used(db, ws, sent):
    with db.scope(ws) as c: o = outreach(c, ws, country="US"); i = ops.prepare(c, ws, o["message"], o["sender"], uuid.uuid4().hex, POLICY)["id"]
    class Slow(ops.SandboxProvider):
        def send(self, key, m): self.m = m; raise KeyboardInterrupt  # the request is still running: nothing is recorded after the dispatch
        def lookup(self, key):
            r = super().lookup(key)
            if not getattr(self, "asked", False):  # the request arrives and times out right after the provider said "absent"
                self.asked = True
                if sent: self.sent[key] = self.m["id"]
                ops._unknown(db, ws, i)
            return r
    p = Slow()
    with pytest.raises(KeyboardInterrupt): ops.execute(db, ws, i, p, POLICY)
    ops.reconcile(db, ws, p, 0, 0)
    state = lambda: [r["state"] for r in db_rows(db, ws, i)]
    assert state() == ["outcome_unknown"]; ops.reconcile(db, ws, p, 0, 0); assert state() == ["confirmed" if sent else "not_executed"]

def db_rows(db, ws, i):
    with db.scope(ws) as c: return c.execute("SELECT state FROM operations WHERE id=%s", (i,)).fetchall()
