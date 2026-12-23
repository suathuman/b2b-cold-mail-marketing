-- Why somebody did not want it, in fixed reasons a person chose after reading the answer or after a talk. The customer's own text is not stored.
CREATE TABLE objections (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, opportunity_id uuid NOT NULL, product_version int NOT NULL,
    reason text NOT NULL CHECK (reason IN ('price','existing_solution','integration','security','timing','value','missing_feature','authority')), note text NOT NULL DEFAULT '', created_at timestamptz NOT NULL DEFAULT clock_timestamp(), ended_at timestamptz,
    FOREIGN KEY (opportunity_id,workspace_id) REFERENCES opportunities(id,workspace_id));
CREATE UNIQUE INDEX objections_once ON objections (opportunity_id,reason,product_version) WHERE ended_at IS NULL;
-- What the person decided about one line of the feedback. The newest row counts; nothing in the product changes by it.
CREATE TABLE feedback_decisions (id bigserial PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces, product_id uuid NOT NULL, key text NOT NULL, decision text NOT NULL CHECK (decision IN ('accepted','done','dismissed','open')), product_version int NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    FOREIGN KEY (product_id,workspace_id) REFERENCES products(id,workspace_id));
ALTER TABLE objections ENABLE ROW LEVEL SECURITY;
ALTER TABLE feedback_decisions ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON objections USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
CREATE POLICY ws ON feedback_decisions USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT ON objections, feedback_decisions TO cme_app;
GRANT UPDATE (ended_at) ON objections TO cme_app;
GRANT USAGE ON SEQUENCE feedback_decisions_id_seq TO cme_app;
