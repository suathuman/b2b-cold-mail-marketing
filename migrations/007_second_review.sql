-- Second review, 21 Dec 2026.
-- N1: after a human answer nothing more goes to this contact until a person releases it
ALTER TABLE contacts ADD COLUMN needs_person text;
-- N6: the reviewed text belongs to one recipient and one product version
CREATE FUNCTION message_identity_fixed() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
 IF (NEW.contact_id,NEW.product_id,NEW.product_version,NEW.workspace_id) IS DISTINCT FROM (OLD.contact_id,OLD.product_id,OLD.product_version,OLD.workspace_id) THEN RAISE EXCEPTION 'recipient and product of a message cannot change'; END IF;
 RETURN NEW; END $$;
CREATE TRIGGER message_identity_fixed BEFORE UPDATE ON messages FOR EACH ROW EXECUTE FUNCTION message_identity_fixed();
ALTER TABLE operations ADD COLUMN settle_from timestamptz; -- restart of the waiting time when a late unknown result reopens an operation
