"""Many bookings of one slot at the same moment: one is confirmed, the others get an answer and never a database error."""
import datetime as dt, uuid
from concurrent.futures import ThreadPoolExecutor
from cme.sales import pipeline
NOW = dt.datetime(2027, 3, 1, 9, tzinfo=dt.timezone.utc)

def test_the_same_slot_many_times_at_once(db, ws):
    for _ in range(40):
        cal = uuid.uuid4().hex
        def go(i):
            with db.scope(ws) as c: return pipeline.book(c, ws, cal, NOW, NOW + dt.timedelta(minutes=30), f"{cal}{i}", True)
        with ThreadPoolExecutor(8) as ex: r = list(ex.map(go, range(8)))
        assert sorted(r) == ["confirmed"] + ["slot_taken"] * 7

def test_the_same_request_twice_at_once_is_one_booking(db, ws):
    for _ in range(20):
        cal = uuid.uuid4().hex
        def go(_):
            with db.scope(ws) as c: return pipeline.book(c, ws, cal, NOW, NOW + dt.timedelta(minutes=30), cal, True)
        with ThreadPoolExecutor(4) as ex: assert list(ex.map(go, range(4))) == ["confirmed"] * 4
