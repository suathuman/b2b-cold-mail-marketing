"""Section 9.1 feasibility gate. Exact decimals. The result is a scenario, not a forecast."""
from decimal import Decimal as D

def contribution(s, factor=D(1)):
    reachable = D(str(s["accounts"])) * D(str(s["fit_share"])) * D(str(s["eligible_share"]))
    demand = reachable * D(str(s["paid_conversion"])) * factor
    return reachable, demand, min(demand, D(str(s["capacity"]))) * D(str(s["unit_contribution_chf"])) - D(str(s["cost_chf"]))

def evaluate(s):
    if s.get("paid_conversion") is None:
        return dict(decision="validate_first", reasons=["CONVERSION_UNKNOWN"])
    reach, demand, base = contribution(s)
    low, high = contribution(s, D("0.5"))[2], contribution(s, D("1.5"))[2]
    if reach == 0:
        d, r = "alternative_channel", ["NO_REACHABLE_ACCOUNTS"]
    elif s["capacity"] <= 0:
        d, r = "hold", ["NO_CAPACITY"]
    elif base <= 0:
        d, r = "hold", ["BASE_CASE_LOSS"]
    elif low < 0:
        d, r = "validate_first", ["DOWNSIDE_LOSS"]
    elif demand > s["capacity"]:
        d, r = "pilot_capacity_limited", ["DEMAND_ABOVE_CAPACITY"]
    else:
        d, r = "pilot_candidate", []
    return dict(decision=d, reasons=r, reachable=float(reach), demand=float(demand), low=float(low), base=float(base), high=float(high))
