"""Message from proven product claims only. Fixed templates, no model. A stated but untested claim is left out."""
import re
from ..errors import CmeError
from ..intelligence.languages import code
T = dict(
 en=dict(subject="{product} for {company}", body="Hello {company} team,\n\nwe build {product}. This is what it does today:\n{claims}\n\nIs this of use to you and your team? A short reply is enough.\n\n{sender}\n{postal}\n\nIf you do not want to hear from us, reply \"unsubscribe\" and we will not write to you again."),
 de=dict(subject="{product} für {company}", body="Guten Tag {company},\n\nwir entwickeln {product}. Das ist heute möglich:\n{claims}\n\nIst das für Sie und Ihr Team interessant? Eine kurze Antwort genügt.\n\n{sender}\n{postal}\n\nWenn Sie nicht mehr von uns hören möchten, antworten Sie mit \"abmelden\"."))

def own_word(name):
    """True for a company name that is also a word of our own templates, such as "Team"."""
    return any(re.search(rf"\b{re.escape(name)}\b", t["body"], re.I) for t in T.values())

def compose(passport, product, company, sender, language, limit=3):
    if language not in T: raise CmeError("invalid_schema", f"no template for language {language}")
    if passport["languages"] and language not in {code(x) for x in passport["languages"]}: raise CmeError("policy_denied", f"product does not support {language}")
    c = [x for x in passport["claims"] if x["section"] in ("features", "benefits") and x["status"] == "supported"][:limit]
    if not c: raise CmeError("insufficient_evidence", "no tested feature or proven benefit in the product document")
    v = dict(product=product, company=company, sender=sender["name"], postal=sender["postal_address"], claims="\n".join("- " + x["text"] for x in c))
    return dict(subject=T[language]["subject"].format(**v), body=T[language]["body"].format(**v), claims=[dict(text=x["text"], evidence_id=x["id"], evidence=x["evidence"], under=x.get("under", "")) for x in c])
