"""Where do the person's own search words occur in a notice? It sorts and explains the list. It decides nothing."""
import re
_n = lambda s: " ".join(re.sub(r"[\W_]+", " ", str(s or "").replace("İ", "i").casefold()).split())

def words(c):
    """Search words of the newest searches, per product."""
    out = {}
    for r in c.execute("""SELECT g.product_id p, t.input->'queries'->'demand'->'words' w FROM tasks t JOIN goals g ON g.id=t.goal_id
        WHERE t.capability='company.discover' AND jsonb_typeof(t.input->'queries'->'demand'->'words')='array' ORDER BY t.created_at DESC LIMIT 200""").fetchall():
        x = out.setdefault(str(r["p"]), []); x += [w for w in r["w"] if isinstance(w, str) and w not in x and len(x) < 20]
    return out

def where(terms, title, description):
    """{'title': [...], 'description': [...]}; None when nothing was searched by words. A word inside a longer one counts, as German compounds need it."""
    if not terms: return None
    t, d = _n(title), _n(description); hit = lambda w, x: bool(_n(w)) and _n(w) in x
    a = [w for w in terms if hit(w, t)]
    return dict(title=a, description=[w for w in terms if w not in a and hit(w, d)])

def rank(m): return 0 if not m else 2 if m["title"] else 1 if m["description"] else 0
