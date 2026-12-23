-- Public contracts that end soon, from award notices. No proof of a need and no opportunity: a list for a person to look at. A new search replaces the shown list, old rows stay.
CREATE TABLE expiring_contracts (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, product_id uuid NOT NULL REFERENCES products, country char(2) NOT NULL, search_id uuid NOT NULL REFERENCES tasks, source_id text NOT NULL, source_locator text NOT NULL,
    buyer text NOT NULL, title text, suppliers text[] NOT NULL DEFAULT '{}', supplier_unnamed boolean NOT NULL DEFAULT false, starts_on date, ends_on date NOT NULL, renewals int, published_on date NOT NULL, read_at timestamptz NOT NULL, hidden_at timestamptz,
    UNIQUE (workspace_id,product_id,source_locator,ends_on));
ALTER TABLE expiring_contracts ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON expiring_contracts USING (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid) WITH CHECK (workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON expiring_contracts TO cme_app;
