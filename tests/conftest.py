import fcntl, os, pathlib, subprocess, uuid
os.environ.setdefault("CME_PG_SOCK", str(pathlib.Path(__file__).resolve().parents[1] / ".runtime/sock-test"))  # before cme.db: tests never run in the cluster with the real data
import psycopg, pytest
from cme.db import Database, migrate, params, ROOT

@pytest.fixture(scope="session")
def dbname():
    """A fresh real PostgreSQL database per test process."""
    (ROOT / ".runtime").mkdir(exist_ok=True)
    with open(ROOT / ".runtime/pg-test.lock", "w") as f:  # several test processes start at once
        fcntl.flock(f, fcntl.LOCK_EX)
        for x in ("init", "start"): subprocess.run([ROOT / "scripts/pg.sh", "test", x], check=True)
    n = "cme_test_" + uuid.uuid4().hex[:10]
    with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c:
        c.execute(f"CREATE DATABASE {n}")
    try:
        migrate(n)
        yield n
    finally:
        with psycopg.connect(**params("cme_owner", "postgres"), autocommit=True) as c:
            c.execute(f"DROP DATABASE {n} WITH (FORCE)")

@pytest.fixture(scope="session")
def db(dbname):
    d = Database(dbname, max_size=30)
    yield d
    d.close()

@pytest.fixture
def owner(dbname):
    with psycopg.connect(**params("cme_owner", dbname), autocommit=True) as c:
        yield c

@pytest.fixture(autouse=True)
def _clean(request):
    """Queue claims and global stops cross workspaces, so clear them before each database test."""
    if "dbname" in request.fixturenames:
        with psycopg.connect(**params("cme_owner", request.getfixturevalue("dbname")), autocommit=True) as c:
            c.execute("UPDATE tasks SET status='cancelled' WHERE status NOT IN ('completed','failed','cancelled')")
            c.execute("UPDATE stops SET cleared_at=now() WHERE cleared_at IS NULL")
    yield

@pytest.fixture
def ws(owner):
    return owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", ("w-" + uuid.uuid4().hex,)).fetchone()["id"]

@pytest.fixture
def ws2(owner):
    return owner.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", ("w-" + uuid.uuid4().hex,)).fetchone()["id"]
