"""Export only companies whose every source allows export. One restricted source keeps the company in.
Facts entered by the user are neither exported nor a reason to hold a company back."""
from .sources import eligibility, load, require

def check(src, version):
    """The right must exist today: a source that was blocked later, or whose terms changed since collection, is no longer exported."""
    if not src or eligibility(src, version) != "allow": raise ValueError
    require(src, "export")

def companies(c, sources=None):
    s, out, held = sources or load(), [], 0
    for r in c.execute("WITH e AS (SELECT coalesce(k.merged_into,k.id) company, x.* FROM evidence x JOIN companies k ON x.entity=k.id::text WHERE x.source_id<>'user') SELECT c.id, c.name, c.country, c.registry_id, c.data_mode, array_agg(DISTINCT ARRAY[e.source_id,e.source_policy_version]) src, (SELECT array_agg(DISTINCT x.source_locator) FROM e x WHERE x.company=c.id) loc FROM companies c LEFT JOIN (SELECT DISTINCT ON (company,source_id) * FROM e ORDER BY company, source_id, observed_at DESC) e ON e.company=c.id WHERE c.merged_into IS NULL GROUP BY c.id ORDER BY c.name").fetchall():
        try: [check(s.get(x), v) for x, v in r["src"]]
        except Exception: held += 1; continue
        out.append(dict(name=r["name"], country=r["country"], registry_id=r["registry_id"], data_mode=r["data_mode"], sources=[x for x, _ in r["src"]], locators=r["loc"]))
    names = sorted({s[x]["attribution"] for o in out for x in o["sources"] if s[x].get("attribution")})  # some licences ask for this line wherever the data goes
    return dict(companies=out, withheld_by_source_rights=held) | (dict(attribution=names) if names else {})
