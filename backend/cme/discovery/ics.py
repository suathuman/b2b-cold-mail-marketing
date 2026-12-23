"""Deadlines of the marked notices as a calendar file (RFC 5545). A plain local file: nothing is sent to a calendar service."""
import hashlib, re
from datetime import datetime, timedelta, timezone

WARN = dict(cancel_intent="Kurum iptal ya da değişiklik bildirdi", suspended="İnceleme nedeniyle durdurulmuş olabilir")
def _text(x): return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(x or ""))).strip().replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")

def _fold(line):
    """At most 75 bytes per line; a character is never cut in half."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 75: out.append(cur); cur = " "
        cur += ch
    return "\r\n".join([*out, cur])

def calendar(bids, now=None):
    now = now or datetime.now(timezone.utc); z = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Cold Mail Engine//Bids//TR", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for b in bids:
        n = b.get("next") or {}; at = n.get("at")
        if not at or at <= now or n.get("kind") == "plan": continue  # a plan has no deadline
        url = (b.get("newer") or {}).get("url") or b["notice"]
        head = ("KONTROL ET: " if b.get("state") or b.get("result") else "") + ("Yeterlik başvurusu: " if n.get("kind") == "request" else "Teklif son tarihi: ") + b["company"]
        note = " | ".join(x for x in (WARN.get(b.get("state")), "Bir sonuç duyurusu yayımlandı" if b.get("result") else "", "YETERLİK BAŞVURUSU SÜRESİ GEÇTİ" if n.get("request_over") else "", f"Bu ihalede {n['more']} son tarih daha var (bölümler), duyuruya bak" if n.get("more") else "", b.get("title"), "Not: " + b["note"] if b.get("note") else "", "" if n.get("time") else "SAATİ BİLİNMİYOR, daha erken kapanabilir: duyuruya bak", "Tarih değişebilir, başvurmadan önce duyuruyu kontrol et.", url if url.startswith("https://") else "") if x)
        # the same notice keeps its UID, so a new export moves the entry instead of adding a second one
        out += ["BEGIN:VEVENT", f"UID:{hashlib.sha256((str(b['product_id']) + b['key']).encode()).hexdigest()[:32]}@cold-mail-engine.invalid", f"DTSTAMP:{z(now)}", f"SEQUENCE:{int(now.timestamp()) // 60}"]
        out += [f"DTSTART:{z(at)}"] if n.get("time") else [f"DTSTART;VALUE=DATE:{n['day'].replace('-', '')}", f"DTEND;VALUE=DATE:{datetime.fromisoformat(n['day']) + timedelta(days=1):%Y%m%d}"]
        out += ["SUMMARY:" + _text(head), "DESCRIPTION:" + _text(note), *(["URL:" + url] if re.fullmatch(r"https://[\x21-\x7e]{1,500}", url) else []), "TRANSP:TRANSPARENT"]
        for days in (7, 2): out += ["BEGIN:VALARM", "ACTION:DISPLAY", f"TRIGGER:-P{days}D", "DESCRIPTION:" + _text(head), "END:VALARM"]
        out.append("END:VEVENT")
    return "\r\n".join(map(_fold, [*out, "END:VCALENDAR"])) + "\r\n"
