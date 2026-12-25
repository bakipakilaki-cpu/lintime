"""Lin Calculator: a calculator with a notebook of earlier sums."""
import re
from decimal import Decimal, DivisionByZero, InvalidOperation, getcontext
from .common import call, set_lang, t
from . import ui
getcontext().prec = 28
OPS = "÷×−+"
def value(e):
    T = re.findall(r"\d+\.?\d*|\.\d+|[-+×÷%]", e.replace(",", ".").replace("−", "-")); i = 0
    def num():
        nonlocal i; s = 1
        while i < len(T) and T[i] == "-": s = -s; i += 1
        v = Decimal(T[i]); i += 1
        while i < len(T) and T[i] == "%": v /= 100; i += 1
        return s * v
    def mul():
        nonlocal i; v = num()
        while i < len(T) and T[i] in "×÷": o = T[i]; i += 1; w = num(); v = v * w if o == "×" else v / w
        return v
    v = mul()
    while i < len(T) and T[i] in "+-": o = T[i]; i += 1; w = mul(); v = v + w if o == "+" else v - w
    return v
def result(e):
    try: v = value(e)
    except (DivisionByZero, InvalidOperation, IndexError, ArithmeticError): return None
    v = +v.quantize(Decimal("1e-12")) if abs(v) < Decimal("1e14") else +v; s = format(v.normalize(), "f")
    if len(s) > 18: s = f"{v:.10E}"
    return (s if s not in ("-0", "") else "0").replace(".", ",").replace("-", "−")
class Sum:
    def __init__(self): self.e = ""; self.done = ""; self.tape = []
    def press(self, k):
        e = self.e; bad = self.done == "!"
        if k == "C": self.e = self.done = ""; return
        if k == "⌫": self.e = "" if self.done else re.sub(r" ?.$", "", e).rstrip(); self.done = ""; return
        if k == "=":
            if not e or self.done or e.rstrip()[-1] in OPS: return
            r = result(e); self.done = r or "!"
            if r: self.tape = (self.tape + [(e, r)])[-40:]
            return
        if self.done: e = self.done if k in OPS + "%±" and not bad else ""; self.done = ""
        if k in OPS:
            if not e: e = "−" if k == "−" else ""
            else: e = (e.rstrip()[:-1].rstrip() if e.rstrip()[-1] in OPS else e); e = e + f" {k} " if e else ""
        elif k == "±": e = re.sub(r"(^|[÷×+−] )(−?)([\d,]+%?)$", lambda m: m[1] + ("" if m[2] else "−") + m[3], e)
        elif k == ",":
            if not re.search(r"\d*,\d*$", e): e += "," if re.search(r"\d$", e) else "0,"
        elif k == "%":
            if re.search(r"\d$", e): e += "%"
        elif not e.endswith("%"): e += k
        self.e = e[:60]
def main():
    G = ui.gtk(); ui.GLib.set_prgname("lin-calc")
    try: set_lang(call("status").get("lang"))
    except OSError: pass
    s = Sum(); w = G.Window(title=t("calc")); w.set_wmclass("lin-calc", "lin-calc"); w.set_icon_name("lin-calc"); w.set_default_size(860, 620); w.connect("destroy", G.main_quit); ui.styled(w, "lt")
    line, now = ui.label("", "line", x=1), ui.label("0", "now", x=1); now.set_line_wrap_mode(2); tape = ui.box(True, 0)
    def draw():
        line.set_text(s.e + " =" if s.done else ""); now.set_text(t("cant") if s.done == "!" else s.done or s.e or "0")
        for c in tape.get_children(): c.destroy()
        for a, b in s.tape:
            r = ui.box(False, 14); r.pack_start(ui.label(a), True, True, 0); r.pack_end(ui.styled(ui.label("= " + b, wrap=False), "b"), False, False, 0)
            x = G.Button(); x.add(r); ui.styled(x, "row"); x.connect("clicked", lambda _, b=b: (setattr(s, "e", b), setattr(s, "done", ""), draw())); tape.pack_start(x, False, False, 0)
        tape.show_all(); adj = sc.get_vadjustment(); ui.GLib.idle_add(lambda: adj.set_value(adj.get_upper()) and False)
    def press(k): s.press(k); draw()
    sc = G.ScrolledWindow(hscrollbar_policy=G.PolicyType.NEVER); sc.add(tape); head = ui.box(False, 0); head.pack_start(ui.label(t("book"), "h2"), True, True, 0); wipe = ui.button(t("wipe"), lambda: (s.tape.clear(), draw()), "flat"); head.pack_end(wipe, False, False, 0)
    left = ui.styled(ui.box(True, 0, ui.styled(head, "row")), "book"); left.pack_start(sc, True, True, 0); left.set_size_request(320, -1)
    grid = G.Grid(row_homogeneous=True, column_homogeneous=True, row_spacing=10, column_spacing=10)
    for y, row in enumerate(("C⌫%÷", "789×", "456−", "123+", "±0,=")):
        for x, k in enumerate(row): b = ui.button(k, lambda k=k: press(k), "key"); ui.styled(b, "eq" if k == "=" else "op" if k in OPS else "fn" if k in "C⌫%±" else "n"); b.set_hexpand(True); b.set_vexpand(True); b.set_can_focus(False); grid.attach(b, x, y, 1, 1)
    screen = ui.styled(ui.box(True, 6, line, now), "screen"); right = ui.box(True, 18, screen); right.set_border_width(26); right.pack_start(grid, True, True, 0)
    o = ui.box(False, 0); o.pack_start(left, False, True, 0); o.pack_start(right, True, True, 0); w.add(o)
    def key(_, e):
        n = ui.Gdk.keyval_name(e.keyval) or ""; c = chr(ui.Gdk.keyval_to_unicode(e.keyval) or 0); k = {"Return": "=", "KP_Enter": "=", "BackSpace": "⌫", "Escape": "C", "Delete": "C"}.get(n) or {"*": "×", "/": "÷", "-": "−", ".": ","}.get(c, c)
        if k and k in "0123456789÷×−+%,=C⌫": press(k); return True
    w.connect("key-press-event", key); draw(); w.show_all(); G.main(); return 0
