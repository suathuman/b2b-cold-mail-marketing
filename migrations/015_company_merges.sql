-- A person decides whether two records are the same company. Nothing is deleted, and a merge can be undone.
CREATE TABLE company_decisions (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, keep uuid NOT NULL REFERENCES companies, other uuid NOT NULL REFERENCES companies, decision text NOT NULL CHECK (decision IN ('same','different')),
  keep_before jsonb NOT NULL, decided_at timestamptz NOT NULL DEFAULT now(), undone_at timestamptz, CHECK (keep<>other));
CREATE UNIQUE INDEX company_decisions_once ON company_decisions (workspace_id, least(keep,other), greatest(keep,other)) WHERE undone_at IS NULL;
ALTER TABLE company_decisions ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON company_decisions USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON company_decisions TO cme_app;
