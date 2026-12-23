# Labelling rules

General
- Truth describes what a careful person reads in the document, given the heading mapping. Nothing is inferred from outside.
- All texts are verbatim. Wrapped lines are joined by one space. Bullet marks, list numbers, emphasis marks, the proof mark and the final full stop are not part of a text. Upper and lower case are kept as in the document, except for languages.

Headings
- A heading is any line standing as a title over following text (whatever its markup), or the label in front of a colon at the start of a line that opens a section on the same line or below.
- The key is the text without markup and without the final colon. Numbering that is part of the heading text stays. For a label with its value on the same line, only the label is the key.
- The document title and administrative labels are "ignore". Subtitles, table header rows, proof lines and labels inside a list item are not headings.
- Subheadings are listed too and have the section of their own content.
- Headings over planned or unavailable items belong to limits, unless they are the document's only heading for features. Several headings may have the same section.

Maturity
- ready: sold, delivered or in regular use today. prototype: something exists and is in test or pilot, not on general sale. idea: nothing usable exists.
- unknown: no statement about the state, or only a placeholder. A price or a description in the present tense is not a statement about the state.

Claims
- Only text under features and benefits counts. One claim is one list item, one table row (the cell that names the feature) or, in prose, one sentence.
- Claims in limits, scope, price, introduction and other sections are not listed.
- supported: the document gives a filled proof for this claim: a proof mark, a proof line directly under it, or a filled proof cell in its row. The proof need not be convincing.
- A proof mark covers only the item or sentence it is attached to.
- not proven: no proof, or a proof that is empty, denied, open or announced for later.
- A planned, missing or excluded item is never a claim, even if it stands under features.

not_available
- Features, variants, service parts or contents which the document says are planned, in progress, missing, not offered or not included, in any section.
- Only the phrase naming the thing, without the negation, article, time or status word.
- If the product is only an idea, every item under features is planned and listed here. Expected benefits stay claims.
- Restrictions of use, capacity, range or quality of something existing are not listed. Something that is only charged separately or not contained in the price is not listed; something said not to be part of the delivery or not offered is listed. Planned languages are not listed.

Languages
- Only languages supported today, from the languages section, as the document's own word in lower case (Turkish dotted capital I becomes a plain i). Partly supported languages count. Planned ones do not. No languages section means an empty list, not the language of the document. For a product that is only an idea, languages stated without a planning word are taken at face value.

Minimums
- Only conditions written with >= or ≥ under requirements. Several conditions may stand on one line. The name is the phrase of that one condition before the sign, without bullet, label or neighbouring conditions, the value the plain number without unit; a thousands separator is removed. Minimums in words are not listed.

unknown_sections
- A section is listed if no heading maps to it, or if all its text is missing, a placeholder, or says that the answer is still open.
- A section with a real answer counts as present, even if the answer is negative, vague or provisional.
- Information that stands in another section does not make an absent section present.

Comparison
- Order in lists has no meaning. Compare after normalising whitespace and Unicode (NFC).
