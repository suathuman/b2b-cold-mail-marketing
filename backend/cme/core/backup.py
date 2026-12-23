"""Backup counts as usable only after a real restore into a separate database.
Not encrypted yet: files stay in .runtime with mode 0600. See PROJECT_STATUS, gap G-05."""
import hashlib, json, os, pathlib, re, uuid
import psycopg
from ..db import EFFECT_LOCK, migrate, params, pg_tool
from ..guardian.company import QUIET_DAYS
from ..guardian.contacts import address_hashes, one_hold, rehash, scrub_deleted
from ..guardian.policy import check_key

def _counts(dbname):
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        ts = [r["t"] for r in c.execute("SELECT tablename t FROM pg_tables WHERE schemaname='public' ORDER BY 1")]
        return {t: c.execute(f'SELECT count(*) n FROM "{t}"').fetchone()["n"] for t in ts}

def create(dbname, directory):
    d = pathlib.Path(directory); d.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = d / f"{dbname}-{uuid.uuid4().hex[:8]}.dump"
    pg_tool("pg_dump", "-Fc", "-f", str(f), dbname); os.chmod(f, 0o600)
    m = dict(file=f.name, sha256=hashlib.sha256(f.read_bytes()).hexdigest(), status="unverified")
    f.with_suffix(".json").write_text(json.dumps(m)); return f, m

def _load(f, target):
    f = pathlib.Path(f); m = json.loads(f.with_suffix(".json").read_text())
    if hashlib.sha256(f.read_bytes()).hexdigest() != m["sha256"]: raise RuntimeError("backup hash differs from manifest")
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f'CREATE DATABASE "{target}"')
    pg_tool("pg_restore", "--exit-on-error", "-d", target, str(f))

def restore(f, target, live_db=None, confirm_key=False):
    """Restore into a NEW database. A backup does not know what happened after it was made, so nothing may
    continue on its own: open operations are held, unsent messages stopped, and a global stop waits for the operator.
    The copy is built under a private name and gets the target name only when it is complete. An existing database is never touched."""
    if not re.fullmatch(r"[a-z0-9_]{1,63}", target): raise ValueError("database name: a-z, 0-9 and _ only, 63 characters at most")
    tmp = "cme_partial_" + uuid.uuid4().hex[:12]
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c:
        if c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (target,)).fetchone(): raise FileExistsError(f"database {target} exists already; nothing was changed")
    try:
        _load(f, tmp); migrate(tmp, confirm_key=confirm_key)  # first today's tables, so that everything the live database knows has a place
        _make_safe(tmp, live_db, confirm_key)
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f'ALTER DATABASE "{tmp}" RENAME TO "{target}"')  # fails if the name was taken meanwhile
    except BaseException:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f'DROP DATABASE IF EXISTS "{tmp}" WITH (FORCE)')  # random name, made by this call
        raise
    return target

def _make_safe(target, live_db, confirm_key):
    with psycopg.connect(**params("cme_owner", target)) as t:
        t.execute(f'REVOKE TEMPORARY ON DATABASE "{target}" FROM PUBLIC')
        t.execute("INSERT INTO stops(scope,reason) VALUES ('global',%s)", ("restored backup: check, then clear" if live_db else "restored backup WITHOUT the live database: opt-outs and stops since the backup are missing; add them before you clear this",))
        check_key(t, confirm_key)
        t.execute("UPDATE tasks SET status='cancelled', error_code='restored' WHERE status NOT IN ('completed','failed','blocked','cancelled')")
        t.execute("UPDATE operations SET state='held', reasons=array_append(reasons,'RESTORED') WHERE state='prepared'")
        t.execute("UPDATE operations SET state='outcome_unknown', reasons=array_append(reasons,'RESTORED') WHERE state='dispatched'")
        t.execute("UPDATE messages SET status='stopped' WHERE status IN ('draft','queued')")
        has = lambda c, x: c.execute("SELECT to_regclass(%s) r", ("public." + x,)).fetchone()["r"]
        if has(t, "watches"): t.execute("UPDATE watches SET ended_at=coalesce(ended_at,now())")  # nothing starts by itself after a restore, unless the live database says that the person still wants it
        if has(t, "bid_checks"): t.execute("UPDATE bid_checks SET switched_on=false")  # the marks after the backup are lost, so a person looks first
        if live_db:  # records created after the backup are lost; everything that restricts or counts is taken over
            with psycopg.connect(**params("cme_owner", live_db)) as s:
                s.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # until everything is copied, so no opt-out falls between two tables
                if s.execute("SELECT to_regclass('public.installation') r").fetchone()["r"]: check_key(s)  # opt-outs made with another key would be copied but never match
                ids = lambda c, q: {r["i"] for r in c.execute(q).fetchall()}
                copy = lambda q, u, *k: [t.execute(u, [r[x] for x in k]) for r in s.execute(q).fetchall()]
                copy("SELECT * FROM suppressions", "INSERT INTO suppressions SELECT w.id,%s,%s,%s FROM workspaces w WHERE w.id=%s ON CONFLICT DO NOTHING", "address_hash", "kind", "created_at", "workspace_id")
                copy("SELECT * FROM stops WHERE cleared_at IS NULL AND scope<>'global'", "INSERT INTO stops(scope,workspace_id,ref,reason,created_at) SELECT %s,w.id,%s,%s,%s FROM workspaces w WHERE w.id=%s AND NOT EXISTS (SELECT 1 FROM stops x WHERE x.workspace_id=w.id AND x.created_at=%s AND x.cleared_at IS NULL)", "scope", "ref", "reason", "created_at", "workspace_id", "created_at")  # not by id: numbers can repeat after a restore
                copy("SELECT id FROM messages WHERE status='sent'", "UPDATE messages SET status='sent' WHERE id=%s", "id")
                if has(s, "watches") and has(t, "watches"): copy("SELECT id, ended_at, last_day FROM watches", "UPDATE watches SET ended_at=%s, last_day=%s WHERE id=%s", "ended_at", "last_day", "id")
                copy("SELECT * FROM budgets", "UPDATE budgets SET spent_minor=0, reserved_minor=0, limit_minor=%s, blocked_reason=%s WHERE id=%s", "limit_minor", "blocked_reason", "id")
                copy("SELECT * FROM sandbox_receipts", "INSERT INTO sandbox_receipts SELECT w.id,%s,%s,%s FROM workspaces w WHERE w.id=%s ON CONFLICT DO NOTHING", "key", "message_id", "at", "workspace_id")
                copy("SELECT id, state, provider_ref, dispatched_at FROM operations WHERE state<>'prepared' ORDER BY state IN ('dispatched','confirmed','outcome_unknown')", "UPDATE operations SET state=%s, provider_ref=%s, dispatched_at=%s WHERE id=%s", "state", "provider_ref", "dispatched_at", "id")
                copy("SELECT * FROM budget_reservations", "INSERT INTO budget_reservations(id,workspace_id,budget_id,key,amount_minor,actual_minor,state) SELECT %s,b.workspace_id,b.id,%s,%s,%s,%s FROM budgets b WHERE b.id=%s ON CONFLICT (id) DO UPDATE SET state=excluded.state, actual_minor=excluded.actual_minor", "id", "key", "amount_minor", "actual_minor", "state", "budget_id")
                # the operation itself was created after the backup: money that may be gone counts as spent, the rest is free again
                for r in s.execute("SELECT r.id, coalesce(bool_or(o.state IN ('dispatched','outcome_unknown')),false) gone FROM budget_reservations r LEFT JOIN operations o ON o.reservation_id=r.id WHERE r.state='held' GROUP BY r.id").fetchall():
                    t.execute("UPDATE budget_reservations r SET state=%s, actual_minor=CASE WHEN %s THEN amount_minor END WHERE id=%s AND NOT EXISTS (SELECT 1 FROM operations o WHERE o.reservation_id=r.id)", ("settled" if r["gone"] else "released", r["gone"], r["id"]))
                copy("SELECT id, needs_person, address_status, jurisdiction, recipient_type FROM contacts WHERE needs_person IS DISTINCT FROM 'stored_twice'", "UPDATE contacts SET needs_person=%s, address_status=%s, jurisdiction=%s, recipient_type=%s WHERE id=%s", "needs_person", "address_status", "jurisdiction", "recipient_type", "id")
                away = lambda c: c.execute("SELECT 1 FROM information_schema.columns WHERE table_name='contacts' AND column_name='not_before'").fetchone()
                if away(s) and away(t): copy("SELECT id, back_on, not_before FROM contacts", "UPDATE contacts SET back_on=%s, not_before=%s WHERE id=%s", "back_on", "not_before", "id")
                # A person stored twice is one record in the restored copy, but perhaps not yet in the live database: found by address then, so that no hold is lost
                have, twin = ids(t, "SELECT id i FROM contacts"), {}
                for r in s.execute("SELECT * FROM contacts").fetchall():
                    if r["id"] in have: twin[r["id"]] = r["id"]; continue
                    if not (x := t.execute("SELECT * FROM contacts WHERE workspace_id=%s AND address_hash=ANY(%s)", (r["workspace_id"], address_hashes(r["email"]))).fetchone()): continue
                    twin[r["id"]] = x["id"]; clash = (r["jurisdiction"], r["recipient_type"]) != (x["jurisdiction"], x["recipient_type"])
                    t.execute("UPDATE contacts SET needs_person=%s, address_status=CASE WHEN %s THEN 'invalid' ELSE address_status END WHERE id=%s", (one_hold(x["needs_person"], r["needs_person"], clash=clash), r["address_status"] == "invalid" and r["needs_person"] != "stored_twice", x["id"]))
                if has(s, "contact_origins") and has(t, "contact_origins"):  # a contact from a bought list must not come back clean
                    for r in s.execute("SELECT * FROM contact_origins").fetchall():
                        if r["contact_id"] in twin: t.execute("INSERT INTO contact_origins(workspace_id,contact_id,kind,locator,collected_on,recorded_at) SELECT workspace_id,id,%s,%s,%s,%s FROM contacts WHERE id=%s ON CONFLICT DO NOTHING", (r["kind"], r["locator"], r["collected_on"], r["recorded_at"], twin[r["contact_id"]]))
                copy("SELECT id, revoked_at FROM consents WHERE revoked_at IS NOT NULL", "UPDATE consents SET revoked_at=%s WHERE id=%s", "revoked_at", "id")
                # A mailbox that is stopped or revoked and that the backup does not know: without its row the stop would be gone, and with it the stop of its domain. Only the row; what was sent from it stays lost.
                copy("SELECT * FROM sender_profiles WHERE health<>'ok' OR credential_revoked", "INSERT INTO sender_profiles(id,workspace_id,name,email,postal_address,jurisdiction) SELECT %s,w.id,%s,%s,%s,%s FROM workspaces w WHERE w.id=%s ON CONFLICT (id) DO NOTHING", "id", "name", "email", "postal_address", "jurisdiction", "workspace_id")
                copy("SELECT * FROM sender_profiles", "UPDATE sender_profiles SET credential_revoked=credential_revoked OR %s, auth_ok=%s, health=%s, provider_allows_outreach=%s WHERE id=%s", "credential_revoked", "auth_ok", "health", "provider_allows_outreach", "id")
                ramp = lambda c: c.execute("SELECT 1 FROM information_schema.columns WHERE table_name='sender_profiles' AND column_name='ramp_start'").fetchone()
                if ramp(s) and ramp(t): copy("SELECT * FROM sender_profiles", "UPDATE sender_profiles SET domain_since=%s, ramp_start=%s, daily_cap=%s, pause_reason=%s WHERE id=%s", "domain_since", "ramp_start", "daily_cap", "pause_reason", "id")  # an older start would allow more messages today
                also = lambda c: c.execute("SELECT 1 FROM information_schema.columns WHERE table_name='sender_profiles' AND column_name='also_paused'").fetchone()
                if also(s) and also(t): copy("SELECT id, also_paused FROM sender_profiles", "UPDATE sender_profiles SET also_paused=%s WHERE id=%s", "also_paused", "id")
                elif also(t): t.execute("UPDATE sender_profiles SET also_paused='{}'"); t.execute(WAITS_BEHIND)  # the live database is from before migration 041: its pauses were copied just now, so what that migration worked out for the backup's rows is worked out again for these  # a refusal that waits behind another pause must not be gone after the restore
                if has(s, "provider_drafts") and has(t, "provider_drafts"): copy("SELECT * FROM provider_drafts", "INSERT INTO provider_drafts SELECT w.id,%s,%s,%s,%s,%s FROM workspaces w WHERE w.id=%s ON CONFLICT (workspace_id,provider,key) DO UPDATE SET draft_id=excluded.draft_id, state=excluded.state", "provider", "key", "draft_id", "state", "created_at", "workspace_id")  # without it a message that left would look as if it had not
                # messages and answers after the backup are lost with their contacts, so today's count and the bounces are too low: a person looks at that mailbox first
                left = "SELECT o.id i FROM operations o WHERE o.state IN ('dispatched','confirmed','outcome_unknown')"; back = "SELECT r.id i FROM replies r WHERE r.class IN ('bounce','complaint')"
                lost = [list(ids(s, q) - ids(t, q.replace(" WHERE o.state IN ('dispatched','confirmed','outcome_unknown')", ""))) for q in (left, back)]
                for r in s.execute("SELECT DISTINCT p.workspace_id w, lower(p.email) e FROM operations o JOIN sender_profiles p ON p.id=o.sender_id WHERE o.id=ANY(%s) OR o.message_id IN (SELECT message_id FROM replies WHERE id=ANY(%s))", lost).fetchall(): _look_first(t, "workspace_id=%s AND lower(email)=%s", (r["w"], r["e"]))
                if has(s, "company_holds") and has(t, "company_holds"): copy("SELECT * FROM company_holds", "INSERT INTO company_holds SELECT %s,k.workspace_id,k.id,(SELECT p.id FROM contacts p WHERE p.id=%s),%s,%s,%s,%s FROM companies k WHERE k.id=%s ON CONFLICT (id) DO UPDATE SET released_at=excluded.released_at, released_why=excluded.released_why", "id", "contact_id", "reason", "created_at", "released_at", "released_why", "company_id")
                # Who got a message after the backup is unknown to it: the company is held, and the person too
                if s.execute("SELECT 1 FROM information_schema.columns WHERE table_name='messages' AND column_name='opportunity_id'").fetchone():
                    here = ids(t, "SELECT id i FROM operations")
                    for r in s.execute("SELECT o.id, m.contact_id p, q.company_id k, o.workspace_id w FROM operations o JOIN messages m ON m.id=o.message_id LEFT JOIN opportunities q ON q.id=m.opportunity_id WHERE o.state IN ('dispatched','confirmed','outcome_unknown') AND o.dispatched_at>now()-make_interval(days=>%s)", (QUIET_DAYS,)).fetchall():
                        if r["id"] in here: continue
                        t.execute("UPDATE contacts SET needs_person='restored' WHERE id=%s AND needs_person IS NULL", (twin.get(r["p"]),))
                        t.execute("INSERT INTO company_holds(workspace_id,company_id,reason) SELECT workspace_id,id,'restored' FROM companies k WHERE id=%s AND NOT EXISTS (SELECT 1 FROM company_holds h WHERE h.company_id=k.id AND h.reason='restored' AND h.released_at IS NULL)", (r["k"],))
                if has(s, "objections") and has(t, "objections"):  # what people said and what was decided about it
                    col = lambda c, x: c.execute("SELECT 1 FROM information_schema.columns WHERE table_name=%s AND column_name='data_mode'", (x,)).fetchone()
                    # A live database from before migration 039 does not say whether a reason is about test data or real data: worked out as that migration does it. Its decisions count as test data; migration 042 says why they are not guessed.
                    mode = "b.data_mode" if col(s, "objections") else "CASE WHEN k.data_mode='live' AND v.data_mode<>'synthetic' THEN 'live' ELSE 'synthetic' END"
                    t.execute("DELETE FROM objections"); copy(f"SELECT b.id, b.opportunity_id, b.product_version, b.reason, b.note, b.created_at, b.ended_at, {mode} data_mode FROM objections b LEFT JOIN opportunities o ON o.id=b.opportunity_id LEFT JOIN companies k ON k.id=o.company_id LEFT JOIN product_versions v ON v.product_id=o.product_id AND v.version=b.product_version", "INSERT INTO objections(id,workspace_id,opportunity_id,product_version,reason,note,data_mode,created_at,ended_at) SELECT %s,o.workspace_id,o.id,%s,%s,%s,%s,%s,%s FROM opportunities o WHERE o.id=%s", "id", "product_version", "reason", "note", "data_mode", "created_at", "ended_at", "opportunity_id")
                    t.execute("DELETE FROM feedback_decisions"); copy("SELECT d.*" + ("" if col(s, "feedback_decisions") else ", 'synthetic' data_mode") + " FROM feedback_decisions d ORDER BY d.id", "INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version,data_mode,created_at) SELECT p.workspace_id,p.id,%s,%s,%s,%s,%s FROM products p WHERE p.id=%s", "key", "decision", "product_version", "data_mode", "created_at", "product_id")
                    # Migration 042 ran on the backup's rows; the rows copied just now come from a live database that may not have had it. Its correction again, for the decisions from before the live database knew the kinds (all of them, if it never did).
                    ran = lambda v: s.execute("SELECT applied_at a FROM schema_migrations WHERE version=%s", (v,)).fetchone()
                    # Every correction of data that a migration made is repeated here, because the rows it corrected in the backup were replaced just now. A new migration that corrects these tables needs its line here.
                    since = ((ran(39) or {}).get("a"),) * 2
                    if not ran(42): t.execute(OLD_DECISIONS, since)
                    if not ran(44): t.execute("UPDATE feedback_decisions d SET data_mode='synthetic' WHERE d.data_mode='live' AND d.key LIKE 'not_fit:%%' AND (%s::timestamptz IS NULL OR d.created_at<%s)", since)
                if has(s, "source_days") and has(t, "source_days"):
                    t.execute("DELETE FROM source_days"); copy("SELECT source_id, at FROM source_days", "INSERT INTO source_days(source_id,at) VALUES (%s,%s)", "source_id", "at")
                copy("SELECT token_hash, revoked_at FROM api_tokens WHERE revoked_at IS NOT NULL", "UPDATE api_tokens SET revoked_at=%s WHERE token_hash=%s", "revoked_at", "token_hash")
        else: _look_first(t, "true", ())  # nobody knows what was sent since
        t.execute("UPDATE operations SET state='outcome_unknown', reasons=array_append(reasons,'RESTORED') WHERE state='dispatched'")
        t.execute("UPDATE budget_reservations r SET state='released' FROM operations o WHERE o.reservation_id=r.id AND r.state='held' AND o.state IN ('held','cancelled','denied','not_executed')")
        t.execute("UPDATE budgets b SET (spent_minor,reserved_minor)=(SELECT coalesce(sum(actual_minor) FILTER (WHERE state='settled'),0), coalesce(sum(amount_minor) FILTER (WHERE state='held'),0) FROM budget_reservations r WHERE r.budget_id=b.id)")
        rehash(t)
        scrub_deleted(t, [(x["workspace_id"], x["email"]) for x in t.execute("DELETE FROM contacts k USING suppressions s WHERE s.kind='deleted' AND s.workspace_id=k.workspace_id AND s.address_hash=k.address_hash RETURNING k.workspace_id, k.email").fetchall()])
        t.execute("UPDATE consents k SET revoked_at=now() FROM suppressions s WHERE k.revoked_at IS NULL AND s.workspace_id=k.workspace_id AND s.address_hash=k.address_hash")

# What migration 041 does: a mailbox that waits under another pause while its domain is refused gets the refusal written behind that pause.
WAITS_BEHIND = """UPDATE sender_profiles p SET also_paused='{DOMAIN_REFUSED_BY_POLICY_5_7}' WHERE p.health='paused' AND p.pause_reason IS DISTINCT FROM 'DOMAIN_REFUSED_BY_POLICY_5_7' AND p.pause_reason IS DISTINCT FROM 'REFUSED_BY_POLICY_5_7'
    AND EXISTS (SELECT 1 FROM sender_profiles q WHERE q.workspace_id=p.workspace_id AND q.health='paused' AND q.pause_reason IN ('DOMAIN_REFUSED_BY_POLICY_5_7','REFUSED_BY_POLICY_5_7') AND (split_part(lower(p.email),'@',2)=split_part(lower(q.email),'@',2) OR right(split_part(lower(p.email),'@',2),length(split_part(lower(q.email),'@',2))+1)='.'||split_part(lower(q.email),'@',2) OR right(split_part(lower(q.email),'@',2),length(split_part(lower(p.email),'@',2))+1)='.'||split_part(lower(p.email),'@',2)))"""
# What migration 042 does for a reason a person recorded (044 took its other half back). %s twice: when the live database got migration 039, or NULL if it never did.
OLD_DECISIONS = """UPDATE feedback_decisions d SET data_mode='live' WHERE d.data_mode='synthetic' AND (%s::timestamptz IS NULL OR d.created_at<%s) AND d.key LIKE 'objection:%%'
    AND EXISTS (SELECT 1 FROM objections b JOIN opportunities o ON o.id=b.opportunity_id WHERE o.product_id=d.product_id AND b.reason=substr(d.key,11) AND b.created_at<=d.created_at AND b.data_mode='live')
    AND NOT EXISTS (SELECT 1 FROM objections b JOIN opportunities o ON o.id=b.opportunity_id WHERE o.product_id=d.product_id AND b.reason=substr(d.key,11) AND b.created_at<=d.created_at AND b.data_mode='synthetic')"""

def _look_first(t, where, args):
    """After a restore a person looks at these mailboxes before they send again. One that is stopped already keeps its reason, and this one waits behind it. The restored copy may be older than these columns."""
    col = lambda x: t.execute("SELECT 1 FROM information_schema.columns WHERE table_name='sender_profiles' AND column_name=%s", (x,)).fetchone()
    if col("also_paused"): t.execute(f"UPDATE sender_profiles SET also_paused=array_append(also_paused,'RESTORED') WHERE {where} AND health='paused' AND pause_reason IS DISTINCT FROM 'RESTORED' AND NOT 'RESTORED'=ANY(also_paused)", args)
    t.execute("UPDATE sender_profiles SET health='paused'" + (", pause_reason='RESTORED'" if col("pause_reason") else "") + f" WHERE {where} AND health='ok'", args)

def verify(f, dbname):
    """Restore, compare row counts with the source, drop the test database again."""
    f = pathlib.Path(f); t = "cme_verify_" + uuid.uuid4().hex[:8]
    try:
        _load(f, t); ok = _counts(t) == _counts(dbname)
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c: c.execute(f'DROP DATABASE IF EXISTS "{t}" WITH (FORCE)')
    p = f.with_suffix(".json"); m = json.loads(p.read_text()); m["status"] = "verified" if ok else "failed"; p.write_text(json.dumps(m)); return m
