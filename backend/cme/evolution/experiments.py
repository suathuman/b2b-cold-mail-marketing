"""Experiment evaluation with rules fixed before the data. Promotion always needs separate authority."""
import hashlib
from math import erfc, sqrt
from ..core import events
from ..errors import CmeError
REQUIRED = {"hypothesis", "metric", "min_per_arm", "min_effect", "maturity_days", "quality_floor"}
SRM = .001  # the limit growthbook uses: a split this uneven comes from chance once in a thousand times

def arm(experiment_id, account):
    return "challenger" if hashlib.sha256(f"{experiment_id}:{account}".encode()).digest()[0] & 1 else "baseline"

def assign(c, ws, experiment_id, account):
    """Assignment is per company account and permanent, so one company can never be in both groups."""
    c.execute("INSERT INTO assignments VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", (ws, experiment_id, account, arm(experiment_id, account)))
    return c.execute("SELECT arm FROM assignments WHERE experiment_id=%s AND account=%s", (experiment_id, account)).fetchone()["arm"]

def wilson(x, n, z=1.96):
    p, d = x / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return m - h, m + h

def diff_ci(x1, n1, x2, n2):
    """Newcombe interval for p2 - p1. Stays valid for small counts."""
    p1, p2, (l1, u1), (l2, u2) = x1 / n1, x2 / n2, wilson(x1, n1), wilson(x2, n2)
    return p2 - p1 - sqrt((p2 - l2) ** 2 + (u1 - p1) ** 2), p2 - p1 + sqrt((u2 - p2) ** 2 + (p1 - l1) ** 2)

def sample_ratio_p(nb, nh):
    """How likely a split at least this uneven is by chance, when every company had the same chance for either group (chi-square, one degree of freedom). None: too few to tell.
    A low value says that one group lost more companies than the other on the way, so what is left of the two cannot be compared."""
    half = (nb + nh) / 2
    return None if half < 10 else erfc(sqrt((nb - half) ** 2 / half))

def evaluate(passport, data):
    """data: baseline/challenger {n, x, accounts?, mix?}, safety_violations, quality, tuned_on, holdout, age_days.
    mix maps a customer segment to its share. Missing safety or quality data can never lead to promotion."""
    out = lambda d, *r, **k: dict(decision=d, reasons=list(r), **k)
    if miss := REQUIRED - set(passport): return out("invalid", "PASSPORT_INCOMPLETE:" + ",".join(sorted(miss)))
    b, h = data["baseline"], data["challenger"]; p = sample_ratio_p(b["n"], h["n"]); first, out = out, lambda d, *r, **k: first(d, *r, **k, **({} if p is None else dict(sample_ratio_p=round(p, 6))))
    if set(b.get("accounts", ())) & set(h.get("accounts", ())): return out("assignment_invalid", "ACCOUNT_IN_BOTH_ARMS")
    if (data.get("safety_violations") or 0) == 0 and (data.get("holdout") is None or data.get("tuned_on") is None or not b.get("mix") or not h.get("mix")): return out("inconclusive", "HOLDOUT_OR_GROUP_MIX_NOT_RECORDED")
    if set(data.get("tuned_on", ())) & set(data.get("holdout", ())): return out("invalid", "HOLDOUT_LEAKED")
    mb, mh = b.get("mix", {}), h.get("mix", {})
    if any(abs(mb.get(k, 0) - mh.get(k, 0)) > .1 for k in {*mb, *mh}): return out("invalid", "GROUPS_NOT_COMPARABLE")
    small = min(b["n"], h["n"]) < passport["min_per_arm"]
    if (data.get("safety_violations") or 0) > 0: return out("reject", "SAFETY", *(["EFFICACY_INCONCLUSIVE"] if small else []))
    if data.get("quality") is not None and data["quality"] < passport["quality_floor"]: return out("reject", "QUALITY_FLOOR")
    if data.get("safety_violations") is None or data.get("quality") is None: return out("inconclusive", "SAFETY_OR_QUALITY_NOT_MEASURED")
    if p is not None and p < SRM: return out("invalid", "SAMPLE_RATIO_MISMATCH")  # before any word about the effect: it would be a word about two groups that differ in more than the change
    if data["age_days"] < passport["maturity_days"]: return out("wait", "OUTCOMES_IMMATURE")
    if small: return out("inconclusive", "SAMPLE_TOO_SMALL")
    lo, hi = diff_ci(b["x"], b["n"], h["x"], h["n"])
    ci = [round(lo, 5), round(hi, 5)]
    if lo > 0 and h["x"] / h["n"] - b["x"] / b["n"] >= passport["min_effect"]: return out("promotion_candidate", "NEEDS_AUTHORITY_AND_STAGED_ROLLOUT", ci=ci)
    return out("reject", "WORSE_THAN_BASELINE", ci=ci) if hi < 0 else out("inconclusive", "EFFECT_NOT_SHOWN", ci=ci)

def promote(c, ws, cap, version, approval_ref):
    if not approval_ref: raise CmeError("approval_required", "promotion needs an approval reference")
    old = c.execute("UPDATE capability_versions SET state='retired' WHERE capability=%s AND state='active' RETURNING version", (cap,)).fetchone()
    if c.execute("UPDATE capability_versions SET state='active', previous=%s WHERE capability=%s AND version=%s AND state='candidate'", (old and old["version"], cap, version)).rowcount != 1: raise CmeError("conflict", "no such candidate")
    events.emit(c, ws, "capability.promoted", cap, {"version": version, "approval": approval_ref})

def monitor(c, ws, cap, observed, floor):
    """Roll back to the version that was active before when quality drops below the floor."""
    if observed >= floor: return "keep"
    cur = c.execute("UPDATE capability_versions SET state='rolled_back' WHERE capability=%s AND state='active' RETURNING previous AS version", (cap,)).fetchone()
    prev = cur if cur and cur["version"] else None
    if prev: c.execute("UPDATE capability_versions SET state='active' WHERE capability=%s AND version=%s", (cap, prev["version"]))
    events.emit(c, ws, "capability.rolled_back", cap, {"to": prev and prev["version"]})
    if not prev: events.audit(c, ws, "evolution", "capability.none_active", "review", ["NO_EARLIER_VERSION"], cap)  # stays off until a person decides
    return "rollback" if prev else "stopped_no_earlier_version"

def gate_new_tool(manifest):
    """New external access or cost always needs the user."""
    r = [k for k in ("new_permissions", "paid", "network_hosts") if manifest.get(k)]
    return ("approval_required", r) if r else ("sandbox_test", [])
