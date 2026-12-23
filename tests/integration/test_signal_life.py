"""Each kind of signal fades at its own speed, and several kinds together say more than one. Synthetic only."""
import datetime as dt
import pytest
from cme.intelligence import priority, signals as S
NOW = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc); REL = {k: v["relevance"] for k, v in S.life().items()}
def sig(kind, age, root=None, end=None, **k): return dict(root_event=root or f"{kind}{age}", type=kind, origin="o", observed_at=NOW, event_at=NOW - dt.timedelta(days=age), expires_at=end and NOW + dt.timedelta(days=end), direct=kind == "tender") | k
fuse = lambda *o: S.fuse(o, REL, NOW, life=S.life())
@pytest.mark.parametrize("kind,age,alive", [("plan", 200, 1), ("plan", 364, 1), ("plan", 366, 0), ("job", 100, 1), ("job", 121, 0), ("tender", 179, 1), ("tender", 181, 0)])
def test_each_kind_has_its_own_end(kind, age, alive): assert len(fuse(sig(kind, age))["active"]) == alive
def test_an_open_date_beats_the_age_and_a_past_date_ends_all(): assert fuse(sig("tender", 500, end=3))["active"] and fuse(sig("plan", 1, end=-1))["active"] == [] and fuse(sig("job", 1, closed=True))["active"] == []
def test_a_plan_fades_more_slowly_than_a_job(): a, b = (fuse(sig(k, 60))["active"][0]["strength"] for k in ("plan", "job")); assert a > 2 * b
def test_several_kinds_add_up_and_many_of_one_kind_do_not():
    t = lambda *o: S.together(fuse(*o)["active"])
    assert t(sig("job", 0), sig("plan", 0)) == dict(strength=.75, kinds=["job", "plan"]) and t(*(sig("job", 0, str(i)) for i in range(10))) == dict(strength=.5, kinds=["job"]) and t() == dict(strength=0, kinds=[])
def test_the_order_uses_it_but_only_when_the_signals_are_fresh():
    level = lambda **k: priority.rate(dict(decision="research_need", reasons=[], **k), NOW)["axes"]["signal"]["level"]
    assert level(signal_together=dict(strength=.75, kinds=["job", "plan"])) == "strong" and level(signal_together=dict(strength=.4, kinds=["job", "plan"])) == level(signal_together=dict(strength=.9, kinds=["tender"])) == level() == level(signal_together=None) == "some"
def test_a_wrong_file_is_refused(monkeypatch, tmp_path):
    (tmp_path / "policies").mkdir(); (tmp_path / "policies/signals.yaml").write_text("job: {relevance: 5, half_life_days: 30, max_days: 1}"); monkeypatch.setattr(S, "ROOT", tmp_path); S.life.cache_clear()
    try:
        with pytest.raises(ValueError): S.life()
    finally: S.life.cache_clear()
