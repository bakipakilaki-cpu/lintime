"""Lin Browser: opens only the addresses the parent put on the list. It works even when the time is up."""
import os, re, sys
from urllib.parse import urlsplit
from .common import call, set_lang, t
from . import ui

def norm(host): return re.sub(r"^(www|m)\.", "", (host or "").lower().rstrip("."))
def match(url, entries):
    """True when url is on the list. 'site.org' covers the whole site; 'site.org/page' covers only that page and below."""
    try: u = urlsplit(url); host = norm(u.hostname); port = u.port
    except ValueError: return False
    if u.scheme not in ("http", "https") or not host or u.username is not None or port not in (None, 80, 443): return False
    rest = (u.path or "/") + ("?" + u.query if u.query else "")
    for e in entries:
        h, slash, p = e.partition("/"); h = norm(h)
        if not slash or not p:
            if host == h or host.endswith("." + h): return True
        elif host == h and rest.startswith("/" + p) and (len(rest) == len(p) + 1 or rest[len(p) + 1] in "/?&#" or p[-1] in "/?&="): return True
    return False
def allowed(url, s):
    if url in ("", "about:blank", "about:srcdoc", None): return True
    host = norm(urlsplit(url).hostname) if "://" in url else ""
    return not any(host == b or host.endswith("." + b) for b in s.get("blocked", [])) and match(url, s.get("urls", []))

def main():
    G = ui.gtk(); import gi
    for v in ("4.1", "4.0"):
        try: gi.require_version("WebKit2", v); break
        except ValueError: pass
    from gi.repository import Gdk, Gio, GLib, WebKit2 as W
    GLib.set_prgname("lin-browser"); st = {"s": call("lin"), "lost": 0}; set_lang(st["s"].get("lang"))
    base = os.path.expanduser("~/.local/share/lin-browser"); ctx = W.WebContext.new_with_website_data_manager(W.WebsiteDataManager(base_data_directory=base, base_cache_directory=os.path.expanduser("~/.cache/lin-browser")))
    ctx.get_cookie_manager().set_persistent_storage(base + "/cookies.sqlite", W.CookiePersistentStorage.SQLITE)
    view = W.WebView.new_with_context(ctx); se = view.get_settings(); se.set_enable_developer_extras(False); se.set_allow_file_access_from_file_urls(False); se.set_allow_universal_access_from_file_urls(False)
    w = G.Window(title="Lin Browser"); w.set_default_size(1100, 740); w.connect("destroy", G.main_quit); w.set_icon_name("lin-browser"); ui.styled(w, "lt"); w.set_wmclass("lin-browser", "lin-browser")
    addr = G.Entry(); addr.set_hexpand(True); addr.set_placeholder_text(t("lb_addr")); pages = G.Stack(); home = G.ScrolledWindow(hscrollbar_policy=G.PolicyType.NEVER); no = ui.box(True, 14); no.set_border_width(40); why = ui.label("", "title"); no.pack_start(why, False, False, 0); no.pack_start(ui.label(t("lb_no_d")), False, False, 0); out = ui.label("", "h2"); no.set_border_width(72)
    def ask_site():
        try: ok = call("ask", type="site", url=st["bad"]).get("ok")
        except OSError: ok = False
        out.set_text(t("sent" if ok else "too_many"))
    acts = ui.box(False, 12, ui.button(t("lb_ask"), ask_site, "pri"), ui.button(t("lb_mine"), lambda: go_home())); no.pack_start(acts, False, False, 0); no.pack_start(out, False, False, 0); badge = ui.label("", wrap=False)
    def show(name): pages.set_visible_child_name(name); st["page"] = name; c = badge.get_style_context(); [c.remove_class(x) for x in ("on", "no")]; badge.set_visible(name != "home"); badge.set_text("✓ " + t("lb_on") if name == "web" else t("lb_off")); c.add_class("on" if name == "web" else "no"); a = addr.get_style_context(); (a.add_class if name == "home" else a.remove_class)("solo")
    def refuse(url): st["bad"] = norm(urlsplit(url).hostname) or url[:60]; why.set_markup(t("lb_no", f'<span background="#c9f584"> {GLib.markup_escape_text(st["bad"])} </span>')); out.set_text(""); acts.get_children()[0].set_visible("." in st["bad"]); show("no")
    def visit(text):
        x = text.strip()
        if not x: return
        url = x if re.match(r"https?://", x) else "https://" + x
        if allowed(url, st["s"]): show("web"); view.load_uri(url)
        else: refuse(url)
    def go_home(): view.stop_loading(); view.load_uri("about:blank"); addr.set_text(""); show("home"); draw()
    def back(): view.go_back() if st.get("page") == "web" and view.can_go_back() else go_home()
    def draw():
        for c in home.get_children(): c.destroy()
        b = ui.box(True, 26, ui.box(False, 18, ui.picture("lin-browser", 64), ui.label(t("lb_home"), "heading"))); b.set_border_width(56); urls = sorted(st["s"].get("urls", []))
        if not urls: b.pack_start(ui.label(t("lb_none")), False, False, 0)
        f = G.FlowBox(selection_mode=G.SelectionMode.NONE, max_children_per_line=3, column_spacing=14, row_spacing=14, homogeneous=True)
        for n, u in enumerate(urls):
            h = u.split("/")[0].split("."); name = (h[-3] if len(h) > 2 and len(h[-2]) < 4 else h[-2]).capitalize(); ic = ui.label(name[:2], "t%d" % (sum(map(ord, u)) % 6), x=.5); txt = ui.label(u, "mut", wrap=False); txt.set_ellipsize(3); txt.set_max_width_chars(26)
            x = G.Button(); row = ui.box(False, 14, ic); v = ui.box(True, 0, ui.label(name, "name"), txt); v.set_valign(G.Align.CENTER); row.pack_start(v, True, True, 0); x.add(row); ui.styled(x, "site"); x.set_tooltip_text(u); x.connect("clicked", lambda _, u=u: visit(u)); f.add(x)
        b.pack_start(f, False, False, 0); b.pack_start(ui.label(t("lb_foot"), "mut"), False, False, 0); home.add(b); home.show_all()
    def decide(v, d, kind):
        if kind in (W.PolicyDecisionType.NAVIGATION_ACTION, W.PolicyDecisionType.NEW_WINDOW_ACTION):
            a = d.get_navigation_action(); url = a.get_request().get_uri()
            if not allowed(url, st["s"]):
                d.ignore()  # frames from elsewhere (an embedded video) just stay empty; a page the child opened explains itself
                if a.is_user_gesture() or kind == W.PolicyDecisionType.NEW_WINDOW_ACTION or a.get_navigation_type() == W.NavigationType.LINK_CLICKED: refuse(url)
                return True
            if kind == W.PolicyDecisionType.NEW_WINDOW_ACTION: d.ignore(); v.load_uri(url); return True
        elif kind == W.PolicyDecisionType.RESPONSE:
            if not allowed(d.get_response().get_uri(), st["s"]) and d.is_main_frame_main_resource(): d.ignore(); refuse(d.get_response().get_uri()); return True
        d.use(); return True
    def moved(*_):
        url = view.get_uri() or ""
        if url in ("", "about:blank"): return
        if not allowed(url, st["s"]): view.stop_loading(); view.load_uri("about:blank"); refuse(url); return  # pages can change address without loading (YouTube does)
        addr.set_text(url)
    view.connect("decide-policy", decide); view.connect("notify::uri", moved); view.connect("load-changed", moved); view.connect("context-menu", lambda *_: True); view.connect("create", lambda v, a: (allowed(a.get_request().get_uri(), st["s"]) and v.load_uri(a.get_request().get_uri()), None)[1]); view.connect("permission-request", lambda v, r: (r.deny(), True)[1])
    ctx.connect("download-started", lambda c, d: d.cancel())
    def keys(_, e):
        if e.state & Gdk.ModifierType.CONTROL_MASK and Gdk.keyval_name(e.keyval) == "l": addr.grab_focus(); return True
        return bool(e.state & Gdk.ModifierType.CONTROL_MASK and e.state & Gdk.ModifierType.SHIFT_MASK and Gdk.keyval_name(e.keyval).lower() in ("d", "i", "c", "j"))
    w.connect("key-press-event", keys); addr.connect("activate", lambda *_: visit(addr.get_text()))
    bar = ui.styled(ui.box(False, 2), "tools")
    for icon, name, fn in (("go-previous-symbolic", "lb_back", back), ("go-next-symbolic", "lb_fwd", lambda: view.can_go_forward() and (show("web"), view.go_forward())), ("view-refresh-symbolic", "lb_reload", view.reload), ("go-home-symbolic", "lb_start", go_home)):
        b = G.Button.new_from_icon_name(icon, G.IconSize.LARGE_TOOLBAR); b.set_tooltip_text(t(name)); b.get_accessible().set_name(t(name)); b.connect("clicked", lambda _, fn=fn: fn()); bar.pack_start(b, False, False, 0)
    badge.set_no_show_all(True); field = ui.box(False, 0, badge); field.pack_start(addr, True, True, 0); bar.pack_start(field, True, True, 8)
    pages.add_named(home, "home"); pages.add_named(view, "web"); pages.add_named(no, "no"); o = ui.box(True, 0, bar); o.pack_start(pages, True, True, 0); w.add(o); draw(); w.show_all(); show("home")
    def poll():
        url = view.get_uri() if st.get("page") == "web" else ""
        try: s = call("lin", timeout=3, host=norm(urlsplit(url or "").hostname))
        except (OSError, ValueError):
            st["lost"] += 1
            if st["lost"] > 5: G.main_quit()  # without the service nobody checks the list
            return True
        st["lost"] = 0
        if "urls" not in s or s.get("close"): G.main_quit(); return False
        changed = (s["urls"], s["blocked"]) != (st["s"]["urls"], st["s"]["blocked"]); st["s"] = s
        if changed: draw(); moved()
        if s.get("raise"): w.present()
        return True
    GLib.timeout_add(1500, poll); G.main(); return 0
