# Research Registry (21 Dec 2026)

Status: `read` = page read; `snippet` = search result only; `blocked` = no access; `live-probe` = API answered a real request.
Vendor figures are self-reported. None of them is a forecast for this product.

## Law and sender rules
| Topic | Finding | Status | Source |
|---|---|---|---|
| Switzerland | Automated mass advertising by e-mail needs explicit prior consent. Exception: existing customers, same kind of product. Sender must be named, free opt-out. Page does not mention B2B and does not define "mass". | read | https://www.bakom.admin.ch/en/when-is-mass-sending-allowed |
| Germany | E-mail advertising needs express prior consent, also B2B. Presumed consent only helps for phone calls. Existing-customer exception §7(3) UWG. | snippet (chambers of commerce, law firms) | https://www.ihk-muenchen.de/ratgeber/recht/werbung-fairer-wettbewerb/marketing-per-email-telefon-brief-etc/ |
| USA | CAN-SPAM has no B2B exception. True headers and subject, ad identification, postal address, opt-out honoured within 10 business days. | read | https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business |
| UK | PECR corporate vs individual subscribers | blocked (HTTP 403) | https://ico.org.uk/ |
| Gmail | Keep spam rate below 0.10%, never reach 0.30%. 5,000+/day: SPF+DKIM+DMARC and one-click unsubscribe. | read | https://support.google.com/a/answer/81126 |

## Data sources
| Source | Finding | Status |
|---|---|---|
| TED Search API v3 | Anonymous POST works. Fair use: 700 requests/minute per IP. | live-probe, https://docs.ted.europa.eu/api/latest/search.html, https://ted.europa.eu/en/simap/developers-corner-for-reusers |
| GLEIF | Works without key, 28,747 Swiss records, includes the Swiss UID as `registeredAs`. Terms say CC0 (read through a summary, not verbatim). | live-probe, https://www.gleif.org/en/meta/lei-data-terms-of-use |
| Greenhouse / Lever job boards | Public JSON per company board. Terms not read yet. | live-probe |
| Zefix REST | HTTP 401, credentials needed. Vendor page says they are requested by e-mail. | blocked: user decision |
| SHAB | API answers, but robots.txt is `Disallow: /` and the terms page could not be read. | blocked: do not use |
| SEC EDGAR | Not probed: asks automated clients for contact details. | blocked: user decision |

## Competitors and studies
| Source | Finding | Status |
|---|---|---|
| Hunter | 31M e-mails, 4.5% replies per recipient per sequence; no personalisation 3.6%, two custom attributes 5.6%; 21-50 recipients 6.2%, 500+ 2.4%; open tracking on 4.4%, off 7.4% (correlation only) | read, https://hunter.io/the-state-of-cold-email |
| Instantly | 3.43% = all replies / e-mails sent; 58% of replies from step one; best campaigns under 80 words | read, https://instantly.ai/cold-email-benchmark-report-2026 |
| Smartlead | Median 0.74%, contacts per reply; first e-mail under 50 words 1.47% | read, https://www.smartlead.ai/benchmarks |
| Belkins | 0.45% = unique replies / sent, without auto-replies and bounces, 7.53M e-mails | read, https://belkins.io/blog/cold-email-response-rates |
| Clay | Provider waterfall, two credit types since March 2026; empty lookups cost credits | snippet, https://crustdata.com/reviews/clay |
| AI SDR vendors | Reported failure causes: wrong data, deliverability collapse, invented claims. Churn figures come mainly from former 11x employees and are disputed. | read (secondary blog), https://leadgen-economy.com/blog/ai-sdr-cancellation-wave-failure-forensics/ |
| Open Sales Stack | MIT, MCP servers for company research. Candidate for reuse. | read, https://github.com/ekas-io/open-sales-stack |
| opensdr-mcp | | blocked (HTTP 403) |

## Items from the master document
| ID | Status |
|---|---|
| R08 Burhan, Apify + Claude | read. 307 raw, 207 eligible, 96 e-mails found, top 100 selected. **Correction:** 96 is e-mails *found*, not sent. |
| R09 Burhan, meetings | read. 216,000 companies, 5-6% replies, denominator undefined, self-reported. |
| R12 Burhan, sell before building | read. Two landing pages, about 10 personal contacts, honest name/price/date. |
| R10, R11, R13 | pending |
| R14-R17 videos | pending, transcripts not obtained |
| R18 channel inventory | pending |
| R19 TrustMRR | 28 of 100 company pages read, see below. |

## What this changes in the design
1. Every rate carries its denominator. Published reply rates differ about tenfold (0.45% to 4.5%) mainly by definition.
2. Consent-first jurisdictions (CH, DE) are denied by default. Tenders and inbound come first there.
3. Claim-to-evidence links and a hard block on invented claims address the most reported AI SDR failure.
4. Small segments, short first message, open tracking off: starting hypotheses to test, not facts.

## Second round, same day
| Topic | Finding | Status |
|---|---|---|
| German UWG §7 | Para 2 no 2: advertising by electronic mail without prior express consent is an unreasonable nuisance. Para 3: four conditions for existing customers, all must hold. | read, https://www.gesetze-im-internet.de/uwg_2004/__7.html |
| Swiss UWG Art. 3(1)(o) | Statute text not readable (page needs JavaScript). The BAKOM page stays the source. | blocked |
| TED reuse | Notices can be reused freely, also commercially. Data of natural persons may need clearance. Contact persons are therefore not stored. | read, https://ted.europa.eu/en/legal-notice |
| GLEIF rate limit | Documentation page empty | blocked |
| Greenhouse | GET is public; no terms for third parties found | read, https://docs.greenhouse.io/job-board.html; source stays in review |
| Lever | "These jobs may be scraped by third parties." No GET limit given. | read, https://github.com/lever/postings-api; next adapter candidate |
| R10 Burhan, outreach guide | Law firms 3.5% and 4.1%; e-commerce 13% of 1,083 people; generic small business list 0.8%; about 30,000 e-mails with roughly 8%. Self-reported. | read, https://www.burhankocabiyik.com/blog/reklamsiz-musteri-bulma-soguk-erisim-rehberi/ |
| R11 Burhan, n8n to app | Template JSON to a local app with Claude Code. No data. | read, https://www.burhankocabiyik.com/blog/n8n-mi-claude-code-mu-sablonu-uygulamaya-cevirmek/ |
| R13 Burhan, software factory | Loop from signal to monitoring; human approval point. No data. | read, https://www.burhankocabiyik.com/blog/yazilim-fabrikasi-yapay-zeka-kurucu/ |

### R19 TrustMRR
The tables with figures read from single TrustMRR pages are not part of the public repository: the site's terms restrict rebuilding its data.
Hypothesis for this product: a free, evidence-linked company check could serve as an inbound offer where cold e-mail needs consent (CH, DE).

## 22 December 2026: comparable systems
Four agents; joint table with the state here in `2026-12-22-gap-table.md`, commercial platforms in `2026-12-22-platform-mechanisms.md`. Status of single facts: `read` by an agent unless marked "checked". TrustMRR: 76 profiles read, a sample. Raw pages lie only in `.runtime/tmp/research-*`.
