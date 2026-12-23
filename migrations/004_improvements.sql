CREATE TABLE improvements (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, dedup_key text NOT NULL, finding text NOT NULL, measure jsonb NOT NULL, next_action text NOT NULL, authority text NOT NULL CHECK (authority IN ('automatic','user')), status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','resolved')), created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz);
CREATE UNIQUE INDEX improvements_open ON improvements (workspace_id,dedup_key) WHERE status='open';
ALTER TABLE improvements ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON improvements USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON improvements TO cme_app;
