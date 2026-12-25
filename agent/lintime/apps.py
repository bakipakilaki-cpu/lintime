"""Finds installed apps, their logos, and which app a running process belongs to."""
import base64, configparser, glob, hashlib, os, re, shlex, subprocess
from .common import enc

SYSTEM = ["/usr/share/applications", "/usr/local/share/applications", "/var/lib/flatpak/exports/share/applications", "/var/lib/snapd/desktop/applications"]
GENERIC = {"env", "sh", "bash", "dash", "zsh", "python", "python3", "perl", "ruby", "node", "java", "gjs", "flatpak", "snap", "bwrap", "sudo", "pkexec", "xdg-open", "gtk-launch", "gapplication", "dbus-launch", "wine", "mono", "electron", "exo-open", "systemctl", "kcmshell5", "kcmshell6"}
TERMINALS = {"gnome-terminal", "gnome-terminal-server", "kgx", "gnome-console", "ptyxis", "konsole", "xterm", "uxterm", "xfce4-terminal", "mate-terminal", "lxterminal", "qterminal", "tilix", "terminator", "alacritty", "kitty", "foot", "wezterm-gui", "ghostty", "st", "urxvt", "rxvt", "guake", "yakuake", "tilda", "cool-retro-term", "deepin-terminal", "io.elementary.terminal", "terminology", "sakura", "warp-terminal", "x-terminal-emulator", "cosmic-term", "blackbox", "rio", "hyper", "tabby"}
BROWSERS = {"firefox", "firefox-esr", "firefox-bin", "chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave", "brave-browser", "msedge", "microsoft-edge", "vivaldi", "vivaldi-bin", "opera", "librewolf", "epiphany"}

def _exec(line):
    try: parts = shlex.split(line)
    except ValueError: parts = line.split()
    if parts and os.path.basename(parts[0]) == "env": parts = [p for p in parts[1:] if "=" not in p]
    fp = None
    if len(parts) > 1 and os.path.basename(parts[0]) in ("flatpak", "snap") and parts[1] == "run":
        fp = next((p for p in parts[2:] if not p.startswith("-") and "@@" not in p), None); return set(), fp
    names = [os.path.basename(p) for p in parts if not p.startswith(("-", "%"))][:2]
    return {n for n in names[:1] + ([names[1]] if len(names) > 1 and names[0] in GENERIC else []) if n and n not in GENERIC}, fp

RUNNERS = re.compile(r"(python|perl|ruby|lua|php|gjs|node|java|mono|wine|bash|dash|zsh|fish|sh|env)[\d.]*(-console)?")  # they run other programs, so they say nothing about which app it is
def scan(home):
    """{key: app} for every visible app; app['own'] is True when it lives in the child's folder."""
    out = {}
    mine = [home + "/.local/share/applications", home + "/.local/share/flatpak/exports/share/applications"]
    for d in SYSTEM + mine:
        for path in glob.glob(d + "/**/*.desktop", recursive=True):
            p = configparser.RawConfigParser(strict=False, delimiters=("=",), interpolation=None); p.optionxform = str
            try:
                if os.path.getsize(path) > 200000: continue
                with open(path, encoding="utf-8", errors="replace") as f: p.read_file(f)
                e = p["Desktop Entry"]
            except (OSError, configparser.Error, KeyError): continue
            if e.get("Type", "Application") != "Application" or e.get("Hidden") == "true" or not e.get("Exec"): continue
            did = os.path.relpath(path, d).replace("/", "-")[:-8]; cats = set(e.get("Categories", "").split(";"))
            if did == "lintime" or did.startswith("org.gnome.Shell"): continue
            names, fp = _exec(e["Exec"])
            names = set() if did in ("lin-browser", "lin-calc") else {n for n in names if not RUNNERS.fullmatch(n.rsplit("/", 1)[-1])}
            app = {"id": did, "name": (e.get("Name") or did)[:120], "names": {e.get("Name[%s]" % l, "") for l in ("sr", "ru")} - {""}, "exec": names, "flatpak": fp, "wm": (e.get("StartupWMClass") or "").lower(), "icon": e.get("Icon", ""), "line": e["Exec"], "own": d in mine,
                   "terminal": "TerminalEmulator" in cats or bool(names & TERMINALS), "browser": "WebBrowser" in cats or bool(names & BROWSERS), "media": bool(cats & {"AudioVideo", "Video", "Player", "Game"}), "hidden": e.get("NoDisplay") == "true" or bool(cats & {"Settings", "Screensaver"}) or e.get("Terminal") == "true"}
            k = enc(did)
            if k in out and not out[k]["own"] and app["own"]: app["own"] = False  # a personal copy cannot replace a system app
            if k not in out: out[k] = app
    return out

def icon(name, home):
    """The app's logo as a small data: image, or '' when none is usable."""
    if not name: return ""
    found = [name] if name.startswith("/") else []
    if not found:
        for b in ("/usr/share/icons/hicolor", "/var/lib/flatpak/exports/share/icons/hicolor", home + "/.local/share/icons/hicolor", "/usr/share/icons/Adwaita", "/usr/share/icons/breeze", "/usr/share/icons/Yaru", "/usr/share/icons/Papirus"):
            for s in ("64x64", "48x48", "96x96", "128x128", "scalable", "256x256", "64", "48", "32x32"):
                found += glob.glob(f"{b}/{s}/apps/{glob.escape(name)}.png") + glob.glob(f"{b}/{s}/apps/{glob.escape(name)}.svg") + glob.glob(f"{b}/apps/{s}/{glob.escape(name)}.svg")
        found += [p for e in ("png", "svg") for p in glob.glob(f"/usr/share/pixmaps/{glob.escape(name)}.{e}")]
    for p in found:
        r = os.path.realpath(p)
        if not r.startswith(("/usr/", "/var/lib/", "/snap/", "/opt/")): continue  # never read files the child points us to
        try:
            if os.path.getsize(r) > 17000: continue
            with open(r, "rb") as f: b = f.read()
        except OSError: continue
        if b.startswith(b"\x89PNG"): return "data:image/png;base64," + base64.b64encode(b).decode()
        if b"<svg" in b[:3000]: return "data:image/svg+xml;base64," + base64.b64encode(b).decode()
    return ""

class Proc:
    __slots__ = ("state", "argv", "pid", "ppid", "names", "group", "exe", "start")
    def __init__(self, pid):
        self.pid = pid; d = f"/proc/{pid}/"
        with open(d + "stat") as f: s = f.read()
        tail = s[s.rindex(")") + 2:].split(); self.state, self.ppid, self.start = tail[0], int(tail[1]), tail[19]
        with open(d + "cmdline", "rb") as f: argv = [a.decode(errors="replace") for a in f.read().split(b"\0")[:3] if a]
        self.argv = argv
        try: self.exe = os.readlink(d + "exe").removesuffix(" (deleted)")
        except OSError: self.exe = ""
        self.names = {s[s.index("(") + 1:s.rindex(")")], os.path.basename(self.exe)}
        if argv: self.names.add(os.path.basename(argv[0].split(" ")[0]))
        if len(argv) > 1 and self.names & GENERIC: self.names.add(os.path.basename(argv[1]))
        self.names -= GENERIC | {""}
        try:
            with open(d + "cgroup") as f: self.group = f.read().rsplit("/", 1)[-1].strip()
        except OSError: self.group = ""

def processes(uid):
    out = {}
    for n in os.listdir("/proc"):
        if n.isdigit():
            try:
                if os.stat("/proc/" + n).st_uid == uid: out[int(n)] = Proc(int(n))
            except (OSError, ValueError): pass
    return out

SHELL = re.compile(r"(gnome-shell|gnome-session|gsd-|mutter|plasma|kwin|kded|ksmserver|startplasma|xfce4-|xfwm4|xfdesktop|xfsettingsd|cinnamon|csd-|mate-|marco|lxqt-|lxpanel|pcmanfm|openbox|tint2|dunst|budgie|cosmic-|sway|waybar|Hyprland|Xorg|Xwayland|Xvfb|ibus|fcitx|pipewire|wireplumber|pulseaudio|dbus|systemd|\(sd-pam|at-spi|xdg-|gvfs|gcr|dconf|tracker|localsearch|evolution-|goa-|polkit|WebKit)")
SCRIPT = re.compile(r"(python|perl|ruby|node|java|gjs|bash|dash|sh|zsh|ksh|fish|busybox|lua|php|wine|electron|env)[\d.]*$")
def system_file(path):
    """Installed by the system: the child could not have put it there or changed it."""
    try: s = os.stat(path)
    except OSError: return False
    return s.st_uid == 0 and not s.st_mode & 0o022
def is_shell(p): return SHELL.match(os.path.basename(p.exe)) is not None and system_file(f"/proc/{p.pid}/exe")
def by_program(p, apps):
    n = {os.path.basename(p.exe)}
    if SCRIPT.match(os.path.basename(p.exe)) and len(p.argv) > 1: n.add(os.path.basename(p.argv[1]))
    if n & (BROWSERS | TERMINALS): return "?"
    return next((k for k, a in apps.items() if n & a["exec"]), None)
def permitted(p, procs, apps, keys):
    """May this process run while everything else is paused? Names and scopes can be faked, so the program itself is checked too."""
    if owner(p, procs, apps) not in keys or by_program(p, apps) not in (None, *keys) or not system_file(f"/proc/{p.pid}/exe"): return False
    return not SCRIPT.match(os.path.basename(p.exe)) or len(p.argv) > 1 and p.argv[1].startswith("/") and system_file(p.argv[1])
def command(line):
    try: return [x for x in shlex.split(line) if not x.startswith(("%", "@@"))]
    except ValueError: return []

def unescape(g): return re.sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), g)

def owner(p, procs, apps):
    """The key of the app a process belongs to: by its systemd scope, its program, then its parents."""
    seen = 0
    while p and seen < 12:
        g = unescape(p.group)
        for k, a in apps.items():
            if (a["flatpak"] and (f"-{a['flatpak']}-" in g or g.startswith(f"snap.{a['flatpak']}."))) or re.fullmatch(rf"app-(?:.*-)?{re.escape(a['id'])}(?:@.*|-\d+)?\.(?:scope|service)", g) or p.names & a["exec"]: return k
        p = procs.get(p.ppid); seen += 1
    return None

def by_window(cls, apps):
    c = (cls or "").lower()
    for k, a in apps.items():
        if c and c in (a["wm"], a["id"].lower(), (a["flatpak"] or "").lower()): return k
    for k, a in apps.items():
        if c and (c in {x.lower() for x in a["exec"]} or c == a["name"].lower()): return k
    return None

def fingerprint(path): return hashlib.sha256(path.encode()).hexdigest()[:10]
