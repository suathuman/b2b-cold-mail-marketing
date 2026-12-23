"""Append-only ledger. Contract value, money received, refunds and delivery stay separate."""
from decimal import Decimal, ROUND_HALF_EVEN
from ..errors import CmeError

def record(c, ws, deal_id, kind, provider, event_id, currency, amount_minor, occurred_at):
    """Returns False for an exact repeat. The same number with other contents is refused, never dropped silently. Refunds cannot exceed payments."""
    d = c.execute("SELECT currency FROM deals WHERE id=%s FOR UPDATE", (deal_id,)).fetchone()
    if not d: raise CmeError("scope_mismatch")
    c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"ledger:{ws}:{provider}:{event_id}",))  # two bookings of one number wait for each other
    if old := c.execute("SELECT deal_id, kind, currency, amount_minor FROM ledger WHERE provider=%s AND provider_event_id=%s", (provider, event_id)).fetchone():
        if (str(old["deal_id"]), old["kind"], old["currency"], old["amount_minor"]) != (str(deal_id), kind, currency, amount_minor): raise CmeError("conflict", "this receipt number is already booked with other data")
        return False
    if kind != "payment" and net(c, deal_id).get(currency, 0) < amount_minor: raise CmeError("conflict", "refund above received amount")
    c.execute("INSERT INTO ledger(workspace_id,deal_id,kind,provider,provider_event_id,currency,amount_minor,occurred_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)", (ws, deal_id, kind, provider, event_id, currency, amount_minor, occurred_at))
    return True

def net(c, deal_id):
    return {r["currency"]: int(r["n"]) for r in c.execute("SELECT currency, sum(CASE WHEN kind='payment' THEN amount_minor ELSE -amount_minor END) n FROM ledger WHERE deal_id=%s GROUP BY currency", (deal_id,))}

def status(c, deal_id):
    d = c.execute("SELECT * FROM deals WHERE id=%s", (deal_id,)).fetchone()
    n = net(c, deal_id)
    if d["churned_at"]: return "churn"
    if set(n) - {d["currency"]}: return "finance_review"
    if c.execute("SELECT 1 FROM ledger WHERE deal_id=%s AND kind<>'payment'", (deal_id,)).fetchone(): return "refunded" if n[d["currency"]] == 0 else "partially_refunded"
    got = n.get(d["currency"], 0)
    if got == 0: return "contracted_not_paid" if d["stage"] == "contracted" else "open"
    return "partial_receipt" if got < d["value_minor"] else "collected" if got == d["value_minor"] else "finance_review"

def total(c, currency):
    """Net cash in one currency. A missing exchange rate gives no total instead of a wrong one. Minor units with two decimals."""
    s, missing = 0, set()
    for r in c.execute("SELECT l.*, (SELECT rate FROM fx_rates f WHERE f.base=l.currency AND f.quote=%s AND f.day=(l.occurred_at AT TIME ZONE 'UTC')::date) rate FROM ledger l", (currency,)).fetchall():
        rate = Decimal(1) if r["currency"] == currency else r["rate"]
        if rate is None: missing.add(r["currency"]); continue
        s += int((r["amount_minor"] * rate).quantize(Decimal(1), ROUND_HALF_EVEN)) * (1 if r["kind"] == "payment" else -1)
    return dict(status="finance_review", missing_fx=sorted(missing)) if missing else dict(status="ok", net_minor=s, currency=currency)

def attribute(c, ws, deal_id, source, share):
    """The shares of one deal can never add up to more than 1."""
    c.execute("SELECT 1 FROM deals WHERE id=%s FOR UPDATE", (deal_id,))
    if c.execute("SELECT coalesce(sum(share),0) s FROM attributions WHERE deal_id=%s AND source<>%s", (deal_id, source)).fetchone()["s"] + Decimal(str(share)) > 1: raise CmeError("conflict", "attribution above 100 %")
    c.execute("INSERT INTO attributions VALUES (%s,%s,%s,%s) ON CONFLICT (deal_id,source) DO UPDATE SET share=excluded.share", (ws, deal_id, source, share))
