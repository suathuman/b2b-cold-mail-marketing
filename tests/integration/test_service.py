"""End to end through the real HTTP service and the real MCP stdio bridge."""
import asyncio, json, os, pathlib, signal, socket, subprocess, sys, time, uuid
import httpx, pytest
from mcp import Client, StdioServerParameters
from cme.cli import new_token
from cme.db import ROOT

from service import DOC, Service, client, goal, product, wait

@pytest.fixture(scope="module")
def svc(dbname):
    s = Service(dbname); yield s; s.p.terminate(); s.p.wait(10)

def test_vertical_slice_dry_run(svc, dbname):
    c = client(svc, dbname); pid = product(c); g = goal(c, pid).json(); r = wait(c, g["goal_id"]); assert r["status"] == "completed", r
    t = c.get(f"/v1/tasks/{g['tasks']['product']}").json(); claims = t["artifacts"][0]["passport"]["claims"]
    assert {e["data_mode"] for e in t["evidence"]} == {"synthetic"} and len(t["evidence"]) == len(claims) > 5 and all("#L" in e["source_locator"] for e in t["evidence"])
    d = c.get(f"/v1/tasks/{g['tasks']['discovery']}").json()["artifacts"][0]["collections"]["demand"]; assert d["status"] == "planned_only" and d["source"] == "ted"
    assert goal(c, pid).json()["goal_id"] == g["goal_id"] and goal(c, pid, objective="other").status_code == 409

def test_auth_scope_isolation_and_browser_protection(svc, dbname):
    a, b, ro = client(svc, dbname), client(svc, dbname), client(svc, dbname, ["read"]); pid = product(a); g = goal(a, pid).json(); tid = g["tasks"]["product"]
    assert httpx.get(svc.url + "/v1/tasks").status_code == 401
    assert b.get(f"/v1/tasks/{tid}").status_code == 404 and b.post(f"/v1/tasks/{tid}/cancel").status_code == 404 and goal(b, pid).status_code == 404
    assert ro.post("/v1/products", json=dict(name="x", document="y")).status_code == 403
    assert goal(a, pid, "live", mode="live_read").status_code == 403 and a.post("/v1/stop", json=dict(scope="global", reason="x")).status_code == 422
    assert a.get("/v1/tasks", headers={"host": "evil.example"}).status_code == 403 and a.get("/v1/tasks", headers={"origin": "https://evil.example"}).status_code == 403
    assert a.post("/v1/products", json=dict(name="x", document="y", workspace_id="z")).status_code == 422

def test_secret_is_not_stored(svc, dbname, owner):
    c = client(svc, dbname); s = "sk-" + "a" * 30; product(c, DOC + f"\n- key {s}\n", "leaky")
    assert owner.execute("SELECT count(*) n FROM product_versions WHERE source_text LIKE %s", (f"%{s}%",)).fetchone()["n"] == 0

def test_stop_halts_until_admin_clears(svc, dbname):
    w = uuid.uuid4().hex; c, adm = client(svc, dbname, ws=w), client(svc, dbname, ["admin", "read"], w); pid = product(c)
    c.post("/v1/stop", json=dict(reason="t")); g = goal(c, pid).json(); time.sleep(1)
    assert {t["status"] for t in c.get(f"/v1/goals/{g['goal_id']}").json()["tasks"]} == {"queued"} and c.post("/v1/stop/clear").status_code == 403
    assert adm.post("/v1/stop/clear").json()["cleared"] == 1 and wait(c, g["goal_id"])["status"] == "completed"

def test_service_sigkill_and_restart_loses_nothing(svc, dbname):
    c = client(svc, dbname); pid = product(c); ids = [goal(c, pid, f"g{i}").json()["goal_id"] for i in range(15)]
    svc.kill(); svc.start()
    from cme.db import params; import psycopg
    with psycopg.connect(**params("cme_owner", dbname)) as d: d.execute("UPDATE tasks SET lease_until=now() WHERE status='running'")  # shorten the 120 s lease
    assert {wait(c, i)["status"] for i in ids} == {"completed"}

def test_two_projects_use_mcp_and_work_survives_bridge_kill(svc, dbname, tmp_path):
    async def project(name, doc):
        d = tmp_path / name; d.mkdir(); f = d / "token"; f.write_text(client(svc, dbname).token)
        async with Client(StdioServerParameters(command=sys.executable, args=["-m", "cme.mcp_bridge"], env=dict(CME_URL=svc.url, CME_TOKEN_FILE=str(f)), cwd=str(d))) as m:
            assert len((await m.list_tools()).tools) == 14
            async def call(n, **k): r = await m.call_tool(n, k); return r.is_error, (r.content[0].text if r.is_error else json.loads(r.content[0].text))
            _, p = await call("register_product", name=name, document=doc)
            _, g = await call("create_goal", objective="o", product_id=p["product_id"], country="DE", idempotency_key="k")
        return f.read_text(), g["goal_id"], call
    (ta, ga, _), (tb, gb, _) = [asyncio.run(project(n, d)) for n, d in (("hotel", DOC.replace("invoices", "bookings")), ("monitor", DOC))]
    a, b = (httpx.Client(base_url=svc.url, headers={"Authorization": "Bearer " + t}) for t in (ta, tb))
    assert wait(a, ga)["status"] == wait(b, gb)["status"] == "completed" and a.get(f"/v1/goals/{gb}").status_code == 404
