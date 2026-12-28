"""Tells the parents' phones that the child asks for more time (Web Push). The message is empty: the phone's push service learns only that something happened."""
import base64, json, os, re, subprocess, tempfile, time, urllib.error, urllib.parse, urllib.request
from .cloud import EMU
from .common import SITE

HOSTS = re.compile(r"https://([a-z0-9-]+\.)*(googleapis\.com|google\.com|push\.services\.mozilla\.com|push\.apple\.com|notify\.windows\.com)/[!-~]{1,1000}")

class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None
web = urllib.request.build_opener(Stay)

def b64(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def good(s):
    """This runs as root, so an address that is not a known push service is never opened."""
    return isinstance(s, dict) and all(isinstance(s.get(k), str) for k in ("url", "pub", "key")) and bool(HOSTS.fullmatch(s["url"]) or (EMU and s["url"].startswith(f"http://{EMU}:"))) and bool(re.fullmatch(r"[A-Za-z0-9_-]{87}", s["pub"])) and bool(re.fullmatch(r"[A-Za-z0-9+/]{100,300}={0,2}", s["key"]))
def subs(control):
    p = control.get("push"); return [s for u in (p.values() if isinstance(p, dict) else ()) if isinstance(u, dict) for s in u.values() if good(s)][:30]

def plain(der):
    """An ECDSA signature from openssl (DER) as the 64 bytes that push services expect."""
    out, i = b"", 2
    for _ in range(2): n = der[i + 1]; out += der[i + 2:i + 2 + n].lstrip(b"\0").rjust(32, b"\0"); i += 2 + n
    return out
def signed(s):
    u = urllib.parse.urlsplit(s["url"]); body = ".".join(b64(json.dumps(x).encode()) for x in ({"typ": "JWT", "alg": "ES256"}, {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 43200, "sub": SITE}))
    with tempfile.NamedTemporaryFile("w", suffix=".pem") as f:  # readable only by root
        f.write(f"-----BEGIN PRIVATE KEY-----\n{s['key']}\n-----END PRIVATE KEY-----\n"); f.flush()
        r = subprocess.run(["openssl", "dgst", "-sha256", "-sign", f.name], input=body.encode(), capture_output=True, timeout=20)
    if r.returncode: raise ValueError("key")
    return f"{body}.{b64(plain(r.stdout))}"
def send(s):
    req = urllib.request.Request(s["url"], b"", {"Authorization": f"vapid t={signed(s)}, k={s['pub']}", "TTL": "14400", "Urgency": "high", "Content-Type": "application/octet-stream"}, method="POST")
    try:
        with web.open(req, timeout=20) as r: return r.status
    except urllib.error.HTTPError as e: return e.code
    except OSError: return 0
def ring(control):
    left = subs(control)
    for wait in (3, 15, 60, 0):  # a phone service that is busy or out of reach is asked again
        again = []
        for s in left:
            try: code = send(s)
            except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e: print("alert:", repr(e), flush=True); continue
            print("alert:", urllib.parse.urlsplit(s["url"]).hostname, code, flush=True)
            if code in (0, 429) or code >= 500: again.append(s)
        left = again
        if not left: return
        time.sleep(wait)
