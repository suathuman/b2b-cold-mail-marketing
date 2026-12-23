-- P03: sandbox sales loop. An approval belongs to one operation and to exactly one text.
CREATE TABLE approvals (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, operation_id uuid NOT NULL, content_hash text NOT NULL, approved_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL, UNIQUE (operation_id));
ALTER TABLE operations ADD UNIQUE (id,workspace_id);
ALTER TABLE approvals ADD FOREIGN KEY (operation_id,workspace_id) REFERENCES operations(id,workspace_id);
-- Receipts of the sandbox provider. They survive a restart, so reconciliation can be tested for real. Nothing leaves this table.
CREATE TABLE sandbox_receipts (workspace_id uuid NOT NULL REFERENCES workspaces, key text NOT NULL, message_id uuid NOT NULL, at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (workspace_id,key));
DO $$ DECLARE t text; BEGIN FOREACH t IN ARRAY ARRAY['approvals','sandbox_receipts'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
 EXECUTE format('CREATE POLICY ws ON %I USING (workspace_id = nullif(current_setting(''app.workspace'',true),'''')::uuid) WITH CHECK (workspace_id = nullif(current_setting(''app.workspace'',true),'''')::uuid)', t);
 EXECUTE format('GRANT SELECT,INSERT ON %I TO cme_app', t); END LOOP; END $$;
