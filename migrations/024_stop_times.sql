-- created_at: from here nothing leaves (written when no send is under way any more). requested_at: when the stop was committed; from here no send begins.
ALTER TABLE stops ADD COLUMN requested_at timestamptz NOT NULL DEFAULT clock_timestamp();
UPDATE stops SET requested_at=created_at;
