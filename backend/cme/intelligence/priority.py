"""In which order a person should look at opportunities. Groups A to D, never a permission: guardian/policy.py does not read this.
The weights and borders are start values from the specification and own judgement; nothing is calibrated. An unknown axis counts neither for nor against, but too many unknown axes keep a company out of group A."""
WEIGHT = dict(product_fit=25, problem=25, signal=20, value=10, data=10, feasibility=10)
STRONG, SOME, POOR = 2, 1, 0
SEVERAL = .6  # a new job advertisement and a new plan reach 0.75 together; own start value
AFTER_GATES = {"qualified_candidate", "research_company", "research_need", "research_demand"}

def rate(o, now):
    """o is one row of the opportunity list."""
    if o["decision"] not in AFTER_GATES: return dict(group="D", axes={}, because="stopped by a hard rule: " + o["decision"])
    why, open_ = o.get("reasons") or [], bool(o.get("tender_open")); plan = o.get("tender_kind") == "plan"; ax = {}
    m = o.get("matched") or {}; need = (o.get("need") or {}).get("at")
    if o["decision"] == "qualified_candidate" or o["decision"] == "research_need": ax["product_fit"] = (STRONG, "meets every known requirement")
    elif m.get("title"): ax["product_fit"] = (SOME, "search word in the title, requirements not checked")
    elif m.get("description"): ax["product_fit"] = (POOR, "search word only in the description")
    else: ax["product_fit"] = (None, "requirements not checked")
    ax["problem"] = (STRONG, "confirmed by a person") if need and "NEED_NOT_VERIFIED" not in why and "DEMAND_UNKNOWN" not in why else (None, "nobody has confirmed a need")
    t = o.get("signal_together") or {}; several = len(t.get("kinds") or []) > 1 and t["strength"] >= SEVERAL
    ax["signal"] = (STRONG, "open call for tenders") if open_ and not plan else (STRONG, "several kinds of signals at once: " + ", ".join(t["kinds"])) if several else (SOME, "planned purchase") if open_ else (SOME, "another current signal") if o["decision"] != "research_demand" else (POOR, "no current signal")
    v = (o.get("tender_detail") or {}).get("value"); ax["value"] = (None, "no amount known") if not v else (STRONG, "amount is stated") if v >= 10_000 else (SOME, "small amount")
    ax["data"] = (STRONG, "all needed facts known") if o["decision"] in ("qualified_candidate", "research_need") else (SOME, "facts missing: " + ", ".join(why[:4])) if why else (None, "not checked")
    at = (o.get("next_deadline") or {}).get("at") if open_ and not plan else None
    if at: days = (at - now).total_seconds() / 86400; ax["feasibility"] = (STRONG, f"{int(days)} days left") if days >= 14 else (SOME, f"{int(days)} days left") if days >= 5 else (POOR, "less than 5 days left")
    else: ax["feasibility"] = (None, "no deadline known")
    known = sum(WEIGHT[k] for k, (x, _) in ax.items() if x is not None); part = sum(WEIGHT[k] * x / 2 for k, (x, _) in ax.items() if x is not None) / known if known else 0
    group = "D" if ax["signal"][0] == POOR and ax["problem"][0] is None else "A" if part >= .7 and known >= 70 else "B" if part >= .6 and known >= 40 else "C"
    return dict(group=group, axes={k: dict(level={2: "strong", 1: "some", 0: "poor", None: "unknown"}[x], because=w) for k, (x, w) in ax.items()}, known_percent=known)
