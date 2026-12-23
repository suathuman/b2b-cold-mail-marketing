"""Signal fusion: one root event counts once, a closed event ends, old events fade."""
import functools, math
from collections import defaultdict
import yaml
from ..db import ROOT

@functools.lru_cache(1)
def life():
    """Relevance and lifetime for each kind of signal, checked once: a wrong file must not switch signals on or off silently."""
    out = yaml.safe_load((ROOT / "policies/signals.yaml").read_text())
    for k, v in out.items():
        if set(v) != {"relevance", "half_life_days", "max_days"} or not 0 < v["relevance"] <= 1 or v["half_life_days"] <= 0 or v["max_days"] <= 0: raise ValueError(f"policies/signals.yaml: {k}")
    return out

def together(active):
    """Several root events at once: 1 minus the product of what each leaves open. Ten of a kind stay one kind, so only the strongest of each kind counts."""
    best = {}
    for a in active: best[a["type"]] = max(a["strength"], best.get(a["type"], 0))
    return dict(strength=round(1 - math.prod(1 - x for x in best.values()), 4), kinds=sorted(best))

def from_evidence(rows, words):
    """Turn job and tender evidence into observations. A job counts only when its title contains a signal word of this product.
    A job that is missing from a later complete list is closed."""
    board, snap = (lambda u: "/".join(u.split("/")[:4])), {}  # https://jobs.lever.co/<board>
    for r in rows:
        if r["field"] == "job_snapshot": snap[board(r["source_locator"])] = max(r["observed_at"], snap.get(board(r["source_locator"]), r["observed_at"]))
    seen = {}
    for r in rows:
        if r["field"] == "job": seen[r["source_locator"]] = max(r["observed_at"], seen.get(r["source_locator"], r["observed_at"]))
    out = []
    for r in rows:
        if r["field"] not in ("job", "tender", "plan") or (r["field"] == "job" and not any(w in str(r["value"]).lower() for w in words)): continue
        out.append(dict(root_event=r["source_locator"], type=r["field"], origin=r["independence_group"], expires_at=r.get("expires_at"), observed_at=r["observed_at"], event_at=r["event_at"] or r["observed_at"], direct=r["field"] == "tender",
                        closed=r["field"] == "job" and board(r["source_locator"]) in snap and seen[r["source_locator"]] < snap[board(r["source_locator"])]))
    return out

def fuse(observations, relevance, now, half_life_days=30.0, floor=0.01, life=None):
    """relevance maps signal type to 0..1 for this product. life: half-life and longest age for each type (policies/signals.yaml); without it half_life_days counts for all. Uncalibrated start values."""
    roots = defaultdict(list)
    for o in observations:
        roots[o["root_event"]].append(o)
    active, ended = [], []
    for root, obs in roots.items():
        last = max(obs, key=lambda o: o["observed_at"])
        exp = last.get("expires_at")  # the newest reading counts: a deadline can move or disappear
        if last.get("closed") or (exp and exp <= now):
            ended.append(root); continue
        age = (now - min(o["event_at"] for o in obs)).total_seconds() / 86400
        own = (life or {}).get(last["type"], {})
        if not exp and age > own.get("max_days", math.inf): ended.append(root); continue
        strength = round(relevance.get(last["type"], 0.0) * 0.5 ** (max(age, 0) / own.get("half_life_days", half_life_days)), 4)
        if exp: strength = max(strength, floor)  # still open by its own date
        if strength < floor: ended.append(root); continue  # too old to count as demand
        active.append(dict(root_event=root, type=last["type"], direct=any(o.get("direct") for o in obs), independent_origins=len({o["origin"] for o in obs}),
                           strength=strength))
    return dict(active=sorted(active, key=lambda a: -a["strength"]), ended=ended)
