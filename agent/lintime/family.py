"""Filter for adult websites. Every name lookup on this computer goes through Cloudflare for Families, encrypted, because some networks quietly answer plain lookups themselves."""
import queue, socket, socketserver, ssl, struct, subprocess, threading, time
from concurrent.futures import ThreadPoolExecutor

UP = ("1.1.1.3", "1.0.0.3", "2606:4700:4700::1113"); SNI = "family.cloudflare-dns.com"; PORT = 5399; TEST = "nudity.testcategory.com"  # Cloudflare's own test name: 0.0.0.0 when the filter works
# Other encrypted lookup services, which a browser could use to go around the filter. The first name tells Firefox to keep to the system.
OTHER = ("use-application-dns.net", "cloudflare-dns.com", "one.one.one.one", "dns.google", "dns.google.com", "dns.quad9.net", "dns9.quad9.net", "dns10.quad9.net", "dns11.quad9.net", "doh.opendns.com", "dns.opendns.com", "dns.adguard.com", "dns.adguard-dns.com", "unfiltered.adguard-dns.com", "dns.nextdns.io", "firefox.dns.nextdns.io", "chromium.dns.nextdns.io", "doh.cleanbrowsing.org", "dns.mullvad.net", "doh.mullvad.net", "freedns.controld.com", "dns.controld.com", "doh.dns.sb", "dns.sb", "dns0.eu", "doh.xfinity.com")
RULES = f"""table inet lintime {{
  chain names {{ type nat hook output priority -100; ip daddr != 127.0.0.0/8 meta l4proto {{ tcp, udp }} th dport 53 redirect to :{PORT}
    ip6 daddr != ::1 meta l4proto {{ tcp, udp }} th dport 53 redirect to :{PORT}
  }}
  chain other {{ type filter hook output priority 0; ip daddr {{ {UP[0]}, {UP[1]} }} accept; ip6 daddr {UP[2]} accept
    meta l4proto {{ tcp, udp }} th dport 853 reject
    ip daddr {{ 1.1.1.1, 1.0.0.1, 1.1.1.2, 1.0.0.2, 8.8.8.8, 8.8.4.4, 9.9.9.9, 149.112.112.112, 104.16.248.249, 104.16.249.249, 162.159.61.3, 162.159.61.4, 172.64.41.3, 172.64.41.4, 94.140.14.14, 94.140.15.15, 94.140.14.140, 94.140.14.141, 208.67.222.222, 208.67.220.220, 45.90.28.0/24, 45.90.30.0/24 }} meta l4proto {{ tcp, udp }} th dport 443 reject
    ip6 daddr {{ 2606:4700:4700::1111, 2606:4700:4700::1001, 2001:4860:4860::8888, 2001:4860:4860::8844, 2620:fe::fe, 2620:fe::9 }} meta l4proto {{ tcp, udp }} th dport 443 reject
  }}
}}
"""

def question(name): return struct.pack("!6H", 0x4C54, 0x0100, 1, 0, 0, 0) + b"".join(bytes([len(x)]) + x.encode() for x in name.split(".")) + b"\0\0\1\0\1"
def asked(m):
    """(name, where the question ends), or None for anything that is not one ordinary question."""
    if len(m) < 17 or m[2] & 0x80 or m[4:6] != b"\0\1": return None
    i, out = 12, []
    while i < len(m) and m[i]:
        if m[i] > 63: return None
        out.append(m[i + 1:i + 1 + m[i]].decode("latin-1").lower()); i += 1 + m[i]
    return (".".join(out), i + 5) if i + 5 <= len(m) else None
def short(m, end, code=0, cut=False): return m[:2] + bytes([0x80 | m[2] & 0x79 | (2 if cut else 0), 0x80 | code]) + b"\0\1\0\0\0\0\0\0" + m[12:end]
def blocked_ip(r, q): return r is not None and len(r) >= len(q) + 16 and r[6:8] != b"\0\0" and r[len(q) + 12:len(q) + 16] == b"\0\0\0\0"

class Upstream:
    """A few open encrypted connections, used again and again."""
    def __init__(self): self.idle = queue.LifoQueue(8); self.tls = None; self.first = 0
    def connect(self):
        self.tls = self.tls or ssl.create_default_context(); err = OSError("no server")
        for i in range(len(UP)):
            n = (self.first + i) % len(UP); s = None
            try: s = socket.create_connection((UP[n], 853), 3); c = self.tls.wrap_socket(s, server_hostname=SNI); c.settimeout(4); self.first = n; return c
            except OSError as e:
                err = e
                if s: s.close()
        raise err
    @staticmethod
    def read(c, n):
        b = b""
        while len(b) < n:
            x = c.recv(n - len(b))
            if not x: raise OSError("closed")
            b += x
        return b
    def ask(self, m):
        while True:
            try: c, old = self.idle.get_nowait(), True
            except queue.Empty: c, old = self.connect(), False
            try:
                c.sendall(struct.pack("!H", len(m)) + m); r = self.read(c, struct.unpack("!H", self.read(c, 2))[0])
                if r[:2] != m[:2]: raise OSError("mixed up")
            except OSError:
                c.close()
                if old: continue  # the server closes quiet connections, so try the next one
                raise
            try: self.idle.put_nowait(c)
            except queue.Full: c.close()
            return r

class Family:
    def __init__(self): self.up = Upstream(); self.servers = []; self.gate = threading.BoundedSemaphore(400); self.pool = ThreadPoolExecutor(24, "names")
    def reply(self, m, udp):
        a = asked(m)
        if not a: return None
        name, end = a
        if any(name == o or name.endswith("." + o) for o in OTHER) and name != SNI: return short(m, end, 3)
        try: r = self.up.ask(m)
        except OSError: return short(m, end, 2)
        return short(m, end, 0, True) if udp and len(r) > (1232 if m[10:12] != b"\0\0" else 512) else r
    def listen(self):
        if self.servers: return
        me = self
        class Tcp(socketserver.BaseRequestHandler):
            def handle(self):
                c = self.request; c.settimeout(10)
                try:
                    while True:
                        r = me.reply(Upstream.read(c, struct.unpack("!H", Upstream.read(c, 2))[0]), False)
                        if not r: return
                        c.sendall(struct.pack("!H", len(r)) + r)
                except OSError: pass
        class Udp(socketserver.UDPServer):
            max_packet_size = 4096
            def process_request(self, req, who):
                if not me.gate.acquire(blocking=False): return
                def job():
                    try:
                        r = me.reply(req[0], True)
                        if r: self.socket.sendto(r, who)
                    except OSError: pass
                    finally: me.gate.release()
                me.pool.submit(job)
        class TcpS(socketserver.ThreadingTCPServer): allow_reuse_address = daemon_threads = True
        made = []
        try:
            for fam, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
                for base, h in ((Udp, None), (TcpS, Tcp)):
                    try: made.append(type("S", (base,), {"address_family": fam})((host, PORT), h))
                    except OSError:
                        if fam == socket.AF_INET: raise  # IPv6 may be switched off
        except OSError: [s.server_close() for s in made]; raise
        self.servers = made
        for s in made: threading.Thread(target=s.serve_forever, daemon=True).start()
    def works(self):
        """Does Cloudflare answer, and does it filter?"""
        q = question(TEST)
        try: return blocked_ip(self.up.ask(q), q)
        except OSError: return False

def nft(*a, text=None):
    try: return subprocess.run(["nft", *a], input=text, capture_output=True, text=True, timeout=20).returncode
    except (OSError, subprocess.TimeoutExpired): return 127
def flush():
    try: subprocess.run(["resolvectl", "flush-caches"], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired): pass
def applied(): return nft("list", "table", "inet", "lintime") == 0
def apply():
    if applied(): return True
    ok = nft("-f", "-", text=RULES) == 0; flush(); return ok
def lift():
    if applied(): nft("delete", "table", "inet", "lintime"); flush()
def seen():
    """What programs on this computer get for the test name: True filtered, False not filtered, None no answer."""
    try: return all(x[4][0] in ("0.0.0.0", "::") for x in socket.getaddrinfo(TEST, 80, socket.AF_INET, socket.SOCK_STREAM))
    except OSError: return None
def online():
    try:
        with open("/proc/net/route") as f: return any(x.split()[1:2] == ["00000000"] for x in f)
    except OSError: return True

def loop(want, stop, say, install):
    """Keeps the filter on while the parent wants it. If Cloudflare cannot be reached the filter lets go, so a computer never loses the internet, and the panel says so."""
    f = Family(); fails = 0; rest = 0; tried = False; state = None; next_ = 0
    def tell(s):
        nonlocal state
        if s != state: state = s; print("filter:", s, flush=True); say(s)
    while not stop.is_set():
        try:
            if not want():
                if state != "off": lift(); tell("off")
                fails = rest = next_ = 0
            elif time.monotonic() >= max(next_, rest):
                next_ = time.monotonic() + 30
                if nft("--version") and not tried: tried = True; install("nftables")
                good = f.works()
                if good: f.listen(); good = apply()
                see = seen() if good else None
                if good and see is not None: fails = 0; tell("on" if see else "bad")
                else:
                    fails += 1; next_ = time.monotonic() + 8
                    if fails >= 4 and online():
                        lift(); tell("bad")
                        if good: rest = time.monotonic() + 600; fails = 0  # Cloudflare answers but this computer cannot use it: do not switch back and forth
        except Exception as e: print("filter:", repr(e), flush=True); lift(); tell("bad"); next_ = time.monotonic() + 60
        stop.wait(1)
    lift()
