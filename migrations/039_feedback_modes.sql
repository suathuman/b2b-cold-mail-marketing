-- Whether a reason was said about test data or real data is fixed when it is written down; a later product version does not change it. A decision belongs to one of the two.
ALTER TABLE objections ADD COLUMN data_mode text NOT NULL DEFAULT 'synthetic' CHECK (data_mode IN ('synthetic','live'));
ALTER TABLE feedback_decisions ADD COLUMN data_mode text NOT NULL DEFAULT 'synthetic' CHECK (data_mode IN ('synthetic','live'));
UPDATE objections b SET data_mode='live' FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN product_versions v ON v.product_id=o.product_id WHERE o.id=b.opportunity_id AND v.version=b.product_version AND k.data_mode='live' AND v.data_mode<>'synthetic';
DROP INDEX objections_once;
CREATE UNIQUE INDEX objections_once ON objections (opportunity_id,reason,product_version,data_mode) WHERE ended_at IS NULL;
GRANT UPDATE (note) ON objections TO cme_app;
