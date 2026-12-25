"""Whole-system try-out: plays the parent (local Firebase) and the child (test Linux). Needs the emulators and the lintime-preview container."""
import json, os, subprocess, sys, time, urllib.request
SHOT = os.environ.get("SHOTS", "/tmp"); NS = "ns=lintime-default-rtdb"; bad = 0
def http(m, url, data=None):
    r = urllib.request.Request(url, None if data is None else json.dumps(data).encode(), {"Content-Type": "application/json"}, method=m)
    return json.load(urllib.request.urlopen(r, timeout=10))
P = http("POST", "http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key=x", {"email": "roditelj@primer.test", "password": "test-1234", "returnSecureToken": True}); UID, TOK = P["localId"], P["idToken"]
def db(m, path, data=None): m = 'DELETE' if m == 'PUT' and data is None else m; return http(m, f"http://127.0.0.1:9000/{path}.json?{NS}&auth={TOK}", data)
DEV = next(d for d in db("GET", f"users/{UID}/devices") if (db("GET", f"devices/{d}/state/info") or {}).get("name") == "deciji-komp"); C, S = f"devices/{DEV}/control", f"devices/{DEV}/state"
def sh(c):
    try: r = subprocess.run(["docker", "exec", "lintime-preview", "bash", "-c", c], capture_output=True, text=True, timeout=15); return (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired: return "timeout"
def kid(c): return sh(f"cd /home/dete; runuser -u dete -- env DISPLAY=:1 HOME=/home/dete XDG_RUNTIME_DIR=/run/user/1002 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1002/bus bash -c '{c}'")
def start(name, cmd): kid(f"systemd-run --user --scope --unit=app-{name}-{int(time.time()*1000)%100000} {cmd} >/dev/null 2>&1 &")
def ask(**k): return json.loads(kid("python3 -I -c \"import sys,json; sys.path.insert(0,\\\"/opt/lintime/current\\\"); from lintime.common import call; print(json.dumps(call(**json.loads(sys.argv[1]))))\" " + json.dumps(json.dumps(k))))
def shot(n): sh("DISPLAY=:1 import -window root /root/s.png"); subprocess.run(["docker", "cp", "-q", "lintime-preview:/root/s.png", f"{SHOT}/{n}.png"])
def fresh(): db("PUT", C + "/locked", True); time.sleep(1.5); db("PUT", C + "/locked", None)  # a lock from the panel ends any earlier 30 minutes
def wait(what, f, sec=12):
    global bad; t = time.time(); v = None
    while time.time() - t < sec:
        try: v = f()
        except Exception as e: v = None; err = e
        if v: print(f"  ok  {what} ({time.time()-t:.0f}s)", flush=True); return v
        time.sleep(.5)
    bad += 1; print(f"  NO  {what}", flush=True)
running = lambda n: sh(f"pgrep -x {n}") != ""
parts = sys.argv[1:] or ["lock", "apps", "ask", "view", "sites", "new", "always", "lin", "school"]
if "lock" in parts:
    print("LOCK"); start("org.xfce.mousepad", "mousepad"); wait("app is open", lambda: running("mousepad")); db("PUT", C + "/locked", True)
    wait("lock screen covers the desktop", lambda: "LinTime" in kid("xdotool getactivewindow getwindowname") and ask(cmd="status")["lock"] == "manual")
    wait("login is closed for the child", lambda: sh("chage -l dete | grep Account").endswith("1970")); wait("programs are paused", lambda: "1" in sh("cat /sys/fs/cgroup/user.slice/user-1002.slice/user@1002.service/app.slice/app-*/cgroup.freeze")); time.sleep(1); shot("lock")
    wait("a wrong code is refused", lambda: ask(cmd="code", code="000000").get("error") == "bad_code"); time.sleep(1.2)
    kid("xdotool type --delay 30 test-1234; xdotool key Return"); wait("the right code, typed on the lock screen, unlocks", lambda: ask(cmd="status")["lock"] is None); wait("login works again", lambda: sh("chage -l dete | grep Account").endswith("never")); wait("programs continue", lambda: "1" not in sh("cat /sys/fs/cgroup/user.slice/user-1002.slice/user@1002.service/app.slice/app-*/cgroup.freeze") and running("mousepad")); shot("unlocked"); db("PUT", C + "/locked", None)
if "apps" in parts:
    print("APPS"); running("mousepad") or start("org.xfce.mousepad", "mousepad"); wait("app is open", lambda: running("mousepad")); wait("the panel gets the app list with logos", lambda: str((db("GET", S + "/catalog/org,xfce,mousepad") or {}).get("icon", "")).startswith("data:image"), 60)
    db("PUT", C + "/rules/apps", {"org,xfce,mousepad": 0}); wait("a blocked app closes", lambda: not running("mousepad"), 15); shot("blocked"); db("PUT", C + "/rules/apps", None)
    db("PUT", C + "/rules/blockTerminal", True); start("debian-xterm", "xterm"); time.sleep(1); wait("a blocked terminal closes", lambda: not running("xterm"), 15); db("PUT", C + "/rules/blockTerminal", False)
if "ask" in parts:
    print("ASK"); before = ask(cmd="status")["limit"]; wait("child asks for 30 minutes", lambda: ask(cmd="ask", type="time", minutes=30).get("ok")); rid = wait("the parent sees it", lambda: [k for k, r in (db("GET", S + "/requests") or {}).items() if r["type"] == "time" and k not in (db("GET", C + "/answers") or {})])
    if rid: day = time.strftime("%Y-%m-%d", time.gmtime()); had = db("GET", f"{C}/bonus/{day}") or 0; db("PATCH", C, {f"bonus/{day}": had + 30, f"answers/{rid[0]}": {"ok": True, "at": {".sv": "timestamp"}}}); wait("30 minutes are added", lambda: ask(cmd="status")["limit"] == before + 1800)
    wait("an odd package name is refused", lambda: ask(cmd="ask", type="install", pkg="-o x; reboot").get("error") == "bad_pkg"); ask(cmd="ask", type="install", pkg="sl"); rid = wait("the parent sees an install request", lambda: [k for k, r in (db("GET", S + "/requests") or {}).items() if r.get("pkg") == "sl"])
    if rid: db("PUT", f"{C}/answers/{rid[-1]}", {"ok": True, "at": {".sv": "timestamp"}}); wait("after yes it installs itself", lambda: sh("command -v /usr/games/sl"), 60)
if "view" in parts:
    print("VIEW"); db("PUT", C + "/viewing", {".sv": "timestamp"}); f = wait("the parent sees the screen", lambda: (db("GET", S + "/screen") or {}).get("frame")); time.sleep(1); shot("viewing")
    if f: import base64; open(SHOT + "/frame.jpg", "wb").write(base64.b64decode(f.split(",")[1])); print("      picture:", len(f) // 1024, "KB")
    db("PUT", C + "/viewing", None); wait("the picture is deleted when they stop", lambda: db("GET", S + "/screen") is None, 45)
if "sites" in parts:
    print("SITES"); db("PUT", C + "/rules/sites", {"example,org": 0}); wait("a blocked site does not open", lambda: "0.0.0.0 www.example.org" in sh("cat /etc/hosts") and "example.org" in sh("cat /etc/firefox/policies/policies.json /etc/opt/chrome/policies/managed/lintime.json"), 45); print("     ", sh("curl -sS -m 5 https://example.org 2>&1 | head -1")); db("PUT", C + "/rules/sites", None); wait("and opens again after", lambda: "example.org" not in sh("cat /etc/hosts"), 45)
GAME = f"igra{int(time.time()) % 100000}"  # a new name each time: an app stays approved
if "new" in parts:
    print("NEW APPS"); db("PUT", C + "/rules/askInstall", True); time.sleep(2); kid("mkdir -p ~/.local/share/applications ~/igra; cp /usr/bin/galculator ~/igra/@@; printf \"[Desktop Entry]\\nType=Application\\nName=@@\\nExec=/home/dete/igra/@@\\nIcon=applications-games\\n\" > ~/.local/share/applications/@@.desktop".replace("@@", GAME)); start("@@".replace("@@", GAME), "/home/dete/igra/@@".replace("@@", GAME)); time.sleep(1)
    rid = wait("a new app waits for the parent", lambda: [k for k, r in (db("GET", S + "/requests") or {}).items() if r.get("app") == "@@".replace("@@", GAME)], 75); wait("and is closed until then", lambda: not running("@@".replace("@@", GAME)), 20)
    if rid: db("PUT", f"{C}/answers/{rid[-1]}", {"ok": True, "at": {".sv": "timestamp"}}); time.sleep(4); start("@@".replace("@@", GAME), "/home/dete/igra/@@".replace("@@", GAME)); time.sleep(8); wait("after yes it stays open", lambda: running("@@".replace("@@", GAME)), 5)
def paused(n):
    """True when every process with this name is stopped or in a frozen group."""
    return sh(f"""r=yes; for p in $(pgrep -x {n}); do s=$(awk '{{print $3}}' /proc/$p/stat); g=$(cut -d: -f3 /proc/$p/cgroup); [ "$s" = T ] || [ "$(cat /sys/fs/cgroup$g/cgroup.freeze 2>/dev/null)" = 1 ] || r=no; done; pgrep -x {n} >/dev/null || r=gone; echo $r""") == "yes"
title = lambda: kid("xdotool getactivewindow getwindowname"); lin = lambda: "Lin Browser" in title()
def lin_go(url): kid(f"xdotool key ctrl+l; sleep .2; xdotool type --delay 12 {json.dumps(url)}; xdotool key Return")
if "always" in parts:
    print("ALWAYS ALLOWED"); fresh(); db("PUT", C + "/rules/apps", None); db("PUT", C + "/rules/blockTerminal", False); db("PUT", C + "/rules/askInstall", False); db("PUT", C + "/rules/always", {"apps": {"galculator": True, "lin-calc": True, "org,gnome,Epiphany": True}, "urls": {"example,org": True, "youtube,com~swatch?v=jNQXAc9IVRw": True}}); start("org.xfce.mousepad", "mousepad"); time.sleep(2)
    now = db("GET", C + "/rules") or {}; db("PATCH", C + "/rules", {"from": "00:00", "to": "00:01"}); st = wait("time is up, but two things stay allowed", lambda: (lambda x: x if x["lock"] == "hours" and x["limited"] else None)(ask(cmd="status"))); print("      allowed:", st and st["allowed"], "Lin Browser:", st and st["lin"])
    wait("a browser never counts as always allowed", lambda: st and [k[0] for k in st["allowed"]] == ["galculator", "lin-calc"]); wait("the lock screen shows", lambda: title() == "LinTime"); time.sleep(1); shot("limited"); kid("xdotool mousemove 500 310 click 1"); wait("a click on Lin Desktop opens Lin Calculator", lambda: "Lin " in title()); sh("pkill -f run.py.calcwin"); ask(cmd="home"); wait("other programs are paused", lambda: paused("mousepad"))
    wait("a paused or unknown app cannot be opened", lambda: ask(cmd="open", key="org,xfce,mousepad").get("error") == "locked"); ask(cmd="open", key="galculator"); wait("the allowed app opens in front", lambda: "galculator" in title().lower()); time.sleep(5); wait("and keeps working", lambda: "galculator" in title().lower() and not paused("galculator")); shot("allowed-app")
    print(" CHEATING"); start("galculator", "epiphany --private-instance"); wait("a browser disguised as the allowed app is paused", lambda: paused("epiphany") , 15); kid("mkdir -p ~/x; cp /usr/bin/galculator ~/x/galculator"); start("galculator", "/home/dete/x/galculator"); time.sleep(4); wait("a copied program with the same name is paused", lambda: "no" not in (x := sh("""for p in $(pgrep -u dete); do [ "$(readlink /proc/$p/exe)" = /home/dete/x/galculator ] || continue; g=$(cut -d: -f3 /proc/$p/cgroup); [ "$(awk '{print $3}' /proc/$p/stat)" = T ] || [ "$(cat /sys/fs/cgroup$g/cgroup.freeze)" = 1 ] && echo yes || echo no; done""")) and "yes" in x); start("debian-xterm", "xterm"); wait("a terminal is paused", lambda: paused("xterm"), 15)
    sh("pkill -KILL epiphany; pkill -KILL xterm; pkill -KILL galculator"); wait("closing the app brings the lock screen back", lambda: title() == "LinTime")
if "lin" in parts:
    print("LIN BROWSER"); ask(cmd="open", key="lin-browser"); wait("opens while time is up", lin); time.sleep(2); shot("lin-home"); lin_go("example.org"); wait("an allowed site loads", lambda: (time.sleep(3), ask(cmd="lin")["urls"])[1] and "example,org" in str(json.loads(sh("cat /var/lib/lintime/state.json"))["days"]), 40); shot("lin-ok")
    wait("the child can ask for a website", lambda: ask(cmd="ask", type="site", url="scratch.mit.edu").get("ok")); ask(cmd="open", key="lin-calc"); wait("Lin Calculator opens", lambda: "Lin " in title() and not lin()); kid("xdotool type 12*7; xdotool key Return; xdotool type 84+16; xdotool key Return"); time.sleep(1); shot("calc"); ask(cmd="home"); wait("the way back to Lin Desktop works", lambda: title() == "LinTime"); time.sleep(2); shot("desktop"); ask(cmd="open", key="lin-browser"); wait("and back to the browser", lin); time.sleep(2)
    for n, u in (("lin-yt", "youtube.com"), ("lin-sub", "https://example.org@youtube.com/"), ("lin-video", "https://www.youtube.com/watch?v=aaaaaaaaaaa"), ("lin-file", "file:///etc/passwd")): lin_go(u); time.sleep(2.5); shot(n)
    lin_go("https://www.youtube.com/watch?v=jNQXAc9IVRw"); time.sleep(9); shot("lin-one-video"); used = json.loads(sh("cat /var/lib/lintime/state.json"))["days"]; print("      sites seen:", {k: list(v["sites"]) for k, v in used.items()}); db("PUT", C + "/locked", True); wait("a manual lock closes it too", lambda: title() == "LinTime" and not ask(cmd="status")["limited"]); db("PUT", C + "/locked", None)
if "school" in parts:
    print("SCHOOL"); fresh(); db("PATCH", C + "/rules", {"from": "00:00", "to": "00:00", "weekday": 1440, "weekend": 1440}); wait("the computer is open", lambda: ask(cmd="status")["lock"] is None); days = {f"d{i}": {"all": True} for i in range(1, 8)}
    db("PUT", C + "/rules/school", {"on": False, "what": "only", "days": days}); time.sleep(3); wait("switched off, it does nothing", lambda: ask(cmd="status")["lock"] is None); db("PUT", C + "/rules/school/on", True); wait("switched on, only always allowed things work", lambda: ask(cmd="status")["lock"] == "school" and title() == "LinTime"); time.sleep(1); shot("school")
    other = f"d{int(sh('date +%u')) % 7 + 1}"; db("PUT", C + "/rules/school/days", {other: {"all": True}}); wait("other days are not affected", lambda: ask(cmd="status")["lock"] is None); db("PUT", C + "/rules/school", {"on": True, "what": "list", "days": days, "sites": {"youtube,com": True}}); wait("or only the picked sites are blocked, the rest works", lambda: "www.youtube.com" in sh("cat /etc/hosts") and ask(cmd="status")["lock"] is None, 45)
    db("PUT", C + "/rules/school", None); wait("programs continue after everything", lambda: not paused("mousepad")); wait("youtube is open again", lambda: "youtube" not in sh("cat /etc/hosts"), 45)
print("problems:", bad); sys.exit(bool(bad))
