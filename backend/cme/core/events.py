"""Transactional outbox, idempotent inbox and append-only audit."""
from psycopg.types.json import Jsonb
from ..db import EFFECT_LOCK

def emit(c, ws, event_type, aggregate_id, payload=None):
    return c.execute("INSERT INTO outbox(workspace_id,event_type,aggregate_id,payload) VALUES (%s,%s,%s,%s) RETURNING event_id",
                     (ws, event_type, str(aggregate_id), Jsonb(payload or {}))).fetchone()["event_id"]

def once(c, ws, consumer, event_id) -> bool:
    """True only the first time this consumer sees the event. Same transaction as the effect."""
    return c.execute("INSERT INTO inbox(workspace_id,consumer,event_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                     (ws, consumer, str(event_id))).rowcount == 1

def audit(c, ws, actor, action, decision, reasons=(), ref=None):
    c.execute("INSERT INTO audit(workspace_id,actor,action,decision,reasons,ref) VALUES (%s,%s,%s,%s,%s,%s)",
              (ws, actor, action, decision, list(reasons), None if ref is None else str(ref)))

def _product_changed(c, ws, ev):
    c.execute("UPDATE messages SET qa_status='invalidated', qa_reasons=array_append(qa_reasons,'PRODUCT_VERSION_CHANGED') "
              "WHERE product_id=%s AND product_version<>%s AND status IN ('draft','queued')", (ev["aggregate_id"], ev["payload"]["version"]))

def _decide_again(c, ws, ev):
    from .. import capabilities
    try:
        with c.transaction(): capabilities.product_changed(c, ws, ev["aggregate_id"])
    except Exception as e: audit(c, ws, "sales", "opportunity.redecide", "failed", [type(e).__name__], ev["aggregate_id"])  # the invalidation of messages above must not be lost

def _task_completed(c, ws, ev):
    if ev["payload"].get("capability") == "opportunity.evaluate":
        from ..evolution import act, diagnose
        try:
            with c.transaction(): diagnose.run(c, ws); act.step(c, ws, ev["aggregate_id"])
        except Exception as e: audit(c, ws, "evolution", "self_diagnosis", "failed", [type(e).__name__])  # must not hold up other events

def _task_ended(c, ws, ev):
    from ..evolution import act
    act.settle(c, ws)

HANDLERS = {"task.ended": [("improvement_result", _task_ended)], "task.completed": [("self_diagnosis", _task_completed)], "product.version.changed": [("message_invalidation", _product_changed), ("decide_again", _decide_again)]}

def dispatch(db, ws, limit=100):
    n = 0
    with db.scope(ws) as c:
        changed = c.execute("SELECT 1 FROM outbox WHERE published_at IS NULL AND event_type='product.version.changed' LIMIT 1").fetchone()
        c.execute(f"SELECT pg_advisory_xact_lock{'' if changed else '_shared'}(%s)", (EFFECT_LOCK,))  # first lock, as everywhere; invalidating messages needs it alone
        for ev in c.execute("SELECT * FROM outbox WHERE published_at IS NULL ORDER BY id FOR UPDATE SKIP LOCKED LIMIT %s", (limit,)).fetchall():
            for name, fn in HANDLERS.get(ev["event_type"], []):
                if once(c, ws, name, ev["event_id"]):
                    fn(c, ws, ev)
            c.execute("UPDATE outbox SET published_at=now() WHERE id=%s", (ev["id"],))
            n += 1
    return n
