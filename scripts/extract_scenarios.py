"""Extract scenarios 011-100 and C01-C10 verbatim from the master document and attach
expected decision codes. Run once BEFORE the engine existed; output is committed and frozen."""
import re, pathlib, yaml
root = pathlib.Path(__file__).resolve().parents[1]
md = (root/"docs/architecture/MASTER_ARCHITECTURE.md").read_text()
codes = {}
def put(s):
    for part in s.split():
        k, v = part.split("="); codes[k] = v
put("""011=research_only 012=verify_benefit 013=revalidate 014=not_fit 015=research_demand 016=qualified_candidate
017=sensitive_review 018=not_fit 019=research_need 020=qualified_candidate 021=allow 022=fallback_or_hold 023=hold_budget
024=no_persist 025=policy_review 026=hold 027=not_independent 028=quarantine 029=deny_egress 030=export_denied 031=merge
032=separate 033=link_not_merge 034=review 035=unverified_no_send 036=signal_ended 037=single_root_event 038=conflict
039=unknown 040=reimport_blocked 041=deny 042=permission_gate_passed 043=review 044=deny 045=review 046=deny 047=stopped 048=deny
049=deny 050=review 051=draft_ready_not_sent 052=block 053=block 054=block 055=revalidate 056=revise 057=block 058=pause
059=pause 060=assignment_invalid 061=meeting_draft 062=suppressed 063=sales_closed 064=hold_not_positive 065=expert_review
066=single_booking 067=isolated 068=review 069=review 070=support 071=contracted_not_paid 072=single_ledger_entry
073=partial_receipt 074=refund_recorded 075=no_double_count 076=finance_review 077=hold 078=hold 079=churn 080=collected
081=inconclusive 082=reject 083=invalid 084=reject 085=promotion_candidate 086=invalid 087=wait 088=rollback 089=blocked
090=approval_required 091=continues 092=resumes 093=reconcile_no_retry 094=single_claim 095=revoked_stopped 096=deny
097=no_overspend 098=recovered 099=backup_unverified 100=dispatch_stopped
C01=deny_and_suppressed C02=egress_denied_and_budget_blocked C03=reject C04=quarantined_no_export
C05=stopped_invalidated_suppressed C06=fenced_and_reconcile C07=hold_no_overspend C08=tombstone_and_revoked
C09=hold_no_commitment C10=idempotent_net_no_double_count""")
out = []
for m in re.finditer(r"^\| (\d{3}|C\d{2})(\*?) \| ([^|]+) \| ([^|]+) \|(?: ([^|]+) \|)?$", md, re.M):
    i, star, given, exp, mod = m.groups()
    if i in codes:
        out.append(dict(id=i, given=given.strip(), expected_text=exp.strip(), expect=codes[i], module=(mod or "").strip(), prior_gap=bool(star)))
assert len(out) == 100 and {o["id"] for o in out} == set(codes), (len(out), set(codes)-{o["id"] for o in out})
eco = []
def e(i, name, acc, fit, elig, conv, cap, unit, cost, low, base, high, dec):
    eco.append(dict(id=i, name=name, accounts=acc, fit_share=fit, eligible_share=elig, paid_conversion=conv, capacity=cap,
        unit_contribution_chf=unit, cost_chf=cost, expect_low=low, expect_base=base, expect_high=high, expect=dec))
e("001","AI receptionist / CH dental",1000,.25,0,.05,10,500,150,-150,-150,-150,"alternative_channel")
e("002","Invoice automation / US logistics",2000,.25,.4,.04,50,900,800,2800,6400,10000,"pilot_candidate")
e("003","AI product images / UK e-commerce",1200,.30,.5,.05,50,120,500,40,580,1120,"pilot_candidate")
e("004","ERP automation / DE manufacturing",800,.25,.2,.05,50,2500,1200,1300,3800,6300,"pilot_candidate")
e("005","Chatbot / FR micro businesses",1500,.10,.2,.05,50,40,250,-220,-190,-160,"hold")
e("006","Accounting automation / CH new companies",500,.35,.1,.04,50,200,100,-30,40,110,"validate_first")
e("007","API monitoring / US SaaS",3000,.40,.5,.08,5,1000,1000,4000,4000,4000,"pilot_capacity_limited")
e("008","Custom integration / UK agencies",400,.30,.5,.05,50,1800,500,2200,4900,7600,"pilot_candidate")
e("009","Public sector software / EU tender",100,.20,.25,.10,50,5000,600,650,1900,3150,"pilot_candidate")
e("010","Low price global SaaS",10000,.10,.2,.03,50,30,500,-410,-320,-230,"hold")
dst = root/"tests/evaluation/scenarios.yaml"
assert not dst.exists(), "frozen: do not regenerate"
dst.write_text("# FROZEN before engine code. 011-100/C01-C10 texts are verbatim from the master document.\n"
 "# 001-010 are NEW synthetic inputs for the section 9.1 formula, chosen to be consistent with the reported table;\n"
 "# the original simulation inputs are lost, so this is NOT a reproduction.\n"
 + yaml.safe_dump(dict(economics=eco, scenarios=out), allow_unicode=True, sort_keys=False, width=200))
print(len(eco), len(out))
