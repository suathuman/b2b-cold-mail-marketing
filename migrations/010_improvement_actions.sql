-- What the system did itself about a finding, and what that changed for exactly the same companies
CREATE TABLE improvement_actions (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, dedup_key text NOT NULL, action text NOT NULL, input_hash text NOT NULL, input jsonb NOT NULL, goal_id uuid NOT NULL REFERENCES goals, baseline jsonb NOT NULL, after jsonb,
  outcome text NOT NULL DEFAULT 'running' CHECK (outcome IN ('running','improved','unchanged','failed')), created_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz, UNIQUE (workspace_id,input_hash));
ALTER TABLE improvement_actions ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON improvement_actions USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON improvement_actions TO cme_app;
ALTER TABLE improvements ADD COLUMN opened_affected int;
UPDATE improvements SET opened_affected=(measure->>'affected')::int WHERE measure ? 'affected';
