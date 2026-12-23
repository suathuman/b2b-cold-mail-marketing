# Labelling rules

Fixed before the documents were written; they apply to all of them.

## Headings
- A key is the text of the heading or label line without markdown marks (#, *, _, underline rows), without surrounding spaces and without a final colon. Numbering that belongs to the line stays in the key.
- If a label and its content share one line, the key is only the part before the first colon.
- The document title, "about us", contact, dates, change logs and similar are `ignore`. Nothing under an ignored heading produces a claim, a language, a minimum or an unavailable feature.
- A heading that lists later or open features is `features`. A heading that lists what the product does not do, or restrictions, is `limits`. What is delivered or done for the price is `scope`. Signs that a customer needs the product are `signals`. Target groups are `industries`. Customers and quotes are `references`. What the customer must have or provide is `requirements`.
- Lines that only carry a proof for the item above are not headings.
- A subheading or label inside a section has its own entry. Column titles of tables are not headings.

## Maturity
- `idea`: nothing usable has been built or carried out. `prototype`: samples, pilots, trials or beta, not on general sale. `ready`: sold, released or in regular use. `unknown`: the document has no status statement. Prices, references or marks alone do not establish maturity.

## Claims
- Claims come only from sections labelled features or benefits.
- One list item is one claim, even with several clauses. In prose each sentence is one claim. In a table each row is one claim and its text is the cell that names the feature or benefit.
- Introductory lines that announce a list, and pointers to other places, are not claims.
- Text is verbatim, without list marker, proof mark, proof line and final full stop. Wrapped lines are joined by one space. Compare without regard to a final full stop.
- Supported: a mark, a proof line directly below, or a proof cell in the same table row names something concrete (test, measurement, document, customer, date). A mark covers only the item or sentence directly before it.
- Not proven: no mark, or a mark, line or cell that is empty, a dash, says that there is no proof, or only announces a later or unfinished proof.
- If the whole product is still an idea, the features it is meant to have are claims (normally not proven). Only those set apart as later or excluded are not available.
- A feature that is planned, missing or excluded is never a claim, whatever mark it has.

## Not available
- Features stated as planned, in progress, missing or excluded in the features, limits or scope section.
- Only the phrase that names the feature: without article, negation, "planned", date or reason. Verbatim.
- Restrictions of size, number, place or use of an existing feature are not unavailable features. Planned languages are not listed here.

## Languages
- Languages in which the product or service can be used today, from the languages section. Planned or excluded languages are left out.
- Lower case, spelled as in the document. Turkish text uses Turkish lower case (İ becomes i, I becomes ı).

## Minimums
- Only conditions in the requirements section written with `>=` or `≥`. The name is the text left of the sign, in the spelling and case of the document. The number is without unit; thousands and decimal separators follow the language of the document.
- Upper limits (`<=`) and minimums written in words are not included.

## Unknown sections
- A section is unknown if no heading is labelled with it, or if everything under its headings is empty, a placeholder, or says only that the information is open or does not exist yet.
- This depends only on the labelled headings. Information that stands under another heading does not make a section known.
- A features section that contains only unavailable features is not empty.
