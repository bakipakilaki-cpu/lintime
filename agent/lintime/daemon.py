"""The LinTime service. Runs as root, counts time, applies the parent's rules and talks to Firebase."""
import datetime as dt, hashlib, hmac, json, os, pwd, re, secrets, signal, socket, struct, subprocess, sys, threading, time
from . import alert, apps as A, family, system as S, update
from .cloud import CloudError, Device, TS
from .common import CONFIG, DEFAULT_RULES, ROOT, RUN, SOCK, STATE, dec, dur, enc, load, save, set_lang, t, version

TICK = float(os.environ.get("LINTIME_TICK", "2")); IDLE = 300; GRACE = 60

def day_rule(rules, day):
    """What applies on this date: minutes, from, to. A parent may give every weekday its own."""
    d = dt.date.fromisoformat(day); x = rules["days"].get(f"d{d.isoweekday()}")
    return x or {"min": rules["weekend" if d.weekday() >= 5 else "weekday"], "from": rules["from"], "to": rules["to"]}
def limit_for(rules, day, bonus):
    n = (bonus or {}).get(day, 0); return max(0, int(day_rule(rules, day)["min"]) + (int(n) if isinstance(n, (int, float)) else 0))
def closing(h, when):
    """Seconds until the allowed hours end."""
    if h["from"] == h["to"]: return float("inf")
    a, b = map(int, h["to"].split(":")); return (a * 3600 + b * 60 - when.hour * 3600 - when.minute * 60 - when.second) % 86400
def in_hours(rules, hm):
    a, b = rules["from"], rules["to"]
    return True if a == b else (a <= hm < b) if a < b else (hm >= a or hm < b)
def verify(code, c):
    try: return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", code.encode(), bytes.fromhex(c["salt"]), int(c["iter"])).hex(), c["hash"])
    except (KeyError, ValueError, TypeError): return False
def clean_rules(r):
    """Never trust shapes: a broken value falls back to a safe default instead of crashing the service."""
    o = dict(DEFAULT_RULES); r = r if isinstance(r, dict) else {}
    for k in ("weekday", "weekend"):
        if isinstance(r.get(k), (int, float)) and 0 <= r[k] <= 1440: o[k] = int(r[k])
    for k in ("from", "to"):
        if isinstance(r.get(k), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", r[k]): o[k] = r[k]
    for k in ("askInstall", "blockTerminal", "allowAsk", "adult"):
        if isinstance(r.get(k), bool): o[k] = r[k]
    for k in ("apps", "sites"): o[k] = {a: int(m) for a, m in (r.get(k) or {}).items() if isinstance(m, (int, float)) and m >= 0} if isinstance(r.get(k), dict) else {}
    on = lambda d: [k for k, v in d.items() if v is True][:500] if isinstance(d, dict) else []
    al = r.get("always") if isinstance(r.get("always"), dict) else {}; o["always"] = {"apps": on(al.get("apps")), "urls": [dec(u) for u in on(al.get("urls"))]}
    sc = r.get("school") if isinstance(r.get("school"), dict) else {}; hm = lambda x: isinstance(x, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x); days = sc.get("days") if isinstance(sc.get("days"), dict) else {}
    o["school"] = {"on": sc.get("on") is True, "only": sc.get("what") != "list", "apps": on(sc.get("apps")), "sites": [dec(u) for u in on(sc.get("sites"))], "days": {k: ("00:00", "00:00") if d.get("all") is True else (d["from"], d["to"]) for k, d in days.items() if isinstance(d, dict) and (d.get("all") is True or hm(d.get("from")) and hm(d.get("to")))}}
    pd = r.get("days") if r.get("perDay") is True and isinstance(r.get("days"), dict) else {}
    o["days"] = {k: {"min": int(d["min"]), "from": d["from"], "to": d["to"]} for k, d in pd.items() if isinstance(d, dict) and isinstance(d.get("min"), (int, float)) and 0 <= d["min"] <= 1440 and hm(d.get("from")) and hm(d.get("to"))}
    return o
def school_now(rules, when):
    """(from, to) while school mode runs. Days are d1 (Monday) to d7; a parent may leave it off completely."""
    s = rules["school"]; h = s["days"].get(f"d{when.isoweekday()}") if s["on"] else None
    return h if h and (h[0] == h[1] or in_hours({"from": h[0], "to": h[1]}, when.strftime("%H:%M"))) else None

class Daemon:
    def __init__(self, cfg):
        self.cfg, self.user = cfg, cfg["user"]; pw = pwd.getpwnam(self.user); self.uid, self.home = pw.pw_uid, pw.pw_dir
        self.dev = Device(cfg); self.lock = threading.RLock(); self.stop = threading.Event()
        s = load(STATE, {}) or {}
        self.control = s.get("control") or cfg.get("control") or {}; self.days = s.get("days", {}); self.known = s.get("known"); self.approved = set(s.get("approved", [])); self.reqs = s.get("requests", {}); self.handled = set(s.get("handled", [])); self.told = set(s.get("told", self.reqs))  # requests the phones already know about
        self.until = s.get("until", 0); self.catalog = {}; self.sent = {}; self.report = {}; self.report_at = 0; self.notes = []; self.helper = None; self.fails = 0; self.wait_until = 0
        self.locked_since = None; self.warned = set(); self.grace = {}; self.frame = None; self.frame_at = 0; self.dirty = threading.Event(); self.site_icons = set(s.get("site_icons", [])); self.locked = None; self.stray = 0; self.sess = []; self.removed = False; self.last_save = 0; self.own = {}; self.home_on = False; self.lin_host = ""; self.lin_raise = False; self.opened = -99; self.stopped = {}; self.first = True; self.filter = "off"; self.sids = None; self.since = 0
        set_lang(self.control.get("lang") or cfg.get("lang"))
    # ---- facts
    @property
    def rules(self): return clean_rules(self.control.get("rules"))
    def today(self): return dt.date.today().isoformat()
    def day(self): return self.days.setdefault(self.today(), {"total": 0, "apps": {}, "sites": {}})
    def limit(self): return limit_for(self.rules, self.today(), self.control.get("bonus") if isinstance(self.control.get("bonus"), dict) else {})
    def plus(self, kind, k):
        """Minutes the parent added today for one app or website."""
        x = self.control.get("extra")
        for p in (self.today(), kind, k): x = x.get(p) if isinstance(x, dict) else None
        return int(x) if isinstance(x, (int, float)) else 0
    def late(self):
        """Seconds the parent still lets the child stay outside the allowed hours."""
        v = self.control.get("late"); n = v / 1000 - time.time() if isinstance(v, (int, float)) else 0; return n if 0 < n <= 86400 else 0
    def hours(self): return day_rule(self.rules, self.today())
    def left(self): return self.limit() * 60 - self.day()["total"]
    def reason(self):
        if time.time() < self.until: return None
        if self.control.get("locked") is True: return "manual"
        if self.rules["school"]["only"] and school_now(self.rules, dt.datetime.now()): return "school"
        if not self.late() and not in_hours(self.hours(), time.strftime("%H:%M")): return "hours"
        return "time" if self.left() <= 0 else None
    # ---- always allowed
    def always(self):
        """Apps that keep working when time is up. Browsers, terminals and programs in the child's own folder never qualify."""
        r = self.rules; return {k for k in r["always"]["apps"] if k in self.catalog and k not in r["apps"] and not any(self.catalog[k][x] for x in ("browser", "terminal", "own"))}
    def limited(self, why): return bool(why)  # every lock looks the same: Lin Desktop with the always allowed things, even when that list is empty
    def own_pid(self, k="lin-browser"): p = self.own.get(k); return p.pid if p and p.poll() is None else None
    def own_ok(self, k): return k == "lin-browser" and bool(self.rules["always"]["urls"]) or k in self.always()
    def front(self, rep):
        """What is in front of the child: 'ok' for something always allowed, 'none' for the bare desktop, 'no' for anything else."""
        pid = rep.get("pid"); cls = rep.get("cls")
        k = next((k for k in self.own if pid and pid == self.own_pid(k)), None)
        if k: return "ok" if self.own_ok(k) else "no"
        if not pid and not cls: return "none"
        keep = self.always(); procs = A.processes(self.uid)
        if pid in procs: return "ok" if A.permitted(procs[pid], procs, self.catalog, keep) else "none" if A.is_shell(procs[pid]) else "no"
        k = A.by_window(cls, self.catalog); return "ok" if k in keep and self.catalog[k]["flatpak"] else "no"  # sandboxed apps report an inner process number
    def covered(self, why, front):
        """Must the lock screen be on top right now?"""
        return bool(why) and (self.home_on or not (front == "ok" or front == "none" and time.monotonic() - self.opened < 20))
    def hold(self, keep):
        """Pauses everything except the kept apps: whole groups where systemd has them, single processes elsewhere."""
        procs = A.processes(self.uid); ours = {self.helper.pid if self.helper else None, *map(self.own_pid, self.own)}; good = {i for i, p in procs.items() if A.permitted(p, procs, self.catalog, keep)} if keep else set()
        S.freeze(self.uid, True, lambda pids: any(i in good for i in pids)); seen = {k: a for k, a in self.catalog.items() if not a["hidden"]}
        for i, p in procs.items():
            if i in good or i in ours or p.ppid in ours or p.state == "T" or A.is_shell(p) or p.group.startswith("lintime"): continue
            if A.owner(p, procs, seen) or A.by_program(p, seen) or not A.system_file(f"/proc/{i}/exe"):
                try: os.kill(i, signal.SIGSTOP); self.stopped[i] = p.start
                except OSError: pass
        self.wake({i for i in self.stopped if i in good}, procs)
    def wake(self, pids, procs):
        for i in list(pids):
            start = self.stopped.pop(i, None)
            if i in procs and (start is None or procs[i].start == start):
                try: os.kill(i, signal.SIGCONT)
                except OSError: pass
    def spawn(self, *args):
        env = S.session_env(self.uid)
        if not env: return None
        return subprocess.Popen([sys.executable, "-I", ROOT + "/run.py", *args], user=self.uid, group=pwd.getpwnam(self.user).pw_gid, extra_groups=[], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=None, cwd="/", env={**env, "HOME": self.home, "USER": self.user, "PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "XDG_DATA_DIRS": "/usr/local/share:/usr/share"})
    def open(self, key):
        """Started from here, not by the child, so the lock knows exactly which program it let through."""
        why = self.reason(); pids = []
        if key in ("lin-browser", "lin-calc"):
            if why and not self.own_ok(key): return {"error": "locked"}
            if self.own_pid(key): self.lin_raise = True; pids = [self.own_pid(key)]
            else: self.own[key] = self.spawn({"lin-browser": "lin", "lin-calc": "calcwin"}[key])
        elif self.limited(why) and key in self.always():
            pids = self.running().get(key, [])
            if pids: self.opened = time.monotonic(); self.home_on = False; return {"ok": True, "pids": pids}
            a = self.catalog[key]; env = S.session_env(self.uid); argv = A.command(a["line"])
            if not argv or not env: return {"error": "bad"}
            unit = "app-lintime-%s-%d.service" % (re.sub(r"[^A-Za-z0-9_.-]", "_", a["id"]), time.time() * 1000)
            subprocess.Popen(["systemd-run", "--user", "--collect", "--quiet", "--slice=app.slice", "--unit=" + unit, *[f"--setenv={k}={v}" for k, v in env.items()], "--", *argv], user=self.uid, group=pwd.getpwnam(self.user).pw_gid, extra_groups=[], cwd=self.home, stdin=subprocess.DEVNULL, env={**env, "HOME": self.home, "USER": self.user, "PATH": "/usr/local/bin:/usr/bin:/bin"})
        else: return {"error": "locked"}
        self.opened = time.monotonic(); self.home_on = False; return {"ok": True, "pids": pids}
    def running(self):
        """Always allowed apps that are open now, with their process numbers."""
        procs = A.processes(self.uid); keep = self.always(); out = {}
        for i, p in procs.items():
            if A.permitted(p, procs, self.catalog, keep): out.setdefault(A.owner(p, procs, self.catalog), []).append(i)
        out.update({k: [self.own_pid(k)] for k in self.own if self.own_pid(k) and self.own_ok(k)}); return out
    def tell(self, text):
        with self.lock: self.notes = (self.notes + [text])[-8:]
    def persist(self):
        with self.lock:
            for k in sorted(self.days)[:-14]: del self.days[k]
            save(STATE, {"control": self.control, "days": self.days, "known": self.known, "approved": sorted(self.approved), "requests": dict(sorted(self.reqs.items(), key=lambda x: x[1]["at"])[-60:]), "handled": sorted(self.handled)[-200:], "told": sorted(self.told & set(self.reqs)), "until": self.until, "site_icons": sorted(self.site_icons)[-500:]})
        self.last_save = time.monotonic()
    # ---- apps
    def rescan(self):
        cat = A.scan(self.home)
        with self.lock:
            if self.known is None: self.known = sorted(cat)  # everything present at setup is fine
            for k, a in cat.items():
                if k in self.known or k in self.approved: continue
                if a["own"] and self.rules["askInstall"]: self.new_app(k, a["name"])
                else: self.known.append(k)
            self.catalog = cat
        self.dirty.set()
    def new_app(self, key, name):
        if any(r["type"] == "app" and r.get("app") == key for r in self.reqs.values()): return
        self.request({"type": "app", "app": key, "name": name}); self.tell(t("n_new", name))
    def request(self, r):
        rid = secrets.token_hex(8); self.reqs[rid] = {**r, "at": int(time.time() * 1000)}; self.dirty.set(); self.persist(); return rid
    def pending(self): return [k for k in self.reqs if k not in self.handled]
    def answers(self):
        ans = self.control.get("answers"); ans = ans if isinstance(ans, dict) else {}
        for rid in self.pending():
            a = ans.get(rid)
            if not isinstance(a, dict): continue
            r = self.reqs[rid]; self.handled.add(rid); ok = a.get("ok") is True; n = a.get("minutes"); mins = dur(n if isinstance(n, (int, float)) and ok else r["minutes"]) if "minutes" in r else ""; what = mins if r["type"] == "time" else f"{r['name']}, {mins}" if r["type"] == "more" else r.get("name") or r.get("pkg")
            self.tell(t("n_yes" if ok else "n_no", what))
            if ok and r["type"] == "app": self.approved.add(r["app"])
            if ok and r["type"] == "install": threading.Thread(target=self.install, args=(r["pkg"], what), daemon=True).start()
        self.persist()
    def install(self, pkg, name):
        ok = S.install(pkg); self.tell(t("n_inst" if ok else "n_fail", name)); self.rescan()
    def block_reason(self, k, a, day):
        r = self.rules; m = r["apps"].get(k)
        if r["askInstall"] and k in self.catalog and a["own"] and k not in self.approved and k not in (self.known or []): return "new"
        if r["blockTerminal"] and a["terminal"]: return "block"
        if not r["school"]["only"] and k in r["school"]["apps"] and k not in r["always"]["apps"] and time.time() > self.until and school_now(r, dt.datetime.now()): return "school"
        if m == 0: return "block"
        return "time" if m and day["apps"].get(k, 0) >= (m + self.plus("apps", k)) * 60 else None
    def kill(self, pids, procs):
        for p in pids:
            try:  # the same process, not one that reused the number
                if A.Proc(p).start == procs[p].start: os.kill(p, signal.SIGKILL if self.grace.get(("k", p)) else signal.SIGTERM); self.grace[("k", p)] = 1
            except (OSError, ValueError, KeyError): pass
    def police(self, active):
        procs = A.processes(self.uid); day = self.day(); mine = {}; now = time.monotonic()
        self.grace = {k: v for k, v in self.grace.items() if k[0] != "k" or k[1] in procs}
        bad = {k: w for k, a in self.catalog.items() if (w := self.block_reason(k, a, day))}
        loose_terms = self.rules["blockTerminal"]
        if bad or loose_terms:
            for pid, p in procs.items():
                k = A.owner(p, procs, self.catalog)
                if k in bad: mine.setdefault(k, []).append(pid)
                elif loose_terms and p.names & A.TERMINALS: mine.setdefault("_term", []).append(pid)
        for k, pids in mine.items():
            why = bad.get(k, "block"); name = self.catalog[k]["name"] if k in self.catalog else "Terminal"; g = self.grace.get(("a", k))
            if why in ("time", "school") and g is None: self.grace[("a", k)] = now + GRACE; self.tell(t("n_school" if why == "school" else "n_app", name)); continue
            if why in ("time", "school") and now < g: continue
            if g is None or why in ("time", "school") and g > 0 and now - g > 30: self.grace[("a", k)] = now; self.tell(t("n_new" if why == "new" else "n_block", name))
            self.kill(pids, procs)
        for k in [k for k in self.grace if k[0] == "a" and k[1] not in mine and self.grace[k] < now]: del self.grace[k]
        # a program started straight from the child's folder (AppImage, download) that no installed app explains
        pid = self.report.get("pid"); p = procs.get(pid)
        if self.rules["askInstall"] and p and active is None and p.exe.startswith((self.home + "/", "/tmp/", "/var/tmp/")) and not re.search(r"/(steamapps|Steam|\.minecraft|\.var)/", p.exe):
            k = "file-" + A.fingerprint(p.exe); name = os.path.basename(p.exe)[:80]
            if k not in self.approved: self.new_app(k, name); self.kill([pid], procs)
        return procs
    # ---- websites
    def sites_now(self):
        day = self.day(); r = self.rules; out = {dec(k) for k, m in r["sites"].items() if m == 0 or day["sites"].get(k, 0) >= (m + self.plus("sites", k)) * 60}
        return out | set(r["school"]["sites"]) if not r["school"]["only"] and time.time() > self.until and school_now(r, dt.datetime.now()) else out
    def police_sites(self, site, procs, app):
        now = time.monotonic(); blocked = self.sites_now()
        if site and any(site == b or site.endswith("." + b) for b in blocked):
            g = self.grace.setdefault(("s", site), now + GRACE)
            if g - now > GRACE - TICK: self.tell(t("n_app" if self.rules["sites"].get(enc(site)) else "n_block", site))
            if now > g and app: self.kill([p.pid for p in procs.values() if A.owner(p, procs, self.catalog) == app], procs)
        else: self.grace = {k: v for k, v in self.grace.items() if k[0] != "s"}
        S.hosts(blocked); S.browsers(blocked)
    # ---- one step
    def step(self, dt_s, slow):
        self.sess = S.sessions(self.user); ids = {s["id"] for s in self.sess}
        if ids != self.sids: self.sids = ids; self.stray = 0; self.since = time.monotonic()  # a new login starts clean
        active = [s for s in self.sess if s.get("State") == "active"]
        fresh = time.monotonic() - self.report_at < 8; rep = self.report if fresh else {}
        why = self.reason()
        using = bool(active) and not why and all(s.get("LockedHint") != "yes" for s in active); idle = float(rep.get("idle", 0)) >= IDLE
        app = None; site = None; procs = {}; free = False
        with self.lock:
            if active:
                if rep.get("pid") or rep.get("cls"):
                    procs = A.processes(self.uid); app = A.by_window(rep.get("cls"), self.catalog) or (A.owner(procs[rep["pid"]], procs, self.catalog) if rep.get("pid") in procs else None)
                k = next((k for k in self.own if rep.get("pid") and rep["pid"] == self.own_pid(k)), None)
                if k: app = k if k in self.catalog else None; rep = {**rep, "site": self.lin_host if k == "lin-browser" else None}
                free = app == "lin-browser" or app in self.always()
                site = rep.get("site") if app and (app == "lin-browser" or self.catalog[app]["browser"]) and S.valid_site(str(rep.get("site") or "")) else None
            if idle and not (app and (self.catalog[app]["browser"] or self.catalog[app]["media"])): using = free = False  # videos and gamepads count, an empty chair does not
            if using or free and active:
                d = self.day()
                if not free: d["total"] += dt_s; d["out"] = d.get("out", False) or self.left() <= 0  # always allowed things do not use up the day
                if app: d["apps"][app] = d["apps"].get(app, 0) + dt_s
                if site: k = enc(re.sub(r"^(www|m)\.", "", site)); d["sites"][k] = d["sites"].get(k, 0) + dt_s; site = dec(k)
            left = self.left(); now = dt.datetime.now()  # the day's minutes or the allowed hours, whichever ends first
            if time.time() >= self.until: left = min(left, max(self.late(), closing(self.hours(), now) if in_hours(self.hours(), now.strftime("%H:%M")) else 0))
            for m in (10, 5, 1):
                if using and 0 < left <= m * 60 and (self.today(), m, self.limit()) not in self.warned: self.warned.add((self.today(), m, self.limit())); self.warned |= {(self.today(), x, self.limit()) for x in (10, 5, 1) if x > m}; self.tell(t("n_left", dur(max(1, round(left / 60))))) ; break
            if active and not why: procs = self.police(app)
            if slow or self.grace: self.police_sites(site, procs, app)
        self.enforce(why, active, fresh, rep)
        self.keep_helper(active)
    def enforce(self, why, active, fresh, rep):
        now = time.monotonic()
        if why:
            if self.first: self.stopped = {i: p.start for i, p in A.processes(self.uid).items()}  # some were paused before a restart or an update. A frozen group hides which, so all of them get woken later
            if self.locked != why:
                if not self.locked: self.locked_since = now
                self.locked = why; self.home_on = self.home_on or why == "manual"; self.dirty.set()  # a parent's own lock always brings Lin Desktop to the front
            for k in self.own:
                if self.own_pid(k) and not self.own_ok(k): self.own[k].terminate()
            for s in self.sess:
                if s.get("Type") == "tty": S.run("loginctl", "terminate-session", s["id"])
            if active and any(s.get("Type") in ("x11", "wayland", "mir") for s in active):
                if now - self.since > 20 or fresh: self.hold(self.always())  # a desktop that is still starting must not be paused halfway
                covered = fresh and (self.report.get("overlay") is True or not self.covered(why, self.front(rep)))
                self.stray = 0 if covered else self.stray + 1
                if self.stray * TICK > 14 and all(s.get("LockedHint") != "yes" for s in active):  # our window is missing or hidden: use the system lock screen
                    [S.run("loginctl", "lock-session", s["id"]) for s in active]; self.stray = 0  # after unlocking, the window gets a new chance; nobody is thrown out
        elif self.locked or self.first or self.stopped:
            procs = A.processes(self.uid); self.wake(set(procs) if self.first else set(self.stopped), procs)
            self.locked = None; self.home_on = False; self.stray = 0; self.stopped = {}; S.freeze(self.uid, False); self.dirty.set()
        self.first = False
        if os.path.exists(S.EXPIRY): S.open_login()
    def keep_helper(self, active):
        if self.helper and self.helper.poll() is not None: self.helper = None
        if not any(s.get("Type") in ("x11", "wayland", "mir") for s in active):
            if self.helper: self.helper.terminate()
            return
        if self.helper: return
        self.helper = self.spawn("session")
    # ---- requests from windows on this computer
    def status(self):
        with self.lock:
            d = self.day(); why = self.reason(); r = self.rules
            name = lambda k: self.catalog[k]["name"] if k in self.catalog else dec(k)
            week = [(dt.date.today() - dt.timedelta(days=6 - i)) for i in range(7)]
            al = self.always(); sc = school_now(r, dt.datetime.now()); h = self.hours(); tom = day_rule(r, (dt.date.today() + dt.timedelta(days=1)).isoformat())
            if h["from"] < h["to"] <= time.strftime("%H:%M"): h = tom  # today is over, so say when it opens next
            caps = [[kind, k, name(k) if kind == "apps" else dec(k), max(0, int((m + self.plus(kind, k)) * 60 - d[kind].get(k, 0)))] for kind in ("apps", "sites") for k, m in sorted(r[kind].items()) if m > 0 and k not in al]
            return {"limited": self.limited(why), "allowed": [[k, self.catalog[k]["name"], self.catalog[k]["icon"]] for k in sorted(al)], "running": sorted(self.running()) if self.limited(why) else [], "lin": bool(r["always"]["urls"]), "school": None if not sc else "" if sc[0] == sc[1] else sc[1], "lang": self.control.get("lang") or self.cfg.get("lang", "sr"), "used": int(d["total"]), "limit": self.limit() * 60, "left": max(0, -int(-self.left() // 60) * 60), "lock": why, "from": h["from"], "to": h["to"], "next": tom["from"], "caps": caps, "allowAsk": r["allowAsk"], "askInstall": r["askInstall"], "waiting": [self.reqs[k] for k in self.pending()][-5:], "apps": [[name(k), int(v)] for k, v in sorted(d["apps"].items(), key=lambda x: -x[1])[:8] if v >= 30], "week": [[x.weekday(), int(self.days.get(x.isoformat(), {}).get("total", 0))] for x in week], "viewing": self.viewing(), "stars": self.stars()}
    def stars(self):
        """The last 7 days: 'yes' when the child stopped before the time ran out, 'now' for today while that is still possible."""
        out = []; b = self.control.get("bonus"); b = b if isinstance(b, dict) else {}
        for i in range(6, -1, -1):
            x = dt.date.today() - dt.timedelta(days=i); k = x.isoformat(); d = self.days.get(k) or {}; lim = limit_for(self.rules, k, b) * 60; won = d.get("total", 0) >= 60 and not d.get("out") and d["total"] < lim
            out.append([x.weekday(), "no" if not won else "now" if not i else "yes"])
        return out
    def viewing(self):
        v = self.control.get("viewing"); return isinstance(v, (int, float)) and abs(time.time() * 1000 - v) < 30000
    def handle(self, m, uid):
        c = m.get("cmd"); ok = uid in (self.uid, 0)
        if not ok: return {"error": "denied", "user": self.user, "lang": self.control.get("lang") or self.cfg.get("lang", "sr")}
        if c == "status": return self.status()
        if c == "report":
            with self.lock:
                self.report = {"pid": m.get("pid") if isinstance(m.get("pid"), int) else None, "cls": str(m.get("cls") or "")[:200], "site": str(m.get("site") or "")[:200].lower(), "idle": m.get("idle") if isinstance(m.get("idle"), (int, float)) else 0, "overlay": m.get("overlay") is True}; self.report_at = time.monotonic(); n, self.notes = self.notes, []
                why = self.reason(); cover = self.covered(why, self.front(self.report)) if why else False
            return {**self.status(), "notes": n, "cover": cover}
        if c == "pids": return {"pids": self.running().get(str(m.get("key")), [])}
        if c == "home":
            with self.lock: self.home_on = True
            return {"ok": True}
        if c == "open":
            with self.lock: return self.open(str(m.get("key") or ""))
        if c == "lin":
            with self.lock:
                if m.get("host") is not None: self.lin_host = str(m["host"])[:200]
                up, self.lin_raise = self.lin_raise, False; why = self.reason()
                return {"lang": self.control.get("lang"), "urls": self.rules["always"]["urls"], "blocked": sorted(self.sites_now()), "raise": up, "close": bool(why) and not self.own_ok("lin-browser")}
        if c == "frame":
            f = m.get("data")
            if self.viewing() and isinstance(f, str) and re.fullmatch(r"data:image/jpeg;base64,[A-Za-z0-9+/=]{100,390000}", f): self.frame = f; self.dirty.set()
            return {}
        if c == "ask":
            with self.lock:
                if len(self.pending()) >= 5: return {"error": "too_many"}
                note = str(m.get("note") or "")[:300]
                if m.get("type") in ("time", "more"):
                    if not self.rules["allowAsk"]: return {"error": "no_ask"}
                    if type(m.get("minutes")) is not int or not 1 <= m["minutes"] <= 720: return {"error": "bad"}
                if m.get("type") == "more":  # for one app or website that has its own limit
                    kind, k = m.get("kind"), str(m.get("key") or "")
                    if kind not in ("apps", "sites") or not self.rules[kind].get(k): return {"error": "bad"}
                    if any(self.reqs[i].get("key") == k for i in self.pending()): return {"error": "too_many"}
                    self.request({"type": "more", "kind": kind, "key": k, "name": self.catalog[k]["name"] if k in self.catalog else dec(k), "minutes": m["minutes"], "day": self.today()}); return {"ok": True}
                if m.get("type") == "time":
                    if any(self.reqs[k]["type"] == "time" for k in self.pending()): return {"error": "too_many"}
                    self.request({"type": "time", "minutes": m["minutes"], "day": self.today(), **({"note": note} if note else {})}); return {"ok": True}
                if m.get("type") == "site":
                    h = str(m.get("url") or "").lower()
                    if not S.valid_site(h): return {"error": "bad"}
                    if any(self.reqs[k].get("url") == h for k in self.pending()): return {"ok": True}
                    self.request({"type": "site", "url": h, "name": h}); return {"ok": True}
                if m.get("type") == "install":
                    p = str(m.get("pkg") or "").strip()
                    if not S.valid_pkg(p): return {"error": "bad_pkg"}
                    self.request({"type": "install", "pkg": p, "name": p, **({"note": note} if note else {})}); return {"ok": True}
            return {"error": "bad"}
        if c == "code":
            with self.lock:
                w = self.wait_until - time.monotonic()
                if w > 0: return {"error": "wait", "seconds": int(w) + 1}
                self.wait_until = time.monotonic() + 1  # one guess at a time
            code = str(m.get("code") or "")[:200]; good = any(verify(code, c) for c in [self.control.get("code"), *list((self.control.get("codes") or {}).values())[:8]] if isinstance(c, dict))
            with self.lock:
                if not good:
                    self.fails += 1
                    if self.fails >= 5: self.wait_until = time.monotonic() + min(60 * 2 ** (self.fails - 5), 3600)
                    return {"error": "bad_code"}
                self.fails = 0; self.until = time.time() + 1800; self.persist()
            return {"ok": True}
        return {"error": "bad"}
    def serve(self):
        os.makedirs(RUN, exist_ok=True); os.chmod(RUN, 0o755)
        try: os.unlink(SOCK)
        except OSError: pass
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.bind(SOCK); os.chmod(SOCK, 0o666); s.listen(16)
        gate = threading.BoundedSemaphore(24)
        def one(c):
            try:
                with c:
                    c.settimeout(5); uid = struct.unpack("3i", c.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]; buf = b""
                    while not buf.endswith(b"\n") and len(buf) < 420000:
                        x = c.recv(65536)
                        if not x: return
                        buf += x
                    m = json.loads(buf); c.sendall(json.dumps(self.handle(m, uid) if isinstance(m, dict) else {}).encode() + b"\n")
            except (OSError, ValueError): pass
            finally: gate.release()
        while not self.stop.is_set():
            c, _ = s.accept(); gate.acquire(); threading.Thread(target=one, args=(c,), daemon=True).start()
    # ---- cloud
    def on_control(self, c):
        with self.lock:
            if c.get("locked") is True and self.control.get("locked") is not True: self.until = 0  # a fresh lock from the parent beats an earlier code
            self.control = c; set_lang(c.get("lang")); self.answers()
            if c.get("remove") is True and not self.removed: self.removed = True; threading.Thread(target=self.uninstall, daemon=True).start()
        self.dirty.set()
    def uninstall(self):
        try: self.dev.patch("state/info", {"removed": True})
        except CloudError: pass
        subprocess.Popen(["systemd-run", "--collect", "--unit=lintime-remove", sys.executable, "-I", ROOT + "/run.py", "uninstall"])
    def push(self, force):
        """Sends only what changed since the last time."""
        with self.lock:
            day = self.today(); d = self.day(); flat = {"today": day, "info/version": version(), "info/name": socket.gethostname()[:80], "info/user": self.user}
            flat[f"days/{day}/total"] = int(d["total"])
            for k in ("apps", "sites"): flat.update({f"days/{day}/{k}/{a}": int(v) for a, v in d[k].items() if v >= 30})
            for rid, r in self.reqs.items(): flat["requests/" + rid] = r
            for k, a in self.catalog.items():
                if not a["hidden"]: flat[f"catalog/{k}/name"] = a["name"]; flat[f"catalog/{k}/kind"] = "lin" if k == "lin-browser" else "browser" if a["browser"] else "terminal" if a["terminal"] else "own" if a["own"] else "app"
            flat["info/lock"] = self.reason() or "no"; flat["info/filter"] = self.filter
            todo = {k: v for k, v in flat.items() if self.sent.get(k) != v}; icons = [k for k, a in self.catalog.items() if not a["hidden"] and ("i", k) not in self.sent][:6]
        for k in icons: todo[f"catalog/{k}/icon"] = A.icon(self.catalog[k]["icon"], self.home)
        self.dev.patch("state", {**todo, "info/seen": TS})
        self.sent.update(todo); self.sent.update({("i", k): 1 for k in icons})
        with self.lock:
            new = [r for r in self.pending() if "requests/" + r in todo and r not in self.told and self.reqs[r]["type"] in ("time", "more")]
            if new: self.told.update(new); self.persist(); threading.Thread(target=alert.ring, args=(self.control,), daemon=True).start()
        if icons: self.dirty.set()
        for k in list(d["sites"]):
            if d["sites"][k] >= 60 and k not in self.site_icons:
                self.site_icons.add(k); ic = update.favicon(dec(k))
                if ic: self.dev.put("state/icons/" + k, ic)
                break
    def uploader(self):
        last = 0; had = True; wait = 0  # had: a picture may be left from before a restart
        while not self.stop.is_set():
            self.dirty.wait(5); view = self.viewing()
            try:
                if view and self.frame: f, self.frame = self.frame, None; self.dev.put("state/screen", {"frame": f, "at": TS}); had = True
                elif had and not view: self.dev.put("state/screen", None); had = False
                if time.monotonic() - last > (6 if self.dirty.is_set() and not view else 30): self.dirty.clear(); last = time.monotonic(); self.push(False)
                wait = 0
            except (CloudError, OSError) as e:
                self.dev.forget(); wait = min((wait or 5) * 2, 300); print("cloud:", e, flush=True)
            self.stop.wait(wait or 1)
    def main(self):
        os.makedirs(os.path.dirname(STATE), exist_ok=True, mode=0o700)
        for f in (self.serve, self.uploader, lambda: self.dev.follow(self.on_control, self.stop), lambda: update.loop(self)): threading.Thread(target=f, daemon=True).start()
        def say(s): self.filter = s; self.dirty.set()
        names = threading.Thread(target=family.loop, args=(lambda: self.rules["adult"], self.stop, say, S.install), daemon=True); names.start()
        signal.signal(signal.SIGTERM, lambda *_: self.stop.set())
        prev = time.monotonic(); n = 0; polk = None
        while not self.stop.wait(TICK):
            now = time.monotonic(); d = min(now - prev, 10); prev = now
            try:
                if n % 30 == 0: self.rescan()
                p = self.rules["askInstall"]
                if p != polk: S.polkit(self.user, p); polk = p
                self.step(d, n % 15 == 0)
                if now - self.last_save > 30: self.persist()
            except Exception as e: import traceback; traceback.print_exc()
            n += 1
        self.persist(); family.lift()
        for p in (self.helper, *self.own.values()):
            if p: p.terminate()
        if S.run("systemctl", "is-system-running").stdout.strip() == "stopping":  # paused programs cannot close themselves and would hold up the shutdown for 90 seconds
            S.freeze(self.uid, False); self.wake(set(self.stopped), A.processes(self.uid))

def main():
    cfg = load(CONFIG)
    if not cfg: print("LinTime is not set up yet. Run: sudo lintime setup"); return 0
    old = os.umask(0o022)
    try: S.place()
    except OSError as e: print("place:", e, flush=True)
    os.umask(old); Daemon(cfg).main(); return 0
