"""Hiring signal life cycle and self-diagnosis through the real worker path. Fake transport, synthetic data."""
import json
from test_live_read_path import run
from cme.discovery import adapters
from cme.evolution import diagnose
import service
Q = dict(hiring_signal=dict(site="synthetic", company="Synthetic Hiring AG", country="CH"))
def jobs(*t): return lambda *a, **k: json.dumps([dict(id=x, text=x, createdAt=1796000000000, hostedUrl="https://jobs.lever.co/synthetic/" + x) for x in t]).encode()
def res(db, ws, key, *t): return run(db, ws, jobs(*t), key, Q)["result"]["output"]["opportunities"][0]

def test_only_matching_jobs_count_and_closed_jobs_end(db, ws, monkeypatch):
    import test_live_read_path as L
    monkeypatch.setattr(L, "DOC", service.DOC + "\n# Signals\n- accountant, invoice clerk\n")
    a = res(db, ws, "a", "Accountant", "Chef"); assert [s["root_event"][-10:] for s in a["signals"]] == ["Accountant"] and a["decision"] == "research_company"
    b = res(db, ws, "b", "Chef"); assert b["signals"] == [] and b["ended_signals"] == 1 and b["decision"] == "research_demand"
    c = res(db, ws, "c"); assert c["ended_signals"] == 1

def test_other_product_ignores_the_same_job(db, ws): assert res(db, ws, "a", "Accountant")["signals"] == []

def test_full_page_never_closes_jobs(db, ws, monkeypatch):
    import test_live_read_path as L
    monkeypatch.setattr(L, "DOC", service.DOC + "\n# Signals\n- accountant\n"); monkeypatch.setattr(adapters.Lever, "LIMIT", 2)
    res(db, ws, "a", "Accountant"); r = res(db, ws, "b", "x", "y"); assert len(r["signals"]) == 1 and r["ended_signals"] == 0

def test_diagnosis_opens_updates_and_closes_itself(db, ws):
    run(db, ws, lambda *a, **k: json.dumps(dict(data=[dict(id=f"L{i}", attributes=dict(entity=dict(legalName=dict(name=f"S{i}"), legalAddress=dict(country="CH"), registeredAs=None))) for i in range(12)])).encode(), "a", dict(company_identity=dict(country="CH")))
    with db.scope(ws) as c:
        r = c.execute("SELECT * FROM improvements").fetchall(); assert [(x["dedup_key"], x["measure"]["affected"], x["measure"]["of"], x["authority"]) for x in r] == [("blocker:DEMAND_UNKNOWN", 12, 12, "user")]
        assert diagnose.run(c, ws) == dict(open=1, new=0)
        c.execute("UPDATE opportunities SET profile='{\"reasons\":[]}'"); diagnose.run(c, ws); assert c.execute("SELECT status FROM improvements").fetchone()["status"] == "resolved"
