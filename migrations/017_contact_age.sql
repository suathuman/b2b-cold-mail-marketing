-- When a contact came in, so that old personal data can be shown to the user. Nothing is deleted automatically.
ALTER TABLE contacts ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
