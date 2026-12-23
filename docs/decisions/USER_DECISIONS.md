# Open decisions for the user
| ID | Question | Effect while open |
|---|---|---|
| D-01 | Which real product comes first? A document with the headings from the README tool description is enough. | Only a synthetic product was tested |
| D-02 | Is there a budget for a language model API, and how much per month? | Only structured documents can be analysed; no message drafts are generated |
| D-03 | Who is the legal sender (company, address, country)? | Every outreach stays blocked |
| D-04 | Request Zefix credentials from the Swiss registry office? | Swiss identities come from GLEIF only (companies with an LEI) |
| D-05 | Install Rust for the Mac app (several GB)? | Status page in the browser only |
| D-06 | Lawyer check of outreach rules, first target country | CH and DE need consent, UK and other EU countries stay in review |
| D-07 | Start the service at login? | It runs until the Mac restarts |
| D-08 | Which tender notices count as demand besides open calls: planning notices and market consultations (early contact is normal there), award notices (a competitor has just won)? | Open calls count, as the architecture document says. Plans count only in a search where the box is ticked. Award notices never |
| D-09 | Connect a mailbox for real sending? Needs a sender (D-03), a separate subdomain, a Microsoft 365 mailbox (about 7 USD a month, price not confirmed at the official page) and the lawyer check (D-06) | Nothing is sent. The adapter is tested against a fake server only. Also needed before the first real message: reading inbox and junk with a pause when that fails, a dated SPF/DKIM/DMARC proof, sending window and gap, a rolling 24-hour limit, and an unsubscribe header (Graph JSON cannot set one, so MIME) |
| D-10 | Allow first messages to companies in the United Kingdom (company bodies only) and to professionals in France? The primary texts were read and support it under conditions | Both stay in review |
| D-11 | Is an approved message that software sends to one Swiss company "mass advertising"? For a lawyer | Switzerland needs consent |
| D-12 | Address verifier (for example Bouncer, 8 USD for 1,000 addresses)? | No address can become "verified" without an answer from the person |
| D-13 | Register for Companies House (UK), Zefix REST or SAM.gov (all free, need an account)? | These sources stay off |
| D-14 | For a lawyer: is a text that a person approved and software sent still "sent by a human" under Art. 50 of the EU AI Act (applies since 2 August 2026, reported by an agent, not checked)? | No model writes texts, nothing is sent |
| D-15 | For a lawyer: wording of the notice in the first message that names the data source and the right to object (GDPR Art. 14 and 21) | No real contact is imported |
| D-16 | Ask TrustMRR for permission to read its data regularly? Its terms forbid rebuilding the database or grounding a model with it through the API | It was read once by hand-made requests; no import |
| D-17 | Offer a free tender-fit check on a website, so companies come by themselves? Needs hosting and a privacy text | Not built |
| D-18 | May the machine write again to a former customer (deal ended or delivered)? If yes, after how long and by whose click? | Never by machine and nobody can lift it on the page; people write there themselves |
| D-19 | Who starts a message again that only had to wait (daily limit, 14 days between messages): the machine when the time is over, or a person each time? | Nobody: it has to be prepared again, so a slow start of a sender does not work as a queue |
