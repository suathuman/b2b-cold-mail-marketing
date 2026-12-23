-- The notice names its suppliers for all lots together, so with several lots nobody can say from the list who has the one that ends.
ALTER TABLE expiring_contracts ADD COLUMN several_lots boolean NOT NULL DEFAULT false;
