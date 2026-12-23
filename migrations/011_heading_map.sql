-- Sections that the user chose for headings the reader does not know: {"heading text": "section" or "ignore"}
ALTER TABLE product_versions ADD COLUMN heading_map jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(heading_map)='object');
