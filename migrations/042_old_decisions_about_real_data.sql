-- Migration 039 gave every decision that existed then the kind 'synthetic', also one that was made about real data, so its line looked open again.
-- A decision from before 039 goes to the real data only where it cannot have meant anything else: there was real data for its line and no test data.
-- Where both kinds existed nobody can tell which one was meant. Such a decision stays, and at worst a line is shown as open once more.
UPDATE feedback_decisions d SET data_mode='live'
WHERE d.data_mode='synthetic' AND d.created_at < (SELECT applied_at FROM schema_migrations WHERE version=39)
  AND CASE
    WHEN d.key LIKE 'objection:%' THEN
      EXISTS (SELECT 1 FROM objections b JOIN opportunities o ON o.id=b.opportunity_id WHERE o.product_id=d.product_id AND b.reason=substr(d.key,11) AND b.created_at<=d.created_at AND b.data_mode='live')
      AND NOT EXISTS (SELECT 1 FROM objections b JOIN opportunities o ON o.id=b.opportunity_id WHERE o.product_id=d.product_id AND b.reason=substr(d.key,11) AND b.created_at<=d.created_at AND b.data_mode='synthetic')
    WHEN d.key LIKE 'not_fit:%' AND d.key<>'not_fit:OTHER' THEN
      EXISTS (SELECT 1 FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version
              WHERE o.product_id=d.product_id AND o.decision='not_fit' AND o.profile->'reasons' ? substr(d.key,9) AND k.data_mode='live' AND v.data_mode<>'synthetic')
      AND NOT EXISTS (SELECT 1 FROM opportunities o JOIN companies k ON k.id=o.company_id JOIN products p ON p.id=o.product_id JOIN product_versions v ON v.product_id=p.id AND v.version=p.current_version
              WHERE o.product_id=d.product_id AND o.decision='not_fit' AND o.profile->'reasons' ? substr(d.key,9) AND NOT (k.data_mode='live' AND v.data_mode<>'synthetic'))
    ELSE false END;
