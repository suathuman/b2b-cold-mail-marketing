# Cold Mail Engine
Source of truth: `docs/architecture/MASTER_ARCHITECTURE.md`. Current state and gaps: `docs/implementation/PROJECT_STATUS.md`. Read both first.
- Never edit `tests/evaluation/scenarios.yaml` to make a test pass. It is frozen.
- No paid API, no model API call and no real message without a recorded user decision (`docs/decisions/USER_DECISIONS.md`).
- Guardian, budget and suppression rules are deterministic code. Take the effect lock before any row lock.
- An applied migration is never changed; add a new one.
- Never delete user files. No push to a remote without the owner's decision.
- Tests need the local Postgres (`scripts/pg.sh start`). `simulations/chaos.py` is part of the check for every change in `core/` or `guardian/`.
- Secrets (`hash.key`, tokens) stay in `~/.config/cold-mail-engine`; `.runtime` holds links to them. Never copy them into a synced or shared folder.
- Temporary files: `.runtime/tmp`. Stop Postgres (`scripts/pg.sh stop`) and the service before the disk they run from is removed.
- Tests use their own cluster (`scripts/pg.sh test start`), never the one with the real data.
- A new source needs terms that were read at the primary page before it becomes `active` in `policies/sources.yaml`. An agent report is no proof. Quote country codes: YAML reads NO as false.
