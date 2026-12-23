"""Contact import and deletion. A deleted or suppressed person cannot come back through an import."""
from psycopg.types.json import Jsonb
import html, re, unicodedata
from urllib.parse import quote, unquote
import yaml
from ..core import budget, events
from ..db import EFFECT_LOCK, ROOT
from . import company
from .policy import address_hash, address_hashes, one_address, suppress

def import_contact(c, ws, email, company, jurisdiction, recipient_type="unknown", mx_found=None, mailbox_verified=False):
    """Country and type decide the legal rule. If a second source disagrees, the contact is held until a person decides."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # also puts parallel imports in a row
    email = one_address(email) or email; h = address_hash(email)
    if c.execute("SELECT 1 FROM suppressions WHERE address_hash=ANY(%s)", (address_hashes(email),)).fetchone(): return dict(status="reimport_blocked", id=None)
    old = c.execute("SELECT id, jurisdiction, recipient_type FROM contacts WHERE address_hash=%s", (h,)).fetchone()
    if old and (old["jurisdiction"], old["recipient_type"]) != (jurisdiction, recipient_type):
        c.execute("UPDATE contacts SET needs_person=CASE WHEN needs_person IS NULL OR needs_person LIKE 'data_conflict%%' THEN coalesce(needs_person,'data_conflict') ELSE 'data_conflict+'||needs_person END WHERE id=%s", (old["id"],))
        budget.cancel_operations(c, "CONTACT_DATA_CONFLICT", "message_id IN (SELECT id FROM messages WHERE contact_id=%s)", (old["id"],))
        events.audit(c, ws, "contacts", "contact.conflict", "review", [f"stored={old['jurisdiction']}/{old['recipient_type']}", f"new={jurisdiction}/{recipient_type}"], old["id"])
        return dict(status="data_conflict", id=old["id"])
    st = "verified" if mailbox_verified else "unverified"  # an MX record alone proves no mailbox
    r = c.execute("INSERT INTO contacts(workspace_id,email,address_hash,company,jurisdiction,recipient_type,address_status) VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,address_hash) DO UPDATE SET company=excluded.company RETURNING id, address_status", (ws, email, h, company, jurisdiction, recipient_type, st)).fetchone()
    return dict(status=r["address_status"], id=r["id"])

ADDRESS = re.compile(r"[^\s<>\"(),;:\[\]{}|\\=@＠]{1,200}(?:@|＠|%40)[^\W_](?:[\w.-]{0,250}\w)?", re.I)
def _plain(x): return unicodedata.normalize("NFKC", x).lower().replace("i\u0307", "i")
def _forms(raw):
    """Every address that a piece of text around an @ can stand for. One rule for the live deletion and for the restore.
    A sign before the address is punctuation, except . _ - + & ' between letters, which belong to addresses (o'brien@, a.smith@). A slash separates, as in links."""
    out = set()
    for x in {unicodedata.normalize("NFC", unquote(raw)), _plain(unquote(raw))}:
        x = x.replace("＠", "@"); local, _, dom = x.rpartition("@"); starts = {0}
        for m in re.finditer(r"[^\w.+'&\u0300-\u036f-]+|\.{2,}", local): starts.add(m.end())
        for k in starts:
            one = local[k:]; bare = re.sub(r"^[\W_]+", "", one)
            out |= {f"{a}@{d}" for a in (one, bare) if a for d in (dom, dom.rstrip("_-.'"), dom.split("..")[0])}
    return out

def scrubber(emails):
    """Replace these addresses in a text, also in quotes, links, after punctuation or percent-encoded. Another address that only contains one of them stays.
    Not found: an address with a letter or apostrophe directly before it (l'ann@); delete_person counts such places."""
    targets = {f"{a}@{_plain(x)}" for e in map(_plain, emails) for a, _, d in [e.strip().rpartition("@")] for x in _domains(d)}  # müller.ch and xn--mller-kva.ch
    def one(m):
        f = _forms(m[0])
        if m.start() and m.string[m.start() - 1] == "\\": f |= _forms(m[0][1:])  # "\\n" written out before the address
        return "[deleted]" if f & targets else m[0]
    def clean(v, depth=0):
        if depth > 100: return "[deleted]" if any(ADDRESS.sub(one, x) != x for x in _strings(v)) else v  # old data can be nested without end
        if isinstance(v, str): return ADDRESS.sub(one, v)
        if isinstance(v, list): return [clean(x, depth + 1) for x in v]
        if not isinstance(v, dict): return v
        out = {}
        for k, x in v.items():
            k = new = clean(k); i = 2
            while new in out: new, i = f"{k} {i}", i + 1  # two addresses as keys: keep both values
            out[new] = clean(x, depth + 1)
        return out
    return clean

def _strings(v):
    todo = [v]
    while todo:
        x = todo.pop()
        if isinstance(x, str): yield x
        elif isinstance(x, dict): todo += [*x, *x.values()]
        elif isinstance(x, list): todo += x

def _domains(d):
    """Ways to write one domain: plain, punycode, percent-encoded."""
    out = {d, quote(d).lower()}
    for f in (lambda: d.encode("idna").decode(), lambda: d.encode().decode("idna")):
        try: out.add(f())
        except UnicodeError: pass
    return out

def _trace(emails):
    """Finds places where the address may still stand in a form that is not removed: HTML codes, repeated encoding, punycode, 'ann (at) x.ch'. For counting only."""
    pat = []
    for e in map(_plain, emails):
        a, _, d = e.strip().rpartition("@")
        if a: pat.append(re.escape(a) + r"[^\n]{0,12}?(?:" + "|".join(re.escape(_plain(unquote(x))) for x in _domains(d)) + ")")
    rx = re.compile("|".join(pat) or r"(?!)")
    def near(v):
        t = "\n".join(_strings(v))
        for _ in range(3): t = html.unescape(unquote(t))
        return bool(rx.search(_plain(t).replace("\\u0040", "@").replace("\\", "")))
    return near

def scrub_deleted(c, known=()):
    """After a restore: remove the contacts just deleted (known: workspace, address) and every address in the tasks whose hash is on the list of deleted people, also when no contact was stored."""
    gone = {(r["workspace_id"], r["address_hash"]) for r in c.execute("SELECT workspace_id, address_hash FROM suppressions WHERE kind='deleted'").fetchall()}; hit = {}
    for w, e in known: hit.setdefault(w, set()).add(e)
    for t in c.execute("SELECT workspace_id w, input, output, error_detail FROM tasks WHERE workspace_id=ANY(%s)", (list({w for w, _ in gone}),)).fetchall():
        for x in _strings([t["input"], t["output"], t["error_detail"]]):
            for m in ADDRESS.finditer(x):
                for e in _forms(m[0]) | (_forms(m[0][1:]) if m.start() and x[m.start() - 1] == "\\" else set()):
                    if any((t["w"], h) in gone for h in address_hashes(e)): hit.setdefault(t["w"], set()).add(e)
    for w, emails in hit.items():
        if near := scrub_tasks(c, w, emails)[1]: events.audit(c, w, "backup", "person.similar_left", "review", [f"tasks={near}"]); print(f"look at {near} task records: an address like a deleted one may still stand there")

def scrub_tasks(c, ws, emails):
    """A task that was about this person loses its whole input and result, and does not run any more. That does not depend on finding the address in a text.
    In all other tasks the address is searched as text. Returns the changed records and the records where the same letters still stand: another person, or a form that was not understood."""
    hashes = [address_hash(e) for e in emails]; n = near = 0; whole = []
    for t in c.execute("SELECT id, input->'recipient'->>'email' e, goal_id FROM tasks WHERE workspace_id=%s AND input->'recipient' ? 'email'", (ws,)).fetchall():
        if t["e"] and address_hash(t["e"]) in hashes: whole.append(t["id"])
    if whole: n = c.execute("""UPDATE tasks SET input='{"deleted": true}', output=CASE WHEN output IS NULL THEN NULL ELSE '{"deleted": true}'::jsonb END, error_detail=NULL,
        error_code=CASE WHEN status IN ('completed','failed','blocked','cancelled') THEN error_code ELSE 'person_deleted' END, status=CASE WHEN status IN ('completed','failed','blocked','cancelled') THEN status ELSE 'cancelled' END WHERE id=ANY(%s)""", (whole,)).rowcount
    clean, trace = scrubber(emails), _trace(emails); like = lambda x: "%" + re.sub(r"([\\%_])", r"\\\1", x) + "%"
    dom = [like(x) for e in map(_plain, emails) for a, _, d in [e.strip().rpartition("@")] for x in (*_domains(d), *([a] if len(a) > 2 else []))]
    for t in c.execute("SELECT id, input, output, error_detail FROM tasks WHERE workspace_id=%(w)s AND (input::text ILIKE ANY(%(d)s) OR output::text ILIKE ANY(%(d)s) OR error_detail ILIKE ANY(%(d)s)) ORDER BY id FOR UPDATE", dict(w=ws, d=dom)).fetchall():
        new = [clean(t[k]) for k in ("input", "output", "error_detail")]
        if isinstance(t["input"], dict) and isinstance(t["input"].get("recipient"), dict) and "email" in t["input"]["recipient"]: new[0]["recipient"]["email"] = t["input"]["recipient"]["email"]  # decided by hash above, never by text
        near += trace(new)
        if new == [t["input"], t["output"], t["error_detail"]]: continue
        c.execute("UPDATE tasks SET input=%s, output=%s, error_detail=%s WHERE id=%s", (Jsonb(new[0]), None if new[1] is None else Jsonb(new[1]), new[2], t["id"])); n += 1
    return n, near

def rehash(c):
    """After an update: contacts whose hash an older version made get today's hash, and their opt-outs and consents with them. Changes nothing when all are current. Needs the owner, in one transaction."""
    n = 0; said = {(r["w"], r["h"]) for r in c.execute("SELECT workspace_id w, address_hash h FROM suppressions").fetchall()}
    for k in c.execute("SELECT id, workspace_id w, email, address_hash h FROM contacts ORDER BY id").fetchall():
        new, *old = address_hashes(k["email"])
        if any((k["w"], h) in said for h in old):  # also when the contact itself is current: after a restore an opt-out can come from a database that was never updated
            c.execute("INSERT INTO suppressions(workspace_id,address_hash,kind,created_at) SELECT workspace_id,%s,kind,created_at FROM suppressions WHERE workspace_id=%s AND address_hash=ANY(%s) ON CONFLICT DO NOTHING", (new, k["w"], old))
            c.execute("UPDATE consents SET revoked_at=now() WHERE workspace_id=%s AND address_hash=%s AND revoked_at IS NULL", (k["w"], new))
        if k["h"] == new or k["h"] not in old: continue
        c.execute("UPDATE consents SET address_hash=%s WHERE workspace_id=%s AND address_hash=ANY(%s)", (new, k["w"], old))
        if c.execute("SELECT 1 FROM suppressions WHERE workspace_id=%s AND address_hash=%s", (k["w"], new)).fetchone(): c.execute("UPDATE consents SET revoked_at=now() WHERE workspace_id=%s AND address_hash=%s AND revoked_at IS NULL", (k["w"], new))
        if x := c.execute("SELECT id FROM contacts WHERE workspace_id=%s AND address_hash=%s", (k["w"], new)).fetchone(): _join(c, k["id"], x["id"])
        else: c.execute("UPDATE contacts SET address_hash=%s WHERE id=%s", (new, k["id"])); n += 1
    return n

def one_hold(*marks, clash=False):
    """The marks of several records of one person as one: a contradiction in the data stays, and what a person wrote goes before what a machine reported."""
    from ..sales.replies import ANSWERS
    parts = sorted((y for x in marks for y in (x or "").split("+") if y and y not in ("data_conflict", "stored_twice")), key=lambda y: (y not in ANSWERS, y != "unclear_notice"))
    return "+".join((["data_conflict"] if clash or any("data_conflict" in (x or "") for x in marks) else []) + parts[:1]) or None

def _join(c, old, new):
    """One person stored twice becomes one record: messages, holds and origins move to the one with today's hash, so every rule that counts sees the whole history. What held or stopped either record holds the one that stays.
    The recipient of a message is fixed by a trigger. It is switched off for this one step, inside the transaction and under the lock of the table; only the owner of the database can do that."""
    o, n = (c.execute("SELECT * FROM contacts WHERE id=%s", (x,)).fetchone() for x in (old, new))
    clash = (o["jurisdiction"], o["recipient_type"]) != (n["jurisdiction"], n["recipient_type"])
    dead = n["address_status"] == "invalid" or o["address_status"] == "invalid" and o["needs_person"] != "stored_twice"  # that mark was set by an older version, not by the mail system
    c.execute("ALTER TABLE messages DISABLE TRIGGER message_identity_fixed"); c.execute("UPDATE messages SET contact_id=%s WHERE contact_id=%s", (new, old)); c.execute("ALTER TABLE messages ENABLE TRIGGER message_identity_fixed")
    c.execute("UPDATE company_holds SET contact_id=%s WHERE contact_id=%s", (new, old))
    c.execute("INSERT INTO contact_origins(workspace_id,contact_id,kind,locator,collected_on,recorded_at) SELECT workspace_id,%s,kind,locator,collected_on,recorded_at FROM contact_origins WHERE contact_id=%s ON CONFLICT DO NOTHING", (new, old))
    c.execute("UPDATE contacts SET needs_person=%s, address_status=CASE WHEN %s THEN 'invalid' ELSE address_status END, created_at=least(created_at,%s), not_before=greatest(not_before,%s), back_on=greatest(back_on,%s) WHERE id=%s", (one_hold(n["needs_person"], o["needs_person"], clash=clash), dead, o["created_at"], o["not_before"], o["back_on"], new))
    c.execute("INSERT INTO audit(workspace_id,at,actor,action,decision,reasons,ref) SELECT workspace_id,at,actor,action,decision,array_append(reasons,'joined'),%s FROM audit WHERE action='contact.release' AND ref=%s ORDER BY id", (str(new), str(old)))  # what a person released stays released; the first entry stays too
    c.execute("DELETE FROM contacts WHERE id=%s", (old,)); events.audit(c, n["workspace_id"], "operator", "contact.join", "allow", [f"from={old}"], new)

def held(c):
    """Everybody who waits for a decision, with or without a message."""
    return c.execute("SELECT id, email, company, jurisdiction country, recipient_type, needs_person, back_on, not_before FROM contacts k WHERE needs_person IS NOT NULL ORDER BY created_at LIMIT 200").fetchall()

def delete_person(c, ws, email):
    """Remove the person and the message texts; keep only a keyed hash that prevents a new import."""
    email = one_address(email) or email; h = address_hash(email)
    suppress(c, ws, h, "deleted"); company.before_delete(c, ws, h)
    c.execute("UPDATE objections SET note='' WHERE note<>'' AND opportunity_id IN (SELECT m.opportunity_id FROM messages m JOIN contacts k ON k.id=m.contact_id WHERE k.address_hash=ANY(%s))", (address_hashes(email),))  # a note about this company can name the person
    known = [r["email"] for r in c.execute("DELETE FROM contacts WHERE address_hash=ANY(%s) RETURNING email", (address_hashes(email),)).fetchall()]; c.execute("DELETE FROM consents WHERE address_hash=%s", (h,))
    n, near = scrub_tasks(c, ws, {email, *known})
    return dict(contacts=len(known), task_records=n, similar_left=near)

def old_data(c):
    """What a person should look at. Reads only."""
    p = yaml.safe_load((ROOT / "policies/retention.yaml").read_text()); days = p["recheck_days"]
    people = c.execute("""SELECT * FROM (SELECT k.id, k.email, k.company, k.created_at, greatest(k.created_at,(SELECT max(o.dispatched_at) FROM operations o JOIN messages m ON m.id=o.message_id WHERE m.contact_id=k.id),
        (SELECT max(r.received_at) FROM replies r JOIN messages m ON m.id=r.message_id WHERE m.contact_id=k.id)) last_activity FROM contacts k) x WHERE last_activity<now()-make_interval(days=>%s) ORDER BY last_activity LIMIT 200""", (p["contact_review_days"],)).fetchall()
    stale = {s: n for s, d in days.items() if (n := c.execute("SELECT count(*) n FROM (SELECT e.entity, greatest(max(e.observed_at),max(n.read_at)) t FROM evidence e LEFT JOIN notice_reads n ON n.source_locator=e.source_locator WHERE e.source_id=%s GROUP BY 1) x WHERE t<now()-make_interval(days=>%s)", (s, d)).fetchone()["n"])}
    return dict(contact_review_days=p["contact_review_days"], contacts=people, companies_to_recheck=stale)

def revoke_sender(c, ws, sender_id):
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    c.execute("UPDATE sender_profiles SET credential_revoked=true WHERE id=%s", (sender_id,))
    return budget.cancel_operations(c, "CREDENTIAL_REVOKED", "sender_id=%s", (sender_id,))
