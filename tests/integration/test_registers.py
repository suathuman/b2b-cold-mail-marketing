"""National sources: Norwegian and Swiss register, Find a Tender. Prepared answers in the real form; all names are invented."""
import datetime as dt, json, uuid
from urllib.parse import parse_qs, urlsplit
import pytest
from cme import capabilities as K
from cme.discovery import adapters, notices, sources
from cme.errors import CmeError
from cme.worker import Context
from test_opportunity_to_sale import a
from test_sales_loop import svc
from test_tender_demand import w
NOW = dt.datetime.now(dt.timezone.utc); at = lambda d: (NOW + dt.timedelta(days=d)).replace(microsecond=0).isoformat()
P = sources.load(); req = lambda s, **q: adapters.ADAPTERS[s].request(q)

def test_every_country_register_is_chosen_before_the_worldwide_one():
    r = lambda f, c: sources.route(P, f, c)["source"]; assert [r("company_identity", c) for c in ("CH", "NO", "DE")] == ["lindas_zefix", "brreg", "gleif"]
    assert r("demand", "GB") == "fts" and r("demand", "FR") == "ted" and r("demand", "CH") is None  # the terms of simap were not found
    assert all(s["attribution"] for i, s in P.items() if i in ("fts", "brreg", "lindas_zefix"))

def enhet(nr="964132704", form="AS", **k): return dict(organisasjonsnummer=nr, navn="Fjord Eksempel " + form, organisasjonsform=dict(kode=form), antallAnsatte=30, harRegistrertAntallAnsatte=True, epostadresse="post@example.no", telefon="+47 22 00 00 00", hjemmeside="www.example.no", naeringskode1=dict(kode="62.100"), forretningsadresse=dict(poststed="OSLO")) | k
def test_norway_leaves_out_sole_traders_and_mail_addresses():
    d = dict(_embedded=dict(enheter=[enhet(), enhet("912345678", "ENK"), enhet("923456789", konkurs=True), enhet("934567891", harRegistrertAntallAnsatte=False)]), page=dict(totalElements=4)); r = adapters.parse(adapters.ADAPTERS["brreg"], json.dumps(d).encode())
    assert [x.source_record_id for x in r] == ["964132704", "934567891"] and r[0].registry_id == "RA000472:964132704" and r[0].attributes == dict(city="OSLO", legal_form="AS", nace="62.100", employees=30, website="www.example.no") and "employees" not in r[1].attributes
    assert "example.no" not in str([x.model_dump() for x in r]).replace("www.example.no", "") and "22 00" not in str(r) and adapters.parse(adapters.ADAPTERS["brreg"], b'{"page":{"totalElements":0}}') == []
    for q in (dict(), dict(nace="x' OR"), dict(nace="62", country="SE"), dict(nace="62", nase=1)):
        with pytest.raises(CmeError): req("brreg", **q)
    assert "fraAntallAnsatte=20" in req("brreg", nace="62.1", employees_min=20)[1]

def test_switzerland_reads_the_purpose_and_refuses_code():
    v = lambda **k: {x: dict(value=y) for x, y in k.items()}; base = "https://register.ld.admin.ch/zefix/company/"
    d = dict(results=dict(bindings=[v(c=base + "53", n="Muster Treuhand AG", u="CHE101926797", f="https://ld.admin.ch/ech/97/legalforms/0106", l="Kriens", d="Treuhand. Kontakt: a.b@example.ch")])); r, = adapters.parse(adapters.ADAPTERS["lindas_zefix"], json.dumps(d).encode())
    assert r.registry_id == "CHE-101.926.797" and r.locator == base + "53" and r.attributes == dict(city="Kriens", legal_form="0106", purpose="Treuhand. Kontakt: [removed]")
    assert adapters.partial("lindas_zefix", dict(limit=1), [r], None) and not adapters.partial("lindas_zefix", {}, [r], None)
    q = parse_qs(urlsplit(req("lindas_zefix", words=["Treuhand", "Buchführung"])[1]).query)["query"][0]; assert 'CONTAINS(LCASE(?desc),"treuhand") || CONTAINS(LCASE(?desc),"buchführung")' in q and "0101" in q
    for bad in (dict(), dict(words=['x") } #y']), dict(words=["a\\b c"]), dict(words="Treuhand"), dict(name='A" B'), dict(words=["ok ok"], country="DE")):
        with pytest.raises(CmeError): req("lindas_zefix", **bad)

def rel(i, ocid, day, *tag, end=None, title="Oven maintenance", **t):
    return dict(ocid=ocid, id=f"{i:06d}-2026", tag=list(tag), date=at(day), parties=[dict(name="Exampleton Council", roles=["buyer"], address=dict(country="GB"), contactPoint=dict(name="Pat Example", email="pat@example.org", telephone="01234 567890"))],
                tender=dict(title=title, description="Write to pat@example.org or 01234 567890.", items=[dict(additionalClassifications=[dict(scheme="CPV", id="39711360")])], submissionTerms=dict(languages=["en"]), value=dict(amountGross=50000.4, currency="GBP"), **(dict(tenderPeriod=dict(endDate=at(end))) if end else {}), **t))
O = lambda: "ocds-h6vhtk-" + uuid.uuid4().hex[:6]
class Service:
    """Answers like the real one: the list has only tender notices, the history has all."""
    def __init__(self, *hist, page=100): self.h, self.page, self.asked = {x[0]["ocid"]: x for x in hist}, page, []
    def __call__(self, m, url, hosts, json=None):
        self.asked.append(url); u = urlsplit(url); q = parse_qs(u.query); assert hosts == {"www.find-tender.service.gov.uk"}; o = u.path.rsplit("/", 1)[-1]
        if o in self.h: d = dict(releases=self.h[o][::-1])
        elif "ocds-" in o: d = dict(releases=[])
        else:
            x = [r for h in self.h.values() for r in h if r["tag"] == ["tender"]]; i = int(q.get("cursor", ["0"])[0]); d = dict(releases=x[i:i + self.page], links=dict(next=f"https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?cursor={i + self.page}") if i + self.page < len(x) else {})
        return __import__("json").dumps(d).encode()
adapters.ADAPTERS["fts"].PAUSE = 0  # the real service gets a pause between requests
ask = lambda s, **q: adapters.collect("fts", P["fts"], q, s)

def test_a_british_call_is_read_with_its_whole_history():
    a, b, c, d = O(), O(), O(), O()
    s = Service([rel(1, a, -20, "planning"), rel(2, a, -9, "tender", end=5), rel(3, a, -2, "tenderUpdate", end=12)], [rel(4, b, -9, "tender", end=5), rel(5, b, -1, "tenderCancellation")], [rel(6, c, -30, "tender", end=-3), rel(7, c, -1, "award", "contract")], [rel(8, d, -3, "tender", end=9, title="Bridge")], page=2)
    r, _, total = ask(s, words=["oven"]); assert total == len(r) == 7 and not [x for x in s.asked if d in x]
    G = lambda o: (lambda rs: notices._group(o, [dict(url=x.locator, detail=x.detail, kind=x.kind, published=dt.datetime.fromisoformat(x.event_at), deadline=x.expires_at and dt.datetime.fromisoformat(x.expires_at), read_at=NOW, first_seen=NOW) for x in rs], NOW))([x for x in r if x.detail["procedure_id"] == o])
    x, y, z = G(a), G(b), G(c); assert x["open"] and x["url"].endswith("/000003-2026") and abs(x["deadline"] - NOW - dt.timedelta(days=12)) < dt.timedelta(minutes=1) and x["next"]["time"]
    assert (y["open"], y["state"], y["next"]) == (False, "cancelled", None) and not z["open"] and z["result"].endswith("/000007-2026")
    assert "example.org" not in str(r) and "567890" not in str(r) and "Pat" not in str(r) and r[1].detail["value"] == 50000 and r[1].attributes == dict(languages=["en"])

def test_british_search_says_when_it_did_not_read_everything(monkeypatch):
    s = Service(*[[rel(i, O(), -5, "tender", end=9)] for i in range(1, 8)], page=2); assert ask(s, words=["oven"])[2] == 7 and len(ask(s, words=["oven"], limit=3)[0]) == 3 and ask(s, words=["oven"], limit=3)[2] is None
    monkeypatch.setattr(adapters.ADAPTERS["fts"], "PAGES", 2, raising=False); assert ask(s, words=["oven"])[2] is None
    assert len(ask(s, cpv="39711000")[0]) == 4 and ask(s, cpv="45000000")[0] == [] and ask(s, words=["ove"])[0]  # beginnings of words count, as in "ovens"
    assert ask(s, words=["ven"])[0] == [] and ask(Service([rel(1, o := O(), -1, "tender", end=1)]), procedures=[o, O()])[2] is None  # a procedure that gives nothing was not checked

def test_british_surprises_stop_the_batch():
    for bad in (rel(1, O(), -1, "tender", "somethingNew", end=3), rel(1, O(), -1, "tender", end=3) | dict(parties=[]), rel(1, O(), -1, "tender", end=3) | dict(id="../x")):
        with pytest.raises(CmeError) as e: ask(Service([rel(9, bad["ocid"], -2, "tender", end=3), bad]), words=["oven"])
        assert e.value.code == "schema_drift"
    away = lambda m, u, h, json=None: b'{"releases":[],"links":{"next":"https://elsewhere.example/x"}}'
    with pytest.raises(CmeError): ask(away, words=["oven"])
    for q in (dict(), dict(words=["oven"], country="FR"), dict(cpv="3"), dict(procedures=["x"]), dict(words=["oven"], stage="planning"), dict(procedures=[O()], words=["oven"])):
        with pytest.raises(CmeError): req("fts", **q)

def test_a_british_goal_from_search_to_check(w):
    o = O(); s = Service([rel(int(uuid.uuid4().int % 90000) + 10000, o, -4, "tender", end=8)])
    def run(q):
        t = dict(id=None, workspace_id=w.ws, input=dict(product_id=w.p[0], country="GB", queries=dict(demand=q))); out, save = K.REG["company.discover"].run(Context(w.db, t, "live_read", dict(sources=dict(routes=dict(demand=sources.route(P, "demand", "GB")))), s))
        with w.db.scope(w.ws) as c: save(c); return out["collections"]["demand"], c.execute("SELECT read_at FROM notice_reads WHERE source_locator=%s", ("procedure:" + o,)).fetchone()
    x, seen = run(adapters.prepare("fts", dict(words=["oven"]), "GB")); assert x["raw_records"] == 1 and x["available"] == 1 and "incomplete" not in x and K.searched(dict(demand=x))["status"] == "searched" and seen is None
    x, seen = run(dict(procedures=[o])); assert seen and x["company_ids"]
    x, _ = run(dict(words=["oven"], limit=1) | dict(cpv="39")); assert K.searched(dict(demand=x | dict(incomplete=True)))["incomplete"]

def test_an_official_fact_never_replaces_one_from_a_person(w):
    n = str(uuid.uuid4().int)[:9]; go = lambda e: adapters.store(c, w.ws, P["brreg"], adapters.parse(adapters.ADAPTERS["brreg"], json.dumps(dict(_embedded=dict(enheter=[enhet(n, antallAnsatte=e)]), page=dict(totalElements=1))).encode()), NOW, "live")["company_ids"][0]
    with w.db.scope(w.ws) as c:
        k = go(30); c.execute("UPDATE companies SET attributes=attributes-'website'||'{\"employees\":45}' WHERE id=%s", (k,)); assert go(31) == k
        x = c.execute("SELECT attributes x FROM companies WHERE id=%s", (k,)).fetchone()["x"]; assert x["employees"] == 45 and x["website"] == "www.example.no"

def test_daily_search_works_for_both_tender_sources(w):
    from cme.discovery import watch
    with w.db.scope(w.ws) as c:
        for country, given in (("GB", dict(words=["oven"], country="GB")), ("DE", dict(words=["Ofen"], country="DEU")), ("DE", dict(words=["Herd"], country="DEU"))): watch.end(c, w.ws, watch.add(c, w.ws, w.p[0], country, given))
        for country, given in (("GB", dict(words=["oven"], country="DEU")), ("CH", dict(words=["Ofen"])), ("GB", dict(words=["oven"], country="GB", stage="planning")), ("GB", dict(words=["oven"])), ("DE", {})):
            with pytest.raises(CmeError): watch.add(c, w.ws, w.p[0], country, given)

def test_a_cancelled_part_is_a_warning_and_not_the_end():
    F = adapters.ADAPTERS["fts"]; o = O(); f = lambda *lots: F.history([rel(1, o, -9, "tender", end=5), rel(2, o, -1, "tenderCancellation", end=5, lots=[dict(id=str(i), status=s) for i, s in enumerate(lots)])])[-1]
    assert f("cancelled", "active").detail["state"] == "cancel_intent" and dt.datetime.fromisoformat(f("cancelled", "active").expires_at) > NOW and f("cancelled", "cancelled").detail["state"] == f().detail["state"] == "cancelled"

def test_a_slow_or_busy_british_service_keeps_what_was_read(monkeypatch):
    hs = [[rel(i, O(), -5, "tender", end=9)] for i in range(1, 5)]; s = Service(*hs)
    def busy(m, u, h, json=None):
        if hs[2][0]["ocid"] in u: raise CmeError("rate_limited", "30")
        return s(m, u, h, json)
    r, _, total = ask(busy, words=["oven"]); assert 0 < len(r) < 4 and total is None
    monkeypatch.setattr(adapters.ADAPTERS["fts"], "SECONDS", -1, raising=False); assert ask(s, words=["oven"])[2] is None; monkeypatch.undo()
    def always(m, u, h, json=None): raise CmeError("rate_limited", "30")
    with pytest.raises(CmeError): ask(always, words=["oven"])

def test_sensitive_fields_are_seen_in_a_register_without_a_sector():
    from cme.intelligence.fit import sensitive as f
    assert all(f(x) for x in (dict(name="Oslo Sykehus AS"), dict(name="Fjord AS", nace="86.101"), dict(name="Fjord AS", nace="65"), dict(name="Fjord AS", nace="69.100"), dict(name="Muster AG", purpose="Betrieb einer Zahnarztpraxis"), dict(name="Nord Forsikring")))
    assert not any(f(x) for x in (dict(name="Fjord AS", nace="62.100"), dict(name="Fjord AS", nace="69.201"), dict(name="Fjord AS"), dict(name="Muster AG", purpose="Handel mit Holz")))

def test_both_codes_of_the_norwegian_register_are_one_company():
    from cme.discovery.entity import register_id as f
    assert f("NO", "964132704", "RA000473") == f("NO", "964132704", "RA000472") == "RA000472:964132704" and f("DE", "HRB 12345", "RA000473") != f("DE", "HRB 12345", "RA000472")

def test_an_export_names_its_sources(w):
    from cme.discovery.export import companies
    with w.db.scope(w.ws) as c:
        n = str(uuid.uuid4().int)[:9]
        adapters.store(c, w.ws, P["brreg"], adapters.parse(adapters.ADAPTERS["brreg"], json.dumps(dict(_embedded=dict(enheter=[enhet(n)]), page=dict(totalElements=1))).encode()), NOW, "live"); assert P["brreg"]["attribution"] in companies(c)["attribution"]

def test_the_swiss_service_is_asked_seldom_and_never_the_same_twice(w):
    assert P["lindas_zefix"]["daily_searches"] == 10; src = "x" + uuid.uuid4().hex[:8]; f = lambda q, t=None, n=4: sources.reserve(c, w.ws, src, n, q, t); t = uuid.uuid4(); q = dict(words=["Treuhand", "Holz"])
    with w.db.scope(w.ws) as c:
        f(q, t); f(q, t); f(q, uuid.uuid4()); sources.answered(c, src, q)  # the first try gave no answer, so it may be repeated, and it counts
        with pytest.raises(CmeError) as e: f(dict(words=["holz", "treuhand"]), uuid.uuid4())
        assert e.value.code == "conflict"; f(dict(words=["Glas"]))
        f(dict(words=["Stein"]))
        with pytest.raises(CmeError) as e: f(dict(words=["Metall"]))
        assert e.value.code == "budget_exhausted"

def test_the_limit_counts_for_all_projects_together(w, owner):
    ws2 = owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", (uuid.uuid4().hex,)).fetchone()["id"]; src = "x" + uuid.uuid4().hex[:8]
    with w.db.scope(w.ws) as c: sources.reserve(c, w.ws, src, 1, dict(words=["Holz"]), None)
    with w.db.scope(ws2) as c, pytest.raises(CmeError) as e: sources.reserve(c, ws2, src, 1, dict(words=["Glas"]), None)
    assert e.value.code == "budget_exhausted"

def test_a_first_page_is_never_called_everything():
    f = adapters.partial; assert f("brreg", dict(limit=50), [], 4000) and f("brreg", {}, [1] * 40, 51) and not f("brreg", dict(limit=100), [1] * 60, 90) and f("ted", dict(limit=100), [1] * 100, 4000) and not f("ted", {}, [1] * 7, 7) and not f("lever", {}, [1], None)
    x = K.searched(dict(company_identity=dict(status="collected", raw_records=0, available=4000, incomplete=True))); assert x["incomplete"] and "no match" not in x["detail"]

def test_numbers_and_addresses_leave_every_text():
    from cme.discovery.registers import clean
    for x in ("Tel.020 7946 0000", "Phone:020.7946.0000", "call +44 20 7946 0000", "(020) 7946 0000"): assert "7946" not in clean(x), x
    for x in ("from 01.02.2027 on", "budget 1.200.000", "CPV 39711360", "version 0.25"): assert clean(x) == x, x
    r = adapters.ADAPTERS["fts"].history([rel(1, O(), -1, "tender", end=3, title="Ovens, call 020 7946 0000 x@y.org")])[0]; assert "7946" not in r.title and "@" not in r.title

def test_a_finished_british_call_is_not_open_again():
    o = O(); rs = adapters.ADAPTERS["fts"].history([rel(1, o, -9, "tender", end=5), rel(2, o, -1, "tenderUpdate", status="complete")])
    m = [dict(url=x.locator, detail=x.detail, kind=x.kind, published=dt.datetime.fromisoformat(x.event_at), deadline=x.expires_at and dt.datetime.fromisoformat(x.expires_at), read_at=NOW, first_seen=NOW) for x in rs]; assert not notices._group(o, m, NOW)["open"]
