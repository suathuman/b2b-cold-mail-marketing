"""Regression tests for the fifth independent review and for headings assigned by the user."""
import datetime as dt, time, uuid
import psycopg, pytest
from cme.core import backup
from cme.db import params
from cme.discovery import adapters, export, sources
from cme.guardian import contacts
from cme.intelligence.product import parse, redact
from cme.sales import compose, replies
from service import client
from test_fourth_review import drop, target
from test_sales_loop import svc
HEAD = "# P\n## Status\nready\n## Benefits\n- Saves time [tested: 3 firms]\n"
def off(doc, word): return next(c["status"] for c in parse(HEAD + doc, "d")["claims"] if word in c["text"])

@pytest.mark.parametrize("line", ["- Excel export (planned) [tested: a]", "- Excel export, coming Q3 [tested: a]", "- Excel export (in development) [tested: a]", "- [ ] Excel export [tested: a]", "- ~~Excel export~~ [tested: a]",
    "Coming soon:\n- Excel export [tested: a]", "**Roadmap**\n- Excel export [tested: a]", "- Coming soon:\n  - Excel export [tested: a]", "- Excel export [tested: failed]", "- Excel export [tested: not passed]", "- Excel export [tested: in progress]", "- Excel export [tested: n/a]", "- Excel export [tested: never]", "- Excel export [tested: -]",
    "- Reads PDF [tested: a]. Excel export next year.", "| Feature | Proof | Planned |\n|---|---|---|\n| Excel export | [tested: a] | x |", "<!-- - Excel export [tested: a] -->"])
def test_3_no_planned_or_failed_feature_counts_as_proven(line):
    assert not [c for c in parse(HEAD + "## Features\n" + line, "d")["claims"] if "Excel" in c["text"] and c["status"] == "supported"]
def test_3_mixed_heading_and_label_end():
    assert off("## Features / Roadmap\n- Excel [tested: a]\n", "Excel") == "not_available"
    d = "## Features\nComing soon:\n- App [tested: a]\n\nAvailable now:\n- Excel [tested: b]\n- Next to:\n  - PDF [tested: c]\n"; assert (off(d, "App"), off(d, "Excel"), off(d, "PDF")) == ("not_available", "supported", "supported")
def test_3_approver_can_see_the_proof():
    p = parse(HEAD + "## Languages\nDeutsch\n", "d"); m = compose.compose(p, "P", "Acme", dict(name="S", postal_address="x"), "de"); assert m["claims"][0]["evidence"] == "3 firms" and "3 firms" not in m["body"]

def test_5_hostile_documents_are_fast():
    t = time.process_time()
    for d in ("## a" + " " * 4900 + "b\n", "[tested:" * 600 + "\n", "x" * 4900 + "\n", "**" * 2400 + "\n", "a: " * 1600 + "\n", "- " + "Not. " * 900 + "\n", "-----BEGIN PRIVATE KEY-----\n", "eyJ" * 1600 + "\n", "a:b" * 1600 + "\n", "a_key" * 900 + "\n"): parse(HEAD + "## Requirements\n" + d * (190_000 // len(d)), "d")
    assert time.process_time() - t < 12 and "error" in parse("x" * 5001, "d") and parse("## Requirements\nstaff >= " + "9" * 400, "d")["minimums"] == {}

def test_6_secrets():
    for x in ('{"password": "hunter2synthetic"}', "Passwort: hunter2synthetic", "şifre = hunter2synthetic", "sk_live_hunter2synthetic", "-----BEGIN PRIVATE KEY-----\nhunter2synthetic\n-----END PRIVATE KEY-----", "access token: hunter2synthetic"): assert "hunter2synthetic" not in redact(f"a {x} b"), x
    assert redact("Password reset by e-mail, token based") == "Password reset by e-mail, token based"

def test_4_restore_keeps_the_corrected_country(db, dbname, ws, tmp_path):
    with db.scope(ws) as c: k = contacts.import_contact(c, ws, "k@example.invalid", "X", "US", "corporate", mailbox_verified=True)["id"]
    f, _ = backup.create(dbname, tmp_path); t = target()
    with db.scope(ws) as c: contacts.import_contact(c, ws, "k@example.invalid", "X", "CH", "individual"); replies.release(c, ws, k, "CH", "individual")
    try:
        backup.restore(f, t, dbname)
        with psycopg.connect(**params("cme_owner", t)) as c: assert c.execute("SELECT jurisdiction j, recipient_type r, needs_person n FROM contacts WHERE id=%s", (k,)).fetchone() == dict(j="CH", r="individual", n=None)
    finally: drop(t)

def test_low_conflict_does_not_hide_the_reply(db, ws):
    with db.scope(ws) as c:
        k = contacts.import_contact(c, ws, "k@example.invalid", "X", "US", "corporate", mailbox_verified=True)["id"]; c.execute("UPDATE contacts SET needs_person='ambiguous' WHERE id=%s", (k,))
        for _ in range(2): contacts.import_contact(c, ws, "k@example.invalid", "X", "CH", "corporate")
        assert c.execute("SELECT needs_person n FROM contacts").fetchone()["n"] == "data_conflict+ambiguous"

def test_low_export_lists_every_source_record(db, ws):
    s = sources.load()
    with db.scope(ws) as c: adapters.store(c, ws, s["ted"], [adapters.Record(source_id="ted", source_record_id=i, name="Synthetic", country="DE", kind="tender", title="t", locator=i) for i in "123"], dt.datetime.now(dt.timezone.utc), "synthetic"); assert export.companies(c, s)["companies"][0]["locators"] == ["1", "2", "3"]

DOC = "Synthetic Tool\n\nWo wir stehen\n\nready\n\n**Das Gerät im Alltag**\n- Reads PDF [tested: 3 firms]\n\nWarum es sich lohnt\n- Saves time [evidence: study]\n\nPassend ab: staff >= 5\n"
MAP = {"Wo wir stehen": "status", "Das Gerät im Alltag": "features", "Warum es sich lohnt": "benefits", "Passend ab": "requirements"}
def test_headings_assigned_by_the_user():
    a = parse(DOC, "d"); assert set(MAP) <= {h["heading"] for h in a["headings"]} and a["claims"] == []
    b = parse(DOC, "d", MAP); assert b["maturity"] == "ready" and b["minimums"] == dict(staff=5) and [(c["section"], c["status"]) for c in b["claims"]][:3] == [("status", "stated_only"), ("features", "supported"), ("benefits", "supported")]
    assert not any(c["section"] == "features" for c in parse(DOC, "d", MAP | {"Das Gerät im Alltag": "ignore"})["claims"])

def test_assignment_over_the_api(svc, dbname):
    a, low, other = client(svc, dbname, ("read", "write", "approve")), client(svc, dbname, ("read", "write", "live_read")), client(svc, dbname, ("read", "write", "approve"), "other-ws-" + uuid.uuid4().hex[:6])
    pid = a.post("/v1/products", json=dict(name=uuid.uuid4().hex, document=DOC, data_mode="synthetic")).json()["product_id"]; u = f"/v1/products/{pid}/headings"
    h = a.get(u).json(); assert h["version"] == 1 and "Wo wir stehen" in {x["heading"] for x in h["headings"]}
    b = dict(version=1, sections=MAP); assert low.post(u, json=b).status_code == 403 and other.get(u).status_code == other.post(u, json=b).status_code == 404 and a.post(u, json=dict(version=1, sections={"x": "nonsense"})).status_code == 422
    assert a.post(u, json=b).json() == dict(version=2) and a.post(u, json=b).status_code == 409
    assert {c["status"] for c in a.get(u).json()["claims"] if c["section"] == "features"} == {"supported"}
    n = a.post("/v1/products", json=dict(name=next(p["name"] for p in a.get("/v1/overview").json()["products"] if p["id"] == pid), document=DOC + "\n- more", data_mode="synthetic")).json(); assert n["version"] == 3 and {x["by"] for x in a.get(u).json()["headings"]} >= {"user"}
