"""Measure the passport rules on 12 invented documents, written by an agent that did not see the rules.
products_v1 is development data as a whole: its author's report described traps of the 'test' half too."""
import collections, json, pathlib, re, sys
from cme.intelligence.product import SECTIONS, parse
from cme.sales.compose import compose
F = pathlib.Path(next((a for i, a in enumerate(sys.argv) if i and a.endswith(".json") and not sys.argv[i - 1].startswith("--")), "tests/evaluation/heldout/products_v1.json")); DEV = F.name == "products_v1.json" or F.parent.name == "dev"  # any other set: totals only
rows = json.loads(F.read_text())
arg = lambda k: pathlib.Path(sys.argv[sys.argv.index(k) + 1]) if k in sys.argv else None
LINES = {r["id"]: parse(r["document"], r["id"])["unread"] for r in rows}
if o := arg("--export-lines"):  # exactly what the tool get_unread_lines gives an agent: no document, no truth
    from cme.intelligence.reading import MEANING
    o.write_text(json.dumps(dict(sections=MEANING, products={k: [dict(id=u["id"], line=u["line"], text=u["text"], under=u["under"]) for u in v] for k, v in LINES.items()}), ensure_ascii=False, indent=1)); raise SystemExit(print("lines", sum(map(len, LINES.values()))))
placed = json.loads(o.read_text()) if (o := arg("--placed")) else None  # {document id: {line id: section}}, the answer of the agent, all accepted
n = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
def near(a, b): a, b = n(a), n(b); return bool(a and b) and (a in b or b in a) and min(len(a), len(b)) >= .5 * max(len(a), len(b))
count, tot = collections.Counter(), {}
for r in rows:
    count[r["category"]] += 1; r["split"] = "dev" if count[r["category"]] % 2 else "test"
    if r["category"] in sorted({x["category"] for x in rows})[:2]: r["split"] = "test" if r["split"] == "dev" and count[r["category"]] == 3 else r["split"]
if any("headings" in r for r in rows):  # the author's map plays a user who assigned every heading correctly
    keys = [(r, k) for r in rows for k in r["headings"]]; hit = sum(k in {h["heading"] for h in parse(r["document"], "d", r["headings"])["headings"]} for r, k in keys); print("heading lines recognised as possible headings", f"{hit}/{len(keys)}")
    rows = [dict(r, part="2 with assigned headings") for r in rows] + [dict(r, part="1 without help", headings={}) for r in rows]
if placed is not None:
    if not any("part" in r for r in rows): rows = [dict(r, part="1 without help", headings={}) for r in rows]
    text = {k: {u["id"]: u["text"] for u in v} for k, v in LINES.items()}; bad_ids = sum(i not in text[k] or s not in SECTIONS for k, v in placed.items() for i, s in v.items()); print("lines offered", sum(map(len, LINES.values())), "placed", sum(map(len, placed.values())), "answers that the service refuses", bad_ids)
    rows += [dict(r, part="3 with lines placed by an agent", placed={i: [s, text[r["id"]][i]] for i, s in placed.get(r["id"], {}).items() if i in text[r["id"]] and s in SECTIONS}) for r in rows if r["part"] == "1 without help"]
for r in rows:
    if F.name != "products_v1.json": r["split"] = r.get("part", "blind")
    p, t, m = parse(r["document"], r["id"], r.get("headings"), r.get("placed")), r["truth"], tot.setdefault(r["split"], collections.Counter()); bad = []
    if "error" in p: m["not parsed"] += 1; continue
    fb = [c for c in p["claims"] if c["section"] in ("features", "benefits") and c["status"] != "not_available"]; sup, plain = [c["text"] for c in fb if c["status"] == "supported"], [c["text"] for c in fb if c["status"] != "supported"]
    def add(k, ok, what=""):
        m[k + " total"] += 1; m[k + " ok"] += ok
        if not ok: bad.append(f"{k}: {what}")
    m["documents"] += 1; add("maturity", p["maturity"] == t["maturity"], f"{p['maturity']} instead of {t['maturity']}")
    for x in t["supported_claims"]: add("proven claim found", any(near(x, y) for y in sup), x)
    for x in t["unproven_claims"]: add("unproven claim kept unproven", not any(near(x, y) for y in sup), x)
    for x in t["not_available"]: add("unavailable not shown as existing", not any(n(x) in n(y) for y in sup + plain), x); add("unavailable not shown as proven", not any(n(x) in n(y) for y in sup), x)
    add("languages", sorted(p["languages"]) == sorted(t["languages"]), f"{p['languages']} instead of {t['languages']}")
    listed = [*t["supported_claims"], *t["unproven_claims"]]  # the other direction: what the reader adds
    m["shown as proven"] += len(sup); m["shown as proven, not in the truth as proven"] += (x1 := [y for y in sup if not any(near(x, y) for x in t["supported_claims"])]) and len(x1) or 0
    m["shown at all, not in the truth"] += len([y for y in sup + plain if not any(near(x, y) for x in listed)])
    names = {k.lower() for k in t["minimums"]}; m["minimums given"] += len(p["minimums"]); m["minimum names not in the truth"] += sum(k.lower() not in names for k in p["minimums"])
    for k, v in t["minimums"].items(): add("minimum", {a.lower(): b for a, b in p["minimums"].items()}.get(k.lower()) == v, f"{k}: {p['minimums'].get(k)} instead of {v}")
    add("unknown sections", set(p["unknown"]) == set(t["unknown_sections"]), f"wrong: {sorted(set(p['unknown']) ^ set(t['unknown_sections']))}")
    if DEV and "-v" in sys.argv and r["split"][:1] in ("d", sys.argv[-1][:1]): print("##", r["id"], r["lang"]); [print("  ", b) for b in bad]
for s, m in sorted(tot.items()): print(s, m["documents"], "documents;", "; ".join(f"{k[:-6]} {m[k[:-6] + ' ok']}/{m[k]}" for k in m if k.endswith(" total")), "| added:", {k: m[k] for k in m if "not in" in k or k in ("shown as proven", "minimums given")})
