import httpx, pytest
from cme.discovery import adapters, entity
from cme.errors import CmeError
from cme.guardian import egress
from cme.guardian.policy import jurisdiction_check, load_policy
from cme.sales.replies import classify

@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "192.168.1.1", "::1", "fe80::1", "::ffff:10.0.0.1", "0.0.0.0", "100.64.0.1", "224.0.0.1"])
def test_private_addresses_denied(ip):
    with pytest.raises(CmeError): egress.check_url("https://ok.example/", {"ok.example"}, lambda h: [ip])
@pytest.mark.parametrize("u", ["http://ok.example/", "https://ok.example:8443/", "https://u:p@ok.example/", "https://evil.example/", "file:///etc/passwd", "https://ok.example.evil.example/"])
def test_bad_urls_denied(u):
    with pytest.raises(CmeError): egress.check_url(u, {"ok.example"}, lambda h: ["93.184.216.34"])
def test_one_private_answer_is_enough_to_deny():
    with pytest.raises(CmeError): egress.check_url("https://ok.example/", {"ok.example"}, lambda h: ["93.184.216.34", "10.0.0.1"])
@pytest.mark.parametrize("status,code", [(429, "rate_limited"), (401, "unauthorized"), (503, "provider_unavailable"), (404, "invalid_schema")])
def test_provider_errors(status, code):
    with pytest.raises(CmeError) as e: egress.fetch("GET", "https://ok.example/", {"ok.example"}, transport=httpx.MockTransport(lambda r: httpx.Response(status)), resolver=lambda h: ["93.184.216.34"])
    assert e.value.code == code
def test_swiss_sender_to_us_needs_review():
    s = dict(name="n", email="e", postal_address="p", jurisdiction="CH")
    assert jurisdiction_check(load_policy(), "US", "corporate", s, None) == [("review", "SENDER_CH_CONSENT_REQUIRED")]
@pytest.mark.parametrize("text,cls", [("Thanks!\n> To opt out reply unsubscribe", "ambiguous"), ("interested, but please remove me from the list", "opt_out"), ("Bitte keine weiteren E-Mails", "opt_out"), ("listeden çıkarın lütfen", "opt_out"),
    ("Kein Interesse", "negative"), ("Ich bin bis Montag abwesend", "auto_reply"), ("Was sind die Kosten?", "pricing"), ("Toplantı yapalım", "meeting"), ("Şikayet etmek istiyorum", "complaint"), ("Not now, maybe next year", "not_now"), ("", "ambiguous")])
def test_reply_classes(text, cls): assert classify(text) == cls
def test_swiss_uid_check_digit():
    assert entity.swiss_uid("CHE-109.322.551") == "CHE-109.322.551" and entity.swiss_uid("CHE-109.322.552") is None and entity.swiss_uid(None) is None
@pytest.mark.parametrize("raw", [b"", b"[]", b"{}", b'{"data":[{"id":"x"}]}', b"\xff\xfe"])
def test_broken_payloads_are_drift(raw):
    with pytest.raises(CmeError) as e: adapters.parse(adapters.ADAPTERS["gleif"], raw)
    assert e.value.code == "schema_drift"
@pytest.mark.parametrize("q", [dict(cpv="1 OR 1=1", country="DEU", since="20260101"), dict(cpv="72", country="DEU OR x", since="20260101")])
def test_query_injection_rejected(q):
    with pytest.raises(CmeError): adapters.ADAPTERS["ted"].request(q)
