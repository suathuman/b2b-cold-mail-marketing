-- Migration 042 also moved old decisions about "companies that did not meet a requirement" to the real data, judged by the companies that have this line today.
-- Which companies had it when the decision was made is recorded nowhere, so that could put a decision on real data nobody has looked at. These go back; the line of real data is shown as open once more.
-- Decisions about a reason a person recorded stay: there the time of the reason is known and 042 used it.
UPDATE feedback_decisions d SET data_mode='synthetic'
WHERE d.data_mode='live' AND d.key LIKE 'not_fit:%' AND d.created_at < (SELECT applied_at FROM schema_migrations WHERE version=39);
