-- Searches at a source that asks for few and different ones. Only a hash of the search is kept.
CREATE TABLE source_calls (workspace_id uuid NOT NULL REFERENCES workspaces, source_id text NOT NULL, query_sha256 text NOT NULL, task_id uuid, at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (workspace_id,source_id,query_sha256));
ALTER TABLE source_calls ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON source_calls USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON source_calls TO cme_app;
