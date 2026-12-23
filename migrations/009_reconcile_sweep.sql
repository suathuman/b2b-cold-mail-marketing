-- The worker must find operations with an unknown result in every workspace. It learns workspace ids only.
CREATE FUNCTION workspaces_to_reconcile() RETURNS SETOF uuid LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS
 $$ SELECT DISTINCT workspace_id FROM public.operations WHERE mode='sandbox' AND (state='outcome_unknown' OR (state='dispatched' AND dispatched_at<clock_timestamp()-interval '60 seconds')) $$;
REVOKE ALL ON FUNCTION workspaces_to_reconcile() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION workspaces_to_reconcile() TO cme_app;
