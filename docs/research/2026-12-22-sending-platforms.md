<!-- Report of a research agent on sending platforms, 22 December 2026, unchanged. An agent report is no proof: what the engine relies on was read again, see docs/decisions. Not legal advice. -->

# Which sending connection first (checked 2026-12-22)

Bracketed numbers point to the source list. O = official, T = third-party.

## Recommendation
1. **First: a Microsoft 365 mailbox via Microsoft Graph**, behind a neutral "mail transport" interface.
   - It is the only option where official docs answer all three key questions: exact text, stopping a message, and checking after a timeout.
   - The queue stays local, so an opt-out is a local check just before sending.
   - Costs: no warmup, no unibox, no ready-made webhooks.
   - Risk: Microsoft says bulk mail is "not a supported use", best-effort only, and it blocks spam senders at undisclosed limits [1 O]. It advises using a separate subdomain, not the primary domain, for bulk mail.
2. **Second: Woodpecker.** It is the cheapest verified plan with API and webhooks, and has a documented one-prospect send.
3. **Smartlead** has the best retry protection, but needs the $94 plan.
4. **Avoid the Gmail API for cold mail.** Google's policy disallows Gmail scopes for apps that "distribute spam or unsolicited commercial mail"; bulk commercial mail needs consent [2 O]. The Workspace AUP also bans unsolicited mass email [3 O]. The policy's internal-use relief covers its additional restricted-scope requirements; do not read it as permission for cold mail.

## Comparison

| | Price; API / webhooks | One exact new message | Opt-out vs queued | After timeout |
|---|---|---|---|---|
| **Graph** | Business Basic $7/user/mo [4 T] | Yes: JSON or MIME [5 O] | Queue is local | Look up draft by immutable ID [6 O] |
| **Woodpecker** | 5,000 mails: 39/mo, or 280/yr. API+webhook add-on: 20/mo. Same figures in CHF, USD, EUR [7 O, read from embedded page data, assumed cents] | Yes, one-prospect campaign; `track_opens:false`; footer not added [8 O] | Pause/stop campaign; blacklist applied during processing [9 O] | No idempotency found; each successful POST creates a new campaign |
| **Smartlead** | Base $39: no API. **Pro $94** ($78 annual): both [10 O] | Yes, `send-email/initiate`; tracking and block-list check undocumented [11 O] | Pausing a lead marks drafted mails `STOPPED` [12 O] | Idempotency header, 24 h [13 O] |
| **Instantly** | Growth $47: API [14, 15 O]. Webhooks need Hypergrowth [16 O]: $107, though the Bundles section shows $358 [14 O] | **No** new-thread single send; only reply, test, campaign [17 O] | Pause campaign; block-list effect on scheduled mail unverified | Reply only: `send_outcome_unknown` + `email_id`. `idempotency_key` on bulk lead add |
| **lemlist** | $69 ($55 annual), API included [18 O]; monthly label inferred | Yes, HTML, needs an existing contact/lead; tracking undocumented [19 O] | "Pauses… without affecting scheduled leads" [20 O]: ambiguous | Nothing found |
| **Saleshandy** | Starter $41 ($34): API. Pro $99 ($76): webhooks listed [21 O] | None found; sequence, test and reply only [22 O] | Activate/pause sequence | Nothing found |

**Exact text:** no platform guarantees byte-identical delivery. Woodpecker interprets `{{snippets}}` and spintax [23 O], so reject those characters. Test each connection by comparing the received source with the approved text.

**Polling matters:** a local engine has no public webhook address by default. If polling is enough, Instantly Growth and Saleshandy Starter become usable, but the missing single send remains.

## API basics

| | Base, auth | Limits | Webhook check |
|---|---|---|---|
| Woodpecker | `api.woodpecker.co/rest`, v2 (some v1), `x-api-key` | 1 at a time, 6 queued, 15 s wait [24 O] | Custom headers; retries with backoff [25 O]; no signature found |
| Smartlead | `server.smartlead.ai/api/v1`, `?api_key=` (key in URL: keep out of logs) | 200/min [26 O] | HMAC-SHA256, `webhook-signature` [27 O] |
| Instantly | `api.instantly.ai/api/v2`, Bearer | 100/s, 6,000/min [28 O]; email list 20/min [17 O] | Custom headers; "not signed" [29 T] |
| lemlist | `api.lemlist.com/api`, Basic (empty user) | 20 per 2 s [30 O] | Secret echoed in body, not HMAC [31 O] |
| Saleshandy | `open-api.saleshandy.com/v1`, `x-api-key` | Unnumbered "fair usage" [22 O] | Up to 5 custom headers [32 O] |

**Webhook fields**
- Instantly: `timestamp, event_type, workspace, campaign_id, lead_email, email_account, email_id, reply_text` and others [33 O].
- Smartlead `EMAIL_REPLY`: `from_email, to_email, reply_body, campaign_id, stats_id, sent_message.message_id, reply_message.in_reply_to` and others [34 O].

**Tracking off:** Instantly `open_tracking` / `link_tracking` [17]; lemlist `disableTrackOpen` / `disableTrackClick` [35 O]; Woodpecker `track_opens` [8]. Smartlead uses `track_settings`, but its page gives two spellings (`DONT_TRACK_EMAIL_OPEN` and `DONT_EMAIL_OPEN`) [36 O].

## Endpoints: best two

**Microsoft Graph** (`https://graph.microsoft.com/v1.0`, OAuth)
- Create draft: `POST /me/messages` with `Prefer: IdType="ImmutableId"`; needs `Mail.ReadWrite` [37 O]. Store the returned `id` before sending.
- Send: `POST /me/messages/{id}/send`; needs `Mail.Send`; returns 202 with no body [38 O]. 202 means accepted, not delivered [5].
- After a timeout: `GET /me/messages/{id}`. The Sent Items copy may appear late [6], so "not found yet" does not mean "not sent". Never resend automatically.
- `internetMessageId` is updatable only while a draft [39 O].
- Reply in thread: `POST /me/messages/{id}/createReply`, then send [40 O].
- Read replies: `GET /me/mailFolders/{id}/messages/delta` [41 O].
- Limits: 10,000 recipients/day and 30 messages/min [42 O]; 10,000 API requests per 10 min per app and mailbox [43 O].
- Warmup, campaigns, blocklist, stop-all: none; build locally.
- Prefer Graph over SMTP passwords: basic-auth SMTP is due to be off by default for existing tenants at the end of December 2026, though admins can re-enable it [44 O, search excerpt]. OAuth is unaffected.

**Woodpecker** (`https://api.woodpecker.co/rest`) [index 45 O]
- Mailboxes: `GET /v2/mailboxes` (includes `warmup_data.status`); `POST /v2/mailboxes/manual_connection/bulk`.
- Warmup start/stop: **no endpoint found**.
- One message: `POST /v2/campaigns/create_and_run_simple_campaign` with `email_account_id, subject, message, prospect_email, track_opens`. It starts at once, but sending may be delayed [8].
- Unstarted campaign: `POST /v2/campaigns/create-draft`, then `POST /v2/campaigns/{id}/run`.
- Halt: `POST /v2/campaigns/{id}/pause` or `/stop`. No account-wide stop found, so loop over campaigns.
- Inbox: `GET /v2/inbox/messages`; `POST /v2/inbox/messages/{id}/reply`.
- Blacklist: `POST /v2/blacklist/emails`, body `{"emails":[…]}`, max 500.
- Webhooks: `POST /v1/webhooks/subscribe` (legacy). Events include `campaign_sent`, replied, bounced, opt-out.
- After a timeout: check `GET /v1/prospects?campaigns_details=true&search=…` before any retry. This is my suggested workaround, not a documented guarantee.

**If Smartlead is chosen instead**
- Send `X-Smartlead-Idempotency-Key` on every POST. 5xx and 408 answers are not stored, so a retry after them runs again; its docs tell agents to treat sends as one-shot [13].
- `/campaigns/create` starts as DRAFTED. `POST /campaigns/bulk-status` pauses or stops up to 100 campaigns. `STOPPED` is permanent.
- Warmup: `POST /email-accounts/{id}/warmup`, `GET /email-accounts/{id}/warmup-stats`.

## Warmup and terms
- Smartlead's warmup pool exchanges mail between accounts, opening, replying and marking as important [46 O].
- Instantly's API has warmup enable/disable and `warmup_status` [17]. Its terms impose confidentiality on pool data, with damages of at least $5,000 per breach [47 O].
- lemlist has warmup start, pause and settings endpoints [48 O]. Saleshandy uses a partner, TrulyInbox [49 O].
- I found **no official Google or Microsoft text naming warmup networks**. GMass says Google threatened its Gmail API access over warmup in late 2022 [50 T]. Google does bar using multiple accounts to "circumvent filters" [2], and advises starting low with engaged users and not buying addresses [51 O].
- My advice: ramp up slowly with real mail; no warmup pool at first.
- **List source and consent:**
  - Smartlead strictly prohibits "unsolicited commercial electronic messages" as defined by applicable spam laws, including the recipient's country [52 O].
  - Woodpecker bans spam, defined as irrelevant and/or unsolicited *bulk* messages [53 O].
  - Instantly puts legality and consent on the customer [47] and requires an opt-out in every campaign [54 O].
  - lemlist requires an unsubscribe link in every campaign; bought or scraped lists must follow local privacy rules [55 O].
- **Data location:**
  - lemlist: servers in France (OVH), though its DPA wording is softer [56 O, excerpts].
  - Smartlead: DPA names AWS Sydney [57 O]; its sub-processor list says USA [58 O, excerpt].
  - Instantly: US company; DPA has EU SCCs with Swiss modifications but no hosting country [59 O].

## Not verified
- Whether any platform sends text byte-identical.
- Woodpecker and Saleshandy DPA and hosting; Saleshandy rate limits.
- Official Microsoft 365 price (page timed out); Microsoft's Acceptable Use Policy text.
- lemwarm plan inclusion; lemlist webhook plan.
- Initial status of a new Instantly campaign; the end of Instantly's terms (page truncated).
- Whether Gmail keeps a self-set Message-ID. Searching with `rfc822msgid:` is official [60 O].
- Swiss, German and Austrian law on cold email: not researched. It needs a check before any live send.

One tool automatically saved a 67 KB page copy in the session's `tool-results` folder; I wrote no other files.

## Sources
1 learn.microsoft.com/en-us/defender-office-365/outbound-spam-protection-about
2 developers.google.com/workspace/workspace-api-user-data-developer-policy
3 workspace.google.com/intl/en/terms/use_policy/
4 saaspricealerts.com/price-increases/microsoft-365-2026/
5 learn.microsoft.com/en-us/graph/api/user-sendmail
6 learn.microsoft.com/en-us/graph/outlook-immutable-id
7 woodpecker.co/pricing/
8 developers.woodpecker.co/docs/campaigns/POST-create-and-run-simple-campaign.md
9 developers.woodpecker.co/docs/blacklist-domains-emails/post-emails.md
10 smartlead.ai/pricing.md
11 api.smartlead.ai/api-reference/utilities/send-single-email
12 api.smartlead.ai/api-reference/leads/pause
13 api.smartlead.ai/guides/error-handling
14 instantly.ai/pricing
15 help.instantly.ai/en/articles/10432807-api-v2
16 help.instantly.ai/en/articles/6261906-how-to-use-webhooks
17 api.instantly.ai/openapi/api_v2.json
18 lemlist.com/pricing
19 developer.lemlist.com/api-reference/endpoints/inbox/send-email
20 developer.lemlist.com/api-reference/endpoints/campaigns/pause-campaign
21 saleshandy.com/pricing/
22 developer.saleshandy.com
23 developers.woodpecker.co/docs/campaigns/POST-add-step.md
24 developers.woodpecker.co/docs/getting-started/rate-limiting.md
25 developers.woodpecker.co/docs/webhooks.md
26 api.smartlead.ai/guides/rate-limits
27 api.smartlead.ai/api-reference/webhooks/signing-secret
28 developer.instantly.ai/getting-started/rate-limit
29 hookdeck.com/webhooks/skills/instantly-webhooks
30 developer.lemlist.com/api-reference/getting-started/rate-limits
31 developer.lemlist.com/api-reference/endpoints/webhooks/add-webhook
32 developer.saleshandy.com/api-reference/webhook/create
33 developer.instantly.ai/guides/webhook-events
34 api.smartlead.ai/api-reference/webhooks/events
35 developer.lemlist.com/api-reference/endpoints/campaigns/update-campaign
36 api.smartlead.ai/api-reference/campaigns/update-settings
37 learn.microsoft.com/en-us/graph/api/user-post-messages
38 learn.microsoft.com/en-us/graph/api/message-send
39 learn.microsoft.com/en-us/graph/api/message-update
40 learn.microsoft.com/en-us/graph/api/message-createreply
41 learn.microsoft.com/en-us/graph/api/message-delta
42 learn.microsoft.com/en-us/office365/servicedescriptions/exchange-online-service-description/exchange-online-limits
43 learn.microsoft.com/en-us/graph/throttling-limits
44 techcommunity.microsoft.com/blog/exchange/updated-exchange-online-smtp-auth-basic-authentication-deprecation-timeline/4489835
45 developers.woodpecker.co/llms.txt
46 api.smartlead.ai/guides/email-warmup
47 instantly.ai/terms
48 developer.lemlist.com/llms.txt
49 docs.saleshandy.com/en/articles/7146556-transition-to-trulyinbox-for-email-warm-up
50 gmass.co/blog/warmup-shutting-down/
51 support.google.com/mail/answer/81126
52 smartlead.ai/new-terms-and-conditions
53 woodpecker.co/terms-of-service/
54 instantly.ai/instantly-sending-policy
55 lemlist.com/legal/sending-policy
56 help.lemlist.com/en/articles/10213761-how-lemlist-handles-gdpr-compliance; lemlist.com/legal/dpa
57 smartlead.ai/dpa
58 helpcenter.smartlead.ai/en/articles/137-smartlead-sub-processors
59 instantly.ai/dpa
60 developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages/list
