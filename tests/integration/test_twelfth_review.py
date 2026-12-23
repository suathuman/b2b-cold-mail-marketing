"""Independent review of the document reader (22 December): the reviewer's sentences, and further ones of the same kind."""
import pytest
from cme.intelligence.product import parse
from cme.intelligence.fit import qualify

def warned(p): return p["minimums"] or p["possible_minimums"]
@pytest.mark.parametrize("d", ["## Requirements\n\nYou need at least 5 vans\n\nA depot with power.", "## Voraussetzungen\n\nSie benötigen mindestens 3 Fahrzeuge\n\nEin Hof.", "Requirements\n\nYou should have the following\n\n- at least 5 vans", "Requirements\n\nAt least 5 vans\n\nAt least 2 drivers, one dispatcher.",
    "Voraussetzungen\n\nMindestens 5 Fahrzeuge\n\nEin fester Standort, idealerweise mit Strom.", "Gereksinimler\n\nEn az 5 araç\n\nElektrikli bir depo, tercihen kapalı."])
def test_a_requirement_line_is_never_lost(d): assert 5 in parse(d, "d")["minimums"].values() or 3 in parse(d, "d")["minimums"].values()
def test_a_short_line_that_says_something_stays_in_its_section():
    p = parse("## Limits\n\nNot for fleets under 10 vehicles\n\nNo app.", "d"); assert any("fleets under 10" in c["text"] for c in p["claims"])
    assert parse("## Status\n\nNot yet available\n\nThe app is ready.", "d")["maturity"] != "ready"

@pytest.mark.parametrize("text", ["The ceiling must be 2.4 m or higher.", "Fleet size: 10 vehicles or more.", "You need ten employees or more.", "Not fewer than 8 tables.", "Only for shops with over 100 orders a day.", "Only for farms above 50 hectares.", "A roof of 40 m² minimum.", "At least 3 years in business.", "At least CHF 500'000 revenue.",
    "At least 3 of your staff must be trained.", "Between 10 and 50 employees.", "At least 5-10 employees.", "At least twenty-five seats.", "At least a dozen rooms.", "mindestens 5 und höchstens 20 Mitarbeiter", "At least 30% of the fleet must be electric.", "No more than 5 rooms.", "Höchstens 9 Personen.", "En fazla 10 kişi.", "Über 50 Betten.", "At least 2 sites, and the fleet must have over 10 vans."])
def test_a_requirement_that_was_not_understood_is_announced(text):
    p = parse("# Requirements\n- " + text, "d"); assert p["possible_minimums"] or (text.startswith(("The ceiling", "Fleet", "You need ten", "Not fewer", "A roof", "Only", "Über")) and p["minimums"]), p["minimums"]
@pytest.mark.parametrize("text,want", [("At least two hundred seats.", {"seats": 200}), ("Die Deckenhöhe muss mindestens 2,40 m betragen.", {"Deckenhöhe": 2.4}), ("at least three thousand orders", {"orders": 3000}), ("at least a hundred beds", None)])
def test_numbers_in_words(text, want):
    p = parse("# Requirements\n- " + text, "d"); assert p["minimums"] == want if want else warned(p)
@pytest.mark.parametrize("text", ["A tablet with a browser.", "Stromanschluss 230 V.", "Ein fester Standort.", "Internet erişimi."])
def test_other_requirements_do_not_warn(text): assert parse("# Requirements\n- " + text, "d")["possible_minimums"] == []

DOC = "## Status\nThe app is ready.\n\n## Scope\n- App\n\n## Benefits\n- Saves time [evidence: timed at two firms, May 2026]\n\n## Languages\nGerman\n\n## Requirements\n"
def test_a_company_is_not_suitable_while_a_requirement_is_unclear():
    firm = dict(name="Muster AG", industry="logistics", language="german", vans=1); q = lambda d, **k: qualify(parse(d, "d") | k, firm, "verified")
    assert q(DOC + "- power\n")["decision"] == "qualified_candidate"
    x = q(DOC + "- Fleet above ten vans\n"); assert x["decision"] == "research_company" and "REQUIREMENT_UNCLEAR" in x["reasons"]
    assert q(DOC + "- at least 5 vans\n")["decision"] == "not_fit" and q(DOC + "- Fleet above ten vans\n", possible_minimums=[])["decision"] == "qualified_candidate"  # a person confirmed the list

@pytest.mark.parametrize("text,want", [("Not available in French, Italian or Spanish.", []), ("No support for French, Italian, Spanish.", []), ("German. Without French, Spanish.", ["german"]), ("German, French and Italian are not supported.", []), ("German. We are adding French.", ["german"]), ("German. Spanish is being added.", ["german"]), ("German; French from 2027.", ["german"]), ("German, French as of 2027", ["german"]),
    ("German, French from autumn", ["german"]), ("German, French expected in spring", ["german"]), ("Deutsch, Französisch voraussichtlich 2027", ["deutsch"]), ("Deutsch, Französisch ab März", ["deutsch"]), ("German, English, French to follow.", ["german", "english"]), ("German, French in beta.", ["german"]), ("German, French on request.", ["german"]), ("German, English, French (beta).", ["german", "english"]),
    ("Deutsch, Französisch auf Anfrage", ["deutsch"]), ("Almanca ve Fransızca desteklenmiyor.", []), ("Deutsch, nicht Französisch, Italienisch", ["deutsch"]), ("English, German and French", ["english", "german", "french"]), ("Deutsch und Englisch, die Anleitung auch auf Türkisch", ["deutsch", "englisch", "türkisch"])])
def test_only_languages_of_today(text, want): assert parse("# Languages\n" + text, "d")["languages"] == want

@pytest.mark.parametrize("mark", ["(certificate expired 2021)", "(certificate revoked in 2024)", "(certificate withdrawn 2024)", "(Zertifikat abgelaufen 2023)", "(sertifika süresi doldu 2023)", "(certificate No. 4 rejected)", "(test report expected 12.05.2026)", "(certificate applied 2025)", "(tested in 2025, results pending)", "(tested in 2025, saved nothing)", "(measured 2025: no effect)", "(certified for our old model, 2019)",
    "[evidence: certificate pending]", "[evidence: awaiting lab report]", "[evidence: will be provided]", "[evidence: we are collecting it]", "[evidence: report to be written]", "[evidence: coming soon]", "[evidence: ask us]", "[Nachweis: wird gerade erstellt]", "[Nachweis: in Bearbeitung]", "[evidence: certificate suspended]", "[Nachweis: Zertifikat ungültig]", "[kanıt: sertifika iptal edildi]", "[evidence: available on request]"])
def test_a_proof_that_ended_or_is_to_come_proves_nothing(mark): assert all(c["status"] != "supported" for c in parse("# Benefits\n- Saves time " + mark, "d")["claims"])

@pytest.mark.parametrize("text", ["Not commercially available yet.", "Not generally available.", "Not fully ready.", "The app isn't quite ready.", "Almost ready.", "We are getting ready.", "The app will be available.", "Available from Q2.", "Available for pre-order.", "The waiting list is live.", "Our website is live, the product is still being built.", "The app is ready since May. We stopped selling it in June.",
    "Das Produkt ist nicht lieferbar.", "Derzeit nicht verfügbar.", "Yakında hazır.", "Ürün satışa hazır olacak.", "Mart ayında satışta olacak.", "We have been selling it since 2019, but we closed last month.", "We have been selling it since 2019. We shut down in June.", "We have been selling it since 2019 and will close in May.", "Customers can't order yet; you can order it after launch.",
    "Fast fertig, bald im Verkauf.", "The landing page is live.", "Lieferbar, sobald die Zulassung da ist.", "On sale. Production was discontinued in May.", "Neredeyse hazır."])
def test_what_nobody_can_buy_today_is_not_ready(text): assert parse("# Status\n" + text, "d")["maturity"] != "ready"
@pytest.mark.parametrize("text", ["The app is ready.", "On sale since March 2024.", "Available now.", "Im Verkauf seit 2023.", "Sofort lieferbar.", "Satışta.", "Live since 2022. A new version comes in May."])
def test_a_plain_statement_still_counts(text): assert parse("# Status\n" + text, "d")["maturity"] == "ready"

# after the blind measurement v7: own sentences for the causes found there
def test_a_proof_covers_only_its_own_item_on_a_line():
    p = parse("# Features\n★ Cuts foam ★ Bends wire [evidence: 40 samples, June 2026] ★ Glues felt\n", "d"); assert [(c["text"], c["status"] == "supported") for c in p["claims"]] == [("Cuts foam", False), ("Bends wire", True), ("Glues felt", False)]
@pytest.mark.parametrize("mark", ["[proof: still to be gathered]", "[evidence: still missing]", "[Nachweis: noch ausstehend]", "[Nachweis: fehlt]", "[kanıt: eksik]", "[evidence: yet to come]"])
def test_a_missing_proof_is_none(mark): assert parse("# Features\n- Cuts foam " + mark, "d")["claims"][0]["status"] != "supported"
@pytest.mark.parametrize("text,want", [("Eğitim Türkçe veriliyor.", ["türkçe"]), ("English, the French leaflet is half finished", ["english"]), ("Türkçe, Almanca çevriliyor", [])])
def test_languages_in_sentences(text, want): assert parse("# Languages\n" + text, "d")["languages"] == want
@pytest.mark.parametrize("text,want", [("Nothing is built yet.", "idea"), ("Gebaut ist noch nichts.", "idea"), ("Zwei Funktionsmuster laufen im Labor.", "prototype"), ("We have been taking orders since 2022.", "ready"), ("Rezervasyonlar şu an açık.", "ready"), ("Kayıtlar mayısta açılacak.", "unknown")])
def test_more_ways_to_say_the_stage(text, want): assert parse("# Status\n" + text, "d")["maturity"] == want
@pytest.mark.parametrize("text,want", [("Listede 80 veya daha fazla üye olsun", {"üye": 80}), ("mindestens vier saubere Tische", {"Tische": 4}), ("mindestens 6 eigene Räume", {"Räume": 6})])
def test_more_minimums_after_v7(text, want): assert parse("# Requirements\n- " + text, "d")["minimums"] == want
def test_an_age_without_a_noun_is_announced(): p = parse("# Voraussetzungen\n- Du musst 16 Jahre oder älter sein.", "d"); assert p["minimums"] == {} and p["possible_minimums"]
