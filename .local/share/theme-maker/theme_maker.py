#!/usr/bin/env python3
"""Theme Maker: design XFCE themes from a palette, with a live preview.

  theme-maker                       open the app
  theme-maker list                  list saved themes
  theme-maker preview NAME [PNG]    render the preview to a PNG
  theme-maker build NAME            build ~/.themes/TM-<name>/ without applying
  theme-maker apply NAME            build and switch the desktop to it
  theme-maker kuromi soft|dark      hand the desktop back to kuromi-mode
  theme-maker conky NAME|soft|dark  only redo Conky (soft/dark: the Kuromi presets')
"""
import copy
import sys
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib
import cairo

import tm_core as core
import tm_build as build
import tm_preview as preview
import tm_conky

ACCENT_MARK = "✓"

def wallpaper_surface(path, width=960):
    if not path or not Path(path).is_file():
        return None
    try:
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, width * 2, -1, True)
    except GLib.Error:
        return None
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, pb.get_width(), pb.get_height())
    cr = cairo.Context(surf)
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.paint()
    return surf

def to_rgba(hexcol):
    c = Gdk.RGBA()
    c.parse(hexcol)
    return c

def from_rgba(c):
    return core.hexof(c.red, c.green, c.blue)


class ThemeMaker(Gtk.Window):
    def __init__(self):
        super().__init__(title="Theme Maker")
        mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
        wa = mon.get_workarea()
        self.set_default_size(int(wa.width * 0.9), int(wa.height * 0.9))
        self.set_icon_name("preferences-desktop-theme")
        self.theme = None
        self.saved = None
        self.wall_cache = (None, None)
        self.updating = False
        self.color_buttons = {}     # key -> (ColorButton, reset button or None)
        self.palette_buttons = []

        hb = Gtk.HeaderBar(show_close_button=True)
        hb.set_custom_title(Gtk.Box())          # no centre title: the buttons need the room
        self.set_titlebar(hb)
        self.picker = Gtk.ComboBoxText()
        self.picker.set_tooltip_text("Saved themes")
        self.picker.connect("changed", self.on_pick)
        hb.pack_start(self.picker)
        for label, tip, cb in [("New", "Start a copy of this theme under a new name", self.on_new),
                               ("Save", "Save changes to this theme", self.on_save),
                               ("Delete", "Delete this saved theme", self.on_delete)]:
            b = Gtk.Button(label=label, tooltip_text=tip)
            b.connect("clicked", cb)
            hb.pack_start(b)
            if label == "Save":
                self.save_button = b
        apply_b = Gtk.Button(label="Apply to desktop")
        apply_b.get_style_context().add_class("suggested-action")
        apply_b.connect("clicked", self.on_apply)
        hb.pack_end(apply_b)
        back = Gtk.MenuButton(label="Back to Kuromi")
        menu = Gtk.Menu()
        for mode in ("soft", "dark"):
            mi = Gtk.MenuItem(label=f"Kuromi {mode.capitalize()}")
            mi.connect("activate", self.on_kuromi, mode)
            menu.append(mi)
        menu.show_all()
        back.set_popup(menu)
        hb.pack_end(back)

        paned = Gtk.Paned()
        self.add(paned)
        left = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        left.set_size_request(400, -1)
        self.controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=14)
        left.add(self.controls)
        paned.pack1(left, False, False)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        self.area = Gtk.DrawingArea()
        self.area.set_vexpand(True)
        self.area.set_size_request(480, 300)
        self.area.connect("draw", self.on_draw)
        right.pack_start(self.area, True, True, 0)
        right.pack_start(Gtk.Label(label="<b>Readability</b>", use_markup=True, xalign=0), False, False, 0)
        self.checks = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=2,
                                  max_children_per_line=4, column_spacing=14, row_spacing=2,
                                  homogeneous=True)
        right.pack_start(self.checks, False, False, 0)
        self.status = Gtk.Label(xalign=0, selectable=True, wrap=True)
        right.pack_start(self.status, False, False, 0)
        paned.pack2(right, True, False)

        self.build_controls()
        names = core.list_themes()
        for n in names:
            self.picker.append_text(n)
        active = build.ACTIVE.read_text().strip() if build.ACTIVE.exists() else ""
        start = active if active in names else ("Kuromi Soft" if "Kuromi Soft" in names else names[0])
        self.picker.set_active(names.index(start))

    # ------------------------------------------------------------------ controls
    def section(self, title, expanded=True):
        exp = Gtk.Expander(label=f"<b>{GLib.markup_escape_text(title)}</b>", use_markup=True,
                           expanded=expanded)
        grid = Gtk.Grid(column_spacing=8, row_spacing=4, margin_top=6, margin_bottom=8, margin_start=4)
        exp.add(grid)
        self.controls.pack_start(exp, False, False, 0)
        grid.row = 0
        return grid

    def add_row(self, grid, label, widget, extra=None, tip=None):
        lab = Gtk.Label(label=label, xalign=0, hexpand=True)
        if tip:
            lab.set_tooltip_text(tip)
        grid.attach(lab, 0, grid.row, 1, 1)
        grid.attach(widget, 1, grid.row, 1, 1)
        if extra:
            grid.attach(extra, 2, grid.row, 1, 1)
        grid.row += 1

    def color_row(self, grid, key, label, layer_rule=None):
        btn = Gtk.ColorButton(use_alpha=False, title=label)
        btn.connect("color-set", self.on_color, key)
        reset = None
        if layer_rule is not None:
            reset = Gtk.Button.new_from_icon_name("edit-undo-symbolic", Gtk.IconSize.BUTTON)
            reset.set_relief(Gtk.ReliefStyle.NONE)
            reset.set_tooltip_text("Follow the main colours again")
            reset.connect("clicked", self.on_reset, key)
        self.add_row(grid, label, btn, reset)
        self.color_buttons[key] = (btn, reset)

    def slider(self, grid, key, label):
        s = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0.3, 1.0, 0.01)
        s.set_size_request(160, -1)
        s.set_value_pos(Gtk.PositionType.RIGHT)
        s.connect("format-value", lambda _s, v: f"{round(v * 100)}%")
        s.connect("value-changed", self.on_number, key)
        self.add_row(grid, label, s)
        setattr(self, f"w_{key}", s)

    def build_controls(self):
        g = self.section("Theme")
        self.w_name = Gtk.Entry()
        self.w_name.connect("changed", self.on_name)
        self.add_row(g, "Name", self.w_name)
        self.w_mode = Gtk.ComboBoxText()
        self.w_mode.append("light", "Light")
        self.w_mode.append("dark", "Dark")
        self.w_mode.connect("changed", self.on_choice, "mode")
        self.add_row(g, "Mode", self.w_mode, tip="Picks the GTK base, libadwaita's scheme and Claude Code's theme")
        self.w_gtk_base = Gtk.ComboBoxText()
        self.w_gtk_base.append("", "Orchis (matches mode)")
        for n in build.gtk_themes():
            self.w_gtk_base.append(n, n)
        self.w_gtk_base.connect("changed", self.on_choice, "gtk_base")
        self.add_row(g, "GTK base", self.w_gtk_base, tip="Widget shapes come from this theme; colours from yours")
        self.w_icons = Gtk.ComboBoxText()
        self.w_icons.append("", "Keep current icons")
        for n in build.icon_themes():
            self.w_icons.append(n, n)
        self.w_icons.connect("changed", self.on_choice, "icons")
        self.add_row(g, "Icons", self.w_icons)
        self.w_wall = Gtk.FileChooserButton(title="Wallpaper", action=Gtk.FileChooserAction.OPEN)
        flt = Gtk.FileFilter()
        flt.add_pixbuf_formats()
        self.w_wall.set_filter(flt)
        self.w_wall.connect("file-set", self.on_wallpaper)
        clear = Gtk.Button.new_from_icon_name("edit-clear-symbolic", Gtk.IconSize.BUTTON)
        clear.set_relief(Gtk.ReliefStyle.NONE)
        clear.set_tooltip_text("Keep the current wallpaper")
        clear.connect("clicked", self.on_wallpaper_clear)
        self.add_row(g, "Wallpaper", self.w_wall, clear)

        g = self.section("Main colours")
        for key, label in core.MAIN:
            self.color_row(g, key, label)

        sections = {}
        for key, label, sec, rule in core.LAYERS:
            if sec not in sections:
                sections[sec] = self.section(sec, expanded=False)
                if sec == "Panel":
                    self.slider(sections[sec], "panel_opacity", "Opacity")
                if sec == "Desktop icon labels":
                    self.slider(sections[sec], "label_opacity", "Chip opacity")
                if sec == "Terminal":
                    self.slider(sections[sec], "term_opacity", "Opacity")
                if sec.startswith("Conky"):
                    self.conky_controls(sections[sec])
            self.color_row(sections[sec], key, label, rule)

        g = sections["Terminal"]
        g.attach(Gtk.Label(label="16 colours (normal row, bright row)", xalign=0, margin_top=6), 0, g.row, 3, 1)
        g.row += 1
        pal = Gtk.Grid(column_spacing=2, row_spacing=2)
        for i in range(16):
            b = Gtk.ColorButton(use_alpha=False, title=f"Colour {i}")
            b.set_tooltip_text(("bright " if i >= 8 else "") + core.SLOT_NAMES[i % 8])
            b.connect("color-set", self.on_palette, i)
            pal.attach(b, i % 8, i // 8, 1, 1)
            self.palette_buttons.append(b)
        g.attach(pal, 0, g.row, 3, 1)
        g.row += 1
        self.w_pal_state = Gtk.Label(xalign=0)
        regen = Gtk.Button(label="Make from theme")
        regen.set_tooltip_text("Work out 16 colours from your accent and terminal background, all readable")
        regen.connect("clicked", self.on_regen)
        g.attach(self.w_pal_state, 0, g.row, 2, 1)
        g.attach(regen, 2, g.row, 1, 1)
        g.row += 1

    def conky_controls(self, g):
        self.w_conky_on = Gtk.Switch(halign=Gtk.Align.START)
        self.w_conky_on.connect("notify::active", self.on_conky_on)
        self.add_row(g, "Show on desktop", self.w_conky_on,
                     tip="A system monitor that sits on the wallpaper, below your windows")
        self.w_conky_style = Gtk.ComboBoxText()
        for cid, lab in tm_conky.STYLES:
            self.w_conky_style.append(cid, lab)
        self.w_conky_style.connect("changed", self.on_choice, "conky_style")
        self.add_row(g, "Style", self.w_conky_style,
                     tip="List: text and bars. Rings: a ring per gauge. Ring clock: hour/minute/second "
                         "rings with small gauges. Big clock: just the time, plus one line of numbers")
        self.w_conky_corner = Gtk.ComboBoxText()
        for cid, lab in core.CONKY_CORNERS:
            self.w_conky_corner.append(cid, lab)
        self.w_conky_corner.connect("changed", self.on_choice, "conky_corner")
        self.add_row(g, "Corner", self.w_conky_corner)
        self.w_conky_size = Gtk.ComboBoxText()
        for cid, lab in core.CONKY_SIZES:
            self.w_conky_size.append(cid, lab)
        self.w_conky_size.connect("changed", self.on_choice, "conky_size")
        self.add_row(g, "Size", self.w_conky_size)
        self.slider(g, "conky_opacity", "Opacity")
        g.attach(Gtk.Label(label="Show", xalign=0, margin_top=4), 0, g.row, 3, 1)
        g.row += 1
        box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=2,
                          max_children_per_line=2, homogeneous=True)
        self.conky_checks = {}
        for iid, lab in core.CONKY_ITEMS:
            cb = Gtk.CheckButton(label=lab)
            cb.connect("toggled", self.on_conky_item, iid)
            box.add(cb)
            self.conky_checks[iid] = cb
        g.attach(box, 0, g.row, 3, 1)
        g.row += 1

    # ------------------------------------------------------------------ state
    def load_theme(self, theme):
        self.theme = theme
        self.saved = copy.deepcopy(theme)
        self.refresh_controls()
        self.refresh()

    def dirty(self):
        return self.theme != self.saved

    def refresh_controls(self):
        self.updating = True
        t, f = self.theme, core.resolve(self.theme)
        self.w_name.set_text(t["name"])
        self.w_mode.set_active_id(t["mode"])
        if not self.w_gtk_base.set_active_id(t["gtk_base"] or ""):
            self.w_gtk_base.set_active_id("")
        if not self.w_icons.set_active_id(t["icons"] or ""):
            self.w_icons.set_active_id("")
        if t["wallpaper"]:
            self.w_wall.set_filename(t["wallpaper"])
        else:
            self.w_wall.unselect_all()
        for key in ("panel_opacity", "label_opacity", "term_opacity", "conky_opacity"):
            getattr(self, f"w_{key}").set_value(t[key])
        self.w_conky_on.set_active(bool(t["conky_on"]))
        self.w_conky_corner.set_active_id(t["conky_corner"])
        self.w_conky_size.set_active_id(t["conky_size"])
        self.w_conky_style.set_active_id(t["conky_style"])
        for iid, cb in self.conky_checks.items():
            cb.set_active(iid in t["conky_items"])
        for key, (btn, reset) in self.color_buttons.items():
            btn.set_rgba(to_rgba(f[key]))
            if reset:
                reset.set_sensitive(core.is_hex(t["layers"].get(key)))
        for b, col in zip(self.palette_buttons, f["term_palette"]):
            b.set_rgba(to_rgba(col))
        self.w_pal_state.set_text("Custom colours" if t["term_palette"] else "Made from theme (follows changes)")
        self.updating = False

    def refresh(self):
        f = core.resolve(self.theme)
        self.set_title(("• " if self.dirty() else "") + self.theme["name"] + " — Theme Maker")
        self.save_button.set_label("Save •" if self.dirty() else "Save")
        for child in self.checks.get_children():
            self.checks.remove(child)
        for name, fg, bg, ratio, minimum in core.checks(f):
            ok = ratio >= minimum
            mark = ACCENT_MARK if ok else "⚠ low"
            lab = Gtk.Label(xalign=0, use_markup=True)
            lab.set_markup(f'<small><span background="{bg}" foreground="{fg}"> Aa </span> '
                           f'{GLib.markup_escape_text(name)} <b>{ratio:.1f}</b> {mark}</small>')
            lab.set_tooltip_text(f"Needs at least {minimum}:1")
            self.checks.add(lab)
        self.checks.show_all()
        self.area.queue_draw()

    def changed(self):
        if not self.updating:
            self.refresh_controls()
            self.refresh()

    # ------------------------------------------------------------------ handlers
    def on_draw(self, area, cr):
        path = self.theme["wallpaper"] if self.theme else ""
        if self.wall_cache[0] != path:
            self.wall_cache = (path, wallpaper_surface(path))
        if self.theme:
            preview.draw(cr, core.resolve(self.theme), area.get_allocated_width(),
                         area.get_allocated_height(), self.wall_cache[1])

    def on_color(self, btn, key):
        if self.updating:
            return
        col = from_rgba(btn.get_rgba())
        if key in dict(core.MAIN):
            self.theme["main"][key] = col
        else:
            self.theme["layers"][key] = col
        self.changed()

    def on_reset(self, _b, key):
        self.theme["layers"].pop(key, None)
        self.changed()

    def on_palette(self, btn, i):
        if self.updating:
            return
        pal = list(core.resolve(self.theme)["term_palette"])
        pal[i] = from_rgba(btn.get_rgba())
        self.theme["term_palette"] = pal
        self.changed()

    def on_regen(self, _b):
        self.theme["term_palette"] = None
        self.changed()

    def on_number(self, scale, key):
        if not self.updating:
            self.theme[key] = round(scale.get_value(), 2)
            self.changed()

    def on_choice(self, combo, key):
        if not self.updating and self.theme:
            self.theme[key] = combo.get_active_id() or ""
            self.changed()

    def on_conky_on(self, sw, _pspec):
        if not self.updating and self.theme:
            self.theme["conky_on"] = sw.get_active()
            self.changed()

    def on_conky_item(self, cb, iid):
        if self.updating or not self.theme:
            return
        order = [i for i, _ in core.CONKY_ITEMS]
        items = set(self.theme["conky_items"]) | {iid} if cb.get_active() else \
            set(self.theme["conky_items"]) - {iid}
        self.theme["conky_items"] = [i for i in order if i in items]
        self.changed()

    def on_name(self, entry):
        if not self.updating and self.theme:
            self.theme["name"] = entry.get_text().strip() or "Untitled"
            self.refresh()

    def on_wallpaper(self, chooser):
        self.theme["wallpaper"] = chooser.get_filename() or ""
        self.changed()

    def on_wallpaper_clear(self, _b):
        self.theme["wallpaper"] = ""
        self.changed()

    def confirm(self, text, secondary="", ok="OK"):
        d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                              buttons=Gtk.ButtonsType.NONE, text=text)
        if secondary:
            d.format_secondary_text(secondary)
        d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, ok, Gtk.ResponseType.OK)
        r = d.run()
        d.destroy()
        return r == Gtk.ResponseType.OK

    def on_pick(self, combo):
        name = combo.get_active_text()
        if not name or (self.theme and name == self.saved["name"] and not self.dirty()):
            return
        if self.theme and self.dirty() and not self.confirm(
                f"Discard changes to “{self.theme['name']}”?", "Unsaved changes will be lost.", "Discard"):
            self.updating = True
            combo.set_active(self.names().index(self.saved["name"]) if self.saved["name"] in self.names() else -1)
            self.updating = False
            return
        self.load_theme(core.load(name))

    def names(self):
        return [r[0] for r in self.picker.get_model()]

    def reload_picker(self, select):
        self.picker.handler_block_by_func(self.on_pick)
        self.picker.remove_all()
        names = core.list_themes()
        for n in names:
            self.picker.append_text(n)
        if select in names:
            self.picker.set_active(names.index(select))
        self.picker.handler_unblock_by_func(self.on_pick)

    def on_new(self, _b):
        t = copy.deepcopy(self.theme)
        base = t["name"]
        extras = [lbl for key, lbl, *_ in core.LAYERS if core.is_hex(t["layers"].get(key))]
        if t["term_palette"]:
            extras.append("16 hand-picked terminal colours")
        kept = ""
        if extras:
            d = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
                                  buttons=Gtk.ButtonsType.NONE,
                                  text=f"Copy “{base}” with its one-off colours?")
            d.format_secondary_text(
                "These are set by hand instead of following the main colours:\n  • "
                + "\n  • ".join(extras)
                + "\n\nTokens only: the copy follows its main colours everywhere, so changing "
                  "them recolours the whole theme.")
            d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Keep them", 1, "Tokens only", 2)
            d.set_default_response(2)
            r = d.run()
            d.destroy()
            if r not in (1, 2):
                return
            if r == 2:
                t["layers"] = {}
                t["term_palette"] = None
            else:
                kept = " (one-off colours kept)"
        n, i = f"{base} copy", 2
        while core.theme_path(n).exists():
            n, i = f"{base} copy {i}", i + 1
        t["name"] = n
        self.theme = t
        self.saved = {"name": None}
        self.refresh_controls()
        self.refresh()
        self.say(f"New theme “{n}” started from “{base}”{kept}. Rename it on the left, change the "
                 f"main colours, then Save.")

    def save_current(self):
        name = self.theme["name"]
        old = self.saved.get("name")
        if core.theme_path(name).exists() and name != old and not self.confirm(
                f"Replace the saved theme “{name}”?", ok="Replace"):
            return False
        core.save(self.theme)
        self.saved = copy.deepcopy(self.theme)
        self.reload_picker(name)
        self.refresh()
        return True

    def on_save(self, _b):
        if self.save_current():
            self.say(f"Saved “{self.theme['name']}” to {core.theme_path(self.theme['name'])}")

    def on_delete(self, _b):
        name = self.saved.get("name")
        if not name or not core.theme_path(name).exists():
            return self.say("This theme isn't saved yet.")
        active = build.ACTIVE.read_text().strip() if build.ACTIVE.exists() else ""
        if name == active:
            return self.say("That theme is on the desktop right now. Switch to another one first.")
        if not self.confirm(f"Delete “{name}”?", "The saved theme and its built files are removed.", "Delete"):
            return
        core.theme_path(name).unlink()
        d = build.theme_dir(name)
        if (d / build.MARK).exists():
            import shutil
            shutil.rmtree(d)
        names = core.list_themes()
        self.reload_picker(names[0])
        self.load_theme(core.load(names[0]))
        self.say(f"Deleted “{name}”.")

    def on_apply(self, _b):
        if self.dirty() and not self.save_current():
            return
        try:
            self.get_window().set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "wait"))
            msgs = []
            build.apply(self.theme, log=msgs.append)
            self.say(" ".join(msgs))
        except Exception as e:          # show it rather than crash the window
            self.say(f"Couldn't apply: {e}")
        finally:
            self.get_window().set_cursor(None)

    def on_kuromi(self, _mi, mode):
        msgs = []
        build.back_to_kuromi(mode, log=msgs.append)
        self.say(" ".join(msgs))

    def say(self, text):
        self.status.set_text(text)


def cli(args):
    cmd = args[0]
    if cmd == "list":
        active = build.ACTIVE.read_text().strip() if build.ACTIVE.exists() else ""
        for n in core.list_themes():
            print(("* " if n == active else "  ") + n)
    elif cmd == "preview" and len(args) >= 2:
        t = core.load(args[1])
        out = args[2] if len(args) > 2 else f"{core.slug(t['name'])}-preview.png"
        f = core.resolve(t)
        preview.render_png(f, out, 1440, 900, wallpaper_surface(f["wallpaper"]))
        print(out)
        for name, fg, bg, ratio, minimum in core.checks(f):
            print(f"  {'ok ' if ratio >= minimum else 'LOW'} {ratio:5.1f}:1  {name}")
    elif cmd == "build" and len(args) == 2:
        print(build.build(core.load(args[1])))
    elif cmd == "apply" and len(args) == 2:
        build.apply(core.load(args[1]))
    elif cmd == "kuromi" and len(args) == 2 and args[1] in ("soft", "dark"):
        build.back_to_kuromi(args[1])
    elif cmd == "conky" and len(args) == 2 and args[1] in ("soft", "dark"):
        build.conky_for_kuromi(args[1])
    elif cmd == "conky" and len(args) == 2:
        build.apply_conky(core.resolve(core.load(args[1])))
    else:
        print(__doc__.strip())
        return 1
    return 0


def main():
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv[1:]))
    core.install_presets()
    win = ThemeMaker()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
