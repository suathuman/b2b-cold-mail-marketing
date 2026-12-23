# How commercial outreach platforms are built (22 December 2026)

Report of a research agent, shortened. "read" means the agent read the public documentation; **checked** means I opened the source again myself. Vendor statements are no proof of quality.
Prefixes: U = docs.unifygtm.com/reference/, I = help.instantly.ai/en/articles/, S = helpcenter.smartlead.ai/en/articles/, F = help.salesforge.ai/en/articles/, H = docs.saleshandy.com/en/articles/, Q = help.quickmail.com/, N = help.hunter.io/en/articles/

| # | Mechanism | Who, values, source | Ours on 22 December | Open question |
|---|---|---|---|---|
| 1 | A bounce can be the fault of the sender | QuickMail pauses on 5.1.8, 5.1.90, 5.7.501 (Q troubleshooting/...sender-related-bounces/); Microsoft's list, **checked** | was wrong: every 5.1.x blamed the address. Corrected | - |
| 2 | Send only when the inbox was read shortly before | Outreach `sendRequiresSync` (api.outreach.io/api/v2/schema/openapi.json); Instantly follows up after replies when an account is cut off (I 13886841) | no inbox is read, no such gate | needed before a real mailbox (D-09) |
| 3 | A reply stops the whole company | Smartlead by category, not for absence notices, never by free-mail domain (S 472); Woodpecker; Apollo | only the writer and the addressee are held | - |
| 4 | Absence notice with a return date | Salesforge +3 days, unclear date goes to a person (F 10333686); Unify 14 days | held for a person, no date | - |
| 5 | Sending window, time zone, holidays, gap | Unify (U sequences/send-schedules.md); Woodpecker; Salesforge never guesses a zone from an address (F 10333695) | daily limit only | - |
| 6 | People per company at one time | Instantly 2 a day (I 12578026); Salesforge one at a time (F 10333657) | none | - |
| 7 | "Why is nothing going out?" | Instantly `not_sending_status`; Hunter with the next time (N 10511329); Reply.io counts per reason | reasons per message only | - |
| 8 | One work list for the day, ordered by priority and due time | Unify (U tasks/settings.md); HubSpot | separate lists | - |
| 9 | Own lifetime per type of signal, negative signals | Unify (U book-of-business/book-rankings.md) | one half-life of 30 days for all | - |
| 10 | More reply classes: referral, left job, new contact data, has a solution | Unify, 16 tags (U sequences/replies.md) | 11 classes | a referred person needs an own legal basis |
| 11 | Preview what a changed rule would do | Unify (U sequences/exclusions.md) | none | - |
| 12 | Test a score on known records before use | Common Room; HubSpot keeps fit and engagement apart | uncalibrated groups with reasons | needs real outcomes |
| 13 | Follow-ups before new contacts within one limit | Instantly, Saleshandy; Salesforge the other way round | no follow-up steps | later |
| 14 | Recognise mail security gateways from MX records | Salesforge (F 10333693) | MX look-ups are off | new outside traffic: user |
| 15 | Enrichment in steps, stop at the first valid result, filter before enriching | Clay (university.clay.com/docs/work-email-waterfall); Trigify | budgets, no paid provider | D-12 |

Values read: new messages per mailbox and day 15 to 30 recommended (QuickMail and Saleshandy 15, Instantly 30); gap 30 s (Hunter), 60 to 190 s (Saleshandy), 9 min plus up to 5 at random (Instantly); bounce pause at 5% after 200 mails (Instantly). Ours: at most 20 a day, pause at 2 bounces in 50.

Design errors of others to test for: a person who replied starts again after a move (Instantly); bounce rate divided by all leads and not by mails sent (Smartlead, S 210); no bounce protection for 7 days after a resume (Instantly, I 9823139); a setting answered with "ok" but not applied (Smartlead); a new step sent at once to everyone who had finished (S 46); a backlog that leaves in one burst after a pause (QuickMail); samples approved instead of texts (AiSDR).

Not read: help centres of Apollo and Warmly (403), Trustpilot (robots.txt), terms of Apify actors, Salesloft beyond its index, Mailshake, Lavender, 11x.
Hunter says France asks for consent to tracking pixels since 14 July 2026 (N 16000680): vendor statement, not checked at the authority. Tracking stays off here.
