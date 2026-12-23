# Labelling conventions, products_dev4

18 invented product documents (7 en, 6 de, 5 tr). All firms and products are made up.
The rules below hold for every document. Where the task left a point open, the choice is marked (choice).

## Headings
- A key is the text of a heading or label line, without markdown marks (#, **, underlines, bullets, table pipes) and without a final colon. Numbers such as "2." and question marks stay in the key.
- A label with its content on the same line ("Price: 40 EUR", or a first table cell in a facts table) is also a key. The key is only the label, not the content. (choice)
- The document title, and headings about the firm, contact, history or document notes, are `ignore`.
- Column names of a table ("Feature | Proof") and full lead-in sentences ("Here is what happens each week.") are not keys.
- A sub-heading gets the section its own content belongs to.
- No heading text occurs twice in one document.

## Sections
| section | content |
|---|---|
| status | how far the product is: idea, sample, pilot, on sale |
| features | what the product or service does or has |
| limits | what it does not do, bounds, exclusions, planned items |
| benefits | what the customer gains |
| languages | languages of the interface, manual, or service |
| price | price, fees, contract term |
| scope | what the customer receives: contents of the box, parts of the service (choice) |
| industries | who it is for: trades, customer groups |
| requirements | what the customer must have or be |
| references | customers, pilots, test users |
| signals | signs that a prospect has the need now, such as a new site or open job adverts (choice) |

## maturity
- idea: nothing usable is built. prototype: something is built and is being tried (sample, beta, pilot, small test series), not on normal sale. ready: customers can buy and use it now.
- unknown: the document does not say, or says something that fits no level ("updated in March").
- The state today decides. Earlier stages and future plans do not count.
- It needs words about the stage. Prices, requirements or contact offers alone do not make a product ready.
- Read from the whole document, so a document without a status section can still have a maturity.

## Claims
- Claims are taken only from content under a heading labelled features or benefits. Intro text under the title and content of other sections are not claims.
- One claim is one bullet, one table row (the claim cell), or in running text one sentence.
- The text is verbatim, without bullet mark, enclosing markdown marks, proof mark and final full stop. Wrapped lines are joined by one space.
- Lead-in sentences that state nothing about the product are not claims.
- A statement that something is planned, missing or excluded is not a claim. Its feature goes to not_available.

## supported or unproven
- supported: the claim has a proof of its own that names something. Forms: a mark in square or round brackets starting with tested, evidence, proof / getestet, Nachweis, Beleg / test edildi, kanıt, belge; a filled cell in a proof column; a footnote number whose note in the same document names the proof.
- unproven: no proof; a mark or cell without content or with a promise only ("to follow", "folgt", "bekleniyor", "-"); a tick; an ordinary remark in brackets; general words such as "customers love it".

## not_available
- Features the document calls planned, missing, in development or excluded, in any section.
- Only the phrase that names the feature, verbatim, without negation, date and status words: "No export to Excel" gives "export to Excel".
- In a document about an idea everything is still to come. Its ordinary features stay claims; only what is put off to later or excluded goes here. (choice)
- One entry per feature: "no scales and no printer" gives two.
- Bounds of an existing feature ("up to 40 kg", "only indoors") are not listed.
- Planned languages are left out of `languages` and are not repeated here. (choice)

## languages
- Only languages available today, as written, in lower case. Turkish text uses Turkish lower-casing (İ to i, I to ı).
- A language that is planned, in translation or on request later is left out. Partly covered languages count.
- In a document about an idea, a language named without reservation counts.
- No statement gives an empty list.

## minimums
- Only what the customer must have or be, with a lower bound: at least, minimum, from, >=, mindestens, ab, en az, and "or more" forms.
- The name is the noun of the thing counted or measured, as written; the unit is dropped: "door width at least 90 cm" gives "door width": 90. A rate stays in the name: "invoices per month". The case ending stays as written.
- Number words are turned into numbers; "1.200" in German and Turkish text is 1200.
- Maximum values, prices, contract terms, delivery times and sizes of the product are not minimums.

## unknown_sections
- A section is listed when no heading or label of the document carries it, or when all that stands under its heading is nothing, a dash, a placeholder (TBD, n/a, ?, ..., folgt, yakında) or a statement that there is nothing yet ("none yet", "not decided").
- The list goes by headings: a fact mentioned in passing under another heading does not fill the section. (choice)
- `ignore` headings fill no section.

## Line count
- 25 to 45 lines per document, blank lines included.
