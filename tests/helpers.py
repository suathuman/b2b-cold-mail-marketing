import uuid
from cme.guardian.policy import address_hash, content_hash, load_policy
POLICY = load_policy() | dict(approval_required=False)  # the approval rule has its own tests in test_sales_loop.py

def outreach(c, ws, country="US", consent=None, sender=None, contact=None, message=None):
    """Synthetic, fully valid outreach case. Tests break one property at a time."""
    email = f"synthetic-{uuid.uuid4().hex}@example.invalid"
    h = address_hash(email)
    def ins(table, d):
        k = list(d)
        return c.execute(f"INSERT INTO {table}({','.join(k)}) VALUES ({','.join(['%s']*len(k))}) RETURNING id", [d[x] for x in k]).fetchone()["id"]
    p = ins("products", dict(workspace_id=ws, name=uuid.uuid4().hex))
    s = ins("sender_profiles", dict(workspace_id=ws, name="Synthetic Sender", email="s@example.invalid", postal_address="Example St 1", jurisdiction="US", auth_ok=True, provider_allows_outreach=True) | (sender or {}))
    k = ins("contacts", dict(workspace_id=ws, email=email, address_hash=h, company="Synthetic Co", jurisdiction=country, recipient_type="corporate", address_status="verified") | (contact or {}))
    m = ins("messages", dict(workspace_id=ws, contact_id=k, product_id=p, product_version=1, campaign="c1", subject="s", body="b", qa_status="pass") | (message or {}))
    c.execute("UPDATE messages SET qa_hash=%s WHERE id=%s", (content_hash(*(message or {}).get("text", ("s", "b", []))), m))
    if consent:
        ins("consents", dict(workspace_id=ws, address_hash=h, basis=consent, evidence_ref="synthetic"))
    return dict(product=p, sender=s, contact=k, message=m, hash=h, email=email)
