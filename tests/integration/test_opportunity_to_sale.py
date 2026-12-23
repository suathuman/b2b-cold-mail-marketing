"""Found company -> facts from a person -> qualified -> sandbox message -> approval. Real service, synthetic data."""
import uuid
import psycopg, pytest
from psycopg.types.json import Jsonb
from cme.db import params
from service import client, product
from test_sales_loop import approve, op, row, start, svc, until

@pytest.fixture
def a(svc, dbname): return client(svc, dbname, ("read", "write", "approve"))
def opp(a, dbname, pid, mode="synthetic", country="US", name="Acme Freight", signal=True):
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        ws = c.execute("SELECT workspace_id w FROM products WHERE id=%s", (pid,)).fetchone()["w"]
        k = c.execute("INSERT INTO companies(workspace_id,country,name,data_mode) VALUES (%s,%s,%s,%s) RETURNING id", (ws, country, name, mode)).fetchone()["id"]
        return str(c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'research_demand',%s) RETURNING id", (ws, pid, k, Jsonb(dict(reasons=["DEMAND_UNKNOWN"])))).fetchone()["id"])
def fact(a, o, **k): return a.post(f"/v1/opportunities/{o}/facts", json=dict(source="phone call, synthetic") | k)
SENDER = dict(name="Sam Synthetic", email="sam@sender.invalid", postal_address="Example St 1", country="US")

def test_from_found_company_to_confirmed_sandbox_message(a, dbname):
    pid = product(a); o = opp(a, dbname, pid)
    r = start(a, pid, opportunity_id=o).json(); from service import wait; w = wait(a, r["goal_id"]); assert w["status"] == "blocked" and a.get("/v1/operations").json()["operations"] == []  # not qualified yet
    assert fact(a, o, need="They told us that invoices take two days a week").json() == dict(decision="research_company", reasons=["INVOICES_PER_MONTH", "LANGUAGE"])
    assert fact(a, o, facts=dict(invoices_per_month=800, language="English")).json() == dict(decision="qualified_candidate", reasons=[])
    x = row(a, op(a, start(a, pid, opportunity_id=o))["operation_id"]); approve(a, x); until(a, x["id"], "confirmed")
    i = a.get("/v1/opportunities?decision=qualified_candidate").json()["opportunities"][0]; assert i["need"]["source"] == "phone call, synthetic" and i["facts"] == dict(invoices_per_month=800, languages=["en"])

def test_facts_decide_against_the_company_too(a, dbname):
    pid = product(a); o = opp(a, dbname, pid); assert fact(a, o, facts=dict(invoices_per_month=5), need="They want it").json() == dict(decision="not_fit", reasons=["INVOICES_PER_MONTH"])

def test_who_and_what_is_accepted(a, svc, dbname):
    pid = product(a); o = opp(a, dbname, pid); u = f"/v1/opportunities/{o}/facts"
    other = client(svc, dbname, ("read", "write", "approve")); assert other.post(u, json=dict(source="x", facts=dict(industry="x"))).status_code == 404 and other.post(f"/v1/opportunities/{o}/preview", json=dict(sender=SENDER)).status_code == 404
    assert client(svc, dbname, ("read", "write")).post(u, json=dict(source="x", need="They want it")).status_code == 403
    for bad in (dict(facts=dict(sensitive_review_ref="x")), dict(facts=dict(invoices_per_month="many")), dict(facts=dict(language=5)), dict(), dict(facts=dict(invoices_per_month=-1))): assert fact(a, o, **bad).status_code == 422, bad

def test_real_company_gets_a_preview_and_never_a_message(a, dbname):
    pid = product(a); o = opp(a, dbname, pid, mode="live", country="DE", name="Synthetic Stadtwerke"); assert fact(a, o, need="They want it", facts=dict(invoices_per_month=800, language="Deutsch")).json()["decision"] == "qualified_candidate"
    p = a.post(f"/v1/opportunities/{o}/preview", json=dict(sender=SENDER, language="de")).json(); assert "Synthetic Stadtwerke" in p["message"]["body"] and p["quality"] == dict(status="revise", reasons=["CLAIMS_IN_OTHER_LANGUAGE"]) and p["country_rule"]["decision"] == "deny" and "RECIPIENT_DE_CONSENT_REQUIRED" in p["country_rule"]["reasons"] and not p["sent"]
    from service import wait; w = wait(a, start(a, pid, "DE", opportunity_id=o).json()["goal_id"]); assert w["status"] == "blocked"
    with psycopg.connect(**params("cme_owner", dbname)) as c: assert c.execute("SELECT count(*) n FROM messages WHERE product_id=%s", (pid,)).fetchone()["n"] == 0

def test_recipient_must_be_that_company(a, dbname):
    from service import wait
    pid = product(a); o = opp(a, dbname, pid, name="Other Freight"); fact(a, o, need="They want it", facts=dict(invoices_per_month=800, language="en")); assert wait(a, start(a, pid, opportunity_id=o).json()["goal_id"])["status"] == "blocked"

def test_economic_hold_survives_new_facts(a, dbname):
    pid = product(a); o = opp(a, dbname, pid)
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE opportunities SET profile=%s WHERE id=%s", (Jsonb(dict(reasons=["X"], economics=dict(decision="hold", reasons=["NEGATIVE_MARGIN"]))), o))
    assert fact(a, o, need="They want it", facts=dict(invoices_per_month=800, language="en")).json() == dict(decision="hold", reasons=["NEGATIVE_MARGIN"])

def ready(a, dbname, **k):
    pid = product(a); o = opp(a, dbname, pid, **k); assert fact(a, o, need="They want it", facts=dict(invoices_per_month=800, language="en")).json()["decision"] == "qualified_candidate"; return pid, o

def test_new_fact_stops_a_prepared_message(a, dbname):
    pid, o = ready(a, dbname); x = row(a, op(a, start(a, pid, opportunity_id=o))["operation_id"]); assert x["state"] == "prepared"
    assert fact(a, o, facts=dict(invoices_per_month=1)).json()["decision"] == "not_fit" and row(a, x["id"])["state"] == "cancelled" and approve(a, x).status_code == 409

@pytest.mark.parametrize("change", ["UPDATE opportunities SET decision='not_fit' WHERE id=%s RETURNING workspace_id w", "UPDATE opportunities SET need=jsonb_set(need,'{at}','\"2020-01-01\"') WHERE id=%s RETURNING workspace_id w",
    "INSERT INTO capacity(workspace_id,name,total) SELECT workspace_id,'delivery',0 FROM opportunities WHERE id=%s RETURNING workspace_id w"])
def test_gate_reads_the_decision_again(a, dbname, change):
    """The gate before the dispatch looks itself, not only the approval button: at the stored decision, the age of the need and the capacity."""
    from cme.core import operations, tasks
    from cme.db import Database
    pid, o = ready(a, dbname); x = row(a, op(a, start(a, pid, opportunity_id=o))["operation_id"]); d = Database(dbname, 1)
    with psycopg.connect(**params("cme_owner", dbname)) as c: ws = c.execute(change, (o,)).fetchone()["w"]
    with d.scope(ws) as c: operations.approve(c, ws, x["id"], x["content_hash"]); tasks.enqueue(c, ws, "operation.execute", dict(operation_id=x["id"]), "direct")
    d.close(); assert until(a, x["id"], "denied")

def test_approval_checks_need_age_and_capacity_again(a, dbname):
    for change in ("UPDATE opportunities SET need=jsonb_set(need,'{at}','\"2020-01-01\"') WHERE id=%s", "INSERT INTO capacity(workspace_id,name,total) SELECT workspace_id,'delivery',0 FROM opportunities WHERE id=%s"):
        pid, o = ready(a, dbname); x = row(a, op(a, start(a, pid, opportunity_id=o))["operation_id"])
        with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute(change, (o,))
        assert approve(a, x).status_code == 409 and row(a, x["id"])["state"] == "cancelled"

def test_changed_product_decides_again(a, dbname):
    from service import DOC, wait
    pid, o = ready(a, dbname); a.post("/v1/products", json=dict(name="Synthetic", document=DOC.replace(">= 100", ">= 5000"), data_mode="synthetic"))
    assert wait(a, start(a, pid, opportunity_id=o).json()["goal_id"])["status"] == "blocked" and a.post("/v1/deals", json=dict(opportunity_id=o, currency="CHF")).status_code == 422

def test_old_stored_passport_is_not_trusted(a, dbname):
    from service import DOC
    pid = product(a, DOC.replace("- Exports CSV", "- Phone app (planned) [tested: x]"))
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("UPDATE product_versions SET passport=%s WHERE product_id=%s", (Jsonb(dict(languages=["en"], claims=[dict(id="L5", section="features", text="Phone app", status="supported", evidence="x")])), pid))
    x = row(a, op(a, start(a, pid))["operation_id"]); assert "Phone app" not in x["body"] and "Reads invoices" in x["body"]

def test_user_facts_do_not_block_the_export(a, dbname):
    pid, o = ready(a, dbname, mode="live")
    with psycopg.connect(**params("cme_owner", dbname)) as c: c.execute("INSERT INTO evidence(workspace_id,entity,field,value,claim_type,verification_status,source_id,source_policy_version,source_locator,independence_group,data_mode,usage_scope,observed_at,adapter_version) SELECT workspace_id,company_id,'identity','1','observation','verified','ted','2026-12-21','https://x','ted','live','{x}',now(),'1' FROM opportunities WHERE id=%s", (o,))
    e = a.get("/v1/export/companies").json(); assert e["withheld_by_source_rights"] == 0 and e["companies"][0]["locators"] == ["https://x"]

def test_german_requirement_name_can_be_filled(a, dbname):
    from service import DOC
    pid = product(a, DOC.replace("invoices_per_month", "Mitarbeiter")); o = opp(a, dbname, pid)
    assert fact(a, o, need="They want it", facts=dict(Mitarbeiter=800, language="en")).json()["decision"] == "qualified_candidate"

def test_requirement_cannot_take_the_name_of_company_data(a):
    from service import DOC
    for n in ("sensitive_review_ref", "Integration", "languages", "status"):
        r = a.post("/v1/products", json=dict(name="R", document=DOC.replace("invoices_per_month", n), data_mode="synthetic")); assert r.status_code == 422, n

def test_stated_language_is_added_not_replaced(a, dbname):
    pid = product(a); o = opp(a, dbname, pid); fact(a, o, facts=dict(language="en")); fact(a, o, facts=dict(language="pl"))
    with psycopg.connect(**params("cme_owner", dbname)) as c: assert c.execute("SELECT k.attributes->'languages' l FROM companies k JOIN opportunities o ON o.company_id=k.id WHERE o.id=%s", (o,)).fetchone()["l"] == ["en", "pl"]

def test_redaction_leaves_ordinary_words_and_a_redacted_claim_is_never_proven():
    from cme.intelligence.product import parse, redact
    assert redact("Supports bearer authentication") == "Supports bearer authentication" and "abc" not in redact("Bearer abc123def456") and "[REDACTED]" in redact("Bearer aBcdefghiJ")
    c = parse("# Features\n- api_key: rotation reminders [tested: a]\n", "d")["claims"][0]; assert c["status"] == "stated_only"

def test_register_number_belongs_to_its_register():
    from cme.discovery.entity import match, register_id
    assert register_id("DE", "HRB 1234", "RA1") != register_id("DE", "HRB 1234", "RA2") and register_id("DE", "HRB 1234", None) is register_id("DE", "HRB 1234", "RA888888") is None
    x = lambda n: dict(country="DE", registry_id="HRB 1234", name=n); assert match(x("Alpha GmbH"), x("Berta Bau GmbH")) == "review" and match(x("Alpha GmbH"), x("Alpha")) == "merge"

def test_sensitive_sector_is_seen_in_the_name(a, dbname):
    pid = product(a); good = dict(need="They want it", facts=dict(invoices_per_month=800, language="en"))
    for n in ("Asklepios Klinik Synthetic GmbH", "Techniker Krankenkasse Synthetic", "Hôpital Synthetic", "Synthetic Sigorta AŞ", "Kanzlei Synthetic"):
        o = opp(a, dbname, pid, name=n); r = fact(a, o, **good).json(); assert r == dict(decision="sensitive_review", reasons=["SENSITIVE_SECTOR_BY_NAME"]), n
    assert fact(a, o, facts=dict(industry="software")).json()["decision"] == "qualified_candidate" and fact(a, opp(a, dbname, pid, name="Klinker Bau Synthetic"), **good).json()["decision"] == "qualified_candidate"

def test_requirement_name_in_another_case(a, dbname):
    from service import DOC
    o = opp(a, dbname, product(a, DOC.replace("invoices_per_month", "Mitarbeiter"))); assert fact(a, o, need="They want it", facts=dict(mitarbeiter=800, LANGUAGE="en")).json()["decision"] == "qualified_candidate"
