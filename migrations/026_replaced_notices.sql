-- A corrected notice is published under a new number. The older one of the same procedure is then no longer valid, although its own deadline may still be open.
-- A result notice does not replace a call: it can be about one lot only.
CREATE FUNCTION notice_no(text) RETURNS bigint LANGUAGE sql IMMUTABLE AS $$ SELECT substring($1 from '([0-9]{1,12})-[0-9]{4}$')::bigint $$;
CREATE INDEX evidence_procedure ON evidence (workspace_id, (value->>'procedure_id')) WHERE field='tender_detail';
CREATE VIEW replaced_notices WITH (security_invoker=true) AS SELECT DISTINCT a.source_locator FROM evidence a JOIN evidence b ON b.workspace_id=a.workspace_id AND b.field='tender_detail' AND b.value->>'procedure_id'=a.value->>'procedure_id'
 AND (b.event_at, notice_no(b.source_locator))>(a.event_at, notice_no(a.source_locator)) AND NOT b.value ? 'result' WHERE a.field='tender_detail';
GRANT SELECT ON replaced_notices TO cme_app;
