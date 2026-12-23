-- When a notice was read last. An unchanged notice adds no new evidence rows, only this time moves. Every change is still a new row, so the history stays complete.
CREATE TABLE notice_reads (workspace_id uuid NOT NULL REFERENCES workspaces, source_locator text NOT NULL, read_at timestamptz NOT NULL, PRIMARY KEY (workspace_id, source_locator));
ALTER TABLE notice_reads ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON notice_reads USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON notice_reads TO cme_app;
