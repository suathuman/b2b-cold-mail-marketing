-- A mailbox can get a second reason to stop while it is stopped already. also_paused holds what came later, in the order it came.
-- Ending a pause puts the next one in its place, so a person ends each of them.
ALTER TABLE sender_profiles ADD COLUMN also_paused text[] NOT NULL DEFAULT '{}';
-- Until now a refusal of the domain was looked up at the moment an older pause ended. It is written down here for the mailboxes that wait under an older pause.
UPDATE sender_profiles p SET also_paused='{DOMAIN_REFUSED_BY_POLICY_5_7}'
WHERE p.health='paused' AND p.pause_reason IS DISTINCT FROM 'DOMAIN_REFUSED_BY_POLICY_5_7' AND p.pause_reason IS DISTINCT FROM 'REFUSED_BY_POLICY_5_7'
  AND EXISTS (SELECT 1 FROM sender_profiles q WHERE q.workspace_id=p.workspace_id AND q.health='paused' AND q.pause_reason IN ('DOMAIN_REFUSED_BY_POLICY_5_7','REFUSED_BY_POLICY_5_7')
    AND (split_part(lower(p.email),'@',2)=split_part(lower(q.email),'@',2)
      OR right(split_part(lower(p.email),'@',2),length(split_part(lower(q.email),'@',2))+1)='.'||split_part(lower(q.email),'@',2)
      OR right(split_part(lower(q.email),'@',2),length(split_part(lower(p.email),'@',2))+1)='.'||split_part(lower(p.email),'@',2)));
