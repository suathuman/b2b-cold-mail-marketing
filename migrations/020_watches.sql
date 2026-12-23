-- A search that a person switched on. It runs once a day while the service runs, reads only, and never writes to anyone.
CREATE TABLE watches (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, product_id uuid NOT NULL REFERENCES products, country text NOT NULL, queries jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), ended_at timestamptz,
  last_day date, last_goal_id uuid REFERENCES goals);
CREATE UNIQUE INDEX watches_once ON watches (workspace_id, product_id, country, md5(queries::text)) WHERE ended_at IS NULL;
ALTER TABLE watches ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON watches USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON watches TO cme_app;
CREATE FUNCTION workspaces_with_due_watches() RETURNS SETOF uuid LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS
 $$ SELECT DISTINCT workspace_id FROM public.watches WHERE ended_at IS NULL AND (last_day IS NULL OR last_day < current_date) $$;
REVOKE ALL ON FUNCTION workspaces_with_due_watches() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION workspaces_with_due_watches() TO cme_app;
CREATE INDEX evidence_locator ON evidence (workspace_id, source_locator);
