"""Company matching on REAL public GLEIF records (read-only, nothing stored, totals only).
Same company: legal name against another name that GLEIF lists for the same LEI. Different: every pair of two LEIs in one country.
Official numbers are left out on purpose, so only the name rule is measured. Two LEIs can still belong to one group."""
import collections, itertools, json, sys
from concurrent.futures import ThreadPoolExecutor
from cme.discovery.adapters import Gleif
from cme.discovery.entity import match
from cme.guardian import egress
PAGES = int(sys.argv[1]) if len(sys.argv) > 1 else 4
def page(x):
    cc, n = x; m, u, b = Gleif().request(dict(country=cc, limit=50))
    return cc, json.loads(egress.fetch(m, u + f"&page[number]={n}", ["api.gleif.org"], json=b))["data"]
with ThreadPoolExecutor(3) as ex: got = list(ex.map(page, [(cc, n) for cc in ("DE", "CH", "AT", "FR", "IT", "TR") for n in range(1, PAGES + 1)]))
by, same, diff = collections.defaultdict(dict), collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for cc, rows in got:
    for r in rows: by[cc][r["id"]] = r["attributes"]["entity"]
rec = lambda cc, n: dict(country=cc, registry_id=None, name=n)
for cc, es in by.items():
    for e in es.values():
        for o in (e.get("otherNames") or []) + (e.get("transliteratedOtherNames") or []):
            if o["name"] != e["legalName"]["name"]: same[o["type"]][match(rec(cc, e["legalName"]["name"]), rec(cc, o["name"]))] += 1
    for a, b in itertools.combinations(es.values(), 2): diff[cc][match(rec(cc, a["legalName"]["name"]), rec(cc, b["legalName"]["name"]))] += 1
print("companies", {k: len(v) for k, v in by.items()})
for k, c in sorted(same.items()): print("same company,", k, dict(c))
for k, c in sorted(diff.items()): print("different LEI,", k, dict(c))
