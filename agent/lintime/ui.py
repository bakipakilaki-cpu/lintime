"""Windows on the child's computer, drawn with GTK 3."""
import os, re, subprocess, time
from .common import call, dur, set_lang, t
CSS = b"""
.lt{background:#edf1ef;color:#12211a;font-family:Onest,'Noto Sans',sans-serif;font-size:16px}
.lt label{color:#12211a}.lt .mut{color:#4a5a52}.lt .huge{font-size:46px;font-weight:700}.lt .h1{font-size:28px;font-weight:700}.lt .h2{font-size:20px;font-weight:700}.lt .err{color:#a3261e;font-weight:600}
.lt .sheet{background:#fff;border:1px solid #d3dcd7;border-radius:10px;padding:18px 20px}
.lt button{background:#fff;color:#12211a;border:1px solid #8a9a91;border-radius:6px;padding:9px 18px;font-weight:600;box-shadow:none;text-shadow:none}.lt button label{color:inherit}.lt button:hover{background:#f1f5f3}
.lt button.pri{background:#0b5d3b;color:#fff;border-color:#0b5d3b}.lt button.pri label{color:#fff}
.lt entry,.lt combobox button{background:#fff;color:#12211a;border:1px solid #7d8d84;border-radius:6px;min-height:40px;padding:2px 12px;box-shadow:none}
.lt progressbar trough{min-height:18px;background:#e1e8e4;border:0;border-radius:3px}.lt progressbar progress{min-height:18px;background:#0b5d3b;border:0;border-radius:3px}
.lt .side{background:#0b5d3b;padding:34px 30px}.lt .side label{color:#fff}
.lk{background:#073f28;color:#fff;font-family:Onest,'Noto Sans',sans-serif;font-size:18px}.lk label{color:#fff}.lk .big{font-size:52px;font-weight:700}.lk .h2{font-size:20px;font-weight:700}.lk .sub{font-size:20px;color:#ddede4}
.lk button{background:transparent;color:#fff;border:1px solid #a9c7b7;border-radius:6px;padding:11px 20px;font-weight:600;box-shadow:none;text-shadow:none}.lk button label{color:inherit}.lk button.lime{background:#b4f05a;border-color:#b4f05a;color:#12211a}.lk button.lime label{color:#12211a}
.lk entry{background:#fff;color:#12211a;border-radius:6px;min-height:46px;padding:0 14px}.lk .warn{color:#c9f584;font-weight:600}
.dk{background:#073f28;color:#fff;font-family:Onest,'Noto Sans',sans-serif;font-size:18px}.dk label{color:#fff}.dk .big{font-size:52px;font-weight:700;letter-spacing:-1px}.dk .sub{font-size:20px;color:#ddede4}.dk .h2{font-size:19px;font-weight:700}.dk .warn{color:#c9f584;font-weight:600}
.dk button{background:rgba(7,63,40,.85);color:#fff;border:1px solid #a9c7b7;border-radius:6px;padding:9px 18px;font-weight:600;box-shadow:none;text-shadow:none}.dk button label{color:inherit}.dk button:hover{background:#0e5638}
.dk button.app{background:#0a4a2f;border:1px solid #2f7a58;border-radius:14px;padding:18px 10px 14px}.dk button.app:hover{background:#0e5638}
.dk .bar{background:#052e1d;padding:8px 18px}.dk .bar button.run{background:#0b5d3b;border:0;border-bottom:3px solid #b4f05a;border-radius:6px 6px 0 0;padding:6px 14px 6px 8px}.dk .clock{font-size:22px;font-weight:600}
.dk .code{background:#fff;border-radius:10px;padding:20px 22px}.dk .code label{color:#12211a}.dk .code .warn{color:#a3261e}.dk .code button.lime{background:#0b5d3b;border-color:#0b5d3b}.dk entry{background:#fff;color:#12211a;border:1px solid #7d8d84;border-radius:6px;min-height:44px;padding:0 14px}
.pill button{background:#052e1d;color:#fff;border:1px solid #a9c7b7;border-radius:8px;padding:8px 16px;font:600 15px Onest,'Noto Sans';box-shadow:none;text-shadow:none}.pill button label{color:#fff}
.lt .tools{background:#fff;border-bottom:1px solid #d3dcd7;padding:9px 12px}.lt .tools button{border:0;padding:11px;background:transparent}.lt .tools button:hover{background:#e1e8e4}.lt .tools entry{min-height:42px;border-radius:0 8px 8px 0;border-left:0}.lt .tools entry.solo{border-radius:8px;border-left:1px solid #7d8d84}
.lt .on,.lt .no{font-size:15px;font-weight:600;padding:0 12px;border:1px solid #7d8d84;border-right:0;border-radius:8px 0 0 8px}.lt .on{background:#c9f584}.lt .no{background:#f7ddd9;color:#7c1b15}
.lt button.site{border-color:#d3dcd7;border-radius:10px;padding:14px 16px}.lt button.site:hover{border-color:#0b5d3b;background:#fff}.lt .name{font-size:18px;font-weight:600}.lt .t0,.lt .t1,.lt .t2,.lt .t3,.lt .t4,.lt .t5{color:#fff;font-size:20px;font-weight:700;border-radius:10px;min-width:50px;min-height:50px}.lt .t0{background:#33423a}.lt .t1{background:#9a5b00}.lt .t2{background:#0b6b4f}.lt .t3{background:#1f3a5f}.lt .t4{background:#8a2c7a}.lt .t5{background:#3e4a9a}.lt .title{font-size:44px;font-weight:700;letter-spacing:-1px}.lt .mark{background:#c9f584;padding:0 8px}
.lt .screen{background:#073f28;border-radius:10px;padding:16px 20px}.lt .screen .line{color:#c4dccf;font-size:19px}.lt .screen .now{color:#fff;font-size:48px;font-weight:600}
.lt button.key{font-size:25px;font-weight:500;border-color:#c5d0ca;border-radius:8px;padding:4px}.lt button.op{background:#0b5d3b;color:#fff;border-color:#0b5d3b}.lt button.op:hover{background:#127048}.lt button.fn{background:#e1e8e4}.lt button.eq{background:#b4f05a;border-color:#7fae36;font-weight:700}
.lt .book{background:#fff;border-right:1px solid #d3dcd7;padding-top:14px}.lt .row{border:0;border-bottom:1px solid #dce6f2;border-radius:0;min-height:46px;padding:0 24px;font-size:18px;font-weight:400}.lt .row .b{font-weight:700}.lt button.flat{border:0;padding:4px;color:#0b5d3b}
.tag{background:#c9f584;border-radius:0}.tag label{color:#12211a;font-weight:700;font-size:15px;padding:7px 14px}
.lk spinbutton,.dk spinbutton,.lt spinbutton{background:#fff;color:#12211a;border:1px solid #7d8d84;border-radius:6px;min-height:42px;box-shadow:none}.lk spinbutton entry,.dk spinbutton entry,.lt spinbutton entry{background:transparent;border:0;min-height:40px;padding:0 10px}.lk spinbutton button,.dk spinbutton button,.lt spinbutton button{background:transparent;color:#12211a;border:0;border-left:1px solid #d3dcd7;border-radius:0;padding:0 11px}
"""
Gtk = Gdk = GLib = None
def gtk():
    global Gtk, Gdk, GLib
    if Gtk is None:
        import gi
        gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk as d, GLib as l, Gtk as g
        if not g.init_check()[0]: raise RuntimeError("no display")
        Gtk, Gdk, GLib = g, d, l; p = g.CssProvider(); p.load_from_data(CSS); g.StyleContext.add_provider_for_screen(d.Screen.get_default(), p, 900)
        GLib.set_prgname("lintime"); g.Window.set_default_icon_name("lintime")
    return Gtk
def label(text="", cls=None, wrap=True, x=0):
    w = Gtk.Label(label=text, xalign=x); w.set_line_wrap(wrap)
    if cls: w.get_style_context().add_class(cls)
    return w
def box(vertical=True, gap=12, *kids):
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap)
    for k in kids: b.pack_start(k, False, False, 0)
    return b
def button(text, fn, cls=None):
    b = Gtk.Button(label=text); b.connect("clicked", lambda *_: fn())
    if cls: b.get_style_context().add_class(cls)
    return b
def styled(w, *cls):
    for c in cls: w.get_style_context().add_class(c)
    return w
def logo(size):
    a = Gtk.DrawingArea(); a.set_size_request(size, size); a.set_halign(Gtk.Align.START)
    def draw(_, c):
        k = size / 40; c.scale(k, k); c.set_line_width(2.4); c.set_source_rgb(1, 1, 1); c.arc(20, 20, 16.5, 0, 6.2832); c.stroke()
        c.set_source_rgb(.706, .941, .353); c.set_line_width(2.8); c.set_line_cap(1); c.set_line_join(1); c.move_to(11.5, 13); c.line_to(20, 20); c.line_to(11.5, 27); c.stroke(); c.move_to(23.4, 27); c.line_to(29.3, 27); c.stroke()
    a.connect("draw", draw); return a
def ask(kind, out, **kw):
    try: r = call("ask", type=kind, **kw)
    except OSError: out.set_text(t("off")); return False
    if r.get("ok"): out.set_text(t("asked", dur(kw["minutes"])) if "minutes" in kw else t("sent")); return True
    out.set_text(t({"no_ask": "no_ask", "bad_pkg": "bad_pkg", "too_many": "too_many"}.get(r.get("error"), "off"))); return False

def asker(out, target=lambda: None, cls="pri"):
    """Quick amounts, and a field for any other amount. The parent still has to say yes."""
    def send(m):
        if m < 1: out.set_text(t("pick")); return
        x = target(); ask("more", out, kind=x[0], key=x[1], minutes=m) if x else ask("time", out, minutes=m)
    h = Gtk.SpinButton.new_with_range(0, 12, 1); m = Gtk.SpinButton.new_with_range(0, 59, 5); go = lambda: (h.update(), m.update(), send(min(720, h.get_value_as_int() * 60 + m.get_value_as_int())))
    for s, u in ((h, "h"), (m, "m")): s.set_width_chars(2); s.set_numeric(True); s.get_accessible().set_name(t(u))
    return box(True, 10, box(False, 10, *[button(dur(x), lambda x=x: send(x)) for x in (15, 30, 60)]), label(t("own_time")), box(False, 8, h, label(t("h")), m, label(t("m")), button(t("send"), go, cls)))

class Lock:
    """Covers every monitor while the computer is locked."""
    def __init__(self): self.wins = []; self.why = None; self.clock = self.bar = self.entry = None
    def show(self, s):
        self.tick(s)
        if self.why == (s["lock"], s["lang"], s["allowed"], s["lin"], s["limited"]) and self.wins: return
        self.hide(); self.why = (s["lock"], s["lang"], s["allowed"], s["lin"], s["limited"]); d = Gdk.Display.get_default()
        for i in range(d.get_n_monitors()):
            w = Gtk.Window(title="LinTime"); styled(w, "dk" if s["limited"] else "lk"); w.set_decorated(False); w.set_keep_above(True); w.set_skip_taskbar_hint(True); w.stick(); w.connect("delete-event", lambda *_: True)
            g = d.get_monitor(i).get_geometry(); w.move(g.x, g.y); w.set_default_size(g.width, g.height)
            if i == 0: w.add(self.desktop(s) if s["limited"] else self.body(s, g.width)); self.tick(s)
            w.show_all(); w.fullscreen_on_monitor(Gdk.Screen.get_default(), i); self.wins.append(w)
        GLib.timeout_add(400, self.hold)
    def body(self, s, width):
        big, sub = self.words(s)
        left = box(True, 22, logo(130), label(big, "big"), label(sub, "sub")); left.set_size_request(min(480, width - 80), -1)
        for c in left.get_children()[1:]: c.set_max_width_chars(26 if c is left.get_children()[1] else 44)
        right = box(True, 14); right.set_size_request(min(400, width - 80), -1); right.set_valign(Gtk.Align.CENTER); left.set_valign(Gtk.Align.CENTER)
        if s["allowAsk"]: self.more(s, right); right.pack_start(Gtk.Separator(), False, False, 0)
        self.code(right, "")
        f = box(False, 70, left, right) if width >= 1000 else box(True, 36, left, right)
        f.set_halign(Gtk.Align.CENTER); f.set_valign(Gtk.Align.CENTER); return f
    def hold(self):
        if not self.wins: return False
        w = self.wins[0]; w.present()
        if "X11" in type(Gdk.Display.get_default()).__name__ and w.get_window():
            from gi.repository import GdkX11
            w.get_window().raise_(); w.get_window().focus(GdkX11.x11_get_server_time(w.get_window()))  # a real time, or the window manager keeps the paused app focused
            Gdk.Display.get_default().get_default_seat().grab(w.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None)
        if self.entry and self.entry.get_mapped(): self.entry.grab_focus()
        return False
    def hide(self):
        if self.wins and "X11" in type(Gdk.Display.get_default()).__name__: Gdk.Display.get_default().get_default_seat().ungrab()
        for w in self.wins: w.destroy()
        self.wins = []; self.why = None; self.clock = self.bar = self.entry = None
    def covering(self): return bool(self.wins) and any(w.is_active() or w.has_toplevel_focus() for w in self.wins)

    def words(self, s):
        a, b = {"time": (dur(s["limit"] / 60), s["next"]), "hours": (s["from"], s["to"]), "manual": (None, None), "school": (s.get("school"), None)}[s["lock"]]
        return t("t_" + s["lock"]), t("d_school_all") if s["lock"] == "school" and not a else t("d_next", a) if s["lock"] == "hours" and a == b else t("d_" + s["lock"], a, b)
    def more(self, s, right):
        out = label("", "warn"); row = asker(out, cls="lime"); wait = [r for r in s["waiting"] if r["type"] == "time"]
        if wait: out.set_text(t("asked", dur(wait[0]["minutes"])))
        for w in (label(t("ask_more"), "h2"), row, out): right.pack_start(w, False, False, 0)
    def code(self, right, cls):
        e = Gtk.Entry(visibility=False, input_purpose=Gtk.InputPurpose.PASSWORD); msg = label("", "warn")
        def send():
            try: r = call("code", code=e.get_text())
            except OSError: r = {"error": "off"}
            e.set_text(""); msg.set_text("" if r.get("ok") else t("wait", r["seconds"]) if r.get("error") == "wait" else t("bad_code" if r.get("error") == "bad_code" else "off"))
        e.connect("activate", lambda *_: send()); lb = label(t("parent_here"), "h2"); lb.set_mnemonic_widget(e); self.entry = e
        for w in (lb, e, button(t("unlock"), send, "lime"), msg): right.pack_start(w, False, False, 0)
    def desktop(self, s):
        """Lin Desktop: what a child gets when time is up or school mode runs. Only always allowed things are here."""
        big, sub = self.words(s); f = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, min_children_per_line=2, column_spacing=14, row_spacing=14, homogeneous=True, halign=Gtk.Align.START); self.names = {}
        for k, name, ic in ([["lin-browser", "Lin Browser", "lin-browser"]] if s["lin"] else []) + s["allowed"]:
            self.names[k] = (name, ic); lb = label(name, x=.5); lb.set_max_width_chars(13); lb.set_justify(Gtk.Justification.CENTER); b = Gtk.Button(); v = box(True, 14, picture(ic, 72), lb); b.add(v); b.set_size_request(154, 158); styled(b, "app"); b.connect("clicked", lambda _, k=k: self.open(k)); f.add(b)
        page = box(True, 30, box(True, 8, label(big, "big"), label(sub, "sub")), box(True, 14, label(t("works"), "h2"), f)); page.set_margin_start(64); page.set_margin_end(64); page.set_margin_top(56); page.set_margin_bottom(20)
        if s["allowAsk"] and s["lock"] in ("time", "hours"): m = box(True, 12); self.more(s, m); page.pack_start(m, False, False, 0)
        sheet = styled(box(True, 12), "code"); self.code(sheet, ""); sheet.set_size_request(420, -1); sheet.set_halign(Gtk.Align.START); rv = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.CROSSFADE); rv.add(sheet); page.pack_start(rv, False, False, 0)
        sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER); sc.add(page); art = Gtk.DrawingArea()
        def draw(w, c):
            W, H = w.get_allocated_width(), w.get_allocated_height(); k = H * 1.02 / 40; c.translate(W - 31 * k, H / 2 - 20 * k); c.scale(k, k); c.set_line_cap(1); c.set_line_join(1); c.set_line_width(2.2); c.set_source_rgb(.055, .353, .224); c.arc(20, 20, 17, 0, 6.2832); c.stroke()
            c.set_source_rgb(.082, .42, .27); c.set_line_width(2.8); c.move_to(11.3, 12.7); c.line_to(20, 20); c.line_to(11.3, 27.3); c.stroke(); c.move_to(23.4, 27.3); c.line_to(29.5, 27.3); c.stroke()
        art.connect("draw", draw); ov = Gtk.Overlay(); ov.add(art); ov.add_overlay(sc)
        self.bar = box(False, 10); self.clock = label("", "clock", wrap=False); foot = styled(box(False, 14, logo(38)), "bar"); foot.pack_start(self.bar, True, True, 0)
        def parent(): rv.set_reveal_child(not rv.get_reveal_child()); rv.get_reveal_child() and self.entry.grab_focus()
        foot.pack_end(self.clock, False, False, 6); foot.pack_end(button(t("parent_btn"), parent), False, False, 0)
        o = box(True, 0); o.pack_start(ov, True, True, 0); o.pack_end(foot, False, False, 0); self.shown = None; return o
    def tick(self, s):
        if not getattr(self, "clock", None): return
        self.clock.set_text(time.strftime("%H:%M"))
        if self.shown == s["running"]: return
        self.shown = s["running"]
        for c in self.bar.get_children(): c.destroy()
        for k in s["running"]:
            if k in self.names: b = Gtk.Button(); b.add(box(False, 9, picture(self.names[k][1], 26), label(self.names[k][0], wrap=False))); styled(b, "run"); b.connect("clicked", lambda _, k=k: self.open(k)); self.bar.pack_start(b, False, False, 0)
        self.bar.show_all()
    def open(self, k):
        try: r = call("open", key=k)
        except OSError: return
        if not r.get("ok"): return
        self.hide(); tries = [0]
        def front():  # a new window may open behind the others, so it is brought forward as soon as it exists
            tries[0] += 1
            try: return not raise_window(call("pids", key=k).get("pids") or []) and tries[0] < 25
            except OSError: return False
        front() and GLib.timeout_add(400, front)

def picture(name, size):
    """An app's logo from the icon theme or a file, else a plain tile."""
    from gi.repository import GdkPixbuf
    try: p = GdkPixbuf.Pixbuf.new_from_file_at_scale(name, size, size, True) if name.startswith("/") else Gtk.IconTheme.get_default().load_icon(name or "x", size, Gtk.IconLookupFlags.FORCE_SIZE)
    except GLib.Error:
        try: p = Gtk.IconTheme.get_default().load_icon("application-x-executable", size, Gtk.IconLookupFlags.FORCE_SIZE)
        except GLib.Error: return Gtk.DrawingArea()
    return Gtk.Image.new_from_pixbuf(p)
def raise_window(pids):
    """Brings an app that is already open to the front. True when its window was found."""
    if not pids: return False
    if os.environ.get("WAYLAND_DISPLAY"):
        try:
            from gi.repository import Gio
            if Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.gnome.Shell", "/rs/lintime/Shell", "rs.lintime.Shell", "Raise", GLib.Variant("(ai)", (pids,)), None, Gio.DBusCallFlags.NO_AUTO_START, 1500, None).unpack()[0]: return True
        except (GLib.Error, IndexError): pass
    if "X11" not in type(Gdk.Display.get_default()).__name__: return False
    from gi.repository import GdkX11
    out = lambda *a: subprocess.run(a, capture_output=True, text=True, timeout=3).stdout; d = Gdk.Display.get_default()
    for x in reversed(re.findall(r"0x[0-9a-f]+", out("xprop", "-root", "_NET_CLIENT_LIST_STACKING"))):
        m = re.search(r"= (\d+)", out("xprop", "-id", x, "_NET_WM_PID")); w = GdkX11.X11Window.foreign_new_for_display(d, int(x, 16)) if m and int(m[1]) in pids else None
        if w: w.raise_(); w.focus(GdkX11.x11_get_server_time(Gdk.get_default_root_window())); return True
    return False

class Pill:
    """The way back to Lin Desktop from an always allowed app."""
    def __init__(self): self.w = None
    def show(self, on):
        if on and not self.w:
            w = Gtk.Window(type=Gtk.WindowType.POPUP); styled(w, "pill"); w.add(button("▲  Lin Desktop", lambda: call("home"))); w.show_all(); g = Gdk.Display.get_default().get_monitor(0).get_geometry(); a, b = w.get_size(); w.move(g.x + g.width - a - 16, g.y + g.height - b - 16); self.w = w
        elif on: self.w.get_window() and self.w.get_window().raise_()
        elif self.w: self.w.destroy(); self.w = None

class Tag:
    """The label the child always sees while a parent watches the screen."""
    def __init__(self): self.w = None
    def show(self, on):
        if on and not self.w:
            w = Gtk.Window(type=Gtk.WindowType.POPUP if "X11" in type(Gdk.Display.get_default()).__name__ else Gtk.WindowType.TOPLEVEL); styled(w, "tag"); w.set_keep_above(True); w.set_decorated(False); w.set_accept_focus(False); w.set_title(t("viewing")); w.add(label(t("viewing"), wrap=False)); w.show_all()
            g = Gdk.Display.get_default().get_monitor(0).get_geometry(); w.move(g.x + (g.width - w.get_size()[0]) // 2, g.y); self.w = w
        elif not on and self.w: self.w.destroy(); self.w = None

def bars(week):
    a = Gtk.DrawingArea(); a.set_size_request(320, 170); top = max([3600] + [v for _, v in week]); names = t("days").split()
    def draw(w, c):
        W, H = w.get_allocated_width(), w.get_allocated_height(); step = W / 7; c.select_font_face("Noto Sans"); 
        for i, (d, v) in enumerate(week):
            h = max(2, v / top * (H - 48)); x = i * step + step * .15; bw = min(44, step * .7); x += (step * .7 - bw) / 2
            c.set_source_rgb(*((.043, .365, .231) if i == 6 else (.616, .722, .667))); c.rectangle(x, H - 24 - h, bw, h); c.fill(); c.set_source_rgb(.07, .13, .1)
            for txt, y, size in ((names[d], H - 7, 13), (f"{v // 3600}:{v // 60 % 60:02d}", H - 30 - h, 12)): c.set_font_size(size); e = c.text_extents(txt); c.move_to(x + bw / 2 - e[2] / 2, y); c.show_text(txt)
    a.connect("draw", draw); return a

def open_time():
    """The child's own page: what is left, what was used, and asking for more."""
    try: s = call("status")
    except OSError: s = None
    gtk()
    if not s or "used" not in s:
        d = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE, text=t("off")); d.run(); return 1
    set_lang(s["lang"]); w = Gtk.Window(title=t("my_time")); w.set_default_size(860, 640); w.connect("destroy", Gtk.main_quit); styled(w, "lt")
    big = label("", "huge"); used = label("", "mut"); bar = Gtk.ProgressBar(); out = label("", "err"); apps = box(True, 8)
    top = styled(box(True, 10, label(t("left_today"), "mut"), big, bar, used), "sheet")
    left = styled(box(True, 12, label(t("today"), "h2"), apps), "sheet"); mid = styled(box(True, 12, label(t("week"), "h2"), bars(s["week"])), "sheet"); left.set_hexpand(True); mid.set_hexpand(True)
    page = box(True, 18, label(t("my_time"), "h1"), top, box(False, 18, left, mid)); page.set_border_width(24)
    for c in page.get_children()[2].get_children(): page.get_children()[2].child_set_property(c, "expand", True); page.get_children()[2].child_set_property(c, "fill", True)
    if s["allowAsk"]:
        sheet = box(True, 12, label(t("ask_more"), "h2")); caps = s["caps"]; pick = Gtk.ComboBoxText(); pick.append_text(t("whole"))
        for c in caps: pick.append_text(t("cap_left", c[2], dur(c[3] / 60)))
        pick.set_active(0)
        if caps: lb = label(t("what_for")); lb.set_mnemonic_widget(pick); pick.set_halign(Gtk.Align.START); sheet.pack_start(lb, False, False, 0); sheet.pack_start(pick, False, False, 0)
        sheet.pack_start(asker(out, lambda: caps[pick.get_active() - 1] if pick.get_active() > 0 else None), False, False, 0); page.pack_start(styled(sheet, "sheet"), False, False, 0)
    if s["askInstall"]:
        e = Gtk.Entry(placeholder_text=t("app_name")); n = Gtk.Entry(placeholder_text=t("note"), max_length=300)
        def send():
            if ask("install", out, pkg=e.get_text().strip(), note=n.get_text().strip()): e.set_text(""); n.set_text("")
        page.pack_start(styled(box(True, 12, label(t("ask_install"), "h2"), e, n, box(False, 0, button(t("send"), send, "pri"))), "sheet"), False, False, 0)
    page.pack_start(out, False, False, 0); page.pack_start(styled(box(True, 8, label(t("sees"), "h2"), label(t("sees_list"))), "sheet"), False, False, 0)
    sc = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER); sc.add(page); w.add(sc)
    def fill(s):
        big.set_text(dur(s["left"] / 60)); used.set_text(t("used", dur(s["used"] / 60), dur(s["limit"] / 60))); bar.set_fraction(min(1, s["used"] / max(60, s["limit"])))
        for c in apps.get_children(): c.destroy()
        for name, sec in s["apps"][:6]: r = box(False, 12); r.pack_start(label(name), True, True, 0); r.pack_end(label(dur(sec / 60), wrap=False), False, False, 0); apps.pack_start(r, False, False, 0)
        if not s["apps"]: apps.pack_start(label(t("nothing"), "mut"), False, False, 0)
        apps.show_all()
    def again():
        try: fill(call("status"))
        except (OSError, KeyError): pass
        return True
    fill(s); GLib.timeout_add_seconds(10, again); w.show_all(); GLib.timeout_add(150, lambda: (w.set_focus(None), sc.get_vadjustment().set_value(0)) and False); Gtk.main()  # start at the top, not at the first field; return 0
