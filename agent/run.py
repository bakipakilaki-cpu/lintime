#!/usr/bin/python3
"""LinTime entry point: lintime [daemon|session|setup|uninstall|status|selftest], or no word to open My time."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "open"
    if what in ("daemon", "setup", "uninstall", "place") and os.geteuid() != 0: sys.exit(f"Run: sudo lintime {what}")
    if what == "daemon": from lintime.daemon import main as f
    elif what == "lin": from lintime.browser import main as f
    elif what == "calcwin": from lintime.calc import main as f
    elif what in ("browser", "calc"):
        from lintime.common import call
        def f():
            from lintime import ui
            try: r = call("open", key="lin-" + what)
            except (OSError, ValueError): r = None
            if not r or r.get("error"): return ui.no_answer(r)
            if r.get("pids"): ui.gtk(); ui.raise_window(r["pids"])
            return 0
    elif what == "session": from lintime.session import main as f
    elif what in ("setup", "uninstall", "form"): import lintime.setup as m; f = getattr(m, what)
    elif what == "place": from lintime.system import place as f
    elif what == "open": from lintime.ui import open_time as f
    elif what == "status":
        from lintime.common import call, dur, set_lang, t
        def f():
            try: s = call("status")
            except (OSError, ValueError): print(t("off")); return 1
            if s.get("error") == "denied": set_lang(s["lang"]); print(t("other_d", s["user"])); return 0
            if "used" not in s: print(s.get("error")); return 1
            set_lang(s["lang"]); print(t("used", dur(s["used"] / 60), dur(s["limit"] / 60))); print(t("left_today") + ": " + dur(s["left"] / 60)); return 0
    elif what == "selftest":
        def f():
            from lintime import apps, browser, calc, cloud, common, daemon, family, session, setup, sky, system, ui, update
            assert all(sky.colors(h / 4) for h in range(97))
            assert daemon.limit_for(daemon.clean_rules(None), "2026-12-25", {"2026-12-25": 15}) == 135
            import datetime; pd = daemon.clean_rules({"perDay": True, "days": {"d5": {"min": 95, "from": "15:00", "to": "19:30"}, "d6": {"min": "x"}}})
            assert daemon.limit_for(pd, "2026-12-25", {}) == 95 and daemon.limit_for(pd, "2026-12-26", {}) == 180 and daemon.limit_for(pd, "2026-12-25", {"2026-12-25": -200}) == 0
            assert daemon.closing(daemon.day_rule(pd, "2026-12-25"), datetime.datetime(2026, 12, 25, 19, 25)) == 300
            assert daemon.in_hours({"from": "20:00", "to": "06:00"}, "23:10") and not daemon.in_hours({"from": "08:00", "to": "21:00"}, "21:00")
            assert [calc.result(x) for x in ("7 + 5 × 2", "0,1 + 0,2", "100 ÷ 8", "5 ÷ 0", "−12 + 20")] == ["17", "0,3", "12,5", None, "8"]
            m = lambda u, *e: browser.match(u, e)
            assert m("https://sr.wikipedia.org/wiki/Linux", "wikipedia.org") and m("https://www.youtube.com/watch?v=abc&t=5", "youtube.com/watch?v=abc")
            assert not any((m("https://www.youtube.com/watch?v=abcd", "youtube.com/watch?v=abc"), m("https://notwikipedia.org", "wikipedia.org"), m("https://wikipedia.org@youtube.com/", "wikipedia.org"), m("https://wikipedia.org.youtube.com/", "wikipedia.org"), m("file:///etc/passwd", "wikipedia.org"), m("https://youtube.com/", "youtube.com/watch?v=abc")))
            q = family.question("a.example.org"); assert family.asked(q) == ("a.example.org", len(q)) and family.asked(b"x" * 40) is None and family.short(q, len(q), 3)[3] & 15 == 3
            assert family.blocked_ip(q[:6] + b"\0\1" + q[8:] + b"\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4\0\0\0\0", q) and not family.blocked_ip(q, q)
            print(common.version()); return 0
    elif what in ("version", "--version"): from lintime.common import version; print("LinTime", version()); return 0
    else: print(__doc__); return 2
    if what not in ("open", "browser", "calc", "lin", "calcwin"): return f()
    try: return f()
    except Exception:  # say so in a window; started from an icon, nobody sees the terminal
        import traceback; traceback.print_exc(); last = traceback.format_exc().strip().split("\n")[-1][:300]
        from lintime import ui; from lintime.common import t
        ui.tell(t("crash"), last, False); return 1
sys.exit(main())
