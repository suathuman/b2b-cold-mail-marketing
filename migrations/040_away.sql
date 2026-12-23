-- back_on: the day an absence notice names, a proposal without effect. not_before: what a person decided; before that day nothing goes to this contact.
ALTER TABLE contacts ADD COLUMN back_on date, ADD COLUMN not_before date;
