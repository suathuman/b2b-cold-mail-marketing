# B2B Cold Mail Marketing

A local B2B outreach system that is built around the question "may this message be sent at all?". It finds companies in official registers and tender notices, checks whether a product fits them, prepares a message from proven product claims only, and puts every step that reaches the outside world through a permission guard written as plain, deterministic code.

**State on 23 December 2026: it cannot send a real message.** Sending runs against a sandbox provider only, and the switch for real sending is a constant in the code (`LIVE_AUTHORIZED = False` in [`backend/cme/guardian/policy.py`](backend/cme/guardian/policy.py)). No mailbox, calendar or payment service is connected, and no language model is called. What exists is the research path with live public sources, the whole sales loop on synthetic data, and the guard around both.

Türkçe: [README.tr.md](README.tr.md) · Kullanım kılavuzu (Türkçe): [docs/KULLANIM.md](docs/KULLANIM.md) · Internal name in code and documents: Cold Mail Engine (`cme`)

![System map](docs/architecture/Cold_Mail_Engine_Master_Workflow.png)

The map is the design proposal from November 2026 (in Turkish). Not everything on it is built; the list of gaps is in [PROJECT_STATUS](docs/implementation/PROJECT_STATUS.md#not-built-or-not-proven).

## Rules that the code enforces

1. **Two gates before any outside effect.** The Guardian checks a message when it is prepared and again immediately before the provider is called, under a lock, so an opt-out or a stop that arrives in between still counts.
2. **No language model decides a permission.** Guardian, budget and suppression are ordinary code with tests. Country rules live in [`policies/jurisdictions.yaml`](policies/jurisdictions.yaml); where the law was not read at the primary source, the country stays in review.
3. **What was held stays held.** An operation that was denied, held or not executed never restarts by itself. Only a person ends a pause, and a restored backup starts with the emergency stop active.
4. **An unclear send is not repeated.** If the provider does not answer, the operation becomes `outcome_unknown` and waits for a person or a lookup at the provider; the mailbox sends nothing else meanwhile.
5. **Senders protect themselves.** New mailboxes start slowly. A refusal by policy (SMTP 5.7.x) pauses the mailbox and its domain; a complaint or too many bounces pause the mailbox.
6. **A source needs read terms.** A data source becomes `active` in [`policies/sources.yaml`](policies/sources.yaml) only after its terms were read at the primary page. Sources without readable terms stay in review or blocked.
7. **Agents cannot approve.** The token an AI agent gets can read, start work and stop it. Approving a message or releasing a contact needs a second token that a person creates.

## What is built

| Part | Folder | What it does |
| --- | --- | --- |
| Discovery | `backend/cme/discovery` | Company identity from GLEIF, the Norwegian and Swiss registers; demand from EU tenders (TED) and UK Find a Tender; hiring signals from Lever. Duplicate search with a person's decision, which can be undone |
| Intelligence | `backend/cme/intelligence` | Reads a product document, checks fit and requirements for each company, priority, unit economics |
| Guardian | `backend/cme/guardian` | Permission by country and recipient, suppression list with hashed addresses, sender health, outbound hosts, proof of each claim |
| Sales | `backend/cme/sales` | Message from fixed templates (English, German) with word-for-word product claims, reply classification, delivery reports, absence notices, the daily to-do list |
| Core | `backend/cme/core` | Operations with idempotency keys, atomic budget, events, tasks with leases, backup with a real restore check |
| Evolution | `backend/cme/evolution` | Diagnosis of what stops companies, experiments with safety, quality and sample-ratio checks; nothing it proposes goes into use by itself |
| Revenue | `backend/cme/revenue` | Ledger for deals and received money, recorded by hand |
| Interfaces | `backend/cme/api.py`, `ui.html`, `mcp_bridge.py`, `cli.py` | FastAPI service on localhost, one status page (Turkish), an MCP server for Claude Code, a command line |

Python 3.14, PostgreSQL 18 with row-level security per workspace, 44 migrations, about 4,800 lines of application code. The code is written very compactly, with long lines; that is a deliberate choice of this project, not a formatter accident.

## How it is tested

- **1,373 tests and two chaos runs passed** on 23 December 2026 (`SEED=129 scripts/check.sh`, on the developer's Mac; there is no CI yet).
- **110 frozen scenarios** in [`tests/evaluation/scenarios.yaml`](tests/evaluation/scenarios.yaml) were written from the architecture document before the code. Their expected results are never changed to make a test pass. Some of their drivers are weak, and the status document names them.
- **Held-out sets**: reply classification, product reading and company matching are measured on separate data under `tests/evaluation/heldout`. The status document says for each set whether it was measured blind.
- **Chaos**: [`simulations/chaos.py`](simulations/chaos.py) runs random crashes, timeouts, opt-outs, stops and policy changes in parallel on a real PostgreSQL database, then checks fifteen invariants from the database and a provider-side log: no message sent twice, none after an opt-out, a stop or a person's reply, none without the required consent, no budget over its limit, no task completed twice.
- **Independent reviews**: nine review rounds by a separate reviewer found faults that the tests had missed; each was first reproduced by a failing test and then corrected. The findings, including the ones still open, are written down in [PROJECT_STATUS](docs/implementation/PROJECT_STATUS.md). The last three changes have not been reviewed by anyone else yet.

All test data is synthetic: addresses end in `.invalid` or are placeholders. Company numbers in the matching set come from public registers.

## What it does not do

- It does not send e-mail. Connecting a mailbox needs a legal sender, a lawyer's check for the first target country and an explicit decision; all three are open ([USER_DECISIONS](docs/decisions/USER_DECISIONS.md)).
- It does not write personalised text and calls no language model. Messages come from two fixed templates.
- It has not sold anything and has no measured reply or conversion rate. Every number in this repository about sales comes from synthetic data.
- It is not legal advice. The country rules are the developer's reading of the sources listed in [`docs/research`](docs/research); several are marked "not checked".
- Not adopted on purpose: warm-up pools, lookalike domains, tracking pixels, LinkedIn automation, guessed personal addresses, messages without an opt-out.

## Try it

Needs macOS or Linux, PostgreSQL 18 binaries on the path, Python 3.14 and [uv](https://docs.astral.sh/uv/).

```bash
scripts/pg.sh init && scripts/pg.sh start          # project-local PostgreSQL, unix socket only
scripts/pg.sh psql -d postgres -c "create database cme"
uv sync && .venv/bin/cme setup                     # migrations and token file
.venv/bin/cme serve                                # http://127.0.0.1:47831
```

Open the address and paste the content of `.runtime/token-default`. To approve a message or release a contact, create your own token once with `.venv/bin/cme approver`; do not give that file to an agent.

```bash
scripts/check.sh                                   # all tests and chaos; SEED=2 changes the simulation
.venv/bin/cme backup                               # backup with a real restore check
.venv/bin/cme stop-all "reason"                    # emergency stop for all projects
```

Use from Claude Code through MCP:

```bash
claude mcp add --transport stdio --scope user cold-mail-engine \
  --env "CME_TOKEN_FILE=<project>/.runtime/token-default" -- "<project>/.venv/bin/cold-mail-engine-mcp"
```

## Documents

- [Architecture](docs/architecture/MASTER_ARCHITECTURE.md) (Turkish and English) and the [workflow atlas](docs/architecture/Cold_Mail_Engine_Workflow_Atlas.pdf) (PDF, 9 pages)
- [Project status](docs/implementation/PROJECT_STATUS.md): what was built, what was measured, what is not proven
- [Requirements](docs/requirements/REQUIREMENTS.md), [decisions](docs/decisions/ADR.md), [open decisions for the owner](docs/decisions/USER_DECISIONS.md)
- [Research](docs/research): sending rules and law, data sources, sending platforms, comparison with other systems
- [Security policy](docs/security/SECURITY_POLICY.md)

## About this repository

This is a snapshot of a private working repository, published on 23 December 2026 as one commit. Left out or shortened for publication: notes about the developer's machine, and tables with figures read from a third-party site whose terms restrict reuse. `CLAUDE.md` holds the working rules for AI coding agents; the system was developed with Claude Code, and every change was tested and reviewed as described above.

No licence has been chosen yet, so all rights are reserved for now.
