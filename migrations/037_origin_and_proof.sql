-- Where a contact comes from (a person may ask, GDPR Art. 14 and 15) and how a consent can be proven. Rows are only added; they go with the person.
CREATE TABLE contact_origins (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, contact_id uuid NOT NULL REFERENCES contacts ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('public_register','public_notice','company_website','given_by_person','bought_list','synthetic')), locator text NOT NULL CHECK (locator<>''), collected_on date NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE (contact_id,kind,locator));
ALTER TABLE contact_origins ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON contact_origins USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT ON contact_origins TO cme_app;
ALTER TABLE consents ADD COLUMN wording text, ADD COLUMN channel text CHECK (channel IN ('double_opt_in','signed_form','mail_from_person','phone','contract')), ADD COLUMN for_domain text;
