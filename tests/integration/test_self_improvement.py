"""Finding -> one permitted step -> the same companies measured again. Fake transport, synthetic data."""
import json
import pytest
from test_live_read_path import run
from cme.discovery import adapters
from cme.errors import CmeError
from cme.evolution import act, diagnose
from cme.intelligence import fit
Q = dict(demand=dict(cpv="72", country="DEU", since="20261201"))
def net(lang, n=12, log=None):
    def f(m, url, hosts, json=None):
        import json as j; again = "IN (" in json["query"]; (log if log is not None else []).append(json["query"])
        return j.dumps(dict(notices=[{"publication-number": f"{i}-2026", "notice-title": {"eng": "IT"}, "buyer-name": {"deu": [f"Buyer {i}"]}, "buyer-country": ["DEU"], "publication-date": "2026-12-01"} | ({"official-language": [lang]} if again and lang else {}) for i in range(n)])).encode()
    return f
def rows(db, ws, t):
    with db.scope(ws) as c: return c.execute(f"SELECT * FROM {t} ORDER BY created_at").fetchall()
def reasons(db, ws): return {tuple(r["profile"]["reasons"]) for r in rows(db, ws, "opportunities")}

def test_a_gap_is_closed_and_measured_on_the_same_companies(db, ws):
    log = []; run(db, ws, net("DEU", log=log), "a", Q); a, = rows(db, ws, "improvement_actions")
    assert (a["outcome"], a["baseline"]["affected"], a["after"]) == ("improved", 12, dict(affected=0)) and len(log) == 2 and len(rows(db, ws, "companies")) == 12 and not any("LANGUAGE" in r for r in reasons(db, ws))
    assert {i["dedup_key"]: i["status"] for i in rows(db, ws, "improvements")}["blocker:LANGUAGE"] == "resolved"
    assert {r["value"][0] for r in db_ev(db, ws)} == {"de"}
def db_ev(db, ws):
    with db.scope(ws) as c: return c.execute("SELECT value FROM evidence WHERE field='language'").fetchall()

def test_no_effect_is_recorded_and_never_repeated(db, ws):
    log = []; run(db, ws, net(None, log=log), "a", Q); run(db, ws, net(None, log=log), "b", Q)
    assert [a["outcome"] for a in rows(db, ws, "improvement_actions")] == ["unchanged"] and len(log) == 3
    i = next(x for x in rows(db, ws, "improvements") if x["dedup_key"] == "blocker:LANGUAGE"); assert (i["status"], i["authority"], i["next_action"]) == ("open", "user", act.NO_STEP)

def test_other_language_is_a_reason_not_a_gap(db, ws): run(db, ws, net("POL"), "a", Q); assert {r["decision"] for r in rows(db, ws, "opportunities")} == {"not_fit"}

def test_failure_ends_the_step(db, ws):
    f = net("DEU")
    def broken(m, url, hosts, json=None): return b"{}" if "IN (" in json["query"] else f(m, url, hosts, json)
    run(db, ws, broken, "a", Q); assert [a["outcome"] for a in rows(db, ws, "improvement_actions")] == ["failed"]

def test_limits(db, ws, monkeypatch):
    monkeypatch.setattr(act, "DAILY", 0); run(db, ws, net("DEU"), "a", Q); assert rows(db, ws, "improvement_actions") == []
    monkeypatch.setattr(act, "DAILY", 5)
    with db.scope(ws) as c: c.execute("INSERT INTO stops(scope,workspace_id,reason) VALUES ('workspace',%s,'test')", (ws,)); assert act.start(c, ws) is None
    with db.scope(ws) as c: before = [c.execute(f"SELECT count(*) n FROM {t}").fetchone()["n"] for t in ("budgets", "capability_versions", "approvals", "operations")]; c.execute("UPDATE stops SET cleared_at=now()"); assert act.start(c, ws) and act.start(c, ws) is None
    with db.scope(ws) as c: assert before == [c.execute(f"SELECT count(*) n FROM {t}").fetchone()["n"] for t in ("budgets", "capability_versions", "approvals", "operations")]

def test_dry_run_takes_no_step(db, ws, monkeypatch):
    monkeypatch.setattr(act, "DAILY", 0); run(db, ws, net("DEU"), "a", Q); monkeypatch.setattr(act, "DAILY", 5)
    for mode, n in (("dry_run", 0), ("live_read", 1)):
        with db.scope(ws) as c: g = c.execute("UPDATE goals SET mode=%s WHERE dedup_key='a' RETURNING id", (mode,)).fetchone()["id"]; act.step(c, ws, c.execute("SELECT id FROM tasks WHERE goal_id=%s AND node='result'", (g,)).fetchone()["id"])
        assert len(rows(db, ws, "improvement_actions")) == n

def test_diluting_does_not_close_a_finding(db, ws):
    run(db, ws, net(None), "a", Q)
    with db.scope(ws) as c:
        p = c.execute("SELECT product_id p FROM opportunities").fetchone()["p"]
        for i in range(60): k = c.execute("INSERT INTO companies(workspace_id,country,name,data_mode) VALUES (%s,'DE',%s,'synthetic') RETURNING id", (ws, f"n{i}")).fetchone()["id"]; c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'x','{\"reasons\":[]}')", (ws, p, k))
        diagnose.run(c, ws); assert c.execute("SELECT status FROM improvements WHERE dedup_key='blocker:LANGUAGE'").fetchone()["status"] == "open"

def test_language_names_and_notice_query():
    p = dict(minimums={}, industries=[], languages=["deutsch", "türkçe"]); assert fit.fit(p, dict(languages=["de", "fr"]))[0] == "fit" and fit.fit(p, dict(language="fr"))[0] == "not_fit"
    for bad in ([], ["1-2026) OR (x"], ["1-2026"] * 51):
        with pytest.raises(CmeError): adapters.Ted().request(dict(notices=bad))

def test_sweeper_closes_a_step_whose_worker_died(db, ws):
    from cme import worker
    run(db, ws, net(None), "a", Q)
    with db.scope(ws) as c:
        c.execute("UPDATE improvement_actions SET outcome='running', finished_at=NULL"); g = c.execute("SELECT goal_id g FROM improvement_actions").fetchone()["g"]
        c.execute("UPDATE tasks SET status='failed' WHERE goal_id=%s", (g,))
    worker.sweep(db); assert [a["outcome"] for a in rows(db, ws, "improvement_actions")] == ["failed"]
