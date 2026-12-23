"""SYNTHETIC fault injection on a real PostgreSQL database. Random crashes, timeouts, opt-outs, stops and
policy changes run in parallel. Invariants are then checked from the database and a provider-side log."""
import os, pathlib, random, sys, threading, time, uuid, json
os.environ.setdefault("CME_PG_SOCK", str(pathlib.Path(__file__).resolve().parents[1] / ".runtime/sock-test"))  # never in the cluster with the real data; start it with scripts/pg.sh test start
import psycopg
from cme.core import budget, operations as ops, tasks
from cme.db import Database, migrate, params
from cme.errors import CmeError
from cme.guardian import policy as G
from cme.guardian.contacts import delete_person
from cme.sales import replies
sys.path.insert(0, "tests")
from helpers import POLICY, outreach
SECONDS, SEED = float(sys.argv[1]) if len(sys.argv) > 1 else 25, int(sys.argv[2]) if len(sys.argv) > 2 else 1

class Provider(ops.SandboxProvider):
    def __init__(self): super().__init__(); self.at, self.log, self.r, self.lock = {}, [], random.Random(SEED), threading.Lock()
    def send(self, key, m):
        x = self.r.random(); time.sleep(x * .004)
        if x < .1: raise TimeoutError
        if x > .97: time.sleep(ops.SEND_LIMIT * 2)  # hangs beyond its deadline
        ops.in_time(m)
        with self.lock: self.log.append((key, m["id"])); self.at.setdefault(key, []).append(time.time()); self.sent[key] = m["id"]
        if x > .9: raise TimeoutError
        return "ref"

class Slow(Database):
    """Loses time before some transactions, also between the committed dispatch and the send."""
    def scope(self, w, own=False):
        if random.random() < .15: time.sleep(random.random() * .03)
        return super().scope(w, own)

def main():
    ops.SEND_LIMIT = .05; random.seed(SEED); now = []
    name = "cme_chaos_" + uuid.uuid4().hex[:8]
    adm = psycopg.connect(**params("cme_owner", "postgres"), autocommit=True); adm.execute(f"CREATE DATABASE {name}")
    try:
        migrate(name); db, slow = Database(name, 24), Slow(name, 12); own = psycopg.connect(**params("cme_owner", name), autocommit=True)
        wss = [own.execute("INSERT INTO workspaces(name) VALUES (%s) RETURNING id", (f"w{i}",)).fetchone()["id"] for i in range(3)]
        for w in wss: own.execute("INSERT INTO budgets(workspace_id,name,currency,limit_minor) VALUES (%s,'m','CHF',2500)", (w,))
        prov, cases, errs, end, lk = Provider(), [], {}, time.time() + SECONDS, threading.Lock()
        def loop(fn, seed):
            r = random.Random(seed)
            while time.time() < end:
                try: fn(r)
                except CmeError: pass
                except Exception as e:
                    with lk: errs[type(e).__name__] = errs.get(type(e).__name__, 0) + 1
        def make(r):
            w = r.choice(wss)
            with db.scope(w) as c:
                co, cs = r.choice(["US", "US", "CH", "DE", "GB"]), r.choice([None, "express_consent"]); o = outreach(c, w, country=co, consent=cs)
                op = ops.prepare(c, w, o["message"], o["sender"], uuid.uuid4().hex, POLICY, cost=dict(budget="m", amount_minor=r.randint(1, 20), currency="CHF")); tasks.enqueue(c, w, "sim", {}, uuid.uuid4().hex, max_attempts=50)
            with lk: cases.append((w, op["id"], o, co, cs))
        def pick(r):
            with lk: return r.choice(cases[-60:]) if cases else None
        def again(r):  # a second operation for the same message must never lead to a second send
            time.sleep(.005)
            if x := pick(r):
                with db.scope(x[0]) as c: op = ops.prepare(c, x[0], x[2]["message"], x[2]["sender"], uuid.uuid4().hex, POLICY, cost=dict(budget="m", amount_minor=1, currency="CHF"))
                if op["state"] == "prepared":
                    with lk: cases.append((x[0], op["id"], *x[2:]))
        def reply(r):  # every kind of answer, from the person or from another address
            time.sleep(.01)
            if x := pick(r):
                with db.scope(x[0]) as c: replies.handle(c, x[0], {"id": uuid.uuid4().hex, "from": r.choice([x[2]["email"], "other@example.invalid"]), "message_id": x[2]["message"], "text": r.choice(["unsubscribe", "Hmm.", "price?", "not interested"]), "headers": r.choice([{}, {"Content-Type": "multipart/report; report-type=delivery-status"}])})
        def delete(r):
            time.sleep(.05)
            if x := pick(r):
                with db.scope(x[0]) as c: delete_person(c, x[0], x[2]["email"])
        def global_stop(r):
            time.sleep(1.5); c = psycopg.connect(**params("cme_owner", name), autocommit=True); G.global_stop(c, "sim"); time.sleep(.05); G.global_stop(c, clear=True); c.close()
        def execute(r):
            if x := pick(r): now[:] = [x]; began.setdefault(x[1], time.time()); ops.execute(slow, x[0], x[1], prov, POLICY)
        def optout(r):
            time.sleep(.01)
            if x := (now[0] if now and r.random() < .5 else pick(r)):  # often exactly the one on its way
                with db.scope(x[0]) as c: G.suppress(c, x[0], x[2]["hash"], "opt_out")
        def recon(r): time.sleep(.05); ops.reconcile(db, r.choice(wss), prov, 0, 0 if r.random() < .3 else .5)  # 0 overtakes running sends on purpose
        def stop(r):
            time.sleep(.5); w = r.choice(wss)
            if r.random() < .5: G.stop_now(db, w, "sim")
            else:
                with db.scope(w) as c: G.set_stop(c, w, "workspace", "sim-locked")
            time.sleep(r.choice([.1, .6])); own.execute("UPDATE stops SET cleared_at=clock_timestamp() WHERE cleared_at IS NULL")
        done, began = [], {}
        def work(r):
            t = tasks.claim(db, "w", .05)
            if not t: time.sleep(.01); return
            if r.random() < .3: time.sleep(.08)  # overruns its lease
            if r.random() < .1: return           # crashed worker
            with db.scope(t["workspace_id"]) as c: tasks.complete(c, t, {})
            done.append(t["id"])
        fns = [make] * 3 + [execute] * 5 + [optout, recon, stop, again, reply, delete, global_stop] + [work] * 4
        th = [threading.Thread(target=loop, args=(f, SEED * 100 + i)) for i, f in enumerate(fns)]; [t.start() for t in th]; [t.join() for t in th]
        for w in wss: ops.reconcile(db, w, prov, 0, 0)
        q = lambda s: own.execute(s).fetchone()["n"]
        late = q("SELECT count(*) n FROM audit WHERE action='late_success'"); suspected = q("SELECT count(*) n FROM audit WHERE action IN ('late_success','late_unknown') AND 'DUPLICATE_SEND_SUSPECTED'=ANY(reasons)")
        sent = [k for k, _ in prov.log]
        who = {x[1]: (x[2]["hash"], x[3], x[4]) for x in cases}
        disp = own.execute("SELECT id, workspace_id ws, dispatched_at at FROM operations WHERE dispatched_at IS NOT NULL").fetchall()
        sup = {(x["workspace_id"], x["address_hash"]): x["at"] for x in own.execute("SELECT workspace_id, address_hash, min(created_at) at FROM suppressions GROUP BY 1,2").fetchall()}
        gone = {x["id"]: (x["ws"], x["m"], prov.at[x["k"]]) for x in own.execute("SELECT id, workspace_id ws, message_id m, idempotency_key k FROM operations").fetchall() if x["k"] in prov.at}
        stops = [(x["scope"], x["workspace_id"], x["a"], x["b"]) for x in own.execute("SELECT scope, workspace_id, extract(epoch FROM created_at)::float a, extract(epoch FROM coalesce(cleared_at,'infinity'))::float b FROM stops WHERE created_at>requested_at OR reason='sim-locked'").fetchall()]  # stops that reached the moment when nothing was under way, and those written under the exclusive lock (sim-locked), where that holds from the start. Another thread can clear a stop earlier; then only began_after_stop_was_asked is promised
        answered = {x["m"]: x["t"] for x in own.execute("SELECT message_id m, extract(epoch FROM min(received_at))::float t FROM replies WHERE class NOT IN ('auto_reply','bounce') AND message_id IS NOT NULL GROUP BY 1").fetchall()}
        asked = [(x["scope"], x["workspace_id"], x["a"], x["b"]) for x in own.execute("SELECT scope, workspace_id, extract(epoch FROM requested_at)::float a, extract(epoch FROM coalesce(cleared_at,'infinity'))::float b FROM stops").fetchall()]
        inv = dict(
            began_after_stop_was_asked=sum(any((s == "global" or w == ws_) and a + .1 < began.get(i, 0) and t < b for s, w, a, b in asked) for i, (ws_, _, ts) in gone.items() for t in ts),  # .1 s for the commit itself
            left_during_stop=sum(any((s == "global" or w == ws_) and a < t < b for s, w, a, b in stops) for ws_, _, ts in gone.values() for t in ts),
            left_after_optout=sum(i in who and (w := sup.get((ws_, who[i][0]))) is not None and t > w.timestamp() for i, (ws_, _, ts) in gone.items() for t in ts),
            left_after_human_reply=sum(m in answered and t > answered[m] for _, m, ts in gone.values() for t in ts),
            duplicate_sends=len(sent) - len(set(sent)), messages_sent_twice_without_report=max(0, len(prov.log) - len({m for _, m in prov.log}) - suspected),
            sends_without_confirmed_record=max(0, len(set(sent) - {r["k"] for r in own.execute("SELECT idempotency_key k FROM operations WHERE state='confirmed'")}) - suspected),
            confirmed_without_send=len({r["k"] for r in own.execute("SELECT idempotency_key k FROM operations WHERE state='confirmed'")} - set(sent)),
            dispatched_after_optout=sum(x["id"] in who and (w := sup.get((x["ws"], who[x["id"]][0]))) is not None and x["at"] > w for x in disp),
            sends_without_required_consent=sum(x["id"] in who and (who[x["id"]][1] == "GB" or (who[x["id"]][1] in ("CH", "DE") and not who[x["id"]][2])) for x in disp),
            dispatched_during_stop=q("SELECT count(*) n FROM operations o JOIN stops s ON (s.scope='global' OR s.workspace_id=o.workspace_id) AND (s.created_at>s.requested_at OR s.reason='sim-locked') AND o.dispatched_at>s.created_at AND (s.cleared_at IS NULL OR o.dispatched_at<s.cleared_at)"),
            dispatched_after_human_reply=q("SELECT count(*) n FROM operations o JOIN replies r ON r.message_id=o.message_id WHERE r.class NOT IN ('auto_reply','bounce') AND o.dispatched_at>r.received_at"),
            budgets_over_limit=q("SELECT count(*) n FROM budgets WHERE spent_minor+reserved_minor>limit_minor"),
            budget_mismatch=q("SELECT count(*) n FROM budgets b WHERE spent_minor<>(SELECT coalesce(sum(actual_minor),0) FROM budget_reservations r WHERE r.budget_id=b.id AND state='settled') OR reserved_minor<>(SELECT coalesce(sum(amount_minor),0) FROM budget_reservations r WHERE r.budget_id=b.id AND state='held')"),
            leaked_reservations=q("SELECT count(*) n FROM budget_reservations r JOIN operations o ON o.reservation_id=r.id WHERE r.state='held' AND o.state IN ('denied','held','cancelled','not_executed','confirmed')"),
            tasks_completed_twice=len(done) - len(set(done)))
        detail = [dict(sent=round(t - x["r"], 3), recorded=round(x["a"] - x["r"], 3), cleared=round(x["b"] - x["r"], 3), scope=x["scope"], quiet=x["a"] > x["r"] + .000001, began=round(began.get(i, 0) - x["r"], 3)) for x in own.execute("SELECT scope, workspace_id w, extract(epoch FROM requested_at)::float r, extract(epoch FROM created_at)::float a, extract(epoch FROM coalesce(cleared_at,now()))::float b FROM stops").fetchall() for i, (ws_, _, ts) in gone.items() for t in ts if (x["scope"] == "global" or x["w"] == ws_) and x["a"] < t < x["b"]]
        stats = dict(stops=q("SELECT count(*) n FROM stops"), stops_cleared_before_quiet=q("SELECT count(*) n FROM stops WHERE created_at<=requested_at AND reason<>'sim-locked'"), late_successes=late, suspected_duplicates_reported=suspected, seconds=SECONDS, seed=SEED, cases=len(cases), sandbox_sends=len(sent), tasks_done=len(done), states={r["state"]: r["n"] for r in own.execute("SELECT state, count(*) n FROM operations GROUP BY 1 ORDER BY 1")}, unexpected_errors=errs)
        print(json.dumps(dict(data="synthetic", stats=stats, left_during_stop_seconds_after_request=detail, violations=inv, passed=not any(inv.values()) and not errs), indent=1)); db.close(); slow.close(); own.close()
        return any(inv.values()) or bool(errs)
    finally: adm.execute(f"DROP DATABASE {name} WITH (FORCE)")
if __name__ == "__main__": sys.exit(main())
