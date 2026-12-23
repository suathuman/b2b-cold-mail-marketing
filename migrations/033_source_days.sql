-- The limit of a public service counts for the whole installation, not for each project. No workspace and no content: only which source was asked and when.
CREATE TABLE source_days (id bigserial PRIMARY KEY, source_id text NOT NULL, at timestamptz NOT NULL DEFAULT now());
GRANT SELECT,INSERT ON source_days TO cme_app; GRANT USAGE ON SEQUENCE source_days_id_seq TO cme_app;
-- done: the answer was stored. A search that failed may be repeated, but it was a request and counts.
ALTER TABLE source_calls ADD COLUMN done boolean NOT NULL DEFAULT false;
