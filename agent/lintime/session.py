"""Runs inside the child's session, as the child: sees the active window and shows LinTime's windows."""
import base64, configparser, ctypes, glob, json, os, re, shutil, sqlite3, subprocess, tempfile, threading, time
from urllib.parse import urlsplit
from .common import call, set_lang, t
from . import ui
HOME = os.path.expanduser("~")
def out(*a, timeout=3):
    try: return subprocess.run(a, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired): return ""

# ---- the active window
class Windows:
    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib; self.wayland = bool(os.environ.get("WAYLAND_DISPLAY")) and os.environ.get("XDG_SESSION_TYPE") != "x11"; self.desk = os.environ.get("XDG_CURRENT_DESKTOP", "").upper(); self.kde = None
        try: self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        except GLib.Error: self.bus = None
        if self.wayland and "GNOME" in self.desk: [out("gnome-extensions", "enable", x + "@lintime.web.app") for x in ("lintime", "lintime-login")]
        if self.wayland and "KDE" in self.desk and self.bus: self.kwin()
        try: self.xss = ctypes.CDLL("libXss.so.1"); self.x = ctypes.CDLL("libX11.so.6")
        except OSError: self.xss = None
        self.xd = None
    def dbus(self, name, path, iface, method, args=None):
        if not self.bus: return None
        try: return self.bus.call_sync(name, path, iface, method, args, None, self.Gio.DBusCallFlags.NO_AUTO_START, 1500, None).unpack()
        except self.GLib.Error: return None
    def kwin(self):
        xml = "<node><interface name='rs.lintime.Session'><method name='Window'><arg type='s' direction='in'/><arg type='s' direction='in'/><arg type='s' direction='in'/></method></interface></node>"
        def got(c, s, p, i, m, a, inv): self.kde = a.unpack(); inv.return_value(None)
        self.bus.register_object("/", self.Gio.DBusNodeInfo.new_for_xml(xml).interfaces[0], got, None, None); self.Gio.bus_own_name_on_connection(self.bus, "rs.lintime.Session", 0, None, None)
        js = 'let last=null;function send(){const w=workspace.activeWindow||workspace.activeClient;callDBus("rs.lintime.Session","/","rs.lintime.Session","Window",String(w?w.resourceClass:""),String(w?w.caption:""),String(w?w.pid:0));}\nfunction hook(){const w=workspace.activeWindow||workspace.activeClient;if(w&&w!==last){last=w;w.captionChanged.connect(send);}send();}\n(workspace.windowActivated||workspace.clientActivated).connect(hook);hook();'
        self.js = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False); self.js.write(js); self.js.close(); V = self.GLib.Variant
        self.dbus("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "unloadScript", V("(s)", ("lintime",))); self.dbus("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "loadScript", V("(ss)", (self.js.name, "lintime"))); self.dbus("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting", "start")
    def active(self):
        """(class, title, pid) of the window in front, or empty values when the desktop will not say."""
        if self.wayland:
            if "GNOME" in self.desk:
                r = self.dbus("org.gnome.Shell", "/rs/lintime/Shell", "rs.lintime.Shell", "Active"); return tuple(r) if r else ("", "", 0)
            if self.kde: return self.kde[0], self.kde[1], int(self.kde[2] or 0)
            try:
                if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"): w = json.loads(out("hyprctl", "activewindow", "-j") or "{}"); return w.get("class", ""), w.get("title", ""), w.get("pid", 0)
                if os.environ.get("SWAYSOCK"):
                    def find(n): return n if n.get("focused") and n.get("pid") else next((f for c in n.get("nodes", []) + n.get("floating_nodes", []) if (f := find(c))), None)
                    w = find(json.loads(out("swaymsg", "-t", "get_tree") or "{}")) or {}; return w.get("app_id") or (w.get("window_properties") or {}).get("class", ""), w.get("name") or "", w.get("pid", 0)
            except ValueError: pass
            return "", "", 0
        m = re.search(r"0x[0-9a-f]+", out("xprop", "-root", "_NET_ACTIVE_WINDOW"))
        if not m or m[0] == "0x0": return "", "", 0
        p = out("xprop", "-id", m[0], "WM_CLASS", "_NET_WM_NAME", "WM_NAME", "_NET_WM_PID"); c = re.search(r'WM_CLASS.*?= .*"(.*)"', p); n = re.search(r'_NET_WM_NAME.*?= "(.*)"', p) or re.search(r'\nWM_NAME.*?= "(.*)"', p); i = re.search(r"_NET_WM_PID.*?= (\d+)", p)
        return c[1] if c else "", re.sub(r"\\(.)", r"\1", n[1]) if n else "", int(i[1]) if i else 0
    def idle(self):
        for a in (("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime"), ("org.kde.screensaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime")):
            if a[0].split(".")[1].upper() in self.desk and (r := self.dbus(*a)): return r[0] / 1000
        if self.xss and not self.wayland:
            class Info(ctypes.Structure): _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int), ("til", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("mask", ctypes.c_ulong)]
            self.x.XOpenDisplay.restype = ctypes.c_void_p; self.x.XDefaultRootWindow.restype = ctypes.c_ulong; self.x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]; self.xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
            self.xd = self.xd or self.x.XOpenDisplay(None); i = Info()
            if self.xd and self.xss.XScreenSaverQueryInfo(self.xd, self.x.XDefaultRootWindow(self.xd), ctypes.byref(i)): return i.idle / 1000
        return 0
    def picture(self):
        """A smaller JPEG of the screen, taken only while a parent is watching."""
        from gi.repository import GdkPixbuf
        pb = None
        if not self.wayland: r = ui.Gdk.get_default_root_window(); pb = ui.Gdk.pixbuf_get_from_window(r, 0, 0, r.get_width(), r.get_height())
        else:
            with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as d:
                f = d + "/s.png"
                if "GNOME" in self.desk: self.dbus("org.gnome.Shell", "/rs/lintime/Shell", "rs.lintime.Shell", "Shot", self.GLib.Variant("(s)", (f,)))
                elif "KDE" in self.desk: out("spectacle", "-b", "-n", "-f", "-o", f, timeout=8)
                else: out("grim", f, timeout=8)
                for _ in range(20):
                    try: pb = GdkPixbuf.Pixbuf.new_from_file(f); break
                    except self.GLib.Error: time.sleep(.1)
        if not pb: return None
        w = min(1100, pb.get_width()); pb = pb.scale_simple(w, max(1, pb.get_height() * w // pb.get_width()), GdkPixbuf.InterpType.BILINEAR)
        for q in ("60", "40", "20"):
            b = base64.b64encode(pb.save_to_bufferv("jpeg", ["quality"], [q])[1]).decode()
            if len(b) < 380000: return "data:image/jpeg;base64," + b

# ---- which website a browser window shows: match its title with the browser's own history
SUFFIX = re.compile(r"\s+[—–-]\s+(Mozilla Firefox( Private Browsing| ESR)?|Firefox|LibreWolf|Google Chrome|Chromium|Brave|Microsoft\S* Edge|Vivaldi|Opera)$")
FF = [".mozilla/firefox", ".config/mozilla/firefox", "snap/firefox/common/.mozilla/firefox", ".var/app/org.mozilla.firefox/.mozilla/firefox", ".var/app/org.mozilla.firefox/config/mozilla/firefox", ".librewolf"]
CR = [".config/google-chrome", ".config/chromium", ".config/BraveSoftware/Brave-Browser", ".config/microsoft-edge", ".config/vivaldi", "snap/chromium/common/chromium", ".var/app/com.google.Chrome/config/google-chrome", ".var/app/org.chromium.Chromium/config/chromium", ".var/app/com.brave.Browser/config/BraveSoftware/Brave-Browser"]
class Sites:
    def __init__(self): self.title = None; self.host = ""; self.tries = 0; self.next = 0
    def look(self, title):
        m = SUFFIX.search(title or "")
        if not m: return ""
        name = title[:m.start()]
        if name != self.title: self.title, self.host, self.tries, self.next = name, "", 0, 0
        if not self.host and self.tries < 6 and time.monotonic() >= self.next: self.tries += 1; self.next = time.monotonic() + 3 * self.tries; self.host = self.find(name)
        return self.host
    def find(self, name):
        dbs = [(p, "SELECT url FROM moz_places WHERE title=? ORDER BY last_visit_date DESC LIMIT 1") for d in FF for p in glob.glob(f"{HOME}/{d}/*/places.sqlite")] + [(p, "SELECT url FROM urls WHERE title=? ORDER BY last_visit_time DESC LIMIT 1") for d in CR for p in glob.glob(f"{HOME}/{d}/*/History")]
        def age(p): return max(os.path.getmtime(x) for x in (p, p + "-wal") if os.path.exists(x))
        for p, q in sorted((x for x in dbs if os.path.exists(x[0])), key=lambda x: -age(x[0]))[:3]:
            try:
                with tempfile.TemporaryDirectory(dir=os.environ.get("XDG_RUNTIME_DIR")) as d:
                    for e in ("", "-wal"):
                        if os.path.exists(p + e) and os.path.getsize(p + e) < 150_000_000: shutil.copyfile(p + e, d + "/h" + e)
                    c = sqlite3.connect(d + "/h")
                    try: r = c.execute(q, (name,)).fetchone()
                    finally: c.close()
                h = urlsplit(r[0]).hostname if r and r[0].startswith("http") else None
                if h: return h
            except (OSError, sqlite3.Error, ValueError): pass
        return ""

def main():
    os.environ.setdefault("NO_AT_BRIDGE", "1")
    if os.environ.get("DISPLAY"): os.environ["GDK_BACKEND"] = "x11"  # on Wayland only an X11 window may stay on top and cover the screen
    ui.gtk(); G = ui.GLib; win, sites, lock, tag = Windows(), Sites(), ui.Lock(), ui.Tag(); pill = ui.Pill(); st = {"shot": 0, "busy": False, "bad": 0}
    def notify(text): win.dbus("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify", G.Variant("(susssasa{sv}i)", ("LinTime", 0, "lintime", "LinTime", text, [], {}, 8000))) or out("notify-send", "-a", "LinTime", "LinTime", text)
    def tick():
        try: step()
        except Exception: import traceback; traceback.print_exc()  # one bad moment must not stop the clock for the rest of the day
        return True
    def step():
        try: cls, title, pid = win.active() if not lock.wins or not lock.covering() else ("", "", 0)
        except Exception: cls, title, pid = "", "", 0
        try: s = call("report", timeout=3, cls=cls, pid=pid, site=sites.look(title), idle=win.idle(), overlay=lock.covering())
        except (OSError, ValueError):
            st["bad"] += 1
            if st["bad"] > 30: ui.Gtk.main_quit()  # the service is gone; it starts us again when it returns
            return
        st["bad"] = 0
        if "used" not in s: return
        set_lang(s["lang"])
        for n in s.get("notes", []): notify(n)
        if s.get("cover"): lock.show(s); (not lock.covering()) and lock.hold()
        elif lock.wins: lock.hide()
        pill.show(bool(s["lock"]) and s["limited"] and not s.get("cover") and bool(os.environ.get("DISPLAY")))
        tag.show(s["viewing"])
        if s["viewing"]:
            try:
                f = win.picture()
                if f: call("frame", timeout=5, data=f)
            except Exception as e: print("screen:", e, flush=True)
    G.timeout_add(2000, tick); tick(); ui.Gtk.main(); return 0
