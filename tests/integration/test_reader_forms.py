"""Forms of proof, minimum, language and stage in documents not written for the reader. In doubt a claim stays unproven."""
import pytest
from cme.intelligence.product import parse
def st(body, **k): return [(c["text"], c["status"]) for c in parse("# Status\nready\n# Features\n" + body, "d", **k)["claims"] if c["section"] == "features"]
def proven(body): return [t for t, s in st(body) if s == "supported"]

@pytest.mark.parametrize("body", ["- Reads PDF (tested: to follow)", "- Reads PDF (Nachweis: folgt)", "- Reads PDF (kanıt: )", "- Reads PDF (not tested: 5 files)", "- Reads PDF (tested by our friends)", "- Reads PDF (evidence: planned for May)", "- Reads PDF (1)\n\n# Notes\n(1) only with the Pro plan",
    "- Reads PDF (1)\n\n# Notes\n(1) measurement needed on site", "- Reads PDF (1)\n\n# Notes\n(1) test not done", "- Reads PDF (1)", "- Reads PDF (2)\n\n# Notes\n(1) test with 40 files", "| F | Proof |\n|---|---|\n| Reads PDF | yes |", "| F | Proof |\n|---|---|\n| Reads PDF | ✓ |", "| F | Proof |\n|---|---|\n| Reads PDF | not tested yet |",
    "| F | Proof |\n|---|---|\n| Reads PDF | planned for version 2 |", "| F | Proof | Planned |\n|---|---|---|\n| Reads PDF | lab report 12 | x |", "| F | Note |\n|---|---|\n| Reads PDF | lab report 12 |", "- Reads PDF, maybe in a second edition (tested: 5 files)"])
def test_no_proof(body): assert proven(body) == [], body

@pytest.mark.parametrize("body", ["- Reads PDF (tested: 40 files)", "- Reads PDF (Nachweis: Protokoll 4).", "- Reads PDF [proof: audit of 500 files]", "- Reads PDF [belge: oda yazısı]", "- Reads PDF (1)\n\n# Notes\n(1) test with 40 files", "| F | Proof |\n|---|---|\n| Reads PDF | lab report 12 |", "| F | Beleg |\n|---|---|\n| Reads PDF | Test mit 5 Typen |"])
def test_proof(body): assert [t.rstrip(".") for t in proven(body)] == ["Reads PDF"], body

def test_proof_covers_only_its_own_sentence(): assert proven("We read PDF (tested: 40 files). We read Word. We read scans.") == ["We read PDF"]

@pytest.mark.parametrize("text,want", [("at least 5 boats", {"boats": 5}), ("Companies with 10 or more employees and at least 150 invoices per month.", {"employees": 10, "invoices per month": 150}), ("ceiling height at least 240 cm, level floor", {"ceiling height": 240}), ("ab 1.200 Lagerplätze", {"Lagerplätze": 1200}),
    ("Traglast des Bodens mindestens 150 kg pro Quadratmeter", {"Traglast": 150}), ("Mindestens acht Teilnehmende", {"Teilnehmende": 8}), ("En az 2 koltuk", {"koltuk": 2}), ("at most 9 users", {}), ("a tablet with a browser", {}), ("staff >= 1,200", {"staff": 1200}), ("no fewer than", {})])
def test_minimums(text, want): assert parse("# Requirements\n- " + text, "d")["minimums"] == want

@pytest.mark.parametrize("text,want", [("English and Dutch. A Danish version is being translated.", ["english", "dutch"]), ("Deutsch (Englisch in Vorbereitung)", ["deutsch"]), ("English (Welsh later this year)", ["english"]), ("Türkçe ve İngilizce. Arapça hazırlanıyor.", ["türkçe", "ingilizce"]), ("?", []), ("Service in English. Receipts in other languages cannot be handled.", ["english"]), ("French planned", [])])
def test_languages(text, want): assert parse("# Languages\n" + text, "d")["languages"] == want

@pytest.mark.parametrize("text,want", [("On sale since 2024", "ready"), ("Not on sale yet", "unknown"), ("closed beta, no public sale", "prototype"), ("Pilotbetrieb, noch kein Verkauf", "prototype"), ("Henüz satışta değil", "unknown"), ("An idea on paper, available in 2028", "idea"), ("Updated in March", "unknown"), ("No series production yet", "unknown")])
def test_stage(text, want): assert parse("# Status\n" + text, "d")["maturity"] == want
def test_ready_only_from_a_status_section(): assert parse("# Features\n- available everywhere\n\n# Price\non sale for 5 EUR", "d")["maturity"] == "unknown"

def test_headings():
    d = "Tool\n\n3. What it does not do\nNo export.\n\n4. What it does\n- Reads PDF\n\n## Features\n### Planning\n- Plans\n### Roadmap\n- Flies [tested: a]\n"
    p = parse(d, "d"); assert [(c["section"], c["text"], c["status"]) for c in p["claims"]] == [("limits", "No export.", "stated_only"), ("features", "Reads PDF", "stated_only"), ("features", "Plans", "stated_only"), ("features", "Flies", "not_available")]
    assert parse("# X\n\n| Topic | Details |\n|---|---|\n| Price | 40 EUR |\n| Colour | red |", "d")["price"] == ["40 EUR"]

@pytest.mark.parametrize("text,want", [("Minimum order volume: 500 parcels per week", {"order volume": 500}), ("Mindestmenge 200 Stück", {"Menge": 200}), ("Mindestfläche 40 qm", {"Fläche": 40}), ("Mindestanzahl Fahrzeuge: 5", {"Fahrzeuge": 5}), ("Raumhöhe: mind. 2,5 m", {"Raumhöhe": 2.5}), ("employees: 15 or more", {"employees": 15}),
    ("Team size: 10+", {"Team size": 10}), ("10+ employees", {"employees": 10}), ("Your site has more than 50 parking spaces", {"parking spaces": 51}), ("mehr als 100 Rechnungen im Monat", {"Rechnungen": 101}), ("100'den fazla ürün", {"ürün": 101}), ("not less than 4 rooms", {"rooms": 4}), ("nicht unter 6 Personen", {"Personen": 6}),
    ("From 25 seats upwards", {"seats": 25}), ("companies of 20 staff and up", {"staff": 20}), ("At least 30 m² of floor space", {"floor space": 30}), ("at least two loading docks", {"loading docks": 2}), ("wenigstens 3 Meter Deckenhöhe", {"Deckenhöhe": 3}), ("A minimum of 5 GB free storage", {"storage": 5}),
    ("annual revenue of at least 2 million EUR", {"annual revenue": 2000000}), ("mindestens 1,5 Mio. Euro Umsatz", {"Umsatz": 1500000}), ("tavan yüksekliği 3 metreden az olmamalı", {"tavan yüksekliği": 3}), ("Mindestens 2 Standorte und mindestens 30 Mitarbeiter", {"Standorte": 2, "Mitarbeiter": 30}),
    ("not more than 50 users", {}), ("no more than 5 rooms", {}), ("nicht mehr als 9 Personen", {}), ("Contract runs at least 12 months", {}), ("Vertragslaufzeit mindestens 12 Monate", {}), ("from 9 to 17 h", {}), ("Mindestens Windows 11", {}), ("Call +49 30 1234", {}), ("en fazla 10 kişi", {}), ("Stromanschluss 230 V", {})])
def test_more_minimums(text, want): assert parse("# Requirements\n- " + text, "d")["minimums"] == want
# invented sentences, not taken from an evaluation set
@pytest.mark.parametrize("text,want", [("The gate must be at least 4 metres wide", {"gate": 4}), ("Der Raum muss mindestens 2,5 m hoch sein", {"Raum": 2.5}), ("Regalboden mindestens 40 cm tief", {"Regalboden": 40}), ("a monitor of at least 24 inches", {"monitor": 24}), ("Wir brauchen eine Deckenhöhe von mindestens 260 Zentimetern", {"Deckenhöhe": 260}),
    ("The loading door must be 120 cm wide or more", {"loading door": 120}), ("at least 6 deliveries a week", {"deliveries a week": 6}), ("mindestens 30 Lieferungen pro Monat", {"Lieferungen pro Monat": 30}), ("einen Wasseranschluss ab 3 bar", {"bar": 3}), ("Deponun en az 50 metrekare olması", {"Deponun": 50}), ("Kapı en az 90 cm genişliğinde olmalı", {"Kapı": 90}),
    ("en az iki saat boş zaman", {"boş zaman": 2}), ("at least 3 hours of free time", {"free time": 3}), ("at least 8 hours a week", {"hours a week": 8}), ("mindestens 3 Tage", {"Tage": 3}), ("The table is 45 cm wide", {}), ("bis 45 cm oder weniger", {}), ("a tank of at least 200 litres", {"tank": 200}), ("Neben der Halle muss der Hof mindestens 12 Meter breit sein", {"Hof": 12}), ("so you need a driveway at least 3 metres wide", {"driveway": 3}), ("a fitter with welding experience of at least 3 years", {"welding experience": 3}), ("Höhe der Tür mindestens 210 cm", {"Höhe": 210}), ("Günlük süt miktarı en az 2 ton olan işletme", {"Günlük süt miktarı": 2})])
def test_the_thing_measured_is_the_name(text, want): assert parse("# Requirements\n- " + text, "d")["minimums"] == want
def test_minimums_on_hostile_input():
    import time; t = time.process_time()
    for x in ("minimum " * 600, "1+ " * 1600, "mindest" * 700, "more than 1 " * 400, "a " * 2400 + "100'den fazla", "from 1 a " * 500, "a must be " * 480 + "at least 5 m", "5 cm " * 900 + "or more"): parse("# Requirements\n- " + x[:4900], "d")
    assert time.process_time() - t < 6

def test_a_possible_minimum_is_shown_and_not_used():
    d = "Tool\n\n## Untergrund\nTraglast mindestens 150 kg.\n\n## Für wen es passt\nMindestens acht Teilnehmende.\n\n## Preis\n5 EUR, ab 5 Paketen 4 EUR\n\n## Funktionen\n- mindestens 9 Farben\n"; p = parse(d, "d")
    assert p["minimums"] == {} and [(x["line"], x["heading"], x["minimums"]) for x in p["possible_minimums"]] == [(4, "Untergrund", {"Traglast": 150}), (7, "Für wen es passt", {"Teilnehmende": 8})]
    p = parse(d, "d", {"Untergrund": "requirements"}); assert p["minimums"] == {"Traglast": 150} and len(p["possible_minimums"]) == 1
    assert parse("| Punkt | Angabe |\n|---|---|\n| Mindestens nötig | zwei Prüfgeräte |", "d")["minimums"] == {"Prüfgeräte": 2} and len(parse("# X\n" + "at least 5 boats\n" * 90, "d")["possible_minimums"]) == 20

def test_a_proof_in_brackets_needs_a_day_a_year_or_a_number():
    from cme.intelligence.product import parse
    f = lambda x: next(c for c in parse("# Features\n- " + x, "d")["claims"])
    for x in ("Folds in four seconds (tested on 14 May with three users)", "Holds 300 kg (certificate no. TX-88 of the test house)", "Hält 300 kg (geprüft am 03.02.2026, zwei Platten)", "Läuft ohne Strom (gemessen im Winter 2025)", "300 kilo taşır (denendi, 12 Mart, iki parça)", "Hijyeniktir (sertifika no 4471)"):
        c = f(x); assert c["status"] == "supported" and "(" not in c["text"] and c["evidence"], x
    for x in ("Filters stay clean (checked every 12 months)", "Runs offline (tested)", "Folds flat (tested to 40 kg)", "Hält 300 kg (geprüft ab März 2027)", "Holds water (not tested in 2026)", "Loads fast (will be measured in 2027)", "Runs offline (tested in 2026, failed)", "Works in rain (since 2024)", "Hızlıdır (her 6 ayda ölçüldü, 2026)", "Holds 300 kg (certificate 2026 applied for)"):
        assert f(x)["status"] != "supported", x

def test_a_proof_that_is_still_to_come_is_none():
    from cme.intelligence.product import parse
    for x in ("[kanıt: rapor hazırlanıyor]", "[evidence: report in preparation]", "[Nachweis: Gutachten beantragt]", "[tested: results are being written]", "[kanıt: sonuç bekleniyor]"): assert parse("# Features\n- Prints labels " + x, "d")["claims"][0]["status"] != "supported", x
    assert parse("# Features\n- Prints labels [evidence: print test, 40 labels]", "d")["claims"][0]["status"] == "supported"

def test_a_possible_proof_inside_a_sentence_is_shown_and_not_used():
    from cme.intelligence.product import parse
    p = parse("# Benefits\n- Packing is 12 minutes shorter, measured by the store manager on five days\n- Less paper\n", "d"); assert [x["line"] for x in p["possible_proofs"]] == [2] and all(c["status"] == "stated_only" for c in p["claims"])

@pytest.mark.parametrize("text,want", [("You can order it today, we ship on Mondays.", "ready"), ("We have been selling this since 2022.", "ready"), ("Wir liefern seit 2021 an Werkstätten.", "ready"), ("2021'den beri satılıyor.", "ready"), ("Testphase seit Mai.", "prototype"), ("It exists only in our drawings.", "idea"), ("Bisher nur auf dem Papier.", "idea"),
    ("You can order it from May.", "unknown"), ("You can order it once the certificate is here.", "unknown"), ("You cannot order it yet.", "unknown"), ("You can pre-order now.", "unknown"), ("Wir liefern bereits, falls das Lager steht.", "unknown"), ("We have been working on it since 2022.", "unknown"), ("Wir arbeiten seit 2022 daran.", "unknown"), ("Mayıs ayından itibaren sipariş alıyoruz.", "unknown"), ("You can book a demo.", "prototype"), ("You can book a call with us.", "unknown"), ("We have been working since 2020 to build it.", "unknown")])
def test_only_a_plain_sentence_about_today_makes_a_product_ready(text, want): assert parse("# Status\n" + text, "d")["maturity"] == want
@pytest.mark.parametrize("text,want", [("Deutsch und Arabisch", ["deutsch", "arabisch"]), ("Deutsch, Russisch in Übersetzung", ["deutsch"]), ("Türkçe ve Rusça ekranlar hazır. Almanca çevirisi sürüyor.", ["türkçe", "rusça"]), ("English. The Dutch translation is in progress.", ["english"]), ("Deutsch; Französisch wird gerade übersetzt", ["deutsch"])])
def test_a_language_still_being_translated_is_none(text, want): assert parse("# Languages\n" + text, "d")["languages"] == want

def test_an_unknown_heading_ends_the_section_above():
    d = "LADEBOX\n\nWas die Box kann\n\n- Lädt vier Akkus\n- Meldet volle Akkus\n\nDie Werkstatt stellt bereit\n\nWandfläche mindestens 80 cm breit, Anschluss 230 V\n"; p = parse(d, "d")
    assert [c["text"] for c in p["claims"] if c["section"] == "features"] == ["Lädt vier Akkus", "Meldet volle Akkus"] and [x["line"] for x in p["unread"]] == [10] and "Die Werkstatt stellt bereit" in [h["heading"] for h in p["ignored_headings"]]
    assert p["minimums"] == {} and [x["minimums"] for x in p["possible_minimums"]] == [{"Wandfläche": 80}] and parse(d, "d", {"Die Werkstatt stellt bereit": "requirements"})["minimums"] == {"Wandfläche": 80}
    p = parse("Tool\n\nWhat it does\n\nPrints labels in ten seconds.\n\nSends a message when paper runs out.\n\nWho carries the box?\nYour driver.\n", "d"); assert [c["text"] for c in p["claims"]] == ["Prints labels in ten seconds.", "Sends a message when paper runs out."]
    assert [c["section"] for c in parse("## Features\n\nFor the driver\n\n- Shows the route\n", "d")["claims"]][-1] == "features"  # below a marked heading a short line stays inside
def test_labels_line_by_line_are_read_one_by_one():
    p = parse("Tool, notes\n\nSprachen: Deutsch\nPreis: 20 EUR\nVoraussetzung: mindestens 4 Fahrer\nTesterinnen: zwei Betriebe\n", "d"); assert p["languages"] == ["deutsch"] and p["price"] == ["20 EUR"] and p["minimums"] == {"Fahrer": 4} and [x["line"] for x in p["unread"]][-1] == 6
@pytest.mark.parametrize("text", ["Lieferbar ab 1. Oktober 2026", "open from 3 May and up", "gültig ab 01.10.2026", "ab 12. März"])
def test_a_day_is_no_minimum(text): assert parse("# Requirements\n- " + text, "d")["minimums"] == {} and all("ktober 2026" != c["text"] for c in parse("# Requirements\n" + text, "d")["claims"])

@pytest.mark.parametrize("text", ["You can order it next spring.", "In May you can order it.", "You can order it in 2027.", "Eventually you can buy it.", "Our goal: you can buy it in every shop.", "Wir liefern seit 2021 andere Geräte.", "We have been selling lamps since 2019; this one is new.", "Das alte Modell wird seit 2020 verkauft.", "Wir nehmen Bestellungen an, Lieferung im Herbst.", "Eski model 2019'dan beri satılıyor.",
    "Sipariş alıyoruz, üretim martta başlıyor.", "We have been selling it since 2020 and stopped in March.", "Available from May.", "On sale from autumn.", "Ab Herbst lieferbar.", "Lieferbar ab Oktober.", "Lieferbar ab 1. Oktober.", "Ready in early 2027.", "Was on sale, now discontinued.", "Ekimde satışta."])
def test_another_day_or_another_product_is_not_ready(text): assert parse("# Status\n" + text, "d")["maturity"] != "ready"
@pytest.mark.parametrize("text", ["Available since May 2024.", "On sale. Version 4 comes in autumn.", "Launched in March 2025.", "Seit Oktober 2023 im Verkauf.", "Mart 2024'ten beri satışta.", "Lieferbar.", "In stock.", "Live, 40 customers."])
def test_a_product_on_sale_today_is_ready(text): assert parse("# Status\n" + text, "d")["maturity"] == "ready"
