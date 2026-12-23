ALTER TABLE product_versions ADD COLUMN data_mode text NOT NULL DEFAULT 'user_document' CHECK (data_mode IN ('synthetic','user_document'));
