# Design: sources, contacts, score, sending (22 December 2026)

Reports: `docs/research/2026-12-22-*.md`. An agent report is no proof. What is marked **read** was read again at its primary source on 22 December 2026.
Fixed limits from the specification: no paid service, no real e-mail and no new credentials without the user; a score never gives permission.

## 1. Sources: what is read, from where, how

| Source | Need | Terms | State |
|---|---|---|---|
| TED | tenders EU | read earlier | active |
| Find a Tender (UK) | tenders GB | Open Government Licence v3, **read**: commercial reuse, name the source, personal data not covered | active |
| Brønnøysund (NO) | companies NO | NLOD 2.0, **read**: name the source, personal data needs its own basis | active |
| Zefix data on LINDAS (CH) | companies CH | opendata.swiss "Open use. Must provide the source", **read**: commercial use allowed | active |
| GLEIF, Lever | identity, jobs | as before | active |
| simap.ch | tenders CH | data terms not found (specification says "proprietary"; terms page 404) | review: not read |
| recherche-entreprises (FR) | companies FR | licence of the data not explicit | review: not read |
| Personio, Greenhouse, Ashby | jobs | no reuse terms found | review: not read |
| Apollo, Hunter, Apify, Clay, Lusha | contacts | paid or registration | decision of the user |

Rules for every adapter:
1. A field is named, never guessed. An unknown notice type is `schema_drift`, not an open call.
2. **Find a Tender**: the filter `stages=tender` leaves out corrections and cancellations (seen on real data). So a search only finds candidates; the state of each comes from the full history of its procedure. There is no word search: the notices of the period are read and filtered here.
3. A search that was not read to its end says so (`incomplete`). It never counts as "no demand".
4. Contact names, mail addresses and telephone numbers in answers are not stored. Sole traders (NO `ENK`, CH `0101`) are left out: their company data is personal data.
5. A register proves that a company exists. It gives no demand, so such a company stays at `research_demand`.

## 2. Contacts and addresses
Levels stay apart: `format` < `domain accepts mail (MX)` < `mailbox confirmed` ; `catch-all` and `unknown` are their own answers. Only the existing status `verified` passes the send gate, and neither format nor MX may set it. No free service can confirm a mailbox, so this needs a paid verifier (a user decision) or an answer from the person. MX look-ups are new outside traffic and stay off.
Role addresses first. Each address needs its source link and the day it was read (GDPR art. 14: the source is named in the first message).

## 3. Score
Order only, never permission. It is computed after the hard gates and `guardian/policy.py` never reads it. Axes from the specification: product fit, problem evidence, buying signal, commercial value, data confidence, feasibility. Four groups (A to D) with the reasons shown and an unknown axis shown as unknown, not as zero. The weights are start values. No calibration code until there are about 100 positive outcomes.

## 4. Sending
Interface `prepare / execute / reconcile`; first adapter Microsoft Graph, against a fake server only. The immutable draft id is stored before sending. No answer means `outcome_unknown`; "not found yet" never leads to a second send. Live sending stays denied by the Guardian.
Instantly has no call for one exact new message, so it does not fit "a person approves each text". Gmail's API policy forbids unsolicited commercial mail.
Ramp and stops (own start values, not calibrated, no official source for them): domain younger than 30 days 0; then 3, 5, 8, 12 new messages a day by week, 15 in weeks 5 and 6, at most 20 to 25. One complaint, two hard bounces within 50 messages or a 5.7.x refusal pauses the sender. A pause ends only by a person. The daily limit never rises by itself above what a person confirmed. No warm-up network (Spamhaus lists senders that use one).

## 5. Country rules
AT, IT, ES and NL are added as consent countries: this can only forbid. GB (company bodies) and FR (professionals) would open a path, so a person has to confirm them; PECR reg. 2, 22 and 23 and the CNIL page were **read** and support it. SE and every other country stay unknown, which means review. CH "approved but sent by software": question for a lawyer.

## Order
A. register adapters (NO, CH). B. Find a Tender. C. country rules. D. score groups. E. sending interface with fake server, ramp and stops. Each part: tests, one real read, commit.
