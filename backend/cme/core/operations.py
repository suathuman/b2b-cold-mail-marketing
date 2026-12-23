"""External effect protocol: intent, gate, reservation, recheck, dispatch, receipt or reconcile."""
import hashlib, json, time
from ..db import EFFECT_LOCK
from ..errors import CmeError
from ..guardian import policy as G
from . import budget, events

SEND_LIMIT = 10.0  # seconds; a stop or an opt-out waits at most this long for a message on its way
class NotSent(Exception):
    """The provider knows for certain that nothing left."""

def in_time(message):
    """Provider contract: call this directly before transmitting, and give the transmission itself a hard limit within the deadline.
    Wall clock on purpose: it goes on while the Mac sleeps."""
    if time.time() > message.get("deadline", float("inf")): raise NotSent("deadline passed")

class SandboxProvider:
    """Records sends in memory. It never contacts anyone. This is the only provider that exists."""
    mode = "sandbox"
    def __init__(self, fail=None):
        self.sent, self.fail = {}, fail
    def send(self, key, message):
        if self.fail == "before":
            raise TimeoutError
        in_time(message); self.sent[key] = message["id"]
        if self.fail == "after":
            raise TimeoutError
        return "sandbox-" + key
    def lookup(self, key):
        """'found', 'absent' or None when the provider cannot tell."""
        return None if self.fail == "blind" else "found" if key in self.sent else "absent"

class DurableSandbox:
    """Sandbox provider with receipts in the database. It contacts nobody."""
    mode = "sandbox"
    def __init__(self, db, ws): self.db, self.ws = db, ws
    def send(self, key, message):
        with self.db.scope(self.ws, own=True) as c:
            left = int((message.get("deadline", time.time() + SEND_LIMIT) - time.time()) * 1000); in_time(message)
            for k in ("statement_timeout", "transaction_timeout"): c.execute("SELECT set_config(%s,%s,true)", (k, str(max(left, 1))))  # a receipt that cannot be written in time is not written later
            in_time(message)
            c.execute("INSERT INTO sandbox_receipts(workspace_id,key,message_id) VALUES (%s,%s,%s)", (self.ws, key, message["id"]))
        return "sandbox-" + key
    def lookup(self, key):
        with self.db.scope(self.ws) as c: return "found" if c.execute("SELECT 1 FROM sandbox_receipts WHERE key=%s", (key,)).fetchone() else "absent"

# o: operations, a: approvals. No valid approval with a task that will use it.
NEEDS_APPROVAL = """o.state='prepared' AND NOT (coalesce(a.expires_at>now(),false) AND EXISTS (SELECT 1 FROM tasks t WHERE t.idempotency_key='execute:'||o.id AND t.status NOT IN ('failed','blocked','cancelled','approval_required')))"""

def approve(c, ws, op_id, content_hash, hours=24):
    """A person approves the text they saw. A different text needs a new approval."""
    c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
    op = c.execute("SELECT * FROM operations WHERE id=%s", (op_id,)).fetchone()
    if not op: raise CmeError("not_found", "operation")
    m = c.execute("SELECT * FROM messages WHERE id=%s FOR UPDATE", (op["message_id"],)).fetchone()
    op = c.execute("SELECT * FROM operations WHERE id=%s FOR UPDATE", (op_id,)).fetchone()
    if op["state"] != "prepared" or not m: raise CmeError("conflict", f"operation is {op['state']}")
    if content_hash != G.content_hash(m["subject"], m["body"], m["claims"]): raise CmeError("conflict", "the text is not the one that was shown")
    c.execute("INSERT INTO approvals(workspace_id,operation_id,content_hash,envelope_hash,expires_at) VALUES (%s,%s,%s,%s,now()+make_interval(hours=>%s)) ON CONFLICT (operation_id) DO UPDATE SET content_hash=excluded.content_hash, envelope_hash=excluded.envelope_hash, expires_at=excluded.expires_at, approved_at=now()", (ws, op_id, content_hash, envelope(c, op)["hash"], hours))
    events.audit(c, ws, "user", "operation.approve", "allow", ref=op_id)

def cancel(c, ws, op_id):
    _lock(c, op_id)
    if not budget.cancel_operations(c, "CANCELLED_BY_USER", "id=%s", (op_id,)): raise CmeError("conflict", "only a waiting operation can be cancelled")
    events.audit(c, ws, "user", "operation.cancel", "allow", ref=op_id)

def prepare(c, ws, message_id, sender_id, key, policy, mode="sandbox", cost=None):
    # Lock order: effect lock, message, operation, budget. An opt-out takes the effect lock exclusively.
    c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
    c.execute("SELECT 1 FROM messages WHERE id=%s FOR UPDATE", (message_id,))
    old = c.execute("SELECT * FROM operations WHERE idempotency_key=%s", (key,)).fetchone()
    if old:
        if old["message_id"] != message_id:
            raise CmeError("conflict", "idempotency key reused for another message")
        return old
    d, reasons, version = G.check_message(c, ws, message_id, sender_id, policy, mode, 1)
    state, res = {"allow": "prepared", "deny": "denied"}.get(d, "held"), None
    if state == "prepared" and cost:
        try:
            res = budget.reserve(c, ws, cost["budget"], "op:" + key, cost["amount_minor"], cost["currency"])
        except CmeError as e:
            state, reasons = "held", ["BUDGET_EXHAUSTED"]
    if state == "prepared":
        c.execute("UPDATE messages SET gate1_policy_version=%s, status='queued' WHERE id=%s", (version, message_id))
    known = d != "deny" or "SCOPE_MISMATCH" not in reasons
    return c.execute("INSERT INTO operations(workspace_id,kind,mode,idempotency_key,message_id,sender_id,reservation_id,state,reasons) VALUES (%s,'send',%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                     (ws, mode, key, message_id if known else None, sender_id if known else None, res, state, reasons)).fetchone()

def execute(db, ws, op_id, provider, policy):
    with db.scope(ws) as c:
        # Lock order everywhere: effect lock first, rows second. The reverse order deadlocks with an opt-out.
        c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
        op = c.execute("SELECT * FROM operations WHERE id=%s FOR UPDATE", (op_id,)).fetchone()
        if not op:
            raise CmeError("scope_mismatch")
        if op["state"] != "prepared":
            return op["state"], op["reasons"]
        if provider.mode != op["mode"]:
            raise CmeError("policy_denied", "provider mode differs from intent")
        if policy.get("approval_required", True) or op["mode"] == "live":
            ap = c.execute("SELECT a.envelope_hash h FROM approvals a JOIN messages m ON m.id=%s WHERE a.operation_id=%s AND a.expires_at>clock_timestamp() AND a.content_hash=m.qa_hash", (op["message_id"], op_id)).fetchone()
            if ap and ap["h"] != envelope(c, op)["hash"]: ap = None
            if not ap: raise CmeError("approval_required", "no valid approval for this text")
        d, reasons, _ = G.check_message(c, ws, op["message_id"], op["sender_id"], policy, op["mode"], 2)
        if d != "allow":
            state = "denied" if d == "deny" else "held"
            c.execute("UPDATE operations SET state=%s, reasons=%s WHERE id=%s", (state, reasons, op_id))
            if op["reservation_id"]:
                budget.release(c, op["reservation_id"])
            return state, reasons
        c.execute("UPDATE operations SET state='dispatched', dispatched_at=clock_timestamp() WHERE id=%s", (op_id,))
        mail = envelope(c, op)
    sent, noted, why = False, False, ["NOT_SENT_IN_TIME"]
    try:  # A stop or an opt-out may have come after the commit above. Look again, and keep the lock while sending: whoever stops waits for us, and after the stop nothing goes out.
        with db.scope(ws) as c:
            c.execute("SELECT set_config('idle_in_transaction_session_timeout',%s,true)", (str(int(SEND_LIMIT * 1000) + 5000),))  # a provider that breaks its deadline loses the lock, so a stop is not held up for ever
            c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
            if c.execute("SELECT 1 FROM operations WHERE id=%s AND state='dispatched' AND dispatched_at>clock_timestamp()-interval '30 seconds'", (op_id,)).fetchone():
                d, why, _ = G.check_message(c, ws, op["message_id"], op["sender_id"], policy, op["mode"], 2)
                now = envelope(c, op)
                if d == "allow" and now["hash"] == mail["hash"]:
                    try: _mark(db, ws, op_id)
                    except Exception: raise NotSent("the start of the send could not be noted")  # without the mark a lost session would leave no trace, so the provider is not called
                    clear = "UPDATE operations SET sending_since=NULL WHERE id=%s"  # an answer came: before the mailbox is free again, or the next message would take this one for lost
                    try: ref = provider.send(op["idempotency_key"], now | dict(deadline=time.time() + SEND_LIMIT)); sent = True; c.execute(clear, (op_id,))
                    except NotSent: c.execute(clear, (op_id,)); why = ["NOT_SENT_IN_TIME"]  # left like any other end of this transaction, so that the emptied mark is kept
                    except Exception:
                        if sent: raise  # the answer is there, only this connection is gone: _finish below writes it
                        # No answer. That is written down here, while the mailbox is still locked: the next message of this mailbox waits at that lock and must find it.
                        # Only the own row is touched, so no other lock is taken out of order. If this connection is gone, or the operation was closed meanwhile, _unknown below does it.
                        noted = bool(c.execute("UPDATE operations SET state='outcome_unknown', reasons='{PROVIDER_RESULT_UNKNOWN}', settle_from=clock_timestamp() WHERE id=%s AND state='dispatched' RETURNING 1 x", (op_id,)).fetchone())
                        if not noted: raise
                        events.emit(c, ws, "communication.unknown", op_id)
                elif d == "allow": why = ["MESSAGE_CHANGED"]
        if noted: return "outcome_unknown", ["PROVIDER_RESULT_UNKNOWN"]
        if not sent: return _not_sent(db, ws, op_id, why), why
    except NotSent: return _not_sent(db, ws, op_id, ["NOT_SENT_IN_TIME"]), ["NOT_SENT_IN_TIME"]
    except Exception:
        if not sent:
            _unknown(db, ws, op_id)
            return "outcome_unknown", ["PROVIDER_RESULT_UNKNOWN"]
    return _finish(db, ws, op_id, True, ref), []

def envelope(c, op):
    """Exactly what leaves the house. The approval is bound to its hash and the provider gets nothing else."""
    e = c.execute("SELECT m.id, k.email recipient, s.email sender, s.name sender_name, m.subject, m.body FROM messages m JOIN contacts k ON k.id=m.contact_id JOIN sender_profiles s ON s.id=%s WHERE m.id=%s", (op["sender_id"], op["message_id"])).fetchone() or dict(id=None)
    return e | dict(hash=hashlib.sha256(json.dumps([str(v) for v in e.values()]).encode()).hexdigest())

def _not_sent(db, ws, op_id, why):
    """Our own second look said no, so the provider was never called. This is known, not guessed."""
    with db.scope(ws) as c:
        _lock(c, op_id)
        op = c.execute("UPDATE operations SET state='not_executed', reasons=%s WHERE id=%s AND state IN ('dispatched','outcome_unknown') RETURNING reservation_id", (why, op_id)).fetchone()
        if op and op["reservation_id"]: budget.release(c, op["reservation_id"])
        events.audit(c, ws, "operations", "second_look", "deny", why, op_id)
    return "not_executed"

def _mark(db, ws, op_id):
    """Notes on a connection of its own, committed at once, that the provider is called now. The sending transaction cannot do that: what it writes is gone with it when its session ends."""
    with db.scope(ws, own=True) as c: c.execute("UPDATE operations SET sending_since=clock_timestamp() WHERE id=%s AND state='dispatched'", (op_id,))

def _lock(c, op_id):
    """Effect lock, then message, then operation: the order used everywhere."""
    c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
    c.execute("SELECT 1 FROM messages WHERE id=(SELECT message_id FROM operations WHERE id=%s) FOR UPDATE", (op_id,))

def _unknown(db, ws, op_id):
    """The provider gave no answer. This also reopens an operation that reconcile closed as 'absent' while the request was still running."""
    with db.scope(ws) as c:
        _lock(c, op_id)
        op = c.execute("SELECT * FROM operations WHERE id=%s", (op_id,)).fetchone()
        if op["state"] == "not_executed":
            budget.cancel_operations(c, "MESSAGE_MAY_BE_SENT", "message_id=%s", (op["message_id"],))
            other = c.execute("SELECT 1 FROM operations WHERE message_id=%s AND state IN ('dispatched','confirmed','outcome_unknown')", (op["message_id"],)).fetchone()
            events.audit(c, ws, "operations", "late_unknown", "review", ["DUPLICATE_SEND_SUSPECTED" if other else "REOPENED"], op_id)
            if other: return _book(c, ws, op)  # both may have gone out, so both cost
            if op["reservation_id"]: budget.hold_again(c, op["reservation_id"])
        c.execute("UPDATE operations SET state='outcome_unknown', reasons='{PROVIDER_RESULT_UNKNOWN}', settle_from=clock_timestamp() WHERE id=%s AND state IN ('dispatched','not_executed','outcome_unknown')", (op_id,))
        events.emit(c, ws, "communication.unknown", op_id)

def _book(c, ws, op):
    if not op["reservation_id"]: return
    r = c.execute("SELECT amount_minor FROM budget_reservations WHERE id=%s", (op["reservation_id"],)).fetchone()
    if not budget.settle(c, op["reservation_id"], r["amount_minor"]): budget.block(c, op["reservation_id"]); events.audit(c, ws, "operations", "cost", "review", ["COST_ABOVE_LIMIT_NOT_BOOKED"], op["id"])

def _late_success(c, ws, op_id, ref):
    """The provider reports success for an operation already closed as not executed. Record the truth, never hide it."""
    op = c.execute("SELECT * FROM operations WHERE id=%s", (op_id,)).fetchone()  # its message is locked by _finish
    if op["state"] != "not_executed": return op["state"]
    budget.cancel_operations(c, "MESSAGE_ALREADY_SENT", "message_id=%s", (op["message_id"],))
    other = c.execute("SELECT 1 FROM operations WHERE message_id=%s AND state IN ('dispatched','confirmed','outcome_unknown')", (op["message_id"],)).fetchone()
    c.execute("UPDATE messages SET status='sent' WHERE id=%s", (op["message_id"],))
    if not other: c.execute("UPDATE operations SET state='confirmed', provider_ref=%s, reasons='{LATE_SUCCESS}' WHERE id=%s", (ref, op_id))
    events.audit(c, ws, "operations", "late_success", "review", ["DUPLICATE_SEND_SUSPECTED" if other else "CLOSED_TOO_EARLY"], op_id)
    _book(c, ws, op)
    return "confirmed" if not other else "not_executed"

def _finish(db, ws, op_id, happened, ref=None, asked=None):
    """asked: settle_from as it was before the provider was asked. An "absent" from before a newer result is worthless."""
    with db.scope(ws) as c:
        _lock(c, op_id)
        if not happened and c.execute("SELECT settle_from s FROM operations WHERE id=%s", (op_id,)).fetchone()["s"] != asked: return "outcome_unknown"
        op = c.execute("UPDATE operations SET state=%s, provider_ref=%s WHERE id=%s AND state IN ('dispatched','outcome_unknown') RETURNING *",
                       ("confirmed" if happened else "not_executed", ref, op_id)).fetchone()
        if not op:
            return _late_success(c, ws, op_id, ref) if happened else None
        if happened:
            c.execute("UPDATE messages SET status='sent' WHERE id=%s", (op["message_id"],))
            events.emit(c, ws, "communication.confirmed", op_id)
        if happened: _book(c, ws, op)
        elif op["reservation_id"]: budget.release(c, op["reservation_id"])
        return op["state"]

SETTLE_AFTER = 900.0  # seconds; a slow request may still arrive before

def settle_by_person(db, ws, op_id, sent):
    """The provider never answered, and a person has looked into the mailbox. Writes down what they saw; sends nothing, now or later. "Not there" is refused while the request may still be on its way."""
    from ..guardian.senders import UNCLEAR
    with db.scope(ws) as c:
        op = c.execute(f"SELECT {UNCLEAR} unclear, settle_from, coalesce(settle_from,dispatched_at)<=clock_timestamp()-make_interval(secs=>%s) settled FROM operations o WHERE id=%s", (SETTLE_AFTER, op_id)).fetchone()
        if not op: raise CmeError("not_found", "operation")
        # "Not there" was a person's word; a person who finds the message after all may say so. Any other closed operation stays closed.
        again = sent and c.execute("SELECT 1 FROM operations o WHERE o.id=%s AND o.state='not_executed' AND EXISTS (SELECT 1 FROM audit a WHERE a.action='operation.settle' AND a.ref=o.id::text)", (op_id,)).fetchone()
        if not op["unclear"] and not again: raise CmeError("conflict", "the result is known, or the message is just being sent")
        if not sent and not op["settled"]: raise CmeError("conflict", "too early: it may still arrive")
    state = _finish(db, ws, op_id, sent, "seen by a person" if sent else None, op["settle_from"])
    if state not in ("confirmed", "not_executed"): raise CmeError("conflict", "a newer result came in between")
    with db.scope(ws) as c: events.audit(c, ws, "user", "operation.settle", "allow", ["sent" if sent else "not sent"], op_id)
    return state

def reconcile(db, ws, provider, stale_after=60.0, settle_after=SETTLE_AFTER):
    """Ask the provider what happened. Never send again. No answer means it stays unknown.
    'absent' is believed only after settle_after seconds, because a slow request may still arrive."""
    with db.scope(ws) as c:
        c.execute("UPDATE operations SET state='outcome_unknown', reasons='{WORKER_LOST_AFTER_DISPATCH}' WHERE state='dispatched' AND dispatched_at<clock_timestamp()-make_interval(secs=>%s)", (stale_after,))
        ops = c.execute("SELECT id, idempotency_key, settle_from, coalesce(settle_from,dispatched_at)<=clock_timestamp()-make_interval(secs=>%s) settled FROM operations WHERE state='outcome_unknown' AND mode=%s", (settle_after, provider.mode)).fetchall()
    out = {}
    for op in ops:
        try: r = provider.lookup(op["idempotency_key"])
        except Exception: r = None  # one failing question must not hold up the others
        if r == "absent" and not op["settled"]: r = None
        if r is not None and _finish(db, ws, op["id"], r == "found", "reconciled" if r == "found" else None, op["settle_from"]) == "outcome_unknown": r = None
        with db.scope(ws) as c: out[str(op["id"])] = c.execute("SELECT state FROM operations WHERE id=%s", (op["id"],)).fetchone()["state"] if r is not None else "outcome_unknown"  # what stands there now: a person may have settled it while the provider was asked
    return out
