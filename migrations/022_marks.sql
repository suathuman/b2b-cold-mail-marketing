-- What the person decided about one notice. It sorts the list only and never permits or blocks a message.
ALTER TABLE opportunities ADD COLUMN mark jsonb;
