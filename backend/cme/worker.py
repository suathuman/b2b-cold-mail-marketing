"""Background worker. Independent of any client session."""
import os, threading, traceback, uuid
from psycopg.types.json import Jsonb
from . import capabilities as K
from .core import events, operations, tasks
from .discovery import watch
from .db import EFFECT_LOCK
from .errors import CmeError
from .evolution import act
from .guardian import egress

class Context:
    def __init__(self, db, task, mode, deps, fetch):
        self.db, self.task, self.ws, self.input, self.mode, self._deps, self.fetch = db, task, task["workspace_id"], task["input"], mode, deps, fetch
    def query(self, sql, args=()):
        with self.db.scope(self.ws) as c: return c.execute(sql, args).fetchall()
    def dep(self, node):
        if node not in self._deps: raise CmeError("invalid_schema", f"missing dependency output {node}")
        return self._deps[node]

SAVE_LIMIT = 15  # seconds

def run_one(db, owner, fetch=egress.fetch, ttl=120.0):
    t = tasks.claim(db, owner, ttl)
    if not t: return False
    try:
        cap = K.REG.get(t["capability"])
        if not cap: raise CmeError("invalid_schema", "unknown capability")
        with db.scope(t["workspace_id"]) as c:
            g = c.execute("SELECT mode FROM goals WHERE id=%s", (t["goal_id"],)).fetchone()
            deps = {r["node"]: r["output"] for r in c.execute("SELECT node, output FROM tasks WHERE id=ANY(%s)", (t["depends_on"],))}
        out, save = cap.run(Context(db, t, g["mode"] if g else "dry_run", deps, fetch))
        with db.scope(t["workspace_id"]) as c:  # domain writes, result and event commit together or not at all
            if save: c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); c.execute("SELECT set_config('transaction_timeout',%s,true)", (str(SAVE_LIMIT * 1000),))  # every stop and send waits for this lock, so a save must be short. Before the task row: deleting a person takes both in this order
            c.execute("SELECT 1 FROM tasks WHERE id=%s AND fencing_token=%s FOR UPDATE", (t["id"], t["fencing_token"]))
            if save: save(c)
            if set(cap.outputs) - set(out): raise CmeError("invalid_schema", "output incomplete")
            tasks.complete(c, t, out)
    except CmeError as e:
        try:
            if e.code == "schema_drift":
                with db.scope(t["workspace_id"]) as c: c.execute("INSERT INTO quarantine(workspace_id,source_id,adapter_version,reason,payload_sha256) VALUES (%s,%s,'1.0.0','schema_drift',%s)", (t["workspace_id"], e.detail.split()[0], e.detail.rsplit("=", 1)[-1]))
            tasks.fail(db, t, e.code, e.detail, float(e.detail) if e.code == "rate_limited" and e.detail.isdigit() else None)
        except CmeError: pass  # lease lost: another worker owns the task now
    except Exception as e:
        try: tasks.fail(db, t, "internal_error", f"{type(e).__name__} at {traceback.extract_tb(e.__traceback__)[-1].name}")
        except CmeError: pass
    events.dispatch(db, t["workspace_id"])
    return True

def sweep(db, **kw):
    """Resolve unknown results even when their task has ended or was cancelled. It asks the provider and never sends."""
    with db.unscoped() as c: ws = [r["w"] for r in c.execute("SELECT workspaces_to_reconcile() w").fetchall()]
    out = {}
    for w in ws:
        try: out[str(w)] = operations.reconcile(db, w, operations.DurableSandbox(db, w), **kw)
        except Exception: traceback.print_exc()  # one workspace must not hold up the others
    with db.unscoped() as c: ws = [r["w"] for r in c.execute("SELECT workspaces_with_running_steps() w").fetchall()]
    for w in ws:  # a step whose worker died gives no event of its own
        try:
            with db.scope(w) as c: act.settle(c, w); act.label(c)
        except Exception: traceback.print_exc()
    with db.unscoped() as c: ws = [r["w"] for r in c.execute("SELECT workspaces_with_due_watches() w").fetchall()]
    for w in ws:
        try:
            with db.scope(w) as c: watch.run_due(c, w)
        except Exception: traceback.print_exc()
        try:
            with db.scope(w) as c: watch.run_bid_check(c, w)
        except Exception: traceback.print_exc()
    return out

class Workers:
    def __init__(self, db, n=2, fetch=egress.fetch):
        self.stop, self.db, self.fetch = threading.Event(), db, fetch
        self.threads = [threading.Thread(target=self._loop, args=(f"{os.getpid()}-{i}-{uuid.uuid4().hex[:6]}",), daemon=True) for i in range(n)] + [threading.Thread(target=self._sweeper, daemon=True)]
    def _loop(self, owner):
        while not self.stop.is_set():
            try: busy = run_one(self.db, owner, self.fetch)
            except Exception: busy = False; traceback.print_exc()
            if not busy: self.stop.wait(0.3)
    def _sweeper(self):
        while not self.stop.wait(30):
            try: sweep(self.db)
            except Exception: traceback.print_exc()
    def start(self): [t.start() for t in self.threads]
    def close(self): self.stop.set(); [t.join(5) for t in self.threads]
