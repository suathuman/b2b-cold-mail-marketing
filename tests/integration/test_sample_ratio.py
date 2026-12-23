"""Two groups that should be equal in size and are not: the comparison is not trusted, whatever it shows. No database."""
import pytest
from cme.evolution import experiments as X
P = dict(hypothesis="h", metric="reply", min_per_arm=1000, min_effect=.01, maturity_days=30, quality_floor=.9)
def data(nb, nh, **k): return dict(safety_violations=0, quality=.97, tuned_on=["a"], holdout=["b"], age_days=40, baseline=dict(n=nb, x=round(nb * .03), mix={"all": 1}), challenger=dict(n=nh, x=round(nh * .06), mix={"all": 1})) | k

def test_equal_groups_are_judged_as_before(): r = X.evaluate(P, data(2000, 2000)); assert r["decision"] == "promotion_candidate" and r["sample_ratio_p"] == 1
def test_a_group_that_lost_too_many_makes_the_result_invalid():
    r = X.evaluate(P, data(2000, 1700)); assert (r["decision"], r["reasons"]) == ("invalid", ["SAMPLE_RATIO_MISMATCH"]) and r["sample_ratio_p"] < .001 and "ci" not in r
@pytest.mark.parametrize("nb,nh,bad", [(1000, 1150, False), (1000, 1160, True), (1160, 1000, True), (10000, 10300, False), (10000, 10500, True)])
def test_the_limit_is_one_in_a_thousand(nb, nh, bad): assert (X.evaluate(P | dict(min_per_arm=10), data(nb, nh))["decision"] == "invalid") == bad
def test_chance_alone_rarely_looks_like_a_mismatch():
    import random
    r = random.Random(7); wrong = sum(X.sample_ratio_p(k := sum(r.random() < .5 for _ in range(400)), 400 - k) < .001 for _ in range(3000)); assert wrong <= 12  # expected 3 of 3000
def test_a_safety_violation_or_low_quality_is_still_named_first():
    assert X.evaluate(P, data(2000, 1700, safety_violations=1))["reasons"] == ["SAFETY"] and X.evaluate(P, data(2000, 1700, quality=.5))["reasons"] == ["QUALITY_FLOOR"]
def test_too_few_to_tell_is_no_mismatch():
    assert X.sample_ratio_p(3, 9) is None and X.sample_ratio_p(0, 0) is None and X.evaluate(P, data(3, 9))["reasons"] == ["SAMPLE_TOO_SMALL"]
def test_the_value_is_the_known_one(): assert abs(X.sample_ratio_p(1000, 1100) - 0.02910) < 1e-4  # chi-square 4.7619 with one degree of freedom
