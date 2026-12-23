-- Somebody of a company answered: nobody else there gets a new message until a person has decided. A deleted person leaves the hold in place.
CREATE TABLE company_holds (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, company_id uuid NOT NULL REFERENCES companies, contact_id uuid REFERENCES contacts ON DELETE SET NULL, reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), released_at timestamptz, released_why text);
CREATE INDEX ON company_holds (company_id) WHERE released_at IS NULL;
ALTER TABLE company_holds ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON company_holds USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON company_holds TO cme_app;
