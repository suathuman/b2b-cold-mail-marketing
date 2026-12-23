UPDATE api_tokens SET scopes=ARRAY(SELECT DISTINCT unnest(scopes||'{admin,live_read}'::text[])) WHERE label='approver';  -- the person's own token
ALTER TABLE replies ADD COLUMN reviewed_at timestamptz;  -- a person has looked at an answer the rules could not settle
