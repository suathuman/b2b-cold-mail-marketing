"""A gap of one product must not disappear behind the numbers of another, and test data must not hide real data. Synthetic only."""
import json, uuid
import pytest
from cme.evolution import diagnose
from test_sales_loop import svc
def product(owner, ws, n, reasons, mode="synthetic"):
    p = owner.execute("INSERT INTO products(workspace_id,name) VALUES (%s,%s) RETURNING id", (ws, "P" + uuid.uuid4().hex[:6])).fetchone()["id"]; owner.execute("INSERT INTO product_versions(product_id,workspace_id,version,source_text,source_label) VALUES (%s,%s,1,'x','x')", (p, ws))
    for i in range(n):
        k = owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) VALUES (%s,'DE',%s,%s) RETURNING id", (ws, uuid.uuid4().hex, mode)).fetchone()["id"]
        owner.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile) VALUES (%s,%s,%s,'x',%s)", (ws, p, k, json.dumps(dict(reasons=reasons))))
    return p
def found(db, ws):
    with db.scope(ws) as c: return diagnose.measure(c)
def test_a_small_product_is_not_hidden_by_a_large_one(db, owner, ws):
    product(owner, ws, 50, []); b = product(owner, ws, 12, ["INDUSTRY"]); m = found(db, ws)["blocker:INDUSTRY"][0]; assert [(g["product_id"], g["affected"], g["of"]) for g in m["groups"]] == [(str(b), 12, 12)]
def test_test_data_does_not_hide_real_data(db, owner, ws):
    p = product(owner, ws, 50, []); q = product(owner, ws, 12, ["INDUSTRY"], "live"); owner.execute("UPDATE opportunities SET product_id=%s WHERE product_id=%s", (p, q)); assert [g["data_mode"] for g in found(db, ws)["blocker:INDUSTRY"][0]["groups"]] == ["live"]
def test_two_products_together_make_no_pattern(db, owner, ws): product(owner, ws, 6, ["INDUSTRY"]); product(owner, ws, 6, ["INDUSTRY"]); assert "blocker:INDUSTRY" not in found(db, ws)
def test_lost_deals_are_counted_by_product(db, owner, ws):
    for n, why in ((30, "other"), (10, "price")):
        p = product(owner, ws, n, []); owner.execute("INSERT INTO deals(workspace_id,name,stage,reason,opportunity_id) SELECT workspace_id,'d','lost',%s,id FROM opportunities WHERE product_id=%s", (why, p))
    assert {"lost:price", "lost:other"} <= set(found(db, ws))
