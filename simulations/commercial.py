"""Commercial uncertainty and test size. Reply rates are vendor-reported ranges, all other inputs are ASSUMPTIONS.
Purpose: see which input matters and what a pilot can show. This is not a sales forecast."""
import json, random
from math import sqrt
from cme.evolution.experiments import evaluate
R = random.Random(7); N = 20000
def tri(a, b, c): return R.triangular(a, b, c)
def run(reply, contacts=500):
    out = []
    for _ in range(N):
        p = R.uniform(*reply) * tri(.1, .5, .25) * tri(.3, .8, .5) * tri(.1, .35, .2)  # reply x positive x meeting held x win
        k = R.binomialvariate(contacts, p); out.append((k, min(k, 5) * tri(500, 3000, 1200) - tri(400, 1500, 800)))
    m = sorted(x[1] for x in out)
    return dict(prob_no_customer=round(sum(x[0] == 0 for x in out) / N, 3), prob_loss=round(sum(x < 0 for x in m) / N, 3), contribution_chf_p10_p50_p90=[round(m[int(N * q)]) for q in (.1, .5, .9)])
def power(p1, p2, n, runs=1500):
    P = dict(hypothesis="h", metric="reply", min_per_arm=1, min_effect=0, maturity_days=0, quality_floor=0)
    return round(sum(evaluate(P, dict(baseline=dict(n=n, x=R.binomialvariate(n, p1), mix={"all": 1}), challenger=dict(n=n, x=R.binomialvariate(n, p2), mix={"all": 1}), tuned_on=[], holdout=[], age_days=1, quality=1, safety_violations=0))["decision"] == "promotion_candidate" for _ in range(runs)) / runs, 3)
print(json.dumps(dict(label="assumption-based simulation, not a forecast", pilot_500_contacts={"strict definition 0.45-1.5 %": run((.0045, .015)), "broad definition 3-5.6 %": run((.03, .056))},
    chance_to_detect_a_real_improvement={f"{a:.1%} -> {b:.1%}": {n: power(a, b, n) for n in (250, 1000, 4000)} for a, b in ((.03, .045), (.01, .015))},
    false_promotion_rate_without_real_effect={n: power(.03, .03, n) for n in (250, 1000, 4000)}), indent=1))
