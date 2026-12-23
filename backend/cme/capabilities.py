"""Capability registry and the handlers of the first workflow. Every handler is deterministic code."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
import yaml
from psycopg.types.json import Jsonb
from .core import budget, events, operations, tasks
from .db import EFFECT_LOCK, ROOT
from .discovery import adapters, notices, sources
from .errors import CmeError
from .guardian import contacts, policy as G, proof, senders
from .intelligence import economics, fit, product, signals
from .sales import compose, qa

@dataclass(frozen=True)
class Capability:
    id: str; version: str; purpose: str; inputs: tuple; outputs: tuple; run: Callable; external: bool = False; level: str = "L4"

REG = {}
def cap(id, purpose, inputs, outputs, external=False):
    def deco(f): REG[id] = Capability(id, "1.0.0", purpose, inputs, outputs, f, external); return f
    return deco

def manifest():
    return [dict(id=c.id, version=c.version, purpose=c.purpose, inputs=c.inputs, outputs=c.outputs, reads_external_sources=c.external, communicates_externally=False, implementation_level=c.level) for c in REG.values()]

def _pv(ctx):
    r = ctx.query("SELECT v.*, p.name FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (ctx.input["product_id"],))
    if not r: raise CmeError("scope_mismatch", "product")
    return r[0]

@cap("product.analyze", "Structured product document to evidence-linked passport", ("product_id",), ("passport", "readiness"))
def _(ctx):
    v = _pv(ctx); p = product.load(v); p["lines_not_placed"] = len(p.pop("unread"))
    def save(c):
        c.execute("UPDATE product_versions SET passport=%s WHERE product_id=%s AND version=%s", (Jsonb(p), v["product_id"], v["version"]))
        for cl in p["claims"]:
            c.execute("INSERT INTO evidence(workspace_id,task_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,adapter_version) VALUES (%s,%s,%s,%s,%s,'product_claim','unverified','product_document','1',%s,'owner',%s,'{internal_research}',now(),'rules-1')",
                      (ctx.ws, ctx.task["id"], str(v["product_id"]), "not_available" if cl["status"] == "not_available" else cl["section"], Jsonb(cl["text"]), cl["locator"], v["data_mode"]))
    return dict(passport=p, readiness=product.readiness(p), product_version=v["version"]), save

@cap("market.evaluate", "Economics of given market scenarios; unknown inputs stay unknown", ("scenarios",), ("markets",))
def _(ctx):
    m = [dict(name=s.get("name"), assumptions=s, result=economics.evaluate(s)) for s in ctx.input.get("scenarios", [])]
    return dict(markets=m, note="scenario, not a forecast" if m else "no market assumptions supplied: demand unknown"), None

@cap("source.plan", "Choose permitted sources for the needed fields", ("country",), ("routes",))
def _(ctx):
    s = sources.load()
    return dict(routes={f: sources.route(s, f, ctx.input["country"]) for f in ("demand", "company_identity", "hiring_signal")}), None

@cap("company.discover", "Collect companies from the planned sources", ("queries",), ("collections",), external=True)
def _(ctx):
    plan, src, out, todo = ctx.dep("sources")["routes"], sources.load(), {}, []
    for need, query in ctx.input.get("queries", {}).items():
        r = plan.get(need)
        if not r or r["decision"] != "allow": out[need] = dict(status="hold", rejected=r and r["rejected"]); continue
        if ctx.mode != "live_read": out[need] = dict(status="planned_only", source=r["source"], reason="dry_run makes no network calls"); continue
        if src[r["source"]].get("daily_searches"):
            with ctx.db.scope(ctx.ws) as c: sources.reserve(c, ctx.ws, r["source"], src[r["source"]]["daily_searches"], query, ctx.task["id"])
        recs, at, total = adapters.collect(r["source"], src[r["source"]], query, ctx.fetch)
        todo.append((need, r["source"], recs, at, total, query))
    def save(c):
        c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # first, because a correction can end the reason for a message
        for need, sid, recs, at, total, query in todo:
            out[need] = dict(status="collected", source=sid, data_mode="live", available=total, **(dict(incomplete=True) if adapters.partial(sid, query, recs, total) else {})) | adapters.store(c, ctx.ws, src[sid], recs, at, "live", ctx.task["id"])
            if query.get("procedures") and total is not None and total <= len(recs):  # the whole history was read. A procedure without any notice in the answer was not checked: we hold at least one
                for x in sorted({r.detail.get("procedure_id") for r in recs} & set(query["procedures"])): c.execute("INSERT INTO notice_reads(workspace_id,source_locator,read_at) VALUES (%s,%s,%s) ON CONFLICT (workspace_id,source_locator) DO UPDATE SET read_at=greatest(notice_reads.read_at,excluded.read_at)", (ctx.ws, "procedure:" + x, at))
            here = out[need]["company_ids"]; also = {str(x["k"]) for x in c.execute("SELECT DISTINCT company_id k FROM opportunities WHERE company_id=ANY(%s::uuid[]) AND product_id::text<>%s", (here, str(ctx.input.get("product_id")))).fetchall()}  # other products decide again too
            if src[sid].get("daily_searches"): sources.answered(c, sid, query)
            for k in sorted(notices.companies_of(c, [x.locator for x in recs]) - set(here) | also): redecide(c, ctx.ws, k)  # a correction can be published under another name of the buyer
            out[need]["company_ids"] = sorted(set(out[need]["company_ids"]) | set(adapters.snapshot(c, ctx.ws, src[sid], sid, query, recs, at, ctx.task["id"])))
    return dict(collections=out), save

@cap("opportunity.evaluate", "Hard gates for every company; no contact permission included", ("product_id",), ("opportunities", "counts"))
def _(ctx):
    p, col = ctx.dep("product")["passport"], ctx.dep("discovery")["collections"]
    m = ctx.dep("market")["markets"]; eco = m[0]["result"] if m else None
    ids = sorted({i for x in col.values() for i in x.get("company_ids", [])})
    with ctx.db.scope(ctx.ws) as c: res = assess(c, ctx.input["product_id"], p, ids, eco)
    counts, search = {}, searched(col)
    for _, d in res: counts[d["decision"]] = counts.get(d["decision"], 0) + 1
    def save(c):  # decided again here: a person may have added a fact since the lines above
        c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); store_decisions(c, ctx.ws, ctx.input["product_id"], assess(c, ctx.input["product_id"], current(c, ctx.input["product_id"]) or p, ids, eco))  # also with today's product
    return dict(opportunities=[dict(company=r["name"], country=r["country"], **d) for r, d in res], counts=counts, search=search), save

@cap("contract.expiring", "Public contracts that end in some months, from award notices; a list to look at, no demand and no opportunity", ("product_id", "country", "query"), ("read", "available", "contracts"), external=True)
def _(ctx):
    from .discovery import contracts
    q = ctx.input["query"]; note = dict(ends_from=q["ends_from"], ends_to=q["ends_to"])
    if ctx.mode != "live_read": return dict(status="planned_only", read=0, available=None, incomplete=False, contracts=0) | note, None
    from datetime import datetime, timezone
    at = datetime.now(timezone.utc); src = sources.load()["ted"]; sources.require(src, "persist"); rows, seen, total = contracts.collect(q, src, ctx.fetch)
    return dict(status="collected", read=seen, available=total, incomplete=total > seen, contracts=len(rows)) | note, lambda c: contracts.save(c, ctx.ws, ctx.input["product_id"], ctx.input["country"], ctx.task["id"], rows, at)

def searched(col):
    """What was really searched. An empty list of companies must never look like 'nobody needs this'."""
    if not col: return dict(status="nothing_searched", detail="The goal has no query, so no source was read. See the sources for this country and give a query.")
    s = {x["status"] for x in col.values()}; hold = sorted(k for k, x in col.items() if x["status"] == "hold")
    if s == {"hold"}: return dict(status="no_source", fields=hold, detail="No permitted source covers this need in this country. This says nothing about demand.")
    if "collected" not in s: return dict(status="planned_only", detail="dry_run reads no source. Use live_read to search.") | (dict(no_source=hold) if hold else {})
    n, part = sum(x.get("raw_records", 0) for x in col.values()), any(x.get("incomplete") for x in col.values())
    return dict(status="searched", records=n, available=sum(x.get("available") or 0 for x in col.values())) | (dict(no_source=hold) if hold else {}) | (dict(incomplete=True, detail="The source has more than was read here. Use a shorter period or narrower words.") if part else {} if n else dict(detail="The source was read and has no match for this query."))

def start_goal(c, ws, key, objective, product_id, mode, inp):
    """Create a goal and its tasks once per key. Returns its id and the task ids."""
    w = workflow(); g = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,product_id,mode,workflow) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,dedup_key) DO NOTHING RETURNING id", (ws, key, objective, product_id, mode, Jsonb(w))).fetchone() \
        or c.execute("SELECT id FROM goals WHERE dedup_key=%s AND objective=%s AND mode=%s", (key, objective, mode)).fetchone()
    if not g: raise CmeError("conflict", "idempotency key reused with a different goal")
    ids = {}
    for n in validate_workflow(w): ids[n["id"]] = tasks.enqueue(c, ws, n["capability"].split("@")[0], inp, f"{g['id']}:{n['id']}", g["id"], n["id"], [ids[d] for d in n.get("depends_on", [])])
    return g["id"], ids

NEED_DAYS = 180  # an uncalibrated start value: after this a confirmed need has to be asked again
def assess(c, product_id, p, ids, eco):
    """Decision for each company from stored evidence, facts and confirmed needs."""
    rows = c.execute("SELECT c.*, (o.need->>'at')::timestamptz>now()-make_interval(days=>%s) AS need_ok, o.profile->'economics' AS eco FROM companies c LEFT JOIN opportunities o ON o.company_id=c.id AND o.product_id=%s WHERE c.id=ANY(%s::uuid[])", (NEED_DAYS, product_id, ids)).fetchall()
    ev, into = {}, {str(x["id"]): str(x["merged_into"]) for x in c.execute("SELECT id, merged_into FROM companies WHERE merged_into=ANY(%s::uuid[])", (ids,))}  # evidence of a merged record counts for the company that was kept
    for e in c.execute("SELECT entity, field, value, source_locator, independence_group, observed_at, event_at, expires_at FROM evidence WHERE entity=ANY(%s) AND field IN ('job','job_snapshot')", ([*ids, *into],)).fetchall(): ev.setdefault(into.get(e["entity"], e["entity"]), []).append(e)
    for k, gs in notices.of_companies(c, ids).items(): ev.setdefault(k, []).extend(dict(field=g["kind"], value=g["title"], source_locator=g["url"], independence_group=g["origin"], observed_at=g["read_at"], event_at=g["published"], expires_at=g["deadline"]) for g in gs)
    cap_ = c.execute("SELECT total-used AS free FROM capacity WHERE name='delivery'").fetchone(); free = cap_ and cap_["free"]
    now, res = datetime.now(timezone.utc), []
    for r in rows:
        e_ = eco or r["eco"]  # a run without price scenarios keeps the last calculation
        s = signals.fuse(signals.from_evidence(ev.get(str(r["id"]), []), p["signals"]), {k: v["relevance"] for k, v in signals.life().items()}, now, life=signals.life())
        res.append((r, fit.qualify(p, r["attributes"] | dict(name=r["name"]), need="verified" if r["need_ok"] else "inferred" if s["active"] else None, demand_known=bool(s["active"] or r["need_ok"]), economics=e_, capacity=free) | dict(signals=s["active"][:5], signal_together=signals.together(s["active"]), ended_signals=len(s["ended"]), economics=e_)))
    return res

def store_decisions(c, ws, product_id, res):
    for r, d in res:
        c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,%s,%s) ON CONFLICT (workspace_id,product_id,company_id) DO UPDATE SET decision=excluded.decision, profile=excluded.profile", (ws, product_id, r["id"], d["decision"], Jsonb(d)))

def refresh(c, ws, opportunity_id):
    """Decide again from today's product version, evidence and facts. Returns the stored opportunity with company and product."""
    o = c.execute("SELECT * FROM opportunities WHERE id=%s FOR UPDATE", (opportunity_id,)).fetchone()
    if not o: raise CmeError("not_found", "opportunity")
    if c.execute("SELECT merged_into m FROM companies WHERE id=%s", (o["company_id"],)).fetchone()["m"]: raise CmeError("conflict", "this record was merged into another company; use that one")
    v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (o["product_id"],)).fetchone()
    store_decisions(c, ws, o["product_id"], assess(c, o["product_id"], product.load(v), [str(o["company_id"])], o["profile"].get("economics")))
    return c.execute("SELECT o.*, k.name, k.country, k.data_mode, p.name product FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id WHERE o.id=%s", (opportunity_id,)).fetchone()

def decisions(c, opportunity_id):
    """The stored decision and the one that today's evidence, facts, need and capacity give. Reads only."""
    o = c.execute("SELECT o.*, k.merged_into m FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE o.id=%s", (opportunity_id,)).fetchone()
    if o["m"]: return {"merged"}
    v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (o["product_id"],)).fetchone()
    return {o["decision"], *(d["decision"] for _, d in assess(c, o["product_id"], product.load(v), [str(o["company_id"])], o["profile"].get("economics")))}

def current(c, product_id):
    v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (product_id,)).fetchone()
    return v and product.load(v)

def product_changed(c, ws, product_id):
    """Every company of this product is decided again. The caller holds the effect lock; messages of the older version were already invalidated."""
    ids = [str(x["company_id"]) for x in c.execute("SELECT o.company_id FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE o.product_id=%s AND k.merged_into IS NULL ORDER BY o.id", (product_id,)).fetchall()]
    if ids and (p := current(c, product_id)): store_decisions(c, ws, product_id, assess(c, product_id, p, ids, None))
    return len(ids)

def redecide(c, ws, company_id):
    """Facts and evidence belong to the company, so every product decides again. A message that is no longer justified is cancelled."""
    out = {}
    for x in c.execute("SELECT id FROM opportunities WHERE company_id=%s ORDER BY id", (company_id,)).fetchall():
        n = out[x["id"]] = refresh(c, ws, x["id"])
        if n["decision"] != "qualified_candidate": budget.cancel_operations(c, "OPPORTUNITY_NOT_QUALIFIED", "message_id IN (SELECT id FROM messages WHERE opportunity_id=%s)", (x["id"],))
    return out

def qualified(o, i):
    """A message for an opportunity needs a qualified one, for this product and exactly this company."""
    if str(o["product_id"]) != str(i["product_id"]): raise CmeError("not_found", "opportunity")
    if o["data_mode"] != "synthetic": raise CmeError("policy_denied", "real company: sending is not authorised, only a preview is possible")
    if o["decision"] != "qualified_candidate": raise CmeError("insufficient_evidence", f"opportunity is {o['decision']}: {', '.join(o['profile'].get('reasons', []))}")
    if (o["name"], o["country"]) != (i["recipient"]["company"], i["recipient"]["country"]): raise CmeError("scope_mismatch", "recipient is not the company of the opportunity")

@cap("message.draft", "Sandbox message from proven product claims for a synthetic recipient", ("product_id", "recipient", "sender", "language"), ("message_id", "sender_id", "subject", "body", "claims"))
def _(ctx):
    v, i = _pv(ctx), ctx.input; r, s = i["recipient"], i["sender"]
    if v["data_mode"] != "synthetic" or not r["email"].endswith(".invalid") or not s["email"].endswith(".invalid"): raise CmeError("policy_denied", "the sales loop accepts synthetic data only")
    out = compose.compose(product.load(v), v["name"], r["company"], s, i["language"])
    oid = i.get("opportunity_id")
    def save(c):
        c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # first lock, as everywhere
        if oid: qualified(refresh(c, ctx.ws, oid), i)
        k = contacts.import_contact(c, ctx.ws, r["email"], r["company"], r["country"], r["type"], mailbox_verified=True)  # synthetic mailbox
        if not k["id"]: raise CmeError("policy_denied", "recipient is suppressed")
        proof.add_origin(c, ctx.ws, k["id"], "synthetic", "sandbox", datetime.now(timezone.utc).date())
        sid = senders.profile(c, ctx.ws, s)
        m = c.execute("INSERT INTO messages(workspace_id,contact_id,product_id,product_version,campaign,subject,body,claims,opportunity_id) VALUES (%s,%s,%s,%s,'sandbox',%s,%s,%s,%s) RETURNING id", (ctx.ws, k["id"], v["product_id"], v["version"], out["subject"], out["body"], Jsonb(out["claims"]), oid)).fetchone()
        out.update(message_id=str(m["id"]), sender_id=str(sid))
    out.update(message_id=None, sender_id=None)
    return out, save

@cap("message.review", "Independent rule check of the stored text", ("product_id",), ("status", "reasons"))
def _(ctx):
    v, d, i = _pv(ctx), ctx.dep("draft"), ctx.input; out = dict(status=None, reasons=None)
    p = product.load(v)
    def save(c):
        others = [x["company"] for x in c.execute("SELECT DISTINCT company FROM contacts WHERE company<>%s", (i["recipient"]["company"],)) if not compose.own_word(x["company"])]
        written = c.execute("SELECT product_version FROM messages WHERE id=%s", (d["message_id"],)).fetchone()
        if not written: raise CmeError("policy_denied", "message was deleted")
        out.update(qa.review(c, d["message_id"], p, dict(company=i["recipient"]["company"], other_companies=others, language=i["language"], sender_name=i["sender"]["name"], product_version=written["product_version"], current_version=v["version"])))
    return out, save

@cap("operation.prepare", "First Guardian gate; result waits for approval, is held or denied", ("product_id",), ("operation_id", "state", "reasons"))
def _(ctx):
    d, out = ctx.dep("draft"), dict(operation_id=None, state=None, reasons=None)
    def save(c):
        o = operations.prepare(c, ctx.ws, d["message_id"], d["sender_id"], f"goal:{ctx.task['goal_id']}", G.load_policy())
        out.update(operation_id=str(o["id"]), state=o["state"], reasons=o["reasons"])
    return out, save

@cap("operation.execute", "Second Guardian gate, then the sandbox provider. Contacts nobody", ("operation_id",), ("state", "reasons"))
def _(ctx):
    prov = operations.DurableSandbox(ctx.db, ctx.ws)
    state, reasons = operations.execute(ctx.db, ctx.ws, ctx.input["operation_id"], prov, G.load_policy())
    if state in ("dispatched", "outcome_unknown"):  # an earlier attempt died or timed out: ask, never send again
        state = operations.reconcile(ctx.db, ctx.ws, prov).get(ctx.input["operation_id"], state)
        if state in ("dispatched", "outcome_unknown"): raise CmeError("provider_unavailable", "result still unknown")
    return dict(state=state, reasons=reasons), None

def workflow(name="b2b_research_v1"):
    return yaml.safe_load((ROOT / "workflows" / f"{name}.yaml").read_text())

def validate_workflow(w):
    """Known capabilities, no unknown dependency, no cycle, step limit."""
    nodes = {n["id"]: n for n in w["nodes"]}
    if len(nodes) != len(w["nodes"]) or len(nodes) > min(w.get("limits", {}).get("max_steps", 30), 30): raise CmeError("invalid_schema", "duplicate nodes or too many steps")
    order, seen = [], set()
    for n in nodes.values():
        if n["capability"].split("@")[0] not in REG: raise CmeError("invalid_schema", f"unknown capability {n['capability']}")
        if set(n.get("depends_on", [])) - set(nodes): raise CmeError("invalid_schema", "unknown dependency")
    while len(order) < len(nodes):
        ready = [i for i, n in nodes.items() if i not in seen and set(n.get("depends_on", [])) <= seen]
        if not ready: raise CmeError("invalid_schema", "cycle")
        order += ready; seen |= set(ready)
    return [nodes[i] for i in order]
