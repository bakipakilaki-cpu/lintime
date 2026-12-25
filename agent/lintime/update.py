"""Signed updates from GitHub Releases, and website logos."""
import base64, ipaddress, os, re, shutil, socket, subprocess, sys, tarfile, tempfile, urllib.request
from .common import REPO, ROOT, version
LATEST = os.environ.get("LINTIME_RELEASES", f"https://github.com/{REPO}/releases/latest/download")

def fetch(url, limit, timeout=20):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "LinTime"}), timeout=timeout) as r:
        b = r.read(limit + 1)
    if len(b) > limit: raise ValueError("too large")
    return b
def key(v): return tuple(int(x) for x in v.split("."))
def signed(path, sig): return subprocess.run(["openssl", "dgst", "-sha256", "-verify", ROOT + "/share/release.pub.pem", "-signature", sig, path], capture_output=True).returncode == 0

def check():
    """Installs a newer version if there is one. True means the service must restart."""
    v = fetch(LATEST + "/version.txt", 40).decode().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+", v) or key(v) <= key(version()): return False
    base = os.path.dirname(ROOT)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        for n in ("lintime.tar.gz", "lintime.tar.gz.sig"):
            with open(f"{tmp}/{n}", "wb") as f: f.write(fetch(f"{LATEST}/{n}", 20_000_000, 120))
        if not signed(tmp + "/lintime.tar.gz", tmp + "/lintime.tar.gz.sig"): raise ValueError("bad signature")
        with tarfile.open(tmp + "/lintime.tar.gz") as z:
            if hasattr(tarfile, "data_filter"): z.extractall(tmp + "/x", filter="data")
            else: z.extractall(tmp + "/x")  # older Python; the archive is already verified
        with open(tmp + "/x/lintime/VERSION") as f:
            if f.read().strip() != v: raise ValueError("wrong version inside")  # stops an old signed file being replayed
        if subprocess.run([sys.executable, "-I", tmp + "/x/lintime/run.py", "selftest"], capture_output=True, timeout=60).returncode: raise ValueError("self test failed")
        dest = f"{base}/{v}"; shutil.rmtree(dest, ignore_errors=True); shutil.move(tmp + "/x/lintime", dest)
    os.symlink(dest, base + "/new"); os.replace(base + "/new", base + "/current")
    for old in os.listdir(base):
        if re.fullmatch(r"\d+\.\d+\.\d+", old) and old not in (v, version()): shutil.rmtree(f"{base}/{old}", ignore_errors=True)
    return True

def loop(d):
    if d.stop.wait(120): return
    while True:
        if d.control.get("autoUpdate") is not False:
            try:
                if check(): d.persist(); subprocess.Popen(["systemctl", "restart", "lintime"]); return
            except Exception as e: print("update:", e, flush=True)
        if d.stop.wait(6 * 3600): return

def favicon(site):
    """Fetched from the site itself, so no third party learns what the child visits."""
    try:
        if not all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(site, 443)): return ""
        b = fetch(f"https://{site}/favicon.ico", 17000, 8)
    except Exception: return ""
    kind = "png" if b.startswith(b"\x89PNG") else "x-icon" if b.startswith(b"\0\0\1\0") else None
    return f"data:image/{kind};base64,{base64.b64encode(b).decode()}" if kind else ""
