"""Any project, any product: unseen documents, own identities, honest results. All products are invented."""
import asyncio, json, os, subprocess, sys, uuid
import httpx, pytest
from mcp import Client, StdioServerParameters
from cme.db import ROOT
from cme.intelligence.product import parse
from test_opportunity_to_sale import a
from test_sales_loop import svc
from service import client, wait
OVEN = "# Rüzgar Fırını\n\nRüzgar, taş fırın ekmeği yapan bir makinedir. Saatte 40 ekmek pişirir [test edildi: 3 gün].\n\n## Bir sabah hikâyesi\n- Elektriği yarıya indirir (kanıt: sayaç)\n- Güneşle çalışma planlanıyor\n- En az 3 fırıncı\n- Buharla temizlenmez\n\n## Nerede duruyoruz acaba\nMakine satışta.\n\n**Kutudan çıkan:** Makine ve kurulum\n"
new = lambda c, doc=OVEN, name=None: c.post("/v1/products", json=dict(name=name or uuid.uuid4().hex, document=doc, data_mode="synthetic")).json()["product_id"]
def lines(c, p): x = c.get(f"/v1/products/{p}/unread").json(); return x["version"], {u["text"]: u["id"] for u in x["lines"]}
def propose(c, p, **by):
    v, ids = lines(c, p); return c.post(f"/v1/products/{p}/proposal", json=dict(version=v, sections={next(i for t, i in ids.items() if k in t): s for k, s in by.items()}))

def test_an_agent_suggests_and_a_person_decides(a, svc, dbname):
    p = new(a); u = f"/v1/products/{p}"; r = propose(a, p, Saatte="features", Elektriği="benefits", Güneşle="features", fırıncı="requirements", satışta="status", Buharla="features"); assert r.status_code == 201, r.text
    x = r.json()["proposal"]; by = {y["text"]: (y["section"], y["status"], y["proof"]) for y in x["lines"]}
    assert by["Saatte 40 ekmek pişirir"] == ("features", "supported", "3 gün") and by["Güneşle çalışma planlanıyor"][1] == by["Buharla temizlenmez"][1] == "not_available"  # plans and negations stay with the rules
    assert (x["before"]["proven"], x["after"]["proven"], x["after"]["maturity"]) == (0, 2, "ready") and x["after"]["minimums"] == {"fırıncı": 3}
    h = a.get(u + "/headings").json(); assert h["version"] == 1 and h["maturity"] == "unknown" and h["minimums"] == {}  # no effect yet
    agent = client(svc, dbname); assert agent.post(u + "/proposal/decide", json=dict(proposal=x["id"], accept=True)).status_code == 403
    skip = next(y["id"] for y in x["lines"] if "Elektriği" in y["text"]); d = a.post(u + "/proposal/decide", json=dict(proposal=x["id"], accept=True, leave_out=[skip])); assert d.status_code == 201 and d.json() == dict(version=2, changed=True, accepted=5)
    h = a.get(u + "/headings").json(); assert (h["version"], h["maturity"], h["minimums"], sum(y["status"] == "supported" for y in h["claims"])) == (2, "ready", {"fırıncı": 3}, 1) and h["possible_minimums"] == []
    assert a.post(u + "/proposal/decide", json=dict(proposal=x["id"], accept=True)).status_code == 409 and skip in lines(a, p)[1].values()

def test_an_agent_cannot_add_text_or_reach_other_lines(a, svc, dbname):
    p = new(a); u = f"/v1/products/{p}/proposal"; v, ids = lines(a, p); some = next(iter(ids.values()))
    for bad in ({"999.1": "features"}, {some: "supported"}, {some: "ignore"}, {"x": "features"}, {}): assert a.post(u, json=dict(version=v, sections=bad)).status_code == 422, bad
    assert a.post(u, json=dict(version=9, sections={some: "features"})).status_code == 409 and client(svc, dbname).get(f"/v1/products/{p}/unread").status_code == 404 and client(svc, dbname).post(u, json=dict(version=v, sections={some: "features"})).status_code == 404
    q = new(a, "# X\n\nneeds at least 3 industry\n"); assert propose(a, q, needs="requirements").status_code == 422  # a name that the decision itself uses

def test_choices_survive_the_same_text_and_end_with_a_new_one(a, svc, dbname):
    n = uuid.uuid4().hex; p = new(a, name=n); u = f"/v1/products/{p}"; x = propose(a, p, Saatte="features").json()["proposal"]; a.post(u + "/proposal/decide", json=dict(proposal=x["id"], accept=True))
    second = propose(a, p, satışta="status").json()["proposal"]["id"]
    assert a.post(u + "/headings", json=dict(version=2, sections={"Bir sabah hikâyesi": "benefits"})).status_code == 201; h = a.get(u + "/headings").json(); assert sum(y["status"] == "supported" for y in h["claims"]) == 2
    assert a.get(u + "/proposal").json()["proposal"] is None and a.post(u + "/proposal/decide", json=dict(proposal=second, accept=True)).status_code == 409
    assert a.post(u + "/facts", json=dict(version=3, maturity="ready")).status_code == 201 and sum(y["status"] == "supported" for y in a.get(u + "/headings").json()["claims"]) == 2
    same = client(svc, dbname); assert same.get(u + "/passport").status_code == 404
    assert new(a, OVEN + "\nYeni.\n", n) == p and a.get(u + "/headings").json()["claims"][:1] != h["claims"][:1]

def test_refusing_changes_nothing(a):
    p = new(a); u = f"/v1/products/{p}/proposal"; x = propose(a, p, Saatte="features").json()["proposal"]
    assert a.post(u + "/decide", json=dict(proposal=x["id"], accept=False)).json() == dict(version=1, changed=False, accepted=0) and a.get(u).json()["proposal"] is None and lines(a, p)[0] == 1

def test_a_choice_belongs_to_the_text_not_only_to_the_number():
    assert parse("# A\n\nabc def\n", "d", None, {"3.1": ["features", "other text"]})["claims"] == [] and parse("# A\n\nabc def\n", "d", None, {"3.1": ["features", "abc def"]})["claims"][0]["section"] == "features"

def test_ignored_parts_are_not_offered():
    d = "# A\n\n## Bakım\nyağla\n\n### Alt\nsil\n\n## Son\nbitti\n"; ids = lambda **k: [x["text"] for x in parse(d, "d", k.get("m"))["unread"]]
    assert ids() == ["yağla", "sil", "bitti"] and ids(m={"Bakım": "ignore"}) == ["bitti"]

def test_a_goal_says_what_was_searched(a):
    p = new(a); go = lambda k, country, q: a.post("/v1/goals", json=dict(objective="o", product_id=p, country=country, idempotency_key=k, queries=q)); s = lambda r: wait(a, r.json()["goal_id"])["result"]["search"]["status"]
    assert s(go("1", "DE", {})) == "nothing_searched" and s(go("2", "US", {"demand": {"words": ["oven"]}})) == "no_source" and s(go("3", "DE", {"demand": {"words": ["Backofen"]}})) == "planned_only"
    assert go("4", "DE", {"demand": {"words": ["Backofen"], "country": "FRA"}}).status_code == 422 and go("5", "DE", {"demand": {}}).status_code == 422 and go("6", "DE", {"demand": {"words": 7}}).status_code == 422
    r = a.get("/v1/sources?country=US").json(); assert r["routes"]["demand"]["decision"] == "hold" and a.get("/v1/sources?country=DE").json()["routes"]["demand"]["source"] == "ted"

def test_three_projects_through_the_real_bridge(svc, dbname, tmp_path):
    """Two projects of different kinds and a third that nobody saw before, each with its own identity. No tool shows the other one's data."""
    async def project(name, doc, country, other=None):
        d = tmp_path / name; d.mkdir(); f = d / "token"; f.write_text(client(svc, dbname, ("read", "write", "live_read")).token); out = {}
        async with Client(StdioServerParameters(command=sys.executable, args=["-m", "cme.mcp_bridge"], env=dict(CME_URL=svc.url, CME_TOKEN_FILE=str(f)), cwd=str(d))) as m:
            async def call(n, **k): r = await m.call_tool(n, k); return r.content[0].text if r.is_error else json.loads(r.content[0].text)
            p = (await call("register_product", name=name, document=doc, synthetic=True))["product_id"]; x = await call("get_unread_lines", product_id=p); assert x["lines"], name
            y = await call("propose_reading", product_id=p, version=x["version"], sections={x["lines"][0]["id"]: "features"}); assert y["proposal"]["status"] == "waits for a person"
            assert [q["name"] for q in (await call("list_products"))["products"]] == [name] and (await call("get_product_passport", product_id=p))["version"] == 1
            g = await call("create_goal", objective="o", product_id=p, country=country, idempotency_key="k", queries={"demand": {"words": [name]}}); out = dict(product_id=p, goal_id=g["goal_id"], task_id=g["tasks"]["result"], line=x["lines"][0]["id"])
            assert "opportunities" in await call("list_opportunities", product_id=p) and "routes" in await call("list_sources", country=country) and (await call("list_capabilities"))["capabilities"]
            assert (await call("get_product_feedback", product_id=p))["items"] == [] and "limits" in await call("get_product_feedback", product_id=p)
            if other:  # every tool that takes an id, with ids of another project
                tries = dict(get_product_feedback=dict(product_id=other["product_id"]), get_product_passport=dict(product_id=other["product_id"]), get_unread_lines=dict(product_id=other["product_id"]), propose_reading=dict(product_id=other["product_id"], version=1, sections={other["line"]: "features"}), create_goal=dict(objective="o", product_id=other["product_id"], country="DE", idempotency_key="z"), get_goal_status=dict(goal_id=other["goal_id"]), get_task_results=dict(task_id=other["task_id"]), control_task=dict(task_id=other["task_id"], action="cancel"))
                for t, k in tries.items(): assert "not_found" in str(await call(t, **k)), t
                assert (await call("list_opportunities", product_id=other["product_id"]))["opportunities"] == []
                assert "not an id" in await call("get_goal_status", goal_id="../overview")
                known = {t.name for t in (await m.list_tools()).tools}; assert known == {*tries, "list_opportunities", "list_products", "list_sources", "list_capabilities", "register_product", "emergency_stop"}  # a new tool has to be added here
        return f.read_text(), out
    async def every():
        x = await project("Reservierung", "# Zimmerfee\n\nBucht Zimmer rund um die Uhr [getestet: 14 Tage].\n", "DE"); y = await project("Fırın", OVEN, "FR", x[1]); return [x, y, await project("Kayak", "Kayak tours\n\nWe paddle along the coast with small groups.\n", "US", y[1])]
    for t, o in asyncio.run(every()):  # the bridges are closed; the service finishes the work
        c = httpx.Client(base_url=svc.url, headers={"Authorization": "Bearer " + t}); r = wait(c, o["goal_id"]); assert r["status"] == "completed" and r["result"]["search"]["status"] in ("planned_only", "no_source")

def test_a_project_gets_its_own_token(dbname, tmp_path, monkeypatch):
    from cme import cli
    monkeypatch.setattr(cli, "ROOT", tmp_path); (tmp_path / ".runtime").mkdir(); monkeypatch.setenv("CME_DB", dbname)
    n = "p-" + uuid.uuid4().hex[:8]; monkeypatch.setattr(sys, "argv", ["cme", "project", n]); cli.main(); f = tmp_path / f".runtime/token-{n}"; t = f.read_text(); assert f.stat().st_mode & 0o777 == 0o600; cli.main(); assert f.read_text() == t
    for bad in ("../x", "a b", "", "default", "approver-default"):
        monkeypatch.setattr(sys, "argv", ["cme", "project", bad])
        with pytest.raises(SystemExit): cli.main()
