-- A sender starts slowly and stops by itself. Only a person sets the ramp or ends a pause.
ALTER TABLE sender_profiles ADD COLUMN domain_since date, ADD COLUMN ramp_start date, ADD COLUMN daily_cap integer CHECK (daily_cap BETWEEN 1 AND 25), ADD COLUMN pause_reason text;
-- The draft at a mail service, written down before anything is sent. state: draft (never tried to send), sending (it may have left).
CREATE TABLE provider_drafts (workspace_id uuid NOT NULL REFERENCES workspaces, provider text NOT NULL, key text NOT NULL, draft_id text NOT NULL, state text NOT NULL DEFAULT 'draft' CHECK (state IN ('draft','sending')), created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (workspace_id,provider,key));
ALTER TABLE provider_drafts ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON provider_drafts USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON provider_drafts TO cme_app;
