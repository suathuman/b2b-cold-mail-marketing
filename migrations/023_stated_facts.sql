-- What a person stated about this exact document text: maturity, languages, industries, minimums. A key that is missing means: use the reading.
ALTER TABLE product_versions ADD COLUMN stated jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(stated)='object');
