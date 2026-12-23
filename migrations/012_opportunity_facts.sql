-- A need that a person confirmed, with its source. Kept apart from the profile, which every evaluation rewrites.
ALTER TABLE opportunities ADD COLUMN need jsonb;
ALTER TABLE messages ADD COLUMN opportunity_id uuid REFERENCES opportunities;
