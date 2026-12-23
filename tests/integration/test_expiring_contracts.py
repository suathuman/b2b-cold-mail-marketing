"""Public contracts that end soon. The answers have the form that TED gave on 22 December 2026; all names are invented. No network."""
import datetime as dt, json, uuid
import pytest
from cme.core import tasks
from cme.discovery import contracts as X, sources
from cme.errors import CmeError
from cme.worker import run_one
from service import client
from test_sales_loop import svc
T = dt.date(2026, 12, 22)
def notice(i, end="2027-12-31", **k):
    n = {"publication-number": f"{i}-2025", "notice-title": {"eng": [f"IT {i}"]}, "buyer-name": {"deu": [f"Stadt Erfunden {i}"]}, "buyer-country": ["DEU"], "publication-date": "2025-01-10+01:00", "form-type": "result", "winner-name": {"deu": ["Muster Software GmbH"]},
         "contract-duration-start-date-lot": ["2025-01-01+01:00"], "contract-duration-end-date-lot": [end + "+01:00"], "notice-identifier": str(uuid.uuid4()), "notice-version": "01"}
    n.update({a.replace("_", "-"): b for a, b in k.items()}); return n
answer = lambda *n, total=None: dict(notices=list(n), totalNoticeCount=total if total is not None else len(n), timedOut=False)
Q = X.prepare(dict(words=["Dokumentenmanagement"]), "DE", T); SRC = sources.load()["ted"]
one = lambda *n, q=Q, **k: X.collect(q, SRC, lambda *a, **b: json.dumps(answer(*n, **k)).encode())

def test_the_question_to_the_source():
    assert (Q["ends_from"], Q["ends_to"], Q["country"]) == ("2027-06-22", "2028-06-22", "DEU") and X.prepare(dict(cpv="72000000", from_months=0, to_months=2), "DE", dt.date(2026, 12, 31))["ends_to"] == "2027-02-28"
    b = X.body(Q); assert b["scope"] == "ALL" and "form-type=result" in b["query"] and "end-date-lot>=20270622" in b["query"] and 'notice-title~"Dokumentenmanagement"' in b["query"]
@pytest.mark.parametrize("q,country", [(dict(), "DE"), (dict(words=['x" OR 1=1']), "DE"), (dict(cpv="72", from_months=9, to_months=9), "DE"), (dict(cpv="72"), "GB"), (dict(cpv="72"), "CH"), (dict(cpv="72", to_months=99), "DE")])
def test_a_bad_question_is_refused_before_any_request(q, country):
    with pytest.raises(CmeError): X.prepare(q, country, T)

def test_only_lots_that_end_in_the_asked_months():
    rows, seen, total = one(notice(1, contract_duration_end_date_lot=["2036-01-01+01:00", "2027-09-30+02:00", "2028-01-31+01:00", "x"]), notice(2, contract_duration_end_date_lot=["2026-01-01Z", "2036-01-01Z"]), notice(3, form_type="competition"))
    assert [(r["locator"], r["end"]) for r in rows] == [("https://ted.europa.eu/en/notice/1-2025", "2027-09-30")] and (seen, total) == (3, 3)
def test_a_person_as_supplier_is_not_stored_by_name():
    r = one(notice(1, winner_name={"deu": ["Erika Beispiel", "Muster & Sohn GmbH", "Beispiel Sp. z o.o."]}), notice(2, winner_name={"deu": ["Max Agnes Muster"]}), notice(3, winner_name=None))[0]
    assert [(x["suppliers"], x["unnamed"]) for x in r] == [(["Beispiel Sp. z o.o.", "Muster & Sohn GmbH"], True), ([], True), ([], True)]
def test_a_corrected_notice_counts_once():
    a, b = notice(1), notice(2, end="2028-01-31"); b["change-notice-version-identifier"] = a["notice-identifier"] + "-01"; assert [r["end"] for r in one(b, a)[0]] == ["2028-01-31"]
    b["change-notice-version-identifier"] = "1-2025"; assert [r["end"] for r in one(b, a)[0]] == ["2028-01-31"]
def test_all_pages_up_to_the_limit_and_an_honest_rest():
    asked = []
    def fetch(m, url, hosts, json=None): asked.append(json["page"]); return __import__("json").dumps(answer(*[notice(json["page"] * 1000 + i) for i in range(250)], total=1300)).encode()
    rows, seen, total = X.collect(Q, SRC, fetch); assert asked == [1, 2, 3, 4] and (len(rows), seen, total) == (1000, 1000, 1300)
@pytest.mark.parametrize("bad", [b"{}", b"[]", b"no json", json.dumps(dict(notices=[{}], totalNoticeCount=1)).encode(), json.dumps(dict(answer(), timedOut=True)).encode()])
def test_a_strange_answer_is_an_error_and_no_empty_list(bad):
    with pytest.raises(CmeError): X.collect(Q, SRC, lambda *a, **k: bad)

def product(owner, ws): return owner.execute("INSERT INTO products(workspace_id,name) VALUES (%s,%s) RETURNING id", (ws, uuid.uuid4().hex)).fetchone()["id"]
def search(db, ws, p, *n, total=None):
    k = uuid.uuid4().hex
    with db.scope(ws) as c:
        g = c.execute("INSERT INTO goals(workspace_id,dedup_key,objective,mode,workflow) VALUES (%s,%s,'o','live_read','{}') RETURNING id", (ws, k)).fetchone()["id"]; i = tasks.enqueue(c, ws, "contract.expiring", dict(product_id=str(p), country="DE", query=X.prepare(dict(cpv="72"), "DE")), k, g, "expiring")
    while run_one(db, "w", lambda *a, **b: json.dumps(answer(*n, total=total)).encode()): pass
    return i
SOON = lambda d=300: (dt.date.today() + dt.timedelta(days=d)).isoformat()
def test_a_new_search_replaces_the_list_and_creates_no_opportunity(db, owner, ws):
    p = product(owner, ws); search(db, ws, p, notice(1, SOON(400)), notice(2, SOON()), total=700)
    with db.scope(ws) as c: s = X.current(c, p)[0]; assert [r["buyer"] for r in s["contracts"]] == ["Stadt Erfunden 2", "Stadt Erfunden 1"]
    X_ = search(db, ws, p, notice(2, SOON()), notice(3, SOON(250)))
    with db.scope(ws) as c:
        s = X.current(c)[0]; assert [r["buyer"] for r in s["contracts"]] == ["Stadt Erfunden 3", "Stadt Erfunden 2"] and not s["incomplete"]; X.hide(c, ws, s["contracts"][0]["id"])
        assert c.execute("SELECT (SELECT count(*) FROM opportunities)+(SELECT count(*) FROM companies)+(SELECT count(*) FROM contacts) n").fetchone()["n"] == 0
    search(db, ws, p, notice(2, SOON()), notice(3, SOON(250)))
    with db.scope(ws) as c: assert [r["buyer"] for r in X.current(c)[0]["contracts"]] == ["Stadt Erfunden 2"]  # what a person put away stays away
    search(db, ws, p)
    with db.scope(ws) as c: s = X.current(c); assert len(s) == 1 and s[0]["contracts"] == []
    other = owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", (uuid.uuid4().hex,)).fetchone()["id"]
    with db.scope(other) as c: assert X.current(c) == []

def test_who_may_ask_and_what_the_page_gets(svc, dbname):
    n = uuid.uuid4().hex; full, low = client(svc, dbname, ("read", "write", "live_read"), n), client(svc, dbname, ("read", "write"), n); p = full.post("/v1/products", json=dict(name="Test", document="# T\nStatus: available")).json()["product_id"]
    b = dict(product_id=p, country="DE", cpv="72000000", idempotency_key="k"); assert low.post("/v1/expiring", json=b).status_code == 403
    for bad in (dict(country="GB"), dict(cpv=None), dict(words=["a"], cpv=None), dict(from_months=20)): assert full.post("/v1/expiring", json=b | bad).status_code in (403, 422), bad
    assert full.post("/v1/expiring", json=b | dict(product_id=str(uuid.uuid4()))).status_code == 404
    assert full.post("/v1/goals", json=dict(objective="x", product_id=p, country="DE", idempotency_key="expiring:k")).status_code == 422
    r = low.get("/v1/expiring"); assert r.status_code == 200 and r.json()["searches"] == [] and full.post(f"/v1/expiring/{uuid.uuid4()}/hide").status_code == 404
