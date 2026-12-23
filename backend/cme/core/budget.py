"""Atomic budget. The check and the reservation are one UPDATE, so parallel callers cannot overspend."""
from ..errors import CmeError

def reserve(c, ws, budget, key, amount_minor, currency):
    if amount_minor is None or amount_minor <= 0:
        raise CmeError("budget_exhausted", "unknown or non-positive cost estimate")
    old = c.execute("SELECT r.*, b.name, b.currency FROM budget_reservations r JOIN budgets b ON b.id=r.budget_id WHERE key=%s", (key,)).fetchone()
    if old:
        if (old["state"], old["name"], old["currency"], old["amount_minor"]) != ("held", budget, currency, amount_minor):
            raise CmeError("conflict", "reservation key already used")
        return old["id"]
    row = c.execute("UPDATE budgets SET reserved_minor=reserved_minor+%s WHERE name=%s AND currency=%s AND blocked_reason IS NULL AND reserved_minor+spent_minor+%s<=limit_minor RETURNING id",
                    (amount_minor, budget, currency, amount_minor)).fetchone()
    if not row:
        raise CmeError("budget_exhausted", f"{budget}/{currency}")
    return c.execute("INSERT INTO budget_reservations(workspace_id,budget_id,key,amount_minor) VALUES (%s,%s,%s,%s) RETURNING id",
                     (ws, row["id"], key, amount_minor)).fetchone()["id"]

def settle(c, reservation_id, actual_minor):
    """Book the real cost. A cost above the reservation is refused and stays held for review."""
    r = c.execute("SELECT * FROM budget_reservations WHERE id=%s FOR UPDATE", (reservation_id,)).fetchone()
    if r["state"] == "settled":
        return True
    if r["state"] == "released":  # the money was given back too early; book it now if the limit still allows it
        if c.execute("UPDATE budgets SET spent_minor=spent_minor+%s WHERE id=%s AND reserved_minor+spent_minor+%s<=limit_minor", (actual_minor, r["budget_id"], actual_minor)).rowcount != 1: return False
        c.execute("UPDATE budget_reservations SET state='settled', actual_minor=%s WHERE id=%s", (actual_minor, reservation_id))
        return True
    if actual_minor is None or not 0 <= actual_minor <= r["amount_minor"]:
        raise CmeError("conflict", "actual cost unknown or above reservation; reservation kept")
    c.execute("UPDATE budgets SET reserved_minor=reserved_minor-%s, spent_minor=spent_minor+%s WHERE id=%s", (r["amount_minor"], actual_minor, r["budget_id"]))
    c.execute("UPDATE budget_reservations SET state='settled', actual_minor=%s WHERE id=%s", (actual_minor, reservation_id))
    return True

def hold_again(c, reservation_id):
    """The operation may have been executed after all, so its money is reserved again."""
    r = c.execute("SELECT * FROM budget_reservations WHERE id=%s AND state='released' FOR UPDATE", (reservation_id,)).fetchone()
    if not r: return
    if c.execute("UPDATE budgets SET reserved_minor=reserved_minor+%s WHERE id=%s AND reserved_minor+spent_minor+%s<=limit_minor", (r["amount_minor"], r["budget_id"], r["amount_minor"])).rowcount: c.execute("UPDATE budget_reservations SET state='held' WHERE id=%s", (reservation_id,))
    else: block(c, reservation_id)

def block(c, reservation_id):
    c.execute("UPDATE budgets SET blocked_reason='COST_ABOVE_LIMIT' WHERE id=(SELECT budget_id FROM budget_reservations WHERE id=%s)", (reservation_id,))

def cancel_operations(c, reason, where, args):
    """Cancel operations that were not dispatched yet and free their budget in the same transaction."""
    rows = c.execute(f"UPDATE operations SET state='cancelled', reasons=array_append(reasons,%s) WHERE {where} AND state IN ('prepared','held') RETURNING reservation_id", (reason, *args)).fetchall()
    for r in rows:
        if r["reservation_id"]: release(c, r["reservation_id"])
    return len(rows)

def release(c, reservation_id):
    r = c.execute("UPDATE budget_reservations SET state='released' WHERE id=%s AND state='held' RETURNING budget_id, amount_minor", (reservation_id,)).fetchone()
    if r:
        c.execute("UPDATE budgets SET reserved_minor=reserved_minor-%s WHERE id=%s", (r["amount_minor"], r["budget_id"]))
