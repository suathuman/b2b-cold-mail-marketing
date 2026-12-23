-- One mark for each notice. Before, a buyer had one mark only, so a second notice of the same buyer hid or replaced the first.
CREATE TABLE notice_marks (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, opportunity_id uuid NOT NULL REFERENCES opportunities, notice text NOT NULL DEFAULT '', mark text NOT NULL CHECK (mark IN ('bid','not_interested')), note text NOT NULL DEFAULT '', at timestamptz NOT NULL DEFAULT now(), UNIQUE (opportunity_id, notice));
ALTER TABLE notice_marks ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON notice_marks USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE,DELETE ON notice_marks TO cme_app;
INSERT INTO notice_marks(workspace_id,opportunity_id,notice,mark,note,at) SELECT workspace_id, id, coalesce(mark->>'notice',''), mark->>'mark', coalesce(mark->>'note',''), (mark->>'at')::timestamptz FROM opportunities WHERE mark IS NOT NULL;
