"""One list of what waits for a person, and why nothing goes out. Synthetic only."""
import json, re, uuid
import pytest
from psycopg.types.json import Jsonb
from cme.db import ROOT
from cme.core import operations as ops
from cme.guardian import policy as G
from cme.sales import replies, today as T
from helpers import outreach
from service import client
from test_company_rule import firm, person, qualified
from test_sales_loop import svc
from test_sending import reply, send

def look(db, ws):
    with db.scope(ws) as c: return T.show(c)
items = lambda r: {i["what"]: i for i in r["todo"]}
stage = lambda r: r["sending"]["stage"]
def opp(owner, ws, decision="qualified_candidate", *reasons):
    p = owner.execute("INSERT INTO products(workspace_id,name) VALUES (%s,%s) RETURNING id", (ws, uuid.uuid4().hex)).fetchone()["id"]; k = firm(owner, ws)
    return owner.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,%s,%s) RETURNING id", (ws, p, k, decision, Jsonb(dict(reasons=list(reasons))))).fetchone()["id"]

def test_each_empty_step_is_named(db, owner, ws):
    r = look(db, ws); assert stage(r) == "products" and r["todo"] == [] and r["sending"]["live"] is False
    owner.execute("INSERT INTO products(workspace_id,name) VALUES (%s,'p')", (ws,)); assert stage(look(db, ws)) == "opportunities"
    opp(owner, ws, "research_needed", "DEMAND_UNKNOWN", "LANGUAGE"); r = look(db, ws); assert stage(r) == "qualified" and {x["code"]: x["n"] for x in r["sending"]["not_qualified"]} == dict(DEMAND_UNKNOWN=1, LANGUAGE=1)
    opp(owner, ws); assert stage(look(db, ws)) == "messages"
    x = outreach(owner, ws, message=dict(qa_status="block", qa_reasons=["TOO_LONG"])); r = look(db, ws); assert stage(r) == "passed" and r["sending"]["text_problems"] == [dict(code="TOO_LONG", n=1)]
    owner.execute("UPDATE messages SET qa_status='pass' WHERE id=%s", (x["message"],)); assert stage(look(db, ws)) == "operations"
def test_waiting_for_approval_then_sent(db, owner, ws):
    x = outreach(owner, ws)
    with db.scope(ws) as c: ops.prepare(c, ws, x["message"], x["sender"], "a", G.load_policy())
    r = look(db, ws); assert stage(r) == "approval" and items(r)["approvals"]["n"] == 1
    y = outreach(owner, ws); assert send(db, ws, y)[1][0] == "confirmed"; assert look(db, ws)["sending"]["steps"]["sent"] == 1
def test_reasons_say_who_can_end_them_and_what_is_over(db, owner, ws):
    x = outreach(owner, ws, country="DE"); send(db, ws, x)
    with db.scope(ws) as c: G.set_stop(c, ws, "workspace", "t")
    y = outreach(owner, ws); send(db, ws, y); r = look(db, ws); b = {(z["family"], z["detail"]): z for z in r["sending"]["blocked"]}; assert stage(r) == "blocked" and r["sending"]["steps"]["blocked"] == 2
    assert b["EMERGENCY_STOP", ""]["kind"] == "you" and b["EMERGENCY_STOP", ""]["over"] == 0 and any(f == "RECIPIENT_CONSENT_REQUIRED" and d == "DE" for f, d in b) and items(r)["stop"]["n"] == 1
    owner.execute("UPDATE stops SET cleared_at=clock_timestamp() WHERE workspace_id=%s", (ws,)); r = look(db, ws); assert "stop" not in items(r); assert next(z for z in r["sending"]["blocked"] if z["family"] == "EMERGENCY_STOP")["over"] == 1  # it does not start again by itself, and the page says so
def test_some_left_and_some_stopped(db, owner, ws):
    x, y = outreach(owner, ws), outreach(owner, ws, country="DE"); send(db, ws, x); assert stage(look(db, ws)) == "sent"; send(db, ws, y); r = look(db, ws); assert stage(r) == "partly" and r["sending"]["steps"]["sent"] == r["sending"]["steps"]["blocked"] == 1
def test_one_answer_is_one_line(db, owner, ws):
    k = firm(owner, ws); x = person(owner, ws, k); send(db, ws, x); reply(db, ws, x, "Who are you?"); i = items(look(db, ws)); assert i["answers"]["n"] == 1 and len(i["answers"]["names"]) == 1 and "check" not in i
    z = outreach(owner, ws, contact=dict(needs_person="restored", company="Other")); i = items(look(db, ws)); assert i["answers"]["n"] == 1 and i["check"]["n"] == 1 and i["check"]["names"] == ["Other"]
def test_counts_are_not_cut(db, owner, ws):
    for _ in range(3): outreach(owner, ws)
    owner.execute("INSERT INTO contacts(workspace_id,email,address_hash,company,jurisdiction,recipient_type,address_status,needs_person) SELECT %s,'h'||g||'@x.invalid',md5(g::text||%s),'Co '||g,'US','corporate','verified','restored' FROM generate_series(1,250) g", (ws, str(ws)))
    i = items(look(db, ws)); assert i["check"]["n"] == 250 and len(i["check"]["names"]) <= 5
def test_a_paused_sender_and_old_failures(db, owner, ws):
    x = outreach(owner, ws, sender=dict(health="paused", pause_reason="COMPLAINT")); i = items(look(db, ws)); assert i["senders"]["n"] == 1
def test_looking_changes_nothing(db, owner, ws):
    x = outreach(owner, ws, country="DE"); send(db, ws, x); tables = ("audit", "tasks", "operations", "outbox"); n = lambda: [owner.execute(f"SELECT count(*) n FROM {t}").fetchone()["n"] for t in tables]; a = n(); look(db, ws); look(db, ws); assert n() == a
def test_another_workspace_sees_nothing(db, owner, ws):
    x = outreach(owner, ws, contact=dict(needs_person="restored")); other = owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", (uuid.uuid4().hex,)).fetchone()["id"]; r = look(db, other); assert r["todo"] == [] and stage(r) == "products"

UI = (ROOT / "backend/cme/ui.html").read_text()
def codes():
    out = set()
    for f in sorted(x for d in ("guardian", "core", "sales", ".") for x in (ROOT / "backend/cme" / d).glob("*.py")):  # every file, so that a new one cannot be forgotten
        s = re.sub(r"events\.audit\(.*", "", f.read_text()); found = re.findall(r'(?:DENY|REVIEW|PAUSE|G\.\w+), f?"([^"]+)"', s) + [y for x in re.findall(r'(?:DENY|REVIEW|PAUSE), ("[^"]+" if .*? else "[^"]+")', s) for y in re.findall(r'"([A-Z_]{5,})"', x)] + re.findall(r'cancel_operations\(c, "([^"]+)"', s) + re.findall(r'why = \["([^"]+)"\]|\["([A-Z_]{5,})"\]|\'\{([A-Z_]{5,})\}\'|array_append\(reasons,\'([A-Z_]+)\'\)', s)
        for x in found: out |= {y for y in ([x] if isinstance(x, str) else x) if y}
    fill = lambda x: re.sub(r"\{side\}", "RECIPIENT", re.sub(r"\{country\}", "DE", x)).replace("{recipient_type.upper()}", "UNKNOWN")
    out = {"MESSAGE_SENT" if x == "MESSAGE_" else x for x in out}
    return {re.sub(r"_$", "_X", re.sub(r"\{[^}]*\}", "X", fill(x))) for x in out if re.match(r"[A-Z{]", x)}
def test_every_reason_of_the_code_is_known_and_has_words():
    assert {"CONSENT_NOT_PROVEN", "CONTACT_ORIGIN_NOT_ALLOWED", "CONTACT_ORIGIN_MISSING"} <= codes(); found = codes() | {"SUPPRESSED_OPT_OUT", "ADDRESS_INVALID", "SENDER_HEALTH_PAUSED", "QA_BLOCK", "SENDER_CH_RULE_UNVERIFIED", "SENDER_DE_CONSENT_REQUIRED", "RECIPIENT_DE_SENDER_INFO_MISSING:postal_address", "MESSAGE_SENT"}; assert len(found) > 30
    words = set(re.findall(r"(\w+):", re.search(r"const BLOCK=\{(.*?)\};", UI, re.S)[1])); kinds = set(re.findall(r"(\w+):", re.search(r"const ENDS=\{(.*?)\};", UI, re.S)[1]))
    for x in found:
        k, f, _ = T.kind(x); assert k != "unknown", x; assert f in words, (x, f); assert k in kinds, k
def test_an_unknown_reason_is_shown_as_it_is(): assert T.kind("SOMETHING_NEW") == ("unknown", "SOMETHING_NEW", "")
def test_every_line_and_stage_has_words():
    for name, want in (("TODO", T.WHAT), ("STAGE", T.STAGES)): assert set(want) <= set(re.findall(r"(\w+):", re.search(rf"const {name}=\{{(.*?)\}};", UI, re.S)[1])), name
def test_over_http(svc, dbname):
    a = client(svc, dbname, ("read",)); r = a.get("/v1/today"); assert r.status_code == 200 and r.json()["sending"]["stage"] == "products"; assert client(svc, dbname, ("write",)).get("/v1/today").status_code == 403
