"""The calendar file of the marked notices. No network, no database."""
from datetime import datetime, timedelta, timezone
from cme.discovery.ics import calendar
NOW = datetime(2026, 12, 22, 3, tzinfo=timezone.utc)
def bid(h=48, **k): return dict(product_id="p", key="k1", notice="https://ted.europa.eu/en/notice/1-2026", company="Stadt Köln; Amt, 5", title="Archiv " + "ü" * 90, note="", newer=None, next=dict(at=NOW + timedelta(hours=h), kind="tender", time=True)) | k
def lines(*b): return calendar(b, NOW).replace("\r\n ", "").split("\r\n")
def test_time_text_and_long_lines():
    raw = calendar([bid()], NOW); assert all(len(x.encode()) <= 75 for x in raw.split("\r\n")) and raw.count("\n") == raw.count("\r\n")
    x = lines(bid()); assert "DTSTART:20261224T030000Z" in x and "SUMMARY:Teklif son tarihi: Stadt Köln\\; Amt\\, 5" in x and any("ü" * 90 in y for y in x)
def test_an_unknown_time_is_a_whole_day_and_says_so():
    x = lines(bid(next=dict(at=datetime(2027, 1, 27, 23, 59, 59, tzinfo=timezone.utc), kind="request", time=False, day="2027-01-27"))); assert "DTSTART;VALUE=DATE:20270127" in x and any("SAATİ BİLİNMİYOR" in y for y in x) and any(y.startswith("SUMMARY:Yeterlik") for y in x)
def test_over_or_unknown_deadlines_stay_out_and_changes_keep_the_entry():
    assert "BEGIN:VEVENT" not in lines(bid(-1), bid(next=None), bid(next=dict(at=NOW + timedelta(9), kind="plan", time=False, day="2026-12-31"))); assert "SUMMARY:KONTROL ET: Teklif son tarihi: X" in lines(bid(company="X", state="cancel_intent")); uid = lambda *b: [y for y in lines(*b) if y.startswith("UID")]
    assert uid(bid()) == uid(bid(90, notice="https://ted.europa.eu/en/notice/2-2026", newer=dict(url="https://ted.europa.eu/en/notice/2-2026"))) != uid(bid(key="k2"))
def test_text_cannot_add_lines():
    x = calendar([bid(note="a\r\nATTACH:file:///etc/passwd", company="x\nBEGIN:VALARM", notice="https://a.b/\r\nX:1")], NOW).split("\r\n"); assert not any(y.startswith(("ATTACH", "X:1")) for y in x) and x.count("BEGIN:VALARM") == 2
