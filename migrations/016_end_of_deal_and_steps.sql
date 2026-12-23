-- A finished customer frees a place, and the same company may start a new deal
DROP INDEX one_open_deal;
CREATE UNIQUE INDEX one_open_deal ON deals (opportunity_id) WHERE stage NOT IN ('lost','disqualified','cancelled') AND delivered_at IS NULL AND churned_at IS NULL;
-- The sweeper closes improvement steps whose worker died. It learns workspace ids only.
CREATE FUNCTION workspaces_with_running_steps() RETURNS SETOF uuid LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,public,pg_temp AS
 $$ SELECT DISTINCT workspace_id FROM public.improvement_actions WHERE outcome='running' $$;
REVOKE ALL ON FUNCTION workspaces_with_running_steps() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION workspaces_with_running_steps() TO cme_app;
