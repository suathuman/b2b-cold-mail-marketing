"""What waits for a person today, and why nothing goes out. Reads only: it asks no gate (a gate writes to the audit log), changes nothing and offers no shortcut around a single decision.
Possible duplicates among companies are left out: comparing all of them takes seconds, and the page has a part for them."""
import re
from datetime import datetime, timedelta, timezone
from ..core.operations import NEEDS_APPROVAL
from ..discovery import notices
from ..guardian import contacts, policy as G
from ..guardian.senders import LEFT_ALONE
from .replies import ANSWERS

BID_DAYS, NAMES, FAILED_DAYS = 14, 5, 7
WHAT = ("stop", "unknown", "bids", "answers", "check", "senders", "approvals", "proposals", "unread", "failed", "old_data", "findings")  # the order of the list
STAGES = ("products", "opportunities", "qualified", "messages", "passed", "operations", "blocked", "partly", "approval", "approved", "unknown", "sent")

# Reason code -> family (the words on the page), what stays of the code, and who can end it:
# you: a person on this page. time: passes by itself. again: only a newly prepared message. outside: something outside this program. decision: an open decision of the owner. never: this stays.
RULES = [(re.compile(p + r"\Z"), f, k) for p, f, k in (
    (r"EXTERNAL_SEND_NOT_AUTHORIZED", None, "decision"), (r"(?:RECIPIENT|SENDER)_([A-Z]{2})_RULE_UNVERIFIED", "RULE_UNVERIFIED", "decision"), (r"SENDER_([A-Z]{2})_CONSENT_REQUIRED", "SENDER_CONSENT_REQUIRED", "decision"),
    (r"RECIPIENT_([A-Z]{2})_CONSENT_REQUIRED", "RECIPIENT_CONSENT_REQUIRED", "outside"), (r"RECIPIENT_([A-Z]{2})_TYPE_\w+", "RECIPIENT_TYPE", "outside"), (r"(?:RECIPIENT|SENDER)_[A-Z]{2}_SENDER_INFO_MISSING:(.*)", "SENDER_INFO_MISSING", "again"),
    (r"CONTACT_ORIGIN_MISSING|CONTACT_ORIGIN_NOT_ALLOWED|CONSENT_NOT_PROVEN", None, "outside"), (r"ADDRESS_(\w+)", "ADDRESS", "outside"), (r"CREDENTIAL_REVOKED|PROVIDER_TERMS_DO_NOT_ALLOW|SENDER_AUTH_FAILED|BUDGET_EXHAUSTED", None, "outside"),
    (r"EMERGENCY_STOP|OPPORTUNITY_NOT_QUALIFIED|CONTACT_DATA_CONFLICT|REPLY_NEEDS_PERSON|REPLY_RECEIVED|COLLEAGUE_ANSWERED|SENDER_RAMP_MISSING|SENDER_RESULT_UNKNOWN", None, "you"), (r"SENDER_HEALTH_(\w+)", "SENDER_HEALTH", "you"),
    (r"SENDER_DAILY_LIMIT|PERSON_AWAY|PERSON_CONTACTED_RECENTLY|COLLEAGUE_CONTACTED_RECENTLY", None, "time"),
    (r"SUPPRESSED(?:_(\w+))?", "SUPPRESSED", "never"), (r"PERSON_LIMIT_REACHED|EXISTING_RELATION", None, "never"), (r"MESSAGE_STOPPED", None, "never"),
    (r"MESSAGE_SENT|MESSAGE_ALREADY_SENT|MESSAGE_MAY_BE_SENT|DUPLICATE_OPERATION|DUPLICATE_SEND_SUSPECTED|LATE_SUCCESS|PROVIDER_RESULT_UNKNOWN|WORKER_LOST_AFTER_DISPATCH", "MAYBE_SENT", "never"),
    (r"QA_(\w+)|TEXT_CHANGED_AFTER_QA|MESSAGE_CHANGED", "TEXT", "again"), (r"PRODUCT_VERSION_CHANGED|POLICY_VERSION_CHANGED|NOT_SENT_IN_TIME|SCOPE_MISMATCH|RESTORED|CANCELLED_BY_USER", None, "again"))]

def kind(code):
    """(who can end it, family, detail). An unknown code is shown as it is, never left out."""
    for p, family, k in RULES:
        if m := p.match(code): return k, family or code, next((x for x in m.groups() if x), "")
    return "unknown", code, ""

LIVE = "('prepared','dispatched','confirmed','outcome_unknown')"
# Is the reason of the last check still there? Only what can be read from the present state; for the rest nobody knows without a new check.
OVER = """CASE WHEN r='EMERGENCY_STOP' THEN NOT EXISTS (SELECT 1 FROM stops WHERE cleared_at IS NULL AND (scope<>'campaign' OR ref=m.campaign)) WHEN r IN ('REPLY_NEEDS_PERSON','CONTACT_DATA_CONFLICT','REPLY_RECEIVED') THEN k.needs_person IS NULL
    WHEN r='COLLEAGUE_ANSWERED' THEN NOT EXISTS (SELECT 1 FROM opportunities q JOIN companies a ON a.id=q.company_id JOIN company_holds h ON h.released_at IS NULL JOIN companies b ON b.id=h.company_id WHERE q.id=m.opportunity_id AND coalesce(a.merged_into,a.id)=coalesce(b.merged_into,b.id))
    WHEN r='SENDER_RESULT_UNKNOWN' THEN NOT EXISTS (SELECT 1 FROM operations o JOIN sender_profiles y ON y.id=o.sender_id WHERE """ + LEFT_ALONE + """ AND y.workspace_id=s.workspace_id AND lower(y.email)=lower(s.email)) WHEN r LIKE 'SENDER\\_HEALTH\\_%%' THEN s.health='ok' ELSE false END"""

def sending(c):
    one = lambda q, *a: c.execute(q, a).fetchone()
    top = lambda q: [dict(r) for r in c.execute(q).fetchall()]
    n = dict(one(f"""SELECT (SELECT count(*) FROM products) products, (SELECT count(*) FROM opportunities) opportunities, (SELECT count(*) FROM opportunities WHERE decision='qualified_candidate') qualified,
        (SELECT count(*) FROM messages) messages, (SELECT count(*) FROM messages WHERE qa_status='pass') passed, (SELECT count(DISTINCT message_id) FROM operations) operations,
        (SELECT count(*) FROM operations o LEFT JOIN approvals a ON a.operation_id=o.id WHERE {NEEDS_APPROVAL}) approval, (SELECT count(*) FROM operations o LEFT JOIN approvals a ON a.operation_id=o.id WHERE o.state='prepared' AND NOT ({NEEDS_APPROVAL})) approved,
        (SELECT count(*) FROM operations WHERE state='confirmed') sent, (SELECT count(*) FROM operations WHERE state IN ('dispatched','outcome_unknown')) unknown, (SELECT count(*) FROM messages m WHERE m.status<>'sent' AND EXISTS (SELECT 1 FROM operations o WHERE o.message_id=m.id) AND NOT EXISTS (SELECT 1 FROM operations o WHERE o.message_id=m.id AND o.state IN {LIVE})) blocked"""))
    # What a person can do next comes first, then the step after the last one that has anything in it.
    line = ("products", "opportunities", "qualified", "messages", "passed", "operations")
    if n["approval"]: stage = "approval"
    elif n["approved"]: stage = "approved"
    elif n["unknown"]: stage = "unknown"
    elif n["operations"]: stage = "sent" if not n["blocked"] else "partly" if n["sent"] else "blocked"
    else: last = max((i for i, x in enumerate(line) if n[x]), default=-1); stage = line[last + 1]
    found, everywhere = {}, bool(one("SELECT 1 x FROM stops WHERE cleared_at IS NULL AND scope='global' LIMIT 1"))
    for r in c.execute(f"""SELECT r, count(DISTINCT m.id) n, count(DISTINCT m.id) FILTER (WHERE {OVER}) "over" FROM operations o JOIN messages m ON m.id=o.message_id JOIN contacts k ON k.id=m.contact_id LEFT JOIN sender_profiles s ON s.id=o.sender_id, unnest(o.reasons) r
        WHERE m.status<>'sent' AND NOT EXISTS (SELECT 1 FROM operations x WHERE x.message_id=m.id AND x.state IN {LIVE}) GROUP BY r""", ()).fetchall():
        k, f, d = kind(r["r"]); k = "operator" if f == "EMERGENCY_STOP" and everywhere else k; x = found.setdefault((f, d), dict(family=f, detail=d, kind=k, n=0, over=0)); x["n"], x["over"] = max(x["n"], r["n"]), max(x["over"], r["over"])
    return dict(live=G.LIVE_AUTHORIZED, stage=stage, steps=n, blocked=sorted(found.values(), key=lambda x: (-x["n"], x["family"], x["detail"])),  # one message can have several reasons, so these numbers do not add up to the number of messages
                not_qualified=top("SELECT r code, count(*)::int n FROM opportunities, jsonb_array_elements_text(profile->'reasons') r WHERE decision<>'qualified_candidate' GROUP BY 1 ORDER BY 2 DESC, 1"),
                text_problems=top("SELECT r code, count(*)::int n FROM messages, unnest(qa_reasons) r WHERE qa_status NOT IN ('pass','pending') GROUP BY 1 ORDER BY 2 DESC, 1"))

def _waiting(c):
    """An answer appears as an open reply, a held company and a held person. For the reader it is one thing: this company."""
    by, real = {}, set(ANSWERS)
    # the company of a message, else of the last message to that person; never found by its name, because two companies can have the same name
    firm = "LEFT JOIN LATERAL (SELECT coalesce(b.id,a.id) id, coalesce(b.name,a.name) name FROM messages m JOIN opportunities q ON q.id=m.opportunity_id JOIN companies a ON a.id=q.company_id LEFT JOIN companies b ON b.id=a.merged_into WHERE {} ORDER BY (SELECT max(o.dispatched_at) FROM operations o WHERE o.message_id=m.id) DESC NULLS LAST, m.id LIMIT 1) f ON true"
    key = lambda r: r["fid"] or r["pid"] or r["id"]  # company, else person, else the reply itself
    rows = [(key(r), r["name"], {"answer"}, r["at"]) for r in c.execute(f"SELECT r.id, x.contact_id pid, r.received_at at, coalesce(f.id,g.id) fid, coalesce(f.name,g.name,k.company) name FROM replies r LEFT JOIN messages x ON x.id=r.message_id LEFT JOIN contacts k ON k.id=x.contact_id {firm.format('m.id=r.message_id')} {firm.format('m.contact_id=x.contact_id').replace(' f ON true', ' g ON true')} WHERE r.action='review' AND r.reviewed_at IS NULL").fetchall()]
    rows += [(r["id"], r["name"], {r["reason"]}, r["created_at"]) for r in c.execute("SELECT n.id, n.name, h.reason, h.created_at FROM company_holds h JOIN companies k ON k.id=h.company_id JOIN companies n ON n.id=coalesce(k.merged_into,k.id) WHERE h.released_at IS NULL").fetchall()]
    rows += [(key(r), r["name"], {r["p"].split("+")[-1]}, None) for r in c.execute(f"SELECT k.id, k.id pid, f.id fid, coalesce(f.name,k.company) name, k.needs_person p FROM contacts k {firm.format('m.contact_id=k.id')} WHERE k.needs_person IS NOT NULL").fetchall()]
    for who, name, why, at in rows:
        x = by.setdefault(who, dict(name=name, answer=False, at=None)); x["answer"] |= bool(why & (real | {"answer", "complaint", "opt_out"})); x["at"] = min(filter(None, (x["at"], at)), default=None)
    order = lambda x: (x["at"] is None, x["at"] or datetime.min.replace(tzinfo=timezone.utc), x["name"] or "")
    return [sorted((x for x in by.values() if x["answer"] is a), key=order) for a in (True, False)]

def todo(c):
    rows = lambda q, *a: c.execute(q, a).fetchall(); now, out = datetime.now(timezone.utc), {}
    def add(what, xs, at=None): 
        if xs: out[what] = dict(what=what, n=len(xs), names=[str(x) for x in xs if x][:NAMES], at=at)
    add("stop", [("bütün sistem: " if r["scope"] == "global" else "") + (r["reason"] or r["scope"]) for r in rows("SELECT scope, reason FROM stops WHERE cleared_at IS NULL ORDER BY created_at")])
    soon = [b for b in notices.bids(c) if b["next"] and now < b["next"]["at"] <= now + timedelta(days=BID_DAYS)]; add("bids", [f"{b['company']}: {b['title'] or b['notice']}" for b in soon], soon[0]["next"]["at"] if soon else None)
    # with the mailbox, because that is where the person has to look; a deleted recipient leaves no name, the mailbox and the time are still known
    lost = rows("SELECT k.company, m.id message, s.email, o.dispatched_at at FROM operations o LEFT JOIN messages m ON m.id=o.message_id LEFT JOIN contacts k ON k.id=m.contact_id LEFT JOIN sender_profiles s ON s.id=o.sender_id WHERE o.state='outcome_unknown' OR o.state='dispatched' AND o.dispatched_at<now()-interval '2 minutes' ORDER BY o.dispatched_at")
    add("unknown", [(r["company"] or "?" if r["message"] else "alıcısı silindi") + (f" (gönderen kutu: {r['email']})" if r["email"] else "") for r in lost], lost[0]["at"] if lost else None)
    for what, xs in zip(("answers", "check"), _waiting(c)): add(what, [x["name"] or "?" for x in xs], xs[0]["at"] if xs else None)
    add("senders", [r["email"] for r in rows("SELECT DISTINCT lower(email) email FROM sender_profiles WHERE health<>'ok' AND NOT credential_revoked ORDER BY 1")])
    add("approvals", [r["company"] or "?" for r in rows(f"SELECT k.company FROM operations o LEFT JOIN approvals a ON a.operation_id=o.id LEFT JOIN messages m ON m.id=o.message_id LEFT JOIN contacts k ON k.id=m.contact_id WHERE {NEEDS_APPROVAL} ORDER BY 1")])
    add("proposals", [r["name"] for r in rows("SELECT DISTINCT p.name FROM reading_proposals r JOIN products p ON p.id=r.product_id WHERE r.status='open' AND r.version=p.current_version ORDER BY 1")])
    add("unread", [r["name"] for r in rows("SELECT p.name FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE jsonb_array_length(coalesce(v.passport->'ignored_headings','[]'))>0 ORDER BY 1")])
    add("failed", [f"{r['capability']}: {r['e']}" for r in rows("SELECT capability, coalesce(error_code,'-') e FROM tasks WHERE status IN ('failed','blocked') AND error_code IS DISTINCT FROM 'dependency_failed' AND updated_at>now()-make_interval(days=>%s) ORDER BY updated_at DESC", FAILED_DAYS)])
    old = contacts.old_data(c); n = len(old["contacts"]) + sum(old["companies_to_recheck"].values())
    if n: out["old_data"] = dict(what="old_data", n=n, names=[], at=None)
    add("findings", [r["finding"] for r in rows("SELECT finding FROM improvements WHERE status='open' AND authority='user' ORDER BY created_at")])
    return [out[w] for w in WHAT if w in out]

def show(c): return dict(sending=sending(c), todo=todo(c))
