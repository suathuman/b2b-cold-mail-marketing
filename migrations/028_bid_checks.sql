-- The daily look for changes of the notices marked for a bid. Only a person switches it on. Read only.
CREATE TABLE bid_checks (workspace_id uuid PRIMARY KEY REFERENCES workspaces, switched_on boolean NOT NULL DEFAULT false, last_try timestamptz);
ALTER TABLE bid_checks ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON bid_checks USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON bid_checks TO cme_app;
CREATE OR REPLACE FUNCTION workspaces_with_due_watches() RETURNS SETOF uuid LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS
 $$ SELECT workspace_id FROM public.watches WHERE ended_at IS NULL AND (last_day IS NULL OR last_day < current_date)
    UNION SELECT workspace_id FROM public.bid_checks WHERE switched_on AND (last_try IS NULL OR last_try < now() - interval '3 hours') $$;
