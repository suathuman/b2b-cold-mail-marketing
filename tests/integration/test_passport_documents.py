"""Own examples. They cover structures that the author of products_v1 had described, so they are not independent of that set."""
from cme.intelligence.product import parse
from cme.sales import qa
D = """# Tool
**Status:** closed beta, not yet available for sale
## Funktionen
- Erkennt Lücken in
  der Planung [getestet: 3 Betriebe]
- Geplant: Export nach Excel
- Unterstützt keine Schichttausche
- Meldet Fehler [tested: pending]
## Benefits
Teams save time [evidence: study]. It also cuts paper. A phone app is planned for May.
## Languages
German and French. Italian will follow.
## Price
| Size | Price |
|---|---|
| small | 10 CHF |
## Requirements
- staff >= 1'500
- orders >= 12.000
- ratio >= 2.5
- temperature <= 40
## References
none yet
"""
def test_document_structures():
    p = parse(D, "d"); by = {c["text"]: c["status"] for c in p["claims"]}
    assert by["Erkennt Lücken in der Planung"] == "supported" and by["Teams save time"] == "supported" and by["It also cuts paper."] == by["Meldet Fehler"] == "stated_only"
    assert [t for t, s in by.items() if s == "not_available"] == ["Geplant: Export nach Excel", "Unterstützt keine Schichttausche", "A phone app is planned for May.", "Italian will follow."]
    assert p["maturity"] == "prototype" and p["languages"] == ["german", "french"] and p["minimums"] == dict(staff=1500, orders=12000, ratio=2.5) and p["price"] == ["small"] or p["price"] == ["small: 10 CHF"]
    assert set(p["unknown"]) == {"limits", "scope", "industries", "references", "signals"} and len({c["id"] for c in p["claims"]}) == len(p["claims"])
def test_unavailable_feature_cannot_be_claimed():
    p = parse(D, "d"); c = next(x for x in p["claims"] if "Excel" in x["text"])
    assert "CLAIM_NOT_AVAILABLE" in qa.assess("s", "Hello Acme " + c["text"], [dict(text=c["text"], evidence_id=c["id"])], p, dict(company="Acme", language="en", sender_name="Sam", product_version=1, current_version=1))["reasons"]
