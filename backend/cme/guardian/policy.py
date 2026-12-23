"""Guardian: deterministic, default deny. No model output is an input to a permission decision."""
import functools, hashlib, hmac, json, os, pathlib, re
from urllib.parse import unquote
import idna
import yaml
import psycopg
from ..db import ROOT, EFFECT_LOCK
from ..core import budget, events
from ..errors import CmeError

LIVE_AUTHORIZED = False  # only a decision of the user (D-09) changes this
DENY, REVIEW, PAUSE, ALLOW = "deny", "review", "pause", "allow"
ORDER = [DENY, PAUSE, REVIEW, ALLOW]

def load_policy(path=None):
    return yaml.safe_load(pathlib.Path(path or ROOT / "policies/jurisdictions.yaml").read_text())

KEY = ROOT / ".runtime/hash.key"

def make_key():
    """Only while setting up a new installation. The file appears complete or not at all."""
    if KEY.exists(): return
    KEY.parent.mkdir(exist_ok=True); t = KEY.with_name(f"hash.key.{os.getpid()}.{os.urandom(4).hex()}")
    fd = os.open(t, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, os.urandom(32)); os.fsync(fd); os.close(fd)
    try: os.link(t, KEY)
    except FileExistsError: pass
    finally: os.unlink(t)

@functools.lru_cache(1)
def _key():
    """A lost key is an error: with a new one every opt-out and deletion would silently stop working."""
    k = KEY.read_bytes() if KEY.exists() else b""
    if len(k) != 32: raise RuntimeError("the address key .runtime/hash.key is missing or damaged; put back your copy, do not create a new one")
    return k

def fingerprint(): return hashlib.sha256(b"cme-address-key" + _key()).hexdigest()

def prove_key(c, confirm=False):
    """A database without a stored fingerprint: does the key belong to the addresses in it? A new key is made for an empty one only."""
    known = c.execute("SELECT email, address_hash h FROM contacts LIMIT 20").fetchall()
    if known:
        if any(r["h"] not in address_hashes(r["email"]) for r in known): raise RuntimeError("the address key .runtime/hash.key does not belong to this database; opt-outs would not be recognised")
    elif c.execute("SELECT 1 FROM suppressions UNION ALL SELECT 1 FROM consents LIMIT 1").fetchone():
        _key()
        if not confirm: raise RuntimeError("this database holds opt-outs but no contact, so the address key cannot be checked; if .runtime/hash.key is the original one, run: cme setup --confirm-key")
    else: make_key()

def check_key(c, confirm=False):
    if not c.execute("SELECT to_regclass('public.installation') r").fetchone()["r"]: return prove_key(c, confirm)  # backup from before version 18
    r = c.execute("SELECT key_fingerprint f FROM installation").fetchone()
    if not r: return prove_key(c, confirm)
    if r["f"] != fingerprint(): raise RuntimeError("the address key .runtime/hash.key does not belong to this database; opt-outs would not be recognised")

def one_address(text):
    """The address in 'Jane <jane@x.ch>', 'mailto:jane@x.ch' or 'jane@x.ch.', in one spelling. None if it is not exactly one address."""
    t = text.strip()
    if re.match(r"(?i)<?mailto:", t): t = unquote(re.sub(r"(?i)^<?mailto:", "", t).rstrip(">").split("?")[0])  # a link can carry a subject
    inside = re.findall(r"<([^<>]*)>", t)
    if inside:
        t = inside[0].strip(); t = unquote(t[7:].split("?")[0]) if t.lower().startswith("mailto:") else t; around = {x.strip("\"'(),;").lower() for x in re.findall(r"\S+@\S+", re.sub(r"<[^<>]*>", " ", text))}
        if len(inside) > 1 or around - {t.lower()}: return None  # a second address: which one is meant?
    if not (m := re.fullmatch(r"([^@\s<>,;]+)@([^@\s<>,;]+?)\.?", t.strip())): return None
    try: d = idna.encode(m[2].lower(), uts46=True).decode()  # müller.ch and xn--mller-kva.ch are one domain
    except (idna.IDNAError, UnicodeError): d = m[2].lower()  # a name with _ or an invalid sign: compared as written
    return f"{m[1].lower()}@{d}"

def address_hash(email):
    """Opt-outs and deletions are kept as this hash only, so two spellings of one address must never give two hashes."""
    return hmac.new(_key(), (one_address(email) or email.strip().lower()).encode(), hashlib.sha256).hexdigest()

def address_hashes(email):
    """Today's hash first, then those that older versions made of the same address. An opt-out without a contact has nothing but its old hash, so whoever looks one up asks for all."""
    a, plain = one_address(email), email.strip().lower(); forms = {plain} | ({a} if a else set())
    if a:
        local, d = a.rsplit("@", 1)
        try: forms.add(f"{local}@{idna.decode(d)}")
        except (idna.IDNAError, UnicodeError): pass
    h = address_hash(email); return [h, *sorted({hmac.new(_key(), x.encode(), hashlib.sha256).hexdigest() for x in forms} - {h})]

def content_hash(subject, body, claims):
    return hashlib.sha256(json.dumps([subject, body, claims], sort_keys=True).encode()).hexdigest()

def jurisdiction_check(policy, recipient_country, recipient_type, sender, consent_basis):
    """Checks the recipient AND the sender country. Returns (decision, reason) pairs."""
    out = []
    for side, country in (("RECIPIENT", recipient_country), ("SENDER", sender["jurisdiction"])):
        r = policy["rules"].get(country, policy["default"])
        missing = [f for f in r["required_sender"] if not sender.get(f)]
        if missing:
            out.append((DENY, f"{side}_{country}_SENDER_INFO_MISSING:" + ",".join(missing)))
        if not r["verified"]:
            out.append((REVIEW, f"{side}_{country}_RULE_UNVERIFIED"))
            if side == "RECIPIENT" and r["regime"] == "opt_in" and consent_basis not in ("express_consent", "requested_contact"): out.append((DENY, f"{side}_{country}_CONSENT_REQUIRED"))  # an unverified rule can forbid, never allow
        elif r["regime"] == "by_recipient_type" and side == "RECIPIENT" and recipient_type != "corporate" and consent_basis != "express_consent":
            out.append((REVIEW if recipient_type == "unknown" else DENY, f"RECIPIENT_{country}_TYPE_{recipient_type.upper()}"))
        elif r["regime"] == "opt_in" and consent_basis not in ("express_consent", "requested_contact") and not (consent_basis == "existing_customer" and r["existing_customer"]):
            # The sender's home rule applied to a foreign recipient needs a lawyer, not a guess.
            out.append((DENY if side == "RECIPIENT" else REVIEW, f"{side}_{country}_CONSENT_REQUIRED"))
    return out

BASES = ("express_consent", "requested_contact", "existing_customer")
def deciding(consents):
    """The consent that decides: the one that carries furthest under the country rules, because one sufficient basis is enough. The gate and the proof ask here, so the proof is always asked of the basis that decided."""
    return min((k["basis"] for k in consents), key=BASES.index, default=None)

def combine(findings):
    decision = min((d for d, _ in findings), key=ORDER.index, default=ALLOW)
    return decision, [r for _, r in findings]

def check_message(c, ws, message_id, sender_id, policy, mode, gate):
    """All hard gates for one message, read from current database state. Reports every reason."""
    if gate == 2:  # stop and suppression take this lock exclusively, so none can slip in before dispatch
        c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
    f = []
    m = c.execute("SELECT m.*, p.current_version, c.address_hash, c.jurisdiction, c.recipient_type, c.address_status, c.company, c.needs_person, c.not_before>current_date away FROM messages m JOIN contacts c ON c.id=m.contact_id JOIN products p ON p.id=m.product_id WHERE m.id=%s", (message_id,)).fetchone()
    s = c.execute("SELECT * FROM sender_profiles WHERE id=%s", (sender_id,)).fetchone()
    if not m or not s:
        return DENY, ["SCOPE_MISMATCH"], policy["version"]
    if c.execute("SELECT 1 FROM stops WHERE cleared_at IS NULL AND (scope<>'campaign' OR ref=%s)", (m["campaign"],)).fetchone():
        f.append((DENY, "EMERGENCY_STOP"))
    for r in c.execute("SELECT kind FROM suppressions WHERE address_hash=%s", (m["address_hash"],)):
        f.append((DENY, "SUPPRESSED_" + r["kind"].upper()))
    consent = deciding(c.execute("SELECT basis FROM consents WHERE address_hash=%s AND revoked_at IS NULL", (m["address_hash"],)).fetchall())
    f += jurisdiction_check(policy, m["jurisdiction"], m["recipient_type"], s, consent)
    if m["address_status"] != "verified":
        f.append((DENY, "ADDRESS_" + m["address_status"].upper()))
    from .. import capabilities as K
    if m["opportunity_id"] and K.decisions(c, m["opportunity_id"]) != {"qualified_candidate"}:  # as stored, and as it would be decided now
        f.append((DENY, "OPPORTUNITY_NOT_QUALIFIED"))
    if m["needs_person"]:
        f.append((REVIEW, "CONTACT_DATA_CONFLICT" if m["needs_person"].startswith("data_conflict") else "REPLY_NEEDS_PERSON"))
    if m["away"]:
        f.append((PAUSE, "PERSON_AWAY"))
    if s["credential_revoked"]:
        f.append((DENY, "CREDENTIAL_REVOKED"))
    if not s["provider_allows_outreach"]:
        f.append((DENY, "PROVIDER_TERMS_DO_NOT_ALLOW"))
    if not s["auth_ok"]:
        f.append((PAUSE, "SENDER_AUTH_FAILED"))
    if s["health"] != "ok":
        f.append((PAUSE, "SENDER_HEALTH_" + s["health"].upper()))
    from . import company, person, proof, senders
    f += senders.findings(c, s, message_id, gate) + company.findings(c, ws, message_id, gate) + person.findings(c, ws, message_id, gate)
    if m["status"] in ("sent", "stopped"):
        f.append((DENY, "MESSAGE_" + m["status"].upper()))
    if gate == 1 and c.execute("SELECT 1 FROM operations WHERE message_id=%s AND state IN ('prepared','dispatched','confirmed','outcome_unknown')", (message_id,)).fetchone():
        f.append((DENY, "DUPLICATE_OPERATION"))
    if m["qa_status"] != "pass":
        f.append((DENY, "QA_" + m["qa_status"].upper()))
    elif m["qa_hash"] != content_hash(m["subject"], m["body"], m["claims"]):
        f.append((DENY, "TEXT_CHANGED_AFTER_QA"))
    if m["product_version"] != m["current_version"]:
        f.append((DENY, "PRODUCT_VERSION_CHANGED"))
    if gate == 2 and m["gate1_policy_version"] != policy["version"]:
        f.append((REVIEW, "POLICY_VERSION_CHANGED"))
    if mode == "live":
        f += senders.required(s) + proof.required(c, policy, m, s) if LIVE_AUTHORIZED else [(DENY, "EXTERNAL_SEND_NOT_AUTHORIZED")]
    d, reasons = combine(f)
    events.audit(c, ws, "guardian", f"message.gate{gate}", d, reasons, message_id)
    return d, reasons, policy["version"]

def global_stop(owner_conn, reason=None, clear=False, seconds=15):
    """Operator only: needs the database owner. No workspace token can set or clear it. With an autocommit connection the stop counts at once, see stop_now.
    Returns False when a send that had begun before may still be ending."""
    with owner_conn.transaction():
        if clear:
            owner_conn.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            owner_conn.execute("UPDATE stops SET cleared_at=clock_timestamp() WHERE scope='global' AND cleared_at IS NULL")
        else: i = owner_conn.execute("INSERT INTO stops(scope,reason,created_at) VALUES ('global',%s,clock_timestamp()) RETURNING id", (reason,)).fetchone()["id"]
        owner_conn.execute("INSERT INTO audit(workspace_id,actor,action,decision,reasons) SELECT id,'operator',%s,'allow',%s FROM workspaces", ("stop.global.clear" if clear else "stop.global", [reason or ""]))
    return True if clear else _quiet(owner_conn, i, seconds)

def _quiet(c, stop_id, seconds):
    """Wait until no send that began before is under way, and note that moment. If it takes too long, the time of the request stays: then a send may have left after it."""
    try:
        with c.transaction():
            c.execute("SELECT set_config('lock_timeout',%s,true)", (f"{int(seconds * 1000)}ms",)); c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            c.execute("UPDATE stops SET created_at=clock_timestamp() WHERE id=%s AND cleared_at IS NULL", (stop_id,))
        return True
    except psycopg.errors.LockNotAvailable: return False

def stop_now(db, ws, reason, seconds=3):
    """The stop is written and committed WITHOUT waiting for the effect lock: every send looks at the stops again under that lock, so none can begin any more."""
    with db.scope(ws, own=True) as c:
        i = c.execute("INSERT INTO stops(scope,workspace_id,ref,reason,created_at) VALUES ('workspace',%s,NULL,%s,clock_timestamp()) RETURNING id", (ws, reason)).fetchone()["id"]; events.audit(c, ws, "guardian", "stop.workspace", "allow", [reason])
    with db.scope(ws, own=True) as c: return _quiet(c, i, seconds)

def set_stop(c, ws, scope, reason, ref=None):
    if scope == "global": raise CmeError("policy_denied", "a global stop is an operator action")
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    c.execute("INSERT INTO stops(scope,workspace_id,ref,reason,created_at) VALUES (%s,%s,%s,%s,clock_timestamp())", (scope, ws, ref, reason))
    events.audit(c, ws, "guardian", "stop." + scope, "allow", [reason], ref)

def suppress(c, ws, h, kind):
    """Suppress an address and halt all of its pending messages and operations."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    c.execute("INSERT INTO suppressions(workspace_id,address_hash,kind,created_at) VALUES (%s,%s,%s,clock_timestamp()) ON CONFLICT DO NOTHING", (ws, h, kind))
    c.execute("UPDATE consents SET revoked_at=now() WHERE address_hash=%s AND revoked_at IS NULL", (h,))
    ids = [r["id"] for r in c.execute("UPDATE messages SET status='stopped' WHERE status IN ('draft','queued') AND contact_id IN (SELECT id FROM contacts WHERE address_hash=%s) RETURNING id", (h,))]
    budget.cancel_operations(c, "SUPPRESSED", "message_id=ANY(%s)", (ids,))
    events.emit(c, ws, "suppression.added", h, {"kind": kind})
    return len(ids)
