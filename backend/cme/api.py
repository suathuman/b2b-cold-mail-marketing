"""Local REST API, loopback only. The workspace always comes from the token, never from the request."""
import asyncio, hashlib, json, os, re, uuid
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from typing import Annotated, Literal
from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator
from starlette.requests import ClientDisconnect
import psycopg
from psycopg.types.json import Jsonb
from . import capabilities as K
from .core import events, operations, tasks
from .db import EFFECT_LOCK, ROOT, Database
from .discovery import contracts, merge, notices, watch
from .errors import CmeError
from .guardian import contacts, policy as G, company, proof, senders
from .intelligence import feedback
from .revenue import ledger
from .sales import pipeline, replies, today
from .worker import Workers

HTTP = dict(unauthorized=401, scope_mismatch=403, policy_denied=403, approval_required=403, not_found=404, conflict=409, invalid_schema=422, insufficient_evidence=422, budget_exhausted=402, busy=503)
class In(BaseModel): model_config = ConfigDict(extra="forbid")
KEYS = re.compile(rb'(?<!\\)(?:\\\\)*"\s*:')
class ProductIn(In): name: str = Field(min_length=1, max_length=200); document: str = Field(min_length=1, max_length=200_000); source_label: str = Field("product.md", max_length=200); data_mode: Literal["synthetic", "user_document"] = "user_document"
def shallow(v):
    """At most 20 levels. Deeper data has no meaning here and breaks everything that walks through it."""
    todo = [(v, 0)]
    while todo:
        x, d = todo.pop()
        if d > 20: raise ValueError("nested too deep")
        if isinstance(x, (dict, list)): todo += [(y, d + 1) for y in (x.values() if isinstance(x, dict) else x)]
    return v
class GoalIn(In):
    _s = field_validator("scenarios", "queries", mode="before")(shallow)
    objective: str = Field(min_length=1, max_length=2000); product_id: uuid.UUID; country: str = Field(pattern="^[A-Z]{2}$"); mode: Literal["dry_run", "live_read"] = "dry_run"
    scenarios: list[dict] = Field([], max_length=20); queries: dict[Literal["demand", "company_identity", "hiring_signal"], dict] = {}; idempotency_key: str = Field(min_length=1, max_length=200)
Synthetic = Annotated[str, Field(pattern=r"^[A-Za-z0-9._+-]{1,64}@[A-Za-z0-9.-]{1,180}\.invalid$")]  # reserved domain, cannot exist
Line = Annotated[str, Field(pattern=r"^[^\r\n<>]{1,200}$")]
Country = Annotated[str, Field(pattern="^[A-Z]{2}$")]
class RecipientIn(In): company: Line; email: Synthetic; country: Country; type: Literal["corporate", "individual", "unknown"] = "unknown"
class SenderIn(In): name: Line; email: Synthetic; postal_address: Line; country: Country
class OutreachIn(In): product_id: uuid.UUID; recipient: RecipientIn; sender: SenderIn; language: Literal["en", "de"] = "en"; opportunity_id: uuid.UUID | None = None; idempotency_key: str = Field(min_length=1, max_length=200)
class CapacityIn(In): total: Annotated[int, Field(ge=0, le=100000)]
class PreviewIn(In): sender: SenderIn; language: Literal["en", "de"] = "en"
class ApproveIn(In): content_hash: str = Field(pattern="^[0-9a-f]{64}$")
class ReplyIn(In): event_id: str = Field(min_length=1, max_length=200); sender: str = Field(min_length=3, max_length=320); text: str = Field(max_length=100_000); headers: dict[str, str] = {}; message_id: uuid.UUID | None = None
class ReleaseIn(In): country: Country | None = None; type: Literal["corporate", "individual", "unknown"] | None = None; written_by: Literal["person", "machine"] | None = None; not_before: date | None = None
class WaitIn(In): until: date | None
class ObjectionIn(In): reason: Literal["price", "existing_solution", "integration", "security", "timing", "value", "missing_feature", "authority"]; note: Annotated[str, Field(max_length=300)] = ""
class FeedbackIn(In): key: Annotated[str, Field(pattern=r"^(objection|not_fit):[\w -]{1,130}$")]; decision: Literal["accepted", "done", "dismissed", "open"]; mode: Literal["synthetic", "live"]
class SettleIn(In): sent: bool
class HeadingsIn(In): version: int; sections: dict[Annotated[str, Field(min_length=1, max_length=200)], Literal["ignore", "status", "features", "limits", "benefits", "languages", "price", "scope", "industries", "requirements", "references", "signals"]] = Field(min_length=1, max_length=100)
LineId = Annotated[str, Field(pattern=r"^\d{1,6}\.\d{1,4}$")]
class ProposalIn(In): version: int; sections: dict[LineId, Literal["status", "features", "limits", "benefits", "languages", "price", "scope", "industries", "requirements", "references", "signals"]] = Field(min_length=1, max_length=400)
class DecideIn(In): proposal: uuid.UUID; accept: bool; leave_out: list[LineId] = Field([], max_length=400)
Word = Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[^<>\x00-\x1f]*\w[^<>\x00-\x1f]*$")]
class ProductFactsIn(In):
    """None means: use what the reader found."""
    version: int; maturity: Literal["idea", "prototype", "ready"] | None = None; languages: list[Word] | None = Field(None, min_length=1, max_length=20); industries: list[Word] | None = Field(None, max_length=30)
    minimums: dict[Word, Annotated[float, Field(ge=0, le=10**12, allow_inf_nan=False, strict=True)]] | None = Field(None, max_length=20)
Money = Annotated[int, Field(ge=1, le=10**13)]; Currency = Annotated[str, Field(pattern="^[A-Z]{3}$")]
class DealIn(In): opportunity_id: uuid.UUID; currency: Currency; value_minor: Money | None = None
class StageIn(In): stage: Literal["engaged", "discovery", "evaluation", "proposal", "negotiation", "contracted", "lost", "paused", "disqualified", "cancelled", "qualified"]; reason: Annotated[str, Field(min_length=1, max_length=300)] | None = None; signed_ref: Annotated[str, Field(min_length=3, max_length=300)] | None = None; value_minor: Money | None = None
class EndIn(In): how: Literal["completed", "churned"]; reason: Annotated[str, Field(min_length=1, max_length=300)]
class LedgerIn(In): kind: Literal["payment", "refund", "chargeback"]; provider: Line; event_id: Line; currency: Currency; amount_minor: Money; occurred_at: AwareDatetime
class WatchIn(In): product_id: uuid.UUID; country: str = Field(pattern="^[A-Z]{2}$"); demand: dict
class RampIn(In): domain_since: date; start: date; daily_cap: int = Field(ge=1, le=25)
class ResumeIn(In): reason: str = Field(min_length=3, max_length=500)
class CompanyReleaseIn(ResumeIn): seen: AwareDatetime  # 'latest' of the list the person looked at
class DailyIn(In): on: bool
class MarkIn(In): mark: Literal["bid", "not_interested", "none"]; notice: Annotated[str, Field(max_length=500)] | None = None; note: Annotated[str, Field(max_length=1000)] = ""
class ExpiringIn(In):
    product_id: uuid.UUID; country: Country; cpv: Annotated[str, Field(pattern=r"^\d{1,8}$")] | None = None; words: list[Annotated[str, Field(max_length=60)]] = Field([], max_length=5)
    from_months: Annotated[int, Field(ge=0, le=59)] = 6; to_months: Annotated[int, Field(ge=1, le=60)] = 18; idempotency_key: Annotated[str, Field(min_length=1, max_length=150)]
class OriginIn(In): kind: Literal["public_register", "public_notice", "company_website", "given_by_person", "bought_list"]; locator: Annotated[str, Field(pattern=r"^\S[^\r\n]{2,499}$")]; collected_on: date
class ConsentIn(In): basis: Literal["express_consent", "requested_contact", "existing_customer"]; channel: Literal["double_opt_in", "signed_form", "mail_from_person", "contract", "phone"]; wording: Annotated[str, Field(max_length=2000)] = ""; given_at: AwareDatetime; sender: Synthetic; evidence: Annotated[str, Field(pattern=r"^\S[^\r\n]{2,499}$")]
class DeleteIn(In):
    email: Annotated[str, Field(min_length=3, max_length=320)]
    @field_validator("email")
    @classmethod
    def one(cls, v):
        """'Done' for a text that names nobody would be a false promise."""
        if not (a := G.one_address(v)): raise ValueError("exactly one e-mail address")
        return a
class SameIn(In): keep: uuid.UUID; other: uuid.UUID; decision: Literal["same", "different"]
class FactsIn(In):
    source: Line; facts: dict[Annotated[str, Field(min_length=1, max_length=60)], Annotated[int, Field(ge=0, le=10**12)] | Annotated[str, Field(min_length=1, max_length=100)]] = Field({}, max_length=20); need: Annotated[str, Field(min_length=5, max_length=1000)] | None = None
class StopIn(In): reason: str = Field(min_length=1, max_length=500)

def create_app(db=None, workers=2, port=None, fetch=None):
    own = db is None
    @asynccontextmanager
    async def life(app):
        app.state.db = db or Database()
        w = Workers(app.state.db, workers, **({"fetch": fetch} if fetch else {})); w.start()
        yield
        w.close()
        if own: app.state.db.close()
    app = FastAPI(title="Cold Mail Engine", version="0.1.0", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"} if port else None

    URGENT = ("/v1/stop", "/v1/sandbox/replies", "/v1/contacts/delete")  # these never wait for a connection of the pool
    busy = dict(n=0); gate, stop_gate = asyncio.Semaphore(8), asyncio.Semaphore(4)
    @app.middleware("http")
    async def places(req: Request, nxt):
        """The server has 40 threads. 24 for normal requests, 8 for opt-out and deletion, 4 for a stop, which wait for their turn and are never refused."""
        if req.method == "POST":  # the body first: a client that stops in the middle must not hold a place
            n = req.headers.get("content-length", "")
            if "transfer-encoding" in req.headers or not (n.isascii() and n.isdigit() or n == ""): return JSONResponse(dict(error="invalid_schema", detail="content-length required"), 411)
            if int(n or 0) > (1_300_000 if req.url.path in ("/v1/products", "/v1/sandbox/replies") else 200_000): return JSONResponse(dict(error="invalid_schema", detail="request too large"), 413)
            try: raw = await asyncio.wait_for(req.body(), 5)
            except ClientDisconnect: return JSONResponse(dict(error="disconnected"), 400)
            except TimeoutError: return JSONResponse(dict(error="timeout", detail="request body incomplete"), 408)
            if len(KEYS.findall(raw)) > 2000: return JSONResponse(dict(error="invalid_schema", detail="too many fields"), 400)  # each unknown field costs an error message
        if req.url.path in URGENT:
            async with stop_gate if req.url.path == "/v1/stop" else gate: return await nxt(req)
        if busy["n"] >= 24: return JSONResponse(dict(error="busy", detail="too many requests at once, try again"), 503, headers={"retry-after": "2"})
        busy["n"] += 1
        try: return await nxt(req)
        finally: busy["n"] -= 1
    @app.middleware("http")
    async def local_only(req: Request, nxt):
        rid = uuid.uuid4().hex
        if hosts and (req.headers.get("host") not in hosts or req.headers.get("origin") not in (None, *(f"http://{h}" for h in hosts))):
            return JSONResponse(dict(error="policy_denied", request_id=rid), 403)  # DNS rebinding and foreign pages
        r = await nxt(req); r.headers.update({"x-request-id": rid, "cache-control": "no-store", "x-content-type-options": "nosniff", "x-frame-options": "DENY"}); return r
    @app.exception_handler(CmeError)
    async def err(_, e): return JSONResponse(dict(error=e.code, detail=e.detail), HTTP.get(e.code, 400))
    @app.exception_handler(RequestValidationError)
    async def bad(_, e): return JSONResponse(dict(error="invalid_schema", detail=[dict(field=".".join(map(str, x["loc"])), problem=x["msg"]) for x in e.errors()[:20]]), 422)

    def auth(req: Request, cred: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
        if cred:
            with req.app.state.db.unscoped(own=req.url.path in URGENT) as c: r = c.execute("SELECT * FROM auth_token(%s)", (hashlib.sha256(cred.credentials.encode()).hexdigest(),)).fetchone()
            if r: return r
        raise CmeError("unauthorized")
    Auth = Annotated[dict, Depends(auth)]
    def need(a, s):
        if s not in a["scopes"]: raise CmeError("scope_mismatch", f"needs scope {s}")
    def tx(req, a, urgent=False):
        """urgent: stop, opt-out and deletion get their own connection, so requests that wait cannot keep them out."""
        return req.app.state.db.scope(a["workspace_id"], own=urgent)

    @app.get("/", response_class=HTMLResponse)
    def ui():
        return HTMLResponse((ROOT / "backend/cme/ui.html").read_text(), headers={"content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"})
    @app.get("/v1/health")
    def health(req: Request):
        with req.app.state.db.unscoped() as c: c.execute("SELECT 1")
        return dict(status="ok", version=app.version)
    @app.get("/v1/capabilities")
    def caps(a: Auth): need(a, "read"); return dict(capabilities=K.manifest())
    @app.post("/v1/products", status_code=201)
    def add_product(b: ProductIn, req: Request, a: Auth):
        need(a, "write"); ws = a["workspace_id"]
        from .intelligence.fit import RESERVED
        from .intelligence import product
        from .intelligence.product import parse, redact
        if not product.READING.acquire(timeout=10): raise CmeError("busy", "another document is being read, try again")
        try: read = parse(b.document, ""); doc = redact(b.document)  # before the database lock, because a stop waits for that one; one at a time, because reading uses the whole processor
        finally: product.READING.release()
        if bad := read.get("error"): raise CmeError("invalid_schema", bad)
        if bad := sorted(k for k in read["minimums"] if k.lower() in RESERVED): raise CmeError("invalid_schema", "choose another name for this requirement: " + ", ".join(bad))
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            p = c.execute("INSERT INTO products(workspace_id,name,current_version) VALUES (%s,%s,0) ON CONFLICT (workspace_id,name) DO UPDATE SET name=excluded.name RETURNING *", (ws, b.name)).fetchone()
            last = c.execute("SELECT source_text, stated, heading_map, placed FROM product_versions WHERE product_id=%s AND version=%s", (p["id"], p["current_version"])).fetchone()
            if last and last["source_text"] == doc: return dict(product_id=p["id"], version=p["current_version"], changed=False)
            if last and (last["stated"] or last["heading_map"] or last["placed"]): need(a, "approve")  # a new text can undo what a person stated or assigned
            v = p["current_version"] + 1
            c.execute("INSERT INTO product_versions(product_id,workspace_id,version,source_text,source_label,data_mode,heading_map) VALUES (%s,%s,%s,%s,%s,%s,coalesce((SELECT heading_map FROM product_versions WHERE product_id=%s AND version=%s),'{}'))", (p["id"], ws, v, doc, b.source_label, b.data_mode, p["id"], v - 1))  # the user's choices stay valid for the same headings
            c.execute("UPDATE products SET current_version=%s WHERE id=%s", (v, p["id"]))
            c.execute("UPDATE reading_proposals SET status='replaced', decided_at=now() WHERE product_id=%s AND status='open'", (p["id"],))
            if v > 1: events.emit(c, ws, "product.version.changed", p["id"], {"version": v})
        events.dispatch(req.app.state.db, ws)
        return dict(product_id=p["id"], version=v, changed=True, facts_dropped=sorted(last["stated"]) if last else [])
    @app.get("/v1/products/{pid}/headings")
    def headings(pid: uuid.UUID, req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (pid,)).fetchone()
        if not v: raise CmeError("not_found", "product")
        from .intelligence import product
        p = product.load(v)
        return dict(version=v["version"], readiness=product.readiness(p), minimums=p["minimums"], possible_minimums=p["possible_minimums"], possible_proofs=p["possible_proofs"], stated=p["stated"], read=p["read"], languages=p["languages"], industries=p["industries"], maturity=p["maturity"], sections=list(product.SECTIONS), headings=p["headings"], unknown=p["unknown"], claims=[dict(section=x["section"], text=x["text"], status=x["status"]) for x in p["claims"]][:300])
    @app.post("/v1/products/{pid}/headings", status_code=201)
    def assign(pid: uuid.UUID, b: HeadingsIn, req: Request, a: Auth):
        """The user says which section a heading belongs to. This makes a new product version, so older drafts become invalid. It can remove a requirement, so an agent may not do it."""
        need(a, "approve"); ws = a["workspace_id"]
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            from .intelligence import reading
            old = reading.row(c, pid, lock=True)
            if old["version"] != b.version: raise CmeError("conflict", "the product changed meanwhile")
            v = reading.next_version(c, ws, old, "product.headings", sorted(set(b.sections.values())), heading_map=b.sections)
        events.dispatch(req.app.state.db, ws)
        return dict(version=v)
    @app.post("/v1/products/{pid}/facts", status_code=201)
    def product_facts(pid: uuid.UUID, b: ProductFactsIn, req: Request, a: Auth):
        """A person states what the reader could not read. It can loosen a gate, so an agent may not do it. A new document text drops it; proof is not touched."""
        need(a, "approve"); ws = a["workspace_id"]
        from .intelligence.fit import RESERVED
        from .intelligence.languages import CODE, code
        clean = lambda x: " ".join(x.split()); new = {}
        if b.maturity: new["maturity"] = b.maturity
        if b.languages is not None:
            new["languages"] = list(dict.fromkeys(clean(x).replace("İ", "i").lower() for x in b.languages))
            if bad := [x for x in new["languages"] if code(x) not in CODE.values()]: raise CmeError("invalid_schema", "unknown language: " + ", ".join(bad))
        if b.industries is not None: new["industries"] = list(dict.fromkeys(clean(x).lower() for x in b.industries))
        if b.minimums is not None:
            new["minimums"] = {clean(k): int(x) if x == int(x) else x for k, x in b.minimums.items()}
            if len({k.lower() for k in new["minimums"]}) < len(b.minimums): raise CmeError("invalid_schema", "a requirement is named twice")
            if bad := sorted(k for k in new["minimums"] if k.lower() in RESERVED): raise CmeError("invalid_schema", "choose another name for this requirement: " + ", ".join(bad))
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            from .intelligence import reading
            row = reading.row(c, pid, lock=True); old = row["stated"]
            if row["version"] != b.version: raise CmeError("conflict", "the product changed meanwhile")
            if old == new: return dict(version=b.version, changed=False)
            v = reading.next_version(c, ws, row, "product.facts", [f"{k}: {json.dumps(old.get(k), ensure_ascii=False)} -> {json.dumps(new.get(k), ensure_ascii=False)}"[:300] for k in ("maturity", "languages", "industries", "minimums") if old.get(k) != new.get(k)], stated=new)
        events.dispatch(req.app.state.db, ws)
        return dict(version=v, changed=True)
    @app.get("/v1/products")
    def products(req: Request, a: Auth):
        need(a, "read"); from .intelligence import product
        with tx(req, a) as c: rows = c.execute("SELECT v.*, p.name FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version ORDER BY p.name, p.id LIMIT 200").fetchall()
        return dict(products=[dict(product_id=v["product_id"], name=v["name"], version=v["version"], data_mode=v["data_mode"], readiness=product.readiness(p), maturity=p["maturity"], missing=p["unknown"], lines_not_placed=len(p["unread"])) for v in rows for p in [product.load(v)]])
    @app.get("/v1/products/{pid}/unread")
    def unread(pid: uuid.UUID, req: Request, a: Auth):
        need(a, "read"); from .intelligence import reading
        with tx(req, a) as c: return reading.unread(c, pid)
    @app.get("/v1/products/{pid}/proposal")
    def proposal(pid: uuid.UUID, req: Request, a: Auth):
        need(a, "read"); from .intelligence import reading
        with tx(req, a) as c: return reading.show(c, pid)
    @app.post("/v1/products/{pid}/proposal", status_code=201)
    def propose(pid: uuid.UUID, b: ProposalIn, req: Request, a: Auth):
        need(a, "write"); from .intelligence import reading
        with tx(req, a) as c: return reading.propose(c, a["workspace_id"], pid, b.version, b.sections)
    @app.post("/v1/products/{pid}/proposal/decide", status_code=201)
    def decide(pid: uuid.UUID, b: DecideIn, req: Request, a: Auth):
        """A person accepts or refuses what an agent suggested. It can loosen a gate, so an agent may not do it."""
        need(a, "approve"); from .intelligence import reading
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); r = reading.decide(c, a["workspace_id"], pid, b.proposal, b.leave_out, b.accept)
        events.dispatch(req.app.state.db, a["workspace_id"]); return r
    @app.get("/v1/products/{pid}/passport")
    def passport(pid: uuid.UUID, req: Request, a: Auth):
        need(a, "read"); from .intelligence import product, reading
        with tx(req, a) as c: v = reading.row(c, pid)
        p = product.load(v); p["lines_not_placed"] = len(p.pop("unread"))
        return dict(version=v["version"], passport=p, readiness=product.readiness(p))
    @app.post("/v1/goals", status_code=202)
    def add_goal(b: GoalIn, req: Request, a: Auth):
        need(a, "write"); ws = a["workspace_id"]
        if b.mode == "live_read": need(a, "live_read")
        if b.idempotency_key.startswith(("expiring:", "watch:", "improve:", "outreach:", "bidcheck:")): raise CmeError("invalid_schema", "reserved idempotency key")
        from .discovery import adapters, sources
        src, ready = sources.load(), {}
        for need_, q in b.queries.items(): r = sources.route(src, need_, b.country); ready[need_] = adapters.prepare(r["source"], q, b.country) if r["decision"] == "allow" and r["source"] in adapters.ADAPTERS else q
        inp = dict(product_id=str(b.product_id), country=b.country, scenarios=b.scenarios, queries=ready)
        with tx(req, a) as c:
            if not c.execute("SELECT 1 FROM products WHERE id=%s", (b.product_id,)).fetchone(): raise CmeError("not_found", "product")
            g, ids = K.start_goal(c, ws, b.idempotency_key, b.objective, b.product_id, b.mode, inp)
        return dict(goal_id=g, mode=b.mode, tasks=ids)
    @app.post("/v1/sandbox/outreach", status_code=202)
    def outreach(b: OutreachIn, req: Request, a: Auth):
        need(a, "write"); ws = a["workspace_id"]; w = K.workflow("b2b_sales_sandbox_v1"); order = K.validate_workflow(w)
        inp = b.model_dump(mode="json", exclude={"idempotency_key"}); key = "outreach:" + b.idempotency_key
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock_shared(%s)", (EFFECT_LOCK,))
            p = c.execute("SELECT v.data_mode FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (b.product_id,)).fetchone()
            if not p: raise CmeError("not_found", "product")
            if p["data_mode"] != "synthetic": raise CmeError("policy_denied", "the sales loop accepts synthetic products only")
            if c.execute("SELECT 1 FROM suppressions WHERE address_hash=ANY(%s) AND kind='deleted'", (G.address_hashes(b.recipient.email),)).fetchone(): raise CmeError("policy_denied", "this person was deleted")  # before anything is stored
            g = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,product_id,mode,workflow) VALUES (%s,%s,'sandbox outreach',%s,'dry_run',%s) ON CONFLICT (workspace_id,dedup_key) DO NOTHING RETURNING id", (ws, key, b.product_id, Jsonb(w))).fetchone() \
                or c.execute("SELECT id FROM goals WHERE dedup_key=%s", (key,)).fetchone()
            ids = {}
            for n in order: ids[n["id"]] = tasks.enqueue(c, ws, n["capability"].split("@")[0], inp, f"{g['id']}:{n['id']}", g["id"], n["id"], [ids[d] for d in n.get("depends_on", [])])
        return dict(goal_id=g["id"], tasks=ids, data="synthetic")
    @app.get("/v1/opportunities")
    def opps(req: Request, a: Auth, decision: str | None = None, limit: Annotated[int, Query(ge=1, le=200)] = 100, product_id: uuid.UUID | None = None, brief: bool = False):
        """brief: the fields that another program needs, without the texts of the notices."""
        need(a, "read")
        from .discovery import relevance
        from .intelligence import priority
        with tx(req, a) as c:
            rows = c.execute("""SELECT o.id, o.product_id, o.company_id, p.name product, k.name company, k.country, k.data_mode, k.attributes facts, o.decision, o.profile->'reasons' reasons, o.profile->'signal_together' signal_together, o.need, count(*) OVER () total FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id
                WHERE k.merged_into IS NULL AND (%s::text IS NULL OR o.decision=%s) AND (%s::uuid IS NULL OR o.product_id=%s) ORDER BY k.name, o.id""", (decision, decision, product_id, product_id)).fetchall()
            of, terms, marks = notices.of_companies(c, list({str(o["company_id"]) for o in rows})), relevance.words(c), {(m["product_id"], m["company_id"], m["key"]): dict(mark=m["mark"], note=m["note"], notice=m["notice"]) for m in notices.marks(c)}
            for o in rows:
                gs = of.get(str(o["company_id"]), []); mark = lambda g: marks.get((o["product_id"], o["company_id"], g["key"] if g else ""))
                no = lambda g: (mark(g) or {}).get("mark") == "not_interested"
                g = max(gs, key=lambda g: (g["open"] and not no(g), g["open"], g["order"]), default=None); x = g or {}  # an open notice the person refused does not hide another open one
                o |= dict(mark=mark(g), tender=x.get("title"), tender_url=x.get("url"), tender_published=x["published"].date() if x.get("published") else None, tender_deadline=x.get("deadline"), tender_kind=x.get("kind"), tender_first_seen=x.get("first_seen"), tender_detail=x.get("detail"), tender_open=bool(x.get("open")), tender_state=x.get("state"), tender_result=x.get("result"), next_deadline=x.get("next"))
                rest = sorted((y for y in gs if y["open"] and y is not g), key=lambda y: y["next"]["at"]); o["other_total"] = len(rest)
                o["other_notices"] = [dict(url=y["url"], title=y["title"], kind=y["kind"], next=y["next"], state=y["state"], mark=(mark(y) or {}).get("mark")) for y in rest[:20]]
                o["matched"] = relevance.where(terms.get(str(o["product_id"])), o["tender"], (o["tender_detail"] or {}).get("description")) if o["tender"] else None
            rows.sort(key=lambda o: str(o["tender_published"] or ""), reverse=True)
            rows.sort(key=lambda o: (o["decision"] != "qualified_candidate", not o["decision"].startswith("research"), not o["tender_open"], -relevance.rank(o["matched"])))  # stable: newest first inside a group
            now = datetime.now(timezone.utc)
            for o in rows: o["priority"] = priority.rate(o, now)
            rows.sort(key=lambda o: o["priority"]["group"]); rows = rows[:limit]; src = {}  # stable: the order above stays inside a group
            for x in c.execute("SELECT coalesce(k.merged_into,k.id) k, array_agg(DISTINCT e.source_locator) u FROM companies k JOIN evidence e ON e.entity=k.id::text WHERE coalesce(k.merged_into,k.id)=ANY(%s) GROUP BY 1", ([o["company_id"] for o in rows],)).fetchall(): src[x["k"]] = x["u"]
            for o in rows: o["sources"] = src.get(o["company_id"])
        if brief: rows = [{k: o[k] for k in ("id", "product_id", "product", "company", "country", "data_mode", "decision", "reasons", "tender", "tender_url", "tender_open", "tender_state", "matched", "priority", "total")} | dict(next_deadline=(o["next_deadline"] or {}).get("at")) for o in rows]
        return dict(opportunities=rows)
    @app.post("/v1/expiring", status_code=202)
    def find_expiring(b: ExpiringIn, req: Request, a: Auth):
        """Reads award notices once. Creates a list to look at, no opportunity."""
        need(a, "write"); need(a, "live_read"); q = contracts.prepare(b.model_dump(), b.country)
        with tx(req, a) as c:
            if not c.execute("SELECT 1 FROM products WHERE id=%s", (b.product_id,)).fetchone(): raise CmeError("not_found", "product")
            key = "expiring:" + b.idempotency_key; new = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,product_id,mode,workflow) VALUES (%s,%s,'Contracts that end soon',%s,'live_read','{}') ON CONFLICT (workspace_id,dedup_key) DO NOTHING RETURNING id", (a["workspace_id"], key, b.product_id)).fetchone()
            g = new or c.execute("SELECT id FROM goals WHERE dedup_key=%s", (key,)).fetchone()
            return dict(goal_id=g["id"], tasks=dict(expiring=K.tasks.enqueue(c, a["workspace_id"], "contract.expiring", dict(product_id=str(b.product_id), country=b.country, query=q), key, g["id"], "expiring")))
    @app.get("/v1/expiring")
    def expiring(req: Request, a: Auth, product_id: uuid.UUID | None = None):
        need(a, "read")
        with tx(req, a) as c: return dict(searches=contracts.current(c, product_id), note="An end date is no proof of a need. The buyer can extend or may have a new contract already. Contracts that state a duration without an end date are not found, and an end date that was corrected later can still be shown.")
    @app.post("/v1/expiring/{cid}/hide")
    def hide_expiring(cid: uuid.UUID, req: Request, a: Auth):
        need(a, "write")
        with tx(req, a) as c: contracts.hide(c, a["workspace_id"], cid)
        return dict(hidden=True)
    @app.get("/v1/company-holds")
    def company_holds(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return dict(holds=company.open_holds(c))
    @app.post("/v1/company-holds/{kid}/release")
    def company_release(kid: uuid.UUID, b: CompanyReleaseIn, req: Request, a: Auth):
        """Somebody of this company answered. Only a person opens it for colleagues again, with the reason."""
        need(a, "approve")
        with tx(req, a) as c: company.release(c, a["workspace_id"], kid, b.reason, b.seen)
        return dict(released=True)
    @app.get("/v1/senders")
    def sender_list(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return dict(senders=senders.overview(c), live_sending="not authorised", limits_are="own start values, not calibrated")
    @app.post("/v1/senders/{sid}/ramp")
    def sender_ramp(sid: uuid.UUID, b: RampIn, req: Request, a: Auth):
        """A person says how old the domain is and how much this mailbox may send at most."""
        need(a, "approve")
        with tx(req, a) as c: senders.set_ramp(c, a["workspace_id"], sid, b.domain_since, b.start, b.daily_cap); return next(s for s in senders.overview(c) if s["id"] == sid)
    @app.post("/v1/senders/{sid}/resume")
    def sender_resume(sid: uuid.UUID, b: ResumeIn, req: Request, a: Auth):
        """Only a person ends a pause, with the reason."""
        need(a, "approve")
        with tx(req, a) as c: senders.resume(c, a["workspace_id"], sid, b.reason); return next(s for s in senders.overview(c) if s["id"] == sid)
    @app.post("/v1/bids/check", status_code=202)
    def check_bids(req: Request, a: Auth):
        """Reads every notice of the marked procedures again, once per hour at most (a failed check can be repeated). Read only. A notice counts as checked only when its checked_at is not before `since`."""
        need(a, "live_read"); need(a, "write")
        with tx(req, a) as c: return watch.check_marked(c, a["workspace_id"])
    @app.post("/v1/bids/daily")
    def bids_daily(b: DailyIn, req: Request, a: Auth):
        """Only a person switches on something that repeats by itself."""
        need(a, "approve"); need(a, "live_read")
        with tx(req, a) as c: watch.switch_bid_check(c, a["workspace_id"], b.on)
        return dict(daily=b.on)
    @app.get("/v1/bids")
    def bids(req: Request, a: Auth):
        """Every notice marked for a bid. A deadline is the newest one read; the notice itself decides."""
        need(a, "read")
        with tx(req, a) as c: return dict(bids=notices.bids(c), daily=bool((c.execute("SELECT switched_on o FROM bid_checks").fetchone() or {}).get("o")))
    @app.get("/v1/bids/calendar")
    def bids_ics(req: Request, a: Auth):
        need(a, "read")
        from .discovery.ics import calendar
        with tx(req, a) as c: return dict(ics=calendar(notices.bids(c)))
    @app.post("/v1/opportunities/{oid}/mark")
    def mark(oid: uuid.UUID, b: MarkIn, req: Request, a: Auth):
        """The mark belongs to one procedure. Another notice of the same buyer appears without it."""
        need(a, "approve")
        with tx(req, a) as c:
            n = notices.set_mark(c, a["workspace_id"], oid, b.notice or "", b.mark, b.note)
            events.audit(c, a["workspace_id"], "user", "opportunity.mark", "allow", [b.mark, b.notice or ""], ref=oid)
        return dict(mark=b.mark, removed=n)
    @app.post("/v1/opportunities/{oid}/facts")
    def facts(oid: uuid.UUID, b: FactsIn, req: Request, a: Auth):
        """A person adds what no permitted source shows. Needs the approver token: an agent must not confirm a need."""
        need(a, "approve"); ws = a["workspace_id"]
        if not b.facts and not b.need: raise CmeError("invalid_schema", "nothing to store")
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            o = c.execute("SELECT o.*, k.data_mode FROM opportunities o JOIN companies k ON k.id=o.company_id WHERE o.id=%s FOR UPDATE OF o", (oid,)).fetchone()
            if not o: raise CmeError("not_found", "opportunity")
            v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (o["product_id"],)).fetchone()
            from .intelligence import product
            from .intelligence.fit import RESERVED
            p = product.load(v); known = {*(k for k in p["minimums"] if k.lower() not in RESERVED), "industry", "language"}
            names = {k.upper(): k for k in known}; b.facts = {names.get(k.upper(), k): x for k, x in b.facts.items()}  # the page shows requirement names in one case only
            if set(b.facts) - known: raise CmeError("invalid_schema", "this product asks for: " + ", ".join(sorted(known)))
            if any(isinstance(x, str) != (k in ("industry", "language")) for k, x in b.facts.items()): raise CmeError("invalid_schema", "numbers for requirements, text for industry and language")
            f = {k: x.strip().lower() if isinstance(x, str) else x for k, x in b.facts.items()}
            from .intelligence.languages import CODE
            if "language" in f and product.code(f["language"]) not in CODE.values(): raise CmeError("invalid_schema", "unknown language: write one language, for example German or de")
            for k, x in [*f.items(), *([("need", b.need)] if b.need else [])]:
                c.execute("INSERT INTO evidence(workspace_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,adapter_version) VALUES (%s,%s,%s,%s,'user_statement','unverified','user','-',%s,'user',%s,'{internal_research}',now(),'1.0.0')", (ws, str(o["company_id"]), k, Jsonb(x), b.source, o["data_mode"]))
            if "language" in f: f["languages"] = sorted({*(c.execute("SELECT attributes->'languages' l FROM companies WHERE id=%s", (o["company_id"],)).fetchone()["l"] or []), product.code(f.pop("language"))})  # added to the official ones, whichever came first
            c.execute("UPDATE companies SET attributes=attributes||%s WHERE id=%s", (Jsonb(f), o["company_id"]))
            if b.need: c.execute("UPDATE opportunities SET need=jsonb_build_object('text',%s::text,'source',%s::text,'at',now()) WHERE id=%s", (b.need, b.source, oid))
            mine = K.redecide(c, ws, o["company_id"])[oid]
            events.audit(c, ws, "user", "opportunity.facts", "allow", sorted(f) + (["need"] if b.need else []), oid)
        return dict(decision=mine["decision"], reasons=mine["profile"]["reasons"])
    @app.post("/v1/opportunities/{oid}/preview")
    def preview(oid: uuid.UUID, b: PreviewIn, req: Request, a: Auth):
        """What a first message would say and what the country rule says. Stores nothing, needs no address, sends nothing."""
        need(a, "read")
        with tx(req, a) as c:
            o = c.execute("SELECT o.*, k.name, k.country, k.data_mode, p.name product FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id WHERE o.id=%s", (oid,)).fetchone()
            if not o: raise CmeError("not_found", "opportunity")
            v = c.execute("SELECT v.* FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE p.id=%s", (o["product_id"],)).fetchone()
        from .guardian import contacts, policy as G
        from .intelligence import product
        from .sales import compose, qa
        p, s = product.load(v), b.sender.model_dump(); m = compose.compose(p, o["product"], o["name"], s, b.language)
        q = qa.assess(m["subject"], m["body"], m["claims"], p, dict(company=o["name"], language=b.language, sender_name=s["name"], product_version=v["version"], current_version=v["version"]))
        d, why = G.combine(G.jurisdiction_check(G.load_policy(), o["country"], "corporate", dict(name=s["name"], email=s["email"], postal_address=s["postal_address"], jurisdiction=s["country"]), None))
        return dict(message=m, quality=dict(status=q["status"], reasons=q["reasons"]), country_rule=dict(decision=d, reasons=why, assumed_recipient="corporate, no consent"), opportunity=o["decision"], stored=False, sent=False)
    @app.post("/v1/opportunities/{oid}/objection", status_code=201)
    def objection(oid: uuid.UUID, b: ObjectionIn, req: Request, a: Auth):
        """A person says why this company did not want the product. new false: the same reason stands there already for this version."""
        need(a, "approve")
        with tx(req, a) as c: i = feedback.add(c, a["workspace_id"], oid, b.reason, b.note)
        return dict(new=bool(i), objection_id=i)
    @app.post("/v1/objections/{bid}/end")
    def end_objection(bid: uuid.UUID, req: Request, a: Auth):
        need(a, "approve")
        with tx(req, a) as c: feedback.end(c, a["workspace_id"], bid)
        return dict(ended=True)
    @app.get("/v1/products/{pid}/feedback")
    def get_feedback(pid: uuid.UUID, req: Request, a: Auth):
        """What stands in the way of this product: fixed reasons and counts of companies, no free text and no names of companies."""
        need(a, "read")
        with tx(req, a) as c: return feedback.show(c, pid)
    @app.get("/v1/products/{pid}/objections")
    def get_objections(pid: uuid.UUID, req: Request, a: Auth):
        need(a, "approve")
        with tx(req, a) as c: return dict(objections=feedback.notes(c, pid))
    @app.post("/v1/products/{pid}/feedback/decide")
    def decide_feedback(pid: uuid.UUID, b: FeedbackIn, req: Request, a: Auth):
        """Records the decision only. The product changes when a new version of its document is registered."""
        need(a, "approve")
        with tx(req, a) as c: feedback.decide(c, a["workspace_id"], pid, b.key, b.decision, b.mode)
        return dict(decision=b.decision)
    @app.get("/v1/companies/duplicates")
    def duplicates(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return merge.suggestions(c) | dict(decided=c.execute("SELECT d.id, d.decision, d.decided_at, k.name keep, o.name other FROM company_decisions d JOIN companies k ON k.id=d.keep JOIN companies o ON o.id=d.other WHERE d.undone_at IS NULL ORDER BY d.decided_at DESC LIMIT 50").fetchall())
    @app.post("/v1/companies/duplicates", status_code=201)
    def same_company(b: SameIn, req: Request, a: Auth):
        need(a, "approve")
        if b.keep == b.other: raise CmeError("invalid_schema", "two different records are needed")
        with tx(req, a) as c: return dict(decision_id=merge.decide(c, a["workspace_id"], b.keep, b.other, b.decision))
    @app.post("/v1/companies/duplicates/{did}/undo")
    def undo_same(did: uuid.UUID, req: Request, a: Auth):
        need(a, "approve")
        with tx(req, a) as c: merge.undo(c, a["workspace_id"], did)
        return dict(undone=True)
    @app.get("/v1/deals")
    def deals(req: Request, a: Auth):
        """Records made by hand. Real means a real company and a real product. Synthetic and real amounts are never added together, and neither are currencies."""
        need(a, "read")
        with tx(req, a) as c:
            rows = c.execute("SELECT d.*, k.name company, k.country, d.data_mode, p.name product FROM deals d JOIN opportunities o ON o.id=d.opportunity_id JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id ORDER BY d.created_at DESC LIMIT 200").fetchall()
            for d in rows: d["payment_status"], d["received_minor"] = ledger.status(c, d["id"]), ledger.net(c, d["id"])
            tot = c.execute("SELECT d.data_mode, l.currency, sum(CASE WHEN l.kind='payment' THEN l.amount_minor ELSE -l.amount_minor END)::bigint net_minor, count(DISTINCT l.deal_id) deals FROM ledger l JOIN deals d ON d.id=l.deal_id JOIN opportunities o ON o.id=d.opportunity_id JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id GROUP BY 1,2 ORDER BY 1,2").fetchall()
        return dict(deals=rows, received=tot)
    @app.post("/v1/deals", status_code=201)
    def add_deal(b: DealIn, req: Request, a: Auth):
        need(a, "approve"); ws = a["workspace_id"]
        with tx(req, a) as c:
            o = K.refresh(c, ws, b.opportunity_id)
            if o["decision"] != "qualified_candidate": raise CmeError("insufficient_evidence", f"opportunity is {o['decision']}")
            if c.execute("SELECT 1 FROM deals WHERE opportunity_id=%s AND stage NOT IN ('lost','disqualified','cancelled') AND delivered_at IS NULL AND churned_at IS NULL", (o["id"],)).fetchone(): raise CmeError("conflict", "there is an open deal for this opportunity")
            d = c.execute("INSERT INTO deals(workspace_id,name,stage,currency,value_minor,opportunity_id,data_mode) SELECT %s,%s,'qualified',%s,%s,o.id,CASE WHEN k.data_mode='live' AND v.data_mode<>'synthetic' THEN 'live' ELSE 'synthetic' END FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version WHERE o.id=%s RETURNING id", (ws, o["name"], b.currency, b.value_minor, o["id"])).fetchone(); events.audit(c, ws, "user", "deal.create", "allow", ref=d["id"])
        return dict(deal_id=d["id"], stage="qualified")
    @app.post("/v1/deals/{did}/stage")
    def stage(did: uuid.UUID, b: StageIn, req: Request, a: Auth):
        need(a, "approve"); ws = a["workspace_id"]
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            d = c.execute("SELECT * FROM deals WHERE id=%s FOR UPDATE", (did,)).fetchone()
            if not d: raise CmeError("not_found", "deal")
            if b.value_minor and d["stage"] != "contracted": c.execute("UPDATE deals SET value_minor=%s WHERE id=%s", (b.value_minor, did))
            cap = c.execute("SELECT 1 FROM capacity WHERE name='delivery'").fetchone()
            if b.stage == "contracted" and not cap: raise CmeError("invalid_schema", "set the delivery capacity first")
            s = pipeline.advance(c, ws, did, b.stage, b.reason, "delivery", b.signed_ref); events.audit(c, ws, "user", "deal.stage", s, [b.stage, *([b.reason] if b.reason else [])], did)
            if s == "hold": raise CmeError("conflict", "no delivery capacity left")
        return dict(stage=s)
    @app.post("/v1/deals/{did}/end")
    def end_deal(did: uuid.UUID, b: EndIn, req: Request, a: Auth):
        need(a, "approve")
        with tx(req, a) as c: c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); pipeline.end(c, a["workspace_id"], did, b.how, b.reason); events.audit(c, a["workspace_id"], "user", "deal.end", b.how, [b.reason], did)
        return dict(ended=b.how)
    @app.post("/v1/deals/{did}/ledger", status_code=201)
    def book_money(did: uuid.UUID, b: LedgerIn, req: Request, a: Auth):
        """Records money that already moved. It never moves money."""
        need(a, "approve")
        with tx(req, a) as c:
            if not c.execute("SELECT 1 FROM deals WHERE id=%s AND stage='contracted'", (did,)).fetchone(): raise CmeError("conflict", "no signed deal with this id")
            new = ledger.record(c, a["workspace_id"], did, b.kind, b.provider, b.event_id, b.currency, b.amount_minor, b.occurred_at); s = ledger.status(c, did); events.audit(c, a["workspace_id"], "user", "ledger." + b.kind, "allow" if new else "duplicate", [f"{b.amount_minor} {b.currency}"], did)
        return dict(recorded=new, payment_status=s)
    @app.post("/v1/capacity")
    def capacity(b: CapacityIn, req: Request, a: Auth):
        """How many customers can be served in all. It cannot be set below what is already promised."""
        need(a, "approve")
        with tx(req, a) as c:
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
            r = c.execute("INSERT INTO capacity(workspace_id,name,total) VALUES (%s,'delivery',%s) ON CONFLICT (workspace_id,name) DO UPDATE SET total=excluded.total WHERE capacity.used<=excluded.total RETURNING total, used", (a["workspace_id"], b.total)).fetchone()
            if not r: raise CmeError("conflict", "more customers are already promised")
        return r
    @app.get("/v1/operations")
    def ops_(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return dict(operations=c.execute("""SELECT o.id, o.mode, o.state, o.reasons, o.message_id, m.subject, m.body, m.claims, m.qa_status, m.qa_hash content_hash, k.id contact_id, k.needs_person, k.back_on, k.not_before, k.company, k.jurisdiction country, k.recipient_type, k.email recipient, s.name sender, s.email sender_email, o.dispatched_at, a.approved_at, a.expires_at,
            """ + operations.NEEDS_APPROVAL + """ needs_approval, """ + senders.UNCLEAR + """ unclear,
            (SELECT count(*) FROM operations o2 JOIN messages m2 ON m2.id=o2.message_id WHERE m2.contact_id=m.contact_id AND m2.product_id=m.product_id AND o2.id<>o.id AND (o2.state IN ('confirmed','dispatched','outcome_unknown') OR o2.state='prepared' AND EXISTS (SELECT 1 FROM approvals a2 WHERE a2.operation_id=o2.id AND a2.expires_at>now()))) sent_before
            FROM operations o LEFT JOIN messages m ON m.id=o.message_id LEFT JOIN contacts k ON k.id=m.contact_id LEFT JOIN sender_profiles s ON s.id=o.sender_id LEFT JOIN approvals a ON a.operation_id=o.id ORDER BY unclear DESC, (o.state='prepared') DESC, m.id LIMIT 100""").fetchall())
    @app.post("/v1/operations/{oid}/cancel")
    def cancel_op(oid: uuid.UUID, req: Request, a: Auth):
        need(a, "write")
        with tx(req, a) as c: operations.cancel(c, a["workspace_id"], oid)
        return dict(cancelled=True)
    @app.post("/v1/operations/{oid}/settle")
    def settle_op(oid: uuid.UUID, b: SettleIn, req: Request, a: Auth):
        """The mail service gave no answer; a person looked into the mailbox and says whether the message is there. Nothing is sent by it."""
        need(a, "approve")
        return dict(state=operations.settle_by_person(req.app.state.db, a["workspace_id"], oid, b.sent))
    @app.post("/v1/operations/{oid}/approve", status_code=202)
    def approve(oid: uuid.UUID, b: ApproveIn, req: Request, a: Auth):
        need(a, "approve"); ws = a["workspace_id"]
        with tx(req, a) as c:  # capacity and the age of a confirmed need may have changed since the draft, so the opportunity decides again
            c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); o = c.execute("SELECT m.opportunity_id i FROM operations o JOIN messages m ON m.id=o.message_id WHERE o.id=%s", (oid,)).fetchone()
            if o and o["i"]:
                k = c.execute("SELECT company_id i FROM opportunities WHERE id=%s", (o["i"],)).fetchone()["i"]; n = K.redecide(c, ws, k)[o["i"]]["decision"]
        if o and o["i"] and n != "qualified_candidate": raise CmeError("conflict", f"the opportunity is now {n}; the message was cancelled")
        with tx(req, a) as c:
            operations.approve(c, ws, oid, b.content_hash)
            t = tasks.enqueue(c, ws, "operation.execute", dict(operation_id=str(oid)), f"execute:{oid}", max_attempts=20); tasks.requeue(c, t)  # 20 attempts outlast the 15 minutes before "absent" is believed
        return dict(task_id=t)
    @app.post("/v1/sandbox/replies", status_code=201)
    def reply(b: ReplyIn, req: Request, a: Auth):
        need(a, "write")
        with tx(req, a, True) as c: return replies.handle(c, a["workspace_id"], {"id": b.event_id, "from": b.sender, "text": b.text, "headers": b.headers, "message_id": b.message_id})
    @app.get("/v1/watches")
    def watches(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return dict(watches=c.execute("""SELECT w.id, w.country, w.queries->'demand' demand, p.name product, w.last_day, w.created_at, (SELECT array_agg(DISTINCT t.status) FROM tasks t WHERE t.goal_id=w.last_goal_id) last_status,
            (SELECT count(DISTINCT e.source_locator) FROM evidence e JOIN tasks t ON t.id=e.task_id WHERE t.goal_id=w.last_goal_id AND e.field IN ('tender','plan') AND NOT EXISTS (SELECT 1 FROM evidence x WHERE x.source_locator=e.source_locator AND x.observed_at<e.observed_at)) last_new,
            (SELECT greatest((d->>'available')::int-(d->>'raw_records')::int,0) FROM (SELECT t.output->'collections'->'demand' d FROM tasks t WHERE t.goal_id=w.last_goal_id AND t.node='discovery') y) last_unread
            FROM watches w JOIN products p ON p.id=w.product_id WHERE w.ended_at IS NULL ORDER BY w.created_at""").fetchall())
    @app.post("/v1/watches", status_code=201)
    def add_watch(b: WatchIn, req: Request, a: Auth):
        """Only a person switches on something that repeats by itself."""
        need(a, "approve"); need(a, "live_read")
        with tx(req, a) as c: return dict(id=watch.add(c, a["workspace_id"], b.product_id, b.country, b.demand))
    @app.post("/v1/watches/{wid}/end")
    def end_watch(wid: uuid.UUID, req: Request, a: Auth):
        need(a, "write")
        with tx(req, a) as c: watch.end(c, a["workspace_id"], wid)
        return dict(ended=True)
    @app.get("/v1/replies/open")
    def open_replies(req: Request, a: Auth):
        """Answers the rules could not settle. The text and an unknown address are not stored; look in the mailbox."""
        need(a, "read")
        with tx(req, a) as c: return dict(replies=c.execute("SELECT r.id, r.class, r.received_at, r.provider_event_id, k.company FROM replies r LEFT JOIN messages m ON m.id=r.message_id LEFT JOIN contacts k ON k.id=m.contact_id WHERE r.action='review' AND r.reviewed_at IS NULL ORDER BY r.received_at LIMIT 200").fetchall())
    @app.post("/v1/replies/{rid}/done")
    def reply_done(rid: uuid.UUID, req: Request, a: Auth):
        need(a, "approve")
        with tx(req, a) as c:
            if not c.execute("UPDATE replies SET reviewed_at=now() WHERE id=%s AND action='review' AND reviewed_at IS NULL", (rid,)).rowcount: raise CmeError("not_found", "open reply")
            events.audit(c, a["workspace_id"], "user", "reply.reviewed", "allow", ref=rid)
        return dict(done=True)
    @app.get("/v1/data/old")
    def old(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return contacts.old_data(c)
    @app.post("/v1/contacts/delete")
    def delete_contact(b: DeleteIn, req: Request, a: Auth):
        """A person asked to be deleted, or their data is no longer needed. Only a keyed hash stays, so that nobody imports them again."""
        need(a, "approve")
        for last in (False, False, True):  # the task sweep locks rows in its own order
            try:
                with tx(req, a, True) as c: r = contacts.delete_person(c, a["workspace_id"], b.email); events.audit(c, a["workspace_id"], "user", "contact.delete", "allow", [f"contacts={r['contacts']}"])
                return r
            except psycopg.errors.DeadlockDetected:
                if last: raise
    @app.get("/v1/contacts/held")
    def held_contacts(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c: return dict(contacts=contacts.held(c))
    @app.post("/v1/contacts/{kid}/origin", status_code=201)
    def add_origin(kid: uuid.UUID, b: OriginIn, req: Request, a: Auth):
        need(a, "approve" if b.kind == "given_by_person" else "write")
        with tx(req, a) as c: return dict(new=proof.add_origin(c, a["workspace_id"], kid, b.kind, b.locator, b.collected_on))
    @app.post("/v1/contacts/{kid}/consent", status_code=201)
    def add_consent(kid: uuid.UUID, b: ConsentIn, req: Request, a: Auth):
        """A person says that this consent exists and where its proof lies. 'complete' false: it will not carry a live message."""
        need(a, "approve")
        with tx(req, a) as c: return proof.add_consent(c, a["workspace_id"], kid, b.basis, b.channel, b.wording, b.given_at, b.sender, b.evidence)
    @app.post("/v1/consents/{cid}/end")
    def end_consent(cid: uuid.UUID, req: Request, a: Auth):
        """Ends one consent without blocking the person. ended false: it had ended before."""
        need(a, "approve")
        with tx(req, a) as c: return dict(ended=proof.end_consent(c, a["workspace_id"], cid))
    @app.post("/v1/contacts/about")
    def about(b: DeleteIn, req: Request, a: Auth):
        """What is stored about one person and where it comes from. POST, so that the address stands in no log of requests."""
        need(a, "approve")
        with tx(req, a) as c: return proof.about(c, a["workspace_id"], b.email)
    @app.post("/v1/contacts/{kid}/release")
    def release(kid: uuid.UUID, req: Request, a: Auth, b: ReleaseIn = ReleaseIn()):
        need(a, "approve")
        with tx(req, a) as c: replies.release(c, a["workspace_id"], kid, b.country, b.type, b.written_by, b.not_before)
        return dict(released=True)
    @app.post("/v1/contacts/{kid}/wait")
    def contact_wait(kid: uuid.UUID, b: WaitIn, req: Request, a: Auth):
        """A person decides from which day somebody may be written to again; null ends the wait."""
        need(a, "approve")
        with tx(req, a) as c: replies.wait(c, a["workspace_id"], kid, b.until)
        return dict(not_before=b.until)
    @app.get("/v1/goals/{gid}")
    def goal(gid: uuid.UUID, req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c:
            g = c.execute("SELECT id, objective, mode, created_at FROM goals WHERE id=%s", (gid,)).fetchone()
            t = c.execute("SELECT id, node, capability, status, attempts, error_code FROM tasks WHERE goal_id=%s ORDER BY created_at, node", (gid,)).fetchall()
            res = c.execute("SELECT output->'search' search, output->'counts' counts FROM tasks WHERE goal_id=%s AND capability='opportunity.evaluate' AND status='completed'", (gid,)).fetchone()
        if not g: raise CmeError("not_found")
        s = {x["status"] for x in t}
        return g | dict(status="completed" if s == {"completed"} else next((x for x in ("failed", "blocked", "approval_required", "cancelled", "paused") if x in s), "running"), tasks=t) | (dict(result=res) if res else {})
    @app.get("/v1/tasks")
    def list_tasks(req: Request, a: Auth, limit: Annotated[int, Query(ge=1, le=200)] = 50):
        need(a, "read")
        with tx(req, a) as c: return dict(tasks=c.execute("SELECT id, goal_id, node, capability, status, attempts, error_code, updated_at FROM tasks ORDER BY created_at DESC, id LIMIT %s", (limit,)).fetchall())
    @app.get("/v1/tasks/{tid}")
    def get_task(tid: uuid.UUID, req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c:
            t = c.execute("SELECT t.*, g.mode FROM tasks t LEFT JOIN goals g ON g.id=t.goal_id WHERE t.id=%s", (tid,)).fetchone()
            ev = c.execute("SELECT id, field, value, verification_status, source_id, source_locator, data_mode, observed_at FROM evidence WHERE task_id=%s ORDER BY source_locator LIMIT 200", (tid,)).fetchall()
        if not t: raise CmeError("not_found")
        return dict(schema_version="1.0", task_id=tid, workspace_id=a["workspace_id"], status=t["status"], mode=t["mode"] or "dry_run", artifacts=[t["output"]] if t["output"] else [], evidence=ev, attempts=t["attempts"], cost=dict(currency="CHF", minor_units=0, status="no_paid_capability_exists"), warnings=[], blocked_reason=t["error_code"], error_detail=t["error_detail"])
    @app.post("/v1/tasks/{tid}/{action}")
    def control(tid: uuid.UUID, action: Literal["pause", "resume", "cancel"], req: Request, a: Auth):
        need(a, "write")
        with tx(req, a) as c: return tasks.control(c, a["workspace_id"], tid, action)
    @app.get("/v1/today")
    def today_(req: Request, a: Auth):
        """What waits for a person, and why nothing goes out. The reasons are those of the last check; 'over' counts messages for which the reason has gone since. They do not start again by themselves."""
        need(a, "read")
        with tx(req, a) as c: return today.show(c)
    @app.get("/v1/overview")
    def overview(req: Request, a: Auth):
        need(a, "read")
        with tx(req, a) as c:
            q = lambda s: c.execute(s).fetchall()
            return dict(tasks={r["status"]: r["n"] for r in q("SELECT status, count(*) n FROM tasks GROUP BY 1")}, products=q("SELECT p.id, p.name, p.current_version, v.passport->>'maturity' maturity, (SELECT array_agg(h->>'heading') FROM jsonb_array_elements(v.passport->'ignored_headings') h) ignored_headings, (SELECT r.id FROM reading_proposals r WHERE r.product_id=p.id AND r.status='open') proposal FROM products p JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version ORDER BY p.name"),
                companies=q("SELECT name, country, registry_id, data_mode FROM companies ORDER BY created_at DESC LIMIT 25"), opportunities=q("SELECT decision, count(*) n FROM opportunities GROUP BY 1 ORDER BY 1"), stops=q("SELECT id, scope, reason, created_at FROM stops WHERE cleared_at IS NULL"),
                improvements=q("SELECT finding, next_action, authority, status FROM improvements ORDER BY (status='open') DESC, created_at DESC LIMIT 20"), actions=q("SELECT action, (baseline->>'affected')::int before, (after->>'affected')::int after, outcome, created_at FROM improvement_actions ORDER BY created_at DESC LIMIT 20"), audit=q("SELECT at, actor, action, decision, reasons FROM audit ORDER BY id DESC LIMIT 15"), operations={r["state"]: r["n"] for r in q("SELECT state, count(*) n FROM operations GROUP BY 1")}, external_communication="disabled")
    @app.get("/v1/sources")
    def srcs(a: Auth, country: Annotated[str | None, Query(pattern="^[A-Z]{2}$")] = None):
        need(a, "read")
        from .discovery import sources
        s = sources.load()
        return dict(sources=s) if not country else dict(country=country, routes={f: sources.route(s, f, country) for f in ("demand", "company_identity", "hiring_signal")}, how=sources.HOW)
    @app.post("/v1/stop", status_code=201)
    def stop(b: StopIn, req: Request, a: Auth):
        need(a, "write")
        return dict(stopped=True, scope="workspace", sending_ended=G.stop_now(req.app.state.db, a["workspace_id"], b.reason))
    @app.post("/v1/stop/clear")
    def clear(req: Request, a: Auth):
        need(a, "admin")
        with tx(req, a) as c:
            n = c.execute("UPDATE stops SET cleared_at=clock_timestamp() WHERE cleared_at IS NULL").rowcount; events.audit(c, a["workspace_id"], "admin", "stop.clear", "allow")
        return dict(cleared=n)
    @app.get("/v1/export/companies")
    def export(req: Request, a: Auth):
        need(a, "read")
        from .discovery.export import companies
        with tx(req, a) as c:
            r = companies(c); events.audit(c, a["workspace_id"], "api", "export.companies", "allow", [f"exported={len(r['companies'])}", f"withheld={r['withheld_by_source_rights']}"])
        return r
    return app
