# Project status (22 Dec 2026)
Phase P00 (local vertical slice) works. A first sandbox version of P03 (draft, QA, gate, approval, sandbox, reply) runs through the real service. **No real message can be sent**: only a sandbox provider exists.

## Phase gates (specification 11.3)
| Phase | Criterion | State | Evidence or gap |
|---|---|---|---|
| P00 | failure, permission, restart and atomic budget tests | met, synthetic | core, security and chaos groups |
| P00 | no external effects | met | only a sandbox provider exists |
| P01 | at least 3 product categories | measured, not enough | blind sets v4 to v7 |
| P01 | held-out product, truthful features and unknowns | **not met** | newest blind set v7, with lines placed by an agent: 16 of 22 proven claims, 2 of 57 unproven shown as proven, languages 8 of 15, minimums 13 of 23, see below. Before that v6: 14 of 30, 1 of 67, 12 of 15, 7 of 22. Before that v5 (freely written documents), without help: 7 of 22 proven claims, 0 of 73 unproven shown as proven, maturity 3 of 15, minimums 2 of 21, unknown sections 0 of 15; with assigned headings 17 of 22, 4 of 15, 9 of 21, 13 of 15. The older set v4 gave better numbers (28 of 37 claims) and is not representative of free text |
| P01 | economics | calculation tested | no real price data |
| P02 | three suitable adapters | read works for TED, GLEIF, Lever | Lever only with its own demo board |
| P02 | demand is current | **was wrong until 22 Dec, 01:00** | the TED query returned the oldest notices first and mixed in award notices. Of 50 stored notices counted as demand, 18 were still open when read again. Now only open calls, newest first, with their deadline; corrected and cancelled ones are recognised since 05:18 |
| P02 | unique verified companies | **partly** | no false merge in the blind set, but most double records need a person |
| P02 | quality benchmark, schema drift, retention, provider fallback | drift and fallback tested with synthetic data; old contacts and evidence are listed, deletion only by a person | name matching measured on real GLEIF records; no benchmark across two sources. An earlier version of this table wrongly said that retention was tested |
| P03 | negative tests and full dry run | met, synthetic | sales group; approval also clicked in a browser |
| P03 | no unapproved send | none found without approval. A send after a stop was possible until 22 Dec, see review 9 | not a proof that none exists |
| P03 | minimum MCP and desktop | MCP yes, **desktop no** | status page in the browser (D-05) |
| P04 | real customer | **blocked** | needs the user's approval, a sender and a legal check |
| P05 | detects a gap, experiments, evaluates, next action | one permitted step | G-09 |
| P06 | several projects, Mac install, scale | not started | |

## Verified by running it
| What | Data | Result |
|---|---|---|
| Frozen scenarios 001-100 and C01-C10 | synthetic | 110 passed |
| Core, security, review regressions, live path with fake transport, document reader | synthetic | 452 passed (at ef5e977) |
| Service, worker and MCP bridge as real processes | synthetic | 6 passed |
| Sales loop: draft, QA, two gates, approval, sandbox, reply, opt-out through the real service and workers, and third review regressions | synthetic | 81 passed (with opportunity to sale, deals and company merges); approval, deal and payment also clicked in a browser |
| Chaos simulation with replies, deletions and global stops, 20 s per run; since the first review seeds 1 to 26 and 41 to 90 have each run at least once | synthetic | violations in seed 62 (two sends counted during a stop, first version of the new stop, fixed) and once in seed 72 (one send, open finding, see below); all other counted runs without violation, the last ones seeds 73 to 90. The very first run found 51 leaked budget reservations; fixed |
| TED and GLEIF read | live, synthetic product | 98 companies, none qualified |
| Lever read | live, Lever's own demo board | 10 jobs read, not stored |
| Backup | local database | restored into a new database, row counts equal |

Run everything: `scripts/check.sh`.

## Independent reviews
1. First review: 15 findings, all changed.
2. Second review of those changes: 9 closed, 6 partly, 11 new findings (N1-N11). N1 was serious: an unclear answer did not stop the next message. All changed, with tests in `tests/integration/test_second_review.py`. The simulation now also detects a missing stop check and a missing hold after a reply; this was confirmed with two deliberately broken copies. The second one was detected through a single event in 20 seconds, so that detection is weak.
3. Third review of the sales loop and of the second fixes: no send without approval, no double send and no access across workspaces was possible. 10 new findings, among them that a Turkish thank-you suppressed the address and that an expired approval blocked an operation for good. All changed, with tests in `tests/integration/test_third_review.py`.
4. Fourth review, limited to approval renewal, cancel, contact conflicts, restore, export and the sweep: no second send was possible. 7 findings, the worst that a failed restore left a database that could send. All changed, with tests in `tests/integration/test_fourth_review.py`.
5. Fifth review (restore, contact lock, export, document reader): 10 findings. Worst: `restore` could drop an existing database with the target name. That error came from my fix of round 4. No command of the service uses `restore`, and no data was lost. All ten changed, with tests in `tests/integration/test_fifth_review.py`.
6. Sixth review (restore, self-improvement, reader, headings): no high finding for the first time. 4 medium and several low ones, all changed; a self-improvement step whose worker died is closed by the sweeper since 9089720. Tests in `tests/integration/test_sixth_review.py`.
7. Seventh review (opportunity to received money, at 6947e81): no send without approval and none to a real recipient. 8 findings and some low ones. Worst: typing `25.000` was stored as 25.00 in the append-only ledger. No real amount had been entered. All 8 changed. Ending a deal now frees its capacity. Tests in `test_deals.py` and `test_opportunity_to_sale.py`.
8. My own check while fixing them: a register number was treated as unique in the whole country. German HRB numbers are not, so two companies could have been stored as one. The register is now part of the number. The database `cme` holds only Swiss companies with a number, so it was not affected. A read-only check of 50 German records from GLEIF showed 28 different registers.
   The simulation (seed 21) then found one more: an answer "absent" from the provider that was older than a late timeout could close a sent operation as not sent. Needs a request that hangs for 15 minutes. Fixed, with a test that failed before (`test_reconcile_race.py`).
   Deletion of a person existed in the code but could not be reached through the service, and the address stayed in task records. Both fixed (`test_personal_data.py` searches every table).
9. Fresh review of the send core by a reviewer who did not know the earlier findings (at f553da9): 3 high, 7 medium, 5 low. **All seven earlier reviews had missed the worst one: a message could still leave after a stop or an opt-out had been confirmed**, because the last check and the sending were two separate steps. My simulation missed it too: it compared the time of the check, not of the sending. With the real time it found 6 sends during a stop and 3 after an opt-out in 20 seconds on the old code, and none on the new code. Only synthetic data was affected.
   Changed: H1-H3, M1-M7, L1, L2. Tests in `test_core_review.py`; 11 of the first 12 failed on the old code, the twelfth was replaced by a stricter one. Not changed: L3 (an operation that is never approved keeps its budget until cancelled; does not occur today, because no part of the service gives an operation a cost), L4 (a restore killed by force can leave a `cme_partial_*` database), L5 (same as G-06), and the sweep covers only the sandbox (needed before a real provider).
   Second round on these fixes (at e7ef700): no double send found; the main holes closed. **My fixes had brought in two new errors:** deleting a person could fail in a deadlock and be lost, and deleting `a@x.ch` damaged tasks of `anna@x.ch`. Also open were a new address key accepted by an old database, a send that lasts longer than the lock, a full connection pool that keeps out an opt-out, and answers for a person that no screen showed. All changed. Of six new tests five failed before the fix; the sixth (N5) only shows that a stop gets its own connection.
   The simulation now adds pauses, hanging sends and opt-outs aimed at messages on their way. Measured for 20 seconds each: code from before the first round 13 violations (seed 41); code from just before this round, with its lock limit shortened to 50 ms, 0 (seed 41) and 2 (seed 42); current code 0 and 0. So the simulation finds such errors only sometimes, and one green run proves little. (Until 01:00 on 22 Dec this line wrongly gave the 13 for the code just before this round.)
   My first fixes for two of these points were incomplete: an address at the start of a line was still not deleted, and the token check of a stop still waited for the full pool. Both changed, with tests that failed before.
   Third round (narrow review of 728ac62): 3 high, 2 medium, 2 low. My deletion fix again missed forms the older code had caught, such as an address in quotes; the sandbox provider ignored its deadline while its table was blocked; more than 40 waiting requests kept a stop out; one slow save could hold up every stop; a restore accepted opt-outs made with another key; a deletion could lose against the task sweep. All changed, each with a test except the last (a retry). Also changed: a restore now removes the address of a deleted person from old task records too. Open: after a suspected double send that ends as "not sent" a third operation for the same message is possible; the service never creates one. Not found by the deletion: an address with a further letter directly beside it, and punycode domains.
   Fourth round (narrow review of 53956fb): 1 high, 4 medium, 5 low. The send path and the time limits held. Changed, with tests in `test_ninth_review.py`: eight unfinished requests could keep a stop out (the body is now read before a place is taken); deleting `brien@` damaged the task of `o'brien@`; a restore could bring back the address of a deleted person and switch ended daily searches on again; the opportunity list was slow with much evidence (index and query changed; the reviewer measured 7.5 to 8.3 s before and 1.5 s after, with 20,000 rows); searches that can never work were accepted; wrong ends of signals. **Open:** a task that is running while a person is deleted can write the address back when it holds it only as text (E6); deletion and diagnosis have no time limit while others wait for the lock (E10); a planning notice that is read again by number ends its plan signal (E9, only when a caller of the interface asks for that notice number; by reading the code, neither the page, the daily search nor the self-improvement step does this). 
   Fifth round (narrow review of d57e084): **my fixes of the fourth round had again brought in errors.** After a restore a deleted address was back in the tasks when it stood behind a line break, and an address inside a link was no longer removed at all. Also: an agent with write scope could remove what a person had stated (by uploading the text again) or remove a requirement (by assigning a heading), and documents that are slow to read held the lock that a stop needs (18 s in the reviewer's run; in mine 19.4 s before and 0.5 to 0.8 s after). Changed, with tests in `test_tenth_review.py`: one shared rule for finding an address, live and at restore, plus a count of records where similar letters remain; headings and uploads over stated facts need the approver; reading happens before the lock and one document at a time; own places for a stop; limits for size and number of fields. Since 22 Dec, 03:30 every company of a product is decided again when the product changes (300 companies: 0.2 s), so the list no longer shows a decision of the older version. **Open:** a flood of silent connections from this Mac (the limit of open files is raised, idle connections are not closed); E6 and E10 from the fourth round. The two places, deletion and request handling, have now failed five reviews in a row. 
   Sixth round (review of d284102): again three new errors from my fifth round (a restore failed on deeply nested data, long replies were refused, a combining accent was taken for a separator), and four ways to delay a stop by 7 to 43 s. This time the cause was changed and not only the cases: **a stop is now committed without waiting for the lock and counts at once**; it then waits up to 3 s and says whether a send under way has ended. The first version of this failed the chaos simulation (seed 62: 2 sends left after the recorded time of a stop, because they were already under way when it was written). The recorded time now again means "from here nothing leaves", and the time of the request is kept beside it (migration 024). The simulation was made stricter, not looser: it also counts sends that BEGAN after a stop was asked for, some stops last longer, and with stops switched off on purpose it reports 19, 37 and 62 violations. **Open finding, 22 Dec, 04:43 (seed 72, once, under load):** one send was counted as "left during a stop". No send had begun after a stop was asked for (0). Sixteen repetitions passed (seeds 72 to 87, one at a time), so the cause is not proven. Five simulations at once broke the connection limit and prove nothing. Assumption from reading the code: when a stop is cleared, or the waiting time ends, before the last send under way is over, the record keeps the time of the request, although "nothing leaves any more" was never confirmed for it. Then the record is wrong, not the stop. At 05:18 a small separate test showed that this can happen (a stop cleared while a send is under way keeps an unconfirmed time and the send is counted); it does not prove that this was the case at 04:43. Not changed, because no more changes to the stop were to be made this night without discussing them. Proposal: a separate column for the confirmed time, empty when it was never confirmed. The simulation now prints the details of such a case. Also changed: a reply is read before the lock, documents are read once and kept, field counting and the key filter run in linear time, an upload over assigned headings needs the approver, unusual forms of a deleted address (punycode, HTML codes, repeated encoding) are counted as `similar_left`. Tests in `test_eleventh_review.py`; there a stop took 0.5 s at most. Unusual forms are **counted and not removed**, so a person has to look at them. This last version has not been reviewed by anyone else. After six rounds with findings I stop changing these places tonight; a new finding is to be recorded and discussed first.
   Still true by nature: a request that is already on its way when a stop comes cannot be called back. The stop waits up to 10 seconds for it, 15 when a provider breaks its deadline. A real provider must call `in_time()` directly before transmitting.
10. The changes after the seventh review and the company merges and those of the second core round are tested but **not confirmed independently**.
Proof marks are checked with word lists, and such lists always miss cases. They are frozen now. The real control is the approval screen: it shows every claim with its proof and the headings above it.

## Reply rules, blind measurement
200 invented replies in 4 languages, written and labelled by an agent that did not see the rules. First measured at commit 2b8c5ea; measured again after two later rule changes. The final totals are the same. The rules were not tuned on this set and are frozen now.
| True meaning | Suppressed | To a person, contact held | Answer draft |
|---|---|---|---|
| wants no more mail (80) | 14 | 66 | 0 |
| harmless or positive (80) | 2 | 72 | 6 |
| unclear (40) | 0 | 40 | 0 |

**Open defect:** 2 of 80 harmless answers suppress the address for good.
No refusal led to another message, but the rules decide little on their own. Useful automation needs a language model (D-02). The set is hard on purpose, has one author and was not checked by native speakers.

## Self-improvement step, live read-only measurement
After a live goal the system diagnoses, takes at most one permitted step, and counts the same companies again. Each notice is asked once, 5 steps a day at most, a step never starts another, a stop blocks it.
| Run on 21 Dec 2026 | Companies with unknown language | Note |
|---|---|---|
| Copy of the older data, real TED access, loop only | 48 before, 0 after | 0.6 s, no company added, second start refused |
| Database `cme`, ordinary collection | 48 before, 0 after | **not** the loop: normal collection now reads the language itself |

Limits: the language is that of the notice (submission language if given, else official language), taken as a language the buyer works in. It does not make a company qualified: all 48 still lack the invoice volume.
Checked and rejected: tenders for the 50 Swiss companies from GLEIF. TED returned 0 notices for all 50 names and 41 numbers, and 0 of 100 recent Swiss notices carried a valid company number. The finding is now marked as needing the user.

## Product document reader, blind measurement: weak
12 new invented documents by a second author who told me nothing about their content (`tests/evaluation/heldout/v2`, SHA-256 of the set starts 84b29fb8). Reader unchanged since f37097c, measured once at 459f672, totals only, no rule changed afterwards.
| Measure | Result |
|---|---|
| proven claims found | 11 of 32 |
| unproven claims not marked as proven | 48 of 48 |
| planned or missing features not marked as proven | 30 of 30 |
| planned or missing features not shown as existing | 27 of 30 |
| maturity | 3 of 12 |
| languages | 5 of 12 |
| minimum requirements | 4 of 14 |
| unknown sections right | 1 of 12 |

Meaning: it errs on the safe side, but on a new document it misses most of the content. **The P01 gate for unseen products is not met.** The good numbers below come from documents the rules were made for. The high safety numbers are partly a result of finding little.
Since then the user can assign headings to sections on the status page ("Belge bölümleri"). How much this helps is measured in the next section. The reader was also changed after the fifth review, so the table describes the older version. A language model needs D-02.

## Product document reader, blind measurement v7 (22 December)
15 freely written invented documents (5 en, 5 de, 5 tr) by a new author who saw only the labelling conventions; SHA-256 2a5ceaf7, committed at 860e662 before the measurement. Another agent saw only the 156 lines that the rules could not place and placed 97 (`placed_v7.json`). Reader at b4f632f, scorer unchanged, measured once. The author's general report on labelling choices was known before, no text was.
| Measure | rules alone | headings assigned | lines placed by an agent | v6, lines placed |
|---|---|---|---|---|
| proven claims found | 13 of 22 | 15 of 22 | **16 of 22** | 14 of 30 |
| unproven claims not shown as proven | 57 of 57 | 55 of 57 | **55 of 57** | 66 of 67 |
| planned or missing not shown as proven | 34 of 34 | 34 of 34 | 34 of 34 | 37 of 37 |
| planned or missing not shown as existing | 34 of 34 | 34 of 34 | 34 of 34 | 36 of 37 |
| maturity | 5 of 15 | 7 of 15 | 9 of 15 | 9 of 15 |
| languages | 2 of 15 | 7 of 15 | **8 of 15** | 12 of 15 |
| minimum requirements | 7 of 23 | 12 of 23 | 13 of 23 (3 names not in the truth) | 7 of 22 (8 names) |
| unknown sections right | 5 of 15 | 13 of 15 | 1 of 15 | 8 of 15 |

Meaning: more proven claims and more minimums are found than in v6, but **languages are worse and 2 unproven claims were shown as proven**. The sets differ, so differences of a few points mean little. The P01 gate is still not met. "Unknown sections" counts by headings, so placing lines makes it worse by definition.
After the numbers were recorded the set was opened and is **development data from then on** (`tests/evaluation/dev/products_dev7.json`). Causes: "still to collect" counted as a proof; several items with a star on one line shared one proof; a language rule of the same day dropped "Türkçe yapılıyor"; a half finished translation counted as a language. On the same, no longer blind set the changed reader shows 0 of 57 unproven claims as proven, 17 of 22 proven, languages 10 of 15, maturity 14 of 15, minimums 15 of 23. **That is no measurement of quality.** A new number needs v8.
Independent review before the measurement: 5 blockers and 3 important errors in the reader, all changed (`test_twelfth_review.py`). New rule: while a requirement is not understood, no company is suitable (`REQUIREMENT_UNCLEAR`) until a person confirms the list.

## Product document reader with lines placed by an agent, blind measurement v6 (22 December)
15 freely written invented documents (5 en, 5 de, 5 tr) by a new author who saw only the labelling conventions; SHA-256 33bbe53b, committed at bbb0415 before the measurement. Another agent saw only the 160 lines that the rules could not place and placed 126 (`placed_v6.json`). Reader and scorer unchanged since 2bd35e3, measured once.
| Measure | rules alone | headings assigned | lines placed by an agent |
|---|---|---|---|
| proven claims found | 14 of 30 | 14 of 30 | **14 of 30** |
| unproven claims not shown as proven | **66 of 67** | 66 of 67 | 66 of 67 |
| planned or missing not shown as proven | 37 of 37 | 37 of 37 | 37 of 37 |
| planned or missing not shown as existing | 37 of 37 | 37 of 37 | 36 of 37 |
| maturity | 6 of 15 | 7 of 15 | 9 of 15 |
| languages | 7 of 15 | 8 of 15 | 12 of 15 |
| minimum requirements | 3 of 22 | 7 of 22 | 7 of 22 (8 names given that are not in the truth) |
| unknown sections right | 0 of 15 | 7 of 15 | 8 of 15 |

Meaning: placing lines helps with languages, maturity and missing sections. **It does not find one more proven claim**, and it adds wrong minimum requirements, so a person has to check those. For the first time an unproven claim was shown as proven (1 of 67). The P01 gate is still not met. All lines are counted as accepted; a careful person would do better or worse, which was not measured.

After the numbers were recorded, the set was opened and is **development data from then on** (`tests/evaluation/dev/products_dev6.json`). Causes found: "[proof: in preparation]" in Turkish counted as a proof (the unsafe error, corrected); natural proofs in brackets with a day, a year or a certificate number were not read (now read); proofs inside a sentence are not read, because no rule separates them safely (the person now sees "this sentence may contain a proof"). On the same, no longer blind set the changed reader gives 0 of 67 unproven claims as proven and 19 of 30 proven claims with placed lines. **That is no measurement of quality.** A new number needs a new set (v7).

## Product document reader with headings assigned by a person, blind measurement
12 other invented documents, third author (`tests/evaluation/heldout/v3`, SHA-256 72c8fe17). The author also wrote down which section every heading belongs to; that plays a user who assigns all of them correctly. Scoring committed first, measured once at 95d7a86, totals only.
| Measure | Without help | With assigned headings |
|---|---|---|
| proven claims found | 13 of 38 | 32 of 38 |
| unproven claims not marked as proven | 39 of 40 | 39 of 40 |
| planned or missing features not marked as proven | 44 of 44 | 44 of 44 |
| planned or missing features not shown as existing | 44 of 44 | 33 of 44 |
| maturity | 4 of 12 | 6 of 12 |
| languages | 4 of 12 | 8 of 12 |
| minimum requirements | 3 of 20 | 12 of 20 |
| unknown sections right | 0 of 12 | 7 of 12 |

126 of 127 heading lines are offered for assignment. **One unproven claim was marked as proven.** The approval screen shows the proof text, so a person can still see it. A real user will assign less perfectly than the author.

## Company matching, blind measurement
160 invented pairs from six countries (`tests/evaluation/heldout/matching`, SHA-256 ab44c783), measured once at 95d7a86.
| True relation | Pairs | Rule says merge | Review by a person | Linked, not merged | Separate |
|---|---|---|---|---|---|
| same company | 65 | 3 | 13 | 3 | 46 |
| branch or group | 35 | 0 | 1 | 13 | 21 |
| different | 60 | 0 | 3 | 0 | 57 |

No false merge, but the same company is recognised in only 16 of 65 pairs. The rule was also not connected: storing uses only the official number or an identical name (3 of 65).

After these totals were seen, the name rule was changed. **The second measurement on the same set is therefore not blind**; the pairs themselves were not read. At 1a640e1: same company 6 merge, 34 review, 3 linked, 22 separate; branch or group 0 merge, 3 review; different 0 merge, 13 review.
The rule never merges by itself. The status page ("Aynı şirket mi?") shows possible pairs, a person decides, and the decision can be undone. Storing still joins only equal official numbers or identical names.

### The same rule on real public data
1200 real GLEIF records, 200 for each of DE, CH, AT, FR, IT and TR, read on 22 Dec 2026 (`scripts/measure_matching_live.py`, scoring committed first, run once, nothing stored). Official numbers were left out, so only the name rule is measured.
| Pairs | Shown to a person | Missed or wrongly shown |
|---|---|---|
| same LEI, name in another language | 56 of 60 | 4 missed |
| same LEI, name without special letters | 34 of 34 | 0 |
| same LEI, earlier legal name | 3 of 3 | too few to say anything |
| same LEI, trading name | 9 of 19 | 10 missed |
| two different LEIs of one country | 7 of 119,400 | 7 shown without need |

This test is easier than the invented one: names come from one clean register, without typing errors, and most "other names" are small variants. It says nothing about matching between two sources. Different LEIs can belong to one group.

## Product document reader, development measurement (not blind)
12 invented products (software, physical, service, other; English, German, Turkish), written and labelled by an agent that did not see the rules. **Both halves are development data.** I read six documents in full. For the other six I saw only totals, but the author's report had described several of their traps (proof marks in German and Turkish, "none yet", "closed beta", a plain status line, number formats), and the rules and my own tests cover exactly those. The numbers below therefore say nothing about new documents. See the blind measurement above. `scripts/measure_passport.py` repeats it.
| Six documents seen as totals only | Before | After |
|---|---|---|
| proven claims found | 7 of 16 | 16 of 16 |
| planned or missing features not shown as existing | 6 of 12 | 11 of 12 |
| planned or missing features not marked as proven | 12 of 12 | 12 of 12 |
| minimum requirements | 4 of 11 | 11 of 11 |
| maturity | 3 of 6 | 4 of 6 |
| unknown sections right | 2 of 6 | 4 of 6 |

The totals were also seen three times while the rules changed. One author, no second reviewer. Headings the reader does not know are now listed on the status page.

## How to read the scenario result
- The scenarios were written from the master document and their expected results were never changed (`git log -- tests/evaluation/scenarios.yaml` shows one commit). Several test drivers were corrected after the review because they did not exercise the scenario text (021, 028, 030, 043, 051, 083, 086, 096, C08).
- Two expectations in my own regression tests (not in the frozen scenarios) were changed when unclear answers began to go to a person: "I never complained, call me" and "Wir bekommen keine E-Mails von Ihnen, Termin?" are now `ambiguous`.
- Expectations changed in my own regression tests on 21 and 22 December, because the behaviour was changed on purpose (none in the frozen scenarios):
  - A German message with English claims was `prepared`, now it is refused; the preview for it says `revise` instead of `pass`.
  - The finding `DEMAND_UNKNOWN` had the authority `automatic`, now `user`.
  - A replay after a failed restore was `held`; a failed restore now leaves no database at all, so that test was replaced.
  - The time limit of the hostile document test counts processor time instead of clock time, because the machine was overloaded; its line limit is 5000 characters.
  - The test of the opt-out after a full loop waits until the following tasks are blocked too.
- Weak drivers remain: 067 checks a label, 089 reads back a stored status, 078 tests the rule rather than the whole path.
- 092 (Mac sleep) is simulated by an expired lease. 001-010 use new inputs, not the original runs.

## Walk through as a user (22 Dec, 01:45, throwaway database)
An invented German product (filing of scanned records), one real TED search with four German terms, everything clicked on the page. 9 open notices came back; by my own reading of the titles 7 fit the subject. The product was read completely, the missing company fact and an invented need were entered, the opportunity became a qualified candidate, and the message preview was correctly refused by the country rule (DE, consent required). One product, one search, judged by me: not a benchmark. The page now also shows the description, the estimated value when the notice gives one, the procedure and the link to the documents.

The list now puts notices first whose title holds one of the search words, then those with a word in the short description. This sorts and explains only. A label "may be off topic" was tried and removed the same night: in the live search it marked a fitting notice (replacement of a document archive, written with other words), while a notice on energy services was not marked.

**Deadlines were shown too late until 22 Dec, 04:04.** The page showed only the day, the bid list showed 23:59, and for notices with several lots or two stages the last date was taken. Real closing times are often 09:00 to 12:00. Now the time is read from the notice, the next deadline is shown (also the one for the request to take part), and an unknown time is called unknown. Notices read before that hold only the day until they are read again. Checked against the source for three notices. A mark now belongs to one notice, so a second notice of the same buyer no longer hides the first, and the other open notices of a buyer are listed.

**Changed and ended notices.** Buyers publish a change as a new notice with a new number, so the marked one keeps its old deadline. "Değişiklik var mı, şimdi bak" reads all notices of the marked procedures again (when a person or an agent with `live_read` asks; by itself only if a person switched the daily check on, see migration 028: every bid not read for 20 hours, a new try every 3 hours, not during a stop, off after a restore). The bid list then shows the newer notice and its deadline, and names a cancellation, a warning or a result. "Takvim dosyası indir" saves the deadlines as a calendar file on the computer (reminders 7 and 2 days before); it does not update itself. A notice counts as checked only if it was really read; otherwise the page says so. Checked in the browser with one real procedure: 11 Jan became 28 Jan; with a wrong address on purpose the page reported "could not be read". Limits: notices stored before adapter 1.6.0 have no procedure number and are marked as not included; a buyer who changes only the documents on the portal is not seen.

**Corrected notices counted as open calls until 22 Dec, 04:12.** The older notice of a corrected procedure kept its own deadline, so a call whose deadline had moved to an earlier day could still count as demand. Now only the newest call of a procedure counts and is listed. A result notice does not end the call, because it can be about one lot only; the page shows it. This works for notices read from adapter 1.6.0 on.

**Independent review of the tender part (2c4355a..df0e5a1): 4 high, 5 medium, 5 low.** I had tested this part and still missed them. High: a result notice brought back the old, later deadline (16 days too late in the example); cancelled calls were shown as open, because TED leaves the old deadline in them (found: 39 notices since 1 November with a cancel code and a deadline still ahead); refusing one notice hid the other open notices of that buyer; removing a mark without a notice removed all marks of the buyer. Medium: other notice types replaced a call; a correction under another buyer name made the tender disappear; a checked plan looked expired; an old reading won over a newer one; marks were lost or stuck after a merge. Low: a day shown one day late in some time zones, a list cut at 20 without saying so, an unreserved key, a passed request to take part not named, and a query that could run for minutes without database statistics.
Cause: the question "what is the state of this tender" was answered in four places. It is now answered in one (`cme/discovery/notices.py`), with a test for each finding; 60,000 evidence rows take 1.0 s without statistics. `cancel` ends a call. `cancel-intent` and `susp-review` only warn, because the texts of real notices show both real cancellations and planned changes under these codes. **Second review, of the rewritten version (6823e96): 1 high, 2 medium, 7 low.** High: when a buyer publishes a new call first and cancels the old notice afterwards, the open call was shown as cancelled. TED names the notice that a cancellation is about; now only that one ends, and where the target is unclear the call stays visible with a warning. Checked against all 70 procedures with a cancelled call since 1 November (computed in memory): 60 are over, 10 have a new call, 5 of them still open. Medium: after a merge and its undo a mark stood under the wrong company; the calendar entry was doubled after marking again. Low, changed: lot dates and a passed request to take part are named, more than 20 deadlines, "new" for a plan that became a call, the answer when nothing was removed, decisions of other products. Low, not changed: the lookup by procedure reads all details of the workspace (4 ms for one company with 10,000 details). **Third review (380823d..ef5e977, by reading only, the disk was full): 3 medium, 7 low.** I repeated the three medium ones and one older error in memory: a call opened again after its cancellation, or corrected twice under one identifier, was shown as cancelled; a call read by an older version was hidden by the cancellation of another notice; a cancellation of a correction that was never read gave no warning; a suspension notice without a date removed the known deadline. Also changed: a late reading, a mark after a reading during a merge, the daily look (complete readings only, cancelled calls too, longest wait first, no repeat every 30 s after an error). A date of the last check is shown only after the whole procedure was read. Not changed: calendar entries exported before 05:18 keep their old identity (none existed). The comparison with the 70 real procedures gives the same result as before. **All three reviews found errors in this part, twice in my own fixes; the last version has not been reviewed independently.** Not confirmed on real data: different times for different lots. **Real data, read only, 22 Dec, 04:59:** of the 18 open notices stored here, 4 had been replaced by a newer call and 1 had a result notice; none was cancelled. The stored ones show 23:59, the newer ones close at 09:00, 11:00, 09:00 and at the end of a day (UTC). The database was not changed; a new search or the check of marked bids reads them.

**Growth of the evidence.** Five daily searches would have added about 2 million rows a year, mostly repeats (400 of the 600 stored TED rows repeat the reading before). Since migration 029 an unchanged notice only moves the time of its last reading; every change is still a new row. The evidence list of a single task therefore shows only what was new or changed in that run.

## Reader, minimums (22 Dec, 02:10, not blind)
More forms are read ("Minimum order volume: 500", "Mindestfläche 40 qm", "10+ employees", "more than 50", "100'den fazla", "2 million EUR"), and the length of the seller's contract is no longer taken for a requirement. I wrote the phrases and the rules myself, so this shows only that these forms work; on the open development set (which I have read) the count without help is now 16 of 20, with assigned headings 20 of 20. The remaining misses there come from headings that are not understood. Such a minimum was lost **without a word**, which can make a company look suitable. It is now shown to the person with line and heading, and is not used until the heading is assigned. The blind numbers of v4 below are from the older rules; the current rules were measured on v5.

## Reader, blind set v5 (22 Dec, 02:25, measured once at 1e1fd77)
15 documents by an author who did not know the rules, written more freely than v4 (flyers, memos, running text). Totals only; I have not read them. "Before" is 72aef5f on the same documents.

| | without help, before | without help, now | headings assigned, before | headings assigned, now |
|---|---|---|---|---|
| proven claims found | 7 of 22 | 7 of 22 | 17 of 22 | 17 of 22 |
| unproven kept unproven | 73 of 73 | 73 of 73 | 73 of 73 | 73 of 73 |
| maturity | 3 of 15 | 3 of 15 | 4 of 15 | 4 of 15 |
| languages | 8 of 15 | 8 of 15 | 11 of 15 | 11 of 15 |
| minimums | 1 of 21 | 2 of 21 | 6 of 21 | 9 of 21 |
| unknown sections | 0 of 15 | 0 of 15 | 13 of 15 | 13 of 15 |

Without help 7 more of the 21 minimums are now shown as a question, and 1 line is shown without need; 12 remain unseen. **The new rules for minimums helped little on foreign text, and the reader is worse here than on v4.** It errs on the careful side (nothing unproven shown as proven), but it does not understand free text. More phrase rules are not the way: each round works on the phrases I think of and hardly beyond them. P01 is not met.

**Maturity is the bottleneck.** All 11 or 12 misses are "unknown", none is a prototype or idea read as ready, so the error is a dead end and not a danger: 12 of the 15 documents stayed at "research only" even with assigned headings. Since migration 023 a person can state maturity, languages, industries and minimums on the page. Limits: approve scope only, the audit keeps old and new value, a new document text drops the facts so that they are confirmed again, and proof cannot be stated because only proven claims reach a message. This is a way around the reader, not a better reader, and it must not be reported as a reader score. An agent with write scope can still change the maturity indirectly, by uploading a document or assigning a heading; that was so before. v5 is no longer blind for later changes.

## Reader, blind set v4 (22 Dec, once, at 39de4f3)
12 invented documents by an author who saw neither the reader nor the development set. The rules were written on another open set of 18 documents (`tests/evaluation/dev`). Both sets come from the same kind of author, so documents of real firms can give lower numbers.

| | before, no help | now, no help | before, headings assigned | now, headings assigned |
|---|---|---|---|---|
| proven claims found | 16/37 | 28/37 | 31/37 | 33/37 |
| unproven kept unproven | 36/38 | 37/38 | 36/38 | 37/38 |
| planned or excluded not shown as existing | 28/36 | 31/36 | 29/36 | 30/36 |
| the same, not shown as proven | 36/36 | 36/36 | 36/36 | 36/36 |
| maturity | 2/12 | 8/12 | 5/12 | 8/12 |
| languages | 4/12 | 9/12 | 4/12 | 9/12 |
| minimums | 2/22 | 7/22 | 11/22 | 11/22 |
| unknown sections all correct | 0/12 | 0/12 | 5/12 | 7/12 |

What the reader adds although it is not in the truth (old, now): shown as proven without being proven 2, 1; shown as a claim at all 25, 10; minimum names that differ from the truth 0 of 2, 3 of 10. With assigned headings: 2, 1; 10, 9; 10 of 21, 11 of 22. A wrong minimum name makes every company "company data missing", so the page now lists the minimums it read right after saving.

Minimum names are compared without regard to capitals, for both versions. On the open set the reader now finds nearly everything; that number says nothing, because the rules were written with it. A message uses proven claims only, so a planned feature shown as existing cannot reach a message, but it is wrong on the page.

## Not built or not proven
| ID | Gap |
|---|---|
| G-01 | No Mac app (Tauri). Status page in the browser only |
| G-02 | Messages come from two fixed templates (English, German) with proven product claims only, quoted word for word. A German message therefore needs a German product document; mixed languages are refused. No personalisation, no offer; no language model is connected (D-02) |
| G-03 | No mailbox, calendar or payment connection. The sales loop accepts synthetic products and `.invalid` addresses only. Deals, signatures, capacity and received money are recorded by hand on the status page; amounts from test data and real data are never added together. Booking is tested as a module only. The sales loop now starts from a qualified opportunity, but real companies get only a preview that is neither stored nor sent. No opportunity from live data is qualified: a person must first add the missing facts and the confirmed need |
| G-04 | API tokens are in files with mode 0600, not in the Keychain |
| G-05 | Backups are not encrypted. `hash.key` is not part of the backup; without it suppressed addresses cannot be matched, so keep a separate copy |
| G-06 | Any process of the same Mac user can connect to the database as owner |
| G-07 | The product document reader misses most content of documents it was not made for (blind set v5: 7 of 22 proven claims, 17 of 22 when a person has assigned all headings; maturity 3 and 4 of 15; minimums 2 and 9 of 21). A person can state the facts on the page; a language model would be decision D-02 |
| G-08 | Message QA is rule-based and will miss some invented claims. Reply classes were measured on invented replies only, see above |
| G-09 | Self-improvement has one automatic step: read the official language of known tender notices. All other findings only name the next action for the user. No step can change rules, thresholds, permissions or budgets |
| G-10 | No start at login. No test with a real Mac sleep |
| G-11 | Legal rules are not checked by a lawyer. The Swiss statute text could not be read |
| G-12 | Evidence rows of the first live runs label the synthetic product as `user_document`. Evidence is append-only, so they stay |
| G-13 | TrustMRR: 28 of 100 company pages read; the rest has low priority because the site cannot show which channel works. Videos R14-R17 not reviewed |
| G-14 | Company matching finds only part of the double records and leaves the decision to a person, see the measurement |
| G-17 | Nothing is deleted by age. The status page lists contacts without activity for 365 days and evidence to check again (`policies/retention.yaml`, start values, no legal advice). A deleted person can still be in old backups; a restore deletes them again |
| G-18 | Demand comes from open public tenders only (TED; Find a Tender for the United Kingdom, last 60 days, at most 25 procedures, marked incomplete when more). Those are answered through the notice, so they lead to bids and not to e-mail. Planning notices and market consultations, where early contact is normal, are read only when the person ticks that box and count half; award notices are not used. Which of these should count is a decision for the user (D-08) |
| G-19 | Daily searches run only while `cme serve` runs, once per calendar day of the database, at most five. A run reads the newest 250 notices; the page says how many more the source has (measured: "Software" in Germany has 361 open notices, four archive words have 9) |
| G-20 | A deleted person: tasks about them are emptied as a whole. In other tasks the address is searched as text and unusual forms can stay |
| G-15 | The text of a reply is not stored. A person who releases a contact must read the answer in the mailbox |
| G-16 | Restore cannot recover records created after the backup |

## Third tender review (22 December)
Third tender review: fixes tested with a database (seed 91: one failure, a cancellation without a named notice was ignored for old readings; corrected; seed 92: 652 passed, chaos passed). Not independently reviewed.

## Added on 22 December (branch any-product, not merged)
Registers of Norway and Switzerland, Find a Tender, slow start and automatic pause of senders, Microsoft Graph adapter (fake server only, connected nowhere), consent rules for AT, IT, ES and NL, priority groups. Live sending stays denied in code (`LIVE_AUTHORIZED = False`).

Independent review of this part (22 December): no blocker, 6 important and 6 minor findings, all corrected; 13 of the new tests fail on the code before. Not reviewed: the corrections themselves. Migrations up to 033. Norwegian companies stored earlier under `RA000473` are not rewritten (none known).

## Added on 22 December, evening: mechanisms taken from the comparison of other systems
Bounces are told apart (sender, address, temporary, receipt); one company is one conversation (`guardian/company.py`, migration 034, 14 quiet days are an own start value); one spelling per address before hashing; complaint reports and absence notices by header.
- The reply rules changed. Every earlier blind number for reply classes describes the old rules. A new number needs a new blind set.
- `address_hash` gives another value than before for addresses with a non-ASCII domain, brackets or a trailing dot. `cme setup` and a restore bring old contacts, opt-outs and consents to the new value; an old opt-out without a contact is found through its old hash.
- A message without an opportunity has no company, so the company rule cannot see it.

Also: at most one message in 14 days and three in all to one person, none to a company with a running or signed deal, list of public contracts that end soon (migration 035).
Independent review of 55b6812..886e938: 10 findings (4 could lose a stop, opt-out, complaint or quiet period), all corrected with tests that failed before. The corrections, the person rule and the contract list were not part of that review.
Chaos simulation: a stop that another thread cleared before nothing was under way was counted as a violation (seen on the old code too). It is now counted apart as `stops_cleared_before_quiet`; for such a stop only "no send begins after the request" is checked. Full check seed 110: 1053 tests and chaos passed.

Second independent review (886e938..920fd1b): 12 findings; 11 corrected with tests that failed before (migration 036). Finding 8 (a former customer stays blocked for ever) was only given correct words; whether that is wanted is decision D-18. Three let a message go out that should be held: a second answer of the same kind, a person stored twice, a limit reset by an unrelated release. One was in the chaos run: my change of that evening had stopped checking every stop written under the lock; they are checked again, and only 0 to 1 stop per run is really cleared before it was quiet. These corrections are not reviewed by anyone else. Full check seed 111: 1099 tests and chaos passed; chaos seeds 202 to 204 passed.

Overview (`sales/today.py`, `GET /v1/today`, top of the page): what waits for a person, and why nothing goes out. It reads only and writes no audit row. Reasons are those of the last check; a held, denied or cancelled operation never starts again by itself, also not after a stop is cleared (the page said the opposite until now). A test fails when a gate gets a reason code that has no words on the page. Tried in the browser with invented data. The list of held people now shows all of them, and the record given up for a person stored twice cannot be released any more.

Signals: each kind has its own half-life and longest age (`policies/signals.yaml`, own start values, not calibrated); two different fresh kinds raise the order of an opportunity, many of one kind do not.
Origin and proof (`guardian/proof.py`, migration 037): where a contact comes from, and wording, channel, sender and proof of a consent. Asked only before a live send, which stays switched off; tested with the switch turned on inside the test. `POST /v1/contacts/about` and a button show what is stored about a person. Recording an origin or a consent works over the API only, there is no form on the page yet.
Full check seed 113: 1138 tests and chaos passed.

Third independent review (920fd1b..9305770): 9 findings. Corrected with tests that failed before: a person stored twice is now joined into one record with the whole history (before, the old record was only put aside, and a complaint or deletion did not see it); a machine's unclear notice is held but is no answer; address links, contract rows, initials taken for firms, error codes. Not changed: people released before the mark "answer read" existed can stay at the limit of three messages; no real contact ever existed, and it errs towards silence. Known gap: if a live database that was never updated holds a person twice and is used for a restore, a hold set there after the backup on the old record is not carried over (a company hold and an opt-out are).
Own check with the advisor: an unrelated consent row could switch off the proof of a consent; corrected before any use. A bought list blocks a contact for good.
Full check seed 114: 1166 tests and chaos passed. The first run had one failure, a time limit (stop within 4 s took 5.8 s) while other programs used the machine; alone it took 3 s and the second full run passed. The limit was not changed.

Fourth independent review (9305770..03f0eba): 9 findings, all corrected (`test_sixteenth_review.py`). Two were ways past the new checks before a live send, which is switched off: a complete but unrelated consent hid an unproven one, and a restore lost the mark of a bought list. Also: a send with unknown result is named on the page, `/v1/today` no longer compares all companies (it took seconds), a joined person keeps releases and answers, and the gap named above for a live database that was never updated is closed. A subject like "Out of office software" with a question in the text is no longer taken for a machine. These corrections are not reviewed by anyone else.
Full check seed 115: 1177 tests and chaos passed.

Origin and consent on the page: under "Bu kişi hakkında ne tutuluyor?" a person enters where a contact was found and which consent exists, and sees whether the record is complete. New: one consent can be ended without blocking the person (`POST /v1/consents/{id}/end`); before, a consent entered by mistake could only be ended by an opt-out. An ended consent is never opened again, and a message prepared with it does not leave (`test_proof_form.py`). Tried in a browser with invented data.
Full check seed 116: 1183 tests and chaos passed.
`scripts/measure_replies_v2.py` was written before the new blind reply set existed; the set is still being written.

Fifth independent review (03f0eba..109f7e9): 6 findings, all corrected at bba2b33 (`test_seventeenth_review.py`). The worst was old: after a restore with a live database that had never been updated, an opt-out stored under an old hash no longer stopped the person. Two came from the corrections before: a notice known only by its subject reset the limit of three messages, and one company could be counted twice. These corrections are not reviewed by anyone else. Full check seed 117: 1201 tests and chaos passed.

## Reply rules, second blind measurement
240 invented replies (de, fr, en, tr, 60 each) by two agents of the same model family as the one that wrote the rules, who saw no rules; some with headers and quoted originals. Set frozen at 562f3e1 (SHA-256 a4ef0206, b2d23e56), script fixed at d7fd1c3 before the set existed, measured once at bba2b33. Only totals were printed; the texts are still unread. Now that the totals are known the set only guards against getting worse; a fresh number needs a fresh set. The rules were changed between freezing and measuring, from the review findings only. The numbers of the first set describe older rules and other labels and cannot be compared line by line.
| True meaning | Blocked for good | To a person | Draft of an answer | Taken for a machine |
|---|---|---|---|---|
| wants no more mail (56) | 5 | 51 | 0 | 0 |
| declines (32) | 2 | 27 | 3 | 0 |
| interested (56) | 0 | 52 | 4 | 0 |
| later (24) | 0 | 23 | 1 | 0 |
| unclear (32) | 0 | 32 | 0 | 0 |
| mail system (40) | 0 | 29 | 0 | 11 |

None of the harmful errors defined beforehand occurred: no refusal was answered or taken for a machine, nobody interested was blocked. With 56 refusals, 0 errors still allows a true rate up to about 5 %. Three declines would have got a draft; a draft is never sent without a person.
The price: 214 of 240 (89 %) go to a person. The rules are a safe net, not an automation; sorting needs a language model (D-02). Labels were not checked by native speakers or a second labeller; the authors marked 24 labels as doubtful.

What this measurement does not show: only the sorting was measured, not what follows. Counted afterwards (total only): of the 29 notices that go to a person, 19 look like a real answer to the rules, so a release would have reset the limit of three messages. No rule was added for them. Instead the person who ends the wait says whether a person or a mail system wrote (`written_by`, `test_who_wrote.py`). In 15 rows the quoted original stood with its ">" marks, in production the stored text is used, so the handling of quoted originals was not really measured.

One consent decides at the gate and at the proof (`policy.deciding`): the basis that carries furthest, because one sufficient basis is enough; its proof is the one that is asked for. Before, the order between two weaker bases was left to the database. A send that gave no result for two minutes is now listed as unknown.
Full check seed 118: 1212 tests and chaos passed. Not reviewed by anyone else: d7fd1c3, bba2b33 and this commit.

Sixth independent review (109f7e9..7a7ce78): the corrections of the fifth hold except one line of the today list; no way past the proof of consent was found (322,947 mixes in a model, 45 on the database). 4 findings, all corrected: what a mail system certainly wrote can no longer be released as a person's answer (that would have lifted the gap and the limit), a company is matched by its messages and never by its name, and only the last reply changes its count. Ending a consent at the same moment as a send was not tried by the reviewer.
Full check seed 119: 1219 tests and chaos passed.

## Feedback to the product (CME-REQ-033)
A person who has read an answer or had a talk chooses one of eight fixed reasons (master document, M17) at the opportunity; the customer's text is not stored. Together with the requirements that found companies do not meet, `GET /v1/products/{id}/feedback` and the bridge tool `get_product_feedback` give counts of companies: test and real data apart, lost value by currency, "pattern" only from 10 companies and 30 percent. Notes stay on the page and never reach an agent. A line marked as done comes back when it is heard again. Nothing in the product changes by itself. Looked at in a browser with invented data.
Defect found on the way: the diagnosis counted all products together, so a product that was blocked completely disappeared beside a larger one, and test data could hide real data (`test_diagnosis_by_product.py`, 4 tests failed before). Corrected.
From the round before: a notice whose headers prove a machine is marked `machine_notice` (before `unclear_notice`; one expected value in `test_fifteenth_review.py` was changed for it). Known limit: a person's answer that the rules take for an absence notice without such headers cannot be turned into an answer by a click; in the blind set this did not happen.
Full check seed 120: 1 failure (a test counted 13 bridge tools, there are 14 now). Seed 121: 1237 tests and chaos passed. Not reviewed by anyone else: 7491403 and this commit.

## Domain pause and unclear sends (22 December)
A refusal for policy reasons (5.7.x) now stops every mailbox of the domain in this workspace, with the domain above and those below; a new mailbox of a stopped domain starts stopped. A person ends each pause. Sister subdomains are not recognised (that needs the list of public suffixes), and other refusals stay with the one mailbox (`test_domain_pause.py`, 4 of 6 tests failed before).
A send without an answer now holds its mailbox (`SENDER_RESULT_UNKNOWN`). A person who has looked into the mailbox says on the page whether the message is there; "not there" is refused in the first 15 minutes, and nothing is sent by it (`test_unclear_send.py`, 7 tests failed before). Tried in a browser with invented data: the too early answer, both answers, the wording of the domain pause.

Seventh independent review (7a7ce78..e0dece8): the corrections of the sixth hold. 7 findings, all corrected (`test_eighteenth_review.py`, 9 tests failed before): free text in the field "language" reached the agent's summary, a decision about test data also closed the line of real data, a restore lost feedback written after the backup, money of the test time appeared as real, a diagnosis named a product that was fine again, notes stayed after a person was deleted, two strangers with one company name were one line. CME-REQ-033 is back to in_progress: effort is not recorded.
Four older tests were given two mailboxes, two domains or their own data, because they relied on one mailbox sending on after an unclear send, on one domain staying partly open after a refusal, or on no other test leaving invented hashes; what they check is unchanged.
Advisor on this commit, all shown by failing tests first: ending an older pause (a complaint, say) freed a mailbox of a refused domain; a send whose worker had died did not hold the mailbox and could not be settled; requirement names outside plain English letters all became "OTHER". Corrected. A restore keeps the whole domain stopped (that held already).
Known limit: when a person is deleted, a note is emptied only where a message links the person to that opportunity.
Full check seed 122: 1 failure (`test_fourth_review.py`, one mailbox for two sends, see above). Seed 123: 1266 tests and chaos passed. Not reviewed by anyone else: this commit.

## Return date from an absence notice (22 December)
The day in an absence notice (de, en, fr, tr) is read by rules and proposed; it has no effect by itself. The person who ends the wait accepts, changes or empties it. A decided day (`contacts.not_before`, at most one year ahead) holds every message to this person at both gates (`PERSON_AWAY`), survives a restore and can be changed or ended under "what is stored about this person". Days that can be read in two ways (03/04/2027), weekdays, past days and quoted text give no proposal. The texts in `test_away.py` were written by the author of the rules: this is no measurement of how often real notices are read correctly. Tried in a browser with an invented person.
Full check seed 124: 1307 tests and chaos passed. Not reviewed by anyone else: this commit.

## Eighth independent review (e0dece8..88e2b4e): the findings as they were reported on 22 December; corrected on 23 December, see below
The internal disk ran full at 23:02 on 22 December; the test database stopped. Reported by the reviewer as reproduced, not yet repeated here:
1. A 5.7.x refusal of a mailbox that is already paused (a complaint, say) is recorded nowhere: a new mailbox of the domain starts free, and ending the complaint frees the first one.
2. A send waiting behind an unclear one still goes out (2 provider calls instead of 1 in 5 of 6 trials): the lock is released before the unclear result is written.
3. The rewritten diagnosis sentence can be false for products below 10 companies.
4. A rule of one recipient group (5.7.133, "not allowed to post to this list") stops the whole domain. Too careful, not dangerous.
5. Migration 039 moves decisions about real data to test data. 6. A restore with a live database from before 039 drops later feedback.
So the two sentences "a new mailbox of a stopped domain starts stopped" and "a send without an answer now holds its mailbox" above are not fully true.
The faster duplicate search was not committed that evening; see the next section.

## Duplicate search by keys (23 December)
The search for doubled companies no longer asks about every pair. It collects pairs by keys (official number, web address, the same words, the same letters, nearly the same spelling, one name inside the other) and asks `match()` only about these; `test_duplicate_search.py` holds this against every pair on 12 invented lists of 260 records, with the same result. So the newest 3000 of a country are compared instead of 500 (mixed invented names: 0.33 s, before 0.47 s for 500).
Limits, because 3000 records with one web address are 4.5 million pairs; the first attempt without limits filled memory and disk on 22 December: 200,000 pairs for a country, 20,000 for one shared key, 1.25 million spellings held against each other. When a limit is reached, the page says that the list may be incomplete, and the official number is looked at first. (Corrected on the same day: the newest are judged first, but that all pairs of the newest 500 are judged is not promised any more, since judging stops after 3 seconds of computing for the whole list. The first figure, at most 1.04 s, was true for short names only.)
Known limit: the names are invented and built by the author of the keys. This shows that the keys lose no pair that `match()` accepts; it does not show how well `match()` itself recognises real companies.

## Eighth review corrected (23 December)
All six findings were repeated here by a test that failed first (`test_nineteenth_review.py`, 11 of its 15 tests failed before), then corrected.
1. One mailbox, two reasons to stop. A reason that comes while the mailbox is stopped already is now written behind the first one (`sender_profiles.also_paused`, migration 041) and takes its place when a person ends the first pause; before, it was written nowhere. This holds for a refusal of the domain during a complaint (the reported case), for a complaint during a pause for undeliverable addresses, and for the pause after a restore. One more undeliverable address, or the same reason again, is no second pause; the refusal counts once for a mailbox, whether it was hit itself or through its domain. The page says that another reason waits. So "a new mailbox of a stopped domain starts stopped" is true now also when the refused mailbox was stopped before.
   Changed on purpose: a mailbox that waited under an older pause when its domain was refused now always needs its own second release. Before, it became free with the first release if the refused mailbox had been released earlier.
2. A send without an answer is written down while the mailbox is still locked, so the message that waits at that lock finds it and does not go (`operations.execute`). Repeated with two messages placed by events, not by timing: before, the provider was called twice.
   Known limit, tried and confirmed: a provider that hangs beyond its deadline. After 15 seconds the server ends the waiting session, the lock is free, and the next message of this mailbox goes out although the first one has no result; the same holds for a worker that dies while sending. Only after two minutes does such a send hold its mailbox. Closing this needs a mark that survives the session; built on the same day, see "A mark on a send that has started" below.
3. The sentence of a finding that stays open no longer says "less than 30 percent of each product", which was false for products with fewer than 10 companies. It gives the count and says that no product alone shows a pattern.
5. Migration 042 gives a decision from before migration 039 back to the real data where its line had real data and no test data. Where both existed nobody can tell which was meant: it stays, and the line of real data is shown as open once more.
6. A restore beside a live database from before migration 039 now keeps the reasons and decisions recorded after the backup. Such decisions count as test data (as in 5, but without the correction: the line may be shown as open again).
4. A refusal that only says that the recipient (a group, mailbox, public folder or mail user) takes mail from its own organisation or its own list stops the one mailbox and no longer the domain: exactly the codes 5.7.12, 5.7.124, 5.7.13, 5.7.133, 5.7.134, 5.7.135 and 5.7.136, read on 23 December 2026 in Microsoft's list of non-delivery reports (page updated 25 August 2026, read through a fetch agent that quoted it). Known limit, kept on purpose: the words of a report decide nothing. "5.7.1 you are not allowed to post to this list" has the same code as "5.7.1 rejected by policy" and still stops the domain; a wrong exception would let a refused domain go on sending.
Not looked at again by anyone else: everything in this section and the duplicate search.
Full check seed 125: 1329 tests and chaos passed.
Full check seed 126, with finding 4: 1340 tests and chaos passed.

## Sample ratio check for experiments (23 December)
Companies are put into two groups with the same chance. If what is left of the groups differs in size more than chance explains (chi-square, below 1 in 1000), `experiments.evaluate` now answers `invalid` with `SAMPLE_RATIO_MISMATCH` and says nothing about the effect; safety and quality are still named first. Fewer than 20 companies in all are not judged. `test_sample_ratio.py`: 8 of 11 tests failed before.
Known limits: `evaluate` is still a library that only tests call, no experiment runs in the service. Looking at a running experiment several times raises the chance of a false result; intervals for that (sequential) are not built.

## A mark on a send that has started (23 December)
Just before the provider is called, a connection of its own writes down that the send has started (`operations.sending_since`, migration 043); the sending transaction empties the mark as soon as an answer is there. If the sending session ends without a result, because the provider hangs beyond its deadline or the worker dies, the mark stays, and the next message of this mailbox, which gets the lock of the mailbox then, finds it and is held (`SENDER_RESULT_UNKNOWN`) at once. Before, it went out, and the mailbox was held only after two minutes. If the mark cannot be written, the provider is not called. `test_send_mark.py`: 5 tests, all failed before; the hanging provider is tried with a real session that the server ends.
The rule is asked only by whoever holds the lock of the mailbox. The first gate, the list for the person and "what did you see in the mailbox" keep the two minutes, because without the lock a marked send may simply be on its way.
Known limits: a worker that dies after the operation was set to "dispatched" and before the mark holds the mailbox only after two minutes; nothing was sent then. The page lists a send that lost its session only after two minutes, or when its worker reports; until then held messages name the reason, and the list shows no row to settle.
From the list of things the eighth review suspected: when the person of a send without an answer is deleted, the daily list and the page now name the mailbox and the time of the send instead of "?" (`test_nineteenth_review.py`, 2 tests failed before). The recipient stays deleted.
Full check seed 127: 1358 tests and chaos passed. Not looked at by anyone else: this section and the sample ratio check.

## Ninth independent review (74b5642..53a2e80), corrected on 23 December
The reviewer tried 250 random orders of pauses, 1200 lists against the duplicate keys and 18 sends at once, and found no fault there. Six findings, two of them brought in by that day's corrections. Tests in `test_twentieth_review.py`; the first run of them was stopped because the disk filled again, so they were run afterwards against the code of a7facd5: all 14 failed there (the test of long names was left out of that run).
1. A restore beside a live database from before migration 041 copied the pauses and lost which refusal waits behind them: ending a complaint freed a mailbox of a refused domain. The restore now works it out again as 041 does.
2. The exception for a rule of one recipient (finding 4 of review 8) let a real refusal through when its code stood before a full stop, in a quoted line or in another written form. Now any other 5.7 number anywhere in the report stops the domain, and a code at the end of a sentence is read as a code.
3. A restore beside a live database between 039 and 041 undid the correction of old decisions (042). The restore repeats it.
4. Migration 042 could put an old decision about "did not meet a requirement" on real data that nobody had looked at, because it judged by today's companies. Migration 044 takes all of these back to test data; their lines of real data are open again. Decisions about a recorded reason stay corrected.
5. The sentence of an open finding counted assessments and called them companies, and was false for a product with test data and real data. It now says "assessments" and names the two kinds of data.
6. The duplicate search could take 13 to 29 seconds for long names: the number of pairs was limited, not their cost. Judging the pairs of one country now stops after 3 seconds of computing, the newest first, and the result says that it is incomplete. The sentence "at most 1.04 s and 106 MB" above was true for my data only; measured now with 3000 long invented names: 3.5 s, 79 MB.
Older than the range, corrected too: after "not there" a person can still say "sent"; a check with the provider reports what a person settled meanwhile.
Not corrected: a report whose only code also stands in our own message gives no code, so its mailbox is not paused (the rule that our own quoted text decides nothing).
The sentence "The only provider that exists (sandbox)" was loose: `integrations/graph.py` holds a second one that is connected nowhere.
Full check seed 128: 1370 tests and chaos passed. Not looked at by anyone else: this section, the send mark and the sample ratio check.

## After the advisor's look at 61b52a2 (23 December)
- Migration 044 had the same hole as finding 3 of review 9: a restore copied the live rows after it and brought the moved decisions back. The restore now repeats each data correction (042, 044) after its copy; a new migration that corrects these tables needs its line in `backup._make_safe`.
- A mailbox that was stopped after the backup did not exist in the restored copy, so its stop and the stop of its domain were gone (the reviewer suspected it; repeated here). The restore now takes over the rows of stopped or revoked mailboxes.
- The 3 seconds of the duplicate search now count once for the whole list, not for each country.
Suspected by the reviewer, not tried: if the database confirms a commit and the client sees an error, `communication.unknown` could be written twice.
For the next reviewer (a7facd5..this commit are unreviewed): the send mark when `_mark` changes no row; the money after "not there" followed by "sent"; the changed pattern for codes reaching `classify`, which was measured blind before the change.
Full check seed 129: 1373 tests and chaos passed.

