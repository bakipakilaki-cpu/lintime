"""The living sky behind Lin Desktop: it follows the real time of day, and the week's earned stars shine in it."""
import math, random, time
from .common import t
# hour, top of the sky, bottom of the sky. All dark enough for white text.
TIMES = ((0, (.02, .07, .11), (.03, .20, .19)), (5, (.03, .10, .17), (.10, .25, .24)), (7, (.10, .20, .32), (.47, .28, .20)), (9, (.03, .27, .33), (.05, .40, .36)), (16, (.03, .26, .34), (.06, .38, .34)), (18.5, (.13, .15, .30), (.50, .24, .20)), (20, (.07, .11, .22), (.24, .19, .28)), (21, (.04, .10, .18), (.07, .24, .24)), (24, (.02, .07, .11), (.03, .20, .19)))
SPOTS = ((.02, .62), (.18, .28), (.33, .52), (.50, .12), (.66, .46), (.82, .22), (.98, .58))  # the week as a constellation, oldest day first
def colors(h):
    for a, b in zip(TIMES, TIMES[1:]):
        if a[0] <= h <= b[0]:
            k = (h - a[0]) / (b[0] - a[0]); return [tuple(x + (y - x) * k for x, y in zip(a[i], b[i])) for i in (1, 2)]
def dark(h): return max(0., min(1., (7.5 - h) / 2 if h < 12 else (h - 18.5) / 2))  # how much of the night is out
def star(c, x, y, r, n=5):
    c.new_path()
    for i in range(n * 2): a = math.pi * (i / n - .5); q = r if i % 2 == 0 else r * .45; c.line_to(x + q * math.cos(a), y + q * math.sin(a))
    c.close_path()
def write(c, text, x, y, size):
    """Centred text with its top at y. Pango picks another font for letters like Č, plain cairo would leave an empty box."""
    import gi
    gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    l = PangoCairo.create_layout(c); f = Pango.FontDescription("Onest, Noto Sans, sans-serif"); f.set_absolute_size(size * Pango.SCALE); l.set_font_description(f); l.set_text(text, -1); c.move_to(x - l.get_pixel_size()[0] / 2, y); PangoCairo.show_layout(c, l)
def week(c, x, y, w, h, stars, days, size=11, lit=1.):
    """Seven days joined by a line. Earned ones are bright stars, the rest are small rings."""
    at = [(x + a * w, y + b * h) for a, b in SPOTS]; c.set_line_width(1.4); c.set_source_rgba(.79, .96, .52, .35)
    for p in at: c.line_to(*p)
    c.stroke()
    for (px, py), (d, how) in zip(at, stars):
        if how == "no": c.new_path(); c.arc(px, py, size * .42, 0, 6.2832); c.set_source_rgb(.05, .25, .2); c.fill_preserve(); c.set_source_rgba(1, 1, 1, .6); c.set_line_width(1.4); c.stroke()
        else:
            for r, a in ((2.6, .07), (1.8, .12)): c.new_path(); c.arc(px, py, size * r, 0, 6.2832); c.set_source_rgba(.79, .96, .52, a * lit); c.fill()
            star(c, px, py, size); c.set_source_rgb(.79, .96, .52); c.set_line_width(1.8); c.stroke() if how == "now" else c.fill()
        c.set_source_rgba(1, 1, 1, .85); write(c, days[d], px, py + size * 1.7, max(12, size * 1.15))
def area(ui, stars=None):
    """A drawing that fills its parent. Only the small moving parts are redrawn."""
    import cairo
    a = ui.Gtk.DrawingArea(); rnd = random.Random(7); dots = [(rnd.random(), rnd.random() ** 1.5 * .72, rnd.uniform(.6, 1.7), rnd.uniform(0, 6.3)) for _ in range(150)]; st = {"key": None, "pic": None, "shoot": None, "next": time.monotonic() + 9}
    def base(W, H, now):
        h = now.tm_hour + now.tm_min / 60; s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); c = cairo.Context(s); top, low = colors(h)
        g = cairo.LinearGradient(0, 0, 0, H * .86); g.add_color_stop_rgb(0, *top); g.add_color_stop_rgb(1, *low); c.set_source(g); c.paint()
        night = h < 6.5 or h >= 19.5; k = ((h - 6.5) / 13) if not night else ((h - 19.5) % 24) / 11; x, y = W * (.52 + .42 * k), H * (.71 - .19 * math.sin(math.pi * k)); r = H * .045
        for m, al in ((3.4, .05), (2.2, .08), (1.5, .12)): c.arc(x, y, r * m, 0, 6.2832); c.set_source_rgba(1, .93, .7, al); c.fill()
        c.arc(x, y, r, 0, 6.2832); c.set_source_rgb(*((.93, .95, .9) if night else (1, .87, .5))); c.fill()
        if night:
            for dx, dy, q in ((-.3, -.2, .2), (.25, .3, .26), (.3, -.35, .13)): c.arc(x + dx * r, y + dy * r, q * r, 0, 6.2832); c.set_source_rgba(.6, .68, .64, .5); c.fill()
        for lift, amp, wave, ph, col in ((.80, .055, 1.6, .4, (.045, .30, .21)), (.87, .045, 2.3, 2.1, (.03, .235, .155)), (.94, .03, 3.1, 4.2, (.02, .17, .11))):
            c.move_to(0, H)
            for i in range(0, W + 9, 8): u = i / W * 6.2832; c.line_to(i, H * (lift + amp * math.sin(u * wave / 2 + ph) + amp * .3 * math.sin(u * wave + ph * 2)))
            c.line_to(W, H); c.close_path(); c.set_source_rgb(*col); c.fill()
        return s
    def spot(W, H): return W * .60, H * .13, W * .33, H * .22
    def draw(w, c):
        W, H = max(1, w.get_allocated_width()), max(1, w.get_allocated_height()); now = time.localtime(); key = (W, H, now.tm_hour, now.tm_min // 5); m = time.monotonic()
        if st["key"] != key: st["pic"] = base(W, H, now); st["key"] = key
        c.set_source_surface(st["pic"]); c.paint(); n = dark(now.tm_hour + now.tm_min / 60)
        if n:
            for x, y, r, ph in dots: c.arc(x * W, y * H, r, 0, 6.2832); c.set_source_rgba(1, 1, .95, n * (.55 + .45 * math.sin(m * 1.3 + ph))); c.fill()
        if st["shoot"]:
            u = (m - st["shoot"]) / .9
            if u < 1: x, y = W * (.55 + .3 * u), H * (.05 + .16 * u); g = cairo.LinearGradient(x - W * .09, y - H * .05, x, y); g.add_color_stop_rgba(0, 1, 1, 1, 0); g.add_color_stop_rgba(1, 1, 1, 1, .9 * (1 - u)); c.set_source(g); c.set_line_width(2.2); c.move_to(x - W * .09, y - H * .05); c.line_to(x, y); c.stroke()
        if stars and W >= 1000: week(c, *spot(W, H), stars, t("days").split(), 13, .75 + .25 * math.sin(m * 2))
    def beat():
        if not a.get_mapped(): return True
        W, H = a.get_allocated_width(), a.get_allocated_height(); now = time.localtime(); m = time.monotonic(); n = dark(now.tm_hour + now.tm_min / 60)
        if (now.tm_hour, now.tm_min // 5) != (st["key"] or (0,) * 4)[2:]: a.queue_draw(); return True
        if n and m > st["next"]: st["shoot"] = m; st["next"] = m + random.uniform(20, 50)
        if st["shoot"] and m - st["shoot"] < 1.1: a.queue_draw_area(int(W * .44), 0, int(W * .43), int(H * .24))
        if n:
            for x, y, r, _ in dots: a.queue_draw_area(int(x * W) - 3, int(y * H) - 3, 7, 7)
        if stars and W >= 1000:
            x, y, w, h = spot(W, H)
            for (p, q), (_, how) in zip(SPOTS, stars):
                if how != "no": a.queue_draw_area(int(x + p * w) - 36, int(y + q * h) - 36, 72, 72)
        return True
    a.connect("draw", draw)
    if ui.Gtk.Settings.get_default().get_property("gtk-enable-animations"):
        i = ui.GLib.timeout_add(120, beat); a.connect("destroy", lambda *_: ui.GLib.source_remove(i))
    return a
