"""Themes: every theme is complete, valid and readable (model side, no window)."""
import re, sys, types
from pathlib import Path
try:
    import tkinter
except Exception:
    for n in ("tkinter","tkinter.ttk","tkinter.filedialog","tkinter.messagebox"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["tkinter"].Tk = object
    for n in ("filedialog","messagebox","ttk"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter."+n])
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


base = set(ro.THEMES[ro.THEME_DEFAULT])
ck("Arcade Neon is the only theme and the default",
   (list(ro.THEMES), ro.THEME_DEFAULT) == (["Arcade Neon"], "Arcade Neon"))
ck("window colours start as Arcade Neon",
   (ro.BG, ro.PANEL, ro.ACCENT, ro.TEXT) == ("#0a0a14", "#14142a", "#c21b8c", "#f2f0ff"))
ck("no theme picker left", not hasattr(ro.App, "open_theme_picker")
   and not hasattr(ro, "draw_theme_preview"))
ck("Settings menu exists", hasattr(ro.App, "_build_settings_menu"))
for name, raw in ro.THEMES.items():
    t = ro.theme_colors(name)
    ck(f"{name}: no unknown keys", set(raw) <= base, set(raw) - base)
    ck(f"{name}: complete after fallback", set(t) == base)
    bad = [k for k, v in t.items() if k not in ("stripe", "fonts", "title_fonts", "about")
           and not HEX.match(v)]
    ck(f"{name}: colours are #rrggbb", not bad, bad)
    ck(f"{name}: stripe colours valid", all(HEX.match(c) for c in t["stripe"]))
    for fg, bg in (("text", "panel"), ("text", "bg"), ("text", "field"), ("select_fg", "select"),
                   ("accent_fg", "accent"), ("text", "button")):
        ck(f"{name}: {fg} on {bg} readable (>= 4.5:1)", contrast(t[fg], t[bg]) >= 4.5,
           round(contrast(t[fg], t[bg]), 2))
    for fg in ("muted", "warn", "bad", "good"):
        ck(f"{name}: {fg} on panel visible (>= 3:1)", contrast(t[fg], t["panel"]) >= 3,
           round(contrast(t[fg], t["panel"]), 2))
    ck(f"{name}: has a description", bool(t["about"]))
ck("unknown theme -> default colours", ro.theme_colors("Nope") == ro.theme_colors("Arcade Neon"))
ck("pick_font: first installed, any case",
   ro.pick_font(["Bahnschrift", "DejaVu Sans"], ["dejavu sans", "Arial"]) == "dejavu sans")
ck("pick_font: none installed -> default",
   ro.pick_font(["Bahnschrift"], ["Arial"], "Helvetica") == "Helvetica")
ck("pick_font: empty list -> default", ro.pick_font([], ["Arial"], "X") == "X")
print("FAILURES:", f)
sys.exit(1 if f else 0)
