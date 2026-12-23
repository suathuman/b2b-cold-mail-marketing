# Architecture decisions (21 Dec 2026)
| ID | Decision | Reason | Alternative | Way back |
|---|---|---|---|---|
| I-01 | Python 3.14 from Homebrew, uv lock file | All needed wheels exist; the 3.12 that uv finds first lives on the external SSD | 3.12 | change `requires-python` |
| I-02 | PostgreSQL 18 from Homebrew, own cluster in `.runtime`, Unix socket only | Docker is not running; section 4.2 asks for real PostgreSQL concurrency; no global service | Docker, SQLite | dump and restore |
| I-03 | Row level security plus a separate role without superuser rights | A missing filter in the code cannot leak another project | filters in code only | - |
| I-04 | One effect lock: dispatch shared, stop and opt-out exclusive | After an opt-out is saved, no new dispatch can start. A test found a deadlock with the reverse lock order. | per-contact lock | - |
| I-05 | Rules are YAML data with source and `verified` flag; unverified leads to review | Law changes faster than code | rules in code | - |
| I-06 | Sender country is checked as well as recipient country | Section 10.1 | recipient only | - |
| I-07 | Status page instead of Tauri | No Rust installed; about 12 GB free disk | Tauri now | planned for P06 |
| I-08 | No language model in the runtime | No model budget is approved. Passport, QA and reply classes are fixed rules. | model API | user decision D-02 |
| I-09 | SHAB is not used although its API answers | robots.txt disallows all and terms could not be read | use it anyway | review terms |
| I-10 | pgvector installed and checked, not used | Nothing needs semantic search yet | - | - |
| I-11 | A product document may be read by the calling agent, line by line, into fixed sections; a person accepts | D-02 is open, and the rules miss most of an unknown document. The agent chooses only from lines that exist, proof and negation stay with the rules | model API in the runtime | drop accepted lines, new version |
| I-12 | One workspace and one token for each project (`cme project <name>`) | Row level security then separates projects without new code | one shared workspace | - |
| I-13 | Find a Tender: search only finds candidates, the state comes from the whole history of each procedure | The tender filter of the service leaves out corrections and cancellations | trust the list | - |
| I-14 | Instantly, Smartlead and Woodpecker are not connected; Microsoft Graph is the first candidate | A person approves each exact text; Instantly has no call for one new message; with Graph the queue stays here, so an opt-out counts until the last moment. Sources: `docs/research/2026-12-22-sending-platforms.md` | Woodpecker second | adapter interface is the same |
| I-15 | No warm-up network. A slow start with real messages and an automatic pause | Spamhaus lists senders that simulate opens and replies | bought warm-up | - |
| I-16 | Priority groups A to D order the list and are never read by the Guardian | Specification: a score is no permission | one number | - |
| I-17 | An unclear result at the mail service stays unclear | Microsoft documents neither idempotency nor what happens after a timeout. That a sent message shows `isDraft=false` under the same id is an assumption from the pages, not stated there; check it with a real mailbox before D-09. Open there too: drafts that were not sent stay in the mailbox, and a 401 does not yet mark the sender | send again | a person looks into the mailbox |
| I-18 | Swiss register through LINDAS: at most 10 searches in 24 hours, none twice | Its fair use page (read 2026-12-22) asks for few, different, named requests; the purpose text has no index | download the whole register | raise `daily_searches` |
| I-19 | A cancellation notice in the United Kingdom with a lot still active is a warning, not an end | Of 5 real cancellations 2 were contracts after award, 2 complete, 1 cancelled | treat all as ended | - |
| I-20 | Limit, pause and ramp belong to the mailbox, not to a profile. After a restore a mailbox is paused when messages or bounces after the backup are missing | Independent review: a second profile with another postal address escaped the pause; a restore set the count of the day to zero | - | Open before D-09: the same mailbox in two projects is counted in each project alone, because projects cannot see each other |
| I-21 | The search limit of a public service counts for the whole installation; the same answer is refused only inside one project | The service sees one client, and projects do not share companies | - | - |
