"""Network gateway. Every hop is resolved, checked and pinned to the checked IP address."""
import ipaddress, socket, time
from urllib.parse import urljoin, urlsplit
import httpx
from ..errors import CmeError

USER_AGENT = "open-data-reader/1.0 (automated client)"  # says what it is, names no person and no project
NAT64 = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "::ffff:0:0:0/96")]
MAX_BYTES = 20_000_000

class TooLate(Exception): """Nothing was transmitted."""

def _public(ip):
    a = ipaddress.ip_address(ip)
    a = getattr(a, "ipv4_mapped", None) or a
    if a.version == 6 and (a.sixtofour or a.teredo or any(a in n for n in NAT64)): return False  # an IPv4 target is hidden inside
    return a.is_global and not a.is_multicast

def check_url(url, allowed_hosts, resolver=None):
    """Return a safe IP for the URL or raise policy_denied."""
    u = urlsplit(url)
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        raise CmeError("policy_denied", "only plain https on port 443")
    if u.hostname not in allowed_hosts:
        raise CmeError("policy_denied", f"host not on allowlist: {u.hostname}")
    ips = resolver(u.hostname) if resolver else sorted({i[4][0] for i in socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)})
    if not ips or not all(_public(i) for i in ips):
        raise CmeError("policy_denied", f"non-public address for {u.hostname}")
    return ips[0]

def fetch(method, url, allowed_hosts, json=None, transport=None, resolver=None, max_redirects=3, timeout=30, headers=None, until=None):
    """until: wall clock time after which nothing may be transmitted any more (TooLate). An answer that comes later is an unclear result."""
    for _ in range(max_redirects + 1):
        ip = check_url(url, allowed_hosts, resolver)
        u = httpx.URL(url)
        if until is not None:  # looked at after the name lookup, which has no limit of its own. Connecting, writing and reading get a quarter each
            if until - time.time() < .05: raise TooLate
            timeout = (until - time.time()) / 4
        # Connect to the checked IP while TLS and Host keep the real name: DNS cannot change in between.
        with httpx.Client(transport=transport, timeout=timeout, trust_env=False, follow_redirects=False) as cl:
            req = cl.build_request(method, u.copy_with(host=ip), json=json, headers={"Host": u.host, "User-Agent": USER_AGENT, "Accept": "application/json"} | (headers or {}), extensions={"sni_hostname": u.host})
            try:
                r = cl.send(req, stream=True)
                if r.is_redirect:
                    url, method, json = urljoin(url, r.headers["location"]), "GET", None
                    continue
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if until is not None and time.time() > until: raise CmeError("provider_unavailable", "slow answer")
                    if len(body) > MAX_BYTES:
                        raise CmeError("policy_denied", "response too large")
            except httpx.TransportError as e:
                raise CmeError("provider_unavailable", type(e).__name__)
        if r.status_code == 429:
            raise CmeError("rate_limited", r.headers.get("retry-after", ""))
        if r.status_code in (401, 403):
            raise CmeError("unauthorized", f"{u.host} HTTP {r.status_code}")
        if r.status_code >= 500:
            raise CmeError("provider_unavailable", f"HTTP {r.status_code}")
        if r.status_code >= 400:
            raise CmeError("invalid_schema", f"HTTP {r.status_code}")
        return bytes(body)
    raise CmeError("policy_denied", "too many redirects")
