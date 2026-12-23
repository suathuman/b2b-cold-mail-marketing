"""Real read-only run against TED and GLEIF with a SYNTHETIC product. Nothing is sent to anyone."""
import json, sys, time, httpx, pathlib
R = pathlib.Path(__file__).resolve().parents[1]
c = httpx.Client(base_url="http://127.0.0.1:47831", headers={"Authorization": "Bearer " + (R/".runtime/token-default").read_text()}, trust_env=False, timeout=30)
p = c.post("/v1/products", json=dict(name="Synthetic invoice tool", document=(R/"tests/fixtures/invoice_tool.md").read_text(), data_mode="synthetic")).json()
g = c.post("/v1/goals", json=dict(objective="First live read", product_id=p["product_id"], country="DE", mode="live_read", idempotency_key=sys.argv[1], queries={"demand": dict(cpv="72000000", country="DEU", since="20261201", limit=50), "company_identity": dict(country="CH", limit=50)})).json()
t0 = time.time()
while (s := c.get(f"/v1/goals/{g['goal_id']}").json())["status"] == "running" and time.time() - t0 < 60: time.sleep(.3)
print("goal", s["status"], round(time.time() - t0, 1), "s", [(t["node"], t["status"], t["error_code"]) for t in s["tasks"]])
if s["status"] == "completed":
    d = c.get(f"/v1/tasks/{g['tasks']['discovery']}").json(); print(json.dumps({k: {x: y for x, y in v.items() if x != "company_ids"} for k, v in d["artifacts"][0]["collections"].items()}, indent=1)); print("evidence rows (max 200 shown)", len(d["evidence"]))
    print(c.get(f"/v1/tasks/{g['tasks']['result']}").json()["artifacts"][0]["counts"])
