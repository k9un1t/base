"""Theme Maker core: colours, the theme format, derived layer colours, presets."""
import colorsys
import json
import re
from pathlib import Path

HOME = Path.home()
CONF = HOME / ".config/theme-maker"
THEMES = CONF / "themes"

# --------------------------------------------------------------------------- colour maths
def rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

def hexof(r, g=None, b=None):
    if g is None:
        r, g, b = r
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v * 255))) for v in (r, g, b))

def hsl(hexstr):
    h, l, s = colorsys.rgb_to_hls(*rgb(hexstr))
    return h * 360, s, l

def from_hsl(h, s, l):
    return hexof(colorsys.hls_to_rgb((h % 360) / 360, max(0, min(1, l)), max(0, min(1, s))))

def mix(a, b, t):
    """t=0 -> a, t=1 -> b"""
    return hexof(tuple(x + (y - x) * t for x, y in zip(rgb(a), rgb(b))))

def luminance(hexstr):
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in rgb(hexstr))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def over(fg, bg, alpha):
    """fg painted at `alpha` opacity on top of bg"""
    return mix(bg, fg, alpha)

def is_hex(v):
    return isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", v) is not None

# --------------------------------------------------------------------------- the theme format
# Main colours: always stored in the theme.
MAIN = [
    ("bg", "Background"),
    ("view", "Surface (lists, menus, fields)"),
    ("header", "Header (title bars, toolbars, panel)"),
    ("text", "Text"),
    ("muted", "Muted text (placeholders, inactive)"),
    ("accent", "Accent / selection"),
    ("accent_text", "Text on accent"),
    ("border", "Border"),
    ("secondary", "Second accent (links, prompt path)"),
    ("danger", "Danger (errors, delete, red)"),
]

def readable(col, bg, target):
    """col, lightened or darkened (same hue) until it reaches `target` contrast on bg."""
    if contrast(col, bg) >= target:
        return col
    h, s_, l = hsl(col)
    up = luminance(bg) < 0.18           # dark background: go lighter
    for i in range(1, 101):
        c = from_hsl(h, s_, l + (i / 100) * ((1 - l) if up else -l))
        if contrast(c, bg) >= target:
            return c
    return c

# Tokens added after the first themes were saved: older themes get these defaults.
MAIN_DEFAULTS = {
    "muted": lambda m: mix(m["text"], m["bg"], 0.3),
    "danger": lambda m: readable(from_hsl(350, 0.55, 0.45), m["bg"], 3.0),
}

# Layer colours: (key, label, section, rule). `rule` derives the default from the theme,
# so a layer follows the main colours until you override it.
LAYERS = [
    ("frame_active", "Active title bar", "Window frames", lambda t: t["header"]),
    ("frame_inactive", "Inactive title bar", "Window frames", lambda t: t["bg"]),
    ("frame_text", "Title text", "Window frames", lambda t: t["text"]),
    ("frame_text_inactive", "Inactive title text", "Window frames", lambda t: t["muted"]),
    ("panel", "Panel", "Panel", lambda t: t["header"]),
    ("whisker_bg", "Menu background", "Whisker Menu", lambda t: t["bg"]),
    ("whisker_search", "Search box", "Whisker Menu", lambda t: t["view"]),
    ("whisker_border", "Menu border", "Whisker Menu", lambda t: t["border"]),
    ("notify_bg", "Bubble", "Notifications", lambda t: t["view"]),
    ("notify_border", "Bubble border", "Notifications", lambda t: t["border"]),
    ("notify_bar", "Volume bar", "Notifications", lambda t: t["accent"]),
    ("notify_track", "Bar track", "Notifications", lambda t: t["bg"]),
    ("label_bg", "Label chip", "Desktop icon labels", lambda t: t["header"]),
    ("label_text", "Label text", "Desktop icon labels", lambda t: t["text"]),
    ("term_bg", "Background", "Terminal",                  # dark: match the panel/header
     lambda t: t["header"] if t["mode"] == "dark" else t["bg"]),
    ("term_fg", "Text", "Terminal", lambda t: t["text"]),
    ("prompt_user", "Prompt user@host", "Terminal",
     lambda t: readable(t["accent"], t["term_bg"], 4.5 if t["mode"] == "dark" else 2.7)),
    ("prompt_path", "Prompt path", "Terminal",
     lambda t: readable(t["secondary"], t["term_bg"], 4.5 if t["mode"] == "dark" else 2.7)),
    ("conky_bg", "Background", "Conky (desktop monitor)", lambda t: t["panel"]),
    ("conky_text", "Values", "Conky (desktop monitor)", lambda t: t["text"]),
    ("conky_label", "Labels", "Conky (desktop monitor)",
     lambda t: readable(t["muted"], t["conky_bg"], 3.0)),
    ("conky_heading", "Headings + clock", "Conky (desktop monitor)",
     lambda t: readable(t["secondary"], t["conky_bg"], 3.0)),
    ("conky_bar", "Bars + graphs", "Conky (desktop monitor)",
     lambda t: readable(t["accent"], t["conky_bg"], 3.0)),
]
LAYER_KEYS = [k for k, *_ in LAYERS]

# Numbers and choices
OPTIONS = {
    "mode": "light",                  # light | dark: GTK base, libadwaita scheme, Claude Code theme
    "gtk_base": "",                   # GTK theme the colours go on top of ("" = Orchis-Purple-<mode>)
    "icons": "",                      # icon theme name ("" = leave as it is)
    "wallpaper": "",                  # image path ("" = leave as it is)
    "panel_opacity": 0.66,
    "label_opacity": 0.85,
    "term_opacity": 0.92,
    "term_palette": None,             # None = generated from the theme; else 16 hex colours
    # Conky system monitor on the desktop
    "conky_on": True,
    "conky_style": "list",             # list | rings | ringclock | bigclock
    "conky_corner": "top_right",
    "conky_opacity": 0.75,
    "conky_size": "small",            # small | medium | large
    "conky_items": ["clock", "cpu", "ram", "gpu", "disk", "net"],
}

CONKY_ITEMS = [("clock", "Clock + date"), ("cpu", "CPU (use, speed, temp)"),
               ("ram", "Memory"), ("gpu", "GPU (NVIDIA temp, use)"), ("disk", "Disk ( / )"),
               ("net", "Network (down/up)"), ("uptime", "Uptime")]
CONKY_SIZES = [("small", "Small"), ("medium", "Medium"), ("large", "Large")]
CONKY_CORNERS = [("top_right", "Top right"), ("top_left", "Top left"),
                 ("bottom_right", "Bottom right"), ("bottom_left", "Bottom left")]

def blank():
    t = {"name": "Untitled", "main": {}, "layers": {}}
    t.update(json.loads(json.dumps(OPTIONS)))    # deep copy: conky_items is a list
    return t

def resolve(theme):
    """Flat dict of every colour (main + layers, overrides applied) plus options."""
    flat = dict(theme["main"])
    flat["mode"] = theme.get("mode", OPTIONS["mode"])
    for key, rule in MAIN_DEFAULTS.items():
        if not is_hex(flat.get(key)):
            flat[key] = rule(flat)
    for key, _, _, rule in LAYERS:
        ov = theme["layers"].get(key)
        flat[key] = ov if is_hex(ov) else rule(flat)
    # text on red buttons: whichever of these reads best (white fails on light reds)
    flat["danger_text"] = max([flat["accent_text"], flat["text"], flat["bg"]],
                              key=lambda c: contrast(c, flat["danger"]))
    for k, v in OPTIONS.items():
        flat[k] = theme.get(k, v)
    flat["gtk_base"] = flat["gtk_base"] or base_for(flat["mode"])
    flat["term_palette"] = flat["term_palette"] or term_palette(flat)
    flat["name"] = theme["name"]
    return flat

def base_for(mode):
    return "Orchis-Purple-Dark" if mode == "dark" else "Orchis-Purple-Light"

# --------------------------------------------------------------------------- terminal palette
SLOT_NAMES = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
HUES = {"red": 345, "green": 140, "yellow": 42, "blue": 250, "cyan": 188}  # blue = periwinkle

def _reach(h, s, bg, target, dark_bg):
    """The most colourful shade of hue h that still reaches `target` contrast on bg.
    On a light background walk down from light to dark; on a dark one, up from dark."""
    steps = [i / 200 for i in range(201)]
    if not dark_bg:
        steps.reverse()
    for l in steps:
        c = from_hsl(h, s, l)
        if contrast(c, bg) >= target:
            return c
    return from_hsl(h, s, steps[-1])

def term_palette(t):
    bg = t["term_bg"]
    dark = luminance(bg) < 0.18
    bh, bs, bl = hsl(bg)
    ah, as_, al = hsl(t["accent"])
    s = max(0.35, min(0.6, as_)) if dark else max(0.5, min(0.72, as_ + 0.1))
    tint = max(0.3, min(0.4, bs))   # tinted, never plain grey/white
    out = []
    for bright in (False, True):
        # light backgrounds: colours at ~3.5:1 stay lively; 4.5 turns them muddy
        target = (6.0 if bright else 4.5) if dark else (3.0 if bright else 3.6)
        for name in SLOT_NAMES:
            if name == "black":
                c = (from_hsl(bh, tint, 0.46 if bright else 0.16) if dark
                     else (mix(t["term_fg"], bg, 0.25) if bright else t["term_fg"]))
            elif name == "white":
                # on a light background "white" text would vanish: use dark plums instead
                c = (from_hsl(bh, tint, 0.89 if bright else 0.82) if dark
                     else _reach(ah, 0.45, bg, 4.5 if bright else 5.5, dark))
            else:
                h = {"magenta": ah, "red": hsl(t["danger"])[0]}.get(name, HUES.get(name))
                tgt = target
                if not dark and name in ("blue", "magenta"):
                    tgt = target + 1.0          # deeper purples on light backgrounds
                c = _reach(h, s, bg, tgt, dark)
            out.append(c)
    return out

# --------------------------------------------------------------------------- readability
def checks(f):
    """(label, fg, bg, contrast, minimum) for the pairs that matter."""
    term = over(f["term_bg"], "#000000" if f["mode"] == "dark" else f["bg"], f["term_opacity"])
    label = over(f["label_bg"], f["bg"], f["label_opacity"])
    pairs = [
        ("Text on window", f["text"], f["bg"], 4.5),
        ("Text on lists", f["text"], f["view"], 4.5),
        ("Text on title bars", f["text"], f["header"], 4.5),
        ("Selected text", f["accent_text"], f["accent"], 4.5),
        ("Window title", f["frame_text"], f["frame_active"], 4.5),
        ("Muted text", f["muted"], f["bg"], 3.0),
        ("Inactive title", f["frame_text_inactive"], f["frame_inactive"], 3.0),
        ("Error text", f["danger"], f["bg"], 3.0),
        ("Delete button", f["danger_text"], f["danger"], 4.5),
        ("Notification text", f["text"], f["notify_bg"], 4.5),
        ("Desktop labels", f["label_text"], label, 4.5),
        ("Terminal text", f["term_fg"], term, 4.5),
        ("Prompt user@host", f["prompt_user"], term, 2.7),
        ("Prompt path", f["prompt_path"], term, 2.7),
        ("Links", f["secondary"], f["bg"], 3.0),
    ]
    if f["conky_on"]:
        conky = over(f["conky_bg"], "#000000" if f["mode"] == "dark" else f["bg"], f["conky_opacity"])
        pairs += [("Conky values", f["conky_text"], conky, 4.5),
                  ("Conky labels", f["conky_label"], conky, 3.0)]
    return [(n, a, b, contrast(a, b), m) for n, a, b, m in pairs]

# --------------------------------------------------------------------------- files
def slug(name):
    s = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")
    return s or "Untitled"

def theme_path(name):
    return THEMES / f"{slug(name)}.json"

def save(theme):
    THEMES.mkdir(parents=True, exist_ok=True)
    data = {k: theme[k] for k in ["name", "main", "layers", *OPTIONS]}
    data["layers"] = {k: v for k, v in data["layers"].items() if is_hex(v)}
    p = theme_path(theme["name"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(p)
    return p

def load(name_or_path):
    p = Path(name_or_path)
    if not p.exists():
        p = theme_path(str(name_or_path))
    data = json.loads(p.read_text())
    t = blank()
    t.update({k: v for k, v in data.items() if k in t})
    return t

def list_themes():
    install_presets()
    return sorted((load(p)["name"] for p in THEMES.glob("*.json")), key=str.lower)

# --------------------------------------------------------------------------- presets
PRESETS = [   # token lists: every layer follows these (Dark keeps a hand-picked terminal palette)
    {"name": "Kuromi Soft", "mode": "light", "icons": "Kuromi-Colloid",
     "panel_opacity": 0.66, "label_opacity": 0.85, "term_opacity": 0.92,
     "main": {"bg": "#b69dd7", "view": "#c6b3e0", "header": "#a98bd0", "text": "#2a1d33",
              "muted": "#4a3757", "accent": "#7b3fa0", "accent_text": "#ffffff",
              "border": "#7e54b6", "secondary": "#5c4fa8", "danger": "#8a274e"}},
    {"name": "Kuromi Dark", "mode": "dark", "icons": "Kuromi-Colloid-Dark",
     "panel_opacity": 0.66, "label_opacity": 0.85, "term_opacity": 0.84,
     # "Ink plum" (chosen 2026-11-28): deepest plum, lilac links
     "main": {"bg": "#1c1422", "view": "#221829", "header": "#2a1e33", "text": "#e5d3ee",
              "muted": "#b39cc6", "accent": "#7b3fa0", "accent_text": "#ffffff",
              "border": "#a64dbf", "secondary": "#c2a6f2", "danger": "#d6609a"},
     # terminal + panel keep the live dark setup's plum
     "layers": {"term_bg": "#2e2238", "panel": "#2e2238"},
     # your hand-picked pastels (one-off), with soft green in place of the grey sage
     "term_palette": ["#2a1d33", "#d6609a", "#8fd18f", "#d8b4c8", "#7d6bd1", "#a64dbf",
                      "#b49ce0", "#d9c7e3", "#4a3757", "#e889b5", "#b0deb0", "#e6cbd9",
                      "#a090e6", "#c47ad8", "#cbb8ec", "#f2e8f7"]},
]

def install_presets():
    """Write the starting palettes once; after that they're ordinary themes you can edit."""
    THEMES.mkdir(parents=True, exist_ok=True)
    marker = CONF / ".presets-installed"
    if marker.exists():
        return
    for p in PRESETS:
        if not theme_path(p["name"]).exists():
            t = blank()
            t.update(json.loads(json.dumps(p)))
            save(t)
    marker.write_text("1\n")
