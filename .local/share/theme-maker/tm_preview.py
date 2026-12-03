"""Theme Maker preview: a mock XFCE desktop drawn with Cairo from a resolved theme."""
import math

import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo
import cairo

from tm_core import rgb, mix, luminance
import tm_conky

W, H = 960, 600   # design size; drawn scaled to fit

def _c(cr, hexcol, a=1.0):
    cr.set_source_rgba(*rgb(hexcol), a)

def _rect(cr, x, y, w, h, col, a=1.0, r=0):
    _c(cr, col, a)
    if r:
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
    else:
        cr.rectangle(x, y, w, h)
    cr.fill()

def _stroke(cr, x, y, w, h, col, width=1, r=0):
    _c(cr, col)
    cr.set_line_width(width)
    if r:
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
        cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
        cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
    else:
        cr.rectangle(x + width / 2, y + width / 2, w - width, h - width)
    cr.stroke()

def _text(cr, x, y, s, col, size=10, bold=False, mono=False, a=1.0):
    layout = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription(("Monospace " if mono else "Sans ") + str(size))
    fd.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    layout.set_font_description(fd)
    layout.set_markup(s, -1) if s.startswith("<") else layout.set_text(s, -1)
    _c(cr, col, a)
    cr.move_to(x, y)
    PangoCairo.show_layout(cr, layout)
    return layout.get_pixel_size()[0]

def _backdrop(cr, f, wallpaper_surface):
    if wallpaper_surface is not None:
        sw, sh = wallpaper_surface.get_width(), wallpaper_surface.get_height()
        s = max(W / sw, H / sh)
        cr.save()
        cr.scale(s, s)
        cr.set_source_surface(wallpaper_surface, (W / s - sw) / 2, (H / s - sh) / 2)
        cr.paint()
        cr.restore()
        return
    g = cairo.LinearGradient(0, 0, W, H)
    dark = f["mode"] == "dark"
    g.add_color_stop_rgb(0, *rgb(mix(f["bg"], "#000000", 0.25 if dark else 0.1)))
    g.add_color_stop_rgb(1, *rgb(mix(f["header"], "#000000", 0.45 if dark else 0.3)))
    cr.set_source(g)
    cr.paint()

def _glyphs(cr, x, y, col):
    """minimise, maximise, close"""
    _c(cr, col, 0.8)
    cr.set_line_width(1.6)
    cr.move_to(x, y + 4); cr.line_to(x + 9, y + 4); cr.stroke()
    cr.rectangle(x + 22, y - 4, 9, 9); cr.stroke()
    cr.move_to(x + 44, y - 4); cr.line_to(x + 53, y + 5)
    cr.move_to(x + 53, y - 4); cr.line_to(x + 44, y + 5); cr.stroke()

def _window(cr, f, x, y, w, h, title, active):
    _rect(cr, x + 2, y + 5, w, h, "#000000", 0.25, 8)          # shadow
    frame = f["frame_active"] if active else f["frame_inactive"]
    ttext = f["frame_text"] if active else f["frame_text_inactive"]
    _rect(cr, x, y, w, h, frame, 1, 6)
    tw = _text(cr, 0, -100, title, ttext, 10, bold=True)          # measure
    _text(cr, x + (w - tw) / 2, y + 7, title, ttext, 10, bold=True)
    _glyphs(cr, x + w - 70, y + 14, ttext)
    return x + 4, y + 30, w - 8, h - 34

def _conky_lua(cr, f):
    """A ring/clock style: the same drawing ops the Lua script runs, with sample numbers."""
    ops, height = tm_conky.layout(f)
    k = tm_conky.SIZES.get(f["conky_size"], 0.75) * 0.75   # design units -> preview (1920 -> 960, DPI x1.5)
    corner = f["conky_corner"]
    x = W - tm_conky.DW * k - 8 if corner.endswith("right") else 8
    y = 30 if corner.startswith("top") else H - height * k - 8
    cr.save()
    cr.translate(x, y)
    cr.scale(k, k)
    _rect(cr, 0, 0, tm_conky.DW, height, f["conky_bg"], f["conky_opacity"])
    for o in ops:
        if o[0] == "ring":
            _, cx, cy, r, w, a0, sw, val, mx, ck = o
            a = math.radians(a0)
            cr.set_line_width(w)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.new_path()
            _c(cr, f[ck], tm_conky.TRACK)
            cr.arc(cx, cy, r, a, a + math.radians(sw))
            cr.stroke()
            frac = max(0, min(1, float(tm_conky.sample(val)) / mx))
            _c(cr, f[ck])
            cr.arc(cx, cy, r, a, a + math.radians(sw) * frac)
            cr.stroke()
        else:
            _, tx, ty, tmpl, size, bold, ck, al = o
            txt = tm_conky.sample(tmpl)
            cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL,
                                cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
            cr.set_font_size(size)
            adv = cr.text_extents(txt).x_advance
            _c(cr, f[ck])
            cr.move_to(tx - {"c": adv / 2, "r": adv}.get(al, 0), ty)
            cr.show_text(txt)
    cr.restore()
    return tm_conky.DW * k

def _conky(cr, f):
    """The Conky monitor, at about the size it is on a 1920-wide screen. Returns its width."""
    if f["conky_style"] != "list":
        return _conky_lua(cr, f)
    items = f["conky_items"]
    cw = 150
    rows = []        # (kind, height)
    for it in items:
        rows.append((it, {"clock": 34, "uptime": 12}.get(it, 34)))
    ch = 14 + sum(h for _, h in rows) + 4
    corner = f["conky_corner"]
    z = {"small": 0.85, "medium": 1.0, "large": 1.2}.get(f["conky_size"], 0.85)
    x = W - cw * z - 8 if corner.endswith("right") else 8
    y = 30 if corner.startswith("top") else H - ch * z - 8
    cr.save()
    cr.translate(x, y)
    cr.scale(z, z)
    x = y = 0
    _rect(cr, x, y, cw, ch, f["conky_bg"], f["conky_opacity"])
    ix, iy, iw = x + 8, y + 8, cw - 16
    val, lab, head, bar = f["conky_text"], f["conky_label"], f["conky_heading"], f["conky_bar"]
    track = mix(f["conky_bg"], val, 0.15)
    def header(name):
        tw = _text(cr, ix, iy, name, head, 6, bold=True)
        _rect(cr, ix + tw + 4, iy + 5, iw - tw - 4, 0.8, lab)
    def bars(frac):
        _rect(cr, ix, iy + 25, iw, 3.5, track)
        _rect(cr, ix, iy + 25, iw * frac, 3.5, bar)
    def spark():
        _c(cr, bar)
        cr.set_line_width(1)
        cr.move_to(ix, iy + 31)
        for i, v in enumerate([3, 5, 2, 7, 4, 9, 5, 3, 6, 4, 8, 5, 3, 4, 6]):
            cr.line_to(ix + iw * i / 14, iy + 31 - v)
        cr.stroke()
    for it, h in rows:
        if it == "clock":
            _text(cr, ix, iy - 3, "21:47", head, 15, bold=True)
            _text(cr, ix, iy + 20, "Saturday 28 November", lab, 6)
        elif it == "uptime":
            x2 = ix + _text(cr, ix, iy, "Up for ", lab, 6)
            _text(cr, x2, iy, "6h 20m", val, 6)
        else:
            name, left, right, frac = {
                "cpu": ("CPU", "Use 10%", "1.1 GHz  41°C", None),
                "ram": ("Memory", "2.9 GiB of 15.5 GiB", "19%", 0.19),
                "gpu": ("GPU", "Use 30%", "32°C", 0.3),
                "disk": ("Disk", "22 GiB of 56 GiB", "42%", 0.42),
                "net": ("Network", "Down 1.2 MiB", "Up 40 KiB", None),
            }[it]
            header(name)
            _text(cr, ix, iy + 12, left, val, 6)
            rw = _text(cr, 0, -100, right, val, 6)
            _text(cr, ix + iw - rw, iy + 12, right, val, 6)
            if frac is None:
                spark()
            else:
                bars(frac)
        iy += h
    cr.restore()
    return cw * z

def draw(cr, f, width, height, wallpaper_surface=None):
    s = min(width / W, height / H)
    cr.save()
    cr.translate((width - W * s) / 2, (height - H * s) / 2)
    cr.scale(s, s)
    cr.rectangle(0, 0, W, H)
    cr.clip()
    _backdrop(cr, f, wallpaper_surface)

    # desktop icons with label chips
    for i, name in enumerate(["Steam", "LibreWolf"]):
        ix, iy = 26, 380 + i * 96
        _rect(cr, ix + 14, iy, 44, 44, f["accent"], 1, 10)
        _rect(cr, ix + 24, iy + 10, 24, 24, f["accent_text"], 0.85, 5)
        lw = _text(cr, 0, -100, name, f["label_text"], 9)
        _rect(cr, ix + 36 - lw / 2 - 6, iy + 50, lw + 12, 18, f["label_bg"], f["label_opacity"], 4)
        _text(cr, ix + 36 - lw / 2, iy + 51, name, f["label_text"], 9)

    conky_w = _conky(cr, f) if f.get("conky_on") else 0

    # terminal (inactive window)
    bx, by, bw, bh = _window(cr, f, 290, 368, 470, 216, "Terminal - k9unit@debian: ~", False)
    behind = "#000000" if f["mode"] == "dark" else f["bg"]
    _rect(cr, bx, by, bw, bh, f["term_bg"], f["term_opacity"])
    p = f["term_palette"]
    y = by + 8
    def prompt(cmd):
        nonlocal y
        x = bx + 8
        x += _text(cr, x, y, "k9unit@debian", f["prompt_user"], 9, mono=True)
        x += _text(cr, x, y, ":", f["term_fg"], 9, mono=True)
        x += _text(cr, x, y, "~/Pictures", f["prompt_path"], 9, mono=True)
        _text(cr, x, y, "$ " + cmd, f["term_fg"], 9, mono=True)
        y += 17
    prompt("ls")
    x = bx + 8
    for name, col in [("Wallpapers/", p[12]), ("kuromi9.jpg", p[13]), ("notes.txt", f["term_fg"]),
                      ("build.sh", p[10]), ("broken-link", p[9])]:
        x += _text(cr, x, y, name, col, 9, mono=True) + 14
    y += 17
    prompt("git status")
    _text(cr, bx + 8, y, "modified:   ", p[1], 9, mono=True)
    _text(cr, bx + 100, y, "gtk.css", p[1], 9, mono=True); y += 17
    _text(cr, bx + 8, y, "new file:   ", p[2], 9, mono=True)
    _text(cr, bx + 100, y, "theme.json", p[2], 9, mono=True); y += 22
    for i, col in enumerate(p):           # the 16 colours
        _rect(cr, bx + 8 + (i % 8) * 26, y + (i // 8) * 18, 22, 14, col, 1, 2)

    # app window (active)
    bx, by, bw, bh = _window(cr, f, 240, 60, 480, 290, "Files - Pictures", True)
    _rect(cr, bx, by, bw, 30, f["header"])                       # toolbar
    for i, lab in enumerate(["Back", "Forward", "Home"]):
        _rect(cr, bx + 8 + i * 70, by + 5, 62, 20, f["bg"], 1, 4)
        _stroke(cr, bx + 8 + i * 70, by + 5, 62, 20, f["border"], 1, 4)
        _text(cr, bx + 16 + i * 70, by + 7, lab, f["text"], 9)
    _rect(cr, bx, by + 30, 140, bh - 30, f["view"])              # sidebar
    for i, lab in enumerate(["Home", "Desktop", "Pictures", "Music", "Trash"]):
        if lab == "Pictures":
            _rect(cr, bx, by + 40 + i * 24, 140, 22, f["accent"])
            _text(cr, bx + 14, by + 43 + i * 24, lab, f["accent_text"], 10)
        else:
            _text(cr, bx + 14, by + 43 + i * 24, lab, f["text"], 10)
    _rect(cr, bx + 140, by + 30, bw - 140, bh - 30, f["bg"])      # content
    cx, cy = bx + 156, by + 42
    dark = f["mode"] == "dark"
    # empty thumbnails: a step lighter than lists on dark themes, so they don't vanish
    thumb = mix(f["view"], f["text"], 0.14) if dark else f["view"]
    _text(cr, cx, cy, "Wallpapers", f["text"], 12, bold=True)
    _text(cr, cx, cy + 22, "Body text on the window background.", f["text"], 10)
    _text(cr, cx, cy + 40, "Open the theme folder", f["secondary"], 10)
    _text(cr, cx + 170, cy + 40, "2 files couldn't be read", f["danger"], 9)
    _rect(cr, cx, cy + 68, 150, 24, f["view"], 1, 4)               # entry
    _stroke(cr, cx, cy + 68, 150, 24, f["border"], 1, 4)
    _text(cr, cx + 8, cy + 72, "Search files…", f["muted"], 9)
    _rect(cr, cx + 158, cy + 68, 64, 24, f["accent"], 1, 4)       # suggested button
    _text(cr, cx + 170, cy + 72, "Open", f["accent_text"], 10, bold=True)
    _rect(cr, cx + 230, cy + 68, 64, 24, f["danger"], 1, 4)       # destructive button
    _text(cr, cx + 240, cy + 72, "Delete", f["danger_text"], 10, bold=True)
    for i in range(4):                                             # file grid
        _rect(cr, cx + i * 76, cy + 108, 60, 50, thumb, 1, 6)
        _text(cr, cx + i * 76 + 2, cy + 162, f"image{i + 1}.png", f["text"], 8)

    # top panel
    _rect(cr, 0, 0, W, 28, f["panel"], f["panel_opacity"])
    _rect(cr, 6, 3, 120, 22, f["accent"], 1, 4)
    _text(cr, 16, 6, "Applications", f["accent_text"], 10, bold=True)
    for i in range(4):
        _rect(cr, 140 + i * 26, 6, 20, 16, f["view"] if i == 0 else f["header"], 0.9, 3)
    _text(cr, W - 70, 6, "21:47", f["text"], 10, bold=True)

    # Whisker Menu
    mx, my, mw, mh = 6, 28, 220, 290
    _rect(cr, mx + 2, my + 4, mw, mh, "#000000", 0.25)
    _rect(cr, mx, my, mw, mh, f["whisker_bg"])
    _stroke(cr, mx, my, mw, mh, f["whisker_border"], 2)
    _rect(cr, mx + 10, my + 10, mw - 20, 24, f["whisker_search"], 1, 4)
    _text(cr, mx + 18, my + 14, "Search…", f["muted"], 9)
    items = ["Favourites", "Accessories", "Development", "Games", "Graphics", "Internet",
             "Multimedia", "Settings"]
    for i, it in enumerate(items):
        iy = my + 44 + i * 28
        if it == "Games":
            _rect(cr, mx + 8, iy - 2, mw - 16, 24, f["accent"], 1, 4)
            col = f["accent_text"]
        else:
            col = f["text"]
        # category icon stand-ins: brightened on dark menus so they don't sink in
        icon = f["accent_text"] if it == "Games" else (
            mix(f["accent"], f["text"], 0.3) if f["mode"] == "dark" else f["accent"])
        _rect(cr, mx + 16, iy + 2, 16, 16, icon, 0.9, 4)
        _text(cr, mx + 40, iy + 2, it, col, 10)

    # notification
    nx, ny, nw, nh = W - 222, 44, 206, 74
    if f.get("conky_on") and f["conky_corner"] == "top_right":
        nx = W - conky_w - nw - 16      # beside the Conky monitor, so the preview shows both
    _rect(cr, nx + 2, ny + 4, nw, nh, "#000000", 0.2, 8)
    _rect(cr, nx, ny, nw, nh, f["notify_bg"], 1, 8)
    _stroke(cr, nx, ny, nw, nh, f["notify_border"], 2, 8)
    _text(cr, nx + 14, ny + 10, "Volume", f["text"], 10, bold=True)
    _text(cr, nx + 14, ny + 28, "Speakers at 60%", f["text"], 9)
    _rect(cr, nx + 14, ny + 50, nw - 28, 12, f["notify_track"], 1, 4)
    _stroke(cr, nx + 14, ny + 50, nw - 28, 12, f["notify_border"], 1, 4)
    _rect(cr, nx + 14, ny + 50, (nw - 28) * 0.6, 12, f["notify_bar"], 1, 4)
    cr.restore()

def render_png(f, path, width=W, height=H, wallpaper_surface=None):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surf)
    draw(cr, f, width, height, wallpaper_surface)
    surf.write_to_png(str(path))
