-- Fresh review of the send core
ALTER TABLE approvals ADD COLUMN envelope_hash text;  -- recipient, sender and text the person approved
ALTER TABLE budgets ADD COLUMN blocked_reason text;   -- real cost above the limit: no new reservation until a person has looked
CREATE TABLE installation (only_one boolean PRIMARY KEY DEFAULT true CHECK (only_one), key_fingerprint text NOT NULL);
GRANT SELECT ON installation TO cme_app;
UPDATE api_tokens SET scopes=array_remove(scopes,'admin') WHERE label='local';  -- agents hold this token; clearing a stop needs the approver
