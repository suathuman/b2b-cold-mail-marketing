-- Lines that no rule could place, with the section that a person accepted: {"line.number": ["section", "text of the line"]}
ALTER TABLE product_versions ADD COLUMN placed jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(placed)='object');
-- What an agent suggests for these lines. It has no effect until a person accepts it.
CREATE TABLE reading_proposals (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, product_id uuid NOT NULL REFERENCES products, version int NOT NULL, placed jsonb NOT NULL CHECK (jsonb_typeof(placed)='object'),
  status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','accepted','rejected','replaced')), created_at timestamptz NOT NULL DEFAULT now(), decided_at timestamptz);
CREATE UNIQUE INDEX reading_proposals_open ON reading_proposals (product_id) WHERE status='open';
ALTER TABLE reading_proposals ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON reading_proposals USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON reading_proposals TO cme_app;
