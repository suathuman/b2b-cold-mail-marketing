"""Two records, one company? The rule only suggests. A person decides, nothing is deleted, and the decision can be undone."""
from bisect import bisect_right
from collections import defaultdict
from itertools import combinations
from time import process_time
from psycopg.types.json import Jsonb
from ..core import events
from ..db import EFFECT_LOCK
from ..errors import CmeError
from .entity import match, norm_name, same_domain, same_number
PER_COUNTRY = 3000  # the newest ones
# Limits of the work for one country. Without them 3000 records of one portal address are 4.5 million pairs and fill the memory.
SECONDS = 3.0  # of computing for judging pairs, for the whole list of one call
PAIRS, PER_KEY, LOOKS, WHOLE = 200_000, 20_000, 1_250_000, 500  # pairs judged in all and for one shared key; spellings held against each other; the newest that are always compared pair by pair

def candidates(rows, until=None):
    """([(a, b, rule)], cut) for the records of one country. cut False: exactly what match() says about every pair, without asking it about every pair; each key can only name too many pairs, never too few.
    cut True: a limit was reached and pairs may be missing. If it was a limit on the number of pairs, the pairs of the newest WHOLE are added; the newest are judged first, until the time (until, of process_time) is used up."""
    until = process_time() + SECONDS if until is None else until
    number, same, domain, words, length, seen = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(set), defaultdict(list), set()
    n = [norm_name(r["name"]).split() for r in rows]; bit = {}
    for i, (r, w) in enumerate(zip(rows, n)):
        if k := same_number(r): number[k].append(i)
        if k := same_domain(r): domain[k].append(i)
        same["words", " ".join(sorted(w))].append(i)
        if w: same["letters", "".join(w)].append(i)
        for x in set(w): words[x].add(i)
        t, bag, count = " ".join(sorted(w)), 0, defaultdict(int)
        for ch in t: count[ch] += 1; bag |= 1 << bit.setdefault((ch, count[ch]), len(bit))
        length[frozenset(x for x in w if x.isdigit())].append((len(t), bag, i))
    def take(pairs, most):
        """False: there were more pairs than the limit lets in."""
        for k, p in enumerate(pairs):
            if k >= most or len(seen) >= PAIRS: return False
            seen.add(p)
        return True
    def spelling():  # nearly the same spelling (alike: .88): of all letters of both names at most 12 percent have no partner
        looks = 0
        for g in length.values():
            g.sort(); sizes = [x[0] for x in g]
            for p, (size, bag, i) in enumerate(g):
                end = bisect_right(sizes, size * 1.28); looks += end - p - 1
                if looks > LOOKS or len(seen) >= PAIRS: return False
                for m, other, j in g[p + 1:end]:
                    if (bag ^ other).bit_count() <= .12 * (size + m) + 1e-6: seen.add((i, j) if i < j else (j, i))
        return True
    # the official number first: only it can merge by itself, and one web address shared by thousands must not take its place
    full = [take(combinations(g, 2), PER_KEY) for group in (number, same, domain) for g in group.values()] + [spelling()]
    for i, w in enumerate(n):  # the whole name of one stands in the other
        if w and len(" ".join(w)) >= 5: full.append(take(((i, j) if i < j else (j, i) for j in set.intersection(*sorted((words[x] for x in w), key=len)) if j != i), PER_KEY))
    if not all(full): seen.update(combinations(range(min(len(rows), WHOLE)), 2))
    # Judging a pair of long names costs far more than one of short names, so the number of pairs alone does not limit the time. The newest come first; when the time is used up the rest is left and the result says so.
    out, late = [], False
    for k, (i, j) in enumerate(sorted(seen, key=lambda p: (p[1] >= WHOLE, p))):
        if not k % 256 and process_time() > until: late = True; break
        if (m := match(rows[i], rows[j])) in ("review", "merge"): out.append((i, j, m))
    return [(rows[i], rows[j], m) for i, j, m in sorted(out)], late or not all(full) and len(rows) > WHOLE

def suggestions(c, limit=100):
    rows, by, out, cut = c.execute("SELECT id, name, country, registry_id, domain, data_mode, created_at FROM companies WHERE merged_into IS NULL ORDER BY created_at DESC, id").fetchall(), defaultdict(list), [], False
    done = {frozenset((r["keep"], r["other"])) for r in c.execute("SELECT keep, other FROM company_decisions WHERE undone_at IS NULL")}
    for r in rows: by[r["country"], r["data_mode"]].append(r)
    until = process_time() + SECONDS
    for g in by.values():
        found, less = candidates(g[:PER_COUNTRY], until); cut |= less or len(g) > PER_COUNTRY
        out += [dict(a=a, b=b, rule=m) for a, b, m in found if frozenset((a["id"], b["id"])) not in done]
    return dict(pairs=out[:limit], total=len(out), only_newest_compared=cut)

def decide(c, ws, keep, other, decision):
    from .. import capabilities as K
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    rows = {r["id"]: r for r in c.execute("SELECT * FROM companies WHERE id=ANY(%s) ORDER BY id FOR UPDATE", ([keep, other],)).fetchall()}
    if len(rows) != 2: raise CmeError("not_found", "company")
    k, o = rows[keep], rows[other]
    if c.execute("SELECT 1 FROM company_decisions WHERE undone_at IS NULL AND ((keep=%s AND other=%s) OR (keep=%s AND other=%s))", (keep, other, other, keep)).fetchone(): raise CmeError("conflict", "already decided; undo it first")
    if decision == "same":
        if k["merged_into"] or o["merged_into"] or c.execute("SELECT 1 FROM companies WHERE merged_into=%s", (other,)).fetchone(): raise CmeError("conflict", "one of them is already part of a merge")
        if k["country"] != o["country"] or k["data_mode"] != o["data_mode"]: raise CmeError("conflict", "different country, or test data with real data")
        if k["registry_id"] and o["registry_id"] and match(k, o) not in ("merge", "review"): raise CmeError("conflict", "two different official numbers")
        if c.execute("SELECT 1 FROM opportunities p WHERE p.company_id=%s AND (EXISTS (SELECT 1 FROM deals WHERE opportunity_id=p.id) OR EXISTS (SELECT 1 FROM messages WHERE opportunity_id=p.id))", (other,)).fetchone(): raise CmeError("conflict", "the second company has messages or a deal; keep that one instead")
        c.execute("UPDATE companies SET merged_into=%s WHERE id=%s", (keep, other))
        lang = sorted({*(k["attributes"].get("languages") or []), *(o["attributes"].get("languages") or [])})
        c.execute("UPDATE companies SET registry_id=coalesce(registry_id,%s), attributes=%s WHERE id=%s", (o["registry_id"], Jsonb(o["attributes"] | k["attributes"] | (dict(languages=lang) if lang else {})), keep))
        c.execute("INSERT INTO opportunities(workspace_id,product_id,company_id,decision,profile,need) SELECT workspace_id,product_id,%s,decision,profile,need FROM opportunities WHERE company_id=%s ON CONFLICT (workspace_id,product_id,company_id) DO UPDATE SET need=coalesce(opportunities.need,excluded.need)", (keep, other))
    i = c.execute("INSERT INTO company_decisions(workspace_id,keep,other,decision,keep_before) VALUES (%s,%s,%s,%s,%s) RETURNING id", (ws, keep, other, decision, Jsonb(dict(registry_id=k["registry_id"], attributes=k["attributes"])))).fetchone()["id"]
    if decision == "same": K.redecide(c, ws, keep)
    events.audit(c, ws, "user", "company." + decision, "allow", ref=i)
    return i

def undo(c, ws, decision_id):
    """Separates both records again. Facts a person added after the merge stay with the company that was kept."""
    from .. import capabilities as K
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    d = c.execute("UPDATE company_decisions SET undone_at=now() WHERE id=%s AND undone_at IS NULL RETURNING *", (decision_id,)).fetchone()
    if not d: raise CmeError("not_found", "decision")
    if d["decision"] == "same":
        k, o, was = *(c.execute("SELECT * FROM companies WHERE id=%s FOR UPDATE", (x,)).fetchone() for x in (d["keep"], d["other"])), d["keep_before"]
        at = {n: v for n, v in k["attributes"].items() if n in was["attributes"] or o["attributes"].get(n) != v}; at.pop("languages", None)
        if "languages" in was["attributes"]: at["languages"] = was["attributes"]["languages"]
        c.execute("UPDATE companies SET registry_id=%s, attributes=%s WHERE id=%s", (was["registry_id"], Jsonb(at), d["keep"])); c.execute("UPDATE companies SET merged_into=NULL WHERE id=%s", (d["other"],))
        c.execute("UPDATE opportunities k SET need=NULL FROM opportunities o WHERE k.company_id=%s AND o.company_id=%s AND k.product_id=o.product_id AND k.need=o.need", (d["keep"], d["other"]))  # a need the other company confirmed goes back to it
        for x in (d["keep"], d["other"]): K.redecide(c, ws, x)
    events.audit(c, ws, "user", "company.undo", "allow", ref=decision_id)
