<!-- Report of a research agent on deliverability, law and scoring, 22 December 2026, unchanged. An agent report is no proof: what the engine relies on was read again, see docs/decisions. Not legal advice. -->

**Cold e-mail engine: rules and evidence (checked 2026-12-22). Not legal advice.**
Marks: P = primary, V = vendor, W = weak, D = my derivation. Pages were mostly read through a summarising fetch tool, so check statute wording before hard-coding it.

**Main result:** with no consent on file, block DE, AT, IT, ES and (by default) NL. UK corporate bodies, FR and US are open with conditions. CH and SE need a legal decision.

## 1. Provider rules

| Rule | Applies at | Source |
|---|---|---|
| Google: SPF or DKIM, TLS, matching PTR and A/AAAA, DKIM ≥1024 bit (2048 advised). Spam rate <0.10%, never ≥0.30% | All senders | P [81126](https://support.google.com/a/answer/81126?hl=en) |
| Google: SPF + DKIM + DMARC, From aligned with SPF or DKIM. RFC 8058 one-click unsubscribe (HTTPS; mailto not enough) for marketing mail | ~5,000/24 h to personal Gmail per primary domain; status is permanent | P [FAQ](https://support.google.com/a/answer/14229414?hl=en) |
| Google: rules cover personal Gmail, not Workspace recipients. Rejections ramped up from Nov 2025. Mitigation only after 7 consecutive days <0.3% | – | P same FAQ |
| SMTP 4.7.28: pause ≥10 min, retry on one connection | All | P 81126 |
| Postmaster Tools may omit data on low-volume days, so the spam rate may be unavailable to you | Low volume | P [link](https://support.google.com/a/answer/14668346?hl=en) |
| Yahoo: spam <0.3%, SPF or DKIM, forward and reverse DNS | All | P [link](https://senders.yahooinc.com/best-practices/) |
| Yahoo: SPF + DKIM + DMARC (≥p=none), list-unsubscribe (RFC 8058 preferred, mailto accepted), honour in 2 days | Bulk, no number given | P same |
| Outlook.com: SPF and DKIM pass, DMARC ≥p=none aligned | ≥5,000 to MS consumer services per From domain | P [support](https://support.microsoft.com/en-us/outlook/fix-ndr-error-550-5-7-515-in-outlook-com) |
| Outlook.com, conflict: support page says reject (550 5.7.515); [blog](https://techcommunity.microsoft.com/blog/microsoftdefenderforoffice365blog/strengthening-email-ecosystem-outlook%E2%80%99s-new-requirements-for-high%E2%80%90volume-senders/4399730) says junk from 5 May 2025, rejection date open | – | P |
| Exchange Online: 10,000 recipients/day and 30 messages/min per mailbox; onmicrosoft.com domain 100 external/day | Per mailbox / tenant | P [limits](https://learn.microsoft.com/en-us/office365/servicedescriptions/exchange-online-service-description/exchange-online-limits) |
| The planned mailbox external-recipient limit was cancelled 6 Jan 2026 | – | P [link](https://techcommunity.microsoft.com/blog/exchange/exchange-online-canceling-the-mailbox-external-recipient-rate-limit/4483498) |
| Tenant external limit: 500 × licences^0.7 + 9,500 per day (1 licence = 10,000) | Tenant | P [link](https://techcommunity.microsoft.com/blog/exchange/introducing-exchange-online-tenant-outbound-email-limits/4372797) |
| New tenant: 10% of that quota to day 30, 25% days 31–60 | Tenant age | Mirror of MS notice [MC1454397](https://mc.merill.net/message/MC1454397) |
| Trial tenant, conflict: 500/day (blog, MC) vs 5,000/day (Learn). Use 500 | Trial | P |
| Workspace paid: 2,000 messages/day, 3,000 external recipients/day (2,000 unique). Trial: 500. Full limits need ≥$100 paid and can take 75 days | Per user | P [link](https://knowledge.workspace.google.com/admin/gmail/gmail-sending-limits-in-google-workspace?hl=en) |

At low volume only the "All" rows bind. Implement the bulk rows anyway; it is cheap.

## 2. Warmup and reputation

| Finding | Source |
|---|---|
| Spamhaus: services that simulate opens, clicks or replies get the IP or domain listed. Avoid sending within 30 days of registration. Bounces <5%. No purchased or harvested lists. Bulk mail only to confirmed opt-in. No cousin domains; use subdomains | P [link](https://www.spamhaus.org/sender-guidelines/) |
| M3AAWG (Aug 2026): artificial warming "not recommended and may be illegal". About 6 weeks average ramp. Subdomain, not cousin domain. Regards cold e-mail as abusive | P [PDF](https://www.m3aawg.org/sites/default/files/doc_files/m3aawg-sender-best-common-practices-aug-27-2026.pdf), [position](http://m3aawg.org/M3AAWGPositionOnColdEmail) |
| Validity Heatwave: a domain seen in synthetic warming is listed permanently; outreach alone does not list it | P [policy](https://lookup.validity.tools/listing-policy) |
| Google made GMass end its warmup (closed 31 Jan 2023) or lose Gmail API access. I found no Google text naming warmup | V [GMass](https://www.gmass.co/blog/warmup-shutting-down/) |
| Gmail API policy bars unsolicited commercial mail and using multiple accounts to bypass limits | P [link](https://developers.google.com/workspace/gmail/api/policy) |
| Microsoft (Dynamics): 4–8 weeks, start with engaged recipients | P [link](https://learn.microsoft.com/en-us/dynamics365/customer-insights/journeys/warmup-process-email-marketing) |
| Amazon SES: bounces <2%, complaints <0.1% | P [link](https://docs.aws.amazon.com/ses/latest/dg/reputationdashboardmessages.html) |
| Hunter, 31M e-mails: 7.4% replies without open tracking vs 4.4% with (correlation only) | V [link](https://hunter.io/the-state-of-cold-email) |

**Conclusion:** do not build or buy a warmup pool. I found no controlled evidence that pools help, and there is explicit listing risk.

**Proposed ramp (D/W: no primary source gives per-mailbox numbers; the counts are my choice):**

| Period | New mails per mailbox per day |
|---|---|
| Domain age <30 days | 0 cold; normal real correspondence only |
| Week 1 / 2 / 3 / 4 | 3 / 5 / 8 / 12 |
| Weeks 5–6 | 15–20 |
| After | Cap 20–25 incl. follow-ups; never double day to day |

**Stop rules (D; percentages are untestable at this volume):**
- One complaint in 333 mails is already 0.3%. Any complaint: pause and review.
- 2 hard bounces in the last 50 mails: pause and re-verify addresses. Suppress every hard bounce at once.
- Any 5.7.x or blocklist hit: stop the domain. 4.7.28: back off as above.

**Defaults (D):** one mailbox on a subdomain of the real brand domain, no open pixel, no shortened links.

## 3. Law on a first unsolicited mail

| Country | Role address | Named employee | Provision and source |
|---|---|---|---|
| DE | Consent | Consent | UWG §7(2) no. 2, express consent; B2B not exempt. P [statute](https://www.gesetze-im-internet.de/uwg_2004/__7.html), [IHK](https://www.ihk-muenchen.de/ratgeber/recht/werbung-fairer-wettbewerb/marketing-per-email-telefon-brief-etc/). One mail can suffice: BGH I ZR 218/07 [link](https://lexetius.com/2009,2183) |
| AT | Consent, incl. office@ | Consent | TKG 2021 §174(3); fine to €50,000; check ECG list. Asking for consent by mail or phone is also barred. P [RIS](https://www.ris.bka.gv.at/NormDokument.wxe?Abfrage=Bundesnormen&Gesetzesnummer=20011678&Paragraf=174), [WKO](https://www.wko.at/dsgvo4kmu/datenschutz-direktwerbung) |
| CH | **Unclear** | **Unclear** | See below |
| UK | Allowed if corporate body | Allowed under PECR; UK GDPR applies | PECR reg. 22 covers individual subscribers only. **Sole traders and some partnerships need consent.** P [reg. 22](https://www.legislation.gov.uk/uksi/2003/2426/regulation/22), [ICO](https://cy.ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/business-to-business-marketing/) |
| FR | Allowed (CNIL: outside these rules) | Allowed if relevant to the job, person informed, easy opt-out | P [CNIL](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique) |
| NL | Consent by default | Consent by default | Tw art. 11.7. Exempt only if the address was designated **and** published for such mail; an ordinary info@ should not be assumed to qualify. P [Stb. 2021, 103](https://zoek.officielebekendmakingen.nl/stb-2021-103.html) (amending act, not current consolidation) |
| IT | Consent | Consent | Codice art. 130. May 2026: €1,500 fine and deletion order for a B2B sender using 2,500 Apollo contacts on legitimate interest. P [decision](https://www.garanteprivacy.it/home/docweb/-/docweb-display/print/10263918), [guidelines](https://www.garanteprivacy.it/home/docweb/-/docweb-display/print/2542348) |
| ES | Consent | Consent | LSSI art. 21; "recipient" includes legal persons. Fines to €30,000, serious to €150,000. P [BOE](https://www.boe.es/buscar/act.php?id=BOE-A-2002-13758) |
| SE | Consent rule (§19) covers natural persons only; opt-out address required (§20) | **Unclear** (only a legal Q&A site says allowed) | P [MFL](https://www.riksdagen.se/sv/dokument-och-lagar/dokument/svensk-forfattningssamling/marknadsforingslag-2008486_sfs-2008-486/) |
| US | Allowed | Allowed | CAN-SPAM, no B2B exemption: true header and subject, postal address, opt-out open 30 days and honoured in 10 business days, up to $53,088 per mail. P [FTC](https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business) |

**CH detail.** UWG art. 3(1)(o) bars "Massenwerbung" (mass advertising) without prior consent, correct sender and free opt-out ([text, 2012 consolidation](https://fedlex.data.admin.ch/filestore/fedlex.data.admin.ch/eli/cc/1988/223_223_223/20120701/de/pdf-a/fedlex-data-admin-ch-eli-cc-1988-223_223_223-20120701-de-pdf-a.pdf)).
- BAKOM sets no numeric threshold ([link](https://www.bakom.admin.ch/de/spam)).
- The Fairness Commission (self-regulatory) treats *automated sending* as decisive even for few recipients; manual sending is not mass ([summary](https://datenrecht.ch/en/slk-entscheid-nr-172-20-zum-spamverbot/)).
- Nothing I found says whether human approval before an automated send counts as manual. Safest: a person writes and sends each mail individually.
- nFADP: inform the person ([EDÖB](https://edoeb.admin.ch/en/duty-to-provide-information)); processing against an express objection breaches personality rights (art. 30, [text](https://prighter.com/resources/laws/swiss-fadp/fadp/chapters/chapter-5)).

**GDPR (named people):**
- Art. 6(1)(f): recital 47 says direct marketing *may* be a legitimate interest ([link](https://gdpr-info.eu/recitals/no-47/)). It does not override national e-mail consent rules.
- [Art. 14](https://gdpr-info.eu/art-14-gdpr/): give the notice, including the data source, at first contact and within one month at latest.
- [Art. 21](https://gdpr-info.eu/art-21-gdpr/): objection is absolute; state the right clearly and separately in the first message.

**Imprint:** DE [DDG §5](https://www.gesetze-im-internet.de/ddg/__5.html) items (name, address, legal form, representative, e-mail, register number, VAT ID) apply to commercial digital services. Putting them in every mail is a sensible default (D).

**Other channels:**

| Channel | Rule |
|---|---|
| Letter | DE: generally allowed unless objected (IHK). AT: allowed on legitimate interest with Art. 14 notice enclosed (WKO) |
| Phone DE | Needs at least presumed consent, read strictly; true cold calls unlawful (IHK) |
| Phone AT | Prior consent always, fine to €100,000 (WKO) |
| Phone CH | Human caller, listed number, respect directory star entry ([BAKOM](https://www.bakom.admin.ch/de/wann-ist-der-massenversand-erlaubt)) |
| Phone UK | Screen TPS, CTPS and own list (ICO) |
| Phone FR | B2B on legitimate interest with opt-out ([CNIL](https://cnil.fr/fr/prospection-commerciale-par-telephone-hors-automate-dappel-quelles-sont-les-regles)) |
| Phone US | Most B2B calls exempt from the TSR ([FTC](https://www.ftc.gov/business-guidance/resources/complying-telemarketing-sales-rule)) |
| Tender answer, reply to own request | Logically solicited (D); not researched |

**Code fields needed:** country, legal form, address type, consent proof, source URL, objection flag. Unknown legal form = treat as individual.

## 4. Scoring

| Evidence | Numbers | Mark |
|---|---|---|
| Harvard field experiment, 7,002 school leaders | 49 words: 4.8% clicked the survey; 127 words: 2.7% ([PDF](https://www.hks.harvard.edu/sites/default/files/HKSEE/HKSEE%20PDFs/Write%20shorter%20messages.pdf)) | Independent; not sales |
| Name in subject, randomised | Leads 0.39%→0.51% ([Stanford](https://www.gsb.stanford.edu/faculty-research/publications/personalization-email-marketing-role-non-informative-advertising)) | Independent; e-mail ads, not B2B cold outreach |
| Sales.co, 1.19M mails | Per recipient: 2.67% any reply incl. auto, 0.70% human, 0.24% interested. 74% of human replies came from mail 1, 20% from mail 2 ([link](https://sales.co/research/cold-email-response-rates)) | V |
| ReplyLead, 115 campaigns | Median 2.12% per lead **incl. auto-replies** ([link](https://replylead.com/cold-email-benchmarks.html)) | V, one operator |
| Instantly 2025 | 3.43% replies per mail sent; 58% from step 1; advises 4–7 steps, <80 words ([link](https://instantly.ai/cold-email-benchmark-report-2026)) | V |
| Hunter 2025 | 4.5% per recipient; best at 3 messages total; 21–50 recipients 6.2% vs 500+ 2.4% | V |
| B2B lead-scoring paper, one firm | Lead source ranked top; AUC 0.989 ([Frontiers](https://www.frontiersin.org/articles/10.3389/frai.2025.1554325/full)) | W: status fields among features suggest leakage |

I found no independent evidence on signal recency or fit weights. Treat these as assumptions to test.

**Rules (D unless linked):**
- Max 3 messages, ≤80 words. Stop on any reply or objection.
- Target metric = *human interested reply per recipient*; exclude auto-replies.
- Score bands by smoothing: rate = (a + r)/(a + b + n). Start with Beta(1, 99), i.e. 1% with the weight of 100 leads (an assumption). Show the interval, not only the mean.
- Zero events in n gives a 95% upper bound of about 3/n, so 300 sends without a reply still allow 1%.
- Until about 100 positive outcomes (3,000–10,000 sends at 1–3%), keep hand-set weights and 3–4 bands, not a trained model.
- Send 10–20% at random within the *legally allowed* pool as holdout; validate on later periods.
- Later calibration: sigmoid for small samples, isotonic only above ~1,000, on data not used for training ([scikit-learn](https://scikit-learn.org/stable/modules/calibration.html)).

## 5. NOT verified
- Any controlled test of warmup pools; any Google or Microsoft text naming them.
- Optimal mailboxes per domain, effect of a custom tracking domain, links, or plain text vs HTML.
- Current consolidated texts of Swiss UWG and Dutch art. 11.7; case law on info@ as "published for that purpose".
- nFADP one-month deadline (art. 19) and exclusion of legal entities: search snippet or background knowledge only.
- SE named employees; phone rules for IT, ES, SE; NL phone for companies (ACM covers consumers, sole traders and partnerships).
- Letter rules outside DE/AT; tender and own-request channels; imprint duties outside DE.
- Exact shutdown date of old Postmaster Tools (sources conflict).
- Minimum event counts for calibration (100/200 rule): source page blocked.
- Other EU countries: not researched. Default to block.
- Vendor benchmarks: raw data not checkable.

**Needs the user or a lawyer:** the CH "approved but automated" question, and any sending to CH or SE.
