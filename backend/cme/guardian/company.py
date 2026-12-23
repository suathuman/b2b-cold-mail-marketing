"""One company is one conversation. After an answer nobody else there is written to until a person has decided, and at most one person of a company is written to at a time.
A company is the record of the opportunity, merged records included, never a guess from the mail domain. A message without an opportunity has no company here, so these rules cannot see it."""
from ..core import budget, events
from ..db import EFFECT_LOCK
from ..errors import CmeError
from . import policy as G

QUIET_DAYS = 14  # own start value; other platforms use a day (Instantly) or "until the first person is finished" (Salesforge)
SAME = "SELECT o.id FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE coalesce(k.merged_into,k.id)=%(k)s"
HOLDS = "company_holds h JOIN companies k ON k.id=h.company_id WHERE h.released_at IS NULL"

def of(c, message_id):
    r = c.execute("SELECT coalesce(k.merged_into,k.id) k, m.contact_id FROM messages m JOIN opportunities o ON o.id=m.opportunity_id JOIN companies k ON k.id=o.company_id WHERE m.id=%s", (message_id,)).fetchone()
    return (r["k"], r["contact_id"]) if r else (None, None)

def findings(c, ws, message_id, gate):
    from .senders import LEFT
    k, person = of(c, message_id)
    if not k: return []
    if gate == 2: c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"company:{ws}:{k}",))  # two colleagues at once cannot both pass
    p, out = dict(k=k, p=person, d=QUIET_DAYS), []
    if c.execute(f"SELECT 1 FROM {HOLDS} AND coalesce(k.merged_into,k.id)=%(k)s AND h.contact_id IS DISTINCT FROM %(p)s LIMIT 1", p).fetchone(): out.append((G.REVIEW, "COLLEAGUE_ANSWERED"))
    if c.execute(f"SELECT 1 FROM operations x JOIN messages m ON m.id=x.message_id WHERE m.opportunity_id IN ({SAME}) AND m.contact_id<>%(p)s AND x.{LEFT} AND x.dispatched_at>now()-make_interval(days=>%(d)s) AND x.dispatched_at>coalesce((SELECT max(h.released_at) FROM company_holds h JOIN companies k ON k.id=h.company_id WHERE coalesce(k.merged_into,k.id)=%(k)s),'-infinity') LIMIT 1", p).fetchone(): out.append((G.PAUSE, "COLLEAGUE_CONTACTED_RECENTLY"))
    if c.execute(f"SELECT 1 FROM deals WHERE opportunity_id IN ({SAME}) AND stage NOT IN ('lost','disqualified','cancelled') LIMIT 1", p).fetchone(): out.append((G.REVIEW, "EXISTING_RELATION"))  # in talks, a customer or a former one: people write there, never this machine, and that does not end by itself
    return out  # a person's release also settles what was sent before it

def _written(c, where, args):
    """Companies in which this person was written to."""
    return c.execute(f"SELECT DISTINCT coalesce(k.merged_into,k.id) k, m.contact_id p FROM operations x JOIN messages m ON m.id=x.message_id JOIN contacts t ON t.id=m.contact_id JOIN opportunities o ON o.id=m.opportunity_id JOIN companies k ON k.id=o.company_id WHERE x.state IN ('dispatched','confirmed','outcome_unknown') AND {where}", args).fetchall()

def before_delete(c, ws, address_hash):
    """With the person their messages go, and with them the memory that this company was written to a few days ago. The hold keeps it, without a name."""
    for r in _written(c, "t.address_hash=%s AND x.dispatched_at>now()-make_interval(days=>%s)", (address_hash, QUIET_DAYS)): c.execute("INSERT INTO company_holds(workspace_id,company_id,reason) VALUES (%s,%s,'person_deleted')", (ws, r["k"]))

def after_reply(c, ws, message_id, people, cls):
    """The caller holds the effect lock. An absence notice or an undeliverable mail is no answer. Every company in which one of these people (writer, addressee, as hashes) was written to is held."""
    if cls in ("auto_reply", "bounce", "bounce_temporary", "delivery_notice"): return
    k, person = of(c, message_id) if message_id else (None, None)
    for k, person in sorted(({(k, person)} if k else set()) | {(r["k"], r["p"]) for r in _written(c, "t.address_hash=ANY(%s)", (list(people),))}, key=str): _hold(c, ws, k, person, cls)

def _hold(c, ws, k, person, cls):
    c.execute("INSERT INTO company_holds(workspace_id,company_id,contact_id,reason) VALUES (%s,%s,%s,%s)", (ws, k, person, cls)); events.audit(c, ws, "guardian", "company.hold", "review", [cls], k)  # one row for each answer, so that a release cannot cover one that came later
    budget.cancel_operations(c, "COLLEAGUE_ANSWERED", f"message_id IN (SELECT id FROM messages WHERE opportunity_id IN ({SAME.replace('%(k)s', '%s')}) AND contact_id<>%s)", (k, person))

def open_holds(c):
    return c.execute("SELECT n.id company_id, n.name company, array_agg(DISTINCT h.reason) reasons, min(h.created_at) since, max(h.created_at) latest FROM company_holds h JOIN companies k ON k.id=h.company_id JOIN companies n ON n.id=coalesce(k.merged_into,k.id) WHERE h.released_at IS NULL GROUP BY n.id, n.name ORDER BY since LIMIT 200").fetchall()

def release(c, ws, company_id, why, seen=None):
    """Only a person. It opens the company for colleagues; the person who refused stays suppressed. seen: an answer that came after the list was shown stays held."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    n = c.execute("UPDATE company_holds h SET released_at=clock_timestamp(), released_why=%s FROM companies k WHERE k.id=h.company_id AND coalesce(k.merged_into,k.id)=%s AND h.released_at IS NULL AND h.created_at<=coalesce(%s,'infinity'::timestamptz)", (why, company_id, seen)).rowcount
    if not n: raise CmeError("not_found", "no open hold for this company")
    events.audit(c, ws, "user", "company.release", "allow", [why], company_id)
