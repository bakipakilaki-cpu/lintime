"""First setup and removal. The form can run in a window as the person installing; the work happens here as root."""
import getpass, hashlib, json, os, pwd, re, secrets, shutil, subprocess, sys
from . import system as S
from .cloud import CloudError, TS, account, db
from .common import CONFIG, DEFAULT_RULES, ETC, ROOT, SITE, VAR, guess_lang, load, save, set_lang, get_lang, t

def register(user, email, code, lang, old=None):
    """Creates or opens the parent's account, gives this computer its own, links the two and sends the email."""
    try: p = account("signUp", lang, email=email, password=code, returnSecureToken=True)
    except CloudError as e:
        if e.code.startswith("WEAK_PASSWORD"): raise ValueError(t("e_short"))
        if e.code.startswith("INVALID_EMAIL"): raise ValueError(t("e_mail"))
        if e.code != "EMAIL_EXISTS": raise ValueError(t("e_net") + f" ({e.code})")
        try: p = account("signInWithPassword", lang, email=email, password=code, returnSecureToken=True)
        except CloudError as x: raise ValueError(t("e_net") if x.code == "NETWORK" else t("e_exists"))
    uid, tok = p["localId"], p["idToken"]; home = uid
    def mail():
        try: link = secrets.token_hex(32); db("PUT", f"invites/{link}", tok, {"uid": uid, "email": email, "createdAt": TS}); account("sendOobCode", lang, requestType="VERIFY_EMAIL", idToken=tok, continueUrl=f"{SITE}/ulaz?t={link}"); return True
        except CloudError as e: print("email:", e, file=sys.stderr); return False
    try:
        # one parent, many computers: but only once the address is proven to be theirs (the database enforces it too)
        verified = account("lookup", lang, idToken=tok)["users"][0].get("emailVerified") is True
        if not verified and db("GET", f"users/{uid}/devices", tok): mail(); raise ValueError(t("e_confirm"))
        # someone who joined a family adds the computer to that family, so every parent in it sees it
        if verified and not db("GET", f"users/{uid}/devices", tok): home = next(iter(db("GET", f"users/{uid}/families", tok) or {}), uid)
        cfg = {"user": user, "lang": lang, "email": f"d-{secrets.token_hex(12)}@devices.lintime.web.app", "secret": secrets.token_urlsafe(32)}
        d = account("signUp", lang, email=cfg["email"], password=cfg["secret"], returnSecureToken=True); cfg["device"] = d["localId"]
        db("PUT", f"devices/{d['localId']}/owner", d["idToken"], home)
        salt = secrets.token_hex(16); hashed = {"salt": salt, "iter": 600000, "hash": hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(salt), 600000).hex()}
        cfg["control"] = {"rules": DEFAULT_RULES, "lang": lang, "autoUpdate": True, **({"code": hashed} if home == uid else {"codes": {uid: hashed}})}
        db("PUT", f"devices/{d['localId']}/control", tok, cfg["control"]); db("PUT", f"users/{uid}/lang", tok, lang); db("PUT", f"users/{home}/devices/{d['localId']}", tok, True)
        db("PATCH", f"devices/{d['localId']}/state/info", d["idToken"], {"name": os.uname().nodename[:80], "user": user, "seen": TS})
    except CloudError as e: raise ValueError(t("e_net") + f" ({e.code})")
    return cfg, "added" if verified else "done" if mail() else "nomail"

def confirm(f, pin):
    """The page behind the emailed link writes a 6-digit code. Typing it here closes the circle: right parent, right computer."""
    pin = re.sub(r"\D", "", pin or "")
    try:
        p = account("signInWithPassword", f["lang"], email=f["email"].strip(), password=f["code"], returnSecureToken=True); uid, tok = p["localId"], p["idToken"]
        c = db("GET", f"confirm/{uid}", tok)
        if not isinstance(c, dict) or len(pin) != 6 or c.get("code") != pin or account("lookup", f["lang"], idToken=tok)["users"][0].get("emailVerified") is not True: return {"error": t("e_pin")}
        for m, path, v in (("PUT", f"invites/{c['token']}/usedAt", TS), ("PUT", f"confirm/{uid}", None)):
            try: db(m, path, tok, v)
            except CloudError as e: print("confirm:", e, file=sys.stderr)  # only tidying up
        return {"ok": True}
    except CloudError as e: return {"error": t("e_net") + f" ({e.code})"}

def check(f, users):
    if f.get("user") not in users: return t("e_nouser")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", f.get("email", "")): return t("e_mail")
    if len(f.get("code", "")) < 6: return t("e_short")
    return t("e_match") if f["code"] != f.get("code2") else None

def work(f, users):
    bad = check(f, users)
    if bad: return {"error": bad}
    try: cfg, how = register(f["user"], f["email"].strip(), f["code"], f["lang"])
    except ValueError as e: return {"error": str(e)}
    subprocess.run(["systemctl", "stop", "lintime"], capture_output=True)
    for n in ("state.json",):
        if os.path.exists(f"{VAR}/{n}"): os.unlink(f"{VAR}/{n}")
    os.makedirs(ETC, 0o700, exist_ok=True); os.makedirs(VAR, 0o700, exist_ok=True); save(CONFIG, cfg)
    r = S.run("systemctl", "enable", "--now", "lintime"); return {"ok": True, "how": how, "service": r.returncode == 0}

def window(users, lang):
    """Shows the form as the desktop user, so root never draws on their screen. Returns None if there is no screen."""
    who = os.environ.get("SUDO_USER") or os.environ.get("PKEXEC_UID", "")
    if who.isdigit(): who = pwd.getpwuid(int(who)).pw_name
    if not who or who == "root": return None
    pw = pwd.getpwnam(who); env = S.session_env(pw.pw_uid)
    if not env: return None
    p = subprocess.Popen([sys.executable, "-I", ROOT + "/run.py", "form"], user=pw.pw_uid, group=pw.pw_gid, extra_groups=[], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd="/", env={**env, "HOME": pw.pw_dir, "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
    p.stdin.write(json.dumps({"users": users, "lang": lang}) + "\n"); p.stdin.flush(); done = None; last = None
    for line in p.stdout:
        try: f = json.loads(line)
        except ValueError: continue
        if f.get("ready"): done = False; continue
        if "pin" in f: r = confirm(last, f["pin"]) if last else {"error": "?"}
        else: set_lang(f.get("lang")); r = work(f, users); last = f if r.get("ok") else last; done = done or r.get("ok", False)
        try: p.stdin.write(json.dumps(r) + "\n"); p.stdin.flush()
        except OSError: break
    p.wait(); return done

def setup():
    lang = guess_lang(); set_lang(lang); users = S.children()
    if load(CONFIG) and "--again" not in sys.argv: print("LinTime: OK. (sudo lintime setup --again)"); return 0
    if not users: print(t("e_nouser")); return 1
    if "--text" not in sys.argv:
        try: r = window(users, lang)
        except (OSError, KeyError): r = None
        if r is not None: return 0 if r else 1
    try: tty = open("/dev/tty", "r+", buffering=1) if not sys.stdin.isatty() else None
    except OSError: print("sudo lintime setup"); return 1
    def ask(q):
        if tty: tty.write(q); tty.flush(); return tty.readline().strip()
        return input(q).strip()
    l = ask("Jezik / Language / Язык [sr/en/ru] (%s): " % lang).lower(); lang = l if l in ("sr", "en", "ru") else lang; set_lang(lang); print("\n" + t("setup") + "\n" + t("setup_d") + "\n")
    while True:
        u = users[0] if len(users) == 1 else ask(f"{t('s_user')} ({', '.join(users)}): "); f = {"lang": lang, "user": u, "email": ask(t("s_mail") + ": "), "code": getpass.getpass(t("s_code") + ": "), "code2": getpass.getpass(t("s_code2") + ": ")}
        print(t("s_work")); r = work(f, users)
        if r.get("ok"):
            print("\n" + t("s_" + r["how"]) + "\n" + t({"added": "s_added_d", "done": "s_done_d"}.get(r["how"], "s_nomail_d")))
            while r["how"] == "done":
                pin = ask(t("s_pin") + " (Enter = " + t("s_pin_skip").lower() + "): ")
                if not pin: break
                c = confirm(f, pin); print(t("s_pin_ok_d") if c.get("ok") else c["error"])
                if c.get("ok"): break
            return 0
        print("\n" + r["error"] + "\n")

def form():
    """The setup window. Talks to the root process above through its pipes."""
    first = json.loads(sys.stdin.readline()); set_lang(first["lang"])
    from . import ui; import threading
    G = ui.gtk(); w = G.Window(title="LinTime"); w.set_default_size(820, 500); w.connect("destroy", G.main_quit); ui.styled(w, "lt"); print(json.dumps({"ready": True}), flush=True); hold = {"lang": first["lang"]}
    def draw():
        for c in w.get_children(): c.destroy()
        side = ui.styled(ui.box(True, 18, ui.logo(60), ui.label(t("setup"), "h1"), ui.label(t("setup_d"))), "side"); side.set_size_request(280, -1); [c.set_max_width_chars(26) for c in side.get_children()[1:]]
        lang = G.ComboBoxText(); [lang.append(k, v) for k, v in (("sr", "Srpski"), ("en", "English"), ("ru", "Русский"))]; lang.set_active_id(get_lang()); lang.connect("changed", lambda c: (set_lang(c.get_active_id()), draw()))
        user = G.ComboBoxText(); [user.append(u, u) for u in first["users"]]; user.set_active(0); mail = G.Entry(input_purpose=G.InputPurpose.EMAIL); a, b = G.Entry(visibility=False), G.Entry(visibility=False); msg = ui.label("", "err"); go = None
        def field(k, x): l = ui.label(t(k)); l.set_mnemonic_widget(x); return ui.box(True, 4, l, x)
        def send():
            go.set_sensitive(False); msg.set_text(t("s_work")); data = {"lang": get_lang(), "user": user.get_active_id(), "email": mail.get_text().strip(), "code": a.get_text(), "code2": b.get_text()}
            def bg(): print(json.dumps(data), flush=True); r = json.loads(sys.stdin.readline() or '{"error":"?"}'); ui.GLib.idle_add(done, r)
            threading.Thread(target=bg, daemon=True).start()
        def done(r):
            if not r.get("ok"): msg.set_text(r["error"]); go.set_sensitive(True); return
            [c.destroy() for c in right.get_children()]
            if r["how"] != "done": return page(t("s_" + r["how"]), t("s_added_d" if r["how"] == "added" else "s_nomail_d"))
            pin = G.Entry(max_length=7, input_purpose=G.InputPurpose.DIGITS); ui.styled(pin, "pin"); note = ui.label("", "err"); ok = None
            def got(x):
                if x.get("ok"): [c.destroy() for c in right.get_children()]; return page(t("s_pin_ok"), t("s_pin_ok_d"))
                note.set_text(x["error"]); ok.set_sensitive(True); pin.grab_focus()
            def push():
                ok.set_sensitive(False); note.set_text(t("s_work")); say = json.dumps({"pin": pin.get_text()})
                def bg(): print(say, flush=True); x = json.loads(sys.stdin.readline() or '{"error":"?"}'); ui.GLib.idle_add(got, x)
                threading.Thread(target=bg, daemon=True).start()
            ok = ui.button(t("s_pin_go"), push, "pri"); pin.connect("activate", lambda *_: ok.get_sensitive() and push())
            for x in (ui.label(t("s_done"), "h1"), ui.label(t("s_done_d")), field("s_pin", pin), note, ui.box(False, 10, ok, ui.button(t("s_pin_skip"), w.destroy))): right.pack_start(x, False, False, 0)
            right.show_all(); pin.grab_focus()
        def page(a, b):
            for x in (ui.label(a, "h1"), ui.label(b), ui.button(t("s_close"), w.destroy, "pri")): right.pack_start(x, False, False, 0)
            right.show_all()
        go = ui.button(t("s_go"), send, "pri"); right = ui.box(True, 14, lang, field("s_user", user), field("s_mail", mail), field("s_code", a), field("s_code2", b), go, msg); right.set_border_width(30); o = G.Box(); o.pack_start(side, False, True, 0); o.pack_start(right, True, True, 0); w.add(o); w.show_all(); mail.grab_focus()
    draw(); G.main(); return 0

def uninstall():
    """Puts the computer back as it was and removes LinTime."""
    S.run("systemctl", "disable", "--now", "lintime"); cfg = load(CONFIG) or {}
    if cfg.get("user"): S.undo(cfg["user"])
    for p in ("/etc/systemd/system/lintime.service", "/usr/local/bin/lintime", "/usr/share/applications/lintime.desktop", "/usr/share/icons/hicolor/scalable/apps/lintime.svg", "/usr/share/applications/lin-calc.desktop", "/usr/share/icons/hicolor/scalable/apps/lin-calc.svg", "/usr/share/applications/lin-browser.desktop", "/usr/share/icons/hicolor/scalable/apps/lin-browser.svg"):
        try: os.unlink(p)
        except OSError: pass
    for d in (ETC, VAR, "/usr/share/fonts/lintime", "/usr/share/gnome-shell/extensions/lintime@lintime.web.app", "/usr/share/gnome-shell/extensions/" + S.LOGIN, "/opt/lintime"): shutil.rmtree(d, ignore_errors=True)
    S.run("systemctl", "daemon-reload"); print("LinTime: OK"); return 0
