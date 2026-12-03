"""Theme Maker: Conky styles.

"list" is Conky's own text layout. The other styles are drawn by a small Lua/Cairo script.
Each of those is described once, by layout(), as a list of drawing ops in a 250-unit-wide
design space:
    ("ring", cx, cy, radius, width, start_deg, sweep_deg, value, maximum, colour_key)
    ("text", x, baseline_y, template, size, bold, colour_key, align)     align: l | c | r
lua_script() turns the ops into the script Conky runs (templates go through conky_parse);
tm_preview draws the same ops with sample numbers, so the preview matches the desktop.
"""
import json
import math

from tm_core import rgb

STYLES = [("list", "List"), ("rings", "Rings"), ("ringclock", "Ring clock"), ("bigclock", "Big clock")]
SIZES = {"small": 0.75, "medium": 0.9, "large": 1.1}
DW = 250                     # design width; Conky's window is DW * size * your DPI scale
TRACK = 0.22                 # opacity of the empty part of a ring
MARK = "-- Made by Theme Maker"

# gauge item -> (label, value, line under the ring)
GAUGES = {
    "cpu": ("CPU", "${cpu cpu0}", "${hwmon coretemp temp 1}°C"),
    "ram": ("RAM", "${memperc}", "${mem}"),
    "gpu": ("GPU", "${nvidia gpuutil}", "${nvidia temp}°C"),
    "disk": ("Disk", "${fs_used_perc /}", "${fs_free /} free"),
}
GAUGE_ORDER = ["cpu", "ram", "gpu", "disk"]

# what the preview shows in place of live numbers
SAMPLES = {
    "${cpu cpu0}": "12", "${memperc}": "19", "${nvidia gpuutil}": "30", "${fs_used_perc /}": "42",
    "${hwmon coretemp temp 1}": "41", "${mem}": "2.9GiB", "${nvidia temp}": "32",
    "${fs_free /}": "31GiB", "${time %H:%M}": "21:47", "${time %A %-d %B}": "Saturday 28 November",
    "${time %a %-d %b}": "Sat 28 Nov", "${downspeed NET}": "1.2MiB", "${upspeed NET}": "40KiB",
    "${uptime_short}": "6h 20m", "@h": "9.78", "@m": "47", "@s": "20",
}

def sample(template):
    out = template
    for k, v in SAMPLES.items():
        out = out.replace(k, v)
    return out

# --------------------------------------------------------------------------- layouts
def _footer(items, y, net="NET"):
    """network + uptime lines, shared by the ring styles"""
    ops = []
    if "net" in items:
        ops += [("text", 16, y + 14, f"down ${{downspeed {net}}}", 11, False, "conky_text", "l"),
                ("text", DW - 16, y + 14, f"up ${{upspeed {net}}}", 11, False, "conky_text", "r")]
        y += 22
    if "uptime" in items:
        ops.append(("text", DW / 2, y + 14, "up ${uptime_short}", 10, False, "conky_label", "c"))
        y += 20
    return ops, y

def layout(f, net="NET"):
    """(ops, height) for a Lua style, in design units."""
    style, items = f["conky_style"], f["conky_items"]
    gauges = [g for g in GAUGE_ORDER if g in items]
    ops, y = [], 12
    if style == "rings":
        if "clock" in items:
            ops += [("text", DW / 2, y + 36, "${time %H:%M}", 36, True, "conky_heading", "c"),
                    ("text", DW / 2, y + 56, "${time %A %-d %B}", 11, False, "conky_label", "c")]
            y += 68
        for i, g in enumerate(gauges):
            label, value, extra = GAUGES[g]
            row, col = divmod(i, 2)
            alone = i == len(gauges) - 1 and len(gauges) % 2   # odd one out: centre it
            cx = DW / 2 if alone else 64 + col * 122
            cy = y + row * 124 + 48
            ops += [("ring", cx, cy, 40, 9, 135, 270, value, 100, "conky_bar"),
                    ("text", cx, cy + 6, value + "%", 17, True, "conky_text", "c"),
                    ("text", cx, cy + 42, label, 11, True, "conky_heading", "c"),
                    ("text", cx, cy + 58, extra, 10, False, "conky_label", "c")]
        y += math.ceil(len(gauges) / 2) * 124
        more, y = _footer(items, y, net)
        ops += more
    elif style == "ringclock":
        cx, cy = DW / 2, y + 110
        ops += [("ring", cx, cy, 104, 10, -90, 360, "@h", 12, "conky_heading"),
                ("ring", cx, cy, 90, 8, -90, 360, "@m", 60, "conky_bar"),
                ("ring", cx, cy, 78, 4, -90, 360, "@s", 60, "conky_label"),
                ("text", cx, cy + 10, "${time %H:%M}", 34, True, "conky_text", "c"),
                ("text", cx, cy + 32, "${time %a %-d %b}", 11, False, "conky_label", "c")]
        y += 226
        if gauges:
            cell = DW / len(gauges)
            for i, g in enumerate(gauges):
                label, value, _ = GAUGES[g]
                gx, gy = cell * (i + 0.5), y + 28
                ops += [("ring", gx, gy, 22, 5, 135, 270, value, 100, "conky_bar"),
                        ("text", gx, gy + 4, value + "%", 10, True, "conky_text", "c"),
                        ("text", gx, gy + 32, label, 10, True, "conky_heading", "c")]
            y += 66
        more, y = _footer(items, y, net)
        ops += more
    elif style == "bigclock":
        ops += [("text", DW / 2, y + 62, "${time %H:%M}", 68, True, "conky_heading", "c"),
                ("text", DW / 2, y + 90, "${time %A %-d %B}", 14, False, "conky_label", "c")]
        y += 100
        if gauges:   # one quiet line of numbers under the clock
            line = "   ".join(f"{GAUGES[g][0]} {GAUGES[g][1]}%" for g in gauges)
            ops.append(("text", DW / 2, y + 12, line, 10, False, "conky_text", "c"))
            y += 22
    return ops, y + 8

# --------------------------------------------------------------------------- Conky files
def _lua_str(s):
    return json.dumps(s, ensure_ascii=False)     # a JSON string is a valid Lua string here

def lua_script(f, ops):
    cols = {k: rgb(f[k]) for k in ("conky_text", "conky_label", "conky_heading", "conky_bar")}
    col_lines = ",\n".join(f"  {k} = {{{r:.3f}, {g:.3f}, {b:.3f}}}" for k, (r, g, b) in cols.items())
    op_lines = []
    for o in ops:
        if o[0] == "ring":
            _, cx, cy, r, w, a0, sw, val, mx, ck = o
            op_lines.append(f'  {{"ring", {cx}, {cy}, {r}, {w}, {a0}, {sw}, {_lua_str(val)}, {mx}, "{ck}"}}')
        else:
            _, x, y, tmpl, size, bold, ck, al = o
            op_lines.append(f'  {{"text", {x}, {y}, {_lua_str(tmpl)}, {size}, {str(bold).lower()}, "{ck}", "{al}"}}')
    return f"""{MARK} from "{f['name']}". Rebuilt on every Apply: change it in Theme Maker.
require 'cairo'
pcall(require, 'cairo_xlib')     -- newer Conky keeps the X11 surface here

local DW, TRACK = {DW}, {TRACK}
local COL = {{
{col_lines}
}}
local OPS = {{
{",".join(chr(10) + l for l in op_lines).lstrip(chr(10))}
}}
local ext = nil

local function value(spec)
  if spec == "@h" then local t = os.date("*t"); return t.hour % 12 + t.min / 60 end
  if spec == "@m" then local t = os.date("*t"); return t.min + t.sec / 60 end
  if spec == "@s" then return os.date("*t").sec end
  return tonumber(conky_parse(spec)) or 0
end

function conky_main()
  if conky_window == nil then return end
  local cs = cairo_xlib_surface_create(conky_window.display, conky_window.drawable,
                                       conky_window.visual, conky_window.width, conky_window.height)
  local cr = cairo_create(cs)
  local s = conky_window.width / DW
  cairo_scale(cr, s, s)
  if ext == nil then ext = cairo_text_extents_t:create() end
  for _, o in ipairs(OPS) do
    if o[1] == "ring" then
      local cx, cy, r, w, a0, sw, spec, mx, c = o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[9], COL[o[10]]
      local a = math.rad(a0)
      cairo_set_line_width(cr, w)
      cairo_set_line_cap(cr, CAIRO_LINE_CAP_ROUND)
      cairo_new_path(cr)     -- don't join on to the last text's end point
      cairo_set_source_rgba(cr, c[1], c[2], c[3], TRACK)
      cairo_arc(cr, cx, cy, r, a, a + math.rad(sw))
      cairo_stroke(cr)
      local frac = math.max(0, math.min(1, value(spec) / mx))
      if frac > 0.004 then
        cairo_set_source_rgba(cr, c[1], c[2], c[3], 1)
        cairo_arc(cr, cx, cy, r, a, a + math.rad(sw) * frac)
        cairo_stroke(cr)
      end
    else
      local x, y, tmpl, size, bold, c, al = o[2], o[3], o[4], o[5], o[6], COL[o[7]], o[8]
      local txt = conky_parse(tmpl)
      cairo_select_font_face(cr, "Sans", CAIRO_FONT_SLANT_NORMAL,
                             bold and CAIRO_FONT_WEIGHT_BOLD or CAIRO_FONT_WEIGHT_NORMAL)
      cairo_set_font_size(cr, size)
      cairo_text_extents(cr, txt, ext)
      local dx = 0
      if al == "c" then dx = -ext.x_advance / 2 elseif al == "r" then dx = -ext.x_advance end
      cairo_set_source_rgba(cr, c[1], c[2], c[3], 1)
      cairo_move_to(cr, x + dx, y)
      cairo_show_text(cr, txt)
    end
  end
  cairo_destroy(cr)
  cairo_surface_destroy(cs)
end
"""

def _list_text(f, net, z, W):
    h = lambda k: f[k].lstrip("#")
    items = f["conky_items"]
    fs = lambda pt: round(pt * z, 1)
    sec = lambda name: f"${{color2}}${{font Sans:bold:size={fs(10)}}}{name}${{font}} ${{color1}}${{hr 1}}\n"
    parts = []
    if "clock" in items:
        parts.append(f"${{color2}}${{font Sans:bold:size={fs(24)}}}${{time %H:%M}}${{font}}\n"
                     "${color1}${time %A %-d %B}\n")
    if "cpu" in items:
        parts.append(sec("CPU") +
                     "${color1}Use ${color}${cpu cpu0}%${alignr}${color1}${freq_g} GHz  "
                     "${color}${hwmon coretemp temp 1}°C\n"
                     f"${{color3}}${{cpugraph cpu0 {round(24 * z)},{W} {h('conky_bar')} {h('conky_bar')}}}\n")
    if "ram" in items:
        parts.append(sec("Memory") +
                     "${color}${mem}${color1} of ${memmax}${alignr}${color}${memperc}%\n"
                     "${color3}${membar 6}\n")
    if "gpu" in items:
        parts.append(sec("GPU") +
                     "${color1}Use ${color}${nvidia gpuutil}%${alignr}${color}${nvidia temp}°C\n"
                     "${color3}${nvidiabar 6 gpuutil}\n")
    if "disk" in items:
        parts.append(sec("Disk") +
                     "${color}${fs_used /}${color1} of ${fs_size /}${alignr}${color}${fs_used_perc /}%\n"
                     "${color3}${fs_bar 6 /}\n")
    if "net" in items:
        parts.append(sec("Network") +
                     f"${{color1}}Down ${{color}}${{downspeed {net}}}${{alignr}}${{color1}}Up ${{color}}${{upspeed {net}}}\n"
                     f"${{color3}}${{downspeedgraph {net} {round(20 * z)},{W} {h('conky_bar')} {h('conky_bar')}}}\n")
    if "uptime" in items:
        parts.append("${color1}Up for ${color}${uptime_short}\n")
    return "\n".join(parts).rstrip("\n")

def files(f, net, lua_path):
    """(conky.conf text, Lua script text or None) for the theme's style."""
    h = lambda k: f[k].lstrip("#")
    z = SIZES.get(f["conky_size"], 0.75)
    W = round(DW * z)                      # Conky scales this by your DPI (144 = x1.5)
    gap_y = 36 if f["conky_corner"].startswith("top") else 24     # clear the top panel
    lua = None
    if f["conky_style"] in ("rings", "ringclock", "bigclock"):
        ops, height = layout(f, net)
        lua = lua_script(f, ops)
        sizing = (f"minimum_width = {W}, maximum_width = {W}, minimum_height = {round(height * z)},\n"
                  f"    border_inner_margin = 0, border_outer_margin = 0,\n"
                  f"    lua_load = '{lua_path}', lua_draw_hook_post = 'main',")
        text = "${voffset 0}"              # everything is drawn by the Lua script
    else:
        sizing = (f"minimum_width = {W}, maximum_width = {W},\n"
                  f"    border_inner_margin = {round(14 * z)},")
        text = _list_text(f, net, z, W)
    conf = f"""{MARK} from "{f['name']}" ({f['conky_style']} style). Rebuilt on every Apply: change it in Theme Maker.
conky.config = {{
    own_window = true,
    own_window_type = 'normal',
    own_window_hints = 'undecorated,below,sticky,skip_taskbar,skip_pager',
    own_window_class = 'Conky',
    own_window_transparent = false,
    own_window_argb_visual = true,
    own_window_argb_value = {round(f['conky_opacity'] * 255)},
    own_window_colour = '{h('conky_bg')}',
    alignment = '{f['conky_corner']}',
    gap_x = 16, gap_y = {gap_y},
    {sizing}
    draw_borders = false, draw_outline = false, draw_shades = false, draw_graph_borders = false,
    use_xft = true, font = 'Sans:size={round(10 * z, 1)}', override_utf8_locale = true,
    default_color = '{h('conky_text')}',
    color1 = '{h('conky_label')}',
    color2 = '{h('conky_heading')}',
    color3 = '{h('conky_bar')}',
    default_bar_height = 6,
    -- light on the CPU: one update every 2 seconds
    update_interval = 2, cpu_avg_samples = 2, net_avg_samples = 2,
    double_buffer = true, no_buffers = true, text_buffer_size = 2048,
    nvidia_display = ':0',
}}

conky.text = [[
{text}
]]
"""
    return conf, lua
