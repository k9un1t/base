"""Theme Maker: build a theme into ~/.themes/TM-<name>/ and switch the desktop to it."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from tm_core import HOME, CONF, resolve, rgb, slug, luminance, load
import tm_conky

THEME_DIRS = [HOME / ".themes", HOME / ".local/share/themes", Path("/usr/share/themes")]
ICON_DIRS = [HOME / ".local/share/icons", HOME / ".icons", Path("/usr/share/icons")]
GTK3_USER = HOME / ".config/gtk-3.0/gtk.css"
GTK4_USER = HOME / ".config/gtk-4.0/gtk.css"
GTK4_TM = HOME / ".config/gtk-4.0/theme-maker.css"
PROMPT = CONF / "prompt.sh"
ACTIVE = CONF / "active"
KUROMI_MODE_FILE = HOME / ".config/kuromi-mode"
MARK = ".theme-maker"   # marks theme folders this tool owns (it never touches others)


def find_theme(name):
    for d in THEME_DIRS:
        if (d / name).is_dir():
            return d / name
    return None

def gtk_themes():
    names = set()
    for d in THEME_DIRS:
        if d.is_dir():
            names |= {p.name for p in d.iterdir() if (p / "gtk-3.0/gtk.css").exists()
                      and not (p / MARK).exists()}
    return sorted(names, key=str.lower)

def icon_themes():
    names = set()
    for d in ICON_DIRS:
        if d.is_dir():
            for p in d.iterdir():
                idx = p / "index.theme"
                try:
                    if idx.is_file() and "Directories=" in idx.read_text(errors="ignore"):
                        names.add(p.name)
                except OSError:
                    pass
    names.discard("hicolor")
    return sorted(names, key=str.lower)

def theme_dir(name):
    return HOME / ".themes" / f"TM-{slug(name)}"

# --------------------------------------------------------------------------- GTK 3
def gtk3_css(f, base_css):
    return f"""/* Made by Theme Maker from "{f['name']}". Rebuilt on every Apply: edit the theme, not this file. */
@import url("file://{base_css}");

@define-color tm_bg {f['bg']};
@define-color tm_view {f['view']};
@define-color tm_header {f['header']};
@define-color tm_text {f['text']};
@define-color tm_accent {f['accent']};
@define-color tm_accent_text {f['accent_text']};
@define-color tm_border {f['border']};
@define-color tm_link {f['secondary']};
@define-color tm_muted {f['muted']};
@define-color tm_danger {f['danger']};
@define-color tm_danger_text {f['danger_text']};

/* names many widgets and apps look up */
@define-color theme_bg_color @tm_bg;
@define-color theme_fg_color @tm_text;
@define-color theme_base_color @tm_view;
@define-color theme_text_color @tm_text;
@define-color theme_selected_bg_color @tm_accent;
@define-color theme_selected_fg_color @tm_accent_text;
@define-color link_color @tm_link;
@define-color insensitive_fg_color @tm_muted;
@define-color error_color @tm_danger;
@define-color destructive_color @tm_danger;

window.background, .background, dialog {{ background-color: @tm_bg; }}

.view, iconview, treeview.view, textview text, list, list row, .sidebar,
placessidebar, placessidebar list, scrolledwindow viewport, notebook > stack,
entry, spinbutton, menu, .menu, .context-menu, popover, popover.background,
tooltip.background {{ background-color: @tm_view; }}

headerbar, .titlebar, menubar, toolbar, notebook > header {{ background-color: @tm_header; }}

label, .view, textview text, entry, menuitem, treeview.view {{ color: @tm_text; }}

*:link, link, button.link {{ color: @tm_link; }}

/* muted text: dim labels and hints */
.dim-label, label.dim-label {{ color: @tm_muted; opacity: 1; }}

/* danger: errors and destructive buttons ("Delete", "Remove") */
.error, label.error {{ color: @tm_danger; }}
entry.error {{ color: @tm_danger; border-color: @tm_danger; }}
button.destructive-action {{
  background-image: none;
  background-color: @tm_danger;
  border-color: @tm_danger;
  color: @tm_danger_text;
}}
button.destructive-action:hover {{ background-color: shade(@tm_danger, 1.1); }}

row:selected, treeview.view:selected, .view:selected, iconview:selected, list row:selected,
flowboxchild:selected, menuitem:hover, menu menuitem:hover, *:selected, selection {{
  background-color: @tm_accent;
  color: @tm_accent_text;
}}
*:selected, row:selected label, treeview.view:selected,
button.suggested-action label {{ color: @tm_accent_text; }}
button.destructive-action label {{ color: @tm_danger_text; }}

/* panel: the panel settings add opacity on top of this */
.xfce4-panel, .xfce4-panel.background {{ background-color: {f["panel"]}; }}

/* Whisker Menu */
window#whiskermenu-window {{ background-color: {f['whisker_bg']}; }}
window#whiskermenu-window > frame > border {{
  background-color: {f['whisker_bg']};
  border: 2px solid {f['whisker_border']};
  border-radius: 0;
  margin: 0;
}}
window#whiskermenu-window scrolledwindow.frame,
window#whiskermenu-window scrolledwindow.frame treeview.view,
window#whiskermenu-window scrolledwindow.frame viewport,
window#whiskermenu-window box.categories,
window#whiskermenu-window .view,
window#whiskermenu-window list,
window#whiskermenu-window list row {{ background-color: transparent; border: none; }}
window#whiskermenu-window entry.search,
window#whiskermenu-window entry.search:focus {{ background-color: {f['whisker_search']}; }}
#whiskermenu-window button:checked, #whiskermenu-window button:hover,
#whiskermenu-window treeview:selected {{ background-color: @tm_accent; color: @tm_accent_text; }}

/* desktop icon labels sit on a coloured chip, so no text shadow */
XfdesktopIconView.view {{ text-shadow: none; }}
"""

# --------------------------------------------------------------------------- GTK 4 / libadwaita
def gtk4_css(f):
    pairs = {
        "window-bg-color": f["bg"], "window-fg-color": f["text"],
        "view-bg-color": f["view"], "view-fg-color": f["text"],
        "headerbar-bg-color": f["header"], "headerbar-fg-color": f["text"],
        "headerbar-backdrop-color": f["bg"],
        "sidebar-bg-color": f["header"], "sidebar-fg-color": f["text"],
        "sidebar-backdrop-color": f["bg"],
        "card-bg-color": f["view"], "card-fg-color": f["text"],
        "popover-bg-color": f["view"], "popover-fg-color": f["text"],
        "dialog-bg-color": f["bg"], "dialog-fg-color": f["text"],
        "accent-bg-color": f["accent"], "accent-fg-color": f["accent_text"],
        "accent-color": f["accent"],
        "destructive-bg-color": f["danger"], "destructive-fg-color": f["danger_text"],
        "destructive-color": f["danger"],
        "error-bg-color": f["danger"], "error-fg-color": f["danger_text"], "error-color": f["danger"],
    }
    vars_ = "\n".join(f"  --{k}: {v};" for k, v in pairs.items())
    named = "\n".join(f"@define-color {k.replace('-', '_')} {v};" for k, v in pairs.items())
    return (f'/* Made by Theme Maker from "{f["name"]}". */\n'
            f":root {{\n{vars_}\n}}\n\n{named}\n")

# --------------------------------------------------------------------------- notifications
def notify_css(f):
    return f"""/* Made by Theme Maker from "{f['name']}". */
#XfceNotifyWindow {{ background-color: {f['notify_bg']}; border: 2px solid {f['notify_border']}; border-radius: 8px; }}
#XfceNotifyWindow label, #XfceNotifyWindow image {{ color: {f['text']}; }}
#XfceNotifyWindow label#summary {{ font-weight: bold; }}
#XfceNotifyWindow label#body {{ font-weight: normal; }}
#XfceNotifyWindow progressbar {{ border-radius: 4px; }}
#XfceNotifyWindow progressbar progress {{
  min-height: 14px; background-image: none; background-color: {f['notify_bar']}; border: none; border-radius: 4px; }}
#XfceNotifyWindow progressbar trough {{
  min-height: 14px; background-image: none; background-color: {f['notify_track']};
  border: 1px solid {f['notify_border']}; border-radius: 4px; }}
#XfceNotifyWindow button {{
  border: 1px solid {f['notify_border']}; background-image: none; background-color: {f['notify_track']};
  color: {f['text']}; border-radius: 6px; }}
#XfceNotifyWindow button:hover {{ background-color: {f['accent']}; color: {f['accent_text']}; }}
"""

# --------------------------------------------------------------------------- window frames
def build_xfwm4(f, out):
    src = find_theme("Orchis-Purple-Dark" if f["mode"] == "dark" else "Orchis-Purple-Light")
    if not src or not (src / "xfwm4").is_dir():
        raise RuntimeError("Orchis window frames not found (Orchis-Purple-Light/-Dark in ~/.themes)")
    shutil.copytree(src / "xfwm4", out, dirs_exist_ok=True)
    glyph = f["frame_text"]
    for p in out.iterdir():
        if p.suffix == ".xpm":
            s = p.read_text()
            s = re.sub(r'c #2C2C2C s active_color_2"', f'c {f["frame_active"]}"', s)
            s = re.sub(r'c gray20 s inactive_color_1"', f'c {f["frame_inactive"]}"', s)
            p.write_text(s)
        elif p.suffix == ".svg":   # button glyphs (close, maximise...): title text colour
            s = p.read_text()
            s = re.sub(r"fill:#(000|fff)\b", f"fill:{glyph}", s, flags=re.I)
            p.write_text(s)
    rc = out / "themerc"
    s = rc.read_text()
    s = re.sub(r"^active_text_color=.*$", f"active_text_color={f['frame_text']}", s, flags=re.M)
    s = re.sub(r"^inactive_text_color=.*$", f"inactive_text_color={f['frame_text_inactive']}", s, flags=re.M)
    rc.write_text(s)

# --------------------------------------------------------------------------- Conky
CONKY_CONF = HOME / ".config/conky/conky.conf"
CONKY_AUTOSTART = HOME / ".config/autostart/conky.desktop"
CONKY_LUA = HOME / ".config/conky/theme-maker.lua"
CONKY_MARK = tm_conky.MARK

def net_device():
    """The interface the default route uses (wlo1 here), so Conky shows the live one."""
    out = subprocess.run(["ip", "-o", "route", "get", "1.1.1.1"], capture_output=True, text=True).stdout.split()
    return out[out.index("dev") + 1] if "dev" in out else "wlo1"

def apply_conky(f, log=print):
    """Write ~/.config/conky/conky.conf from the theme, (re)start Conky, keep the autostart in step."""
    if CONKY_CONF.exists() and not CONKY_CONF.read_text().startswith(CONKY_MARK):
        log(f"Conky: {CONKY_CONF} wasn't made by Theme Maker, so it was left alone.")
        return
    _q("pkill", "-x", "conky")
    CONKY_AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
    CONKY_AUTOSTART.write_text(
        "[Desktop Entry]\nType=Application\nName=Conky\nComment=System monitor (set up in Theme Maker)\n"
        f"Exec=/usr/bin/conky -d -p 3 -c {CONKY_CONF}\nTerminal=false\n"
        f"Hidden={'false' if f['conky_on'] else 'true'}\n")
    if not f["conky_on"]:
        return
    CONKY_CONF.parent.mkdir(parents=True, exist_ok=True)
    conf, lua = tm_conky.files(f, net_device(), CONKY_LUA)
    if lua:
        CONKY_LUA.write_text(lua)
    CONKY_CONF.write_text(conf)
    subprocess.Popen(["/usr/bin/conky", "-d", "-c", str(CONKY_CONF)], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)

# --------------------------------------------------------------------------- build
def build(theme):
    """Write ~/.themes/TM-<name>/ from a theme. Returns the folder."""
    f = resolve(theme)
    base = find_theme(f["gtk_base"])
    if not base:
        raise RuntimeError(f"GTK theme '{f['gtk_base']}' isn't installed")
    out = theme_dir(theme["name"])
    if out.exists() and not (out / MARK).exists():
        raise RuntimeError(f"{out} exists and wasn't made by Theme Maker; leaving it alone")
    if out.exists():
        shutil.rmtree(out)
    (out / "gtk-3.0").mkdir(parents=True)
    (out / MARK).write_text(json.dumps({"name": theme["name"]}) + "\n")
    (out / "gtk-3.0/gtk.css").write_text(gtk3_css(f, base / "gtk-3.0/gtk.css"))
    if (base / "gtk-2.0").is_dir():
        (out / "gtk-2.0").symlink_to(base / "gtk-2.0")
    (out / "xfce-notify-4.0").mkdir()
    (out / "xfce-notify-4.0/gtk.css").write_text(notify_css(f))
    build_xfwm4(f, out / "xfwm4")
    (out / "index.theme").write_text(
        f"[Desktop Entry]\nType=X-GNOME-Metatheme\nName=TM-{slug(theme['name'])}\n"
        f"Comment=Made by Theme Maker from {theme['name']}\nEncoding=UTF-8\n\n"
        f"[X-GNOME-Metatheme]\nGtkTheme=TM-{slug(theme['name'])}\n")
    return out

# --------------------------------------------------------------------------- applying
def _q(*args):
    return subprocess.run(args, capture_output=True, text=True)

def restart_panel():
    """Restart the top panel so it rereads gtk.css, or start it if it isn't running.
    `xfce4-panel -r` only asks a running panel to restart; back-to-back calls can
    kill it with nothing left to come back, so wait for the panel between restarts."""
    import time
    running = lambda: _q("pgrep", "-x", "xfce4-panel").returncode == 0
    for _ in range(30):                       # a restart in progress: wait up to 3 s
        if running():
            break
        time.sleep(0.1)
    if running():
        try:
            subprocess.run(["xfce4-panel", "-r"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5)   # waited on: no zombie
            return
        except subprocess.TimeoutExpired:
            pass
    # no panel at all: start a fresh one, detached from Theme Maker
    subprocess.Popen(["xfce4-panel"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)

def xset(channel, prop, typ, value):
    if _q("xfconf-query", "-c", channel, "-p", prop, "-s", str(value)).returncode:
        _q("xfconf-query", "-c", channel, "-p", prop, "-n", "-t", typ, "-s", str(value))

def xset_rgba(channel, prop, hexcol, alpha):
    vals = [*rgb(hexcol), alpha]
    args = []
    for v in vals:
        args += ["-t", "double", "-s", f"{v:.3f}"]
    if _q("xfconf-query", "-c", channel, "-p", prop, *args).returncode:
        _q("xfconf-query", "-c", channel, "-p", prop, "-n", "-a", *args)

def _strip_lines(path, needles):
    if path.exists():
        lines = path.read_text().splitlines(keepends=True)
        path.write_text("".join(l for l in lines if not any(n in l for n in needles)))

def _ensure_first_line(path, line):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text() if path.exists() else ""
    if line not in text:
        path.write_text(line + "\n" + text)

def claude_theme(name):
    p = HOME / ".claude/settings.json"
    try:
        data = json.loads(p.read_text())
    except (FileNotFoundError, ValueError):
        data = {}
    data["theme"] = name
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(p)

def ansi(hexcol):
    r, g, b = (round(v * 255) for v in rgb(hexcol))
    return f"38;2;{r};{g};{b}"

PROMPT_BLOCK = """
# >>> theme-maker prompt >>>
if [ "$(cat "$HOME/.config/kuromi-mode" 2>/dev/null)" = theme-maker ] && [ -f "$HOME/.config/theme-maker/prompt.sh" ]; then
  . "$HOME/.config/theme-maker/prompt.sh"
fi
# <<< theme-maker prompt <<<
"""

def ensure_prompt_block():
    rc = HOME / ".bashrc"
    text = rc.read_text() if rc.exists() else ""
    if ">>> theme-maker prompt >>>" not in text:
        rc.write_text(text + PROMPT_BLOCK)

def live_wallpaper_prop():
    """The xfconf property the sparkle wallpaper script animates, if it's running."""
    if _q("pgrep", "-f", "bin/kuromi-live-wallpaper$").returncode == 0:
        return os.environ.get("KLW_PROP", "/backdrop/screen0/monitorHDMI-0/workspace0/last-image")
    return None

def set_wallpaper(path):
    ws = _q("xdotool", "get_desktop").stdout.strip() or "0"
    props = [p for p in _q("xfconf-query", "-c", "xfce4-desktop", "-l").stdout.split()
             if p.endswith(f"/workspace{ws}/last-image")]
    busy = live_wallpaper_prop()
    skipped = [p for p in props if p == busy]
    for p in props:
        if p != busy:
            xset("xfce4-desktop", p, "string", path)
    return skipped

def apply(theme, log=print):
    f = resolve(theme)
    out = build(theme)
    name = out.name
    if KUROMI_MODE_FILE.exists() and KUROMI_MODE_FILE.read_text().strip() in ("", "dark"):
        # let kuromi-mode remember your dark setup before we change it
        _q(str(HOME / ".local/bin/kuromi-mode"), "save-dark")
    # Kuromi's own CSS would sit on top of any theme, so switch it off while ours is on
    _strip_lines(GTK3_USER, ["kuromi-soft.css", "kuromi-accent.css"])
    _strip_lines(GTK4_USER, ["kuromi-soft.css", "kuromi-dark.css"])
    GTK4_TM.write_text(gtk4_css(f))
    _ensure_first_line(GTK4_USER, f'@import url("file://{GTK4_TM}");')
    # GTK + window frames + notifications. Bounce the theme name so a rebuild reloads.
    xset("xsettings", "/Net/ThemeName", "string", f["gtk_base"])
    xset("xsettings", "/Net/ThemeName", "string", name)
    xset("xfwm4", "/general/theme", "string", name)
    xset("xfce4-notifyd", "/theme", "string", name)
    _q("gsettings", "set", "org.gnome.desktop.interface", "color-scheme",
       "prefer-dark" if f["mode"] == "dark" else "prefer-light")
    if f["icons"]:
        xset("xsettings", "/Net/IconThemeName", "string", f["icons"])
    # terminal
    xset("xfce4-terminal", "/color-use-theme", "bool", "false")
    for key, val in [("/color-background", f["term_bg"]), ("/color-foreground", f["term_fg"]),
                     ("/color-cursor", f["accent"]), ("/color-selection", f["accent_text"]),
                     ("/color-selection-background", f["accent"]), ("/color-bold", f["term_fg"]),
                     ("/color-palette", ";".join(f["term_palette"]))]:
        xset("xfce4-terminal", key, "string", val)
    xset("xfce4-terminal", "/background-mode", "string", "TERMINAL_BACKGROUND_TRANSPARENT")
    xset("xfce4-terminal", "/background-darkness", "double", f"{f['term_opacity']:.2f}")
    # panel + desktop labels
    xset_rgba("xfce4-panel", "/panels/panel-1/background-rgba", f["panel"], f["panel_opacity"])
    xset_rgba("xfce4-desktop", "/desktop-icons/label-background-color", f["label_bg"], f["label_opacity"])
    xset_rgba("xfce4-desktop", "/desktop-icons/label-text-color", f["label_text"], 1.0)
    xset("xfce4-desktop", "/desktop-icons/use-custom-label-background-color", "bool", "true")
    xset("xfce4-desktop", "/desktop-icons/use-custom-label-text-color", "bool", "true")
    # prompt + Claude Code
    CONF.mkdir(parents=True, exist_ok=True)
    PROMPT.write_text(f"PS1='\\[\\e[{ansi(f['prompt_user'])}m\\]\\u@\\h\\[\\e[0m\\]:"
                      f"\\[\\e[{ansi(f['prompt_path'])}m\\]\\w\\[\\e[0m\\]\\$ '\n")
    ensure_prompt_block()
    claude_theme("dark-ansi" if f["mode"] == "dark" else "light-ansi")
    if f["wallpaper"]:
        for p in set_wallpaper(f["wallpaper"]):
            log(f"Wallpaper: skipped {p} because the sparkle wallpaper is playing there.")
    apply_conky(f, log)
    KUROMI_MODE_FILE.write_text("theme-maker\n")
    ACTIVE.write_text(theme["name"] + "\n")
    restart_panel()
    # GTK4/libadwaita apps only read colours at start-up: quit hidden copies, name open ones
    r = _q(str(HOME / ".local/bin/kuromi-mode"), "refresh-gtk4")
    if r.stdout.strip():
        log(r.stdout.strip())
    log(f"Applied {theme['name']}. Open a new terminal for the prompt; some apps update when reopened.")

def conky_for_kuromi(mode, log=print):
    """kuromi-mode soft|dark: Conky follows the matching Kuromi preset's Conky settings."""
    try:
        apply_conky(resolve(load("Kuromi Soft" if mode == "soft" else "Kuromi Dark")), log)
    except FileNotFoundError:
        log(f"Conky: no saved Kuromi {mode} theme, leaving Conky as it is.")

def back_to_kuromi(mode, log=print):
    r = _q(str(HOME / ".local/bin/kuromi-mode"), mode)   # (kuromi-mode recolours Conky too)
    ACTIVE.unlink(missing_ok=True)
    restart_panel()
    log((r.stdout + r.stderr).strip() or f"Back to Kuromi {mode}.")
