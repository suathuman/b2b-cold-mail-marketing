-- Whether money is real is fixed when the deal starts. Uploading the product again cannot turn test money into real money.
ALTER TABLE deals ADD COLUMN data_mode text NOT NULL DEFAULT 'synthetic' CHECK (data_mode IN ('synthetic','live'));
