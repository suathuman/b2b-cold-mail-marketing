"""Company matching on invented record pairs, labelled by an agent that did not see the rules. Totals only.
Two things are measured: the rule entity.match, and what storing both records does to the company table (the real behaviour)."""
import collections, json, pathlib, sys
from cme.discovery.entity import match
rows = json.loads(pathlib.Path(sys.argv[1]).read_text()); t = collections.defaultdict(collections.Counter)
def stored_as_one(a, b):
    """The same rule as adapters.store: same country and official number, or both without a number and exactly the same name."""
    if a["country"] != b["country"]: return False
    return a["registry_id"] == b["registry_id"] if a.get("registry_id") and b.get("registry_id") else not a.get("registry_id") and not b.get("registry_id") and a["name"] == b["name"]
for r in rows:
    a, b = ({k: v for k, v in x.items() if v is not None} for x in (r["a"], r["b"]))
    t["rule, all " + r["label"]][match(a, b)] += 1
    if r["decidable"]: t["rule, decidable " + r["label"]][match(a, b)] += 1
    t["store, " + r["label"]]["one company" if stored_as_one(a, b) else "two companies"] += 1
for k, c in sorted(t.items()): print(k, sum(c.values()), dict(c))
print("false merges of the rule:", sum(match(r["a"], r["b"]) == "merge" for r in rows if r["label"] != "same"), "| false merges when storing:", sum(stored_as_one(r["a"], r["b"]) for r in rows if r["label"] != "same"))
