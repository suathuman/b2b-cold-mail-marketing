"""Meetings, delivery capacity and deal stages."""
from psycopg import errors
from psycopg.types.range import TimestamptzRange
from ..core import events
from ..errors import CmeError
NEXT = dict(discovered={"qualified"}, qualified={"engaged"}, engaged={"discovery"}, discovery={"evaluation", "proposal"}, evaluation={"proposal"}, proposal={"negotiation", "contracted"}, negotiation={"contracted"}, paused={"qualified"}, contracted=set())
EXIT = {"lost", "paused", "disqualified", "cancelled"}

def book(c, ws, calendar, start, end, key, authorized):
    """Only one confirmed meeting per slot. Without authorization the result is a draft."""
    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"calendar:{ws}:{calendar}",))  # one after the other: two inserts checking each other can deadlock
    old = c.execute("SELECT status FROM meetings WHERE booking_key=%s", (key,)).fetchone()
    if old: return old["status"]
    st = "confirmed" if authorized else "draft"
    try:
        with c.transaction():
            c.execute("INSERT INTO meetings(workspace_id,calendar,slot,booking_key,status) VALUES (%s,%s,%s,%s,%s)", (ws, calendar, TimestamptzRange(start, end), key, st))
    except errors.ExclusionViolation: return "slot_taken"
    return st

def take_capacity(c, name, n=1):
    return c.execute("UPDATE capacity SET used=used+%s WHERE name=%s AND used+%s<=total", (n, name, n)).rowcount == 1

def end(c, ws, deal_id, how, reason):
    """how: 'completed' or 'churned'. Frees the place exactly once. Money can still be booked afterwards."""
    d = c.execute("SELECT * FROM deals WHERE id=%s FOR UPDATE", (deal_id,)).fetchone()
    if not d: raise CmeError("not_found", "deal")
    if d["stage"] != "contracted" or d["delivered_at"] or d["churned_at"]: raise CmeError("conflict", "only a signed deal that is still running can end")
    c.execute("UPDATE deals SET " + ("delivered_at" if how == "completed" else "churned_at") + "=now(), reason=%s WHERE id=%s", (reason, deal_id))
    c.execute("UPDATE capacity SET used=greatest(used-1,0) WHERE name='delivery'"); events.emit(c, ws, "deal." + how, deal_id, {})

def advance(c, ws, deal_id, stage, reason=None, capacity=None, signed_ref=None):
    d = c.execute("SELECT * FROM deals WHERE id=%s FOR UPDATE", (deal_id,)).fetchone()
    if not d or (stage not in NEXT.get(d["stage"], set()) and not (stage in EXIT and d["stage"] not in EXIT | {"contracted"})): raise CmeError("conflict", f"{d and d['stage']} -> {stage}")
    if stage in EXIT and not reason: raise CmeError("invalid_schema", "reason required")
    if stage == "contracted":
        if not signed_ref: raise CmeError("insufficient_evidence", "verbal interest is not a contract")
        if not d["value_minor"]: raise CmeError("invalid_schema", "value missing")
        if not capacity or not take_capacity(c, capacity): return "hold"
    c.execute("UPDATE deals SET stage=%s, reason=%s WHERE id=%s", (stage, reason, deal_id))
    events.emit(c, ws, "deal." + stage, deal_id, {"signed_ref": signed_ref})
    return stage
