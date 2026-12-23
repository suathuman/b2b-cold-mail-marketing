"""How much a sender may send today, and when it stops by itself. The numbers are own start values: no official source gives any for one mailbox.
Nothing here raises a limit or ends a pause. Only a person does."""
from datetime import timedelta
from ..db import EFFECT_LOCK
from ..errors import CmeError
from . import policy as G
from ..core import budget, events

WEEKS, CAP, YOUNG_DAYS = (3, 5, 8, 12, 15, 15), 20, 30
WINDOW, BOUNCES = 50, 2

def daily_limit(s, today):
    """New messages allowed today. None: no ramp was set for this sender."""
    if not s["ramp_start"]: return None
    if today < s["ramp_start"] or not s["domain_since"] or today - s["domain_since"] < timedelta(days=YOUNG_DAYS): return 0
    week = (today - s["ramp_start"]).days // 7
    cap = s["daily_cap"] or CAP
    return min(WEEKS[week], cap) if week < len(WEEKS) else cap

def required(s): return [] if s["ramp_start"] else [(G.DENY, "SENDER_RAMP_MISSING")]

# One mailbox can have several profiles (another name or postal address). Limit, pause and ramp belong to the mailbox.
BOX = "(SELECT p.id FROM sender_profiles p WHERE (p.workspace_id,lower(p.email))=(SELECT q.workspace_id,lower(q.email) FROM sender_profiles q WHERE q.id=%s))"
LEFT = "state IN ('dispatched','confirmed','outcome_unknown')"

# The same domain, or one above or below the other. Two sisters (a.firm.com, b.firm.com) are not recognised: that needs the list of public suffixes.
_D = lambda x: f"split_part(lower({x}.email),'@',2)"
KIN = f"({_D('p')}={_D('q')} OR right({_D('p')},length({_D('q')})+1)='.'||{_D('q')} OR right({_D('q')},length({_D('p')})+1)='.'||{_D('p')})"
BY_DOMAIN = "DOMAIN_REFUSED_BY_POLICY_5_7"
OWN = "REFUSED_BY_POLICY_5_7"; FAMILY = [BY_DOMAIN, OWN]  # one refusal, seen from the mailbox it hit and from the others of the domain
# A reason that came while the mailbox was stopped already waits in also_paused (migration 041), so the refusal is found there too.
REFUSED = "q.health='paused' AND (q.pause_reason IN ('DOMAIN_REFUSED_BY_POLICY_5_7','REFUSED_BY_POLICY_5_7') OR q.also_paused && ARRAY['DOMAIN_REFUSED_BY_POLICY_5_7','REFUSED_BY_POLICY_5_7'])"
HAS = "EXISTS (SELECT 1 FROM unnest(array_prepend(p.pause_reason,p.also_paused)) r WHERE r=ANY(%s) OR %s AND starts_with(r,'BOUNCES_'))"
# A send whose result nobody knows, also one whose worker died. A fresh one is still under way: two workers do not hold each other.
UNCLEAR = "(o.state='outcome_unknown' OR o.state='dispatched' AND o.dispatched_at<clock_timestamp()-interval '2 minutes')"
# The same, seen by whoever holds the lock of the mailbox: nobody else can be at the provider then. So a send that has started (sending_since, migration 043) and has no result lost its session, however fresh it is.
# Without the lock this must not be asked, to settle a send or to list it for a person: the message may simply be on its way.
LEFT_ALONE = "(o.state='outcome_unknown' OR o.state='dispatched' AND (o.sending_since IS NOT NULL OR o.dispatched_at<clock_timestamp()-interval '2 minutes'))"

def findings(c, s, message_id, gate):
    """Findings for one message. At gate 2 the mailbox is locked, so two sends at once cannot both take the last place of the day."""
    today = c.execute("SELECT current_date d").fetchone()["d"]; n = daily_limit(s, today)
    if gate == 2: c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"sender:{s['workspace_id']}:{s['email'].lower()}",))
    # one send without an answer: something is wrong with this mailbox, and the next one could end the same way
    wait = [(G.PAUSE, "SENDER_RESULT_UNKNOWN")] if c.execute(f"SELECT 1 FROM operations o WHERE o.sender_id IN {BOX} AND o.message_id IS DISTINCT FROM %s AND {LEFT_ALONE if gate == 2 else UNCLEAR}", (s["id"], message_id)).fetchone() else []
    if n is None: return wait
    used = c.execute(f"SELECT count(*) n FROM operations WHERE sender_id IN {BOX} AND message_id IS DISTINCT FROM %s AND {LEFT} AND dispatched_at>=current_date", (s["id"], message_id)).fetchone()["n"]
    return wait + ([(G.PAUSE, "SENDER_DAILY_LIMIT")] if used >= n else [])

def profile(c, ws, s):
    """The profile with exactly this name and address. A new one of a known mailbox takes over its limits and its pause."""
    if x := c.execute("SELECT id FROM sender_profiles WHERE email=%s AND name=%s AND postal_address=%s AND jurisdiction=%s", (s["email"], s["name"], s["postal_address"], s["country"])).fetchone(): return x["id"]
    new = c.execute("INSERT INTO sender_profiles(workspace_id,name,email,postal_address,jurisdiction,auth_ok,provider_allows_outreach) VALUES (%s,%s,%s,%s,%s,true,true) RETURNING id", (ws, s["name"], s["email"], s["postal_address"], s["country"])).fetchone()["id"]
    c.execute("""UPDATE sender_profiles n SET (health,pause_reason,also_paused,domain_since,ramp_start,daily_cap,auth_ok,credential_revoked,provider_allows_outreach)=
        (SELECT o.health,o.pause_reason,o.also_paused,o.domain_since,o.ramp_start,o.daily_cap,o.auth_ok,o.credential_revoked,o.provider_allows_outreach FROM sender_profiles o WHERE o.workspace_id=n.workspace_id AND lower(o.email)=lower(n.email) AND o.id<>n.id ORDER BY o.health='ok', o.credential_revoked DESC, o.ramp_start DESC NULLS LAST LIMIT 1)
        WHERE n.id=%s AND EXISTS (SELECT 1 FROM sender_profiles o WHERE o.workspace_id=n.workspace_id AND lower(o.email)=lower(n.email) AND o.id<>n.id)""", (new,))
    # a mailbox nobody used before does not get round the stop of its domain; one that a person has released keeps that
    if c.execute(f"UPDATE sender_profiles p SET health='paused', pause_reason=%s WHERE p.id=%s AND p.health='ok' AND NOT EXISTS (SELECT 1 FROM sender_profiles o WHERE o.workspace_id=p.workspace_id AND lower(o.email)=lower(p.email) AND o.id<>p.id) AND EXISTS (SELECT 1 FROM sender_profiles q WHERE q.workspace_id=p.workspace_id AND q.id<>p.id AND {REFUSED} AND {KIN})", (BY_DOMAIN, new)).rowcount: events.audit(c, ws, "guardian", "sender.pause", "deny", [BY_DOMAIN], new)
    return new

def pause(c, ws, sender_id, reason):
    """Holds everything of this mailbox that has not left yet. A mailbox that is stopped already keeps its reason, and the new one waits behind it: a person ends each. The caller holds the effect lock."""
    new = c.execute(f"UPDATE sender_profiles SET health='paused', pause_reason=%s WHERE id IN {BOX} AND health<>'paused' RETURNING 1 x", (reason, sender_id)).fetchall()
    if new: events.audit(c, ws, "guardian", "sender.pause", "deny", [reason], sender_id)
    _behind(c, ws, f"p.id IN {BOX}", sender_id, reason); return bool(new)

def _behind(c, ws, where, sender_id, reason):
    """Writes the reason behind the pause that is there. Not twice, not one more undeliverable address after another, and the refusal of a domain once for a mailbox."""
    for r in c.execute(f"UPDATE sender_profiles p SET also_paused=array_append(p.also_paused,%s) WHERE {where} AND p.health='paused' AND NOT {HAS} RETURNING p.id", (reason, sender_id, FAMILY if reason in FAMILY else [reason], reason.startswith("BOUNCES_"))).fetchall():
        events.audit(c, ws, "guardian", "sender.pause", "deny", [reason, "BEHIND_ANOTHER_PAUSE"], r["id"])

def pause_domain(c, ws, sender_id):
    """A refusal for policy reasons is about the name of the domain, not about one mailbox. A pause that was there before keeps its reason, and this one waits behind it."""
    for r in c.execute(f"UPDATE sender_profiles p SET health='paused', pause_reason=%s FROM sender_profiles q WHERE q.id=%s AND p.workspace_id=q.workspace_id AND p.health<>'paused' AND {KIN} RETURNING p.id", (BY_DOMAIN, sender_id)).fetchall(): events.audit(c, ws, "guardian", "sender.pause", "deny", [BY_DOMAIN], r["id"])
    _behind(c, ws, f"p.id IN (SELECT p.id FROM sender_profiles p JOIN sender_profiles q ON q.id=%s AND p.workspace_id=q.workspace_id AND {KIN})", sender_id, BY_DOMAIN)

def after_reply(c, ws, message_id, writer, cls, refused=None):
    """A complaint stops the sender at once, undeliverable addresses when there are too many of them. Without a thread the last message to the writer counts."""
    if cls not in ("complaint", "bounce"): return
    last = lambda where, x: c.execute(f"SELECT o.sender_id s FROM operations o JOIN messages m ON m.id=o.message_id JOIN contacts k ON k.id=m.contact_id WHERE {where} AND o.sender_id IS NOT NULL AND o.{LEFT} ORDER BY o.dispatched_at DESC LIMIT 1", (x,)).fetchone()
    x = (message_id and last("o.message_id=%s", message_id)) or (cls == "complaint" and last("k.address_hash=%s", writer))
    if not x: return
    if cls == "complaint" or refused: pause(c, ws, x["s"], "COMPLAINT" if cls == "complaint" else "REFUSED_BY_POLICY_" + refused); refused == "5_7" and pause_domain(c, ws, x["s"]); return
    n = c.execute(f"""SELECT count(DISTINCT r.message_id) n FROM replies r JOIN (SELECT message_id FROM operations WHERE sender_id IN {BOX} AND {LEFT} ORDER BY dispatched_at DESC LIMIT %s) o ON o.message_id=r.message_id WHERE r.class='bounce'
        AND r.received_at>coalesce((SELECT max(at) FROM audit WHERE ref IN (SELECT b.id::text FROM {BOX} b) AND action='sender.resume'),'-infinity')""", (x["s"], WINDOW, x["s"])).fetchone()["n"]
    if n >= BOUNCES: pause(c, ws, x["s"], f"BOUNCES_{n}_OF_LAST_{WINDOW}")

def resume(c, ws, sender_id, why):
    """Ends one pause. If another reason came meanwhile (the domain was refused while a complaint was open, say), that one takes its place and is ended on its own."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    was = c.execute(f"SELECT also_paused a FROM sender_profiles WHERE id IN {BOX} AND health='paused' ORDER BY cardinality(also_paused) DESC LIMIT 1", (sender_id,)).fetchone()
    if not was: raise CmeError("conflict", "this sender is not paused")
    c.execute(f"UPDATE sender_profiles SET health=%s, pause_reason=%s, also_paused=%s::text[] WHERE id IN {BOX} AND health='paused'", ("paused" if was["a"] else "ok", was["a"][0] if was["a"] else None, was["a"][1:], sender_id))
    events.audit(c, ws, "user", "sender.resume", "allow", [why, *was["a"][:1]], sender_id)

def set_ramp(c, ws, sender_id, domain_since, start, cap):
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); today = c.execute("SELECT current_date d").fetchone()["d"]
    old = c.execute("SELECT ramp_start r FROM sender_profiles WHERE id=%s", (sender_id,)).fetchone()
    if not old: raise CmeError("not_found", "sender")
    if domain_since > today or start < today and start != old["r"]: raise CmeError("invalid_schema", "the domain exists since a day in the past, and the ramp starts today or later or stays as it is")
    c.execute(f"UPDATE sender_profiles SET domain_since=%s, ramp_start=%s, daily_cap=%s WHERE id IN {BOX}", (domain_since, start, cap, sender_id))
    events.audit(c, ws, "user", "sender.ramp", "allow", [f"domain since {domain_since}, start {start}, at most {cap}"], sender_id)

def overview(c):
    out = []; today = c.execute("SELECT current_date d").fetchone()["d"]
    for s in c.execute(f"SELECT s.*, (SELECT count(*) FROM operations o JOIN sender_profiles p ON p.id=o.sender_id WHERE p.workspace_id=s.workspace_id AND lower(p.email)=lower(s.email) AND o.{LEFT} AND o.dispatched_at>=current_date) used FROM sender_profiles s ORDER BY s.name, s.id").fetchall():
        out.append({k: s[k] for k in ("id", "name", "email", "health", "pause_reason", "also_paused", "domain_since", "ramp_start", "daily_cap", "credential_revoked")} | dict(sent_today=s["used"], limit_today=daily_limit(s, today)))
    return out
