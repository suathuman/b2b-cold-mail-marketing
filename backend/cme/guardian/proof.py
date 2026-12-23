"""Where a contact comes from, and whether a consent could be proven. Asked before a live send only; no live send is authorised today, so this cannot open anything.
It checks that the record is complete, not that it is true or lawful: that stays with a person and a lawyer (D-15)."""
from ..core import events
from ..db import EFFECT_LOCK
from ..errors import CmeError
from . import policy as G

KINDS = ("public_register", "public_notice", "company_website", "given_by_person", "bought_list")
GOOD = KINDS[:4]  # a bought list names no source of its own; fines were imposed for such data
CHANNELS = ("double_opt_in", "signed_form", "mail_from_person", "contract", "phone")

def _domain(email): a = G.one_address(email or ""); return a and a.rsplit("@", 1)[1]

def complete(k, sender):
    """A consent names who may write, in which words it was given, and leaves something to show. A phone call leaves nothing."""
    if not k["evidence_ref"].strip() or not k["for_domain"] or k["for_domain"] != _domain(sender["email"]): return False
    return k["channel"] == "contract" if k["basis"] == "existing_customer" else bool((k["wording"] or "").strip()) and k["channel"] in CHANNELS[:3]

def required(c, policy, m, s):
    """Findings for a live message m (with the fields of its contact) from sender s."""
    out, kinds = [], {r["kind"] for r in c.execute("SELECT DISTINCT kind FROM contact_origins WHERE contact_id=%s", (m["contact_id"],))}
    if "bought_list" in kinds: out.append((G.DENY, "CONTACT_ORIGIN_NOT_ALLOWED"))  # a second origin does not wash it clean
    elif not kinds & set(GOOD): out.append((G.DENY, "CONTACT_ORIGIN_MISSING"))
    ks = c.execute("SELECT * FROM consents WHERE address_hash=%s AND revoked_at IS NULL", (m["address_hash"],)).fetchall()
    check = lambda basis: G.jurisdiction_check(policy, m["jurisdiction"], m["recipient_type"], s, basis)
    said = check(G.deciding(ks))
    if ks and said != check(None) and not any(complete(k, s) and check(k["basis"]) == said for k in ks): out.append((G.DENY, "CONSENT_NOT_PROVEN"))
    return out

def add_origin(c, ws, contact_id, kind, locator, collected_on):
    if collected_on > c.execute("SELECT current_date d").fetchone()["d"]: raise CmeError("invalid_schema", "collected on a day in the future")
    if not c.execute("SELECT 1 FROM contacts WHERE id=%s", (contact_id,)).fetchone(): raise CmeError("not_found", "contact")
    new = c.execute("INSERT INTO contact_origins(workspace_id,contact_id,kind,locator,collected_on) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", (ws, contact_id, kind, locator, collected_on)).rowcount
    if new and kind != "synthetic": events.audit(c, ws, "user", "contact.origin", "allow", [kind], contact_id)
    return bool(new)

def add_consent(c, ws, contact_id, basis, channel, wording, given_at, sender_email, evidence_ref):
    """Only a person records a consent. It never lifts an opt-out: who said no has to be asked by a person, not by a record."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    k = c.execute("SELECT email, address_hash h FROM contacts WHERE id=%s", (contact_id,)).fetchone()
    if not k: raise CmeError("not_found", "contact")
    if c.execute("SELECT 1 FROM suppressions WHERE address_hash=ANY(%s)", (G.address_hashes(k["email"]),)).fetchone(): raise CmeError("conflict", "this person does not want to be written to")
    if c.execute("SELECT %s>now() x", (given_at,)).fetchone()["x"]: raise CmeError("invalid_schema", "given in the future")
    row = dict(basis=basis, channel=channel, wording=wording, for_domain=_domain(sender_email), evidence_ref=evidence_ref)
    i = c.execute("INSERT INTO consents(workspace_id,address_hash,basis,evidence_ref,granted_at,wording,channel,for_domain) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id", (ws, k["h"], basis, evidence_ref, given_at, wording, channel, row["for_domain"])).fetchone()["id"]
    events.audit(c, ws, "user", "contact.consent", "allow", [basis, channel], contact_id)
    return dict(id=i, complete=complete(row, dict(email=sender_email)))

def end_consent(c, ws, consent_id):
    """A consent entered by mistake, or taken back without an opt-out. The record stays; it is never opened again, a new one is entered instead."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # no message leaves between the check of this consent and its end
    if not c.execute("SELECT 1 FROM consents WHERE id=%s", (consent_id,)).fetchone(): raise CmeError("not_found", "consent")
    done = bool(c.execute("UPDATE consents SET revoked_at=now() WHERE id=%s AND revoked_at IS NULL", (consent_id,)).rowcount)
    if done: events.audit(c, ws, "user", "contact.consent_end", "allow", [], consent_id)
    return done

def about(c, ws, email):
    """Everything stored about one person, for their question what is held and where it comes from."""
    hs = G.address_hashes(email); q = lambda s, *a: c.execute(s, a).fetchall()
    people = q("SELECT id, email, company, jurisdiction country, recipient_type, address_status, needs_person, back_on, not_before, created_at FROM contacts WHERE address_hash=ANY(%s) ORDER BY created_at", hs); ids = [p["id"] for p in people]
    events.audit(c, ws, "user", "contact.about", "allow", [f"contacts={len(people)}"])  # without the address
    ks = q("SELECT id, basis, channel, wording, for_domain, evidence_ref, granted_at, revoked_at FROM consents WHERE address_hash=ANY(%s) ORDER BY granted_at", hs)
    for k in ks: k["complete"] = complete(k, dict(email=f"x@{k['for_domain']}"))  # for the domain it names
    return dict(contacts=people, origins=q("SELECT kind, locator, collected_on, recorded_at FROM contact_origins WHERE contact_id=ANY(%s) ORDER BY recorded_at", ids),
        consents=ks,
        suppressed=q("SELECT kind, created_at FROM suppressions WHERE address_hash=ANY(%s) ORDER BY created_at", hs),
        messages=q("SELECT m.subject, m.body, m.status, (SELECT max(o.dispatched_at) FROM operations o WHERE o.message_id=m.id AND o.state='confirmed') sent_at, (SELECT max(o.dispatched_at) FROM operations o WHERE o.message_id=m.id AND o.state IN ('dispatched','outcome_unknown')) perhaps_sent_at FROM messages m WHERE m.contact_id=ANY(%s) ORDER BY 4 NULLS LAST, m.id", ids),
        replies=q("SELECT r.class, r.received_at FROM replies r JOIN messages m ON m.id=r.message_id WHERE m.contact_id=ANY(%s) ORDER BY 2", ids),
        not_included="the research log and task records can hold the address too; a deletion clears them")
