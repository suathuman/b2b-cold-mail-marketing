# Security policy
- **Default deny.** An effect needs a verified rule for recipient and sender country, a passed QA for exactly this text, a free budget and no stop. The gate runs when the operation is prepared and again before dispatch.
- **Approval.** Every operation needs a person's approval for exactly the text shown; it expires after 24 hours. The token used by agents cannot approve. `cme approver` creates a separate token for the status page. Limit: an agent that can read files as the same Mac user could read that token too (G-04).
- **Opt-out wins.** Opt-out, complaint and refusal suppress the writer and the person originally contacted. They take the effect lock exclusively. A send already handed to the provider cannot be recalled.
- **Answers.** Only a short, clear refusal suppresses for good. Every other human answer holds the contact until a person with the approver token releases it.
- **Never retry blindly.** An unknown result is looked up. "Absent" counts only after 15 minutes. A late success is recorded for review.
- **One message, one live operation**, enforced by a database index.
- **Workspaces** are separated by row level security and by foreign keys that include the workspace.
- **Stops.** A workspace can stop itself in the status page. `cme stop-all "<reason>"` stops everything; only the database owner can clear it with `cme clear-stop-all`.
- **Network.** Only listed hosts over HTTPS, public addresses only, checked again at each redirect.
- **Service** listens on 127.0.0.1 and requires a token.
- **Restore** never continues by itself: open operations are held and a global stop is set.
- **No secrets or real personal data** in Git, logs or documents. `.runtime/` is ignored by Git.
Known weaknesses: G-04, G-05, G-06, G-08 and G-11 in `../implementation/PROJECT_STATUS.md`.
