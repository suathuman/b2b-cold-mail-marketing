ALTER TABLE opportunities ADD CONSTRAINT opportunities_id_ws UNIQUE (id,workspace_id);
ALTER TABLE deals ADD COLUMN opportunity_id uuid, ADD COLUMN created_at timestamptz NOT NULL DEFAULT now(),
  ADD CONSTRAINT deals_opportunity_ws FOREIGN KEY (opportunity_id,workspace_id) REFERENCES opportunities(id,workspace_id);
ALTER TABLE messages DROP CONSTRAINT messages_opportunity_id_fkey, ADD CONSTRAINT messages_opportunity_ws FOREIGN KEY (opportunity_id,workspace_id) REFERENCES opportunities(id,workspace_id);
-- one open deal for an opportunity; after it was lost a new one may start
CREATE UNIQUE INDEX one_open_deal ON deals (opportunity_id) WHERE stage NOT IN ('lost','disqualified','cancelled');
