"""Database access. The service connects as cme_app (no superuser, RLS enforced)."""
import hashlib, os, pathlib, re, subprocess
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOCK = os.environ.get("CME_PG_SOCK", str(ROOT / ".runtime/sock"))
PGBIN = pathlib.Path(os.environ.get("CME_PG_BIN", "/opt/homebrew/opt/postgresql@18/bin"))
EFFECT_LOCK = 7_001  # shared by dispatchers, exclusive for stop and suppression

def params(role="cme_app", dbname=None):
    return dict(host=SOCK, user=role, dbname=dbname or os.environ.get("CME_DB", "cme"), row_factory=dict_row)

class Database:
    def __init__(self, dbname=None, max_size=12):
        self.dbname = dbname
        self.pool = ConnectionPool(kwargs=params(dbname=dbname), min_size=1, max_size=max_size, open=True)

    def close(self):
        self.pool.close()

    @contextmanager
    def scope(self, workspace_id, own=False):
        """One transaction, limited to one workspace by row level security. own: a connection outside the pool, for a caller that already holds one."""
        with (psycopg.connect(**params(dbname=self.dbname)) if own else self.pool.connection()) as c:
            c.execute("SELECT set_config('app.workspace', %s, true)", (str(workspace_id),))
            yield c

    @contextmanager
    def unscoped(self, own=False):
        with (psycopg.connect(**params(dbname=self.dbname)) if own else self.pool.connection()) as c:
            yield c

def migrate(dbname=None, directory=None, confirm_key=False):
    """Apply each new migration in its own transaction. An error leaves the schema as it was."""
    applied = []
    with psycopg.connect(**params("cme_owner", dbname), autocommit=True) as c:
        c.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version int PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
        done = {r["version"]: r["sha256"] for r in c.execute("SELECT version, sha256 FROM schema_migrations")}
        for f in sorted(pathlib.Path(directory or ROOT / "migrations").glob("[0-9]*.sql")):
            v, sql = int(re.match(r"\d+", f.name)[0]), f.read_text()
            sha = hashlib.sha256(sql.encode()).hexdigest()
            if v in done:
                if done[v] != sha:
                    raise RuntimeError(f"migration {f.name} was changed after it was applied")
                continue
            with c.transaction():
                c.execute(sql)
                c.execute("INSERT INTO schema_migrations(version, sha256) VALUES (%s,%s)", (v, sha))
            applied.append(v)
        from .guardian import policy
        if not c.execute("SELECT 1 FROM installation").fetchone(): policy.prove_key(c, confirm_key); c.execute("INSERT INTO installation(key_fingerprint) VALUES (%s)", (policy.fingerprint(),))
        policy.check_key(c)
        from .guardian.contacts import rehash
        with c.transaction(): c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,)); rehash(c)
    return applied

def pg_tool(name, *args):
    return subprocess.run([str(PGBIN / name), "-h", SOCK, "-U", "cme_owner", *args], check=True, capture_output=True, text=True)
