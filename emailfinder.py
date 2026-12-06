"""Founder email discovery helpers.
Generates *unverified* address candidates from name + company domain, and checks that the domain can receive mail (MX).
An optional SMTP RCPT probe is available from the CLI only. Nothing here proves an address is current or consents to contact.
CLI:  python emailfinder.py "Ada Lovelace" example.com [--probe]"""
from __future__ import annotations
import json, random, re, smtplib, socket, string, sys, unicodedata
from urllib.parse import urlparse

PATTERNS = [("first.last", "{first}.{last}"), ("first", "{first}"), ("flast", "{f}{last}"), ("firstlast", "{first}{last}"),
            ("first_last", "{first}_{last}"), ("f.last", "{f}.{last}"), ("last", "{last}"), ("first.l", "{first}.{l}")]

def domain_from_url(url: str) -> str:
    host = urlparse(url if "//" in url else "//" + url).hostname or ""
    return re.sub(r"^www\.", "", host.lower())

def _ascii(s: str) -> str:
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())

def candidates(name: str, domain: str) -> list[dict]:
    parts = [p for p in re.split(r"\s+", name.strip()) if _ascii(p)]
    if not parts or not domain:
        return []
    first, last = _ascii(parts[0]), _ascii(parts[-1]) if len(parts) > 1 else ""
    out, seen = [], set()
    for label, tpl in PATTERNS:
        if not last and ("{last}" in tpl or "{l}" in tpl):
            continue
        local = tpl.format(first=first, last=last, f=first[:1], l=last[:1])
        if local and local not in seen:
            seen.add(local)
            out.append({"email": f"{local}@{domain}", "pattern": label, "status": "unverified_guess"})
    return out

def mx_hosts(domain: str) -> dict:
    try:
        import dns.resolver  # optional dependency (dnspython)
        try:
            ans = dns.resolver.resolve(domain, "MX", lifetime=5)
            hosts = [str(r.exchange).rstrip(".") for r in sorted(ans, key=lambda r: r.preference)]
            return {"status": "mx_found", "hosts": hosts}
        except dns.resolver.NoAnswer:
            pass
        except dns.resolver.NXDOMAIN:
            return {"status": "no_domain", "hosts": []}
        except Exception as e:
            return {"status": "lookup_failed", "hosts": [], "detail": str(e)[:120]}
        try:
            socket.getaddrinfo(domain, 25)
            return {"status": "a_record_only", "hosts": [domain]}
        except OSError:
            return {"status": "no_mx", "hosts": []}
    except ImportError:
        return {"status": "unchecked", "hosts": [], "detail": "Install dnspython to enable MX checks (pip install dnspython)."}

def smtp_probe(email: str, host: str, helo: str = "localhost", from_addr: str = "probe@example.com", port: int = 25, timeout: int = 10) -> dict:
    """RCPT-only probe: never sends a message. Also tests a random address to detect catch-all servers.
    Many providers block port 25 or greylist, so 'unknown' is a normal outcome."""
    domain = email.split("@", 1)[1]
    junk = "".join(random.choices(string.ascii_lowercase, k=14)) + "@" + domain
    try:
        with smtplib.SMTP(host, port, timeout=timeout, local_hostname=helo) as s:
            s.ehlo_or_helo_if_needed()
            s.mail(from_addr)
            real = s.rcpt(email)[0]
            fake = s.rcpt(junk)[0]
    except Exception as e:
        return {"email": email, "result": "unknown", "detail": str(e)[:120]}
    if 200 <= real < 300 and 200 <= fake < 300:
        return {"email": email, "result": "catch_all", "detail": "Server accepts every address; cannot confirm this mailbox."}
    if 200 <= real < 300:
        return {"email": email, "result": "accepted", "detail": "Server accepted RCPT; still not proof of a current, monitored mailbox."}
    if 500 <= real < 600:
        return {"email": email, "result": "rejected", "detail": f"SMTP {real}"}
    return {"email": email, "result": "unknown", "detail": f"SMTP {real}"}

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    nm, dom = sys.argv[1], sys.argv[2].lower()
    mx = mx_hosts(dom)
    cands = candidates(nm, dom)
    if "--probe" in sys.argv and mx["hosts"]:
        for c in cands:
            c["probe"] = smtp_probe(c["email"], mx["hosts"][0])
    print(json.dumps({"domain": dom, "mx": mx, "candidates": cands}, indent=2))
