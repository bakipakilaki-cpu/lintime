"""Everything LinTime changes on the computer, each with a way back. Runs as root."""
import glob, grp, json, os, pwd, re, shutil, subprocess
from . import family
from .common import ROOT, VAR, load, save

def run(*a, timeout=20, **k):
    try: return subprocess.run(a, capture_output=True, text=True, timeout=timeout, **k)
    except (OSError, subprocess.TimeoutExpired) as e: return subprocess.CompletedProcess(a, 127, "", str(e))

ADMIN = ("sudo", "wheel", "admin", "root", "docker", "lxd", "libvirt", "disk")
def is_admin(user):
    try: pw = pwd.getpwnam(user)
    except KeyError: return True
    return pw.pw_uid == 0 or any(g.gr_name in ADMIN and (user in g.gr_mem or g.gr_gid == pw.pw_gid) for g in grp.getgrall())
def children():
    """Ordinary people accounts that could belong to a child."""
    return [p.pw_name for p in pwd.getpwall() if 1000 <= p.pw_uid < 60000 and not p.pw_shell.endswith(("nologin", "false")) and os.path.isdir(p.pw_dir) and not is_admin(p.pw_name)]

def sessions(user):
    out = []
    for line in run("loginctl", "list-sessions", "--no-legend").stdout.splitlines():
        sid = line.split()[0] if line.split() else ""
        if not re.fullmatch(r"[A-Za-z0-9]+", sid): continue
        d = dict(x.split("=", 1) for x in run("loginctl", "show-session", sid, "-p", "Name", "-p", "State", "-p", "Type", "-p", "Class", "-p", "LockedHint", "-p", "IdleHint", "-p", "Leader", "-p", "Remote").stdout.splitlines() if "=" in x)
        if d.get("Name") == user and d.get("Class", "user").startswith("user") and d.get("State") != "closing": out.append({"id": sid, **d})
    return out

def session_env(uid):
    """The few variables needed to show a window in the child's session."""
    want = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP", "SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE")
    best = {}
    for n in os.listdir("/proc"):
        if not n.isdigit(): continue
        try:
            if os.stat("/proc/" + n).st_uid != uid: continue
            with open(f"/proc/{n}/environ", "rb") as f: e = dict(x.decode(errors="replace").split("=", 1) for x in f.read().split(b"\0") if b"=" in x)
        except OSError: continue
        got = {k: e[k] for k in want if k in e}
        if ("DISPLAY" in got or "WAYLAND_DISPLAY" in got) and len(got) > len(best): best = got
    if best: best.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
    return best

# --- versions before 1.3 closed the child's account while the computer was locked. Now a lock only ends the time, so this opens what they closed
EXPIRY = VAR + "/expiry.json"
def open_login():
    old = load(EXPIRY)
    if not old: return True
    was = old.get("was") or "-1"
    if run("chage", "-E", "-1" if was in ("0", "1") else was, old["user"]).returncode: return False
    os.unlink(EXPIRY); return True

# --- "Secured by LinTime" on the GNOME login screen
LOGIN = "lintime-login@lintime.web.app"; GDM_PROFILE, GDM_DB = "/etc/dconf/profile/gdm", "/etc/dconf/db/gdm.d"; OURS = "# LinTime"
def login_sign(on):
    """The login screen reads its settings from its own dconf profile. Files that were there before are never changed."""
    def read(p):
        try:
            with open(p) as f: return f.read()
        except OSError: return None
    def write(p, txt):
        if read(p) == txt: return False
        os.makedirs(os.path.dirname(p), mode=0o755, exist_ok=True)
        with open(p, "w") as f: f.write(txt)
        os.chmod(p, 0o644); return True
    key = GDM_DB + "/90-lintime"; prof = read(GDM_PROFILE); did = False
    if not on:
        for p, mine in ((key, True), (GDM_PROFILE, bool(prof) and prof.startswith(OURS))):
            if mine and os.path.exists(p): os.unlink(p); did = True
        if did and os.path.isdir(GDM_DB) and not os.listdir(GDM_DB):
            os.rmdir(GDM_DB)
            if os.path.exists(GDM_DB[:-2]): os.unlink(GDM_DB[:-2])
    elif shutil.which("dconf") and (prof or read("/usr/share/dconf/profile/gdm")):
        if prof is None:
            lines = read("/usr/share/dconf/profile/gdm").split("\n")
            if "system-db:gdm" not in lines:
                lines.insert(1 if lines[0].startswith("user-db") else 0, "system-db:gdm"); did = write(GDM_PROFILE, OURS + "\n" + "\n".join(lines))
        elif "system-db:gdm" not in prof: return
        names = [LOGIN]
        for p in glob.glob(GDM_DB + "/*"):
            m = None if p == key else re.search(r"^enabled-extensions\s*=\s*\[(.*)\]", read(p) or "", re.M)
            if m: names += [x for x in re.findall(r"'([^']+)'", m[1]) if x not in names]
        did = write(key, "[org/gnome/shell]\nenabled-extensions=[%s]\n" % ", ".join(f"'{x}'" for x in names)) or did
    if did: run("dconf", "update")

# desktop plumbing that allowed apps and a clean shutdown need; an app hiding under such a name is still paused process by process
SYSTEM_UNIT = re.compile(r"(app-)?(gnome-)?(xdg-|gvfs|dbus|at-spi|pipewire|wireplumber|pulseaudio|ibus|gnome-session|session-manager|session-monitor|org\.gnome\.(Shell|SettingsDaemon|Evolution-alarm)|gsd-|plasma|kwin|gcr|ssh|tracker|localsearch|dconf|evolution-|gnome-keyring|keyring|gpg-agent|snap\.snapd-)")
def unit(name): return re.sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), name)
def freeze(uid, on, keep=lambda pids: False):
    """Pauses the child's programs without closing them, except groups that keep() accepts."""
    for f in glob.glob(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/*/cgroup.freeze"):
        d = os.path.dirname(f); stop = on
        try:
            if SYSTEM_UNIT.match(unit(os.path.basename(d))): stop = False; on_ = False
            else: on_ = on
            if on_:
                pids = [int(x) for g in glob.glob(d + "/**/cgroup.procs", recursive=True) for x in open(g).read().split()]; stop = not keep(pids)
            with open(f) as h: now = h.read().strip() == "1"
            if now != stop:
                with open(f, "w") as h: h.write("1" if stop else "0")
        except (OSError, ValueError): pass

# --- websites and permissions
MARK = ("# >>> LinTime", "# <<< LinTime")
def valid_site(s): return re.fullmatch(r"(?=.{4,200}$)([a-z0-9_-]+\.)+[a-z0-9-]{2,}", s) is not None
def hosts(sites, path="/etc/hosts"):
    try:
        with open(path) as f: txt = f.read()
    except OSError: txt = ""
    base = re.sub(rf"\n?{MARK[0]}.*?{MARK[1]}\n?", "\n", txt, flags=re.S).rstrip("\n") + "\n"
    names = [p + s for s in sorted(sites) if valid_site(s) for p in ("", "www.", "m.")]
    new = base + (MARK[0] + "\n" + "".join(f"0.0.0.0 {n}\n:: {n}\n" for n in names) + MARK[1] + "\n" if names else "")
    if new != txt:
        mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o644
        with open(path + ".lintime", "w") as f: f.write(new)
        os.chmod(path + ".lintime", mode)
        try: os.replace(path + ".lintime", path)
        except OSError:  # /etc/hosts can be a mount point (containers): write in place
            with open(path, "w") as f: f.write(new)
            os.unlink(path + ".lintime")

CHROMIUM = ("/etc/opt/chrome", "/etc/chromium", "/etc/chromium-browser", "/etc/brave", "/etc/opt/edge", "/etc/vivaldi")
FIREFOX = "/etc/firefox/policies/policies.json"
def browsers(sites):
    """Turns off private windows and encrypted DNS, which would hide or dodge the limits, and blocks sites."""
    if sites is None:
        for d in CHROMIUM:
            try: os.unlink(d + "/policies/managed/lintime.json")
            except OSError: pass
        was = load(VAR + "/firefox.json")
        if was is not None:
            if was: save(FIREFOX, was, 0o644)
            elif os.path.exists(FIREFOX): os.unlink(FIREFOX)
            os.unlink(VAR + "/firefox.json")
        return
    s = sorted(x for x in sites if valid_site(x)); pol = {"IncognitoModeAvailability": 1, "BrowserGuestModeEnabled": False, "DnsOverHttpsMode": "off", "SavingBrowserHistoryDisabled": False, "AllowDeletingBrowserHistory": False, "URLBlocklist": s}
    for d in CHROMIUM:
        p = d + "/policies/managed/lintime.json"
        if load(p) != pol: save(p, pol, 0o644); [os.chmod(x, 0o755) for x in (d, d + "/policies", d + "/policies/managed")]
    if load(VAR + "/firefox.json") is None: save(VAR + "/firefox.json", load(FIREFOX) or {})
    ff = json.loads(json.dumps(load(VAR + "/firefox.json") or {})); q = ff.setdefault("policies", {})
    q.update({"DisablePrivateBrowsing": True, "DNSOverHTTPS": {"Enabled": False, "Locked": True}, "DisableForgetButton": True})
    if s: q["WebsiteFilter"] = {"Block": [f"*://{x}/*" for x in s] + [f"*://*.{x}/*" for x in s]}
    if load(FIREFOX) != ff: save(FIREFOX, ff, 0o644); [os.chmod(x, 0o755) for x in ("/etc/firefox", "/etc/firefox/policies")]

POLKIT = "/etc/polkit-1/rules.d/10-lintime.rules"
def polkit(user, ask):
    """The child cannot change the clock or, when asked for, install software through graphical stores."""
    if user is None:
        try: os.unlink(POLKIT)
        except OSError: pass
        return
    ids = "timedate1|accounts\\.user-administration" + ("|packagekit|Flatpak" if ask else "")
    txt = 'polkit.addRule(function(action, subject) {\n  if (subject.user == %s && (/^org\\.freedesktop\\.(%s)/.test(action.id)%s)) return polkit.Result.NO;\n});\n' % (json.dumps(user), ids, ' || action.id.indexOf("io.snapcraft") == 0' if ask else "")
    try:
        with open(POLKIT) as f:
            if f.read() == txt: return
    except OSError: pass
    if os.path.isdir("/etc/polkit-1"):
        os.makedirs(os.path.dirname(POLKIT), exist_ok=True)
        with open(POLKIT, "w") as f: f.write(txt)
        os.chmod(POLKIT, 0o644)

def valid_pkg(p): return isinstance(p, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+._-]{0,100}", p) is not None
def install(pkg):
    """Installs one approved package with whatever this system uses."""
    if not valid_pkg(pkg): return False
    env = {**os.environ, "DEBIAN_FRONTEND": "noninteractive"}; tries = []
    if pkg.count(".") >= 2: tries.append(("flatpak", "install", "-y", "--system", "flathub", pkg))
    p = pkg.lower()
    for tool, args in (("apt-get", ("install", "-y", "--", p)), ("dnf", ("install", "-y", p)), ("zypper", ("--non-interactive", "install", p)), ("pacman", ("-S", "--noconfirm", "--needed", p))):
        if shutil.which(tool):
            if tool == "apt-get": run("apt-get", "update", timeout=300, env=env)
            tries.append((tool, *args)); break
    return any(run(*x, timeout=1800, env=env).returncode == 0 for x in tries)

def undo(user):
    """Puts back everything LinTime changed."""
    open_login()
    try: freeze(pwd.getpwnam(user).pw_uid, False)
    except KeyError: pass
    hosts([]); browsers(None); polkit(None, False); login_sign(False); family.lift()

def place():
    """Puts icons, menu entries, fonts and the service file where the system looks for them. Runs on install and at every start, so an update brings them too."""
    os.umask(0o022); share = ROOT + "/share"; files = {"lintime.service": "/etc/systemd/system/lintime.service"}; changed = set()
    for n in ("lintime", "lin-browser", "lin-calc"): files[n + ".desktop"] = f"/usr/share/applications/{n}.desktop"; files[n + ".svg"] = f"/usr/share/icons/hicolor/scalable/apps/{n}.svg"
    for n in os.listdir(share + "/fonts"): files["fonts/" + n] = "/usr/share/fonts/lintime/" + n
    if os.path.isdir("/usr/share/gnome-shell"):
        for n in os.listdir(share + "/gnome-extension"): files["gnome-extension/" + n] = "/usr/share/gnome-shell/extensions/lintime@lintime.web.app/" + n
        for n in os.listdir(share + "/gnome-login"): files["gnome-login/" + n] = f"/usr/share/gnome-shell/extensions/{LOGIN}/" + n
    for a, b in files.items():
        with open(f"{share}/{a}", "rb") as f: new = f.read()
        try:
            with open(b, "rb") as f: old = f.read()
        except OSError: old = None
        if new != old:
            os.makedirs(os.path.dirname(b), mode=0o755, exist_ok=True)
            with open(b + ".new", "wb") as f: f.write(new)
            os.chmod(b + ".new", 0o644); os.replace(b + ".new", b); changed.add(a.split("/")[0].split(".")[-1])
    for kind, cmd in (("service", ["systemctl", "daemon-reload"]), ("fonts", ["fc-cache", "-f", "/usr/share/fonts/lintime"]), ("svg", ["gtk-update-icon-cache", "-qf", "/usr/share/icons/hicolor"])):
        if kind in changed:
            try: subprocess.run(cmd, capture_output=True, timeout=60)
            except (OSError, subprocess.TimeoutExpired): pass
    if os.path.isdir("/usr/share/gnome-shell"): login_sign(True)
