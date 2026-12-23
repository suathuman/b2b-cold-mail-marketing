"""Regression tests for the sixth independent review."""
import uuid
import pytest
from cme.core import backup
from cme.discovery import adapters
from cme.errors import CmeError
from cme.evolution import act
from cme.intelligence.product import parse, redact
from service import client
from test_fifth_review import HEAD
from test_live_read_path import run
from test_sales_loop import svc
from test_self_improvement import Q, net, rows
def supported(doc, assign=None): return [c["text"] for c in parse(HEAD + doc, "d", assign)["claims"] if c["status"] == "supported" and "Excel" in c["text"]]

@pytest.mark.parametrize("doc,assign", [("# Roadmap\n## Features\n- Excel [tested: a]", None), ("## Planned\n### Mobile\n- Excel [tested: a]", {"Mobile": "features"}), ("## In Planung\n- Excel [tested: a]", {"In Planung": "features"}), ("## Features\n\nComing soon\n- Excel [tested: a]", None), ("## Features\n\nNot yet built\n- Excel [tested: a]", None),
    ("## Features\n- Coming soon:\n- Excel [tested: a]", None), ("## Features\nPhase 2:\n- Excel [tested: a]", None), ("## Features\n| F | Proof | Status |\n|---|---|---|\n| Excel | [tested: a] | not started |", None)] + [(f"## Features\n- Excel [tested: {x}]", None) for x in ("test failed", "0 of 12 passed", "untested", "does not work", "skipped")])
def test_1_context_and_failed_proof(doc, assign): assert supported(doc, assign) == []
def test_1_what_must_still_work():
    assert supported("## Features\n- Coming soon:\n- App [tested: a]\n- Available now:\n- Excel [tested: b]") == ["Excel"] and supported("## Roadmap\n- x\n## Features\n- Excel shows upcoming deadlines [tested: b]") == ["Excel shows upcoming deadlines"]
    assert next(c for c in parse("# P\n## Features\n### Office\n- Excel [tested: b]", "d", {"Office": "features"})["claims"])["under"] == "P > Features > Office"

def test_2_improved_needs_a_learned_language(db, ws, monkeypatch):
    monkeypatch.setattr(act, "DAILY", 0); run(db, ws, net(None), "a", Q); monkeypatch.setattr(act, "DAILY", 5)
    with db.scope(ws) as c: assert act.start(c, ws); c.execute("UPDATE tasks SET status='completed'"); c.execute("UPDATE opportunities SET profile='{\"reasons\":[\"PRODUCT_NOT_READY\"]}'"); act.settle(c, ws)
    assert [a["outcome"] for a in rows(db, ws, "improvement_actions")] == ["unchanged"]

def test_low_failed_step_is_tried_three_times_at_most(db, ws):
    f = net("DEU")
    def broken(m, url, hosts, json=None): return b"{}" if "IN (" in json["query"] else f(m, url, hosts, json)
    for k in "abcde": run(db, ws, broken, k, Q)
    assert [a["outcome"] for a in rows(db, ws, "improvement_actions")] == ["failed"] * 3

def test_4_secrets():
    for x in ("pwd: hunter2synthetic", "DB_PASS=hunter2synthetic", "Authorization: Bearer hunter2synthetic", "postgres://user:hunter2synthetic@host/db", "[tested: pwd: hunter2synthetic]"): assert "hunter2synthetic" not in redact(f"a {x} b"), x

def test_low_odd_input(svc, dbname):
    parse("## Features\n- \x01 5 \x02 [tested: a]. B", "d"); a = client(svc, dbname)
    assert a.post("/v1/products", json=dict(name="x", document="y" * 5001)).status_code == 422
    n = adapters.parse(adapters.Ted(), __import__("json").dumps(dict(notices=[{"publication-number": "1-2026", "notice-title": {"eng": "t"}, "buyer-name": {"deu": ["B"]}, "buyer-country": ["DEU"], "publication-date": "2026-12-01", "official-language": "DEU"}])).encode(), {}); assert n[0].attributes == dict(languages=["de"])
    with pytest.raises(CmeError): adapters.Ted().request(dict(notices=["١٢-2026"]))
    with pytest.raises(ValueError): backup.restore("x", 'a"; DROP')
