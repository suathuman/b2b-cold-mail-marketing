"""Starts the real service process for tests."""
import asyncio, json, os, pathlib, signal, socket, subprocess, sys, time, uuid
import httpx, pytest
from mcp import Client, StdioServerParameters
from cme.cli import new_token
from cme.db import ROOT
DOC = (ROOT / "tests/fixtures/invoice_tool.md").read_text()

class Service:
    def __init__(self, dbname):
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]
        self.env = os.environ | dict(CME_DB=dbname, CME_PORT=str(self.port)); self.url = f"http://127.0.0.1:{self.port}"; self.start()
    def start(self):
        self.p = subprocess.Popen([sys.executable, "-m", "cme.cli", "serve"], env=self.env)
        for _ in range(100):
            try: httpx.get(self.url + "/v1/health"); return
            except httpx.TransportError: time.sleep(.1)
        raise RuntimeError("service did not start")
    def kill(self): self.p.send_signal(signal.SIGKILL); self.p.wait()

def client(svc, dbname, scopes=("read", "write"), ws=None):
    t = new_token(dbname, ws or uuid.uuid4().hex, list(scopes), "t"); c = httpx.Client(base_url=svc.url, headers={"Authorization": "Bearer " + t}); c.token = t; return c
def wait(c, gid):
    for _ in range(150):
        g = c.get(f"/v1/goals/{gid}").json()
        if g["status"] != "running": return g
        time.sleep(.1)
    raise AssertionError(g)
def goal(c, pid, key="g", **k): return c.post("/v1/goals", json=dict(objective="research", product_id=pid, country="DE", idempotency_key=key, queries={"demand": {"cpv": "72000000", "country": "DEU", "since": "20261201"}}) | k)
def product(c, doc=DOC, name="Synthetic"): return c.post("/v1/products", json=dict(name=name, document=doc, data_mode="synthetic")).json()["product_id"]

