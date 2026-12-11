import sys, types
from pathlib import Path
try:
    import tkinter
except Exception:
    for n in ("tkinter","tkinter.ttk","tkinter.filedialog","tkinter.messagebox"):
        sys.modules[n] = types.ModuleType(n)
    sys.modules["tkinter"].Tk = object
    for n in ("filedialog","messagebox","ttk"):
        setattr(sys.modules["tkinter"], n, sys.modules["tkinter."+n])
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))
import rom_organizer as ro
f = 0
def ck(l, ok, d=""):
    global f; f += (not ok); print("OK  " if ok else "FAIL", l, "" if ok else f"-> {d}")
ck("every known system has a maker", all(s in ro.MAKER_OF for s in ro.ALL_SYSTEMS if s != "Unknown"),
   [s for s in ro.ALL_SYSTEMS if s not in ro.MAKER_OF])
m = ro.maker_of
ck("makers", (m("Super Nintendo"), m("Sega Genesis"), m("Sony PSP"), m("TurboGrafx-CD"), m("Atari Lynx"), m("Unknown"), m("Weird Thing"))
   == ("Nintendo", "Sega", "Sony", "NEC", "Atari", "_Unknown", "Other"), (m("Weird Thing"),))
class R:
    def __init__(s, n, system, region="USA"): s.path=Path(n); s.system=system; s.region=region; s.dup_of=None; s.size=1; s.companions=[]; s.hdr=""
rs = [R("a.sfc", "Super Nintendo"), R("b.md", "Sega Genesis"), R("c.x", "Unknown"), R("d.nes", "Nintendo NES")]
p = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_REGION_AZ, ro.DUP_KEEP, None, rs, by_maker=True)
got = [str(p.rel_dir(r)).replace("\\", "/") for r in rs]
ck("generic Manufacturer/System/Region/A-Z", got == ["Nintendo/Super Nintendo/USA/A", "Sega/Sega Genesis/USA/B", "_Unknown/USA/C", "Nintendo/Nintendo NES/USA/D"], got)
p2 = ro.Planner(ro.PROFILE_GENERIC, ro.STRUCT_SYSTEM, ro.DUP_KEEP, None, rs, by_maker=False)
ck("off = old layout", str(p2.rel_dir(rs[0])) == "Super Nintendo")
p3 = ro.Planner(ro.PROFILE_SD2SNES, ro.SUB_NONE, ro.DUP_KEEP, None, rs, by_maker=True)
ck("device profiles ignore it", str(p3.rel_dir(rs[0])) == "SNES")
print("FAILURES:", f)
