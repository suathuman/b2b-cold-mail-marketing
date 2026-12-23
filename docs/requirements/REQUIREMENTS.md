# Requirements status (22 Dec 2026)
Source: master document, part 14. `implemented` means coded and tested with invented data, `in_progress` that a named part is missing, `verified` that an existing document is unchanged. None of it is proven with a real customer.
The tests stand in `tests/integration` and `tests/evaluation`; `test_requirements.py` checks that every named file exists. The code and its tests are those of the commit that contains this file.

| ID | Status | Tests | What it covers, what is missing |
|---|---|---|---|
| CME-REQ-001 | in_progress | test_any_product.py, test_passport_documents.py, test_reader_forms.py | Passport; newest blind set: 28 of 37 proven claims without help, 33 of 37 with headings assigned by a person. Gate not met; discovery of new use cases missing |
| CME-REQ-002 | in_progress | test_any_product.py | Two project folders used the MCP bridge in a test; not yet registered in the user's Claude Code |
| CME-REQ-003 | implemented | test_live_read_path.py, test_registers.py | Router plus 3 adapters: TED and GLEIF read live and stored; Lever read live from its demo board only |
| CME-REQ-004 | in_progress | test_self_improvement.py, test_signals_and_diagnosis.py, test_diagnosis_by_product.py | Self-diagnosis after every goal, each product for itself; one permitted automatic step, measured on the same companies |
| CME-REQ-005 | in_progress | test_deals.py | Economics and ledger tested with synthetic data; no real customer |
| CME-REQ-006 | planned | - | No .app; status page only |
| CME-REQ-007 | in_progress | - | Research registry |
| CME-REQ-008 | blocked | - | Videos R14-R17 not reviewed; no transcript obtained |
| CME-REQ-009 | in_progress | - | 28 of 100 pages read, low priority for the rest |
| CME-REQ-010 | in_progress | - | Dedup, routing, scoring ideas reused; original n8n files not in this folder |
| CME-REQ-011 | implemented | test_passport_documents.py, test_stated_facts.py, test_scenarios.py | Scenarios 011-013, 055 |
| CME-REQ-012 | in_progress | test_opportunity_to_sale.py, test_tender_demand.py | Economics yes; dynamic ICP discovery no |
| CME-REQ-013 | implemented | test_signals_and_diagnosis.py, test_signal_life.py | Signals have a strength and a life by kind; several together count more. The numbers are own start values, not measured |
| CME-REQ-014 | in_progress | test_live_read_path.py | Source router yes; model router no |
| CME-REQ-015 | in_progress | test_company_merge.py, test_personal_data.py, test_origin_and_proof.py, test_proof_form.py | Origin, consent with proof, what is held about a person, deletion. Real people: none stored. Nothing is deleted by age |
| CME-REQ-016 | implemented | test_core.py, test_any_product.py | Isolation enforced by the database |
| CME-REQ-017 | in_progress | test_opportunity_to_sale.py, test_scenarios.py | Template message from proven claims and rule QA run in the service; no offer, no personalisation |
| CME-REQ-018 | implemented | test_core_review.py, test_sending.py, test_reconcile_race.py, test_scenarios.py | Scenarios 041-060, C01, C05, chaos simulation, two outside reviews of the send core; sandbox provider only |
| CME-REQ-019 | in_progress | test_sending.py, test_person_rule.py, test_company_rule.py, test_origin_and_proof.py | Limits for sender, company and person, proof of consent before a live send. Live sending is switched off in the code; no real mailbox |
| CME-REQ-020 | in_progress | test_mail_reports.py, test_who_wrote.py, test_seventeenth_review.py | Rules for 4 languages: in the second blind set (240 invented replies) no harmful error, 89 percent go to a person. No inbox connection, no real reply seen |
| CME-REQ-021 | in_progress | test_deals.py, test_calendar.py, test_calendar_race.py | Capacity, deal stages and end of a deal through the service; booking as a module only; no calendar connection |
| CME-REQ-022 | in_progress | test_deals.py | Deals, signature, payments, refunds entered by a person; amounts per currency, test and real money apart; no payment provider |
| CME-REQ-023 | in_progress | test_self_improvement.py, test_product_feedback.py | Finding, one automatic step, measuring again; feedback to the product. No new capability is found or built without a person |
| CME-REQ-024 | implemented | test_core.py, test_today.py, test_unclear_send.py, test_domain_pause.py | Default deny, budget, approval, stop |
| CME-REQ-025 | implemented | test_service.py, test_reconcile_race.py | SIGKILL of worker and service, fencing, reconcile tested; real Mac sleep not tested |
| CME-REQ-026 | in_progress | test_core_review.py, test_thirteenth_review.py, test_seventeenth_review.py, test_personal_data.py | Network guard, audit, verified restore, key check, deletion of a person. Keychain and encryption of backups missing |
| CME-REQ-027 | in_progress | test_today.py, test_proof_form.py, test_product_feedback.py | One status page with today's list, research, approvals, replies, deals, feedback, personal data. No workflow studio, no source center |
| CME-REQ-028 | implemented | test_scenarios.py | Scenario catalogue executable |
| CME-REQ-029 | verified | - | Existing PDF and PNG, unchanged |
| CME-REQ-030 | verified | - | Existing document, unchanged |
| CME-REQ-031 | in_progress | test_self_improvement.py, test_watch.py | The runtime chooses its next step only for one kind of gap; daily watches run once a person switched them on |
| CME-REQ-032 | in_progress | - | One process, one database, no model cost |
| CME-REQ-033 | in_progress | test_product_feedback.py, test_diagnosis_by_product.py, test_eighteenth_review.py, test_any_product.py | Fixed reasons and unmet requirements as counts of companies, readable by Claude Code through the bridge. The effort of a change is not known to the system. Invented data only |
| CME-REQ-034 | implemented | test_scenarios.py | C01-C10 executable; A01-A21 through their scenarios |
