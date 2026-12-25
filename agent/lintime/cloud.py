"""Firebase over plain HTTPS: accounts, Realtime Database reads/writes and the live stream."""
import json, os, threading, time, urllib.error, urllib.parse, urllib.request
from .common import API_KEY, DB_URL

EMU = os.environ.get("LINTIME_EMULATOR")  # host name of a Firebase emulator, for tests only
AUTH = (f"http://{EMU}:9099/" if EMU else "https://") + "identitytoolkit.googleapis.com/v1/accounts:"
BASE, NS = (f"http://{EMU}:9000", "ns=lintime-default-rtdb&") if EMU else (DB_URL, "")
TS = {".sv": "timestamp"}

class CloudError(Exception):
    def __init__(self, code): super().__init__(code); self.code = code

def _open(req, timeout=20):
    try: return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        try: m = json.loads(e.read() or b"{}").get("error", "")
        except ValueError: m = ""
        raise CloudError((m.get("message", "") if isinstance(m, dict) else str(m)) or f"HTTP {e.code}") from None
    except OSError as e: raise CloudError("NETWORK") from e

def account(method, lang="en", **body):
    req = urllib.request.Request(f"{AUTH}{method}?key={API_KEY}", json.dumps(body).encode(), {"Content-Type": "application/json", "X-Firebase-Locale": {"sr": "sr-Latn"}.get(lang, lang)})
    with _open(req) as r: return json.load(r)

def db(method, path, token, data=None, **kw):
    url = f"{BASE}/{urllib.parse.quote(path)}.json?{NS}auth={token}" + ("" if method == "GET" else "&print=silent")
    if data is None and method == "PUT": method = "DELETE"
    req = urllib.request.Request(url, None if data is None else json.dumps(data).encode(), {"Content-Type": "application/json"}, method=method)
    with _open(req, **kw) as r:
        b = r.read(); return json.loads(b) if b else None

class Device:
    """This computer's own account. It can only write its own usage and read its own rules."""
    def __init__(self, cfg): self.id, self.email, self.secret = cfg["device"], cfg["email"], cfg["secret"]; self._tok, self._exp = None, 0; self._l = threading.Lock()
    def token(self):
        with self._l:
            if time.monotonic() > self._exp:
                r = account("signInWithPassword", email=self.email, password=self.secret, returnSecureToken=True)
                self._tok, self._exp = r["idToken"], time.monotonic() + int(r.get("expiresIn", 3600)) - 300
            return self._tok
    def forget(self): self._exp = 0
    def patch(self, path, data): return db("PATCH", f"devices/{self.id}/{path}", self.token(), data)
    def put(self, path, data): return db("PUT", f"devices/{self.id}/{path}", self.token(), data)
    def get(self, path): return db("GET", f"devices/{self.id}/{path}", self.token())
    def follow(self, on_change, stop):
        """Keeps one live connection to the parent's settings and calls on_change with all of them."""
        wait = 2
        while not stop.is_set():
            try:
                url = f"{BASE}/devices/{self.id}/control.json?{NS}auth={self.token()}"
                tree = None
                with _open(urllib.request.Request(url, headers={"Accept": "text/event-stream"}), timeout=75) as r:
                    event = ""
                    for raw in r:
                        if stop.is_set(): return
                        line = raw.decode().rstrip("\r\n")
                        if line.startswith("event: "): event = line[7:]
                        elif line.startswith("data: ") and event in ("put", "patch"):
                            m = json.loads(line[6:]); tree = apply(tree, m["path"], m["data"], event == "patch"); wait = 2; on_change(json.loads(json.dumps(tree or {})))  # a copy, so the old and new settings can be compared
                        elif event in ("auth_revoked", "cancel"): self.forget(); break
            except (CloudError, OSError, ValueError): self.forget()
            stop.wait(wait); wait = min(wait * 2, 120)

def apply(tree, path, data, merge):
    keys = [k for k in path.split("/") if k]
    if merge:
        for k, v in (data or {}).items(): tree = apply(tree, path.rstrip("/") + "/" + k, v, False)
        return tree
    if not keys: return data
    tree = tree if isinstance(tree, dict) else {}
    node = tree
    for k in keys[:-1]:
        if not isinstance(node.get(k), dict): node[k] = {}
        node = node[k]
    if data is None: node.pop(keys[-1], None)
    else: node[keys[-1]] = data
    return tree
