"""One person gets few messages with time between them, whichever product they are about. The numbers are own start values."""
from . import policy as G

GAP_DAYS, MOST = 14, 3  # the research names three messages without an answer as the most

def findings(c, ws, message_id, gate):
    from .senders import LEFT
    m = c.execute("SELECT contact_id p FROM messages WHERE id=%s", (message_id,)).fetchone()
    if gate == 2: c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"person:{ws}:{m['p']}",))
    # Counted from the last release that settled a real answer (see replies.release): then a person has read it and decided. Contradicting data, an absence notice or a restore is no answer.
    r = c.execute(f"""SELECT count(*) n, coalesce(max(o.dispatched_at)>now()-make_interval(days=>%(d)s),false) soon FROM operations o JOIN messages x ON x.id=o.message_id WHERE x.contact_id=%(p)s AND x.id<>%(m)s AND o.{LEFT}
        AND o.dispatched_at>coalesce((SELECT max(a.at) FROM audit a WHERE a.action='contact.release' AND a.ref=%(p)s::text AND 'answer read'=ANY(a.reasons)),'-infinity')""",
        dict(p=m["p"], m=message_id, d=GAP_DAYS)).fetchone()
    return ([(G.DENY, "PERSON_LIMIT_REACHED")] if r["n"] >= MOST else []) + ([(G.PAUSE, "PERSON_CONTACTED_RECENTLY")] if r["soon"] else [])
