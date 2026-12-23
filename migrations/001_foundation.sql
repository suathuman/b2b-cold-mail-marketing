CREATE EXTENSION IF NOT EXISTS btree_gist;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='cme_app') THEN CREATE ROLE cme_app LOGIN NOSUPERUSER NOBYPASSRLS; END IF;
EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$; -- roles are shared by all databases of the cluster

CREATE TABLE workspaces (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL UNIQUE, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE api_tokens (token_hash text PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces, scopes text[] NOT NULL, label text NOT NULL, revoked_at timestamptz);
CREATE TABLE stops (id bigserial PRIMARY KEY, scope text NOT NULL CHECK (scope IN ('global','workspace','campaign')), workspace_id uuid REFERENCES workspaces, ref text, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), cleared_at timestamptz,
  CHECK ((scope='global') = (workspace_id IS NULL)));

CREATE TABLE products (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, name text NOT NULL, current_version int NOT NULL DEFAULT 1, UNIQUE (workspace_id,name), UNIQUE (id,workspace_id));
CREATE TABLE product_versions (product_id uuid NOT NULL, workspace_id uuid NOT NULL, version int NOT NULL, source_text text NOT NULL, source_label text NOT NULL, passport jsonb, created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (product_id,version), FOREIGN KEY (product_id,workspace_id) REFERENCES products(id,workspace_id));

CREATE TABLE goals (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, dedup_key text NOT NULL, objective text NOT NULL, product_id uuid, mode text NOT NULL DEFAULT 'dry_run' CHECK (mode IN ('dry_run','live_read')), workflow jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (workspace_id,dedup_key));
CREATE TABLE tasks (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, goal_id uuid REFERENCES goals, node text, capability text NOT NULL, input jsonb NOT NULL DEFAULT '{}', input_hash text NOT NULL,
  idempotency_key text NOT NULL, depends_on uuid[] NOT NULL DEFAULT '{}', status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','planning','running','validating','completed','retrying','paused','blocked','approval_required','failed','cancelled','outcome_unknown')),
  attempts int NOT NULL DEFAULT 0, max_attempts int NOT NULL DEFAULT 3, lease_until timestamptz, lease_owner text, fencing_token bigint NOT NULL DEFAULT 0, checkpoint jsonb, next_run_at timestamptz NOT NULL DEFAULT now(),
  error_code text, error_detail text, output jsonb, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(), UNIQUE (workspace_id,idempotency_key));
CREATE INDEX tasks_ready ON tasks (next_run_at) WHERE status IN ('queued','retrying','running','validating');

CREATE TABLE evidence (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, task_id uuid REFERENCES tasks, entity text NOT NULL, field text NOT NULL, value jsonb, claim_type text NOT NULL, verification_status text NOT NULL CHECK (verification_status IN ('verified','unverified','inferred','conflicting','stale','unknown','restricted')),
  source_id text NOT NULL, source_policy_version text NOT NULL, source_locator text NOT NULL, independence_group text NOT NULL, data_mode text NOT NULL CHECK (data_mode IN ('synthetic','mock','live','user_document')), usage_scope text[] NOT NULL, observed_at timestamptz NOT NULL, event_at timestamptz, expires_at timestamptz, adapter_version text NOT NULL);

CREATE TABLE budgets (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, name text NOT NULL, currency char(3) NOT NULL, limit_minor bigint NOT NULL CHECK (limit_minor>=0), reserved_minor bigint NOT NULL DEFAULT 0 CHECK (reserved_minor>=0), spent_minor bigint NOT NULL DEFAULT 0 CHECK (spent_minor>=0),
  CHECK (reserved_minor+spent_minor<=limit_minor), UNIQUE (workspace_id,name));
CREATE TABLE budget_reservations (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, budget_id uuid NOT NULL REFERENCES budgets, key text NOT NULL, amount_minor bigint NOT NULL CHECK (amount_minor>0), actual_minor bigint, state text NOT NULL DEFAULT 'held' CHECK (state IN ('held','settled','released')), created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (workspace_id,key));

CREATE TABLE outbox (id bigserial PRIMARY KEY, event_id uuid NOT NULL UNIQUE DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, event_type text NOT NULL, event_version int NOT NULL DEFAULT 1, aggregate_id text NOT NULL, payload jsonb NOT NULL DEFAULT '{}', occurred_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz);
CREATE TABLE inbox (workspace_id uuid NOT NULL REFERENCES workspaces, consumer text NOT NULL, event_id text NOT NULL, processed_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (workspace_id,consumer,event_id));
CREATE TABLE audit (id bigserial PRIMARY KEY, workspace_id uuid NOT NULL REFERENCES workspaces, at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL, action text NOT NULL, decision text NOT NULL, reasons text[] NOT NULL DEFAULT '{}', ref text);

CREATE TABLE sender_profiles (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, name text NOT NULL, email text, postal_address text, jurisdiction char(2) NOT NULL, auth_ok boolean NOT NULL DEFAULT false, health text NOT NULL DEFAULT 'ok' CHECK (health IN ('ok','warning','paused')), credential_revoked boolean NOT NULL DEFAULT false, provider_allows_outreach boolean NOT NULL DEFAULT false);
CREATE TABLE consents (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, address_hash text NOT NULL, basis text NOT NULL CHECK (basis IN ('express_consent','existing_customer','requested_contact')), evidence_ref text NOT NULL, granted_at timestamptz NOT NULL DEFAULT now(), revoked_at timestamptz);
CREATE TABLE suppressions (workspace_id uuid NOT NULL REFERENCES workspaces, address_hash text NOT NULL, kind text NOT NULL CHECK (kind IN ('opt_out','negative','deleted','complaint')), created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (workspace_id,address_hash,kind));
CREATE TABLE contacts (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, email text NOT NULL, address_hash text NOT NULL, company text NOT NULL, jurisdiction char(2) NOT NULL, recipient_type text NOT NULL DEFAULT 'unknown' CHECK (recipient_type IN ('corporate','individual','unknown')), address_status text NOT NULL DEFAULT 'unverified' CHECK (address_status IN ('verified','unverified','catch_all','invalid')), UNIQUE (workspace_id,address_hash));
CREATE TABLE messages (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, contact_id uuid NOT NULL REFERENCES contacts ON DELETE CASCADE, product_id uuid NOT NULL REFERENCES products, product_version int NOT NULL, campaign text NOT NULL, subject text NOT NULL, body text NOT NULL, claims jsonb NOT NULL DEFAULT '[]', qa_status text NOT NULL DEFAULT 'pending' CHECK (qa_status IN ('pending','pass','revise','block','invalidated')), qa_reasons text[] NOT NULL DEFAULT '{}', gate1_policy_version text, status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','queued','stopped','sent')));
CREATE TABLE operations (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), workspace_id uuid NOT NULL REFERENCES workspaces, kind text NOT NULL, mode text NOT NULL CHECK (mode IN ('sandbox','live')), idempotency_key text NOT NULL, message_id uuid REFERENCES messages ON DELETE SET NULL, sender_id uuid REFERENCES sender_profiles, reservation_id uuid REFERENCES budget_reservations, state text NOT NULL DEFAULT 'prepared' CHECK (state IN ('prepared','held','denied','dispatched','confirmed','not_executed','outcome_unknown','cancelled')), provider_ref text, reasons text[] NOT NULL DEFAULT '{}', dispatched_at timestamptz, UNIQUE (workspace_id,idempotency_key));

-- project isolation: enforced by the database, not only by the service
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['products','product_versions','goals','tasks','evidence','budgets','budget_reservations','outbox','inbox','audit','sender_profiles','consents','suppressions','contacts','messages','operations'] LOOP
  EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
  EXECUTE format('CREATE POLICY ws ON %I USING (workspace_id = nullif(current_setting(''app.workspace'',true),'''')::uuid) WITH CHECK (workspace_id = nullif(current_setting(''app.workspace'',true),'''')::uuid)', t);
  EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %I TO cme_app', t);
 END LOOP; END $$;
REVOKE UPDATE,DELETE ON audit FROM cme_app;
REVOKE UPDATE,DELETE ON evidence FROM cme_app;
ALTER TABLE stops ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON stops USING (scope='global' OR workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT,INSERT,UPDATE ON stops TO cme_app;
ALTER TABLE workspaces ENABLE ROW LEVEL SECURITY;
CREATE POLICY ws ON workspaces USING (id = nullif(current_setting('app.workspace',true),'')::uuid);
GRANT SELECT ON workspaces TO cme_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO cme_app;

-- narrow cross-workspace entry points
CREATE FUNCTION auth_token(h text) RETURNS TABLE (workspace_id uuid, scopes text[]) LANGUAGE sql SECURITY DEFINER SET search_path=public AS
 $$ SELECT workspace_id, scopes FROM api_tokens WHERE token_hash=h AND revoked_at IS NULL $$;
CREATE FUNCTION claim_task(owner text, ttl_s double precision) RETURNS SETOF tasks LANGUAGE sql SECURITY DEFINER SET search_path=public AS $$
 UPDATE tasks t SET status='running', lease_owner=owner, lease_until=clock_timestamp()+make_interval(secs=>ttl_s), fencing_token=fencing_token+1, attempts=attempts+1, updated_at=now()
 WHERE t.id=(SELECT c.id FROM tasks c WHERE ((c.status IN ('queued','retrying') AND c.next_run_at<=clock_timestamp()) OR (c.status IN ('running','validating') AND c.lease_until<clock_timestamp()))
   AND c.attempts<c.max_attempts
   AND NOT EXISTS (SELECT 1 FROM unnest(c.depends_on) d LEFT JOIN tasks p ON p.id=d WHERE p.status IS DISTINCT FROM 'completed')
   AND NOT EXISTS (SELECT 1 FROM stops s WHERE s.cleared_at IS NULL AND (s.scope='global' OR (s.scope='workspace' AND s.workspace_id=c.workspace_id)))
   ORDER BY c.next_run_at, c.created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING t.* $$;
CREATE FUNCTION sweep_tasks() RETURNS bigint LANGUAGE sql SECURITY DEFINER SET search_path=public AS $$
 WITH dead AS (UPDATE tasks SET status='failed', error_code='attempts_exhausted', updated_at=now() WHERE status IN ('running','validating') AND lease_until<clock_timestamp() AND attempts>=max_attempts RETURNING 1),
 dep AS (UPDATE tasks t SET status='blocked', error_code='dependency_failed', updated_at=now() WHERE status='queued' AND EXISTS (SELECT 1 FROM tasks p WHERE p.id=ANY(t.depends_on) AND p.status IN ('failed','cancelled','blocked')) RETURNING 1)
 SELECT (SELECT count(*) FROM dead)+(SELECT count(*) FROM dep) $$;
REVOKE ALL ON FUNCTION auth_token(text), claim_task(text,double precision), sweep_tasks() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_token(text), claim_task(text,double precision), sweep_tasks() TO cme_app;
