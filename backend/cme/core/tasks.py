"""Durable task engine: atomic claim, lease, fencing token, checkpoint, bounded retry."""
import hashlib, json, random
from psycopg.types.json import Jsonb
from ..errors import CmeError
from . import events

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()

def enqueue(c, ws, capability, input, key, goal_id=None, node=None, depends_on=(), max_attempts=3):
    h = digest([capability, input])
    row = c.execute("INSERT INTO tasks(workspace_id,goal_id,node,capability,input,input_hash,idempotency_key,depends_on,max_attempts) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (workspace_id,idempotency_key) DO NOTHING RETURNING id",
                    (ws, goal_id, node, capability, Jsonb(input), h, key, list(depends_on), max_attempts)).fetchone()
    if row:
        return row["id"]
    old = c.execute("SELECT id, input_hash FROM tasks WHERE idempotency_key=%s", (key,)).fetchone()
    if old["input_hash"] != h:
        raise CmeError("conflict", "idempotency key reused with different input")
    return old["id"]

def requeue(c, task_id):
    """Give an ended task a new start, for example after a renewed approval. A running or completed task stays as it is."""
    c.execute("UPDATE tasks SET status='queued', attempts=0, error_code=NULL, error_detail=NULL, next_run_at=now(), updated_at=now() WHERE id=%s AND status IN ('failed','blocked','cancelled','approval_required')", (task_id,))

def claim(db, owner, ttl=30.0):
    with db.unscoped() as c:
        c.execute("SELECT sweep_tasks()")
        return c.execute("SELECT * FROM claim_task(%s,%s)", (owner, ttl)).fetchone()

def _fenced(c, task, sql, args):
    """Every worker write passes here. A worker that lost its lease changes nothing."""
    if c.execute(f"UPDATE tasks SET {sql}, updated_at=now() WHERE id=%s AND fencing_token=%s AND status IN ('running','validating')",
                 (*args, task["id"], task["fencing_token"])).rowcount != 1:
        raise CmeError("conflict", "stale fencing token or task no longer running")

def checkpoint(db, task, data, ttl=30.0):
    with db.scope(task["workspace_id"]) as c:
        _fenced(c, task, "checkpoint=%s, lease_until=clock_timestamp()+make_interval(secs=>%s)", (Jsonb(data), ttl))

def complete(c, task, output):
    _fenced(c, task, "status='completed', output=%s, lease_until=NULL, error_code=NULL, error_detail=NULL", (Jsonb(output),))
    events.emit(c, task["workspace_id"], "task.completed", task["id"], {"capability": task["capability"]})

RETRYABLE = {"provider_unavailable", "rate_limited", "internal_error"}

def fail(db, task, code, detail="", retry_after=None):
    with db.scope(task["workspace_id"]) as c:
        if code in RETRYABLE and task["attempts"] < task["max_attempts"]:
            delay = max(retry_after or 0, min(300, 2 ** task["attempts"]) * random.uniform(0.5, 1.0))
            _fenced(c, task, "status='retrying', lease_until=NULL, error_code=%s, error_detail=%s, next_run_at=now()+make_interval(secs=>%s)", (code, detail[:500], delay))
        else:
            status = "failed" if code in RETRYABLE | {"invalid_schema"} else "approval_required" if code == "approval_required" else "blocked"
            _fenced(c, task, "status=%s, lease_until=NULL, error_code=%s, error_detail=%s", (status, code, detail[:500])); events.emit(c, task["workspace_id"], "task.ended", task["id"], {"status": status})

def control(c, ws, task_id, action):
    """pause / resume / cancel. A task that is already running is reported as such."""
    t = c.execute("SELECT status FROM tasks WHERE id=%s FOR UPDATE", (task_id,)).fetchone()
    if not t:
        raise CmeError("not_found")
    allowed = {"pause": ("queued", "retrying"), "resume": ("paused",), "cancel": ("queued", "retrying", "paused", "blocked", "approval_required", "running", "validating")}[action]
    if t["status"] not in allowed:
        return {"changed": False, "status": t["status"], "warning": "in-flight or finished; state not changed"}
    new = {"pause": "paused", "resume": "queued", "cancel": "cancelled"}[action]
    c.execute("UPDATE tasks SET status=%s, updated_at=now() WHERE id=%s", (new, task_id))
    events.audit(c, ws, "api", f"task.{action}", "allow", ref=task_id)
    if new == "cancelled": events.emit(c, ws, "task.ended", task_id, {"status": new})
    w = "worker may still be running; its result will be rejected" if t["status"] in ("running", "validating") else None
    return {"changed": True, "status": new, "warning": w}
