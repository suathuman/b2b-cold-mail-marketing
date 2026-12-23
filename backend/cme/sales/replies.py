"""Reply handling. Text is untrusted data: it can stop contact but can never grant a permission."""
import re, unicodedata
from datetime import timedelta
from email.message import Message
from email.utils import parseaddr
from ..core import budget, events
from ..db import EFFECT_LOCK
from ..errors import CmeError
from ..guardian.policy import address_hash, suppress
from .away import back_on
"""Two safe outcomes for a refusal: a short, clear one suppresses the address for good; anything doubtful goes to a
person and holds the contact meanwhile. So a missed phrase costs a delay, never another message."""
MAIL = r"(e-?mails?|mails?|e-?posta\w*|messages?|newsletters?|nachrichten|werbung|mesaj\w*|reklam\w*|courriels?|ads|anything)"
IMP = r"(?<!\bwe )(?<!\bi )(?<!\bthey )(?<!\byou )(do not|don't|dont|never|stop|quit)( ever)?"
OPT_OUT = "|".join([
 r"unsubscribe( me| us)?\b", r"opt(ing)?[- ]?(me |us )?out\b", r"^stop$", r"(leave|let) (me|us) alone",
 r"(remove|delete|erase|take) (me|us|\S+@\S+|(all )?(my|our|this) (\w+[ -]?)?(data|details|e-?mail|address|contact|information)( address)?)( (from|off)( of)? (your|the|this|all|any)( \w+)? (lists?|database|mailings?|system))?", r"(be|get) (removed|taken) (from|off)( of)? (your|the|this) (\w+ )?(list|database)",
 rf"{IMP} (contact|e-?mail|writ|messag|mail|spam)\w*( to)?( me| us| here| again| any ?more)*", rf"{IMP} call\w*( me| us)? (again|any ?more)", rf"{IMP} send(ing)?( me| us)?( any| more| these| this| further| your| such)* {MAIL}", rf"(no more|no further) {MAIL}", rf"stop( the| these| your| this)* {MAIL}",
 rf"(no longer|do not|don't|not) (wish|want|like) to (receive|get|hear|be contacted)( any| these| this| your| from you| more| further| {MAIL})*",
 r"(mich |uns )?(abmelden|austragen)", r"\w* ?abbestellen", r"(entfernen|löschen|streichen|nehmen) sie (bitte )?(mich|uns|(meine|unsere)\w* [\w-]+)( (aus|von) (ihrem|ihrer|der|dem) [\w-]+)?", r"hören sie (bitte )?auf,? (mir|uns|mich) (zu|weiter zu) \w+", r"(widerspreche|widersprechen) .*(daten|werbung|nutzung|verarbeitung|verwendung).*",
 r"(schreiben|kontaktieren|mailen) sie (mir|mich|uns) (bitte )?(nicht|nie|keine)( mehr| wieder| weiteren?)*", rf"keine (weiteren )?{MAIL}( mehr)?( (erhalten|bekommen|zusenden|schicken))?",
 r"listen?\w*[dt][ae]n (beni |bizi )?(çıkar|sil)(ın|in|ınız|iniz|ır|er|ilmek|ılmak)?\b", r"liste\w*[dt][ae]n (çıkmak|ayrılmak)( istiyor\w*)?", rf"{MAIL} (gönder|at|yaz)m[ae]y[ıi]n(ız|iz)?", r"(gönder|at|yaz|ara)m[ae]y[ıi] (bırak|kes)\w*", r"(ulaş|yaz|gönder)m[ae]y[ıi]n(ız|iz)?\b", r"(artık|bir daha) (beni |bizi )?aramay[ıi]n(ız|iz)?\b", rf"{MAIL} (almak )?istemiyor\w*", r"verilerimi sil(in|iniz)?\b",
 r"(me |nous )?désinscri\w*([- ](moi|nous))?", r"(me |nous )?désabonn\w*([- ](moi|nous))?", rf"ne (souhait|veu|désir)\w* (plus|pas) (recevoir|être contacté\w*)( de| d'| vos| ces| {MAIL}|e-?mails?)*", r"(arrête[zr]?|cesse[zr]?) de (m'|me |nous )\s?\w+( des| vos| ces| d')*( ?e-?mails?| mails?| messages?)?", r"(me |nous )?retire[zr]([- ](moi|nous))? de (votre|la|vos) listes?", r"ne (m'|me |nous )\s?(envoye|écrive|contacte|sollicite|relance)\w* (plus|pas)( d'| de)?( ?e-?mails?| mails?| messages?)?", r"supprime[zr] (mes|mon|nos|notre) [\w-]+"])
NEGATIVE = "|".join([r"(not|no longer|isn't|aren't) interested", r"no interest(?! (charge|rate))", r"no,? thank(s| you)", r"kein(erlei)? interesse", r"nicht interessiert", r"kein(en)? bedarf", r"ilgilenmiyor\w*", r"^((teşekkür\w*|ederi[mz]|sağ ?ol\w*)[ ,.]*)*(hayır,? (teşekkür|sağ ?ol)\w*|gerek yok|almayalım)([ ,.]*(teşekkür\w*|ederi[mz]|sağ ?ol\w*))*$", r"(pas|plus) (du tout )?intéressée?s?", r"non,? merci", r"(aucun|pas d') ?intérêt"])
COMPLAINT = "|".join([r"(this|it|that|your e-?mails?) (is|are) (just |pure )?spam", r"report(ed|ing)? you\b", r"(take|taking|start|starting) legal action", r"(my|our) lawyer will", r"(want|need|demand|request)\w* (a |my |the )?(full )?(refund|money back)(?! (module|policy|feature|process|function|workflow))", r"give me my money back", r"\bspamm(er|ing)", r"file a complaint", r"i (want to |will |wish to )?complain\b", r"(violates?|violation of|breach of) .{0,30}(gdpr|dsgvo|kvkk)",
 r"belästigung", r"rechtliche schritte", r"(mein|unser)\w* anwalt wird", r"das ist spam", r"(fordere|verlange) .{0,30}(rückerstattung|geld zurück)", r"(ich|wir) (will|wollen|möchte|möchten) (mein|unser) geld zurück", r"(param\w*|iade) (geri )?istiyor", r"şik[aâ]yet (ed|et)", r"avukatım", r"bu (bir )?spam", r"je (veux|demande|exige) .{0,20}remboursement", r"porter plainte", r"c'est du spam"])
SUSPECT = (r"unsubscri|\bopt|remov|delet|eras|\bstop|\bspam|refund|money back|gdpr|dsgvo|kvkk|rgpd|lawyer|legal|complain|\bnever\b|\bno longer|\bnot\b(?! (now|sure|yet))|n't\b|\bdont\b|no interest|no thank|no more|leave (me|us)|"
 r"abmeld|austrag|abbestell|verteiler|entfern|lösch|streich|widerspr|\bnicht\b|\bkein|beschwer|anwalt|datenschutz|aufhör|hören sie auf|belästig|geld zurück|rückerstatt|genug|"
 r"listeden|listeniz|çıkar|çıkmak|\bsil|bırak|kesin|m[ae]y[ıi]n|istemi|gerek yok|şik[aâ]yet|\biade|avukat|ilgilenmi|rahatsız|yeter|"
 r"désinscri|désabonn|retire|arrêt|\bcess|supprim|\bne\b|\bn'|\bpas\b|\bplus\b|réclam|plainte|avocat|remboursement|\bnon\b|harcèl")
CONTRAST = r"\b(but|however|instead|except|unless|although|aber|sondern|jedoch|außer|ama|fakat|yerine|hariç|mais|sauf|plutôt)\b"
REQUEST = r"^((hi|hello|hallo|merhaba|bonjour|please|bitte|lütfen)[ ,]*)*((can|could|would|will) you|(können|könnten|würden) sie|pouvez[- ]vous|pourriez[- ]vous)|m[ıi]s[ıi]n[ıi]z\?*$"
FILL = set("""please kindly thanks thank you hi hello dear from your the this list lists mailing database again anymore any more all me us these such now immediately asap future in of to we i would like want regards team and at once i'd we'd can could will am are is currently right moment time for our company sorry just also a an stop
 bitte danke sie mich uns aus ihrem ihrer verteiler liste sofort mir an hallo guten tag vielen dank mehr ich wir möchte möchten können könnten würden umgehend hiermit leider zurzeit derzeit von ihnen haben habe
 lütfen beni bizi bana bize teşekkürler teşekkür ederim ederiz artık bir daha mail e-posta merhaba mısınız misiniz istiyorum istiyoruz hemen
 merci de votre vos la nous vous plaît s'il svp bonjour je moi pouvez pourriez cordialement suis sommes""".split())
RULES = [
 ("not_now", r"not now|next (quarter|year)|later this|nächstes (jahr|quartal)|später|şu an değil|daha sonra|plus tard"),
 ("meeting", r"\b(demo|meeting|call|termin|gespräch|toplantı|görüşme|rendez-vous)\b"),
 ("pricing", r"\b(price|pricing|cost|quote|preis\w*|kosten|angebot|fiyat\w*|teklif|prix|tarif)\b"),
 ("technical", r"\b(api|integrat\w+|sso|security|on-?premise|schnittstelle|sicherheit|entegrasyon\w*|güvenlik)\b"),
 ("positive", r"\b(interested|sounds good|tell me more|interessiert|klingt gut|ilgileniyor\w*|intéressée?s?)\b")]
ACTION = dict(opt_out="suppressed", complaint="support", negative="sales_closed", not_now="hold", meeting="meeting_draft", pricing="offer_draft", technical="expert_review", positive="reply_draft", auto_reply="hold_not_positive", bounce="address_invalid", bounce_temporary="review", delivery_notice="noted", ambiguous="review")
HEADER = re.compile(r"\s*\*?(from|sent|to|cc|subject|date|von|gesendet|an|betreff|datum|kimden|gönderildi|kime|konu|tarih|de|envoyé|à|objet)\s*:\*?\s", re.I)
ATTRIBUTION = re.compile(r"\s*(\*?(from|von|kimden|de)\s*:\*?\s.+|on .+ wrote:|am .+ schrieb.*:|le .+ écrit\s*:|.+ yazdı:|-{2,}\s*(original|ursprüngliche).*)", re.I)
AUTO = r"out of (the )?office|automatic reply|automatische antwort|abwesen|ofis dışında|otomatik yanıt|absence du bureau|réponse automatique"
BACK = r"\b(was|were|been|had been|just back|war|waren|gewesen|étais|j'ai été)\b|ofis dışındayd"  # somebody who was away is here again and answers
NOTICE = r"^(automatic reply|automatische antwort|otomatik yanıt|réponse automatique|absence du bureau|abwesenheitsnotiz|out of (the )?office|ofis dışındayım)\b\W*($|[:.!-])|^(i am|i'm|i will be|we are|ich bin|wir sind|je suis|ben )\b.{0,60}(out of (the )?office|abwesend|absence du bureau)|^(şu ?an(da)?|bugün|ben)?\b.{0,40}ofis dışındayım"  # the sentence itself says that the writer is away
ANSWERS = ("ambiguous", *(k for k, _ in RULES))  # classes of a real answer that hold the person
MACHINE = ("bounce", "bounce_temporary", "delivery_notice", "auto_reply")  # written by a mail system, no answer of a person
STATUS = r"(?<![\d.])[245]\.[0-7]\.\d{1,3}(?!\d|\.\d)"  # a full stop after the code ends a sentence; a further number makes it an address or a version

USUAL = r"(you )?do not need to (resend|send|do)|(has|have|was|could|can|is) ?not (yet )?(been |be )?(delivered|reached)|no action is (needed|required)"
def _wish(text):
    ts = [re.sub(USUAL, " ", x) for x in (norm(text), norm(text, True))]; return any(re.search(p, t) for p in (SUSPECT, OPT_OUT, COMPLAINT, NEGATIVE) for t in ts)

FAILURE = r"(?i)\bfail|undeliver|unzustellbar|unknown|no such|not (be )?(found|delivered)|reject"
REPORTED = r"(?im)^\s*(?:original-rcpt-to|original-recipient|removal-recipient)\s*:\s*(?:rfc822\s*;)?\s*(\S+@\S+)"
def report_kind(h):
    """delivery-status, feedback-report, failed-recipients or None, from lower-case header names."""
    m = Message(); m["content-type"] = h.get("content-type", "text/plain"); kind = str(m.get_param("report-type")).lower() if m.get_content_type() == "multipart/report" else None
    return kind if kind in ("delivery-status", "feedback-report") else "failed-recipients" if "x-failed-recipients" in h else None

def report(text, kind):
    """A mail system's own report. A receipt or a delay is no failure; only a full mailbox or a time-out is a temporary one."""
    if kind == "feedback-report":
        f = re.search(r"(?im)^\s*feedback-type:\s*([\w-]+)", text); return "complaint" if not f or f[1].lower() in ("abuse", "fraud", "virus") else "ambiguous"
    did, codes = {x.lower() for x in re.findall(r"(?im)^\s*action:\s*(\w+)", text)}, set(re.findall(STATUS, text))
    ok = did & {"delivered", "relayed", "expanded", "delayed"} or re.search(r"(?im)^\s*status:\s*2\.", text) and not re.search(FAILURE, text)
    if kind == "delivery-status" and "failed" not in did and not any(x[0] == "5" for x in codes) and not re.search(r"(?im)(^\s*|smtp;\s*|said:\s*|error:?\s*|<<<\s*|replied:?\s*)5[0-5]\d(\s*$|[ -](?!\s*(bytes|octets|kb|ms|messages|of)\b)\D)", text) and ok: return "ambiguous" if _wish(text) else "delivery_notice"  # the only class that holds nobody, so a doubt goes to a person
    bad = {x for x in codes if x[0] != "2"}
    return "bounce_temporary" if bad and all(re.match(r"4\.[0-6]\.", x) or x == "5.2.2" for x in bad) and blame(bad, text) == (None, False) else "bounce"

def norm(t, turkish=False):
    """One spelling for quotes, invisible characters and spaces. Capital I is i or, read as Turkish, ı: both are tried."""
    t = unicodedata.normalize("NFKC", t).replace("İ", "i")
    t = "".join(ch for ch in (t.replace("I", "ı") if turkish else t) if unicodedata.category(ch) != "Cf")
    return re.sub(r"[^\S\n]+", " ", re.sub("[’‘`´]", "'", t).lower()).strip()

def own_words(text, sent=""):
    """(what the person wrote, lines below the quote mark whose author is not certain)."""
    own, below, quoted = [], [], False
    flat, lines = " ".join(norm(sent).split()), {norm(x) for x in sent.splitlines()}
    for l in text.splitlines():
        if ATTRIBUTION.match(l): quoted = True; continue
        if l.lstrip().startswith(">") or (quoted and HEADER.match(l)): continue
        n = norm(l)
        if quoted and n and (n in lines or (len(n.split()) >= 3 and n in flat)): continue  # our own words
        (below if quoted and not sent else own).append(l)
    return "\n".join(own), "\n".join(below)

def _units(t):
    """Sentences, and lines that stand alone. A line in the middle of a wrapped sentence proves nothing."""
    ls = [l.strip() for l in t.split("\n")]; out = re.split(r"(?<=[.!?])\s+", " ".join(t.split()))
    for i, l in enumerate(ls):
        before, after = ls[i - 1] if i else "", ls[i + 1] if i + 1 < len(ls) else ""
        if (not before or before[-1] in ".!?:,") and (not after or l[-1:] in (".", "!", "?") or not after[0].islower()): out.append(l)
    return {n for u in out for tr in (False, True) if (n := norm(u, tr).strip(" ,;:-"))}

def _clear(u, pattern, short=True):
    if re.search(CONTRAST, u) or ("?" in u and not re.search(REQUEST, u)): return False
    m = re.search(pattern, u.rstrip(".!? "))
    if not m or not short: return bool(m)
    for part in re.sub(pattern, " \x00 ", u.rstrip(".!? ")).split(","):  # after a comma there is often a second wish: "don't write, call me"
        left = [w for w in (x.strip(".-'") for x in re.findall(r"[\w'@.-]*\w[\w'@.-]*", part)) if w not in FILL]
        if {"not", "nicht", "don't", "never", "pas", "değil", "no"} & set(left): return False  # "bitte nicht abmelden"
        if len(left) > (1 if "\x00" in part else 0): return False
    return True

def by_machine(h):
    """The headers (lower-case names) say that a machine wrote this."""
    return bool(h.get("auto-submitted", "no").lower() != "no" or {"x-autoreply", "x-autorespond"} & set(h) or h.get("precedence", "").lower() == "auto_reply")

def _about_absence(h):
    """The subject uses words of an absence notice. A notice, or a person who writes about exactly that: "Out of office software"."""
    s = norm(h.get("subject", "")); return bool(re.search(AUTO, s)) and not re.match(r"(re|aw|fw|fwd|wg|ynt)\s*:", s)

def classify(text, headers=None, sent=""):
    h = {k.lower(): v for k, v in (headers or {}).items()}
    kind = report_kind(h)
    own, below = own_words(re.sub(r"(\w{200})\w+", r"\1", text), sent)  # no real word is longer, and the time grows with its square
    if kind: return report(own[:50_000], kind)
    both = [norm(own), norm(own, True)]; units = _units(own)
    if any(_clear(part.strip(" ,;:-"), OPT_OUT) for u in units if "?" not in u and re.search(CONTRAST, u) for part in re.split(CONTRAST, u) if part): return "opt_out"  # "interested, but remove me"
    for name, pat, short in (("opt_out", OPT_OUT, True), ("complaint", COMPLAINT, False), ("negative", NEGATIVE, True)):
        if any(_clear(u, pat, short) for u in units): return name  # counts even inside an automatic reply
    seen = lambda p, ts: any(re.search(p, t) for t in ts)
    if seen(SUSPECT, both) or seen(OPT_OUT, _units(below)): return "ambiguous"
    if by_machine(h): return "auto_reply"
    if _about_absence(h): return "auto_reply" if re.search(NOTICE, norm(h["subject"])) and "?" not in own + h["subject"] else "ambiguous"  # in doubt a person looks, colleagues wait, and it does not count as an answer
    if seen(AUTO, both): return "auto_reply" if any(re.search(NOTICE, u) for u in units) and "?" not in own and not seen(BACK, both) and not any(seen(p, both) for _, p in RULES) else "ambiguous"  # without a machine's mark a sentence about an absence can stand in a real answer
    return next((k for k, p in RULES if seen(p, both)), "ambiguous")

NO_SUCH_ADDRESS = {"5.1.1", "5.1.2", "5.1.3", "5.1.6", "5.1.10"}
SENDER_FAULT = {"5.1.7", "5.1.8", "5.1.90"}
# The recipient is a group, mailbox, public folder or mail user that takes mail from its own organisation or its own list only. Nothing about the sender's domain.
# Read on 23 December 2026 in Microsoft's list "Email non-delivery reports and SMTP errors in Exchange Online" (page updated 25 August 2026). Only these exact codes; never by the words of a report.
RECIPIENT_RULE = {"5.7.12", "5.7.124", "5.7.13", "5.7.133", "5.7.134", "5.7.135", "5.7.136"}

def blame(codes, text):
    """(what the sender was refused for, whether the address is wrong) of an undeliverable message. A full mailbox, a time-out or a routing fault is neither: a person looks.
    Codes from Microsoft's list of non-delivery reports and RFC 3463. Without any code the address counts as wrong, so nothing goes there again."""
    if not codes or codes & NO_SUCH_ADDRESS: return None, True
    if x := sorted(codes & SENDER_FAULT): return x[0].replace(".", "_"), False
    # The exception needs the whole report to agree: any other 5.7 number anywhere in it, also in quoted lines or in a form the strict pattern does not take for a code, and the domain stops as before.
    if (policy := {x for x in codes if x.startswith("5.7.")}) and policy <= RECIPIENT_RULE and set(re.findall(r"(?<!\d)5\.7\.\d+", text[:50_000])) <= RECIPIENT_RULE: return sorted(policy)[0].replace(".", "_"), False  # the mailbox still waits for a person, the domain does not
    if policy: return "5_7", False
    if "5.2.2" in codes and re.search(r"(?i)(submission|sending|sender).{0,20}(quota|limit)", text[:50_000]): return "5_2_2", False  # elsewhere 5.2.2 is a full mailbox
    return None, False

def handle(c, ws, ev):
    """ev: id, from, text, headers, message_id (thread reference), attachments. Runs in one transaction."""
    sent = c.execute("SELECT body FROM messages WHERE id=%s", (ev.get("message_id"),)).fetchone()
    cls = classify(ev["text"], ev.get("headers"), sent["body"] if sent else "")  # before the lock, because a long text takes time
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))  # first lock of the transaction, as everywhere
    if not events.once(c, ws, "reply", ev["id"]): return dict(action="duplicate")
    h = address_hash(parseaddr(ev["from"])[1] or ev["from"])
    m = c.execute("SELECT m.id, m.body, m.contact_id, c.address_hash FROM messages m JOIN contacts c ON c.id=m.contact_id WHERE m.id=%s", (ev.get("message_id"),)).fetchone()
    codes = lambda t: {x for x in re.findall(STATUS, t) if x[0] != "2"}; said = codes(own_words(ev["text"][:50_000], m["body"] if m else "")[0]) - codes(m["body"] if m else "")  # not what our own quoted text says
    refused, wrong = blame(said, ev["text"]) if cls == "bounce" else (None, False)
    if cls == "bounce" and m and re.search(r"(?<![\d.])[45]\.[0-7]\.\d{1,3}(?![\d.])", ev["text"]) and not said: wrong = False  # the only code stood in our own quoted text
    action, people = ACTION[cls], {h, m["address_hash"]} if m else {h}
    named = {address_hash(x.strip("<>,;")) for x in re.findall(REPORTED, ev["text"][:50_000])[:20]} if cls == "complaint" and report_kind({k.lower(): v for k, v in (ev.get("headers") or {}).items()}) == "feedback-report" else set()  # the report comes from the mail provider, the person stands inside
    people |= named
    if cls in ("opt_out", "negative", "complaint"):  # honoured for the writer and for the person we wrote to
        for x in sorted(people): suppress(c, ws, x, cls)
        if not m and not c.execute("SELECT 1 FROM contacts WHERE address_hash=ANY(%s)", (list(people),)).fetchone(): action = "review"  # nobody we know: a person has to find out whom to stop
    elif cls == "bounce":  # comes from the mail system, so only the thread names the address
        if m and wrong: c.execute("UPDATE contacts SET address_status='invalid' WHERE id=%s", (m["contact_id"],))
        else: action = "review"
    elif cls not in ("bounce_temporary", "delivery_notice") and (not m or m["address_hash"] != h): action = "review"
    low = {k.lower(): v for k, v in (ev.get("headers") or {}).items()}; unclear = cls == "ambiguous" and (by_machine(low) or _about_absence(low))  # a machine wrote it and the rules do not understand it: held, but no answer of a person
    if cls not in ("opt_out", "negative", "complaint", "delivery_notice"):  # an absence notice can hide a refusal too: nothing further goes out unseen
        c.execute("UPDATE contacts SET needs_person=CASE WHEN needs_person LIKE 'data_conflict%%' THEN 'data_conflict+' ELSE '' END||%s WHERE address_hash=ANY(%s) AND NOT (%s AND needs_person IS NOT NULL AND substring(needs_person from '[^+]*$')=ANY(%s))", (("machine_notice" if by_machine(low) else "unclear_notice") if unclear else cls, list(people), unclear or cls in MACHINE, [*ANSWERS, "unclear_notice"]))
        budget.cancel_operations(c, "REPLY_RECEIVED", "message_id IN (SELECT m.id FROM messages m JOIN contacts k ON k.id=m.contact_id WHERE k.address_hash=ANY(%s))", (list(people),))
    away = back_on(f"{low.get('subject', '')}\n\n{own_words(ev['text'][:50_000], m['body'] if m else '')[0]}", c.execute("SELECT current_date d").fetchone()["d"]) if cls == "auto_reply" or unclear else None
    if cls not in ("delivery_notice", "bounce", "bounce_temporary"): c.execute("UPDATE contacts SET back_on=%s WHERE address_hash=%s", (away, h))  # an answer of the person ends an older proposal
    c.execute("INSERT INTO replies(workspace_id,provider_event_id,message_id,class,action,counts_as_reply,received_at) VALUES (%s,%s,%s,%s,%s,%s,clock_timestamp())", (ws, ev["id"], m and m["id"], cls, action, cls not in MACHINE and not unclear))
    from ..guardian import company, senders
    for x in sorted(named) or [h]: senders.after_reply(c, ws, m and m["id"], x, cls, refused)
    company.after_reply(c, ws, m and m["id"], people, cls)
    events.audit(c, ws, "replies", "reply." + cls, action, ref=ev["id"])
    return dict(action=action, cls=cls, attachments="isolated_not_opened" if ev.get("attachments") else None)

def wait(c, ws, contact_id, until):
    """A person decides from which day this contact may be written to again; None ends the wait. It only ever holds back: every other rule stays."""
    today = c.execute("SELECT current_date d").fetchone()["d"]
    if until and not today < until <= today + timedelta(days=365): raise CmeError("invalid_schema", "a day within the next year")
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    if not c.execute("UPDATE contacts SET not_before=%s WHERE id=%s", (until, contact_id)).rowcount: raise CmeError("not_found", "contact")
    events.audit(c, ws, "user", "contact.wait", "allow", [str(until) if until else "ended"], contact_id)

def release(c, ws, contact_id, country=None, recipient_type=None, written_by=None, not_before=None):
    """A person has read the answer, or has settled contradicting contact data, and allows further messages.
    written_by "machine": nobody of flesh answered, so the limit of messages goes on counting. "person": somebody did, although it looked like a notice. None: as the rules saw it."""
    c.execute("SELECT pg_advisory_xact_lock(%s)", (EFFECT_LOCK,))
    k = c.execute("SELECT * FROM contacts WHERE id=%s", (contact_id,)).fetchone()
    if not k or not k["needs_person"]: raise CmeError("conflict", "contact is not held")
    if k["needs_person"].startswith("data_conflict") and not (country and recipient_type): raise CmeError("invalid_schema", "the correct country and type are needed")
    mark = k["needs_person"].split("+")[-1]; answered = mark in ANSWERS if written_by is None else written_by == "person"
    if written_by:
        if answered and mark in (*MACHINE, "machine_notice"): raise CmeError("conflict", "a mail system wrote this")  # its headers or its form say so, and a click must not lift the limit
        if mark not in (*ANSWERS, *MACHINE, "unclear_notice", "machine_notice"): raise CmeError("conflict", "nobody answered")
        since = "id=(SELECT r.id FROM replies r JOIN messages m ON m.id=r.message_id WHERE m.contact_id=%(k)s AND r.received_at>coalesce((SELECT max(at) FROM audit WHERE action='contact.release' AND ref=%(k)s::text),'-infinity') ORDER BY r.received_at DESC LIMIT 1)" + (" AND class='ambiguous'" if answered else "")
        c.execute(f"UPDATE replies SET counts_as_reply=%(a)s WHERE {since}", dict(k=contact_id, a=answered))
    if not_before: wait(c, ws, contact_id, not_before)
    c.execute("UPDATE contacts SET needs_person=NULL, back_on=NULL, jurisdiction=coalesce(%s,jurisdiction), recipient_type=coalesce(%s,recipient_type) WHERE id=%s", (country, recipient_type, contact_id))
    events.audit(c, ws, "user", "contact.release", "allow", [f"country={country or k['jurisdiction']}", f"type={recipient_type or k['recipient_type']}", *(["answer read"] if answered else []), *([f"written by {written_by}"] if written_by else [])], contact_id)
