"""Only an open call for tender is demand. Synthetic TED answers."""
import datetime as dt, json, uuid
import pytest
from cme.db import Database
from cme.discovery import adapters, notices, sources
from cme.errors import CmeError
from cme.intelligence import signals
from test_opportunity_to_sale import a
from test_sales_loop import svc
NOW = dt.datetime(2026, 12, 22, 12, tzinfo=dt.timezone.utc)
def notice(i=1, **k): return {"publication-number": f"{i}-2026", "notice-title": {"eng": "IT"}, "buyer-name": {"deu": ["Buyer"]}, "buyer-country": ["DEU"], "publication-date": "2026-12-01+01:00"} | {x.replace("_", "-"): v for x, v in k.items()}
def read(*n): return adapters.parse(adapters.Ted(), json.dumps(dict(notices=n)).encode(), {})
def active(*recs):
    ev = [dict(field="tender", value=r.title, source_locator=r.locator, independence_group="ted", observed_at=NOW - dt.timedelta(hours=9 - i), event_at=dt.datetime.fromisoformat(r.event_at + "T00:00:00+00:00"), expires_at=r.expires_at and dt.datetime.fromisoformat(r.expires_at)) for i, r in enumerate(recs)]
    return len(signals.fuse(signals.from_evidence(ev, []), dict(tender=1.0), NOW)["active"])

def test_query_asks_for_open_calls_newest_first():
    q = adapters.Ted().request(dict(cpv="72000000", country="DEU", since="20261001"))[2]["query"]
    assert "form-type=competition" in q and "deadline-receipt-tender-date-lot>=" in q and "deadline-receipt-request-date-lot>=" in q and q.endswith("SORT BY publication-date DESC")

def test_only_an_open_call_is_demand():
    d = "deadline_receipt_tender_date_lot"
    for form in ("result", "planning", "dir-awa-pre"): assert active(*read(notice(form_type=form))) == 0
    assert active(*read(notice(form_type="competition", **{d: ["2026-12-21+01:00"]}))) == 0 and active(*read(notice(form_type="competition", **{d: ["2026-12-22+01:00"]}))) == 1
    assert active(*read(notice(form_type="competition", **{d: ["2026-12-01+01:00", "2027-01-05+01:00"]}))) == 1  # one lot is still open
    assert active(*read(notice(form_type="competition", deadline_receipt_request_date_lot=["2026-12-02+01:00"]))) == 0
    with pytest.raises(CmeError) as e: read(notice(**{d: ["soon"]}))
    assert e.value.code == "schema_drift"

def test_newest_reading_of_a_deadline_counts():
    x = lambda day: read(notice(form_type="competition", deadline_receipt_tender_date_lot=[day]))[0]
    assert active(x("2027-01-05+01:00"), x("2026-12-10+01:00")) == 0 and active(x("2026-12-10+01:00"), x("2027-01-05+01:00")) == 1
    assert active(read(notice())[0], read(notice(form_type="result"))[0]) == 0  # an old record without the type, read again

def test_list_shows_the_open_tender_first(a, dbname):
    from service import product
    from cme import capabilities as K
    from cme.intelligence.product import load
    pid = product(a); ws = None; soon = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=9)).strftime("%Y-%m-%d+00:00"); src = sources.load()["ted"]; db = Database(dbname, 2)
    n = [notice(1, form_type="competition", deadline_receipt_tender_date_lot=["2026-12-02+01:00"]) | {"buyer-name": {"deu": ["Aaa Closed"]}}, notice(2, form_type="competition", deadline_receipt_tender_date_lot=[soon]) | {"buyer-name": {"deu": ["Zzz Open"]}}]
    from cme.db import params
    import psycopg
    with psycopg.connect(**params("cme_owner", dbname)) as c: ws = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (pid,)).fetchone()["w"]
    with db.scope(ws) as c:
        ids = adapters.store(c, ws, src, read(*n), dt.datetime.now(dt.timezone.utc), "live")["company_ids"]; v = c.execute("SELECT * FROM product_versions WHERE product_id=%s", (pid,)).fetchone(); K.store_decisions(c, ws, pid, K.assess(c, pid, load(v), ids, None))
    o = a.get("/v1/opportunities").json()["opportunities"]
    z = lambda: next(x for x in a.get("/v1/opportunities").json()["opportunities"] if x["company"] == "Zzz Open"); m = lambda k, n: a.post(f"/v1/opportunities/{z()['id']}/mark", json=dict(mark=k, notice=n, note="n")).status_code
    assert m("bid", z()["tender_url"]) == 200 and z()["mark"]["mark"] == "bid" and z()["decision"] == o[0]["decision"] and m("maybe", None) == 422
    with db.scope(ws) as c: adapters.store(c, ws, src, read(notice(3, form_type="competition", deadline_receipt_tender_date_lot=[soon]) | {"buyer-name": {"deu": ["Zzz Open"]}}), dt.datetime.now(dt.timezone.utc), "live")
    assert z()["tender_url"].endswith("/3-2026") and z()["mark"] is None and m("not_interested", (u := z()["tender_url"])) == 200 and z()["tender_url"] != u and z()["other_notices"][0]["mark"] == "not_interested" and m("none", u) == 200 and z()["tender_url"] == u and z()["mark"] is None  # a new notice comes without the old mark
    first, second = [f"https://ted.europa.eu/en/notice/{i}-2026" for i in (z()["other_notices"][0]["url"].split("/")[-1].split("-")[0], 3)]; assert z()["other_notices"][0]["url"] == first != second == z()["tender_url"]
    assert m("bid", first) == m("bid", second) == 200 and m("bid", "https://ted.europa.eu/en/notice/999-2026") == 404
    b = lambda: [(x["notice"], x["note"]) for x in a.get("/v1/bids").json()["bids"]]; assert sorted(b()) == sorted([(first, "n"), (second, "n")]) and all(x["deadline"] and x["title"] for x in a.get("/v1/bids").json()["bids"])
    assert m("none", first) == 200 and b() == [(second, "n")] and m("not_interested", second) == 200 and b() == []
    db.close()
    assert [(x["company"], x["tender"], x["total"]) for x in o] == [("Zzz Open", "IT", 2), ("Aaa Closed", "IT", 2)] and o[1]["reasons"] == ["DEMAND_UNKNOWN"] and o[0]["reasons"] != ["DEMAND_UNKNOWN"]

def test_search_by_words():
    q = lambda **k: adapters.Ted().request(dict(country="DEU", since="20261001") | k)[2]["query"]
    assert '(notice-title~"Archiv" OR description-lot~"Archiv" OR notice-title~"e-Akte neu" OR description-lot~"e-Akte neu") AND buyer-country=DEU' in q(words=["Archiv", "e-Akte neu"]) and q(cpv="72000000", words=["Çeviri"]).startswith('classification-cpv=72000000 AND (notice-title~"Çeviri"')
    for bad in ({}, dict(words=[]), dict(words=['a" OR buyer-country=FRA']), dict(words=["ab"]), dict(words="Archiv"), dict(words=["abc"] * 6), dict(words=["abc*"]), dict(cpv="72 OR 1")):
        with pytest.raises(CmeError): q(**bad)

def test_plans_count_only_when_asked_for():
    q = adapters.Ted().request(dict(country="DEU", since="20261001", words=["Archiv"], stage="planning"))[2]["query"]; assert "form-type=planning" in q and "competition" not in q and "deadline" not in q
    with pytest.raises(CmeError): adapters.Ted().request(dict(country="DEU", since="20261001", words=["Archiv"], stage="result"))
    p = lambda form, **k: adapters.parse(adapters.Ted(), json.dumps(dict(notices=[notice(form_type=form)])).encode(), k)[0]
    assert (p("planning", stage="planning").kind, p("planning").kind, p("result", stage="planning").kind) == ("plan", "tender", "tender") and p("planning", stage="planning").expires_at.startswith("2027-05-30") and active(p("planning")) == 0
    e = dict(field="plan", value="x", source_locator="u", independence_group="ted", observed_at=NOW, event_at=NOW, expires_at=NOW + dt.timedelta(days=1)); f = lambda now: signals.fuse(signals.from_evidence([e], []), dict(plan=.5), now)["active"]
    assert [(x["type"], x["direct"], x["strength"]) for x in f(NOW)] == [("plan", False, .5)] and f(NOW + dt.timedelta(days=2)) == []

def test_detail_of_a_notice():
    d = lambda **k: read(notice(**k))[0].detail
    x = d(description_proc={"deu": "Beschaffung DMS. Fragen: Frau.X@amt.example, Tel. +49 381 12345-678 bis 2027.\nLos 1"}, estimated_value_proc="382352.94", estimated_value_cur_proc="EUR", document_url_lot=["https://a.example/x"], procedure_type="open")
    assert x == dict(description="Beschaffung DMS. Fragen: [removed] Tel. [removed] bis 2027. Los 1", value=382353, currency="EUR", url="https://a.example/x", procedure="open")
    assert d() == {} and d(estimated_value_proc="0.01", estimated_value_cur_proc="EUR", document_url_lot=["javascript:alert(1)"], submission_url_lot=["http://a.example"], procedure_type="<b>") == {} and len(d(description_proc={"deu": "wort " * 900})["description"]) == 703

def test_where_the_search_words_occur():
    from cme.discovery.relevance import rank, where
    f = lambda t, d="", w=("E-Akte", "Archivierung"): where(list(w), t, d)
    assert f("Einführung einer E Akte") == dict(title=["E-Akte"], description=[]) and f("Dienste", "Digitalarchivierung von Akten") == dict(title=[], description=["Archivierung"])
    assert [rank(f(*x)) for x in (("Archivierung", ""), ("IT", "Archivierung"), ("Strom", None))] == [2, 1, 0] and where([], "x", "y") is None and rank(None) == 0 and f("Zzz", "", ("--",)) == dict(title=[], description=[])

def test_the_time_of_a_deadline_is_never_invented():
    d = lambda **k: [(x["at"][:16], x["kind"], x["time"]) for x in read(notice(form_type="competition", **k))[0].detail.get("deadlines", [])]
    assert d(deadline_receipt_tender_date_lot=["2027-01-27+01:00"], deadline_receipt_tender_time_lot=["09:00:00+01:00"]) == [("2027-01-27T08:00", "tender", True)]
    assert d(deadline_receipt_tender_date_lot=["2027-02-27+01:00", "2027-01-27+01:00"], deadline_receipt_tender_time_lot=["09:00:00+01:00", "10:30:00+01:00"], deadline_receipt_request_date_lot=["2027-01-05Z"]) == [("2027-01-05T23:59", "request", False), ("2027-01-27T09:30", "tender", True), ("2027-02-27T08:00", "tender", True)]
    for bad in ([], ["25:00:00"], ["x"], ["09:00:00", "10:00:00"]): assert d(deadline_receipt_tender_date_lot=["2027-01-27Z"], deadline_receipt_tender_time_lot=bad) == [("2027-01-27T23:59", "tender", False)]
    n = dt.datetime.now(dt.timezone.utc); at = lambda h: dict(at=(n + dt.timedelta(hours=h)).isoformat(), kind="tender", time=True)
    assert notices.next_deadline(dict(deadlines=[at(-2), at(3), at(90)]), n)["at"] > n + dt.timedelta(hours=2) and notices.next_deadline(dict(deadlines=[at(3)]), n)["time"] and notices.next_deadline(None, n) == dict(at=n, day=(n - dt.timedelta(hours=2)).date().isoformat(), kind="tender", time=False) and notices.next_deadline(None, None) is None

def test_a_changed_or_ended_notice_is_seen(a, svc, dbname):
    A, B = "13490a9b-7705-40ce-9360-76b6bdca15fd", "23490a9b-7705-40ce-9360-76b6bdca15fd"
    q = adapters.Ted().request(dict(procedures=[A]))[2]; assert A in q["query"] and q["scope"] == "ALL"
    for bad in ([], ["x"], [A + ") OR (1=1"], [A] * 21):
        with pytest.raises(CmeError): adapters.Ted().request(dict(procedures=bad))
    p = a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document="# T\n", data_mode="synthetic")).json()["product_id"]; db = Database(dbname, 2); src = sources.load()["ted"]; now = dt.datetime.now(dt.timezone.utc)
    with db.unscoped() as c: pass
    import psycopg
    from cme.db import params
    with psycopg.connect(**params("cme_owner", dbname)) as c: ws = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (p,)).fetchone()["w"]
    day = lambda n: (now + dt.timedelta(days=n)).strftime("%Y-%m-%dZ"); name = "Amt " + uuid.uuid4().hex
    def put(n, proc, pub, **k):
        x = notice(n, form_type=k.pop("form", "competition"), procedure_identifier=proc, publication_date=day(pub), **k) | {"buyer-name": {"deu": [name]}}
        with db.scope(ws) as c: adapters.store(c, ws, src, read(x), now, "live"); return c.execute("SELECT id FROM companies WHERE name=%s", (name,)).fetchone()["id"]
    k = put(701, A, -9, deadline_receipt_tender_date_lot=[day(9)]); put(702, B, -9, deadline_receipt_tender_date_lot=[day(8)])
    with db.scope(ws) as c: o = c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'research_company','{}') RETURNING id", (ws, p, k)).fetchone()["id"]
    for n in (701, 702): assert a.post(f"/v1/opportunities/{o}/mark", json=dict(mark="bid", notice=f"https://ted.europa.eu/en/notice/{n}-2026")).status_code == 200
    g = lambda: {x["notice"].split("/")[-1][:3]: x for x in a.get("/v1/bids").json()["bids"]}; assert [g()[x]["newer"] for x in ("701", "702")] == [None, None] and g()["701"]["can_check"]
    put(703, A, -2, deadline_receipt_tender_date_lot=[day(4)], change_reason_code="cor-buy"); put(704, B, -1, form="result")
    assert g()["701"]["newer"]["url"].endswith("703-2026") and g()["701"]["result"] is None and g()["701"]["next"]["at"][:10] == day(4)[:10] and g()["702"]["newer"] is None and g()["702"]["result"].endswith("704-2026")
    from cme.discovery import watch
    with db.scope(ws) as c:  # tasks end inside the transaction, so no worker of the service reads the real source
        one = lambda: watch.check_marked(c, ws); f = one(); assert f["notices"] == 2 and len(f["goals"]) == 1 and one()["goals"] == f["goals"]
        i = c.execute("SELECT input i FROM tasks WHERE goal_id=%s LIMIT 1", (f["goals"][0],)).fetchone()["i"]; assert i["queries"]["demand"] == dict(procedures=[A, B], country="DE")
        for n in range(5):
            c.execute("UPDATE tasks SET status='failed' WHERE goal_id=%s", (f["goals"][0],))
            if n < 4: assert (h := one())["goals"] != f["goals"]; f = h
        with pytest.raises(CmeError): one()
        c.execute("UPDATE tasks SET status='cancelled' WHERE status NOT IN ('completed','failed')")
    db.close()

def test_a_corrected_notice_replaces_the_older_one(dbname, a):
    """The older notice still has an open deadline of its own, but it is no longer demand and no longer listed."""
    P = "33490a9b-7705-40ce-9360-76b6bdca15fd"; p = a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document="# T\n", data_mode="synthetic")).json()["product_id"]; db = Database(dbname, 2); src = sources.load()["ted"]; now = dt.datetime.now(dt.timezone.utc); name = "Amt " + uuid.uuid4().hex
    import psycopg
    from cme import capabilities as K
    from cme.db import params
    with psycopg.connect(**params("cme_owner", dbname)) as c: ws = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (p,)).fetchone()["w"]
    day = lambda n: (now + dt.timedelta(days=n)).strftime("%Y-%m-%dZ")
    def put(n, pub, end, **k):
        with db.scope(ws) as c: adapters.store(c, ws, src, read(notice(n, form_type=k.pop("form", "competition"), procedure_identifier=P, publication_date=day(pub), deadline_receipt_tender_date_lot=[day(end)], **k) | {"buyer-name": {"deu": [name]}}), now, "live"); return c.execute("SELECT id FROM companies WHERE name=%s", (name,)).fetchone()["id"]
    k = put(99801, -20, 30)
    with db.scope(ws) as c: c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'research_company','{}')", (ws, p, k))
    def seen():
        with db.scope(ws) as c: K.redecide(c, ws, k); n = len(c.execute("SELECT profile->'signals' s FROM opportunities WHERE company_id=%s", (k,)).fetchone()["s"])
        x = next(x for x in a.get("/v1/opportunities").json()["opportunities"] if x["company"] == name); return x["tender_url"].split("/")[-1], [y["url"].split("/")[-1] for y in x["other_notices"]], n
    assert seen() == ("99801-2026", [], 1)
    put(99900, -5, -5, form="result"); assert seen() == ("99801-2026", [], 1)  # may be about one lot only
    put(100002, -20, 40, change_reason_code="cor-buy"); assert seen() == ("100002-2026", [], 1)  # the same day: the higher number is newer
    put(100500, -3, -1, change_reason_code="cor-buy"); assert seen() == ("100500-2026", [], 0); db.close()  # moved to an earlier day that is over

def test_an_incomplete_answer_is_an_error_and_the_total_is_kept():
    with pytest.raises(CmeError, match="provider_unavailable"): adapters.parse(adapters.Ted(), json.dumps(dict(notices=[], timedOut=True)).encode(), {})
    f = lambda *x, **k: json.dumps(dict(notices=[notice(1, form_type="competition")], totalNoticeCount=361)).encode()
    q = dict(words=["Software"], country="DEU", since="20260101", limit=999); r, _, n = adapters.collect("ted", sources.load()["ted"], q, f); assert (len(r), n) == (1, 361) and adapters.Ted().request(q)[2]["limit"] == 250

class World:
    """One workspace with a product, and notices of one or more procedures and buyers."""
    def __init__(self, a, dbname):
        import psycopg
        from cme.db import params
        self.a, self.db, self.now, self.src = a, Database(dbname, 2), dt.datetime.now(dt.timezone.utc), sources.load()["ted"]; self.p = [self.product(), self.product()]
        with psycopg.connect(**params("cme_owner", dbname)) as c: self.ws = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (self.p[0],)).fetchone()["w"]
    def product(self): return self.a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document="# T\n", data_mode="synthetic")).json()["product_id"]
    def day(self, n): return (self.now + dt.timedelta(days=n)).strftime("%Y-%m-%dZ")
    def put(self, n, proc, pub, end, buyer, form="competition", q=None, ago=0, **k):
        x = notice(n, form_type=form, publication_date=self.day(pub), **(dict(procedure_identifier=proc) if proc else {}), **(dict(deadline_receipt_tender_date_lot=[self.day(end)]) if end is not None else {}), **k) | {"buyer-name": {"deu": [buyer]}}
        with self.db.scope(self.ws) as c: adapters.store(c, self.ws, self.src, adapters.parse(adapters.Ted(), json.dumps(dict(notices=[x])).encode(), q or {}), self.now - dt.timedelta(hours=ago), "live"); return c.execute("SELECT id FROM companies WHERE name=%s", (buyer,)).fetchone()["id"]
    def opp(self, k, p=0):
        with self.db.scope(self.ws) as c: return str(c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'research_company','{}') RETURNING id", (self.ws, self.p[p], k)).fetchone()["id"])
    def mark(self, o, n, m="bid"): return self.a.post(f"/v1/opportunities/{o}/mark", json=dict(mark=m, notice=n and f"https://ted.europa.eu/en/notice/{n}-2026")).status_code
    def row(self, o): return next(x for x in self.a.get("/v1/opportunities").json()["opportunities"] if x["id"] == o)
    def bids(self, *o): return [x for x in self.a.get("/v1/bids").json()["bids"] if x["id"] in o]
    def demand(self, k):
        from cme import capabilities as K
        with self.db.scope(self.ws) as c: K.redecide(c, self.ws, k); return len(c.execute("SELECT profile->'signals' s FROM opportunities WHERE company_id=%s", (k,)).fetchone()["s"])
@pytest.fixture
def w(a, dbname): x = World(a, dbname); yield x; x.db.close()
def P(): return str(uuid.uuid4())
def short(u): return u and u.rsplit("/", 1)[-1].split("-")[0]

def test_a_lot_result_does_not_bring_back_the_old_deadline(w):
    p, b = P(), uuid.uuid4().hex; k = w.put(1001, p, -9, 20, b); o = w.opp(k); assert w.mark(o, 1001) == 200
    w.put(1002, p, -5, 4, b, change_reason_code="cor-buy"); w.put(1003, p, -2, None, b, form="result"); x, = w.bids(o)
    assert x["next"]["day"] == w.day(4)[:10] and short(x["newer"]["url"]) == "1002" and short(x["result"]) == "1003" and w.row(o)["tender_open"] and short(w.row(o)["tender_result"]) == "1003"

def test_cancelled_is_not_open_and_a_warning_stays_visible(w):
    p, b = P(), uuid.uuid4().hex; k = w.put(1101, p, -9, 20, b); o = w.opp(k); w.mark(o, 1101); assert w.demand(k) == 1
    w.put(1102, p, -4, 20, b, change_reason_code="cancel-intent"); x, = w.bids(o); assert (x["state"], w.row(o)["tender_state"], w.demand(k)) == ("cancel_intent",) * 2 + (1,) and x["next"]["day"] == w.day(20)[:10]
    w.put(1103, p, -2, 20, b, change_reason_code="cancel"); x, = w.bids(o); assert (x["state"], x["next"], w.row(o)["tender_open"], w.demand(k)) == ("cancelled", None, False, 0)
    assert "BEGIN:VEVENT" not in w.a.get("/v1/bids/calendar").json()["ics"]

def test_refusing_one_notice_shows_the_next_and_marks_follow_the_procedure(w):
    b, p = uuid.uuid4().hex, P(); k = w.put(1201, p, -3, 20, b); w.put(1202, P(), -6, 9, b); o = w.opp(k); assert short(w.row(o)["tender_url"]) == "1201"
    assert w.mark(o, 1201, "not_interested") == 200; r = w.row(o); assert (short(r["tender_url"]), r["mark"], r["other_total"], r["other_notices"][0]["mark"]) == ("1202", None, 1, "not_interested")
    w.put(1203, p, -1, 25, b, change_reason_code="cor-buy"); assert short(w.row(o)["tender_url"]) == "1202"  # the correction of a refused tender stays refused
    assert w.mark(o, 1203) == 200 and w.row(o)["mark"]["mark"] == "bid" and [short(x["notice"]) for x in w.bids(o)] == ["1203"] and w.mark(o, 1201, "none") == 200 and w.bids(o) == []

def test_removing_the_mark_without_a_notice_keeps_the_others(w):
    b = uuid.uuid4().hex; k = w.put(1301, P(), -3, 20, b); w.put(1302, P(), -3, 21, b); o = w.opp(k)
    for n in ("", 1301, 1302): assert w.mark(o, n) == 200
    assert len(w.bids(o)) == 3 and w.mark(o, None, "none") == 200 and sorted(short(x["notice"]) for x in w.bids(o)) == ["1301", "1302"]

def test_other_notice_types_do_not_replace_a_call(w):
    for i, form in enumerate(("dir-awa-pre", "cont-modif", "planning", "result")):
        p, b = P(), uuid.uuid4().hex; k = w.put(1401 + i * 10, p, -9, 20, b); o = w.opp(k); w.put(1402 + i * 10, p, -2, None, b, form=form, q=dict(procedures=[p])); assert w.row(o)["tender_open"] and w.demand(k) == 1, form

def test_a_correction_under_another_buyer_name(w):
    p, b = P(), uuid.uuid4().hex; k = w.put(1501, p, -9, 20, b); o = w.opp(k); k2 = w.put(1502, p, -2, 6, b + " Vergabestelle", change_reason_code="cor-buy"); o2 = w.opp(k2, 1)
    assert [(short(w.row(x)["tender_url"]), w.row(x)["next_deadline"]["day"]) for x in (o, o2)] == [("1502", w.day(6)[:10])] * 2 and w.demand(k) == 1 and w.mark(o, 1502) == 200
    from cme.discovery import notices
    with w.db.scope(w.ws) as c: assert notices.companies_of(c, ["https://ted.europa.eu/en/notice/1502-2026"]) == {str(k), str(k2)}

def test_a_plan_has_no_deadline_and_stays_a_plan_when_checked(w):
    p, b = P(), uuid.uuid4().hex; k = w.put(1601, p, -9, None, b, form="planning", q=dict(stage="planning"), ago=2); o = w.opp(k); w.mark(o, 1601); assert w.bids(o)[0]["next"]["kind"] == "plan"
    w.put(1601, p, -9, None, b, form="planning", q=dict(procedures=[p])); assert (x := w.bids(o)[0])["next"]["kind"] == "plan" and x["kind"] == "plan" and w.demand(k) == 1
    w.put(1602, p, -1, 12, b); x, = w.bids(o); assert (x["kind"], x["next"]["day"], short(x["newer"]["url"])) == ("tender", w.day(12)[:10], "1602")  # the plan became a call

def test_the_newest_reading_counts_and_an_old_one_has_no_time(w):
    b = uuid.uuid4().hex; z = w.now - dt.timedelta(hours=1); x = dict(deadline_receipt_tender_date_lot=[z.strftime("%Y-%m-%dZ")]); k = w.put(1701, None, -9, None, b, ago=5, **x); o = w.opp(k); assert w.row(o)["next_deadline"]["time"] is False
    w.put(1701, None, -9, None, b, **x, deadline_receipt_tender_time_lot=[z.strftime("%H:%M:00Z")]); assert not w.row(o)["tender_open"] and w.row(o)["next_deadline"]["time"]

def test_marks_survive_a_merge_and_its_undo(w):
    from cme.discovery import merge
    b = uuid.uuid4().hex; k, k2 = w.put(1801, P(), -9, 20, b), w.put(1802, P(), -8, 21, b + " Amt"); o, o2 = w.opp(k), w.opp(k2); assert w.mark(o2, 1802, "not_interested") == 200
    with w.db.scope(w.ws) as c: d = merge.decide(c, w.ws, k, k2, "same")
    r = w.row(o); assert short(r["tender_url"]) == "1801" and r["other_notices"][0]["mark"] == "not_interested" and w.mark(o, 1802) == 200 and len(w.bids(o, o2)) == 1
    with w.db.scope(w.ws) as c: merge.undo(c, w.ws, d)
    x, = w.bids(o, o2); assert (x["id"], x["company"]) == (o2, b + " Amt") and w.row(o2)["mark"]["mark"] == "bid" and w.row(o)["mark"] is None and w.mark(o, 1802) == 404 and w.mark(o2, 1802, "none") == 200 and w.bids(o, o2) == []

def test_a_passed_request_to_take_part_is_named_and_the_key_is_reserved(w):
    at = lambda d, k: dict(at=(w.now + dt.timedelta(days=d)).isoformat(), kind=k, time=True); from cme.discovery import notices
    assert notices.next_deadline(dict(deadlines=[at(-1, "request"), at(9, "tender")]), w.now)["request_over"] and "request_over" not in notices.next_deadline(dict(deadlines=[at(1, "request"), at(9, "tender")]), w.now)
    assert w.a.post("/v1/goals", json=dict(idempotency_key="bidcheck:1:x", objective="o", product_id=w.p[0], country="DE")).status_code == 422

def call(n, end, pub, id=None, changes=None, state=None):
    now = dt.datetime.now(dt.timezone.utc); d = {k: v for k, v in dict(form="competition", id=id, changes=changes, state=state).items() if v}
    return dict(url=f"https://ted.europa.eu/en/notice/{n}-2026", detail=d, kind="tender", published=now + dt.timedelta(days=pub), deadline=now + dt.timedelta(days=-40 if state == "cancelled" else end), read_at=now, first_seen=now)
def test_a_cancellation_ends_only_the_notice_it_names():
    """The first case is procedure 95a743b8 on TED: a new call first, then the old notice is cancelled."""
    def g(*m): x = notices._group("P", list(m), dt.datetime.now(dt.timezone.utc)); return short(x["url"]), x["open"], x["state"]
    a, b, c = "a" * 8, "b" * 8, "c" * 8
    assert g(call(1, 20, -9, a), call(2, 22, -8, b), call(3, 20, -8, c, a, "cancelled")) == ("2", True, None)
    assert g(call(2, 22, -8, b), call(3, 20, -8, c, a, "cancelled")) == ("2", True, "cancel_intent")  # the notice it names was never read: it may be this one's correction
    assert g(call(1, 20, -9, a), call(3, 20, -8, c, a, "cancelled")) == ("3", False, "cancelled") == g(call(1, 20, -9, a), call(3, 20, -8, c, "1-2026", "cancelled"))
    assert g(call(1, 20, -9, a), call(2, 25, -8, b, a), call(3, 20, -7, c, b, "cancelled")) == ("3", False, "cancelled")
    assert g(call(1, 20, -9, a), call(2, 25, -8, b, a), call(3, 20, -7, c, a, "cancelled")) == ("2", True, "cancel_intent")  # names the first notice although it was corrected: unclear, so a warning
    assert g(call(1, 20, -9), call(3, 20, -8, c, a, "cancelled")) == ("3", False, "cancelled")  # read by an older version without its own number
    assert g(call(1, 20, -9, a), call(3, 20, -8, c, a, "cancelled"), call(4, 30, -7, b, c)) == ("4", True, None)  # opened again
    assert g(call(1, 20, -9, a), call(2, 25, -8, b), call(3, 20, -7, c, a, "cancel_intent")) == ("2", True, None) and g(call(1, 20, -9, a), call(3, 20, -7, c, a, "suspended")) == ("3", True, "suspended")
    assert g(call(1, 20, -9, a, b), call(2, 21, -8, b, a))[1]  # two that name each other do not hide the call
    assert g(call(1, 20, -9, a), call(2, 20, -8, a, a, "cancelled"), call(3, 20, -7, a, a)) == ("3", True, None)  # several notices with one identifier
    assert g(call(1, 20, -9, c), call(2, 20, -8, a), call(3, 21, -7, a, a), call(4, 22, -6, a, a), call(5, 20, -5, b, c, "cancelled")) == ("4", True, None)
    assert g(call(1, 20, -9), call(2, 22, -8), call(3, 20, -7, c, "1-2026", "cancelled")) == ("2", True, None)  # the number of the notice is enough, also for older readings
    x = notices._group("P", [call(1, 20, -9, a), call(2, 0, -7, c, a, "suspended") | dict(deadline=None)], dt.datetime.now(dt.timezone.utc)); assert x["open"] and x["state"] == "suspended" and x["next"]

def test_many_deadlines_and_the_reference_are_read():
    n = dt.datetime.now(dt.timezone.utc); x = read(notice(1, form_type="competition", deadline_receipt_tender_date_lot=[(n + dt.timedelta(days=i)).strftime("%Y-%m-%dZ") for i in range(-24, 10, 3)], notice_identifier=P(), change_notice_version_identifier=(u := P()) + "-01"))[0]
    y = notices.next_deadline(x.detail, dt.datetime.fromisoformat(x.expires_at)); assert y["at"] > n and y["more"] == 3 and x.detail["changes"] == u + "-01" and x.detail["id"].endswith("-01")
    assert read(notice(1, form_type="competition", change_notice_version_identifier="123-2026"))[0].detail["changes"] == "123-2026" and "changes" not in read(notice(1, form_type="competition", change_notice_version_identifier="x'; --"))[0].detail

def test_the_daily_look_runs_only_when_switched_on(w, svc, dbname):
    from cme.discovery import watch
    from cme.guardian import policy as G
    from service import client
    b, proc = uuid.uuid4().hex, P(); k = w.put(1901, proc, -9, 20, b, ago=30); o = w.opp(k); w.mark(o, 1901); assert w.a.get("/v1/bids").json()["daily"] is False
    assert client(svc, dbname, ("read", "write", "live_read")).post("/v1/bids/daily", json=dict(on=True)).status_code == 403 and w.a.post("/v1/bids/daily", json=dict(on=True)).status_code == 403  # an agent; a person without the right to read live sources
    with w.db.scope(w.ws) as c:  # everything in one transaction, so no worker reads the real source
        run = lambda: watch.run_bid_check(c, w.ws); assert run() == []; watch.switch_bid_check(c, w.ws, True); assert len(run()) == 1 and run() == []
        again = lambda h=4: c.execute("UPDATE bid_checks SET last_try=now()-make_interval(hours=>%s)", (h,)); again(2); assert run() == []
        c.execute("UPDATE tasks SET status='failed' WHERE status='queued'"); again(); assert len(run()) == 1  # not read, so tried again
        c.execute("INSERT INTO stops(scope,workspace_id,reason) VALUES ('workspace',%s,'t')", (w.ws,)); again(); assert run() == []; c.execute("UPDATE stops SET cleared_at=now()"); assert len(run()) == 1
        watch.switch_bid_check(c, w.ws, False); again(); assert run() == []; watch.switch_bid_check(c, w.ws, True)
        c.execute("INSERT INTO notice_reads(workspace_id,source_locator,read_at) VALUES (%s,%s,now())", (w.ws, "procedure:" + proc)); again(); assert run() == []  # read completely today
        c.execute("UPDATE tasks SET status='cancelled' WHERE status NOT IN ('completed','failed')")

def test_an_unchanged_notice_adds_no_rows_and_every_change_does(w):
    p, b = P(), uuid.uuid4().hex; n = lambda: (lambda c: c.execute("SELECT count(*) n FROM evidence WHERE source_locator='https://ted.europa.eu/en/notice/2001-2026'").fetchone()["n"])
    def rows():
        with w.db.scope(w.ws) as c: return n()(c)
    k = w.put(2001, p, -9, 20, b, ago=50); o = w.opp(k); w.mark(o, 2001); a0 = rows(); assert a0 >= 3 and w.demand(k) == 1
    w.put(2001, p, -9, 20, b, ago=1); assert rows() == a0; assert w.bids(o)[0]["checked_at"] is None; t = dt.datetime.fromisoformat(w.bids(o)[0]["read_at"]); assert w.now - t < dt.timedelta(hours=2)
    w.put(2001, p, -9, 5, b, ago=.5); assert rows() == a0 + 2 and w.bids(o)[0]["next"]["day"] == w.day(5)[:10]  # the call and its details
    w.put(2001, p, -9, 20, b); assert rows() == a0 + 4 and w.bids(o)[0]["next"]["day"] == w.day(20)[:10]  # back to the first date: also a change
    w.put(2001, p, -9, 7, b, ago=60); assert w.bids(o)[0]["next"]["day"] == w.day(20)[:10]  # an older reading that arrives late

def test_a_late_reading_does_not_pass_a_newer_equal_one(w):
    p, b = P(), uuid.uuid4().hex; k = w.put(2101, p, -9, 20, b, ago=5); o = w.opp(k); w.mark(o, 2101)
    w.put(2101, p, -9, 20, b, ago=1); w.put(2101, p, -9, 7, b, ago=3); assert w.bids(o)[0]["next"]["day"] == w.day(20)[:10]
    with w.db.scope(w.ws) as c: assert [r["d"] for r in c.execute("SELECT expires_at::date::text d FROM evidence WHERE field='tender' AND source_locator LIKE '%%/2101-2026' ORDER BY observed_at").fetchall()].__len__() == 3  # the late one is kept too

def test_a_reading_during_a_merge_does_not_move_the_mark(w):
    from cme.discovery import merge
    b = uuid.uuid4().hex; k, k2 = w.put(2201, P(), -9, 20, b), w.put(2202, (q := P()), -8, 21, b + " Amt", ago=9); o, o2 = w.opp(k), w.opp(k2)
    with w.db.scope(w.ws) as c: d = merge.decide(c, w.ws, k, k2, "same")
    w.put(2202, q, -8, 23, b + " Amt"); assert w.mark(o, 2202) == 200
    with w.db.scope(w.ws) as c: merge.undo(c, w.ws, d)
    assert [x["id"] for x in w.bids(o, o2)] == [o2] and w.row(o2)["mark"]["mark"] == "bid"

def test_only_a_complete_reading_counts_as_a_check(w, dbname):
    """Through the real capability, with a prepared answer instead of the network."""
    from psycopg.types.json import Jsonb
    from cme import capabilities as K
    from cme.core import tasks
    from cme.worker import Context
    b, p = uuid.uuid4().hex, P(); k = w.put(2301, p, -9, 20, b, ago=30); o = w.opp(k); w.mark(o, 2301); x = notice(2301, form_type="competition", procedure_identifier=p, publication_date=w.day(-9), deadline_receipt_tender_date_lot=[w.day(20)]) | {"buyer-name": {"deu": [b]}}
    def look(total, *n):
        q = dict(demand=dict(procedures=[p], country="DE")); f = lambda *a, **kw: json.dumps(dict(notices=list(n), totalNoticeCount=total)).encode()
        t = dict(id=None, workspace_id=w.ws, input=dict(product_id=w.p[0], country="DE", queries=q)); out, save = K.REG["company.discover"].run(Context(w.db, t, "live_read", dict(sources=dict(routes=dict(demand=dict(decision="allow", source="ted")))), f))
        with w.db.scope(w.ws) as c: save(c)
        return w.bids(o)[0]["checked_at"]
    assert look(300, x) is None and look(1, x) is not None

def test_findings_of_the_fourth_tender_review():
    def g(*m): x = notices._group("P", list(m), dt.datetime.now(dt.timezone.utc)); return short(x["url"]), x["open"], x["state"]
    a, b, c = (str(uuid.uuid4()) for _ in range(3)); none = dict(deadline=None)
    assert g(call(1, 20, -9), call(2, 22, -8), call(3, 20, -7, c, "f" * 8, "cancelled")) == ("2", True, "cancel_intent")  # two older readings: nobody can tell which one is over
    x = notices._group("P", [call(1, 10, -9, a), call(2, 0, -8, b, a) | none], dt.datetime.now(dt.timezone.utc)); assert x["open"] and x["next"] and short(x["url"]) == "2"  # a correction without a date
    assert g(call(1, 10, -9, a), call(2, 0, -8, b, a, "cancelled") | none)[1:] == (False, "cancelled")
    for old, new in ((a, a + "-01"), (a + "-01", a)): assert g(call(1, 20, -9, old), call(3, 20, -8, c, new, "cancelled")) == ("3", False, "cancelled")  # with and without the version
    assert g(call(1, 20, -9, a + "-01"), call(3, 20, -8, c, a + "-02", "cancelled"))[1:] == (True, "cancel_intent")  # another version is another notice
    late = call(4, 20, -8, c, "5-2026", "cancelled"); five = call(5, 20, -8, a); assert g(five, late | dict(published=five["published"])) == ("4", False, "cancelled")  # on one day the numbers need not follow the order

def test_notices_and_procedures_are_two_questions():
    with pytest.raises(CmeError): adapters.prepare("ted", dict(notices=["1-2026"], procedures=[P()]), "DE")
    v = lambda x: read(notice(1, form_type="competition", notice_identifier=P(), notice_version=x))[0].detail["id"][-3:]; assert v(["02"]) == v("02") == v(2) == "-02"

def test_a_history_of_many_pages_is_read_to_the_end(w):
    from cme import capabilities as K
    from cme.worker import Context
    p, q, b = P(), P(), uuid.uuid4().hex; all_ = [notice(5000 + i, form_type="result", procedure_identifier=p, publication_date=w.day(-9)) | {"buyer-name": {"deu": [b]}} for i in range(260)]; asked = []
    def f(m, url, hosts, json=None): asked.append(json["page"]); i = (json["page"] - 1) * 250; return __import__("json").dumps(dict(notices=all_[i:i + 250], totalNoticeCount=260)).encode()
    t = dict(id=None, workspace_id=w.ws, input=dict(product_id=w.p[0], country="DE", queries=dict(demand=dict(procedures=[p, q])))); out, save = K.REG["company.discover"].run(Context(w.db, t, "live_read", dict(sources=dict(routes=dict(demand=dict(decision="allow", source="ted")))), f))
    with w.db.scope(w.ws) as c:
        save(c); done = {r["source_locator"] for r in c.execute("SELECT source_locator FROM notice_reads WHERE source_locator=ANY(%s)", (["procedure:" + p, "procedure:" + q],)).fetchall()}
    assert asked == [1, 2] and done == {"procedure:" + p}  # nothing came back for the other one, so it was not checked

def test_a_late_reading_adds_one_copy_only(w):
    p, b = P(), uuid.uuid4().hex; w.put(2401, p, -9, 20, b, ago=5); w.put(2401, p, -9, 20, b, ago=1); n = []
    for ago, day in ((4, 7), (3, 8), (2, 9)):
        w.put(2401, p, -9, day, b, ago=ago)
        with w.db.scope(w.ws) as c: n.append(c.execute("SELECT count(*) n FROM evidence WHERE field='tender' AND source_locator LIKE '%/2401-2026'").fetchone()["n"])
    assert n == [3, 4, 5]  # the first late one adds itself and a copy of the newest, the next ones only themselves
