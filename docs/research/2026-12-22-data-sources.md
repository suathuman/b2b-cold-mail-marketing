<!-- Report of a research agent on data sources, 22 December 2026, unchanged. An agent report is no proof: what the engine relies on was read again, see docs/decisions. Not legal advice. -->

**Tags:** O = official page, 3 = third-party, X = tested by me on 2026-12-22. [n] = source list at the end.

**Bottom line**
- Connect now without an account: simap, Zefix via LINDAS (SPARQL), recherche-entreprises, Brreg, Find a Tender, Contracts Finder, and the public ATS job feeds.
- No verifier I checked works without an account.
- I verified no free source for German or Austrian companies by industry, and no free funding-signal source.

## By need

| Need | No account | Free, needs registration | Paid |
|---|---|---|---|
| (a) Companies | LINDAS/Zefix (CH), recherche-entreprises (FR), Brreg (NO), UK bulk CSV | Zefix REST, Companies House, CVR | Apollo, OpenCorporates |
| (b) Signals | simap, UK tenders, ATS jobs, new companies (Brreg; FR `date_creation`) | SAM.gov, BuiltWith free API | Wappalyzer, BuiltWith |
| (c) Contacts | Role e-mails only: Brreg, simap, UK `contactPoint` | Hunter (50 credits/month), Lusha (40/month) | Hunter, Dropcontact, Apollo |
| (d) Verification | None | Small free allowances | Bouncer, MillionVerifier, ZeroBounce |

## Connect now, free (ranked)

**1. simap.ch (CH tenders)** X, O [1]
- `GET https://www.simap.ch/api/publications/v2/project/project-search`
- Params: `search` (3+ characters), `lang`, `projectSubTypes` (construction, service, supply…), `newestPubTypes` (tender, award_tender…), `cpvCodes`, `orderAddressCantons`, `newestPublicationFrom`, `newestPublicationUntil`, `lastItem`.
- `search` or a quick filter (`projectSubTypes`, `issuedByOrganizations`) is mandatory.
- Response: `projects[]` with `id, title{de,en,fr,it}, projectNumber, publicationId, publicationDate, pubType, procOfficeName, orderAddress{cantonId,postalCode,city}`. Next page: pass `pagination.lastItem` as `lastItem`.
- Detail: `/api/publications/v1/project/{projectId}/publication-details/{publicationId}`
  - Buyer: `project-info.procOfficeAddress{name,contactPerson,phone,email}`, `procurement.cpvCode`
  - Award winners: `decision.vendors[]{vendorName,vendorAddress,price}`
- Reuse terms, 3 only [2]: commercial use and passing on are allowed if you leave texts unmodified, add the notice "This is not an official publication. The data published on the www.simap.ch platform are authoritative.", and do not pass on before 08:00 on publication day. I could not read the official terms.

**2. Zefix via LINDAS (CH companies)** X [3]
- `GET https://ld.admin.ch/query?query=<SPARQL>` with `Accept: text/csv` or `application/sparql-results+json`.
- Working pattern: `PREFIX schema:<http://schema.org/> PREFIX admin:<https://schema.ld.admin.ch/> SELECT … FROM <https://lindas.admin.ch/foj/zefix> WHERE {?c a admin:ZefixOrganisation; schema:legalName ?name; schema:description ?desc; schema:address ?a. ?a schema:addressLocality ?loc}`
- Also seen: `streetAddress`, `postalCode`, `additionalType` (legal form), `identifier` (UID).
- I saw no industry code or headcount. Filter on the purpose text in `description`.
- Names and c/o addresses can identify people.
- The Zefix REST spec says "OGD Open use. Must provide the source" (O [4]). That this also covers LINDAS is my inference. LINDAS publishes fair-use guidance, limits not read [3].

**3. Brønnøysund (NO)** X, O [5]
- `GET https://data.brreg.no/enhetsregisteret/api/enheter`
- Params: `naeringskode, fraAntallAnsatte, tilAntallAnsatte, organisasjonsform, konkurs, fraRegistreringsdatoEnhetsregisteret, page, size`. `(page+1)*size` must be ≤10,000.
- Response: `_embedded.enheter[]` with `organisasjonsnummer, navn, antallAnsatte, epostadresse, hjemmeside, naeringskode1{kode,beskrivelse}, forretningsadresse`.
- Licence NLOD 2.0, no registration. This is the only register tested that returned an e-mail address and website.

**4. recherche-entreprises (FR)** X, O [6]
- `GET https://recherche-entreprises.api.gouv.fr/search`
- Params: `activite_principale, departement, region, tranche_effectif_salarie, etat_administratif=A, ca_min, page, per_page` (≤25).
- Response: `results[], total_results, page, per_page, total_pages`. Per result: `siren, nom_complet, siege{}, tranche_effectif_salarie, date_creation, dirigeants[], finances{year:{ca,resultat_net}}, opposition_diffusion_commerciale, matching_etablissements[]`.
- Limit: 7 requests/s per IP. Send a descriptive User-Agent; honour `Retry-After`.
- **Adapter traps:** `departement=75` returned a company with its head office in 93, so check `siege.departement`. Skip records where `opposition_diffusion_commerciale` is set; that meaning is inferred from the name. `dirigeants[]` is personal data (birth date, nationality), so do not store it by default.
- Licence: data.gouv.fr's site default is Open Licence 2.0. The API spec says MIT, so data rights are not explicit.

**5. UK tenders** X, O [7][8]. Open Government Licence v3 is stated in the responses.
- Find a Tender: `GET https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?updatedFrom=&updatedTo=&stages=planning,tender,award&limit=1..100&cursor=`
- Contracts Finder: `GET https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search?publishedFrom=&publishedTo=&stages=&limit=&cursor=`. A 403 means wait 5 minutes.
- Both: follow `links.next`. Read `releases[].tender{title,description,classification{scheme:CPV,id},value,tenderPeriod}` and `parties[]{name,roles,contactPoint{name,email,telephone}}`.

**6. ATS job feeds.** Each needs the company's slug; none offers cross-company search. No reuse licence is stated on the pages I read.
- Greenhouse X, O [9]: `boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true` → `jobs[]{title,location.name,first_published,updated_at,absolute_url,company_name}`
- Ashby X, O [10]: `api.ashbyhq.com/posting-api/job-board/{name}` → `jobs[]{title,department,location,publishedAt,jobUrl,descriptionPlain}`
- Personio X, O [11]: `{account}.jobs.personio.de/xml` → `position{id,office,department,name,createdAt,applyUrl}`. Best DACH fit (my judgement).
- SmartRecruiters X [12]: `api.smartrecruiters.com/v1/companies/{id}/postings?limit=&offset=` → `totalFound, content[]{name,releasedDate,location,department,industry}`. Worked without a key, but the docs describe key/OAuth access.
- Recruitee, O only [13]: `{company}.recruitee.com/api/offers/` → `offers[]{title,department,published_at,mailbox_email,careers_url}`. My one test slug returned 404.

**7. UK company bulk CSV** O [14]: monthly, free, 470 MB ZIP. Not downloaded; licence not named on the page.

## Free, but the user must register
- **Zefix REST** O [4]: HTTP Basic credentials.
  - `POST https://www.zefix.admin.ch/ZefixPublicREST/api/v1/company/search` with `{name, canton, legalSeatId, activeOnly}`
  - `GET /api/v1/sogc/bydate/{date}` gives daily gazette entries with `mutationTypes`, a good new-company signal.
- **Companies House** O [15]: `GET https://api.company-information.service.gov.uk/advanced-search/companies` with `sic_codes, location, incorporated_from, company_status, size` (≤5000). API key; 600 requests per 5 min.
- **Danish CVR** O [16]: Elasticsearch at `distribution.virk.dk/cvr-permanent/virksomhed/_search`, Basic auth, credentials from the authority.
- **SAM.gov** O [17]: `GET https://api.sam.gov/opportunities/v2/search` with `api_key, postedFrom, postedTo, ncode`; returns `pointOfContact`. Sister SAM APIs give non-federal users without a role 10 requests/day [18]. The figure for this API was not shown.
- **BuiltWith free API** O [19]: technology group counts only; 1 request/s.
- **Hunter free** O [20][21]: 50 credits/month, API included.

## Paid, needs a user decision (ranked)
1. **Verifier, pay as you go, no subscription:**
   - **Bouncer** O [22]: $8 per 1,000, $400 per 100,000; 100 free; never expires; EU-hosted. `GET https://api.usebouncer.com/v1.1/email/verify?email=`, header `x-api-key` → `status, reason, score, domain.acceptAll, account.role`. 1,000/min.
   - **MillionVerifier** O [23]: $39 per 10,000, $89 per 50,000; 100 free; never expires. `GET https://api.millionverifier.com/api/v3?api=&email=` → `result, quality, role, free`.
   - **ZeroBounce** O [24]: 100 free/month; EU endpoint `api-eu.zerobounce.net/v2/validate`. Pay-as-you-go prices on its page conflict ($0.0138/credit vs $39 per 2,000).
   - **NeverBounce** 3: about $8 per 1,000, 12-month expiry; official page blocked.
2. **Hunter Starter: €49/month (€34 on annual billing)**, 2,000 credits; a find costs 1, a verification 0.5 [20].
   - `POST https://api.hunter.io/v2/discover` is free: `industry, headcount, headquarters_location, job_openings`.
   - `GET /domain-search?domain=&type=generic` returns role addresses.
   - Header `X-API-KEY`. You are an independent GDPR controller; building a competing service is barred [25].
3. **Dropcontact: from €79/month**, 500 credits, API included, 50 free credits, refunds when nothing is found [26].
4. **Apify: $0 with $5 usage, or $19/month**, API on all plans [27]. You alone are responsible for legality (§5.8), the Actor contract is with its developer, and "unsolicited mass messaging" is prohibited [28].
5. **Apollo:** people search costs 0 credits but returns no e-mails; enrichment costs 1–9 credits [29]. Internal use only: no resale, no competing database; data already in your systems may be kept after termination [30]. Third-party prices: $49/$79 per user/month, annual billing.
6. **Lusha:** $49.90/month; full API from Pro at $69.90 [31].
7. **Clay:** HTTP API only from Growth, $446/month [32].
8. **Cognism:** quote only [33].
9. **Tech stack:** Wappalyzer $200/month, or $49 per 500 API credits [34]. BuiltWith from $295/month [35].
10. **OpenCorporates:** £225/month for 500 calls. The free tier requires share-alike open data, so it does not fit [36].

## Do not use
- **Bundesagentur Jobsuche:** its terms bar unauthorised interfaces that extract content for data collection [37]. My single test sent the publicly known client-ID header and got 403; I did not retry.
- **LinkedIn scrapers:** §8.2 bans scraping, bots and copying profiles [38].
- **Google Maps scrapers:** Google's Maps Platform terms bar copying and saving business names and addresses [39]. They bind Platform customers; I did not check the consumer terms.
- **Common Crawl for contacts:** its terms bar harvesting personal data and sending unsolicited promotions [40]. The index also returned 504.
- **OffeneRegister as a current German source:** CC BY 4.0, but collected mainly 2017–2019 [41]. Name matching only.

## Personal data
- **GDPR art. 14:** inform the person within one month, at the latest at first contact, including the data source [42]. Store source URL and retrieval date for every contact.
- **Swiss FADP:** the duty also covers indirectly collected data, with narrow exceptions [43]. The one-month limit is from secondary sources only.
- Prefer role addresses. Published tender contacts are not consent to marketing. National e-mail marketing rules were outside this research and need a check before sending.

## Not verified
- Official simap API terms; LINDAS licence and limits; Zefix sign-up process.
- Whether Apollo's API works below Custom: the pricing page says "API access is available on Custom plans", third parties say otherwise.
- EURES: no public API documentation or vacancy reuse terms found.
- GDELT (news): free with citation [44], but both test calls returned 429, so I have no field names.
- handelsregister.de rules (404); any Austrian source.
- CVR advertising-protection rules; Dropcontact endpoints; rate limits for the ATS feeds.

## Sources
1 simap.ch/api/specifications/simap.yaml
2 apify.com/steadyscrape/simap-swiss-tenders-scraper
3 ld.admin.ch/query; lindas.admin.ch
4 zefix.admin.ch/ZefixPublicREST/v3/api-docs
5 data.brreg.no/enhetsregisteret/api/dokumentasjon/en/index.html
6 recherche-entreprises.api.gouv.fr/openapi.json; data.gouv.fr/dataservices/api-recherche-dentreprises
7 find-tender.service.gov.uk/apidocumentation/1.0/GET-ocdsReleasePackages
8 contractsfinder.service.gov.uk/apidocumentation/Notices/1/GET-Published-Notice-OCDS-Search
9 docs.greenhouse.io/job-board.html
10 developers.ashbyhq.com/docs/public-job-posting-api
11 developer.personio.de/docs/retrieving-open-job-positions
12 developers.smartrecruiters.com/docs/posting-api
13 docs.recruitee.com/reference/offers
14 download.companieshouse.gov.uk/en_output.html
15 developer-specs.company-information.service.gov.uk (advanced-company-search); developer.company-information.service.gov.uk/developer-guidelines
16 erhvervsstyrelsen.dk/kom-godt-igang-med-elasticSearch
17 open.gsa.gov/api/get-opportunities-public-api
18 open.gsa.gov/api/contract-awards (search excerpt)
19 api.builtwith.com/free-api
20 hunter.io/pricing; hunter.io/api-documentation/v2
21 help.hunter.io/en/articles/11060999-hunter-s-free-plan
22 usebouncer.com/pricing; docs.usebouncer.com/api-reference/real-time/verify-email.md
23 millionverifier.com; developer.millionverifier.com
24 zerobounce.net/email-validation-pricing; zerobounce.net/docs (v2-validate-emails)
25 hunter.io/terms-of-service
26 dropcontact.com/pricing
27 apify.com/pricing
28 docs.apify.com/legal: general-terms-and-conditions, store-publishing-terms-and-conditions, acceptable-use-policy
29 docs.apollo.io/docs/api-pricing; docs.apollo.io/reference/people-api-search
30 apollo.io/terms; apollo.io/pricing; third-party prices: articuler.ai/resources/compare/apollo-pricing, getsales.io/directory/sales-tools/apollo
31 lusha.com/pricing
32 clay.com/pricing (its FAQ says $495)
33 cognism.com/pricing
34 wappalyzer.com/pricing
35 builtwith.com/plans
36 opencorporates.com/pricing; api.opencorporates.com/documentation/API-Reference
37 arbeitsagentur.de/nutzungsbedingungen
38 linkedin.com/legal/user-agreement
39 cloud.google.com/maps-platform/terms
40 commoncrawl.org/terms-of-use
41 offeneregister.de/daten
42 gdpr-info.eu/art-14-gdpr (3)
43 edoeb.admin.ch/en/duty-to-provide-information
44 gdeltproject.org/about.html
NeverBounce (3): activepieces.com/blog/neverbounce-pricing-in-2026-credits-plans-costs
