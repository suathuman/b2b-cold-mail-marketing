"""What stands in the way of this product, for the people who build it: reasons a person recorded after an answer or a talk, and requirements that the found companies do not meet.
Counts companies, never messages. Test data and real data stay apart. It only reports: no passport, rule or threshold changes by it, and the effort of a change is not known here."""
import re
from ..core import events
from ..errors import CmeError
from ..evolution.diagnose import MIN_N, SHARE
from .languages import CODE, code

REASONS = ("price", "existing_solution", "integration", "security", "timing", "value", "missing_feature", "authority")
NAME = re.compile(r"[\w-]{1,40}( [\w-]{1,40}){0,2}")  # a requirement as a name; a sentence from a document or a person does not go to an agent
MODE = "CASE WHEN k.data_mode='live' AND v.data_mode<>'synthetic' THEN 'live' ELSE 'synthetic' END"
FROM = "opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version"
ONE = "coalesce(k.merged_into,k.id)"

def add(c, ws, opportunity_id, reason, note=""):
    """Only a person records it. The note is for the page alone and never leaves through the bridge."""
    if "@" in note or re.search(r"\d(?:[\s/().-]?\d){6}", note): raise CmeError("invalid_schema", "no address or telephone number in the note")
    o = c.execute(f"SELECT p.current_version v, {MODE} mode FROM {FROM} WHERE o.id=%s", (opportunity_id,)).fetchone()
    if not o: raise CmeError("not_found", "opportunity")
    r = c.execute("INSERT INTO objections(workspace_id,opportunity_id,product_version,reason,note,data_mode) VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id", (ws, opportunity_id, o["v"], reason, note.strip(), o["mode"])).fetchone()
    if r: events.audit(c, ws, "user", "objection.add", "allow", [reason], opportunity_id)
    return r and r["id"]

def end(c, ws, objection_id):
    """Entered by mistake. The row stays and is not counted any more."""
    if not c.execute("UPDATE objections SET ended_at=now() WHERE id=%s AND ended_at IS NULL", (objection_id,)).rowcount: raise CmeError("not_found", "objection")
    events.audit(c, ws, "user", "objection.end", "allow", ref=objection_id)

def decide(c, ws, product_id, key, decision, mode):
    p = c.execute("SELECT current_version v FROM products WHERE id=%s", (product_id,)).fetchone()
    if not p: raise CmeError("not_found", "product")
    if (key, mode) not in {(i["key"], i["mode"]) for i in show(c, product_id)["items"]}: raise CmeError("not_found", "feedback")
    c.execute("INSERT INTO feedback_decisions(workspace_id,product_id,key,decision,product_version,data_mode) VALUES (%s,%s,%s,%s,%s,%s)", (ws, product_id, key, decision, p["v"], mode)); events.audit(c, ws, "user", "feedback.decide", decision, [key, mode], product_id)

def _count(rows, field, name):
    """Companies for each name; several spellings, or several unknown texts, of one company count once."""
    out = {}
    for r in rows: out.setdefault(name(r[field]), set()).update(r["ids"])
    return {k: len(v) for k, v in out.items()}

def show(c, product_id):
    p = c.execute("SELECT name, current_version v FROM products WHERE id=%s", (product_id,)).fetchone(); q = lambda s: c.execute(s, dict(p=product_id)).fetchall()
    if not p: raise CmeError("not_found", "product")
    of = {r["mode"]: r["n"] for r in q(f"SELECT {MODE} mode, count(DISTINCT {ONE}) n FROM {FROM} WHERE o.product_id=%(p)s GROUP BY 1")}
    said = {r["mode"]: r["n"] for r in q(f"SELECT b.data_mode mode, count(DISTINCT {ONE}) n FROM {FROM} JOIN objections b ON b.opportunity_id=o.id AND b.ended_at IS NULL WHERE o.product_id=%(p)s GROUP BY 1")}
    items = [dict(r, key="objection:" + r.pop("reason"), of=said[r["mode"]]) for r in q(f"SELECT b.data_mode mode, b.reason, count(DISTINCT {ONE}) companies, min(b.created_at) first_heard, max(b.created_at) last_heard, array_agg(DISTINCT b.product_version ORDER BY b.product_version) versions FROM {FROM} JOIN objections b ON b.opportunity_id=o.id AND b.ended_at IS NULL WHERE o.product_id=%(p)s GROUP BY 1,2")]
    unmet = q(f"SELECT {MODE} mode, reason, array_agg(DISTINCT {ONE}) ids FROM {FROM}, jsonb_array_elements_text(o.profile->'reasons') reason WHERE o.product_id=%(p)s AND o.decision='not_fit' AND k.merged_into IS NULL GROUP BY 1,2")
    items += [dict(key="not_fit:" + w, mode=x, companies=n, of=of[x]) for x in of for w, n in _count([r for r in unmet if r["mode"] == x], "reason", lambda w: w if NAME.fullmatch(w) else "OTHER").items()]
    lost = q(f"SELECT d.data_mode mode, b.reason, d.currency, sum(d.value_minor)::bigint value_minor, count(*) deals FROM {FROM} JOIN deals d ON d.opportunity_id=o.id AND (d.stage='lost' OR d.churned_at IS NOT NULL) AND d.value_minor IS NOT NULL JOIN (SELECT DISTINCT opportunity_id, reason FROM objections WHERE ended_at IS NULL) b ON b.opportunity_id=o.id WHERE o.product_id=%(p)s GROUP BY 1,2,3 ORDER BY 3")
    spoken = q(f"SELECT {MODE} mode, l language, array_agg(DISTINCT {ONE}) ids FROM {FROM}, LATERAL jsonb_array_elements_text(CASE WHEN jsonb_typeof(k.attributes->'languages')='array' THEN k.attributes->'languages' WHEN k.attributes ? 'language' THEN jsonb_build_array(k.attributes->>'language') ELSE '[]' END) l WHERE o.product_id=%(p)s AND o.decision='not_fit' AND o.profile->'reasons' ? 'LANGUAGE' AND k.merged_into IS NULL GROUP BY 1,2")
    last = {(r["key"], r["data_mode"]): r for r in q("SELECT DISTINCT ON (key, data_mode) key, data_mode, decision, product_version, created_at FROM feedback_decisions WHERE product_id=%(p)s ORDER BY key, data_mode, id DESC")}
    for i in items:
        kind, what = i["key"].split(":", 1); d = last.get((i["key"], i["mode"])); i["pattern"] = i["companies"] >= MIN_N and i["companies"] / i["of"] >= SHARE
        if kind == "objection": i["lost_value"] = [dict(currency=x["currency"], value_minor=x["value_minor"], deals=x["deals"]) for x in lost if (x["mode"], x["reason"]) == (i["mode"], what)]
        elif what == "LANGUAGE": i["languages"] = sorted((dict(language=l, companies=n) for l, n in _count([x for x in spoken if x["mode"] == i["mode"]], "language", lambda l: code(l) if code(l) in CODE.values() else "other").items()), key=lambda x: (-x["companies"], x["language"] == "other", x["language"]))[:5]
        again = d and d["decision"] == "done" and (i["last_heard"] > d["created_at"] if kind == "objection" else p["v"] > d["product_version"])
        i["status"] = "heard_again" if again else d["decision"] if d else "open"
    items.sort(key=lambda i: (i["mode"] != "live", i["status"] in ("done", "dismissed"), not i["pattern"], -i["companies"], i["key"]))
    return dict(product=p["name"], version=p["v"], items=items, companies_assessed=of, limits=f"Counts only companies these searches found, not the market. pattern: at least {MIN_N} companies and {round(SHARE * 100)} percent. A deal with two reasons stands under both, so values must not be added. The effort of a change is not known.")

def notes(c, product_id):
    """For the page only."""
    return c.execute(f"SELECT b.id, b.reason, b.note, b.product_version, b.created_at, k.name company, b.data_mode mode FROM {FROM} JOIN objections b ON b.opportunity_id=o.id AND b.ended_at IS NULL WHERE o.product_id=%s ORDER BY b.created_at DESC LIMIT 200", (product_id,)).fetchall()
