"""Facts about the product that a person states because the reader could not read them."""
import uuid
import pytest
from test_opportunity_to_sale import a
from test_sales_loop import client, svc
DOC = "Kiste\n\nWir bauen Kisten und verkaufen sie seit Jahren.\n\n## Funktionen\n- Hält 40 kg [getestet: 5 Kisten]\n- Lässt sich stapeln\n\n## Nutzen\n- Spart Platz [Nachweis: Messung]\n\n## Lieferung\nEine Kiste\n\n## Untergrund\nMindestens 3 Regale\n"
def new(a, doc=DOC, name=None): return a.post("/v1/products", json=dict(name=name or uuid.uuid4().hex, document=doc, data_mode="synthetic")).json()

def test_a_person_can_state_facts(a, svc, dbname):
    n = uuid.uuid4().hex; p = new(a, name=n)["product_id"]; u = f"/v1/products/{p}"; h = lambda: a.get(u + "/headings").json(); say = lambda **k: a.post(u + "/facts", json=dict(version=h()["version"], **k))
    b = h(); assert (b["readiness"], b["maturity"], b["minimums"], b["stated"]) == ("research_only", "unknown", {}, []) and b["possible_minimums"]
    r = say(maturity="ready", languages=["Deutsch", " deutsch "], industries=["Lager"], minimums={"Regale": 3, "Tiefe": 1.5}); assert r.status_code == 201, r.text
    x = h(); assert (x["version"], x["readiness"], x["languages"], x["industries"], x["minimums"], x["possible_minimums"]) == (2, "research_need", ["deutsch"], ["lager"], {"Regale": 3, "Tiefe": 1.5}, []) and x["read"]["maturity"] == "unknown"
    assert x["claims"] == b["claims"]  # proof is not touched
    assert say(maturity="ready", languages=["deutsch"], industries=["lager"], minimums={"Regale": 3, "Tiefe": 1.5}).json()["changed"] is False
    assert a.post(u + "/headings", json=dict(version=2, sections={"Untergrund": "requirements", "Lieferung": "scope"})).status_code == 201 and h()["readiness"] == "ready" and h()["stated"] == ["industries", "languages", "maturity", "minimums"]  # same text, still valid
    assert a.post(u + "/facts", json=dict(version=1, maturity="idea")).status_code == 409
    v = new(a, DOC + "\nNoch ein Satz.", n); assert v["product_id"] == p and h()["stated"] == [] and h()["readiness"] == "research_only"  # a new text is confirmed again
    assert say(maturity="prototype").status_code == 201 and say().status_code == 201 and h()["maturity"] == "unknown"  # back to the reading

def test_an_agent_cannot_state_facts(a, svc, dbname):
    p = new(a)["product_id"]; agent = client(svc, dbname, ("read", "write", "live_read"))
    assert agent.post(f"/v1/products/{p}/facts", json=dict(version=1, maturity="ready")).status_code == 403
    assert a.post(f"/v1/products/{uuid.uuid4()}/facts", json=dict(version=1, maturity="ready")).status_code == 404
    assert client(svc, dbname, ("read", "write", "approve")).post(f"/v1/products/{p}/facts", json=dict(version=1, maturity="ready")).status_code == 404  # another workspace

@pytest.mark.parametrize("bad", [dict(maturity="unknown"), dict(maturity="proven"), dict(languages=[]), dict(languages=["klingonisch"]), dict(minimums={"industry": 3}), dict(minimums={"Language": 3}), dict(minimums={"a": -1}), dict(minimums={"a": True}), dict(minimums={"a": "5"}), dict(minimums={"Regal": 1, "regal": 2}), dict(minimums={"<b>": 1}), dict(industries=["\u0000x"]), dict(claims=[]), dict(status="supported")])
def test_bad_facts(a, bad): p = new(a)["product_id"]; r = a.post(f"/v1/products/{p}/facts", json=dict(version=1) | bad); assert 400 <= r.status_code < 500 and a.get(f"/v1/products/{p}/headings").json()["version"] == 1, r.text

def test_the_list_follows_the_product(a, svc, dbname):
    import psycopg, time
    from psycopg.types.json import Jsonb
    from cme.db import params
    p = new(a)["product_id"]; u = f"/v1/products/{p}"
    with psycopg.connect(**params("cme_owner", dbname), autocommit=True) as c:
        w = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (p,)).fetchone()["w"]
        for i in range(300):
            k = c.execute("INSERT INTO companies(workspace_id,name,country,attributes,data_mode) VALUES (%s,%s,'DE',%s,'synthetic') RETURNING id", (w, f"Firma {i} {uuid.uuid4().hex}", Jsonb(dict(language="de", Regale=i % 5)))).fetchone()["id"]
            c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile,need) VALUES (%s,%s,%s,'research_only','{}',jsonb_build_object('text','x','at',now()))", (w, p, k))
    n = lambda: {o["decision"] for o in a.get("/v1/opportunities?limit=200").json()["opportunities"]}; assert n() == {"research_only"}
    assert a.post(u + "/headings", json=dict(version=1, sections={"Lieferung": "scope"})).status_code == 201
    t = time.time(); r = a.post(u + "/facts", json=dict(version=2, maturity="ready", languages=["deutsch"], minimums={"Regale": 3})); took = time.time() - t; assert r.status_code == 201 and took < 3, took
    assert n() == {"qualified_candidate", "not_fit"}; print("300 companies", round(took, 2), "s")
    assert a.post(u + "/facts", json=dict(version=3, maturity="idea")).status_code == 201 and n() == {"research_only"}
