"""Paths, settings, translations and the local socket shared by every part of LinTime."""
import json, os, re, socket, tempfile

REPO = "bakipakilaki-cpu/lintime"
SITE = "https://lintime.web.app"
API_KEY = "AIzaSyCTofVhdusVwtP96IybyR4GS1uldsSanjc"  # identifies the project; not a secret
DB_URL = "https://lintime-default-rtdb.firebaseio.com"
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
ETC, VAR, RUN = "/etc/lintime", "/var/lib/lintime", "/run/lintime"
CONFIG, STATE, SOCK = ETC + "/config.json", VAR + "/state.json", RUN + "/lintime.sock"
DEFAULT_RULES = {"weekday": 120, "weekend": 180, "from": "08:00", "to": "21:00", "askInstall": True, "blockTerminal": False, "allowAsk": True, "adult": False}

def version():
    try:
        with open(os.path.join(ROOT, "VERSION")) as f: return f.read().strip()
    except OSError: return "0"

def load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return default

def save(path, data, mode=0o600):
    """Atomic write, so a power cut never leaves half a file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False); f.flush(); os.fsync(f.fileno())
    os.chmod(tmp, mode); os.replace(tmp, path)

_ENC = {".": ",", "#": "~h", "$": "~d", "/": "~s", "[": "~l", "]": "~r"}
def enc(s): return re.sub(r"[.#$/\[\]]", lambda m: _ENC[m[0]], re.sub(r"[\x00-\x1f\x7f]", "", s))[:200] or "_"
_DEC = {v[1]: k for k, v in _ENC.items() if v[0] == "~"}
def dec(s): return re.sub(r"~([hdslr])", lambda m: _DEC[m[1]], s.replace(",", "."))

def call(cmd, timeout=6, **data):
    """One request to the LinTime service, one JSON answer."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout); s.connect(SOCK)
        s.sendall(json.dumps({"cmd": cmd, **data}).encode() + b"\n")
        buf = b""
        while not buf.endswith(b"\n"):
            part = s.recv(65536)
            if not part: break
            buf += part
    return json.loads(buf or b"{}")

T = {
 "calc": ("Lin Kalkulator", "Lin Calculator", "Lin Калькулятор"), "book": ("Sveska", "Notebook", "Тетрадь"), "wipe": ("Obriši", "Clear", "Очистить"), "cant": ("Ne može", "Not possible", "Нельзя"), "works": ("Ovo radi i sada:", "These still work:", "Это работает и сейчас:"), "parent_btn": ("Roditelj je tu", "Parent is here", "Родитель рядом"), "lb_on": ("Na listi", "On the list", "В списке"), "lb_off": ("Nije na listi", "Not on the list", "Нет в списке"), "lb_ask": ("Pitaj roditelja da ga doda", "Ask a parent to add it", "Попросить родителя добавить"), "lb_mine": ("Nazad na moje sajtove", "Back to my websites", "Назад к моим сайтам"), "lb_foot": ("Ovi sajtovi rade uvek, i kad istekne vreme. Listu pravi roditelj.", "These work even when time is up. Your parent makes the list.", "Они работают всегда, даже когда время вышло. Список составляет родитель."), "lb_reload": ("Učitaj ponovo", "Reload", "Обновить"), "lb_fwd": ("Napred", "Forward", "Вперёд"),
 "always": ("Uvek dozvoljeno", "Always allowed", "Всегда разрешено"), "t_school": ("Vreme je za školu.", "It's school time.", "Время для школы."), "d_school": ("Školski režim traje do {a}. Do tada radi samo ono što je uvek dozvoljeno.", "School mode lasts until {a}. Until then only always allowed things work.", "Школьный режим действует до {a}. До этого работает только то, что всегда разрешено."), "d_school_all": ("Školski režim traje ceo dan. Radi samo ono što je uvek dozvoljeno.", "School mode lasts all day. Only always allowed things work.", "Школьный режим действует весь день. Работает только то, что всегда разрешено."), "n_school": ("{a}: počinje školski režim. Zatvara se za minut.", "{a}: school mode is starting. It closes in a minute.", "{a}: начинается школьный режим. Закроется через минуту."),
 "lb_addr": ("Upiši adresu sa liste", "Type an address from the list", "Введите адрес из списка"), "lb_home": ("Tvoji sajtovi", "Your websites", "Твои сайты"), "lb_none": ("Roditelj još nije dodao nijedan sajt.", "Your parent has not added any websites yet.", "Родитель ещё не добавил сайты."), "lb_no": ("{a} nije na listi.", "{a} is not on the list.", "{a} нет в списке."), "lb_no_d": ("Lin Browser otvara samo sajtove koje je roditelj dodao.", "Lin Browser opens only the websites your parent added.", "Lin Browser открывает только сайты, которые добавил родитель."), "lb_back": ("Nazad", "Back", "Назад"), "lb_start": ("Početna", "Start", "Главная"), "lb_go": ("Otvori", "Open", "Открыть"),
 "my_time": ("Moje vreme", "My time", "Моё время"), "left_today": ("Ostalo ti je danas", "Left today", "Осталось на сегодня"),
 "used": ("Iskorišćeno {a} od {b}", "Used {a} of {b}", "Использовано {a} из {b}"), "today": ("Danas", "Today", "Сегодня"), "week": ("Ove nedelje", "This week", "На этой неделе"),
 "sees": ("Šta roditelj vidi", "What your parent sees", "Что видит родитель"),
 "sees_list": ("•  koliko dugo koristiš komp\n•  koje aplikacije i sajtove otvaraš\n•  tvoj ekran, i tada ti piše „Roditelj gleda ekran“", "•  how long you use the computer\n•  which apps and websites you open\n•  your screen, and then you see “A parent is viewing the screen”", "•  сколько ты сидишь за компьютером\n•  какие приложения и сайты открываешь\n•  твой экран, и тогда ты видишь «Родитель смотрит экран»"),
 "ask_more": ("Pitaj roditelja za još", "Ask a parent for more", "Попроси у родителя ещё"), "ask_install": ("Traži novu aplikaciju", "Ask for a new app", "Попросить приложение"),
 "app_name": ("Ime aplikacije, na primer krita", "App name, for example krita", "Название, например krita"), "note": ("Poruka roditelju (ne mora)", "Message to your parent (optional)", "Сообщение родителю (не обязательно)"), "send": ("Pošalji", "Send", "Отправить"),
 "sent": ("Poslato. Sačekaj odgovor.", "Sent. Wait for an answer.", "Отправлено. Жди ответа."), "asked": ("Poslato. Tražiš još {a}.", "Sent. You asked for {a} more.", "Отправлено. Ты просишь ещё {a}."), "no_ask": ("Roditelj je isključio zahteve.", "Your parent turned requests off.", "Родитель отключил запросы."), "bad_pkg": ("Upiši ime programa bez razmaka, na primer krita.", "Enter the program name without spaces, for example krita.", "Введите название без пробелов, например krita."), "too_many": ("Već imaš zahteve koji čekaju.", "You already have requests waiting.", "Твои запросы уже ждут ответа."),
 "t_time": ("Za danas je dosta.", "That's enough for today.", "На сегодня хватит."), "t_hours": ("Komp sada ne radi.", "The computer is off for now.", "Сейчас компьютер недоступен."), "t_manual": ("Vreme je isteklo.", "Time is up.", "Время вышло."),
 "d_time": ("Iskorišćeno je tvojih {a}. Komp te čeka sutra od {b}, a programi ostaju otvoreni.", "You used your {a}. The computer is back tomorrow from {b}, and your programs stay open.", "Ты использовал свои {a}. Компьютер ждёт завтра с {b}, программы останутся открытыми."), "d_hours": ("Komp radi od {a} do {b}. Programi ostaju otvoreni.", "The computer works from {a} to {b}. Your programs stay open.", "Компьютер работает с {a} до {b}. Программы останутся открытыми."), "d_manual": ("Tvoji programi ostaju otvoreni i čekaju te.", "Your programs stay open and wait for you.", "Твои программы останутся открытыми и подождут тебя."),
 "parent_here": ("Roditelj je tu? Upiši šifru", "Parent here? Enter the code", "Родитель рядом? Введите код"), "unlock": ("Otključaj na 30 min", "Unlock for 30 min", "Открыть на 30 мин"), "bad_code": ("Šifra nije tačna.", "Wrong code.", "Неверный код."), "wait": ("Previše pokušaja. Sačekaj {a} s.", "Too many attempts. Wait {a} s.", "Слишком много попыток. Подождите {a} с."),
 "n_left": ("Ostalo je još {a}.", "{a} left.", "Осталось {a}."), "n_app": ("{a}: vreme je isteklo. Zatvara se za minut.", "{a}: time is up. It closes in a minute.", "{a}: время вышло. Закроется через минуту."), "n_block": ("{a} je blokirano.", "{a} is blocked.", "{a}: заблокировано."), "n_new": ("{a} čeka odobrenje roditelja.", "{a} is waiting for your parent's approval.", "{a}: ждёт разрешения родителя."), "n_yes": ("Roditelj je odobrio: {a}", "Your parent approved: {a}", "Родитель разрешил: {a}"), "n_no": ("Roditelj je odbio: {a}", "Your parent declined: {a}", "Родитель отклонил: {a}"), "n_inst": ("Instalirano: {a}", "Installed: {a}", "Установлено: {a}"), "n_fail": ("Nije uspela instalacija: {a}", "Could not install: {a}", "Не удалось установить: {a}"), "viewing": ("Roditelj gleda ekran", "A parent is viewing the screen", "Родитель смотрит экран"),
 "d_next": ("Komp opet radi od {a}. Programi ostaju otvoreni.", "The computer works again from {a}. Your programs stay open.", "Компьютер снова заработает с {a}. Программы останутся открытыми."), "whole": ("Ceo komp", "Whole computer", "Весь компьютер"), "cap_left": ("{a} (ostalo {b})", "{a} ({b} left)", "{a} (осталось {b})"), "what_for": ("Za šta?", "What for?", "Для чего?"), "pick": ("Izaberi koliko vremena želiš.", "Choose how much time you want.", "Выбери, сколько времени ты хочешь."), "own_time": ("Ili upiši koliko želiš", "Or enter how much you want", "Или укажи, сколько хочешь"), "h": ("h", "h", "ч"), "m": ("min", "min", "мин"), "days": ("Pon Uto Sre Čet Pet Sub Ned", "Mon Tue Wed Thu Fri Sat Sun", "Пн Вт Ср Чт Пт Сб Вс"), "off": ("LinTime trenutno ne radi.", "LinTime is not running right now.", "LinTime сейчас не работает."), "nothing": ("Danas još ništa.", "Nothing yet today.", "Сегодня пока ничего."),
 "works_no": ("Roditelj još nije izabrao šta radi i kad vreme istekne.", "Your parent has not picked anything that works after time is up yet.", "Родитель ещё не выбрал, что работает, когда время вышло."), "stars": ("Zvezde ove nedelje: {a}", "Stars this week: {a}", "Звёзды за неделю: {a}"), "stars_d": ("Zvezdu dobijaš za dan kad sam staneš pre nego što vreme istekne.", "You earn a star on each day you stop before the time runs out.", "Звезда даётся за день, когда ты остановишься раньше, чем выйдет время."),
 "open_panel": ("Otvori roditeljski panel", "Open parent dashboard", "Открыть панель родителя"), "other": ("LinTime radi", "LinTime is running", "LinTime работает"), "other_d": ("Prati vreme na nalogu „{a}“. Podešavanja su u roditeljskom panelu.", "It keeps time on the account “{a}”. Settings are in the parent dashboard.", "Он следит за временем в учётной записи «{a}». Настройки – в панели родителя."), "off_d": ("Restartuj komp. Ako se ovo ponovi, neka admin pokrene: sudo systemctl restart lintime", "Restart the computer. If this comes back, an admin can run: sudo systemctl restart lintime", "Перезагрузите компьютер. Если это повторится, администратор может выполнить: sudo systemctl restart lintime"), "not_set": ("LinTime još nije podešen. Neka admin pokrene: sudo lintime setup", "LinTime is not set up yet. An admin can run: sudo lintime setup", "LinTime ещё не настроен. Администратор может выполнить: sudo lintime setup"), "locked_app": ("Ovo sada ne radi", "This is closed for now", "Сейчас это недоступно"), "locked_app_d": ("Radi samo ono što je roditelj uvek dozvolio.", "Only the things your parent always allows work now.", "Работает только то, что родитель всегда разрешает."), "crash": ("LinTime nije mogao da se otvori", "LinTime could not open", "LinTime не удалось открыть"),
 "s_pin": ("Kod od 6 cifara iz linka", "6-digit code from the link", "Код из 6 цифр по ссылке"), "s_pin_go": ("Potvrdi", "Confirm", "Подтвердить"), "s_pin_skip": ("Kasnije", "Later", "Позже"), "s_pin_ok": ("Sve je spremno", "All set", "Всё готово"), "s_pin_ok_d": ("Mejl je potvrđen i LinTime radi. Panel je na lintime.web.app/panel.", "Your email is confirmed and LinTime is running. The dashboard is at lintime.web.app/panel.", "Почта подтверждена, LinTime работает. Панель: lintime.web.app/panel."), "e_pin": ("Kod nije tačan. Otvori link iz mejla i prepiši kod koji piše.", "That code is not right. Open the link in the email and copy the code shown there.", "Неверный код. Откройте ссылку из письма и введите код, который там показан."),
 "setup": ("Podesi LinTime", "Set up LinTime", "Настройка LinTime"), "setup_d": ("Ovo popunjava roditelj. Dete posle ne može da promeni podešavanja bez šifre.", "A parent fills this in. After that, your child cannot change settings without the code.", "Это заполняет родитель. Потом ребёнок не сможет менять настройки без кода."), "s_user": ("Nalog deteta na ovom kompu", "Child's account on this computer", "Учётная запись ребёнка"), "s_mail": ("Mejl roditelja", "Parent's email", "Почта родителя"), "s_code": ("Šifra za vreme (bar 6 znakova)", "Screen time code (at least 6 characters)", "Код экранного времени (от 6 символов)"), "s_code2": ("Ponovi šifru", "Repeat the code", "Повторите код"), "s_go": ("Sačuvaj i pošalji mejl", "Save and send the email", "Сохранить и отправить письмо"), "s_work": ("Povezujem…", "Connecting…", "Подключение…"),
 "s_done": ("Mejl je poslat", "Email sent", "Письмо отправлено"), "s_done_d": ("Otvori link iz mejla na telefonu ili drugom kompu. Tamo će pisati kod od 6 cifara. Upiši ga ovde.", "Open the link from the email on your phone or another computer. It shows a 6-digit code. Enter it here.", "Откройте ссылку из письма на телефоне или другом компьютере. Там будет код из 6 цифр. Введите его здесь."), "s_added": ("Komp je dodat", "Computer added", "Компьютер добавлен"), "s_added_d": ("Vidiš ga u panelu na lintime.web.app/panel, pored ostalih kompova.", "Find it at lintime.web.app/panel next to your other computers.", "Он уже на lintime.web.app/panel рядом с другими компьютерами."), "e_confirm": ("Prvo potvrdi mejl. Poslali smo ti novi link. Kad ga otvoriš, pokušaj ponovo.", "Confirm your email first. We sent you a new link. Open it, then try again.", "Сначала подтвердите почту. Мы отправили новую ссылку. Откройте её и попробуйте снова."), "s_nomail": ("LinTime radi, ali mejl nije poslat", "LinTime works, but the email was not sent", "LinTime работает, но письмо не отправлено"), "s_nomail_d": ("Uđi na lintime.web.app/panel istim mejlom i šifrom, pa pošalji link ponovo.", "Sign in at lintime.web.app/panel with the same email and code, then send the link again.", "Войдите на lintime.web.app/panel с той же почтой и кодом и отправьте ссылку ещё раз."), "s_close": ("Zatvori", "Close", "Закрыть"),
 "e_mail": ("Upiši ispravan mejl.", "Enter a valid email.", "Введите правильный адрес почты."), "e_short": ("Šifra mora da ima bar 6 znakova.", "The code needs at least 6 characters.", "Код должен содержать не менее 6 символов."), "e_match": ("Šifre se ne poklapaju.", "The codes do not match.", "Коды не совпадают."), "e_exists": ("Ovaj mejl već ima LinTime nalog. Upiši njegovu šifru za vreme.", "This email already has a LinTime account. Enter its screen time code.", "У этой почты уже есть аккаунт LinTime. Введите его код."), "e_net": ("Nema veze sa LinTime serverom. Proveri internet.", "Cannot reach LinTime. Check the internet connection.", "Нет связи с LinTime. Проверьте интернет."), "e_admin": ("Nalog „{a}“ je admin i dete bi moglo da isključi LinTime. Napravi detetu običan nalog.", "“{a}” is an admin account, so your child could turn LinTime off. Create a standard account for your child.", "«{a}» – администратор, ребёнок сможет отключить LinTime. Создайте ребёнку обычную учётную запись."), "e_nouser": ("Na ovom kompu nema običnog naloga za dete. Napravi ga u podešavanjima sistema, pa pokreni: sudo lintime setup", "This computer has no standard account for a child. Create one in system settings, then run: sudo lintime setup", "На этом компьютере нет обычной учётной записи для ребёнка. Создайте её в настройках системы и запустите: sudo lintime setup"),
}
_lang = "sr"
def set_lang(l):
    global _lang
    if l in ("sr", "en", "ru"): _lang = l
def get_lang(): return _lang
def guess_lang():
    l = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or "")[:2]
    return "ru" if l == "ru" else "sr" if l in ("sr", "hr", "bs") else "en"
def t(key, a=None, b=None):
    s = T[key][("sr", "en", "ru").index(_lang)]
    if a is not None: s = s.replace("{a}", str(a))
    return s.replace("{b}", str(b)) if b is not None else s
def dur(minutes):
    h, m = divmod(max(0, int(minutes)), 60)
    return " ".join(x for x in (f"{h} {t('h')}" if h else "", f"{m} {t('m')}" if m or not h else "") if x)
