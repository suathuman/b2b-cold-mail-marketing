# Labelling conventions

All companies are invented. The labels follow an invented world that was fixed before the records were written.

## Fields
`name` and `country` are always present. `registry_id`, `domain` and `role` are left out when the source did not give them. An absent field is never evidence. `role` appears only with the value `branch`.

## Labels
- **same**: both records describe one legal entity. This includes:
  - other spellings, languages, abbreviations or trade names of that entity
  - an old and a new name, or an old and a new legal form, when the entity continued to exist
  - an entity that is being wound up, compared with its earlier record
  - two records of one and the same branch office
  - a public body and an office of that body without legal personality, because the body is the legal entity
- **related**: not one legal entity (or an entity and its branch), but connected:
  - head office and branch, or two different branches of one company
  - parent, subsidiary, sister company, general partner company
  - a public body and a separate legal person that it owns or runs
- **different**: no connection of ownership or organisation. A shared surname, town, trade or word in the name is not a connection, nor is membership of the same federation, church, union or association. Two public bodies with separate legal personality are different unless one owns or runs the other.

The branch rule is an exception to the legal-entity test: a branch has no legal personality either, but is labelled related to its head office. It applies to commercial branches, not to departments of public bodies.

## decidable
`true` when the given fields let a careful person be sure of the label, `false` when they would have to look it up. The label is the truth of the invented world in both cases.

Enough to be sure:
- the same register number after removing punctuation, prefixes and suffixes
- the same company-owned domain with compatible names
- a full match of a distinctive name, apart from spelling conventions and the writing of the legal form
- different valid lifelong numbers of the same kind, when the names share nothing or only common elements (frequent surname, trade, place, generic word)
- a branch marker or an explicit statement of the connection in the name
- official names that denote different places or bodies
- names that cannot belong to one company and show no shared distinctive element
- names that differ and are each confirmed by the company's own, different domain
- the name of a public body inside the name of an institution or utility that such bodies typically own or run as a separate legal person
- a shared distinctive name together with legal forms or name parts that state the corporate function (such as general partner or country company)

Not enough:
- a common or generic name alone, even when it is identical
- a name and a possible abbreviation or successor name without a shared number or domain
- a shared family or brand name without a further field that shows the connection
- different lifelong numbers with a shared distinctive name: this excludes identity, but leaves open whether the companies are connected
- a common surname with different trades, without numbers or domains
- names that differ by what could be a typing error, without another field
- German register numbers of different courts: they change when the seat moves, so on their own they neither prove nor exclude identity

Swiss and Austrian company numbers, French SIREN, Italian tax numbers and Turkish tax numbers stay with the entity. A Swiss branch has its own number. A SIRET is the SIREN plus five digits for the establishment. A MERSIS number contains the tax number. A register number may contain a typing error, as in real sources: a number that fails its own check digit counts as mistyped, not as a different number, and the other fields decide.
