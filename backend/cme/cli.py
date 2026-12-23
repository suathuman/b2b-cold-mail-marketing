"""cme setup | serve | backup. Tokens are stored as hashes; the plain token is in a 0600 file."""
import argparse, hashlib, os, re, secrets, shlex
import psycopg
from .db import ROOT, migrate, params
PORT = int(os.environ.get("CME_PORT", "47831"))

def token_file(name):
    """Beside the address key. Where .runtime/hash.key is a link (project on an external disk), secrets stay in the folder it points to."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}", name): raise SystemExit("a name has letters, digits, dot, hyphen and underscore only")
    return (ROOT / ".runtime/hash.key").resolve().parent / f"token-{name}"

def new_token(dbname, workspace, scopes, label):
    t = "cme_" + secrets.token_urlsafe(32)
    with psycopg.connect(**params("cme_owner", dbname)) as c:
        w = c.execute("INSERT INTO workspaces(name) VALUES (%s) ON CONFLICT (name) DO UPDATE SET name=excluded.name RETURNING id", (workspace,)).fetchone()["id"]
        c.execute("INSERT INTO api_tokens VALUES (%s,%s,%s,%s)", (hashlib.sha256(t.encode()).hexdigest(), w, scopes, label))
    return t

def main():
    p = argparse.ArgumentParser(prog="cme"); s = p.add_subparsers(dest="cmd", required=True)
    a = s.add_parser("setup"); a.add_argument("--workspace", default="default"); a.add_argument("--confirm-key", action="store_true"); s.add_parser("serve"); s.add_parser("backup"); g = s.add_parser("stop-all"); g.add_argument("reason"); s.add_parser("clear-stop-all"); u = s.add_parser("unblock-budget"); u.add_argument("name"); u.add_argument("--workspace", default="default"); s.add_parser("approver").add_argument("--workspace", default="default"); s.add_parser("project").add_argument("name")
    o = p.parse_args(); db = os.environ.get("CME_DB", "cme")
    if o.cmd == "setup":
        print("migrations applied:", migrate(db, confirm_key=o.confirm_key)); f = token_file(o.workspace)
        if f.exists(): print("token file exists:", f); return
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, new_token(db, o.workspace, ["read", "write", "live_read"], "local").encode()); os.close(fd); print("token file:", f)
    elif o.cmd == "serve":
        import resource, uvicorn
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        if soft < 4096: resource.setrlimit(resource.RLIMIT_NOFILE, (4096 if hard == resource.RLIM_INFINITY else min(4096, hard), hard))  # silent connections must not use up the handles that a stop needs
        from .api import create_app
        from .guardian.policy import check_key
        with psycopg.connect(**params("cme_owner", db)) as c: check_key(c)
        uvicorn.run(create_app(port=PORT), host="127.0.0.1", port=PORT, log_level="warning")
    elif o.cmd == "approver":  # separate from the token that agents use, so an agent cannot approve its own message
        f = token_file(f"approver-{o.workspace}")
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, new_token(db, o.workspace, ["read", "write", "live_read", "approve", "admin"], "approver").encode()); os.close(fd); print("token file:", f)
    elif o.cmd == "project":  # every project gets its own workspace, so its products and companies stay apart
        f = token_file(o.name)
        if o.name != o.name.lower(): raise SystemExit("use small letters: the disk does not tell token-Shop from token-shop")
        if o.name.startswith("approver-") or o.name == "default": raise SystemExit("this name is reserved")
        if f.exists(): print("exists already:", f)
        else:
            fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, new_token(db, o.name, ["read", "write", "live_read"], "project").encode()); os.close(fd); print("token file:", f)
        print("Run this inside the project folder. It applies to that folder only:\n  claude mcp add --transport stdio --scope local cold-mail-engine --env " + shlex.quote(f"CME_TOKEN_FILE={f}") + " -- " + shlex.quote(str(ROOT / ".venv/bin/cold-mail-engine-mcp")) + "\nYour own approver token for it: cme approver --workspace " + o.name)
    elif o.cmd == "unblock-budget":
        with psycopg.connect(**params("cme_owner", db)) as c: print("unblocked:", [r["name"] for r in c.execute("UPDATE budgets SET blocked_reason=NULL WHERE name=%s AND workspace_id=(SELECT id FROM workspaces WHERE name=%s) AND blocked_reason IS NOT NULL RETURNING name", (o.name, o.workspace)).fetchall()])
    elif o.cmd in ("stop-all", "clear-stop-all"):
        from .guardian.policy import global_stop
        with psycopg.connect(**params("cme_owner", db), autocommit=True) as c: done = global_stop(c, getattr(o, "reason", None), o.cmd == "clear-stop-all")
        print("global stop", "cleared" if o.cmd == "clear-stop-all" else "active", "" if done else "(a send that had begun before may still be ending)")
    else:
        from .core import backup
        f, _ = backup.create(db, ROOT / ".runtime/backups"); print(f, backup.verify(f, db)["status"]); print("Keep a separate copy of .runtime/hash.key: without it a restored database cannot recognise opt-outs.")

if __name__ == "__main__": main()
