"""Rule-based Product Passport from a structured product document. No model is called.
It only repeats what the document says, with a line reference. A missing field stays unknown."""
import functools, json, pickle, threading
import re
from ..errors import CmeError
from .languages import CODE, code, written_in

SECTIONS = {"status": "(current |product )?(status|stage)|(aktueller )?(stand|status)|(mevcut |güncel )?durum(u|umuz)?",
            "features": "(key |main |core )?(features?|functions?|capabilities)|what (it|you|we) (does?|gets?|offers?)|funktion(en|sumfang)?|merkmale|eigenschaften|leistungen|was (es|sie) (kann|macht|leistet)|(temel |ana )?özellik(ler|leri)?|ne yapar|işlev(ler|leri)",
            "limits": "limits?|limitations?|restrictions?|grenzen|einschränkungen|sınır(lar|ları|lamalar)?|kısıt(lar|lamalar)?", "benefits": "(key |your )?(benefits?|advantages?)|(ihr |der )?nutzen|vorteile?|(ihre )?vorteile|fayda(lar|ları|sı)?|avantaj(lar|ları)?|yarar(lar|ları)?",
            "languages": "languages?|sprachen?|dil(ler|leri)?", "price": "prices?|pricing|cost|preise?|kosten|fiyat(lar|ı|ları|landırma)?|ücret(ler)?", "scope": "scope( of (work|delivery))?|what is included|(leistungs|liefer)umfang|umfang|kapsam(ı)?|hizmet kapsamı|teslimat kapsamı",
            "industries": "industries|industry|sectors?|branchen?|zielbranchen|sektör(ler|leri)?", "requirements": "requirements?|prerequisites|voraussetzung(en)?|anforderungen|gereksinim(ler|leri)?|şartlar|koşullar", "references": "references?|customers|referenz(en)?|referans(lar|ları|larımız)?",
            "signals": "(buying )?signals?|triggers|(kauf)?signale?|sinyal(ler|leri)?"}
SECRET = re.compile(r"""(sk-[A-Za-z0-9_-]{16,}|[rs]k_(?:live|test)_[A-Za-z0-9]{8,}|xox[abprs]-[A-Za-z0-9-]{10,}|(?<![\w-])eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*|(?i:bearer)[ ]+(?=[\w.~+/=-]*(?:\d|[a-z][A-Z])|[\w.~+/=-]{20})[\w.~+/=-]{8,}|(?<=://)[^\s:/@]{1,100}:[^\s@/]{1,200}(?=@)|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}
    |-----BEGIN[ ][A-Z ]{0,40}PRIVATE[ ]KEY-----(?:(?:(?!-----BEGIN)[\s\S]){0,8000}?-----END[ ][A-Z ]{0,40}PRIVATE[ ]KEY-----|[\sA-Za-z0-9+/=]{0,8000})
    |["']?(?i:pass(?:word|wort|wd|phrase)|kennwort|şifre|parola|api[ _-]?(?:key|schlüssel|anahtarı)|secret|(?:access|auth|bearer)[ _-]?token|pwd|(?<![A-Za-z0-9_])[A-Za-z0-9_]{0,30}_(?:pass|key|secret|token|pwd))["']?[ \t]{0,20}[:=][ \t]{0,20}(?:"[^"\n]*"|'[^'\n]*'|\S+))""", re.X)
PROOF = r"(?:tested|evidence|proof|getestet|geprüft|nachweis|beleg|test edildi|kanıt|belge)"
MONTH = r"(?:jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez|oca|şub|nis|haz|tem|ağu|eyl|eki|kas|ara)\w*"
FIXED = rf"(?:\b(?:19|20)\d\d\b|\b\d{{1,2}}(?:st|nd|rd|th|\.)? {MONTH}|\b{MONTH} \d{{1,2}}\b|\b\d{{1,2}}[./]\d{{1,2}}[./]\d{{2,4}}\b|\b(?:no|nr|num\w*)\b\.?:? ?[\w/-]{{0,20}}\d)"  # a day, a year or the number of a paper
ATTEST = r"(?:tested|checked|tried|measured|timed|weighed|certificate|certified|test report|getestet|geprüft|gemessen|erprobt|gewogen|zertifikat|prüfbericht|messung|test edildi|denendi|ölçüldü|tartıldı|sertifika\w*|test raporu)"
AHEAD = r"\b(?:ab|from|starting|until|by|wird|werden|will|next|nächst\w*|due|fällig|scheduled|again|every|each|jede\w*|alle|her|önümüzdeki|yapılacak|edilecek)\b"  # a plan or something that repeats
EVID = re.compile(rf"\[{PROOF} ?: ?([^\[\]]{{0,300}})\]|\({PROOF} ?: ?([^()]{{0,300}})\)|\((?=[^()]{{0,300}}\))(?=[^()]*{FIXED})(?![^()]*{AHEAD})({ATTEST}\b[^()]{{3,300}})\)", re.I)
OPEN = re.compile(r"\b(in (vorbereitung|preparation|progress|arbeit)|being \w+|hazırlan\w*|yazılıyor|bekl[ei]\w*|aranıyor|başvur\w*|beantragt|bestellt|applied|requested|ordered|expired?|revoked|withdrawn|rejected|refused|suspended|invalid|cancell?ed|expected|pending|awaiting|awaited|will|collecting|to be|coming|ask us|on request|old(?:er)? (?:model|version|product)|previous (?:model|version|product)|nothing|no (?:effect|result|change|difference)|abgelaufen|widerrufen|entzogen|zurückgezogen|abgelehnt|ungültig|erwartet|wird|werden|folgt|ausstehend|(?:in )?bearbeitung|auf anfrage|alte[nrs]? (?:modell|version)|ohne (?:wirkung|ergebnis)|keine? (?:wirkung|unterschied)|süresi (?:dol|bit)\w*|iptal|geçersiz|reddedil\w*|askıda|eski (?:model|sürüm)|sonuçsuz)\b", re.I)  # a proof that is still to come, wherever it says so
PROOF_COLUMN = re.compile(rf"\W*({PROOF}|tests?|tested by|belege|nachweise|kanıtlar|proofs)\W*", re.I)
FOOTNOTE = re.compile(r"(?:\((\d{1,2})\)|\[\^?(\d{1,2})\]|([¹²³⁴⁵⁶⁷⁸⁹]))[.,;:!?|]{0,3}$")
NOTE = re.compile(r"(?:\((\d{1,2})\)|\[\^?(\d{1,2})\]:?|([¹²³⁴⁵⁶⁷⁸⁹]))\s*(\S.*)")
NOTE_PROOF = re.compile(r"\w*(tests?|tested|measured|measurement|survey|audit|trial|messung|gemessen|versuch|getestet|nachweis|beleg|umfrage|ölçüm\w*|deney\w*|kanıt|test edildi|\w*zeugnis|certificate|zertifikat|sertifika\w*)\b(?!.*\b(needed|required|nötig|erforderlich|gerekli?r?)\b)", re.I)  # a note can also be a restriction; only a test or measurement at its start is a proof
INNER = re.compile(rf"\b(?:{ATTEST}|confirmed|proved|proven|bestätigt|nachgew\w+|versuch\w*|report|raporu\w*|kayıt\w*|doğruland\w*)\b|\w(?:test|versuch|messung)\b", re.I)  # may be a proof inside the sentence. No rule decides that; the person is told
PENDING = re.compile(r"\W*$|\W*(still\b|yet to|noch (?:zu|ein|aus)|hâlâ|hala\b|daha (?:toplan|yapıl)|outstanding|missing|fehlt|eksik|to follow|follows|folgt|yes\W*$|ja\W*$|evet\W*$|not\b|nicht\b|never|nie\b|fail|fehlgeschlagen|başarısız|in progress|ongoing|running|läuft|in arbeit|devam ed|sürüyor|n/?a\b|to be |wird noch|not yet|no\b|none|pending|planned|tbd|to ?do\b|open$|noch nicht|offen|ausstehend|geplant|keine?\b|beklemede|bekleniyor|henüz|yok|planlan|yapılacak)", re.I)
FAILED = re.compile(r"\b(fail\w*|untested|ungetestet|skipped|not|never|nicht|kein\w*|fehlgeschlagen|başarısız|edilmedi|değil)\b|\b0 ?(of|von|/)", re.I)
PLANNED = re.compile(r"^\W*(planned|coming|later|future|roadmap|soon|geplant|später|künftig|demnächst|ileride|yakında|planlanan|gelecekte)\b|\bplanned (for|in|to)\b|\b(is|are) planned|will (be added|follow|come)|coming (soon|next|in)|\b(ist|sind|in) (geplant|planung)|geplant (für|ab|im)|\bfolgt\b|kommt (später|bald|im|20\d\d)|planlanıyor|eklenecek|gelecek (yıl|sürüm)|not yet available|noch nicht (verfügbar|möglich)", re.I)
LATER = re.compile(r"(^|[(,;:–-] ?)(planned|geplant|planlan\w*|upcoming|backlog)\b|\b(planned|geplant)\W*$|\b(roadmap|coming|soon|tbd|demnächst|yakında|gelecek\w*)\b|\b(in|under|in der) (development|entwicklung)\b|geliştir(iliyor|me aşamasında)|\bnext (year|quarter|month|version|release)|\bnächste\w* (jahr|quartal|monat|version)|\bQ[1-4]\b|\bphase [2-9]\b|\bin planung\b|\bnot (yet )?(built|started|available|ready)\b|\bnoch nicht\b|\bhenüz\b|^\W*(later|future|später|künftig|ileride)\b", re.I)
NEGATED = re.compile(r"\b(does|do|did|is|are|can|will|has|have) not\b|\b(does|do|is|are|ca|wo)n't\b|\bcannot\b|^\W*(no|not|without|ohne)\b|\b(kein(e|en|er|es)?|nicht)\b|m[ae]z(lar|ler)?\b|m[ıiuü]yor|\b(yok|yoktur|değil|değildir)\b", re.I)
EMPTY = re.compile(r"\W*(n/?a|none .{0,40}yet|(steht )?noch nicht( fest)?|(wird |kommt )?folgt|to follow|yakında|henüz belirlenmedi|open|tbd|none( yet)?|(not|un)(( yet)? decided| yet known| set)|still open|(noch )?offen|noch (nicht|keine?)\b.*|keine|unbekannt|henüz .*(m[ae]d[ıi]|yok|değil)|belirsiz|yok)\W*", re.I)
SOFT = re.compile(r"\b(maybe|perhaps|may add|might|vielleicht|evtl|eventuell|belki|düşünüyoruz)\b|being (built|translated|developed)|\bvorgesehen\b|\bin (arbeit|vorbereitung|preparation)\b|hazırlanıyor|frühestens|wish list|gibt es (noch )?nicht", re.I)
# Words inside a longer or unusual heading. The first match counts, so "what it does not do" is a limit and no feature.
HINTS = [("limits", r"\bnot\b|n[’']t\b|\bnicht\b|\bkein\w*|fehlt|limits?\b|excluded|grenzen|einschränk|\byok\b|dışında|olmaya\w+|sınır|dikkat"),
         ("signals", r"signal|\bwhen (to|should)\b|moments?\b|time to|anl[aä]ss|\bwann\b|ne zaman|işaret"),
         ("price", r"\bpric\w+|\bcosts?\b|\bfees?\b|preis(e|idee|liste)?\b(?! enthalten)|\bkoste[nt]\b|fiyat|ücret"),
         ("languages", r"\blanguages?\b|sprachen?\b|\bdil(i|ler|leri)?\b"),
         ("references", r"\breferen[czs]|used by|seen at|our customers|pilotkunden|unsere kunden|\breferans|kullananlar|deneme siteleri"),
         ("scope", r"in the box|included|contents?\b|delivery|deliverables|\bpaket\w*|enthalten|inhalt|lieferumfang|in der kiste|teslimat|içindekiler|içeriği|dahil"),
         ("requirements", r"\bneeds?\b|\brequire|voraussetz|\bbrauchen\b|nötig|benötig|gerek\w*|şart|koşul|sign up|katılmak|kurulum için"),
         ("industries", r"\bmade for\b|who (uses|is|buys)|(typical|our) clients|target|audience|zielgruppe|branche|abnehmer|für wen|wer (fragt|nutzt|kauft)|\bkimler|hedef kitle|kullanım alan|sektör"),
         ("benefits", r"benefit|\bgains?\b|get out of|upside|advantage|why\b|in it for|changes for|vorteil|nutzen|bringt|davon\b|fayda|yarar|avantaj|kazan|katkı|\bneden\b"),
         ("status", r"\bstatus\b|\bstage\b|current state|where we (stand|are)|availab|up and running|reifegrad|verfügbar|entwicklungsstand|\bstand\b|durum|aşama|neredeyiz"),
         ("features", r"feature|function|\bdo(es)?\b|works today|the service\b|funktion|eigenschaft|besonder|\bmacht\b|\bkann\b|können|so arbeiten|özellik|nasıl işliyor|neler var|yapılabil|işlev")]
NUMBER = r"\d{1,3}(?:[.,'’ \u00a0]\d{3}){1,4}(?!\d)|\d{1,12}(?:[.,]\d{1,6})?(?!\d)"

def redact(text):
    return SECRET.sub("[REDACTED]", text)

def _section(title):
    for part in re.split(r"[/&,]|\b(?:and|und|ve)\b", title):
        for k, p in SECTIONS.items():
            if re.fullmatch(p, part.strip(" *:0123456789.)?"), re.I): return k
    return next((k for k, p in HINTS if re.search(p, title, re.I)), None) if len(title.split()) <= 8 and not LATER.search(title) else None

def _exact(title): return any(re.fullmatch(p, x.strip(" *:0123456789.)?"), re.I) for x in re.split(r"[/&,]|\b(?:and|und|ve)\b", title) for p in SECTIONS.values())

def _heading(lines, i):
    """(title, value after a colon, certain) when line i can be a heading, else None. Only the form counts, not the words."""
    x = lines[i].strip(); after = lines[i + 1].strip() if i + 1 < len(lines) else ""
    if x.startswith("#") and (t := x.lstrip("#").strip().rstrip(":").strip()): return t, None, True
    if m := re.match(r"\d{1,2}\. ([^\W\d_].{1,60})$", x):  # "3. The service" between blank line and text; "3. Lamps" in a list is an item
        if (i == 0 or not lines[i - 1].strip()) and after and not re.match(r"\d{1,2}[.)] ", after) and not re.search(r"[.!,;]$", x): return x.rstrip(":").strip(), None, True
    if not x or len(x) > 80 or re.match(r"[-*+•|>]\s|\||\d+[.)]\s", x): return None
    bare = x.strip("*_ ").rstrip(":").strip("*_ ")
    if not bare or not re.search(r"[^\W\d_]", bare): return None
    if re.fullmatch(r"(\*\*|__).+\1:?", x) and x.count("**") + x.count("__") == 2 or re.fullmatch(r"[=-]{3,}", after) or (bare == bare.upper() != bare.lower() and len(bare) > 3 and not re.match(r"\d[\d.,'’]*\s", bare) and not re.search(r"[.!?]$", x)): return bare, None, True
    if m := re.match(r"\*{0,2}([^\W\d_][\w /&-]{0,40}?)\s*:\*{0,2}\s+(\S.*)", x): return m[1].strip(), m[2].strip(), x.startswith("**")
    if (i == 0 or not lines[i - 1].strip() or x.endswith(":")) and any(y.strip() for y in lines[i + 1:i + 3]) and len(bare.split()) <= 8 and not re.search(r"[.!,;]$", x): return bare, None, False
    return None

MONTH = r"(?i:jan(?:uary?|uar)?|feb(?:ruary?|ruar)?|mär(?:z)?|mar(?:ch)?|apr(?:il)?|mai|may|jun[ei]?|jul[iy]?|aug(?:ust)?|sep(?:t(?:ember)?)?|o[ck]t(?:ober)?|nov(?:ember)?|de[cz](?:ember)?|ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\b"

def _sentences(t):
    """Split at sentence ends and after a proof mark, never inside a mark. A proof covers only its own sentence."""
    marks = []
    def hide(m): marks.append(m[0]); return f"\x01{len(marks) - 1}\x02"
    x = re.sub(r"\x02([.!?,;]*) (?=\S)", "\x02\\1\n", re.sub(rf"(?<=[.!?]) (?=[^\W\da-z_])(?!(?<=\b\d\. ){MONTH})(?!(?<=\b\d\d\. ){MONTH})", "\n", EVID.sub(hide, t)))
    return [re.sub(r"\x01(\d+)\x02", lambda m: marks[int(m[1])], y).strip() for y in x.split("\n")]

def _own_part(lines, i):
    """A short line between blank lines with text of another form below it, such as "What the bike must bring". It begins a new part although no rule knows its words."""
    x = lines[i].strip(); near = lambda k: lines[k].strip() if 0 <= k < len(lines) else ""
    if near(i - 1) or len(x.split()) > 7 or re.search(r"[.!,;:]$", x) or re.match(r"[^\w¿]", x): return False
    k = next((k for k in range(i + 1, min(i + 4, len(lines))) if lines[k].strip()), None)
    if k is None: return False
    y = lines[k].strip(); return x.endswith("?") or k > i + 1 and bool(re.match(r"[-*+•|]\s|\||\d+[.)]\s", y) or re.search(r"[.!]$|, |; ", y) or len(y.split()) > 8)

def _blocks(lines, heads, assign, path):
    """Yield (line, section, whole text, first table cell, announced for later). Joins wrapped lines, reads tables by row and prose by sentence.
    Section None: no rule knows where this belongs. What the user chose to ignore is not yielded at all."""
    skip, run = False, 0; sec, buf, later, parent, cols, stack, proof_col = None, None, False, None, [], [], None  # buf: [line, text, is_item, later]; parent: indent of an announced list item
    def flush():
        nonlocal buf
        if buf and not skip:
            n, t, item, l = buf
            for y in [t] if not re.search(r"[★☆✓✔➤►▶●■◆•]", t) else [z.strip() for z in re.split(r"\s*[★☆✓✔➤►▶●■◆•]\s*", t) if z.strip()]:  # "★ mends zips ★ darns holes (proof)": a proof covers only its own item
                for x in [y] if item and not EVID.search(y) else _sentences(y): yield n, sec, x, None, l
        buf = None
    for n, raw in enumerate(lines, 1):
        indent, line = len(raw) - len(raw.lstrip()), " ".join(raw.split())
        if re.fullmatch(r"[=-]{3,}", line): continue
        if h := _heading(lines, n - 1):
            title, value, certain = h; user = assign.get(title); rule = _section(title) if value is None or sec is None or certain or n == 1 or not lines[n - 2].strip() or run == n - 1 else None
            says = value is None and not certain and not user and sec is not None and not _exact(title) and not title.endswith("?") and not line.endswith(":") and (rule == sec or sec in ("status", "requirements", "languages") and rule is None or bool(AMOUNTS.search(title) and BOUND.search(title)))
            if says: rule = None  # a short line that says something, such as "You need at least 5 vans", is text and no heading
            if not (user or rule or certain or says) and sec is not None and (_own_part(lines, n - 1) and not any(x[0] < 99 for x in stack) if value is None else run == n - 1): certain = True  # what stands below is not known; it must not pass as part of the section above
            if value is not None and (user or rule or certain or sec is None): run = n
            new = (None if user == "ignore" else user) if user else rule
            if user or rule or certain or sec is None: heads.append(dict(heading=title, line=n, section=user or rule, by="user" if user else "rule" if rule else None, certain=certain))
            if user or rule or certain:
                yield from flush(); parent = None
                if value is None:  # a heading below "Roadmap" stays part of the roadmap
                    level = len(raw) - len(raw.lstrip("#")) or 99
                    while stack and stack[-1][0] >= level: stack.pop()
                    if new is None and not user and level < 99 and stack: new = heads[-1]["section"] = stack[-1][3]; heads[-1]["by"] = new and "rule"; above = stack[-1][4]
                    else: above = False
                    off_ = user == "ignore" or (above and new is None)  # "### Planning" below "## Features"
                    stack.append((level, bool(LATER.search(title)), title, new, off_)); path[:] = [x[2] for x in stack]
                later = any(x[1] for x in stack)
                if value is None: sec, skip = new, off_
                elif new: yield n, new, value, None, False
                elif user != "ignore" and not skip: yield n, None, f"{title}: {value}", None, later
                if user and value is not None: sec, skip = new, user == "ignore"
                continue
            if value is None and (line.endswith(":") or (LATER.search(title) and len(title.split()) <= 4 and sec != "status")):  # a label inside a section: "Coming soon:", "Available now:"
                yield from flush(); later, parent = bool(LATER.search(title)) or any(x[1] for x in stack), None
                if later: continue
        if line.startswith("|"):
            yield from flush(); cells = [c.strip() for c in line.strip("|").split("|")]
            if re.fullmatch(r"[\s|:-]+", line): continue
            if n < len(lines) and re.fullmatch(r"\s*\|[\s|:-]+", lines[n]):
                cols = [i for i, c in enumerate(cells) if i and LATER.search(c)]; proof_col = next((i for i, c in enumerate(cells) if i and PROOF_COLUMN.fullmatch(c)), None); continue
            if sec is None and len(cells) == 2 and re.search(r"[^\W\d_]", cells[0]):  # a table of labels: | Price | 40 EUR |
                user = assign.get(cells[0]); rule = _section(cells[0]); heads.append(dict(heading=cells[0], line=n, section=user or rule, by="user" if user else "rule" if rule else None, certain=False))
                if (k := (None if user == "ignore" else user) if user else rule): yield n, k, cells[1], None, False
                elif user != "ignore" and not skip: yield n, None, ": ".join(cells), None, later
                continue
            if proof_col is not None and not skip and sec in ("features", "benefits", None) and len(cells) > proof_col:  # a filled proof cell is a proof mark
                off = later or any(i < len(cells) and i != proof_col and not re.fullmatch(r"(?i)\W*(no|nein|hayır)?\W*", cells[i]) for i in cols); x = cells.pop(proof_col); off = off or bool(LATER.search(x) or PLANNED.search(x)); own = EVID.search(x); x = next((y for y in own.groups() if y), "") if own else re.sub(r"[\[\]]", "", x); mark = f" [evidence: {x}]" if own or len(x) >= 6 and re.search(r"[^\W\d_]{3}", x) else ""
                if cells[0]: yield n, sec, ": ".join(c for c in cells if c) + mark, cells[0], off
                continue
            if not skip and cells[0]: yield n, sec, ": ".join(c for c in cells if c), cells[0] if sec != "price" else None, later or any(i < len(cells) and not re.fullmatch(r"(?i)\W*(no|nein|hayır)?\W*", cells[i]) for i in cols)
            continue
        cols, proof_col = [], None
        if not line: yield from flush(); continue
        if m := re.match(r"(?:[-*+•]|\d{1,4}[.)]) (.*)", line):
            yield from flush(); t = m[1].strip(); box = re.match(r"\[( |x|X)\] ", t); t = t[4:] if box else t
            if parent is not None and indent <= parent: parent = None
            off = bool(box and box[1] == " ") or t.startswith("~~")
            if t.endswith(":") and not LATER.search(t) and parent is not None and indent <= parent + 1: parent = None
            if parent is None and (off or LATER.search(EVID.sub("", t))): parent = indent
            buf = [n, t, True, later or off or parent is not None]
            if t.endswith(":") and parent == indent: buf, parent = None, indent - 1  # only a label for the items below it
        elif buf and len(buf[1]) < 5000: buf[1] += " " + line
        else: yield from flush(); buf = [n, line, False, later]
    yield from flush()

COUNT = {w: i for i, x in enumerate(("one ein eine einen einem einer bir", "two zwei iki", "three drei üç", "four vier dört", "five fünf beş", "six sechs altı", "seven sieben yedi", "eight acht sekiz", "nine neun dokuz", "ten zehn on", "eleven elf", "twelve zwölf"), 1) for w in x.split()} | {w: n for n, x in ((20, "twenty zwanzig yirmi"), (30, "thirty dreißig otuz"), (50, "fifty fünfzig elli"), (100, "hundred hundert yüz")) for w in x.split()}
UNIT = r"(?:mm|cm|dm|m|km|m²|m2|qm|sqm|kg|g|t|l|GB|MB|TB|GHz|MHz|Mbit/s|kW|kWh|W|V|A|%|°C|metres?|meters?|Metern?|years?|months?|Jahren?|Monate?n?|yıl|ay|dönüm|ha|hektar|Hektar|Quadratmeter|metrekare|[Ee]uros?|EUR|CHF|USD|TL|€|\$|inch(?:es)?|Zoll|inç|feet|foot|ft|(?:[CcZz]enti|[Mm]illi|[Kk]ilo)met(?:re|er)(?:s|n)?|[Kk]ilogram(?:me?|s|men)?|kilos?|[Ll]it(?:re|er)s?|Litern|litre|metre|santimetre|santim|milimetre|kilometre|Quadratmetern|square (?:metres?|meters?|feet)|tonnes?|Tonnen?|ton)"
TIME = r"(?:hours?|minutes?|days?|weeks?|Stunden?|Minuten?|Tagen?|Tage?|Wochen?|saat|dakika|gün|hafta)"  # a unit only when the thing itself is named too
ACROSS = r"\s+(?:wide|long|high|deep|tall|thick|breite?|lange?|hohe?|hoch|tiefe?|dicke?|genişliğinde|uzunluğunda|yüksekliğinde|derinliğinde)(?!\w)"
LEAST = rf"(?:at least|a minimum of|minimum(?: of)?|min\.|no fewer than|(?:not|no) less than|mindestens|wenigstens|mind\.|nicht (?:unter|weniger als)|ab|en az|en azından|asgari)"
OVER = r"(?<!not )(?<!no )(?<!nicht )(?:more than|mehr als)"
AMOUNT = rf"(?P<n>{NUMBER}|{'|'.join(sorted(COUNT, key=len, reverse=True))})(?!\w)"
SMALL = r"(?:pro|per|je|of|von|with|mit|and|und|ve|or|oder|for|für|in|im|on|auf|olmalı|gerekli|gerekir|is|ist|are|sind|required|needed|nötig|erforderlich|must|muss|müssen|sein|betragen|aufweisen|erreichen|liegen|haben|be|have|has|olması|olan|olmak|olmalıdır|bulunmalı|bulunması|var|upwards?|up|to|bis|a|an|the)\b"
SCALE = r"\s*(?:(?P<hun>hundred|hundert|yüz)|(?P<mil>million(?:en)?|mio\.?|milyon)|(?P<tsd>thousand|tausend|tsd\.?|bin))(?!\w)"
TERM = r"(?i)\b(?:contract|agreement|subscription|notice period)|vertrag|laufzeit|kündigung|abonnement|sözleşme|abonelik"  # terms of the seller, not a property of the customer

def _measured(before):
    """The thing measured, from the words before the number: 'we need a gateway' gives 'gateway'."""
    x = re.sub(r":\s*$", "", before[-200:]); x = re.split(r"[,;:.!?]\s|\||\b(?:and|und|ve)\b", x)[-1]
    x = re.split(r"(?i)\b(?:must|muss|müssen|needs?|requires?|braucht|brauchen|benötigt|benötigen|with|mit)\s+(?=(?:\S+\s+)*\S*[^\W\d_]{3})(?!be\b|have\b)", x)[-1]
    x = re.sub(r"(?i)(?:\s+(?:of|von|is|are|ist|sind|be|must|has to|have to|needs to|should|muss|müssen|soll|sollte|beträgt|with|mit))+\s*$", "", re.split(r"\s(?:des|der|of the)\s", x)[0].strip())
    x = re.split(r"(?i)\b(?:an?|the|eine[nmrs]?|ein|der|die|das|den|dem|your|our|ihre?[nmr]?)\s+(?=\S)", x)[-1].strip()
    return "" if re.match(r"(?i)(?:you|we|they|du|sie|ihr|wir|siz|sen|biz)\b", x) else x

def _minimums(text):
    """'at least 5 boats', 'ceiling height at least 240 cm', '10 or more employees', 'Mindestfläche 40 qm'. The name is the thing counted; without one nothing is returned. 'More than 50' of things that are counted means 51."""
    out = {k: _number(v) for k, v in re.findall(rf"\b(\w{{1,60}})\s*(?:>=|≥)\s*({NUMBER})", text)}
    find = lambda x: re.finditer(x, text, re.I); value = lambda m: COUNT[m["n"].lower()] if m["n"].lower() in COUNT else _number(m["n"])
    for m in find(rf"(?<!\w)(?:minimum\s+(?P<a>[^\W\d_][\w-]{{0,40}}(?: [^\W\d_][\w-]{{0,40}})?)|mindest(?:anzahl\s+(?P<b>[^\W\d_]\w{{0,40}})|(?!ens\b)(?P<c>[^\W\d_]{{3,40}})))\s*(?::|of|von|=)?\s*{AMOUNT}"):
        name = m["a"] or m["b"] or m["c"].capitalize()
        if name.split()[0].lower() != "of" and not re.search(TERM, name): out.setdefault(re.sub(r"(?i)\s+(?:of|is)$", "", name), value(m))
    hits = [(m, 0) for m in find(rf"(?<!\w){LEAST}\s+{AMOUNT}")] + [(m, 0) for m in find(rf"(?<!\w){AMOUNT}(?:\s+or more\b|\s+oder mehr\b|\s+(?:veya|ve) üzeri\b)")] + [(m, 0) for m in find(rf"(?<![\w+]){AMOUNT}\+(?![\w+])")]
    hits += [(m, 1) for m in find(rf"(?<!\w){OVER}\s+{AMOUNT}")] + [(m, 1) for m in find(r"(?<!\w)(?P<n>\d{1,9})['’]?[dt][ea]n (?:fazla|çok)\b")]
    hits += [(m, 0) for m in find(rf"(?<!\w)from\s+{AMOUNT}(?=\s+[^\W\d_]{{2,40}}\s+(?:upwards?|and (?:up|more))\b)")] + [(m, 0) for m in find(rf"(?<!\w)(?<!from ){AMOUNT}(?=\s+[^\W\d_]{{2,40}}\s+and (?:up|more)\b)")]
    hits += [(m, 0) for m in find(rf"(?<!\w){AMOUNT}(?=\s+(?:Jahre? oder älter|years? (?:or older|of age or older)|yaş (?:ve|veya) üzeri)\b)")] + [(m, 0) for m in find(rf"(?<!\w){AMOUNT}\s+(?:veya|ya da|ve) daha (?:fazla|çok)(?!\w)")]
    hits += [(m, 0) for m in find(rf"(?<!\w)(?P<n>{NUMBER})\s*[^\W\d_]{{1,20}}[dt][ea]n az olma(?:malı|sın)")]
    hits += [(m, 0) for m in find(rf"(?<!\w){AMOUNT}(?=\s*{UNIT}(?:{ACROSS})?\s+(?:or more|oder mehr|veya üzeri|ve üzeri)\b)")]
    for m, more in hits[:200]:  # no honest line names more
        n, rest = value(m), text[m.end():]
        if re.match(rf"\.\d{{1,2}}\.|\.\d{{4}}\b|\.?\s+{MONTH}", rest): continue  # "ab 1. Oktober" is a day
        if x := re.match(SCALE, rest, re.I): n, rest = round(n * (1_000_000 if x["mil"] else 100 if x["hun"] else 1000)), rest[x.end():]
        if re.match(r"\s*(?:%|percent|prozent|yüzde)\s*(?:of|der|des|von|aller)\b|\s+of (?:your|the|our|all)\b|\s*[-–]\s*[^\W_]", rest, re.I): continue  # a share or a range: the person decides
        unit = re.match(rf"\s*{UNIT}(?!\w)", rest, 0); rest = rest[unit.end():] if unit else rest
        flat = unit and re.match(ACROSS, rest, re.I); soft = not unit and re.match(rf"\s+{TIME}(?!\w)", rest)
        noun = lambda x: re.match(rf"\s+(?:of (?P<of>[^\W\d_][\w-]*(?: (?!{SMALL})[^\W\d_][\w-]*)?)|(?:(?:free|available|own|freie[rnsm]?|eigene[rnsm]?|boş)\s+)?(?!{SMALL})(?P<one>[^\W\d_][\w-]*)(?P<two>(?<!s) (?!{SMALL})[a-z]{{3,30}}s\b)?(?P<per>(?: an? (?:day|week|month|year|shift)\b| (?:per|pro|je) [^\W\d_]+)?))", x, re.I)
        far = lambda x: (x["of"] if unit or soft else None) if x["of"] else x["one"] + (x["two"] or "") + x["per"]
        if soft and (x := re.match(r"\s+(?:of\s+)?(?:free\s+|boş\s+)?[^\W\d_][\w-]*", rest[soft.end():], re.I)) and not re.match(rf"\s+(?!of\b){SMALL}", rest[soft.end():], re.I) and (soft[0].strip() in ("saat", "dakika", "gün", "hafta") or x[0].split()[0].lower() == "of"): name = re.sub(r"(?i)^of\s+", "", x[0].strip())
        else: name = (None if flat else (x := noun(rest)) and far(x)) or _measured(text[:m.start()])
        if name and name[0].islower() and (x := re.match(rf"\s+{re.escape(name)}\s+((?:[a-zäöüß]+e[nrs]?\s+)?[A-ZÄÖÜ][\w-]+)", rest)) and re.search(r"e[nrsm]?$", name): name = x[1].split()[-1]  # "drei kaputte Hemden": the noun, not the adjective
        if not name or len(name) > 60 or len(name.split()) > 4 or re.search(TERM, name) or re.search(TERM, text[max(0, m.start() - 40):m.start()].split(".")[-1]): continue
        out.setdefault(name, n + 1 if more and not unit and isinstance(n, int) else n)
    return out

LEAST_HEAD = re.compile(r"(?i)(?:mindestens|wenigstens|at least|minimum|en az|asgari)\b")
MAYBE = re.compile(rf"(?i)(?<!\w)(?:{LEAST[3:-1]}|minimum|mindest\w+|more than|mehr als|from|or more|oder mehr|üzeri|fazla)(?!\w)|[≥+]|>=|\baz olma")

BOUND = re.compile(rf"(?i)(?<!\w)(?:{LEAST[3:-1]}|minimum|mindest\w+|fewer than|less than|weniger als|more than|mehr als|over|above|under|below|über|unter|between|zwischen|from|or (?:more|higher|larger|wider|over)|or older|oder (?:mehr|höher|größer|älter)|upwards|up to|at most|maximum|max\.|höchstens|maximal|bis zu|en fazla|en çok|üzeri|üstü|üstünde|fazla|altında|arası\w*)(?!\w)|[≥≤+]|[<>]=?|\baz olma")
AMOUNTS = re.compile(rf"(?i)\d|\b(?:{'|'.join(sorted((w for w, n in COUNT.items() if n > 1), key=len, reverse=True))}|dozens?|dutzend|düzine|thousand|tausend|bin)\b|\w(?:zig|zehn|hundert|tausend)\b")

def _unclear(text, found):
    """A requirement names more bounds than were read as minimums: 'fleet above 10 vans', 'at most 5 rooms'. Matching cannot check it, so a person has to."""
    x = re.sub(rf"(?i)\b(?:from|ab|bis|until)\s+\d{{1,2}}\.?\s*(?:{MONTH}|\d{{1,2}}\.\d{{2,4}})", " ", text)
    parts = [y for y in re.split(r"[;,]\s|\b(?:and|und|ve)\b", x) if BOUND.search(y) and AMOUNTS.search(y)]
    return len(parts) > len(found) or not parts and not found and bool(BOUND.search(x) and AMOUNTS.search(x))

def _possible(lines, heads, claims=()):
    """Lines that read like a minimum below a heading that was not understood, or below the customers, and requirements that were read only in part. They are shown to the person and never used; until the person has confirmed the list, no company counts as suitable."""
    out, k, cur = [], 0, None; read = {}
    for c in claims:
        if c["section"] == "requirements": read.setdefault(int(re.match(r"L(\d+)", c["id"])[1]), []).append(c["text"])
    for i, x in enumerate(lines, 1):
        while k < len(heads) and heads[k]["line"] <= i: cur, k = heads[k], k + 1
        if i in read:
            if t := next((t for t in read[i] if _unclear(t, _minimums(t))), None): out.append(dict(line=i, heading=cur["heading"] if cur else None, text=t[:200], minimums={}))
        elif (cur is None or cur["section"] in (None, "industries")) and MAYBE.search(x) and (m := _minimums(x)): out.append(dict(line=i, heading=cur["heading"] if cur else None, text=x.strip()[:200], minimums=m))
        if len(out) == 20: break
    return out

TRANSLATING = re.compile(r"\bin übersetzung\b|übersetzung (läuft|folgt|entsteht)|\bwird (gerade |noch |derzeit )?übersetzt|çevir(i|isi) (sürüyor|devam)|çevriliyor|translation (is )?(under ?way|in progress|to follow)|is (still )?translating", re.I)

COMING = re.compile(rf"\b(?:half[- ](?:finished|done|ready)|unfinished|halbfertig|halb fertig|yarım|adding|being added|added (?:soon|later)|to follow|expected|voraussichtlich|erwartet|beta|on request|auf anfrage|auf wunsch|talep üzerine|istek üzerine|as of|from|ab|kommt|folgt|gelecek|eklen\w*|hazırlan\w*)\b", re.I)
WITHOUT = re.compile(r"\b(?:not|no|without|except|nicht|ohne|außer|kein\w*|hariç)\b|n['’]t\b", re.I)

def _languages(text):
    """Languages of today. Text about a later or a missing language is left out; when it is not clear how far a 'not' reaches, it counts for the whole list."""
    low = lambda x: x.replace("İ", "i").lower(); out = []; none = lambda x: any(y.search(x) for y in (LATER, PLANNED, SOFT, NEGATED, TRANSLATING, COMING))
    text = re.sub(r"([^\W\d_]*\s*)\(([^()]*)\)", lambda m: m[1] + "," + m[2] if not none(m[2]) else m[1] if any(y in CODE and len(y) > 3 for y in re.findall(r"[^\W\d_]+", low(m[2]))) else "", text)  # "French (beta)" is no French yet
    for part in re.split(r"(?<=[.!?;])\s+|;|\b(?:but|aber|jedoch|ama|fakat)\b", text):
        items = [x for x in re.split(r"[,&/•]|\band\b|\bund\b|\bor\b|\boder\b|\bve\b|\bveya\b", part) if re.search(r"[^\W\d_]{2}", x)]; missing = False
        if items and re.search(r"\b(?:are|were|sind|werden)\b", items[-1], re.I) and none(items[-1]) or items and re.search(r"(?i)(?:m[ae]z(?:lar|ler)?|m[ıiuü]yor|yok|değil|(?:ekle|çevr|hazırla|sür|geliştir|bekle|planla)\w*yor|\w+[ae]cak|\w+[ae]cek)\W*$", items[-1]) and not re.search(r"(?i)\b(?:var|hazır|mevcut)\b", part): continue
        for x in items:
            missing = missing or bool(WITHOUT.search(x))  # "not available in French, Italian"
            if missing or none(x): continue
            w = low(x).strip(" .:!"); known = [y for y in re.findall(r"[^\W\d_]+", w) if y in CODE and len(y) > 3]
            out += known or ([w] if len(w.split()) <= 3 else [])
    return list(dict.fromkeys(out))

SERVING = re.compile(r"\bwe have been taking (?:bookings|orders) since\b|\b(?:kayıtlar|rezervasyonlar) (?:şu anda |şu an )?açık\b|\banmeldung(?:en)? (?:ist|sind) (?:jetzt |derzeit )?(?:offen|möglich)\b|\benrol?ment is open\b|\byou can (?:book|order|buy|hire)\b(?! (?:an? |the )?(?:\w+ )?(?:call|meeting|demo|talk|visit|appointment|samples?|tour|slot))|\bwe have been (?:selling|delivering)(?: it| this| them| these)? since\b|\b(?:sold|selling) since\b|\bcustomers (?:buy|order|book) it (?:today|now|every)\b|\bwir (?:liefern|verkaufen) (?:seit|bereits)\b|\bwird seit \S+(?: \S+)? verkauft\b|\bfreie termine vergeben wir\b|\bnehmen (?:laufend |jederzeit )?(?:aufträge|bestellungen|buchungen) an\b|\bberi (?:satılıyor|satıyoruz|satışta|hizmet veriyoruz)|\bdüzenli hizmet veriyoruz|\bsipariş alıyoruz", re.I)
UNSURE = re.compile(r"\b(?:from|ab|starting|once|when|as soon as|sobald|wenn|falls|if|would|could|könnte|würde|would like|pre-?order|waiting list|warteliste|vorbestell\w*|friends|freunde\w*|test\w*|20[3-9]\d)\b|\bitibaren\b|\bolursa\b|\bönce sipariş|ön sipariş", re.I)

WHEN = re.compile(rf"\b(?:from|in|by|as of|starting|ab|im|zum|until then)\s+(?:the\s+|early\s+|late\s+|mid\W?\s*|end of\s+|next\s+|nächste\w*\s+|anfang\s+|mitte\s+|ende\s+|\d{{1,2}}\.?\s+)*(?:{MONTH}|spring|summer|autumn|fall\b|winter|frühjahr|frühling|sommer|herbst|20\d\d|\d{{1,2}}\.\d{{1,2}}\.)|\b(?:next|later|this) (?:year|spring|summer|autumn|fall|winter|month|week)|\b(?:end of the year|jahresende|nächste\w* \w+|dieses jahr noch|tomorrow|morgen)\b|\bitibaren\b|\b(?:yazın|kışın|ilkbaharda|sonbaharda|baharda|yıl sonunda|seneye)\b|\b(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)[’']?(?:ta|te|da|de)\b", re.I)
SINCE = re.compile(r"\b(?:since|seit|launched|beri|started|gestartet)\b", re.I)
OTHER = re.compile(r"\b(?:eventually|hope|hopefully|goal|aim|again|soon|bald|old(?:er)?|previous|former|other|stopped|ended|withdrawn|discontinued|no longer|formerly|once|says?|alte[nrs]?|andere[nrs]?|früher\w*|vorgänger\w*|eingestellt|nicht mehr|hoffen|hoffentlich|ziel|wieder|eski|önceki|başka|durdu\w*|bitti|kaldırıldı|artık|hedef\w*|umuyoruz)\b", re.I)
NOT_QUITE = re.compile(r"\b(?:almost|nearly|quite|getting|will|shall|pre-?orders?|pre-?sale|waiting ?list|web ?site|landing ?page|home ?page|q[1-4]|fast|beinahe|warteliste|vorbestell\w*|webseite|internetseite|after|nach|sobald|once|when|wenn|falls|if|olacak\w*|neredeyse|bekleme listesi|olunca|sonra|site(?:miz|si)?)\b", re.I)
GONE = re.compile(r"\b(?:stopped|stop selling|clos(?:e|ed|ing)|shut(?:ting)? down|discontinued|withdrawn|sold out|no longer|ended|bankrupt|eingestellt|geschlossen|schließen|ausverkauft|nicht mehr|kapan\w*|kapat\w*|durdur\w*|tükendi)\b|\b(?:not|n['’]t|nicht|never)\b[^.!?;]{0,30}\b(?:available|ready|live|on sale|for sale|order|buy|verfügbar|lieferbar|erhältlich|fertig|im verkauf|bestell\w*)\b|\bstill being (?:built|developed|made)\b", re.I)
def _today(x):
    """No other day, no other product, no doubt: the sentence is about this product today."""
    return not any(y.search(x) for y in (OTHER, NOT_QUITE, NEGATED, SOFT)) and (bool(SINCE.search(x)) or not any(y.search(x) for y in (WHEN, LATER, PLANNED)))

def _maturity(claims, text):
    """The lowest stage named counts. 'ready' needs a status section; without one only a lower stage is taken from the text."""
    status = " ".join(c["text"].lower() for c in claims if c["section"] == "status" and c["status"] != "not_available")
    st = re.sub(r"(not|isn't)( yet)? (available|ready|live|open|on sale|for sale|bookable)|\bno[a-z ]{0,20} (sale|production)\b|noch (nicht|kein\w*) (verfügbar|live|fertig|lieferbar|erhältlich|buchbar|im verkauf|verkauf)|(hazır|canlı|açık|satışta) değil|henüz satışta\w* (değil|yok)", " ", status)
    for m, p in (("idea", r"\bidea\b|\bplanned|not built|built nothing|on paper|(?:only|just) in (?:my|our|a|the) (?:head|notebook|drawings?)|nothing (?:has been |is |was )?(?:built|made)|(?:gebaut|fertig) ist (?:davon |noch )*nichts|(?:davon |noch )*nichts (?:davon )?(?:gebaut|gebaut worden)|ortada (?:henüz )?(?:bir şey|ürün) yok|nobody has (?:played|used|tried|tested|seen) it|only a sketch|auf dem papier|nur als (?:skizze|zeichnung)|kağıt üzerinde|kâğıt üzerinde|konzept|\bidee|fikir|planlan|sadece çizim"), ("prototype", r"prototyp|prototip|\bdemo\b|\bbeta\b|\bpilot|\bsamples?\b|hand-?built|handgebaut|\b(?:hand|vor|erst|funktions)?muster\b|kleinserie|deneme|numune|\btest(?:version|phase|betrieb|lauf)\b|\btrial (?:version|run|phase)\b|\bbeing (?:tried|tested)\b|\bin erprobung\b|test aşamasında|test sürümü"),
                 ("ready", r"\bready|\blive\b|\bavailable|on sale|in stock|book now|bookable|\blaunched|verfügbar|im verkauf|im einsatz|lieferbar|erhältlich|buchbar|auf lager|hazır|canlı|satışta|seri üretimde|stoktan")):
        if m != "ready":
            if re.search(p, st): return m
        elif not GONE.search(status) and any(re.search(p, x) and _today(x) for x in re.split(r"(?<=[.!?;])(?<!\b\d\.)(?<!\b\d\d\.)\s+", st)): return m
    for x in re.split(r"(?<=[.!?;])(?<!\b\d\.)(?<!\b\d\d\.)\s+", status):  # a whole sentence that says that customers are served today; one doubt in it is enough to leave it out
        if not GONE.search(status) and SERVING.search(x) and _today(x) and not any(y.search(x) for y in (LATER, PLANNED, SOFT, NEGATED, UNSURE)): return "ready"
    if status: return "unknown"
    t = text.lower(); return "idea" if re.search(r"(only|just|still) an idea|(nur|noch) eine idee|sadece bir fikir|henüz fikir", t) else "prototype" if re.search(r"(is|only|still) a prototype|(nur|noch) ein prototyp|henüz prototip", t) else "unknown"

def _footnotes(lines):
    """Replace a footnote sign at the end of a line by its proof, when the note names a test or measurement. The note itself is no claim."""
    notes = {next(filter(None, m.groups()[:3])): (i, m[4]) for i, x in enumerate(lines) if (m := NOTE.match(x.strip()))}; used = set()
    for i, x in enumerate(lines):
        if (m := FOOTNOTE.search(x.rstrip()[-12:])) and (k := next(filter(None, m.groups()))) in notes and notes[k][0] != i:
            used.add(notes[k][0]); t = notes[k][1].strip(); lines[i] = x.rstrip()[:m.start() - len(m.string)].rstrip() + (f" [evidence: {re.sub(chr(91) + '()' + chr(92) + '[' + chr(92) + ']]', '', t)}]" if NOTE_PROOF.match(t) else "")
    return ["" if i in used else x for i, x in enumerate(lines)]

def _number(s):
    if re.fullmatch(r"\d{1,3}(?:[.,'’ \u00a0]\d{3})+", s): return int(re.sub(r"\D", "", s))
    v = float(s.replace(",", ".")); return int(v) if v == int(v) else v

def parse(text, label, assign=None, placed=None):
    """Claim status: supported (has a proof mark), stated_only, or not_available (planned or negated without proof).
    placed: {"line.number": [section, text]} for lines that no rule could place. It only adds, and it decides nothing about proof or plans."""
    if len(text) > 200_000: return dict(error="document too large")
    lines = re.sub(r"<!--.*?(-->|\Z)", lambda m: "\n" * m[0].count("\n"), redact(text), flags=re.S)
    lines = re.sub(r"[\x00-\x08\x0e-\x1f\x7f]", " ", lines).split("\n")
    if long := next((n for n, x in enumerate(lines, 1) if len(x) > 5000), None): return dict(error=f"line {long} is longer than 5000 characters")
    lines = _footnotes(lines); claims, ids, heads, path, langs = [], {}, [], [], []; unread, seen, placed = [], {}, placed or {}
    for n, sec, v, cell, later in _blocks(lines, heads, assign or {}, path):
        ev = EVID.search(v); mark = next(x for x in ev.groups() if x is not None).strip() if ev else ""; proof = bool(ev) and "[REDACTED]" not in v and not PENDING.match(mark) and not OPEN.search(mark) and not FAILED.search(mark); t = EVID.sub("", cell or v).strip(); t = re.sub(r"\s+([.,;])", r"\1", re.sub(r"\s{2,}", " ", t)).rstrip("." if ev else "")
        if not re.search(r"\w", t) or (EMPTY.fullmatch(t) and sec): continue
        by = None
        if sec is None:
            seen[n] = seen.get(n, 0) + 1; key = f"{n}.{seen[n]}"; own, by = placed.get(key), "placed"; sec = own[0] if own and own[1] == t else None  # the text is compared too: a later version of these rules may count the lines differently
            if sec is None: unread.append(dict(id=key, line=n, text=t, under=" > ".join(path), later=bool(later), proof=mark or None)); continue
            if EMPTY.fullmatch(t): continue
        if sec == "languages" and not later: langs += [x for x in _languages(EVID.sub("", v)) if x not in langs]
        off = sec in ("features", "benefits", "languages", "scope") and (later or PLANNED.search(EVID.sub("", v)) or LATER.search(EVID.sub("", v)) or SOFT.search(EVID.sub("", v)) or (NEGATED.search(EVID.sub("", v)) and not proof))
        ids[n] = ids.get(n, 0) + 1
        claims.append(dict(id=f"L{n}" + (f".{ids[n]}" if ids[n] > 1 else ""), section=sec, text=t, locator=f"{label}#L{n}", status="not_available" if off else "supported" if proof else "stated_only", evidence=mark if proof else None, under=" > ".join(path)) | (dict(by=by, key=key) if by else {}))
    get = lambda s: [c for c in claims if c["section"] == s and c["status"] != "not_available"]
    lists = lambda s: [w for c in get(s) for x in c["text"].split(",") if (w := x.strip(" .").lower())]
    own = {f"L{h['line']}": h["heading"] for h in heads}; maturity = _maturity(claims, "\n".join(lines)); req = {k: v for c in get("requirements") for k, v in _minimums(("mindestens " if LEAST_HEAD.match(own.get(c["id"].split(".")[0]) or c["under"].split(" > ")[-1]) and not _minimums(c["text"]) else "") + c["text"]).items()}
    return dict(maturity=maturity, claims=claims, languages=langs, industries=lists("industries"), minimums=req, signals=lists("signals"),
                price=[c["text"] for c in get("price")], unknown=[s for s in SECTIONS if not any(c["section"] == s for c in claims)], provider="rules", conflicts=[], written_in=written_in(" ".join(c["text"] for c in claims)), headings=heads, unread=unread, possible_minimums=_possible(lines, heads, claims), possible_proofs=[dict(line=int(re.match(r"L(\d+)", c["id"])[1]), text=c["text"]) for c in claims if c["section"] in ("features", "benefits") and c["status"] == "stated_only" and INNER.search(c["text"]) and re.search(FIXED + r"|\d", c["text"], re.I)][:20], ignored_headings=[h for h in heads if h["certain"] and not h["section"] and h["line"] > 1])  # the user sees which parts were not read

STATED = ("maturity", "languages", "industries", "minimums")
READING = threading.Lock()  # one document at a time: reading uses the whole processor, and a stop needs a share of it
@functools.lru_cache(maxsize=64)
def _read(text, label, heads, placed):
    with READING: return pickle.dumps(parse(text, label, json.loads(heads), json.loads(placed)))
def load(v):
    """Passport of a stored product version."""
    p = pickle.loads(_read(v["source_text"], v["source_label"], json.dumps(v["heading_map"]), json.dumps(v.get("placed") or {})))  # a fresh copy for each caller
    if "error" in p: raise CmeError("invalid_schema", p["error"])
    s = {k: x for k, x in (v.get("stated") or {}).items() if k in STATED}  # a person's word on facts about the product; never on proof
    p |= s | dict(stated=sorted(s), read={k: p[k] for k in STATED})
    if "minimums" in s: p["possible_minimums"] = []
    return p

def readiness(p):
    if p["maturity"] in ("idea", "unknown"):
        return "research_only"
    if not any(c["section"] == "scope" for c in p["claims"]):
        return "research_need"
    if not any(c["section"] == "benefits" and c["status"] == "supported" for c in p["claims"]):
        return "verify_benefit"
    return "ready"
