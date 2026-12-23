"""Microsoft Graph as a mail service (Microsoft 365). NOT CONNECTED: no part of the program creates this class, and the Guardian refuses every live message.
It is tested against a fake server only. Order: create a draft, compare it, write its id down, then send it. Microsoft documents no protection against a double send,
so one key sends at most once, and an unclear result stays unclear until the message is seen as sent."""
import json as J, re, time
from ..core.operations import NotSent, in_time
from ..errors import CmeError
from ..guardian import egress

BASE, HOSTS = "https://graph.microsoft.com/v1.0/me/messages", {"graph.microsoft.com"}
CERTAIN = {"rate_limited", "unauthorized", "invalid_schema"}  # the service answered and refused (HTTP 4xx), so nothing left
plain = lambda x: "\n".join(l.rstrip() for l in (x or "").replace("\r\n", "\n").split("\n")).strip()

class Graph:
    mode, id = "live", "graph"
    def __init__(self, db, ws, token, fetch=egress.fetch): self.db, self.ws, self.token, self._fetch = db, ws, token, fetch  # token: a function; the value is never stored or logged
    def _call(self, method, path, body=None, until=None):
        raw = self._fetch(method, BASE + path, HOSTS, json=body, max_redirects=0, until=until or time.time() + 8, headers={"Authorization": "Bearer " + self.token(), "Prefer": 'IdType="ImmutableId"'})
        return J.loads(raw) if raw else {}
    def _row(self, c, key): return c.execute("SELECT * FROM provider_drafts WHERE provider=%s AND key=%s", (self.id, key)).fetchone()
    def send(self, key, message):
        until = message.get("deadline", time.time() + 10)
        with self.db.scope(self.ws, own=True) as c:
            if self._row(c, key): raise RuntimeError("this key was used before")  # unclear, so the caller asks and never sends again
        try: d = self._call("POST", "", dict(subject=message["subject"], body=dict(contentType="text", content=message["body"]), toRecipients=[dict(emailAddress=dict(address=message["recipient"]))], **{"from": dict(emailAddress=dict(address=message["sender"]))}), until)
        except Exception as e: raise NotSent(f"no draft: {type(e).__name__}")  # a draft sends nothing
        if not isinstance(d.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9_=+/-]{10,512}", d["id"]): raise NotSent("no draft id")
        to = [((x.get("emailAddress") or {}).get("address") or "").lower() for x in d.get("toRecipients") or []]
        if (((d.get("from") or {}).get("emailAddress") or {}).get("address") or "").lower() != message["sender"].lower(): raise NotSent("the mailbox is not the approved sender")
        if ((d.get("sender") or {}).get("emailAddress") or {}).get("address", message["sender"]).lower() != message["sender"].lower() or d.get("replyTo"): raise NotSent("another sender or reply address")
        if d.get("subject") != message["subject"] or (d.get("body") or {}).get("contentType", "").lower() != "text" or plain((d.get("body") or {}).get("content")) != plain(message["body"]) or to != [message["recipient"].lower()] or d.get("ccRecipients") or d.get("bccRecipients"): raise NotSent("the service changed the approved text or the recipient")
        with self.db.scope(self.ws, own=True) as c: c.execute("INSERT INTO provider_drafts(workspace_id,provider,key,draft_id,state) VALUES (%s,%s,%s,%s,'sending')", (self.ws, self.id, key, d["id"]))  # before sending: after a crash it may have left
        try: in_time(message); self._call("POST", f"/{_part(d['id'])}/send", None, until)
        except (NotSent, egress.TooLate, CmeError) as e:
            if isinstance(e, CmeError) and (e.code not in CERTAIN or "408" in str(e.detail)): raise  # 408: the service gave up waiting, which proves nothing
            with self.db.scope(self.ws, own=True) as c: c.execute("UPDATE provider_drafts SET state='draft' WHERE provider=%s AND key=%s", (self.id, key))
            raise NotSent(getattr(e, "code", "deadline passed"))
        return "graph-" + d["id"]
    def lookup(self, key):
        """'found' when the service shows it as sent, 'absent' only when no attempt to send was made, else None. A draft that is still there proves nothing: the copy can appear late."""
        with self.db.scope(self.ws) as c: r = self._row(c, key)
        if not r or r["state"] == "draft": return "absent"
        d = self._call("GET", f"/{_part(r['draft_id'])}?$select=id,isDraft,sentDateTime")
        return "found" if d.get("isDraft") is False and d.get("id") == r["draft_id"] else None

def _part(x):
    from urllib.parse import quote
    return quote(x, safe="")
