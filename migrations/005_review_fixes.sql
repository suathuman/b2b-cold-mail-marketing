-- Findings of the adversarial review, 21 Dec 2026.
-- 1: pg_temp is searched first unless it is named last. A temp table could run code as the function owner.
CREATE OR REPLACE FUNCTION claim_task(owner text, ttl_s double precision) RETURNS SETOF public.tasks LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
 UPDATE public.tasks t SET status='running', lease_owner=owner, lease_until=clock_timestamp()+make_interval(secs=>ttl_s), fencing_token=fencing_token+1, attempts=attempts+1, updated_at=now()
 WHERE t.id=(SELECT c.id FROM public.tasks c WHERE ((c.status IN ('queued','retrying') AND c.next_run_at<=clock_timestamp()) OR (c.status IN ('running','validating') AND c.lease_until<clock_timestamp()))
   AND c.attempts<c.max_attempts
   AND NOT EXISTS (SELECT 1 FROM unnest(c.depends_on) d LEFT JOIN public.tasks p ON p.id=d AND p.workspace_id=c.workspace_id WHERE p.status IS DISTINCT FROM 'completed')
   AND NOT EXISTS (SELECT 1 FROM public.stops s WHERE s.cleared_at IS NULL AND (s.scope='global' OR (s.scope='workspace' AND s.workspace_id=c.workspace_id)))
   ORDER BY c.next_run_at, c.created_at FOR UPDATE SKIP LOCKED LIMIT 1) RETURNING t.* $$;
CREATE OR REPLACE FUNCTION sweep_tasks() RETURNS bigint LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS $$
 WITH dead AS (UPDATE public.tasks SET status='failed', error_code='attempts_exhausted', updated_at=now() WHERE status IN ('running','validating') AND lease_until<clock_timestamp() AND attempts>=max_attempts RETURNING 1),
 dep AS (UPDATE public.tasks t SET status='blocked', error_code='dependency_failed', updated_at=now() WHERE status='queued' AND EXISTS (SELECT 1 FROM public.tasks p WHERE p.id=ANY(t.depends_on) AND p.workspace_id=t.workspace_id AND p.status IN ('failed','cancelled','blocked')) RETURNING 1)
 SELECT (SELECT count(*) FROM dead)+(SELECT count(*) FROM dep) $$;
CREATE OR REPLACE FUNCTION auth_token(h text) RETURNS TABLE (workspace_id uuid, scopes text[]) LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS
 $$ SELECT workspace_id, scopes FROM public.api_tokens WHERE token_hash=h AND revoked_at IS NULL $$;
DO $$ BEGIN EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database()); END $$;

-- 2: one message can have only one operation that was or may be carried out
CREATE UNIQUE INDEX one_live_operation ON operations (message_id) WHERE state IN ('prepared','dispatched','confirmed','outcome_unknown');
-- 7: a workspace sees global stops but can neither create nor clear them
DROP POLICY ws ON stops;
CREATE POLICY see ON stops FOR SELECT USING (scope='global' OR workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
CREATE POLICY add ON stops FOR INSERT WITH CHECK (scope<>'global' AND workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
CREATE POLICY clear ON stops FOR UPDATE USING (scope<>'global' AND workspace_id = nullif(current_setting('app.workspace',true),'')::uuid);
-- 9: QA result belongs to exactly one text
ALTER TABLE messages ADD COLUMN qa_hash text;
-- 11: rollback goes to the version that was active before, not to the highest text
ALTER TABLE capability_versions ADD COLUMN previous text;

-- 10: references must stay inside one workspace
DO $$ DECLARE t text; r text[]; BEGIN
 FOREACH t IN ARRAY ARRAY['contacts','sender_profiles','budgets','budget_reservations','messages','goals','tasks','deals','companies','experiments'] LOOP
  EXECUTE format('ALTER TABLE %I ADD UNIQUE (id,workspace_id)', t); END LOOP;
 FOREACH r SLICE 1 IN ARRAY ARRAY[
  ['tasks','goal_id','goals',''],['evidence','task_id','tasks',''],['budget_reservations','budget_id','budgets',''],
  ['messages','contact_id','contacts','ON DELETE CASCADE'],['messages','product_id','products',''],
  ['operations','message_id','messages','ON DELETE SET NULL (message_id)'],['operations','sender_id','sender_profiles',''],['operations','reservation_id','budget_reservations',''],
  ['opportunities','product_id','products',''],['opportunities','company_id','companies',''],['companies','merged_into','companies',''],
  ['ledger','deal_id','deals',''],['attributions','deal_id','deals',''],['replies','message_id','messages','ON DELETE SET NULL (message_id)'],
  ['assignments','experiment_id','experiments',''],['lessons','experiment_id','experiments','']] LOOP
  EXECUTE format('ALTER TABLE %I DROP CONSTRAINT %I', r[1], r[1]||'_'||r[2]||'_fkey');
  EXECUTE format('ALTER TABLE %I ADD CONSTRAINT %I FOREIGN KEY (%I,workspace_id) REFERENCES %I(id,workspace_id) %s', r[1], r[1]||'_'||r[2]||'_ws_fkey', r[2], r[3], r[4]);
 END LOOP;
 ALTER TABLE goals ADD CONSTRAINT goals_product_ws_fkey FOREIGN KEY (product_id,workspace_id) REFERENCES products(id,workspace_id);
END $$;
