"""The search for doubled companies compares by keys instead of every pair. It must find exactly what comparing every pair finds. Synthetic only."""
import itertools, random, time, uuid
from cme.discovery import merge
from cme.discovery.entity import match
WORDS = "muster beispiel nord sud alpen see berg stadt werk bau logistik transport handel technik maschinen metall holz papier druck medien solar energie wasser garten pflege praxis hotel reisen moda tekstil gida insaat nakliyat fleurs atelier menuiserie freight foods labs systems".split()
LEGAL = ["GmbH", "AG", "Ltd", "Inc.", "SARL", "A.Ş.", "Ltd. Şti.", "", "GmbH & Co. KG"]

def typo(r, n):
    i = r.randrange(len(n)); return r.choice((n[:i] + n[i + 1:], n[:i] + r.choice("aeioustnr") + n[i:], n[:i] + n[i + 1:i + 2] + n[i:i + 1] + n[i + 2:], n[:i] + r.choice("xyzäöü12") + n[i + 1:])) or "x"
def names(r, n):
    out = [" ".join(r.sample(WORDS, r.choice((1, 2, 2, 3, 4)))).title() + " " + r.choice(LEGAL) for _ in range(n // 2)] + ["A", "1", "ab", "Ab", "24 Stunden", "42 Stunden", "...", "ß", "İş Yapı"]
    while len(out) < n: b = r.choice(out[:n // 2]); out.append(r.choice((lambda: typo(r, b), lambda: typo(r, typo(r, b)), lambda: " ".join(reversed(b.split())), lambda: b.replace(" ", ""), lambda: b + " " + r.choice(WORDS), lambda: b.upper()))())
    return out
def rows(r, n):
    ids = [None, None, None, "HRB 1234", "hrb1234", "RA1:1234", "RA2:1234", "99887", "12"]; doms = [None, None, None, "a.ch", "https://www.a.ch/x", "b.ch", ""]
    return [dict(id=i, name=x, country="DE", registry_id=r.choice(ids), domain=r.choice(doms), role=r.choice((None, None, None, "branch"))) for i, x in enumerate(names(r, n))]
pairs = lambda xs: {(a["id"], b["id"]) for a, b in itertools.combinations(xs, 2) if match(a, b) in ("review", "merge")}

def test_the_keys_lose_no_pair():
    for seed in range(12):
        r = random.Random(seed); xs = rows(r, 260); [x.update(registry_id=None, domain=None, role=None) for x in xs if seed % 2]; found, cut = merge.candidates(xs); got = [(a["id"], b["id"]) for a, b, _ in found]
        assert not cut and len(got) == len(set(got)) and set(got) == pairs(xs), seed
def test_an_old_company_is_compared_too(db, owner, ws):
    add = lambda n, d: owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode,created_at) VALUES (%s,'DE',%s,'synthetic',now()-make_interval(days=>%s))", (ws, n, d))
    add("Alte Muster GmbH", 900); owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) SELECT %s,'DE',md5(g::text),'synthetic' FROM generate_series(1,1500) g", (ws,)); add("Alte Muster AG", 0); t = time.process_time()
    with db.scope(ws) as c: r = merge.suggestions(c)
    assert [{p["a"]["name"], p["b"]["name"]} for p in r["pairs"]] == [{"Alte Muster GmbH", "Alte Muster AG"}] and not r["only_newest_compared"] and time.process_time() - t < 1
def test_thousands_with_one_web_address_do_not_stop_the_page(db, owner, ws):
    owner.execute("INSERT INTO companies(workspace_id,country,name,domain,data_mode) SELECT %s,'DE','Hotel '||md5(g::text),'portal.invalid','synthetic' FROM generate_series(1,3000) g", (ws,)); t = time.process_time()
    with db.scope(ws) as c: r = merge.suggestions(c)
    assert len(r["pairs"]) == 100 and r["only_newest_compared"] and time.process_time() - t < 2
def test_beyond_the_limit_it_says_so(db, owner, ws, monkeypatch):
    monkeypatch.setattr(merge, "PER_COUNTRY", 3); owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) SELECT %s,'DE',md5(g::text),'synthetic' FROM generate_series(1,4) g", (ws,))
    with db.scope(ws) as c: assert merge.suggestions(c)["only_newest_compared"]
def test_thousands_of_one_length_do_not_stop_the_page_and_the_newest_are_still_compared(db, owner, ws):
    add = lambda n, d: owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode,created_at) VALUES (%s,'DE',%s,'synthetic',now()+make_interval(days=>%s))", (ws, n, d))
    owner.execute("INSERT INTO companies(workspace_id,country,name,data_mode) SELECT %s,'DE',md5(g::text),'synthetic' FROM generate_series(1,2900) g", (ws,)); add("Neue Muster GmbH", 1); add("Neue Muster AG", 2); t = time.process_time()
    with db.scope(ws) as c: r = merge.suggestions(c)
    assert {"Neue Muster GmbH", "Neue Muster AG"} in [{p["a"]["name"], p["b"]["name"]} for p in r["pairs"]] and r["only_newest_compared"] and time.process_time() - t < merge.SECONDS + 3
def test_one_web_address_of_thousands_does_not_hide_an_official_number():
    xs = [dict(id=i, name="Hotel " + uuid.UUID(int=i).hex, country="CH", registry_id=None, domain="portal.invalid") for i in range(2998)] + [dict(id=9000 + i, name=f"Alt {i}", country="CH", registry_id=n, domain="portal.invalid") for i, n in enumerate(("CHE-109.322.551", "CHE109322551"))]
    found, cut = merge.candidates(xs); assert cut and [m for a, b, m in found if {a["name"], b["name"]} == {"Alt 0", "Alt 1"}] == ["merge"]
def test_a_small_list_is_never_cut():
    found, cut = merge.candidates([dict(id=i, name="Hotel Alpenblick GmbH", country="DE", registry_id=None, domain="portal.invalid") for i in range(merge.WHOLE)]); assert not cut and len(found) == merge.WHOLE * (merge.WHOLE - 1) // 2
